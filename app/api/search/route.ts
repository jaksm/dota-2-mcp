import { NextRequest, NextResponse } from "next/server";
import { getData } from "@/lib/data";
import { searchDocuments } from "@/lib/search";
import type { EntityType } from "@/lib/types";

export const runtime = "nodejs";

const ENTITY_TYPES = new Set<EntityType>(["hero", "ability", "item"]);

export async function GET(request: NextRequest) {
  const params = request.nextUrl.searchParams;
  const query = params.get("q")?.trim() ?? "";
  const limit = Number(params.get("limit") ?? 12);
  const entityTypes = parseEntityTypes(params.get("types"));

  if (!query) {
    return NextResponse.json(
      {
        query,
        hits: [],
        error: "Add a non-empty q query parameter."
      },
      { status: 400 }
    );
  }

  const data = getData();
  const hits = searchDocuments(data.semanticDocuments, query, entityTypes, limit);

  return NextResponse.json({
    query,
    entityTypes,
    count: hits.length,
    hits
  });
}

function parseEntityTypes(input: string | null): EntityType[] {
  if (!input) {
    return ["hero", "ability", "item"];
  }

  const parsed = input
    .split(",")
    .map((value) => value.trim())
    .filter((value): value is EntityType => ENTITY_TYPES.has(value as EntityType));

  return parsed.length > 0 ? Array.from(new Set(parsed)) : ["hero", "ability", "item"];
}
