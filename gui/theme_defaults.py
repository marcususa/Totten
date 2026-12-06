# gui/theme_defaults.py
import json
from pathlib import Path

GUI_DIR = Path(__file__).resolve().parent
ROOT_DIR = GUI_DIR.parent

USER_DEFAULTS_PATH = ROOT_DIR / "user_defaults.json"
BOARD_THEMES_PATH = ROOT_DIR / "board_themes.json"
BOARD_DEFAULTS_PATH = ROOT_DIR / "board_defaults.json"
USER_THEMES_PATH = ROOT_DIR / "user_themes.json"
FALLBACK_WOOD_BOARD = "assets/boards/wood.png"

DEFAULT_SLOT_KEYS = ("board_bg_image", "dark_square_image", "light_square_image")


def _load_json_dict(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception as e:
        print(f"[THEME DEFAULTS] Failed reading {path.name}: {e}")
        return {}


def _find_tier_entry(source: dict, hue: str, tier: str) -> dict:
    if not isinstance(source, dict) or not hue:
        return {}

    hue_block = source.get(hue)
    if not isinstance(hue_block, dict):
        for k, v in source.items():
            if isinstance(k, str) and k.lower() == hue.lower() and isinstance(v, dict):
                hue_block = v
                break
    if not isinstance(hue_block, dict):
        return {}

    tier_block = hue_block.get(tier or "")
    if not isinstance(tier_block, dict):
        for k, v in hue_block.items():
            if isinstance(k, str) and tier and k.lower() == tier.lower() and isinstance(v, dict):
                tier_block = v
                break
    return tier_block if isinstance(tier_block, dict) else {}


def _clean_asset_path(val, default_folder: str) -> str | None:
    if not isinstance(val, str) or not val.strip():
        return None
    cleaned = val.strip().replace("\\", "/")
    if "/" not in cleaned:
        cleaned = f"{default_folder}/{cleaned}"
    return cleaned if (ROOT_DIR / cleaned).exists() else None


def _resolve_preset_board_entry(hue: str | None, tier: str | None) -> dict:
    """Checks board_themes.json first, then board_defaults.json, for (hue, tier)."""
    if not hue:
        return {}
    for source_path in (BOARD_THEMES_PATH, BOARD_DEFAULTS_PATH):
        source_data = _load_json_dict(source_path)
        entry = _find_tier_entry(source_data, hue, tier or "")
        if isinstance(entry, dict) and any(entry.get(k) for k in DEFAULT_SLOT_KEYS):
            return entry
    return {}


def resolve_user_default_assets(hue: str | None = None, tier: str | None = None) -> dict:
    """
    Resolves board/tile assignments with priority:
    1. user_defaults.json (global assignments first, then hue/tier specific)
    2. user_themes.json (active states)
    3. board_themes.json, then board_defaults.json (hue/tier assignments)
    4. assets/boards/wood.png fallback (unless board_bg_disabled is explicitly True)
    """
    user_defaults = _load_json_dict(USER_DEFAULTS_PATH)
    user_themes = _load_json_dict(USER_THEMES_PATH)

    # Check if user explicitly removed the background
    bg_disabled = bool(
        user_defaults.get("board_bg_disabled")
        if "board_bg_disabled" in user_defaults
        else user_themes.get("board_bg_disabled", False)
    )

    if bg_disabled:
        return {
            "board_bg_image": None,
            "dark_square_image": None,
            "light_square_image": None,
            "board_bg_disabled": True,
        }

    # 1. Check user_defaults.json (root-level keys, state blocks, or hue/tier entry)
    ud_tier = _find_tier_entry(user_defaults, hue or "", tier or "")
    ud_tiles = user_defaults.get("square_tile_state") if isinstance(user_defaults.get("square_tile_state"), dict) else {}
    ud_board = user_defaults.get("board_background_state") if isinstance(user_defaults.get("board_background_state"), dict) else {}

    dark_tile = _clean_asset_path(
        user_defaults.get("dark_square_image")
        or ud_tiles.get("active_dark_tile")
        or ud_tier.get("dark_square_image"),
        "assets/tiles",
    )
    light_tile = _clean_asset_path(
        user_defaults.get("light_square_image")
        or ud_tiles.get("active_light_tile")
        or ud_tier.get("light_square_image"),
        "assets/tiles",
    )
    board_bg = _clean_asset_path(
        user_defaults.get("board_bg_image")
        or ud_board.get("active_board_file")
        or ud_tier.get("board_bg_image"),
        "assets/boards",
    )

    # 2. Fallback to user_themes.json active state if user_defaults.json had nothing assigned
    if not (dark_tile or light_tile or board_bg):
        ut_tiles = user_themes.get("square_tile_state") if isinstance(user_themes.get("square_tile_state"), dict) else {}
        ut_board = user_themes.get("board_background_state") if isinstance(user_themes.get("board_background_state"), dict) else {}
        dark_tile = _clean_asset_path(ut_tiles.get("active_dark_tile"), "assets/tiles")
        light_tile = _clean_asset_path(ut_tiles.get("active_light_tile"), "assets/tiles")
        board_bg = _clean_asset_path(
            user_themes.get("board_bg_image") or ut_board.get("active_board_file"),
            "assets/boards",
        )

    # 3. Fallback to board_themes.json, then board_defaults.json for (hue, tier)
    if not (dark_tile or light_tile or board_bg) and hue:
        base_entry = _resolve_preset_board_entry(hue, tier)
        dark_tile = _clean_asset_path(base_entry.get("dark_square_image"), "assets/tiles")
        light_tile = _clean_asset_path(base_entry.get("light_square_image"), "assets/tiles")
        board_bg = _clean_asset_path(base_entry.get("board_bg_image"), "assets/boards")

    # 4. Final fallback: assets/boards/wood.png if nothing is assigned and not explicitly removed
    if not (dark_tile or light_tile or board_bg):
        if (ROOT_DIR / FALLBACK_WOOD_BOARD).exists():
            board_bg = FALLBACK_WOOD_BOARD

    return {
        "board_bg_image": None if (dark_tile or light_tile) else board_bg,
        "dark_square_image": dark_tile,
        "light_square_image": light_tile,
        "board_bg_disabled": False,
    }


def resolve_board_default(hue: str, tier: str) -> dict:
    """Returns preset board/tile assignments for (hue, tier), or resolved fallback slots."""
    preset = _resolve_preset_board_entry(hue, tier)
    if preset:
        return {
            "board_bg_image": _clean_asset_path(preset.get("board_bg_image"), "assets/boards"),
            "dark_square_image": _clean_asset_path(preset.get("dark_square_image"), "assets/tiles"),
            "light_square_image": _clean_asset_path(preset.get("light_square_image"), "assets/tiles"),
        }
    resolved = resolve_user_default_assets(hue, tier)
    return {k: resolved.get(k) for k in DEFAULT_SLOT_KEYS}