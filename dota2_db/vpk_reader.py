from __future__ import annotations

from pathlib import Path
import os

import vpk

CORE_INNER_PATHS = {
    "heroes": "scripts/npc/npc_heroes.txt",
    "ability_ids": "scripts/npc/npc_ability_ids.txt",
    "base_abilities": "scripts/npc/npc_abilities.txt",
    "items": "scripts/npc/items.txt",
    "neutral_items": "scripts/npc/neutral_items.txt",
    "loc_dota": "resource/localization/dota_english.txt",
    "loc_abilities": "resource/localization/abilities_english.txt",
    "loc_items": "resource/localization/items_english.txt",
}

DEFAULT_VPK_PATHS = [
    Path("C:/Program Files (x86)/Steam/steamapps/common/dota 2 beta/game/dota/pak01_dir.vpk"),
    Path("~/Library/Application Support/Steam/steamapps/common/dota 2 beta/game/dota/pak01_dir.vpk"),
    Path("~/.steam/steam/steamapps/common/dota 2 beta/game/dota/pak01_dir.vpk"),
]


def detect_vpk_path(user_path: str | None) -> Path:
    if user_path:
        path = Path(user_path).expanduser().resolve()
        if not path.is_file():
            raise FileNotFoundError(f"VPK path does not exist: {path}")
        return path

    for candidate in DEFAULT_VPK_PATHS:
        path = candidate.expanduser()
        if path.is_file():
            return path.resolve()

    checked = "\n".join(f"- {candidate.expanduser()}" for candidate in DEFAULT_VPK_PATHS)
    raise FileNotFoundError(f"Could not auto-detect pak01_dir.vpk. Checked:\n{checked}")


def open_archive(vpk_path: Path) -> vpk.VPK:
    return vpk.open(str(vpk_path))


def read_core_files(archive: vpk.VPK) -> dict[str, str]:
    return {name: read_text(archive, inner_path) for name, inner_path in CORE_INNER_PATHS.items()}


def hero_ability_file_path(hero_internal_name: str) -> str:
    return f"scripts/npc/heroes/{hero_internal_name}.txt"


def read_text(archive: vpk.VPK, inner_path: str) -> str:
    if inner_path not in archive:
        raise FileNotFoundError(f"Missing VPK entry: {inner_path}")
    raw = archive[inner_path].read()
    return decode_text(raw, inner_path)


def decode_text(raw: bytes, inner_path: str) -> str:
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw.decode("utf-8-sig")
    if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"):
        return raw.decode("utf-16")
    if raw[:32].count(b"\x00") >= 8:
        return raw.decode("utf-16-le")

    for encoding in ("utf-8", "utf-16-le"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise UnicodeDecodeError("decode_text", raw, 0, min(len(raw), 1), f"Unsupported encoding for {inner_path}")


def safe_output_path(output: str | None) -> Path:
    if output:
        return Path(output).expanduser().resolve()
    return Path(os.getcwd(), "dota2.db").resolve()
