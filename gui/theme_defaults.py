import json
from pathlib import Path

GUI_DIR = Path(__file__).resolve().parent
ROOT_DIR = GUI_DIR.parent
BOARD_DEFAULTS_PATH = ROOT_DIR / "board_defaults.json"
USER_THEMES_PATH = ROOT_DIR / "user_themes.json"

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


def resolve_board_default(hue: str, tier: str) -> dict:
    """Resolve board/tile asset keys for (hue, tier) from user_themes.json then board_defaults.json."""
    defaults_data = _load_json_dict(BOARD_DEFAULTS_PATH)
    user_data = _load_json_dict(USER_THEMES_PATH)

    user_board_map = (
        user_data.get("board_defaults")
        if isinstance(user_data.get("board_defaults"), dict)
        else user_data
    )

    base_entry = _find_tier_entry(defaults_data, hue, tier)
    user_entry = _find_tier_entry(user_board_map, hue, tier)

    resolved: dict[str, str | None] = {}
    for key in DEFAULT_SLOT_KEYS:
        val = user_entry.get(key) if key in user_entry else base_entry.get(key)
        resolved[key] = val if isinstance(val, str) and val.strip() else None

    return resolved
