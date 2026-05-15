import { NextResponse } from "next/server";
import { getData, getEntity } from "@/lib/data";
import type { EntityType } from "@/lib/types";

export const runtime = "nodejs";

type RouteContext = {
  params: Promise<{
    entityType: string;
    entityId: string;
  }>;
};

const ENTITY_TYPES = new Set<EntityType>(["hero", "ability", "item"]);

export async function GET(_request: Request, context: RouteContext) {
  const params = await context.params;
  const entityType = params.entityType;
  const entityId = Number(params.entityId);

  if (!ENTITY_TYPES.has(entityType as EntityType) || !Number.isInteger(entityId)) {
    return NextResponse.json({ error: "Unknown entity." }, { status: 404 });
  }

  const typedEntityType = entityType as EntityType;
  const entity = getEntity(typedEntityType, entityId);
  if (!entity) {
    return NextResponse.json({ error: "Entity not found." }, { status: 404 });
  }

  const documents = getData().semanticDocuments.filter(
    (document) => document.entityType === typedEntityType && document.entityId === entityId
  );

  return NextResponse.json({
    entityType: typedEntityType,
    entity,
    documents
  });
}
