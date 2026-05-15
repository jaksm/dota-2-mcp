import type { EntityType, SearchHit, SemanticDocument } from "@/lib/types";

const STOPWORDS = new Set([
  "a",
  "an",
  "and",
  "abilities",
  "ability",
  "for",
  "help",
  "hero",
  "heroes",
  "how",
  "i",
  "item",
  "items",
  "me",
  "of",
  "that",
  "the",
  "their",
  "them",
  "what",
  "which",
  "who",
  "with"
]);

const EXPANSIONS: Record<string, string[]> = {
  ally: ["ally", "allies", "teammate", "teammates", "friendly"],
  allies: ["ally", "allies", "teammate", "teammates", "friendly"],
  teammate: ["ally", "allies", "teammate", "teammates", "friendly"],
  teammates: ["ally", "allies", "teammate", "teammates", "friendly"],
  reposition: ["reposition", "repositioning", "mobility", "movement", "forced", "push"],
  repositioning: ["reposition", "repositioning", "mobility", "movement", "forced", "push"],
  stun: ["stun", "stuns", "disable", "disables", "hard"],
  stuns: ["stun", "stuns", "disable", "disables", "hard"],
  tanky: ["tanky", "health", "armor", "resist", "barrier", "shield"],
  fat: ["fat", "health", "strength", "max", "stacking", "durable"],
  heal: ["heal", "healing", "restore", "regeneration", "regen"]
};

export function tokenizeQuery(input: string): string[] {
  const rawTokens = input.toLowerCase().match(/[a-z0-9_]{2,}/g) ?? [];
  const seen = new Set<string>();
  const tokens: string[] = [];

  for (const token of rawTokens) {
    const expanded = EXPANSIONS[token] ?? [token];
    for (const value of expanded) {
      if (STOPWORDS.has(value) || seen.has(value)) {
        continue;
      }
      seen.add(value);
      tokens.push(value);
      if (tokens.length >= 16) {
        return tokens;
      }
    }
  }

  return tokens;
}

export function searchDocuments(
  documents: SemanticDocument[],
  query: string,
  entityTypes: EntityType[] = ["hero", "ability", "item"],
  limit = 12
): SearchHit[] {
  const tokens = tokenizeQuery(query);
  const normalizedEntityTypes = new Set(entityTypes);
  const cleanQuery = query.trim().toLowerCase();

  if (!cleanQuery || tokens.length === 0) {
    return [];
  }

  return documents
    .filter((document) => normalizedEntityTypes.has(document.entityType))
    .map((document) => scoreDocument(document, tokens, cleanQuery))
    .filter((hit) => hit.score > 0)
    .sort((left, right) => right.score - left.score || left.title.localeCompare(right.title))
    .slice(0, Math.max(1, Math.min(limit, 50)));
}

function scoreDocument(document: SemanticDocument, tokens: string[], cleanQuery: string): SearchHit {
  const title = document.title.toLowerCase();
  const summary = document.summaryText.toLowerCase();
  const content = document.contentText.toLowerCase();
  const metadataText = JSON.stringify(document.metadata).toLowerCase();
  const matchedTerms: string[] = [];
  let score = 0;

  if (title === cleanQuery) {
    score += 120;
  } else if (title.includes(cleanQuery)) {
    score += 70;
  }

  for (const token of tokens) {
    let tokenScore = 0;
    if (title.includes(token)) {
      tokenScore += 18;
    }
    if (summary.includes(token)) {
      tokenScore += 9;
    }
    if (metadataText.includes(token)) {
      tokenScore += 6;
    }
    const contentHits = countOccurrences(content, token);
    if (contentHits > 0) {
      tokenScore += Math.min(12, contentHits * 2);
    }
    if (tokenScore > 0) {
      matchedTerms.push(token);
      score += tokenScore;
    }
  }

  const coverage = matchedTerms.length / tokens.length;
  score += coverage * 25;

  return {
    semanticDocumentId: document.id,
    entityType: document.entityType,
    entityId: document.entityId,
    documentKind: document.documentKind,
    title: document.title,
    summaryText: document.summaryText,
    internalName: readInternalName(document.metadata),
    metadata: document.metadata,
    previewText: previewText(document.contentText),
    lookupPath: `/api/entities/${document.entityType}/${document.entityId}`,
    score: Number(score.toFixed(3)),
    matchedTerms
  };
}

function countOccurrences(input: string, token: string): number {
  let count = 0;
  let offset = input.indexOf(token);
  while (offset !== -1 && count < 8) {
    count += 1;
    offset = input.indexOf(token, offset + token.length);
  }
  return count;
}

function previewText(input: string, length = 220): string {
  const compact = input.replace(/\s+/g, " ").trim();
  if (compact.length <= length) {
    return compact;
  }
  return `${compact.slice(0, length - 1).trim()}...`;
}

function readInternalName(metadata: Record<string, unknown>): string | null {
  const value = metadata.internal_name;
  return typeof value === "string" ? value : null;
}
