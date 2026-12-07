# gui/theme_defaults.py
import json
from pathlib import Path

GUI_DIR = Path(__file__).resolve().parent
ROOT_DIR = GUI_DIR.parent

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
    """Checks board_defaults.json first, then board_themes.json, for (hue, tier)."""
    if not hue:
        return {}
    for source_path in (BOARD_DEFAULTS_PATH, BOARD_THEMES_PATH):
        source_data = _load_json_dict(source_path)
        entry = _find_tier_entry(source_data, hue, tier or "")
        if isinstance(entry, dict) and entry:
            return entry
    return {}


def _has_any_user_themes_state(user_themes: dict) -> bool:
    if not isinstance(user_themes, dict) or not user_themes:
        return False
    return bool(
        user_themes.get("active_theme")
        or user_themes.get("custom_mixed_theme")
        or user_themes.get("last_active_hue")
        or "board_bg_image" in user_themes
        or "dark_square_image" in user_themes
        or "light_square_image" in user_themes
        or isinstance(user_themes.get("board_background_state"), dict)
        or isinstance(user_themes.get("square_tile_state"), dict)
    )


def resolve_user_default_assets(hue: str | None = None, tier: str | None = None) -> dict:
    """
    Resolves board/tile assignments with priority:
    1. user_themes.json (active_theme / custom_mixed_theme / explicit state)
    2. board_defaults.json / board_themes.json for (hue, tier)
    3. Yellow -> Dark wood fallback on fresh startup (none for Red -> Medium)
    """
    user_themes = _load_json_dict(USER_THEMES_PATH)
    active_hue = hue or user_themes.get("last_active_hue")
    active_tier = tier or user_themes.get("last_active_tier")

    active_theme = (
        user_themes.get("custom_mixed_theme")
        if isinstance(user_themes.get("custom_mixed_theme"), dict) and user_themes.get("custom_mixed_theme")
        else user_themes.get("active_theme")
        if isinstance(user_themes.get("active_theme"), dict)
        else {}
    )
    ut_tiles = (
        user_themes.get("square_tile_state")
        if isinstance(user_themes.get("square_tile_state"), dict)
        else {}
    )
    ut_board = (
        user_themes.get("board_background_state")
        if isinstance(user_themes.get("board_background_state"), dict)
        else {}
    )

    bg_disabled = bool(
        user_themes.get(
            "board_bg_disabled",
            ut_board.get("disabled", active_theme.get("board_bg_disabled", False)),
        )
    )

    dark_tile = _clean_asset_path(
        user_themes.get("dark_square_image")
        or ut_tiles.get("active_dark_tile")
        or active_theme.get("dark_square_image"),
        "assets/tiles",
    )
    light_tile = _clean_asset_path(
        user_themes.get("light_square_image")
        or ut_tiles.get("active_light_tile")
        or active_theme.get("light_square_image"),
        "assets/tiles",
    )

    if bg_disabled and not (dark_tile or light_tile):
        return {
            "board_bg_image": None,
            "dark_square_image": None,
            "light_square_image": None,
            "board_bg_disabled": True,
        }

    board_bg = None
    if not bg_disabled:
        raw_board = (
            user_themes.get("board_bg_image")
            or ut_board.get("active_board_file")
            or active_theme.get("board_bg_image")
        )
        board_bg = _clean_asset_path(raw_board, "assets/boards")

    # Fallback to board_defaults.json / board_themes.json for (active_hue, active_tier)
    if not (dark_tile or light_tile or board_bg) and active_hue:
        preset = _resolve_preset_board_entry(active_hue, active_tier or "Dark")
        if preset:
            dark_tile = _clean_asset_path(preset.get("dark_square_image"), "assets/tiles")
            light_tile = _clean_asset_path(preset.get("light_square_image"), "assets/tiles")
            if not bg_disabled:
                board_bg = _clean_asset_path(preset.get("board_bg_image"), "assets/boards")

    # Fresh startup fallback: Yellow Dark Wood only when no user_themes.json exists yet
    if not _has_any_user_themes_state(user_themes) and not (dark_tile or light_tile or board_bg):
        if (active_hue or "Yellow").lower() == "yellow" and (active_tier or "Dark").lower() == "dark":
            preset = _resolve_preset_board_entry("Yellow", "Dark")
            board_bg = _clean_asset_path(preset.get("board_bg_image"), "assets/boards")
            if not board_bg and (ROOT_DIR / FALLBACK_WOOD_BOARD).exists():
                board_bg = FALLBACK_WOOD_BOARD

    return {
        "board_bg_image": board_bg,
        "dark_square_image": dark_tile,
        "light_square_image": light_tile,
        "board_bg_disabled": bg_disabled,
    }


def resolve_board_default(hue: str, tier: str) -> dict:
    """Returns preset board/tile assignments for (hue, tier) from board_defaults.json."""
    preset = _resolve_preset_board_entry(hue, tier)
    return {
        "board_bg_image": _clean_asset_path(preset.get("board_bg_image"), "assets/boards"),
        "dark_square_image": _clean_asset_path(preset.get("dark_square_image"), "assets/tiles"),
        "light_square_image": _clean_asset_path(preset.get("light_square_image"), "assets/tiles"),
    }