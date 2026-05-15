export type EntityType = "hero" | "ability" | "item";

export type DotaMetadata = {
  extractedAt: string;
  patch: string | null;
  heroCount: number;
  abilityCount: number;
  itemCount: number;
};

export type Hero = {
  id: number;
  internalName: string;
  name: string;
  primaryAttribute: string | null;
  attackType: string | null;
  roles: string[];
  baseStr: number | null;
  strGain: number | null;
  baseAgi: number | null;
  agiGain: number | null;
  baseInt: number | null;
  intGain: number | null;
  baseArmor: number | null;
  baseAttackMin: number | null;
  baseAttackMax: number | null;
  attackRange: number | null;
  moveSpeed: number | null;
};

export type Ability = {
  id: number;
  internalName: string;
  name: string;
  description: string | null;
  behavior: string | null;
  targetTeam: string | null;
  targetType: string | null;
  damageType: string | null;
  cooldown: string | null;
  manaCost: string | null;
  castRange: string | null;
  isInnate: boolean;
  isUltimate: boolean;
  hasShard: boolean;
  hasScepter: boolean;
};

export type Item = {
  id: number;
  internalName: string;
  name: string;
  description: string | null;
  cost: number;
  isPurchasable: boolean;
  isRecipe: boolean;
  isNeutral: boolean;
  quality: string | null;
  tier: number | null;
  behavior: string | null;
  cooldown: string | null;
  manaCost: string | null;
  castRange: string | null;
};

export type CapabilityStat = {
  capability: string;
  count: number;
};

export type SemanticDocument = {
  id: number;
  entityType: EntityType;
  entityId: number;
  documentKind: string;
  title: string;
  summaryText: string;
  contentText: string;
  metadata: Record<string, unknown>;
};

export type SearchHit = {
  semanticDocumentId: number;
  entityType: EntityType;
  entityId: number;
  documentKind: string;
  title: string;
  summaryText: string;
  internalName: string | null;
  metadata: Record<string, unknown>;
  previewText: string;
  lookupPath: string;
  score: number;
  matchedTerms: string[];
};

export type DotaDataBundle = {
  generatedAt: string;
  metadata: DotaMetadata;
  heroes: Hero[];
  abilities: Ability[];
  items: Item[];
  semanticDocuments: SemanticDocument[];
  heroCapabilities: CapabilityStat[];
  itemCapabilities: CapabilityStat[];
};
