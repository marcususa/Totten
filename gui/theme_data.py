import json
import os
import shutil
from pathlib import Path
import core.constants as const

ROOT_DIR = Path(__file__).resolve().parent.parent
GUI_DIR = Path(__file__).resolve().parent

DEFAULTS_FILE = ROOT_DIR / "theme_defaults.json"
USER_THEMES_FILE = ROOT_DIR / "user_themes.json"
BOARD_SQUARE_KEYS = ("dark_square", "light_square", "highlight_square")
BG_IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp")
BOARD_BG_DISABLED_KEY = "board_bg_disabled"


def _load_json_dict(json_path):
    """Safely loads a JSON object from disk, returning {} if missing or invalid."""
    if json_path and json_path.exists():
        try:
            with open(json_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                return data
        except Exception as e:
            print(f"[THEME] Error reading {json_path.name}: {e}")
    return {}


def _find_tier_dict(themes_root, hue, tier):
    """Looks up themes_root[hue][tier] with case-insensitive tier fallback."""
    if not isinstance(themes_root, dict) or not hue:
        return {}
    hue_data = themes_root.get(hue)
    if not isinstance(hue_data, dict):
        return {}
    if tier and isinstance(hue_data.get(tier), dict):
        return hue_data[tier]
    if tier:
        for k, v in hue_data.items():
            if k.lower() == str(tier).lower() and isinstance(v, dict):
                return v
    return {}


def _resolve_squares_without_background():
    """
    Checks if the active theme uses user_themes.json.
    - If YES: uses dark_square and light_square (and highlight_square if set) from user_themes.json.
    - If NO: uses those keys from theme_defaults.json.
    """
    user_data = _load_json_dict(USER_THEMES_FILE)
    default_data = _load_json_dict(DEFAULTS_FILE)

    hue = (
        user_data.get("last_active_hue")
        or user_data.get("mixer_state", {}).get("color1_hue")
        or "Yellow"
    )
    tier = (
        user_data.get("last_active_tier")
        or user_data.get("mixer_state", {}).get("color1_tier")
        or "Dark"
    )

    custom_themes = user_data.get("custom_themes")
    user_tier_dict = _find_tier_dict(custom_themes, hue, tier)
    mixed_theme = user_data.get("custom_mixed_theme")
    active_theme = user_data.get("active_theme")

    has_user_squares = any(
        isinstance(user_tier_dict, dict) and user_tier_dict.get(k) is not None
        for k in ("dark_square", "light_square")
    )
    has_mixed_theme = isinstance(mixed_theme, dict) and bool(mixed_theme)

    if has_mixed_theme:
        source_dict = mixed_theme
    elif has_user_squares:
        source_dict = user_tier_dict
    else:
        source_dict = (
            _find_tier_dict(default_data, hue, tier)
            or _find_tier_dict(default_data, "Yellow", "Dark")
            or (isinstance(active_theme, dict) and active_theme)
            or {}
        )

    resolved = {}
    for key in BOARD_SQUARE_KEYS:
        val = source_dict.get(key) if isinstance(source_dict, dict) else None
        if val is not None:
            resolved[key] = val
    return resolved


def _strip_board_background(target_dict):
    """Removes any board_bg_image entry from a dictionary."""
    if isinstance(target_dict, dict):
        target_dict.pop("board_bg_image", None)


def _delete_board_background_files():
    """Deletes any board_background.* image files in ROOT_DIR, GUI_DIR, or cwd."""
    search_dirs = [ROOT_DIR, GUI_DIR, Path.cwd()]
    seen_dirs = set()
    for folder in search_dirs:
        try:
            resolved_dir = folder.resolve()
        except Exception:
            resolved_dir = folder
        if resolved_dir in seen_dirs:
            continue
        seen_dirs.add(resolved_dir)
        for ext in BG_IMAGE_EXTS:
            for candidate in (
                resolved_dir / f"board_background{ext}",
                resolved_dir / f"board_background{ext.upper()}",
            ):
                try:
                    if candidate.exists():
                        candidate.unlink()
                except Exception as e:
                    print(f"[THEME] Error deleting {candidate}: {e}")


def load_all_themes():
    """Loads master defaults from theme_defaults.json and overlays custom editor themes."""
    defaults = {}
    if DEFAULTS_FILE.exists():
        try:
            with open(DEFAULTS_FILE, "r", encoding="utf-8") as f:
                defaults = json.load(f)
        except Exception as e:
            print(f"[THEME] Error loading {DEFAULTS_FILE}: {e}")

    themes = json.loads(json.dumps(defaults))

    if USER_THEMES_FILE.exists():
        try:
            with open(USER_THEMES_FILE, "r", encoding="utf-8") as f:
                u_data = json.load(f)
            if isinstance(u_data, dict):
                custom_dict = u_data.get("custom_themes", {})
                if isinstance(custom_dict, dict) and custom_dict:
                    for hue_key, hue_val in custom_dict.items():
                        themes[hue_key] = hue_val
        except Exception as e:
            print(f"[THEME] Error loading custom themes from {USER_THEMES_FILE}: {e}")

    return themes


def load_user_data():
    """Loads user_themes.json safely."""
    if USER_THEMES_FILE.exists():
        try:
            with open(USER_THEMES_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {}


def save_user_data(data, replace=False):
    """Writes dictionary data to user_themes.json, honoring explicit None deletions."""
    if replace or not isinstance(data, dict):
        data_to_save = data
    else:
        existing = load_user_data()
        merged = dict(existing) if isinstance(existing, dict) else {}
        for k, v in data.items():
            if v is None:
                merged.pop(k, None)
            else:
                merged[k] = v
        data_to_save = merged

    try:
        with open(USER_THEMES_FILE, "w", encoding="utf-8") as f:
            json.dump(data_to_save, f, indent=4)
        f.flush()
        os.fsync(f.fileno())
    except Exception as e:
        print(f"[THEME] Error saving user data: {e}")


def get_active_theme_dict():
    """Single source of truth for the active theme dictionary."""
    user_data = load_user_data()
    mixed_theme = user_data.get("custom_mixed_theme")
    if isinstance(mixed_theme, dict) and mixed_theme:
        return mixed_theme

    active = user_data.get("active_theme")
    if isinstance(active, dict) and active:
        return active

    defaults = load_all_themes()
    hue = user_data.get("last_active_hue") or "Yellow"
    tier = user_data.get("last_active_tier") or "Dark"
    return (
        defaults.get(hue, {}).get(tier)
        or defaults.get("Yellow", {}).get("Dark")
        or defaults.get("Purple", {}).get("Medium", {})
    )


def reload_global_theme():
    """Updates core.constants.THEME in-place with the current active theme."""
    active_dict = get_active_theme_dict()
    user_data = load_user_data()
    if isinstance(const.THEME, dict) and active_dict:
        const.THEME.clear()
        const.THEME.update(active_dict)
        if "board_bg_image" not in active_dict:
            const.THEME["board_bg_image"] = (
                None if user_data.get(BOARD_BG_DISABLED_KEY) else user_data.get("board_bg_image")
            )
        if BOARD_BG_DISABLED_KEY not in active_dict:
            const.THEME[BOARD_BG_DISABLED_KEY] = bool(user_data.get(BOARD_BG_DISABLED_KEY, False))


def apply_and_save_theme(theme_dict, entry_metadata=None):
    """
    Centralized function used by BOTH chooser and editor.
    Saves the theme dictionary as active and keeps current_themes in sync.
    """
    if not isinstance(theme_dict, dict) or not theme_dict:
        return

    user_data = load_user_data()
    user_data["active_theme"] = theme_dict

    if entry_metadata:
        themes_list = list(user_data.get("current_themes", []))
        themes_list.insert(0, entry_metadata)
        if len(themes_list) > 10:
            themes_list = themes_list[:10]
        user_data["current_themes"] = themes_list
        if entry_metadata.get("color1_hue"):
            user_data["last_active_hue"] = entry_metadata["color1_hue"]
        if entry_metadata.get("color1_tier"):
            user_data["last_active_tier"] = entry_metadata["color1_tier"]

    save_user_data(user_data, replace=True)
    reload_global_theme()


def handle_board_background_upload(file_path):
    if not file_path:
        return
    try:
        src_path = Path(file_path)
        ext = src_path.suffix.lower()
        _delete_board_background_files()
        dest_path = ROOT_DIR / f"board_background{ext}"
        shutil.copy2(src_path, dest_path)
        user_data = load_user_data()
        user_data["board_bg_image"] = str(dest_path.name)
        user_data[BOARD_BG_DISABLED_KEY] = False
        save_user_data(user_data, replace=True)
        reload_global_theme()
    except Exception as e:
        print(f"[THEME] Error copying board background image: {e}")


def handle_remove_board_background():
    try:
        _delete_board_background_files()

        squares = _resolve_squares_without_background()
        user_data = load_user_data()
        _strip_board_background(user_data)
        user_data["board_bg_image"] = None
        user_data[BOARD_BG_DISABLED_KEY] = True

        # Clear persisted square tile selections
        t_state = user_data.get("square_tile_state")
        if isinstance(t_state, dict):
            t_state["active_dark_tile"] = None
            t_state["active_light_tile"] = None

        b_state = user_data.get("board_background_state")
        if isinstance(b_state, dict):
            b_state.pop("active_board_file", None)
            b_state.pop("resolved_board_file", None)
            b_state["disabled"] = True

        for theme_key in ("active_theme", "custom_mixed_theme"):
            t_dict = user_data.get(theme_key)
            if isinstance(t_dict, dict):
                _strip_board_background(t_dict)
                t_dict.pop("dark_square_image", None)
                t_dict.pop("light_square_image", None)
                t_dict.pop(BOARD_BG_DISABLED_KEY, None)
                for key, val in squares.items():
                    t_dict[key] = val

        save_user_data(user_data, replace=True)
        reload_global_theme()

        if isinstance(const.THEME, dict):
            _strip_board_background(const.THEME)
            const.THEME.pop("dark_square_image", None)
            const.THEME.pop("light_square_image", None)
            if squares:
                const.THEME.update(squares)
            const.THEME["board_bg_image"] = None
            const.THEME[BOARD_BG_DISABLED_KEY] = True
    except Exception as e:
        print(f"[THEME] Error removing board background: {e}")