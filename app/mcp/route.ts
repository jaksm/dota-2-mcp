import { NextRequest, NextResponse } from "next/server";
import { getData, getEntity } from "@/lib/data";
import { searchDocuments } from "@/lib/search";
import type { EntityType, SearchHit, SemanticDocument } from "@/lib/types";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const PROTOCOL_VERSION = "2025-06-18";
const SUPPORTED_PROTOCOLS = ["2025-06-18", "2025-03-26", "2024-11-05"];
const ENTITY_TYPES = new Set<EntityType>(["hero", "ability", "item"]);

type JsonRpcRequest = {
  jsonrpc?: "2.0";
  id?: string | number | null;
  method?: string;
  params?: Record<string, unknown>;
};

type ToolCallArguments = Record<string, unknown>;

const tools = [
  {
    name: "search_dota_data",
    description:
      "Search Dota 2 heroes, abilities, items, and derived semantic documents by natural-language gameplay intent.",
    inputSchema: {
      type: "object",
      properties: {
        query: {
          type: "string",
          description: "Search query, for example 'how to make Pudge fat' or 'items that reposition allies'."
        },
        entityTypes: {
          type: "array",
          items: { type: "string", enum: ["hero", "ability", "item"] },
          description: "Optional entity filters. Omit to search all entity types."
        },
        limit: {
          type: "number",
          minimum: 1,
          maximum: 50,
          description: "Maximum number of matches to return."
        }
      },
      required: ["query"]
    },
    annotations: {
      readOnlyHint: true,
      idempotentHint: true
    }
  },
  {
    name: "get_dota_entity",
    description: "Fetch one hero, ability, or item by entity type and numeric ID.",
    inputSchema: {
      type: "object",
      properties: {
        entityType: { type: "string", enum: ["hero", "ability", "item"] },
        entityId: { type: "number", minimum: 1 }
      },
      required: ["entityType", "entityId"]
    },
    annotations: {
      readOnlyHint: true,
      idempotentHint: true
    }
  },
  {
    name: "get_dota_stats",
    description: "Return dataset counts, patch metadata, and top derived capability labels.",
    inputSchema: {
      type: "object",
      properties: {}
    },
    annotations: {
      readOnlyHint: true,
      idempotentHint: true
    }
  }
];

export async function GET() {
  return NextResponse.json({
    name: "dota2-data-search",
    protocol: "mcp",
    endpoint: "/mcp",
    transport: "streamable-http",
    protocolVersion: PROTOCOL_VERSION,
    supportedProtocolVersions: SUPPORTED_PROTOCOLS,
    tools: tools.map(({ name, description }) => ({ name, description }))
  });
}

export async function POST(request: NextRequest) {
  let message: JsonRpcRequest;
  try {
    message = (await request.json()) as JsonRpcRequest;
  } catch {
    return jsonRpcResponse(null, undefined, {
      code: -32700,
      message: "Parse error"
    });
  }

  if (!message || message.jsonrpc !== "2.0" || typeof message.method !== "string") {
    return jsonRpcResponse(message?.id ?? null, undefined, {
      code: -32600,
      message: "Invalid JSON-RPC request"
    });
  }

  const headerError = validateMcpHeaders(request, message);
  if (headerError) {
    return jsonRpcResponse(message.id ?? null, undefined, headerError, 400);
  }

  try {
    switch (message.method) {
      case "server/discover":
        return jsonRpcResponse(message.id, {
          protocolVersions: SUPPORTED_PROTOCOLS,
          capabilities: serverCapabilities(),
          serverInfo: serverInfo()
        });
      case "initialize":
        return jsonRpcResponse(message.id, {
          protocolVersion: negotiateProtocol(message.params),
          capabilities: serverCapabilities(),
          serverInfo: serverInfo(),
          instructions:
            "Use search_dota_data for fuzzy Dota 2 gameplay discovery, then get_dota_entity for exact entity details."
        });
      case "notifications/initialized":
      case "notifications/cancelled":
        return new NextResponse(null, { status: 202 });
      case "ping":
        return jsonRpcResponse(message.id, {});
      case "tools/list":
        return jsonRpcResponse(message.id, { tools });
      case "tools/call":
        return jsonRpcResponse(message.id, await callTool(message.params));
      case "resources/list":
        return jsonRpcResponse(message.id, { resources: listResources() });
      case "resources/read":
        return jsonRpcResponse(message.id, readResource(message.params));
      default:
        return jsonRpcResponse(
          message.id,
          undefined,
          { code: -32601, message: `Method not found: ${message.method}` },
          404
        );
    }
  } catch (error) {
    return jsonRpcResponse(message.id, undefined, {
      code: -32603,
      message: error instanceof Error ? error.message : "Internal error"
    });
  }
}

function callTool(params: Record<string, unknown> | undefined) {
  const name = typeof params?.name === "string" ? params.name : "";
  const args = readArguments(params?.arguments);

  if (name === "search_dota_data") {
    const query = stringArg(args, "query");
    const entityTypes = entityTypeArrayArg(args.entityTypes);
    const limit = numberArg(args, "limit", 12);
    const results = formatSearchHits(searchDocuments(getData().semanticDocuments, query, entityTypes, limit));
    return toolJson({
      query,
      entityTypes,
      count: results.length,
      results
    });
  }

  if (name === "get_dota_entity") {
    const entityType = entityTypeArg(args.entityType);
    const entityId = numberArg(args, "entityId");
    const entity = getEntity(entityType, entityId);
    if (!entity) {
      throw new Error(`No ${entityType} found with id ${entityId}.`);
    }
    const documents = formatEntityDocuments(
      getData().semanticDocuments.filter(
        (document) => document.entityType === entityType && document.entityId === entityId
      )
    );
    return toolJson({ entityType, entity, documents });
  }

  if (name === "get_dota_stats") {
    const data = getData();
    return toolJson({
      generatedAt: data.generatedAt,
      metadata: data.metadata,
      documents: data.semanticDocuments.length,
      topHeroCapabilities: data.heroCapabilities.slice(0, 16),
      topItemCapabilities: data.itemCapabilities.slice(0, 16)
    });
  }

  throw new Error(`Unknown tool: ${name}`);
}

function formatSearchHits(hits: SearchHit[]) {
  return hits.map((hit) => ({
    name: hit.title,
    entityType: hit.entityType,
    entityId: hit.entityId,
    roles: stringArrayMetadata(hit.metadata.roles),
    attribute: stringMetadata(hit.metadata.primary_attribute),
    attackType: stringMetadata(hit.metadata.attack_type),
    capabilities: stringArrayMetadata(hit.metadata.capabilities),
    summary: hit.summaryText,
    score: hit.score,
    matchedTerms: hit.matchedTerms
  }));
}

function formatEntityDocuments(documents: SemanticDocument[]) {
  return documents.map((document) => ({
    documentKind: document.documentKind,
    title: document.title,
    summary: document.summaryText
  }));
}

function readResource(params: Record<string, unknown> | undefined) {
  const uri = typeof params?.uri === "string" ? params.uri : "";
  const data = getData();

  if (uri === "dota2-data://schema/overview") {
    return {
      contents: [
        {
          uri,
          mimeType: "text/markdown",
          text: [
            "# Dota 2 Data Search",
            "",
            `Patch: ${data.metadata.patch ?? "unknown"}`,
            `Heroes: ${data.metadata.heroCount}`,
            `Abilities: ${data.metadata.abilityCount}`,
            `Items: ${data.metadata.itemCount}`,
            `Search documents: ${data.semanticDocuments.length}`,
            "",
            "Available MCP tools: search_dota_data, get_dota_entity, get_dota_stats."
          ].join("\n")
        }
      ]
    };
  }

  if (uri === "dota2-data://recipes/query-examples") {
    return {
      contents: [
        {
          uri,
          mimeType: "text/markdown",
          text: [
            "# Query Examples",
            "",
            "- `how to make Pudge fat`",
            "- `heroes that buff ally attack speed`",
            "- `items that help reposition teammates`",
            "- `abilities that stun enemies`"
          ].join("\n")
        }
      ]
    };
  }

  throw new Error(`Unknown resource URI: ${uri}`);
}

function listResources() {
  return [
    {
      uri: "dota2-data://schema/overview",
      name: "Dota 2 Data Overview",
      description: "Patch metadata, counts, and MCP usage guidance.",
      mimeType: "text/markdown"
    },
    {
      uri: "dota2-data://recipes/query-examples",
      name: "Dota 2 Query Examples",
      description: "Natural-language examples for the Dota search tool.",
      mimeType: "text/markdown"
    }
  ];
}

function serverCapabilities() {
  return {
    tools: { listChanged: false },
    resources: { subscribe: false, listChanged: false }
  };
}

function serverInfo() {
  return {
    name: "dota2-data-search",
    version: "1.0.0"
  };
}

function negotiateProtocol(params: Record<string, unknown> | undefined) {
  const requested = typeof params?.protocolVersion === "string" ? params.protocolVersion : PROTOCOL_VERSION;
  return SUPPORTED_PROTOCOLS.includes(requested) ? requested : PROTOCOL_VERSION;
}

function validateMcpHeaders(request: NextRequest, message: JsonRpcRequest) {
  const methodHeader = request.headers.get("mcp-method");
  if (methodHeader && methodHeader !== message.method) {
    return {
      code: -32001,
      message: `Header mismatch: Mcp-Method '${methodHeader}' does not match '${message.method}'.`
    };
  }

  const nameHeader = request.headers.get("mcp-name");
  const bodyName = readHeaderName(message);
  if (nameHeader && bodyName && nameHeader !== bodyName) {
    return {
      code: -32001,
      message: `Header mismatch: Mcp-Name '${nameHeader}' does not match '${bodyName}'.`
    };
  }

  return null;
}

function readHeaderName(message: JsonRpcRequest) {
  if (message.method === "tools/call" && typeof message.params?.name === "string") {
    return message.params.name;
  }
  if (message.method === "resources/read" && typeof message.params?.uri === "string") {
    return message.params.uri;
  }
  return null;
}

function jsonRpcResponse(
  id: JsonRpcRequest["id"] | null | undefined,
  result?: unknown,
  error?: { code: number; message: string },
  status = 200
) {
  return NextResponse.json(
    {
      jsonrpc: "2.0",
      id: id ?? null,
      ...(error ? { error } : { result })
    },
    { status }
  );
}

function toolJson(payload: Record<string, unknown>) {
  return {
    content: [
      {
        type: "text",
        text: JSON.stringify(payload)
      }
    ],
    structuredContent: payload,
    isError: false
  };
}

function stringMetadata(input: unknown) {
  return typeof input === "string" ? input : null;
}

function stringArrayMetadata(input: unknown) {
  return Array.isArray(input) ? input.filter((value): value is string => typeof value === "string") : [];
}

function readArguments(input: unknown): ToolCallArguments {
  if (input && typeof input === "object" && !Array.isArray(input)) {
    return input as ToolCallArguments;
  }
  return {};
}

function stringArg(args: ToolCallArguments, key: string): string {
  const value = args[key];
  if (typeof value !== "string" || !value.trim()) {
    throw new Error(`Argument '${key}' must be a non-empty string.`);
  }
  return value.trim();
}

function numberArg(args: ToolCallArguments, key: string, fallback?: number): number {
  const value = args[key];
  if (value === undefined && fallback !== undefined) {
    return fallback;
  }
  if (typeof value !== "number" || !Number.isFinite(value)) {
    throw new Error(`Argument '${key}' must be a number.`);
  }
  return Math.trunc(value);
}

function entityTypeArrayArg(input: unknown): EntityType[] {
  if (!Array.isArray(input)) {
    return ["hero", "ability", "item"];
  }
  const parsed = input.filter((value): value is EntityType => ENTITY_TYPES.has(value as EntityType));
  return parsed.length > 0 ? Array.from(new Set(parsed)) : ["hero", "ability", "item"];
}

function entityTypeArg(input: unknown): EntityType {
  if (ENTITY_TYPES.has(input as EntityType)) {
    return input as EntityType;
  }
  throw new Error("Argument 'entityType' must be one of hero, ability, item.");
}
