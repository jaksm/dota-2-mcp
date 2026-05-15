import data from "@/data/dota-data.json";
import type { DotaDataBundle, EntityType } from "@/lib/types";

const bundle = data as DotaDataBundle;

export function getData(): DotaDataBundle {
  return bundle;
}

export function getEntity(entityType: EntityType, entityId: number) {
  if (entityType === "hero") {
    return bundle.heroes.find((hero) => hero.id === entityId) ?? null;
  }
  if (entityType === "ability") {
    return bundle.abilities.find((ability) => ability.id === entityId) ?? null;
  }
  return bundle.items.find((item) => item.id === entityId) ?? null;
}
