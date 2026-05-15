import { execFileSync } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";

const root = process.cwd();
const dbPath = process.env.DOTA2_DB_PATH ?? path.join(root, "dota2.db");
const outPath = path.join(root, "data", "dota-data.json");

if (!existsSync(dbPath)) {
  if (existsSync(outPath)) {
    console.log(`No SQLite database found at ${dbPath}; keeping existing ${outPath}.`);
    process.exit(0);
  }

  throw new Error(
    `No SQLite database found at ${dbPath}. Run the extractor locally or set DOTA2_DB_PATH before exporting data.`
  );
}

const query = (sql) => {
  const output = execFileSync("sqlite3", ["-json", dbPath, sql], {
    encoding: "utf8",
    maxBuffer: 64 * 1024 * 1024
  });
  return JSON.parse(output || "[]");
};

const metadataRow = query(`
  SELECT extracted_at, dota_patch, hero_count, ability_count, item_count
  FROM metadata
  WHERE id = 1
`)[0];

if (!metadataRow) {
  throw new Error("The SQLite database is missing metadata row id=1.");
}

const heroes = query(`
  SELECT
    id, internal_name, name, primary_attribute, attack_type, roles,
    base_str, str_gain, base_agi, agi_gain, base_int, int_gain,
    base_armor, base_attack_min, base_attack_max, attack_range, move_speed
  FROM heroes
  ORDER BY name
`).map(toHero);

const abilities = query(`
  SELECT
    id, internal_name, name, description, behavior, target_team, target_type,
    damage_type, cooldown, mana_cost, cast_range, is_innate, is_ultimate,
    has_shard, has_scepter
  FROM abilities
  ORDER BY name
`).map(toAbility);

const items = query(`
  SELECT
    id, internal_name, name, description, cost, is_purchasable, is_recipe,
    is_neutral, quality, tier, behavior, cooldown, mana_cost, cast_range
  FROM items
  ORDER BY name
`).map(toItem);

const semanticDocuments = query(`
  SELECT
    id, entity_type, entity_id, document_kind, title, summary_text,
    content_text, metadata_json
  FROM semantic_documents
  ORDER BY id
`).map(toSemanticDocument);

const heroCapabilities = query(`
  SELECT capability, COUNT(*) AS count
  FROM hero_capabilities
  GROUP BY capability
  ORDER BY count DESC, capability
`);

const itemCapabilities = query(`
  SELECT capability, COUNT(*) AS count
  FROM item_capabilities
  GROUP BY capability
  ORDER BY count DESC, capability
`);

const bundle = {
  generatedAt: new Date().toISOString(),
  metadata: {
    extractedAt: metadataRow.extracted_at,
    patch: metadataRow.dota_patch,
    heroCount: metadataRow.hero_count,
    abilityCount: metadataRow.ability_count,
    itemCount: metadataRow.item_count
  },
  heroes,
  abilities,
  items,
  semanticDocuments,
  heroCapabilities,
  itemCapabilities
};

mkdirSync(path.dirname(outPath), { recursive: true });
writeFileSync(outPath, `${JSON.stringify(bundle, null, 2)}\n`);

const sizeKb = Math.round(readFileSync(outPath).byteLength / 1024);
console.log(`Exported ${semanticDocuments.length} searchable documents to ${outPath} (${sizeKb} KB).`);

function toHero(row) {
  return {
    id: numberValue(row.id) ?? 0,
    internalName: stringValue(row.internal_name) ?? "",
    name: stringValue(row.name) ?? "",
    primaryAttribute: stringValue(row.primary_attribute),
    attackType: stringValue(row.attack_type),
    roles: splitCsv(stringValue(row.roles)),
    baseStr: numberValue(row.base_str),
    strGain: numberValue(row.str_gain),
    baseAgi: numberValue(row.base_agi),
    agiGain: numberValue(row.agi_gain),
    baseInt: numberValue(row.base_int),
    intGain: numberValue(row.int_gain),
    baseArmor: numberValue(row.base_armor),
    baseAttackMin: numberValue(row.base_attack_min),
    baseAttackMax: numberValue(row.base_attack_max),
    attackRange: numberValue(row.attack_range),
    moveSpeed: numberValue(row.move_speed)
  };
}

function toAbility(row) {
  return {
    id: numberValue(row.id) ?? 0,
    internalName: stringValue(row.internal_name) ?? "",
    name: stringValue(row.name) ?? "",
    description: stringValue(row.description),
    behavior: stringValue(row.behavior),
    targetTeam: stringValue(row.target_team),
    targetType: stringValue(row.target_type),
    damageType: stringValue(row.damage_type),
    cooldown: stringValue(row.cooldown),
    manaCost: stringValue(row.mana_cost),
    castRange: stringValue(row.cast_range),
    isInnate: booleanValue(row.is_innate),
    isUltimate: booleanValue(row.is_ultimate),
    hasShard: booleanValue(row.has_shard),
    hasScepter: booleanValue(row.has_scepter)
  };
}

function toItem(row) {
  return {
    id: numberValue(row.id) ?? 0,
    internalName: stringValue(row.internal_name) ?? "",
    name: stringValue(row.name) ?? "",
    description: stringValue(row.description),
    cost: numberValue(row.cost) ?? 0,
    isPurchasable: booleanValue(row.is_purchasable),
    isRecipe: booleanValue(row.is_recipe),
    isNeutral: booleanValue(row.is_neutral),
    quality: stringValue(row.quality),
    tier: numberValue(row.tier),
    behavior: stringValue(row.behavior),
    cooldown: stringValue(row.cooldown),
    manaCost: stringValue(row.mana_cost),
    castRange: stringValue(row.cast_range)
  };
}

function toSemanticDocument(row) {
  const rawMetadata = stringValue(row.metadata_json) ?? "{}";
  return {
    id: numberValue(row.id) ?? 0,
    entityType: parseEntityType(row.entity_type),
    entityId: numberValue(row.entity_id) ?? 0,
    documentKind: stringValue(row.document_kind) ?? "",
    title: stringValue(row.title) ?? "",
    summaryText: stringValue(row.summary_text) ?? "",
    contentText: stringValue(row.content_text) ?? "",
    metadata: JSON.parse(rawMetadata)
  };
}

function parseEntityType(input) {
  if (input === "hero" || input === "ability" || input === "item") {
    return input;
  }
  throw new Error(`Unknown semantic entity type: ${String(input)}`);
}

function stringValue(input) {
  return typeof input === "string" ? input : null;
}

function numberValue(input) {
  return typeof input === "number" ? input : null;
}

function booleanValue(input) {
  return input === 1 || input === true;
}

function splitCsv(input) {
  return (input ?? "")
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);
}
