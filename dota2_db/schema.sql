DROP TABLE IF EXISTS summons;
DROP TABLE IF EXISTS auras;
DROP TABLE IF EXISTS ability_relationships;
DROP TABLE IF EXISTS hero_scaling_rules;
DROP TABLE IF EXISTS item_capabilities;
DROP TABLE IF EXISTS hero_capabilities;
DROP TABLE IF EXISTS item_effects;
DROP TABLE IF EXISTS ability_effects;
DROP TABLE IF EXISTS hero_kits;
DROP TABLE IF EXISTS entity_aliases;
DROP TABLE IF EXISTS item_owner_stats;
DROP TABLE IF EXISTS item_build_closure;
DROP TABLE IF EXISTS ability_upgrades;
DROP TABLE IF EXISTS hero_roles;
DROP TABLE IF EXISTS item_level_values;
DROP TABLE IF EXISTS ability_level_values;
DROP TABLE IF EXISTS ability_flags;
DROP TABLE IF EXISTS semantic_documents;
DROP TABLE IF EXISTS metadata;
DROP TABLE IF EXISTS item_components;
DROP TABLE IF EXISTS item_special_values;
DROP TABLE IF EXISTS item_recipes;
DROP TABLE IF EXISTS hero_abilities;
DROP TABLE IF EXISTS ability_special_values;
DROP TABLE IF EXISTS items;
DROP TABLE IF EXISTS abilities;
DROP TABLE IF EXISTS heroes;

CREATE TABLE heroes (
    id INTEGER PRIMARY KEY,
    internal_name TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    primary_attribute TEXT,
    attack_type TEXT,
    roles TEXT,
    base_str INTEGER,
    str_gain REAL,
    base_agi INTEGER,
    agi_gain REAL,
    base_int INTEGER,
    int_gain REAL,
    base_health INTEGER,
    base_mana INTEGER,
    base_armor REAL,
    base_attack_min INTEGER,
    base_attack_max INTEGER,
    attack_range INTEGER,
    base_attack_speed INTEGER,
    move_speed INTEGER,
    turn_rate REAL,
    vision_day INTEGER,
    vision_night INTEGER,
    cm_enabled INTEGER NOT NULL,
    legs INTEGER,
    raw_kv_json TEXT NOT NULL,
    raw_loc_json TEXT NOT NULL
);

CREATE TABLE abilities (
    id INTEGER PRIMARY KEY,
    internal_name TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    description TEXT,
    behavior TEXT,
    target_team TEXT,
    target_type TEXT,
    damage_type TEXT,
    spell_immunity TEXT,
    dispellable TEXT,
    cast_range TEXT,
    cast_point TEXT,
    cooldown TEXT,
    mana_cost TEXT,
    is_innate INTEGER NOT NULL,
    is_ultimate INTEGER NOT NULL,
    has_shard INTEGER NOT NULL,
    has_scepter INTEGER NOT NULL,
    raw_kv_json TEXT NOT NULL,
    raw_loc_json TEXT NOT NULL
);

CREATE TABLE ability_special_values (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ability_id INTEGER NOT NULL,
    key TEXT NOT NULL,
    value_text TEXT NOT NULL,
    is_percentage INTEGER NOT NULL,
    FOREIGN KEY (ability_id) REFERENCES abilities(id)
);

CREATE TABLE hero_abilities (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    hero_id INTEGER NOT NULL,
    ability_id INTEGER NOT NULL,
    slot INTEGER NOT NULL,
    FOREIGN KEY (hero_id) REFERENCES heroes(id),
    FOREIGN KEY (ability_id) REFERENCES abilities(id)
);

CREATE TABLE items (
    id INTEGER PRIMARY KEY,
    internal_name TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    description TEXT,
    cost INTEGER NOT NULL,
    is_purchasable INTEGER NOT NULL,
    is_recipe INTEGER NOT NULL,
    is_neutral INTEGER NOT NULL,
    quality TEXT,
    tier INTEGER,
    behavior TEXT,
    target_team TEXT,
    damage_type TEXT,
    cooldown TEXT,
    mana_cost TEXT,
    cast_range TEXT,
    raw_kv_json TEXT NOT NULL,
    raw_loc_json TEXT NOT NULL
);

CREATE TABLE item_special_values (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id INTEGER NOT NULL,
    key TEXT NOT NULL,
    value_text TEXT NOT NULL,
    FOREIGN KEY (item_id) REFERENCES items(id)
);

CREATE TABLE item_recipes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    valve_id INTEGER,
    internal_name TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    description TEXT,
    result_internal_name TEXT,
    raw_kv_json TEXT NOT NULL,
    raw_loc_json TEXT NOT NULL
);

CREATE TABLE item_components (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id INTEGER NOT NULL,
    component_id INTEGER NOT NULL,
    sort_order INTEGER NOT NULL,
    recipe_key TEXT,
    FOREIGN KEY (item_id) REFERENCES items(id),
    FOREIGN KEY (component_id) REFERENCES items(id)
);

CREATE TABLE ability_flags (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ability_id INTEGER NOT NULL,
    flag_type TEXT NOT NULL,
    flag_value TEXT NOT NULL,
    FOREIGN KEY (ability_id) REFERENCES abilities(id)
);

CREATE TABLE ability_level_values (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ability_id INTEGER NOT NULL,
    value_key TEXT NOT NULL,
    level INTEGER NOT NULL,
    value_numeric REAL,
    value_text TEXT NOT NULL,
    source_kind TEXT NOT NULL,
    raw_path TEXT NOT NULL,
    FOREIGN KEY (ability_id) REFERENCES abilities(id)
);

CREATE TABLE item_level_values (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id INTEGER NOT NULL,
    value_key TEXT NOT NULL,
    level INTEGER NOT NULL,
    value_numeric REAL,
    value_text TEXT NOT NULL,
    source_kind TEXT NOT NULL,
    raw_path TEXT NOT NULL,
    FOREIGN KEY (item_id) REFERENCES items(id)
);

CREATE TABLE hero_roles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    hero_id INTEGER NOT NULL,
    role TEXT NOT NULL,
    FOREIGN KEY (hero_id) REFERENCES heroes(id)
);

CREATE TABLE ability_upgrades (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ability_id INTEGER NOT NULL,
    upgrade_source TEXT NOT NULL,
    affected_key TEXT,
    delta_text TEXT,
    raw_reference TEXT NOT NULL,
    source_path TEXT NOT NULL,
    FOREIGN KEY (ability_id) REFERENCES abilities(id)
);

CREATE TABLE item_build_closure (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id INTEGER NOT NULL,
    component_id INTEGER NOT NULL,
    depth INTEGER NOT NULL,
    recipe_key TEXT,
    FOREIGN KEY (item_id) REFERENCES items(id),
    FOREIGN KEY (component_id) REFERENCES items(id)
);

CREATE TABLE item_owner_stats (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id INTEGER NOT NULL,
    stat TEXT NOT NULL,
    value_key TEXT NOT NULL,
    value_text TEXT NOT NULL,
    value_numeric REAL,
    is_percentage INTEGER NOT NULL,
    derivation_rule TEXT NOT NULL,
    FOREIGN KEY (item_id) REFERENCES items(id)
);

CREATE TABLE entity_aliases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    entity_type TEXT NOT NULL,
    entity_id INTEGER NOT NULL,
    alias TEXT NOT NULL,
    source TEXT NOT NULL
);

CREATE TABLE hero_kits (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    hero_id INTEGER NOT NULL UNIQUE,
    ability_order_json TEXT NOT NULL,
    kit_json TEXT NOT NULL,
    summary_text TEXT NOT NULL,
    FOREIGN KEY (hero_id) REFERENCES heroes(id)
);

CREATE TABLE semantic_documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    entity_type TEXT NOT NULL,
    entity_id INTEGER NOT NULL,
    document_kind TEXT NOT NULL,
    title TEXT NOT NULL,
    summary_text TEXT NOT NULL,
    content_text TEXT NOT NULL,
    metadata_json TEXT NOT NULL,
    source_hash TEXT NOT NULL,
    UNIQUE (entity_type, entity_id, document_kind)
);

CREATE TABLE ability_effects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ability_id INTEGER NOT NULL,
    subject TEXT NOT NULL,
    effect_domain TEXT NOT NULL,
    direction TEXT NOT NULL,
    value_key TEXT,
    value_text TEXT,
    condition_text TEXT,
    derivation_rule TEXT NOT NULL,
    confidence REAL NOT NULL,
    FOREIGN KEY (ability_id) REFERENCES abilities(id)
);

CREATE TABLE item_effects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id INTEGER NOT NULL,
    subject TEXT NOT NULL,
    effect_domain TEXT NOT NULL,
    direction TEXT NOT NULL,
    value_key TEXT,
    value_text TEXT,
    condition_text TEXT,
    derivation_rule TEXT NOT NULL,
    confidence REAL NOT NULL,
    FOREIGN KEY (item_id) REFERENCES items(id)
);

CREATE TABLE hero_capabilities (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    hero_id INTEGER NOT NULL,
    capability TEXT NOT NULL,
    source_ability_id INTEGER NOT NULL,
    confidence REAL NOT NULL,
    derivation_rule TEXT NOT NULL,
    FOREIGN KEY (hero_id) REFERENCES heroes(id),
    FOREIGN KEY (source_ability_id) REFERENCES abilities(id)
);

CREATE TABLE item_capabilities (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id INTEGER NOT NULL,
    capability TEXT NOT NULL,
    confidence REAL NOT NULL,
    derivation_rule TEXT NOT NULL,
    FOREIGN KEY (item_id) REFERENCES items(id)
);

CREATE TABLE hero_scaling_rules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    hero_id INTEGER NOT NULL,
    ability_id INTEGER NOT NULL,
    scaling_kind TEXT NOT NULL,
    source TEXT NOT NULL,
    target_stat TEXT NOT NULL,
    value_key TEXT,
    coefficient_text TEXT,
    condition_text TEXT,
    is_permanent INTEGER NOT NULL,
    derivation_rule TEXT NOT NULL,
    confidence REAL NOT NULL,
    FOREIGN KEY (hero_id) REFERENCES heroes(id),
    FOREIGN KEY (ability_id) REFERENCES abilities(id)
);

CREATE TABLE ability_relationships (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ability_id INTEGER NOT NULL,
    relation_type TEXT NOT NULL,
    source_subject TEXT NOT NULL,
    target_subject TEXT NOT NULL,
    derivation_rule TEXT NOT NULL,
    confidence REAL NOT NULL,
    FOREIGN KEY (ability_id) REFERENCES abilities(id)
);

CREATE TABLE auras (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_type TEXT NOT NULL,
    source_id INTEGER NOT NULL,
    affects TEXT NOT NULL,
    radius_value_text TEXT,
    effect_domain TEXT NOT NULL,
    value_key TEXT,
    value_text TEXT,
    derivation_rule TEXT NOT NULL,
    confidence REAL NOT NULL
);

CREATE TABLE summons (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ability_id INTEGER NOT NULL,
    summoned_unit_name TEXT NOT NULL,
    count_text TEXT,
    duration_text TEXT,
    controllable INTEGER,
    raw_reference TEXT NOT NULL,
    confidence REAL NOT NULL,
    FOREIGN KEY (ability_id) REFERENCES abilities(id)
);

CREATE TABLE metadata (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    extracted_at TEXT NOT NULL,
    dota_patch TEXT,
    vpk_path TEXT NOT NULL,
    hero_count INTEGER NOT NULL,
    ability_count INTEGER NOT NULL,
    item_count INTEGER NOT NULL
);

CREATE INDEX idx_heroes_name ON heroes(internal_name);
CREATE INDEX idx_heroes_primary_attr ON heroes(primary_attribute);
CREATE INDEX idx_abilities_name ON abilities(internal_name);
CREATE INDEX idx_hero_abilities_hero ON hero_abilities(hero_id);
CREATE INDEX idx_ability_special_hero ON ability_special_values(ability_id);
CREATE INDEX idx_items_name ON items(internal_name);
CREATE INDEX idx_item_components_item ON item_components(item_id);
CREATE INDEX idx_item_special_item ON item_special_values(item_id);
CREATE INDEX idx_item_recipes_name ON item_recipes(internal_name);

CREATE INDEX idx_ability_flags_ability ON ability_flags(ability_id);
CREATE INDEX idx_ability_flags_type_value ON ability_flags(flag_type, flag_value);
CREATE INDEX idx_ability_level_values_ability ON ability_level_values(ability_id);
CREATE INDEX idx_ability_level_values_key ON ability_level_values(value_key);
CREATE INDEX idx_item_level_values_item ON item_level_values(item_id);
CREATE INDEX idx_item_level_values_key ON item_level_values(value_key);
CREATE INDEX idx_hero_roles_hero ON hero_roles(hero_id);
CREATE INDEX idx_hero_roles_role ON hero_roles(role);
CREATE INDEX idx_ability_upgrades_ability ON ability_upgrades(ability_id);
CREATE INDEX idx_ability_upgrades_source ON ability_upgrades(upgrade_source);
CREATE INDEX idx_item_build_closure_item ON item_build_closure(item_id);
CREATE INDEX idx_item_build_closure_component ON item_build_closure(component_id);
CREATE INDEX idx_item_owner_stats_item ON item_owner_stats(item_id);
CREATE INDEX idx_item_owner_stats_stat ON item_owner_stats(stat);
CREATE INDEX idx_entity_aliases_lookup ON entity_aliases(entity_type, alias);
CREATE INDEX idx_hero_kits_hero ON hero_kits(hero_id);
CREATE INDEX idx_semantic_documents_entity ON semantic_documents(entity_type, entity_id);
CREATE INDEX idx_semantic_documents_kind ON semantic_documents(document_kind);
CREATE INDEX idx_ability_effects_ability ON ability_effects(ability_id);
CREATE INDEX idx_ability_effects_domain ON ability_effects(effect_domain);
CREATE INDEX idx_ability_effects_subject_direction ON ability_effects(subject, direction);
CREATE INDEX idx_item_effects_item ON item_effects(item_id);
CREATE INDEX idx_item_effects_domain ON item_effects(effect_domain);
CREATE INDEX idx_hero_capabilities_hero ON hero_capabilities(hero_id);
CREATE INDEX idx_hero_capabilities_capability ON hero_capabilities(capability);
CREATE INDEX idx_item_capabilities_item ON item_capabilities(item_id);
CREATE INDEX idx_item_capabilities_capability ON item_capabilities(capability);
CREATE INDEX idx_hero_scaling_rules_hero ON hero_scaling_rules(hero_id);
CREATE INDEX idx_hero_scaling_rules_target ON hero_scaling_rules(target_stat);
CREATE INDEX idx_hero_scaling_rules_source ON hero_scaling_rules(source);
CREATE INDEX idx_ability_relationships_ability ON ability_relationships(ability_id);
CREATE INDEX idx_ability_relationships_type ON ability_relationships(relation_type);
CREATE INDEX idx_auras_source ON auras(source_type, source_id);
CREATE INDEX idx_auras_domain ON auras(effect_domain);
CREATE INDEX idx_summons_ability ON summons(ability_id);
