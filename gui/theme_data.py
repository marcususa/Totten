import json
import os
import shutil
from pathlib import Path
import core.constants as const
from .theme_defaults import resolve_user_default_assets, USER_DEFAULTS_PATH

ROOT_DIR = Path(__file__).resolve().parent.parent
GUI_DIR = Path(__file__).resolve().parent

DEFAULTS_FILE = ROOT_DIR / "theme_defaults.json"
USER_THEMES_FILE = ROOT_DIR / "user_themes.json"
BOARD_SQUARE_KEYS = ("dark_square", "light_square", "highlight_square")
BG_IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp")
BOARD_BG_DISABLED_KEY = "board_bg_disabled"


def _sync_user_defaults_file(board_bg=None, dark_tile=None, light_tile=None, disabled=False):
    """Writes explicit user board/tile assignments or explicit removal flag to user_defaults.json."""
    existing = _load_json_dict(USER_DEFAULTS_PATH)
    existing["board_bg_disabled"] = bool(disabled)
    if disabled and not (dark_tile or light_tile):
        existing["board_bg_image"] = None
        existing["dark_square_image"] = None
        existing["light_square_image"] = None
    elif dark_tile or light_tile:
        existing["board_bg_image"] = None
        existing["dark_square_image"] = f"assets/tiles/{dark_tile}" if dark_tile else None
        existing["light_square_image"] = f"assets/tiles/{light_tile}" if light_tile else None
    elif board_bg:
        existing["board_bg_image"] = board_bg if "/" in board_bg else f"assets/boards/{board_bg}"
        existing["dark_square_image"] = None
        existing["light_square_image"] = None
    else:
        existing["board_bg_image"] = None
        existing["dark_square_image"] = None
        existing["light_square_image"] = None

    try:
        with open(USER_DEFAULTS_PATH, "w", encoding="utf-8") as f:
            json.dump(existing, f, indent=4)
        f.flush()
        os.fsync(f.fileno())
    except Exception as e:
        print(f"[THEME] Error saving {USER_DEFAULTS_PATH.name}: {e}")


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
    """Resolves fallback square hex colors from user_themes.json or theme_defaults.json."""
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
    """Deletes any legacy root board_background.* image files."""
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


def list_board_assets():
    """Returns sorted filenames of existing board background images in assets/boards."""
    boards_dir = ROOT_DIR / "assets" / "boards"
    if not boards_dir.exists():
        return []
    return sorted(
        p.name for p in boards_dir.iterdir()
        if p.is_file() and p.suffix.lower() in BG_IMAGE_EXTS
    )


def list_tile_assets():
    """Returns sorted filenames of existing square tile images in assets/tiles."""
    tiles_dir = ROOT_DIR / "assets" / "tiles"
    if not tiles_dir.exists():
        return []
    return sorted(
        p.name for p in tiles_dir.iterdir()
        if p.is_file() and p.suffix.lower() in BG_IMAGE_EXTS
    )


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


def resolve_layered_color(key, hue=None, tier=None, fallback=None):
    """3-layer lookup for a theme variable:
    1) user_themes.json custom_themes[hue][tier][key] (or active_theme/custom_mixed_theme)
    2) theme_defaults.json[hue][tier][key]
    3) Red Medium emergency fallback from theme_defaults.json (or provided fallback)
    """
    user_data = _load_json_dict(USER_THEMES_FILE)
    default_data = _load_json_dict(DEFAULTS_FILE)

    target_hue = hue or user_data.get("last_active_hue") or user_data.get("mixer_state", {}).get("color1_hue") or "Yellow"
    target_tier = tier or user_data.get("last_active_tier") or user_data.get("mixer_state", {}).get("color1_tier") or "Dark"

    # Layer 1: user_themes.json (custom_themes for hue/tier)
    custom_themes = user_data.get("custom_themes")
    user_tier = _find_tier_dict(custom_themes, target_hue, target_tier)
    if isinstance(user_tier, dict) and key in user_tier and user_tier[key] is not None:
        return user_tier[key]

    # Layer 2: theme_defaults.json for hue/tier
    default_tier = _find_tier_dict(default_data, target_hue, target_tier)
    if isinstance(default_tier, dict) and key in default_tier and default_tier[key] is not None:
        return default_tier[key]

    # Layer 3: Emergency fallback -> Red Medium in theme_defaults.json
    red_medium = _find_tier_dict(default_data, "Red", "Medium")
    if isinstance(red_medium, dict) and key in red_medium and red_medium[key] is not None:
        return red_medium[key]

    return fallback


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
    resolved_from_defaults = (
        defaults.get(hue, {}).get(tier)
        or defaults.get("Yellow", {}).get("Dark")
        or defaults.get("Purple", {}).get("Medium")
    )
    if isinstance(resolved_from_defaults, dict) and resolved_from_defaults:
        return resolved_from_defaults

    default_raw = _load_json_dict(DEFAULTS_FILE)
    red_medium = _find_tier_dict(default_raw, "Red", "Medium")
    return red_medium if isinstance(red_medium, dict) else {}


def reload_global_theme():
    """Updates core.constants.THEME in-place with active theme and user_defaults.json assets."""
    active_dict = get_active_theme_dict()
    user_data = load_user_data()
    if not isinstance(const.THEME, dict):
        return

    if active_dict:
        const.THEME.clear()
        const.THEME.update(const.DEFAULT_THEME)
        const.THEME.update(active_dict)

    hue = user_data.get("last_active_hue") or "Yellow"
    tier = user_data.get("last_active_tier") or "Dark"
    assets = resolve_user_default_assets(hue, tier)

    const.THEME[BOARD_BG_DISABLED_KEY] = assets["board_bg_disabled"]

    if assets["dark_square_image"]:
        const.THEME["dark_square_image"] = assets["dark_square_image"]
    else:
        const.THEME.pop("dark_square_image", None)

    if assets["light_square_image"]:
        const.THEME["light_square_image"] = assets["light_square_image"]
    else:
        const.THEME.pop("light_square_image", None)

    const.THEME["board_bg_image"] = assets["board_bg_image"]


def apply_and_save_theme(theme_dict, entry_metadata=None):
    """Centralized function used by BOTH chooser and editor."""
    if not isinstance(theme_dict, dict) or not theme_dict:
        return

    user_data = load_user_data()
    sanitized_theme = dict(theme_dict)
    if user_data.get(BOARD_BG_DISABLED_KEY):
        _strip_board_background(sanitized_theme)

    user_data["active_theme"] = sanitized_theme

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


def select_existing_board_asset(file_name: str | None):
    """Selects an existing board image from assets/boards and clears square tiles."""
    if not file_name:
        handle_remove_board_background(clear_tiles=True)
        return
    src_path = ROOT_DIR / "assets" / "boards" / file_name
    if src_path.exists():
        handle_board_background_upload(src_path)


def select_existing_square_tiles(dark_tile_name: str | None, light_tile_name: str | None):
    """Applies a dark square tile and/or an optional light square tile (None uses theme hex)."""
    try:
        user_data = load_user_data()
        t_state = dict(user_data.get("square_tile_state") or {})
        b_state = dict(user_data.get("board_background_state") or {})

        clean_dark = dark_tile_name if (dark_tile_name and (ROOT_DIR / "assets" / "tiles" / dark_tile_name).exists()) else None
        clean_light = light_tile_name if (light_tile_name and (ROOT_DIR / "assets" / "tiles" / light_tile_name).exists()) else None

        t_state["active_dark_tile"] = clean_dark
        t_state["active_light_tile"] = clean_light

        has_any_tile = bool(clean_dark or clean_light)
        if has_any_tile:
            user_data["board_bg_image"] = None
            user_data[BOARD_BG_DISABLED_KEY] = True
            b_state["disabled"] = True
            b_state.pop("active_board_file", None)
            b_state.pop("resolved_board_file", None)
        else:
            user_data[BOARD_BG_DISABLED_KEY] = False
            b_state["disabled"] = False

        user_data["square_tile_state"] = t_state
        user_data["board_background_state"] = b_state

        for theme_key in ("active_theme", "custom_mixed_theme"):
            t_dict = user_data.get(theme_key)
            if isinstance(t_dict, dict):
                if has_any_tile:
                    _strip_board_background(t_dict)
                    t_dict[BOARD_BG_DISABLED_KEY] = True
                if clean_dark:
                    t_dict["dark_square_image"] = f"assets/tiles/{clean_dark}"
                else:
                    t_dict.pop("dark_square_image", None)
                if clean_light:
                    t_dict["light_square_image"] = f"assets/tiles/{clean_light}"
                else:
                    t_dict.pop("light_square_image", None)

        save_user_data(user_data, replace=True)
        _sync_user_defaults_file(
            board_bg=None,
            dark_tile=clean_dark,
            light_tile=clean_light,
            disabled=has_any_tile,
        )
        reload_global_theme()
    except Exception as e:
        print(f"[THEME] Error setting square tiles: {e}")


def handle_board_background_upload(file_path):
    """Activates a full-board background image and clears active square tiles."""
    if not file_path:
        return
    try:
        src_path = Path(file_path)
        boards_dir = ROOT_DIR / "assets" / "boards"
        boards_dir.mkdir(parents=True, exist_ok=True)

        try:
            is_in_boards = src_path.resolve().parent == boards_dir.resolve()
        except Exception:
            is_in_boards = False

        if is_in_boards:
            dest_path = src_path
        else:
            dest_path = boards_dir / src_path.name
            if src_path.resolve() != dest_path.resolve():
                shutil.copy2(src_path, dest_path)

        rel_board_path = f"assets/boards/{dest_path.name}"
        user_data = load_user_data()
        user_data["board_bg_image"] = rel_board_path
        user_data[BOARD_BG_DISABLED_KEY] = False

        t_state = dict(user_data.get("square_tile_state", {}))
        t_state["active_dark_tile"] = None
        t_state["active_light_tile"] = None
        user_data["square_tile_state"] = t_state

        b_state = dict(user_data.get("board_background_state", {}))
        b_state["active_board_file"] = dest_path.name
        b_state["resolved_board_file"] = dest_path.name
        b_state["disabled"] = False
        user_data["board_background_state"] = b_state

        for theme_key in ("active_theme", "custom_mixed_theme"):
            t_dict = user_data.get(theme_key)
            if isinstance(t_dict, dict):
                t_dict["board_bg_image"] = rel_board_path
                t_dict[BOARD_BG_DISABLED_KEY] = False
                t_dict.pop("dark_square_image", None)
                t_dict.pop("light_square_image", None)

        save_user_data(user_data, replace=True)
        _sync_user_defaults_file(
            board_bg=rel_board_path,
            dark_tile=None,
            light_tile=None,
            disabled=False,
        )
        reload_global_theme()
        if isinstance(const.THEME, dict):
            const.THEME.pop("dark_square_image", None)
            const.THEME.pop("light_square_image", None)
    except Exception as e:
        print(f"[THEME] Error setting board background image: {e}")


def handle_remove_board_background(clear_tiles=True):
    """Clears the full-board background image; optionally clears custom square tiles."""
    try:
        _delete_board_background_files()

        squares = _resolve_squares_without_background()
        user_data = load_user_data()
        _strip_board_background(user_data)
        user_data["board_bg_image"] = None
        user_data[BOARD_BG_DISABLED_KEY] = True

        t_state = dict(user_data.get("square_tile_state", {}))
        if clear_tiles:
            t_state["active_dark_tile"] = None
            t_state["active_light_tile"] = None
        user_data["square_tile_state"] = t_state

        b_state = dict(user_data.get("board_background_state", {}))
        b_state.pop("active_board_file", None)
        b_state.pop("resolved_board_file", None)
        b_state["disabled"] = True
        user_data["board_background_state"] = b_state

        for theme_key in ("active_theme", "custom_mixed_theme"):
            t_dict = user_data.get(theme_key)
            if isinstance(t_dict, dict):
                _strip_board_background(t_dict)
                if clear_tiles:
                    t_dict.pop("dark_square_image", None)
                    t_dict.pop("light_square_image", None)
                t_dict[BOARD_BG_DISABLED_KEY] = True
                for key, val in squares.items():
                    t_dict[key] = val

        save_user_data(user_data, replace=True)
        _sync_user_defaults_file(
            board_bg=None,
            dark_tile=None if clear_tiles else t_state.get("active_dark_tile"),
            light_tile=None if clear_tiles else t_state.get("active_light_tile"),
            disabled=True,
        )
        reload_global_theme()

        if isinstance(const.THEME, dict):
            _strip_board_background(const.THEME)
            if clear_tiles:
                const.THEME.pop("dark_square_image", None)
                const.THEME.pop("light_square_image", None)
            if squares:
                const.THEME.update(squares)
            const.THEME["board_bg_image"] = None
            const.THEME[BOARD_BG_DISABLED_KEY] = True
    except Exception as e:
        print(f"[THEME] Error removing board background: {e}")