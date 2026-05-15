from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class HeroRecord:
    id: int
    internal_name: str
    name: str
    primary_attribute: str | None
    attack_type: str | None
    roles: str | None
    base_str: int | None
    str_gain: float | None
    base_agi: int | None
    agi_gain: float | None
    base_int: int | None
    int_gain: float | None
    base_health: int | None
    base_mana: int | None
    base_armor: float | None
    base_attack_min: int | None
    base_attack_max: int | None
    attack_range: int | None
    base_attack_speed: int | None
    move_speed: int | None
    turn_rate: float | None
    vision_day: int | None
    vision_night: int | None
    cm_enabled: int
    legs: int | None
    raw_kv_json: str
    raw_loc_json: str


@dataclass(slots=True)
class AbilityRecord:
    id: int
    internal_name: str
    name: str
    description: str | None
    behavior: str | None
    target_team: str | None
    target_type: str | None
    damage_type: str | None
    spell_immunity: str | None
    dispellable: str | None
    cast_range: str | None
    cast_point: str | None
    cooldown: str | None
    mana_cost: str | None
    is_innate: int
    is_ultimate: int
    has_shard: int
    has_scepter: int
    raw_kv_json: str
    raw_loc_json: str


@dataclass(slots=True)
class AbilitySpecialValueRecord:
    ability_id: int
    key: str
    value_text: str
    is_percentage: int


@dataclass(slots=True)
class HeroAbilityRecord:
    hero_id: int
    ability_id: int
    slot: int


@dataclass(slots=True)
class ItemRecord:
    id: int
    internal_name: str
    name: str
    description: str | None
    cost: int
    is_purchasable: int
    is_recipe: int
    is_neutral: int
    quality: str | None
    tier: int | None
    behavior: str | None
    target_team: str | None
    damage_type: str | None
    cooldown: str | None
    mana_cost: str | None
    cast_range: str | None
    raw_kv_json: str
    raw_loc_json: str


@dataclass(slots=True)
class ItemSpecialValueRecord:
    item_id: int
    key: str
    value_text: str


@dataclass(slots=True)
class ItemComponentRecord:
    item_id: int
    component_id: int
    sort_order: int
    recipe_key: str | None


@dataclass(slots=True)
class ItemRecipeRecord:
    valve_id: int | None
    internal_name: str
    name: str
    description: str | None
    result_internal_name: str | None
    raw_kv_json: str
    raw_loc_json: str


@dataclass(slots=True)
class AbilityFlagRecord:
    ability_id: int
    flag_type: str
    flag_value: str


@dataclass(slots=True)
class AbilityLevelValueRecord:
    ability_id: int
    value_key: str
    level: int
    value_numeric: float | None
    value_text: str
    source_kind: str
    raw_path: str


@dataclass(slots=True)
class ItemLevelValueRecord:
    item_id: int
    value_key: str
    level: int
    value_numeric: float | None
    value_text: str
    source_kind: str
    raw_path: str


@dataclass(slots=True)
class HeroRoleRecord:
    hero_id: int
    role: str


@dataclass(slots=True)
class AbilityUpgradeRecord:
    ability_id: int
    upgrade_source: str
    affected_key: str | None
    delta_text: str | None
    raw_reference: str
    source_path: str


@dataclass(slots=True)
class ItemBuildClosureRecord:
    item_id: int
    component_id: int
    depth: int
    recipe_key: str | None


@dataclass(slots=True)
class ItemOwnerStatRecord:
    item_id: int
    stat: str
    value_key: str
    value_text: str
    value_numeric: float | None
    is_percentage: int
    derivation_rule: str


@dataclass(slots=True)
class EntityAliasRecord:
    entity_type: str
    entity_id: int
    alias: str
    source: str


@dataclass(slots=True)
class HeroKitRecord:
    hero_id: int
    ability_order_json: str
    kit_json: str
    summary_text: str


@dataclass(slots=True)
class SemanticDocumentRecord:
    entity_type: str
    entity_id: int
    document_kind: str
    title: str
    summary_text: str
    content_text: str
    metadata_json: str
    source_hash: str


@dataclass(slots=True)
class AbilityEffectRecord:
    ability_id: int
    subject: str
    effect_domain: str
    direction: str
    value_key: str | None
    value_text: str | None
    condition_text: str | None
    derivation_rule: str
    confidence: float


@dataclass(slots=True)
class ItemEffectRecord:
    item_id: int
    subject: str
    effect_domain: str
    direction: str
    value_key: str | None
    value_text: str | None
    condition_text: str | None
    derivation_rule: str
    confidence: float


@dataclass(slots=True)
class HeroCapabilityRecord:
    hero_id: int
    capability: str
    source_ability_id: int
    confidence: float
    derivation_rule: str


@dataclass(slots=True)
class ItemCapabilityRecord:
    item_id: int
    capability: str
    confidence: float
    derivation_rule: str


@dataclass(slots=True)
class AbilityRelationshipRecord:
    ability_id: int
    relation_type: str
    source_subject: str
    target_subject: str
    derivation_rule: str
    confidence: float


@dataclass(slots=True)
class AuraRecord:
    source_type: str
    source_id: int
    affects: str
    radius_value_text: str | None
    effect_domain: str
    value_key: str | None
    value_text: str | None
    derivation_rule: str
    confidence: float


@dataclass(slots=True)
class SummonRecord:
    ability_id: int
    summoned_unit_name: str
    count_text: str | None
    duration_text: str | None
    controllable: int | None
    raw_reference: str
    confidence: float


@dataclass(slots=True)
class HeroScalingRuleRecord:
    hero_id: int
    ability_id: int
    scaling_kind: str
    source: str
    target_stat: str
    value_key: str | None
    coefficient_text: str | None
    condition_text: str | None
    is_permanent: int
    derivation_rule: str
    confidence: float


@dataclass(slots=True)
class DerivedRecords:
    ability_flags: list[AbilityFlagRecord]
    ability_level_values: list[AbilityLevelValueRecord]
    item_level_values: list[ItemLevelValueRecord]
    hero_roles: list[HeroRoleRecord]
    ability_upgrades: list[AbilityUpgradeRecord]
    item_build_closure: list[ItemBuildClosureRecord]
    item_owner_stats: list[ItemOwnerStatRecord]
    entity_aliases: list[EntityAliasRecord]
    hero_kits: list[HeroKitRecord]
    semantic_documents: list[SemanticDocumentRecord]
    ability_effects: list[AbilityEffectRecord]
    item_effects: list[ItemEffectRecord]
    hero_capabilities: list[HeroCapabilityRecord]
    item_capabilities: list[ItemCapabilityRecord]
    hero_scaling_rules: list[HeroScalingRuleRecord]
    ability_relationships: list[AbilityRelationshipRecord]
    auras: list[AuraRecord]
    summons: list[SummonRecord]
