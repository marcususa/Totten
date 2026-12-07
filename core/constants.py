import json
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
while ROOT_DIR != ROOT_DIR.parent:
    if (ROOT_DIR / "main.py").exists() or (ROOT_DIR / "core").exists():
        break
    ROOT_DIR = ROOT_DIR.parent

USER_THEMES_FILE = ROOT_DIR / "user_themes.json"
DEFAULTS_FILE = ROOT_DIR / "theme_defaults.json"
BOARD_DEFAULTS_FILE = ROOT_DIR / "board_defaults.json"
BOARDS_DIR = ROOT_DIR / "assets" / "boards"
DEFAULT_BOARD_FILE = BOARDS_DIR / "wood.png"

DEFAULT_THEME = {
    "bg_panel": "#591010",
    "bg_surface": "#7f1d1d",
    "bg_elevated": "#8f2424",
    "bg_recessed": "#470c0c",
    "pill_bg": "#951f1f",
    "pill_hover": "#d52020",
    "pill_border": "#ef4444",
    "text_primary": "#ffffff",
    "text_secondary": "#aa4e58",
    "status_text": "#ddddff",
    "border_color": "#ef4444",
    "divider": "#ef4444",
    "border_ring": "#ef4444",
    "progress_bg": "#6b1717",
    "progress_fill": "#ffffff",
    "btn_initial": "#951f1f",
    "btn_hover": "#d52020",
    "btn_active": "#dc2626",
    "active_tracker_bg": "#b91c1c",
    "active_tracker_fg": "#ffffff",
    "eval_red": "#de3d35",
    "eval_red_bg": "#4a1f1f",
    "eval_orange": "#FFA500",
    "eval_orange_bg": "#4a331f",
    "eval_green": "#1fa73b",
    "eval_green_bg": "#00FF00",
    "eval_light_blue": "#31a0ef",
    "eval_light_blue_bg": "#1f3852",
    "eval_default": "#fca5a5",
    "pattern_yellow": "#ffd700",
    "light_square": "#993333",
    "dark_square": "#591010",
    "board_bg_image": None,
    "board_bg_disabled": False,
    "dark_square_image": None,
    "light_square_image": None,
}


def get_default_board_path() -> Path | None:
    return DEFAULT_BOARD_FILE if DEFAULT_BOARD_FILE.exists() else None


def _load_json_dict(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception as e:
        print(f"[THEME] Error loading {path.name}: {e}")
        return {}


def _load_yellow_dark_defaults() -> dict:
    defaults: dict = {}
    all_defaults = _load_json_dict(DEFAULTS_FILE)
    yellow_dark = all_defaults.get("Yellow", {}).get("Dark")
    if isinstance(yellow_dark, dict) and yellow_dark:
        defaults.update(yellow_dark)

    board_defaults = _load_json_dict(BOARD_DEFAULTS_FILE)
    yellow_dark_board = board_defaults.get("Yellow", {}).get("Dark")
    if isinstance(yellow_dark_board, dict) and yellow_dark_board:
        defaults.update(yellow_dark_board)
    return defaults


def _has_explicit_user_selection(user_data: dict) -> bool:
    if not isinstance(user_data, dict) or not user_data:
        return False
    return bool(
        user_data.get("active_theme")
        or user_data.get("custom_mixed_theme")
        or user_data.get("last_active_hue")
        or user_data.get("board_bg_disabled") is True
        or "board_bg_image" in user_data
        or "dark_square_image" in user_data
        or "light_square_image" in user_data
        or isinstance(user_data.get("board_background_state"), dict)
        or isinstance(user_data.get("square_tile_state"), dict)
    )


def load_theme():
    theme_data = DEFAULT_THEME.copy()
    yellow_dark = _load_yellow_dark_defaults()
    user_data = _load_json_dict(USER_THEMES_FILE)
    has_user_selection = _has_explicit_user_selection(user_data)

    # 1. Fresh out-of-the-box startup: Yellow Dark Wood
    if not has_user_selection:
        if yellow_dark:
            theme_data.update(yellow_dark)
        if not theme_data.get("board_bg_image"):
            default_board = get_default_board_path()
            theme_data["board_bg_image"] = (
                str(default_board) if default_board else "assets/boards/wood.png"
            )
        return theme_data

    # 2. Apply active theme from user_themes.json
    custom_themes = user_data.get("custom_themes")
    hue = user_data.get("last_active_hue")
    tier = user_data.get("last_active_tier", "Dark")

    user_theme = (
        user_data.get("active_theme")
        or user_data.get("custom_mixed_theme")
        or (
            custom_themes.get(hue, {}).get(tier)
            if isinstance(custom_themes, dict)
            and hue
            and isinstance(custom_themes.get(hue), dict)
            else None
        )
    )
    if isinstance(user_theme, dict) and user_theme:
        theme_data.update(user_theme)

    # 3. Resolve board & square tile assets without forcing wood onto other themes
    board_state = (
        user_data.get("board_background_state")
        if isinstance(user_data.get("board_background_state"), dict)
        else {}
    )
    tile_state = (
        user_data.get("square_tile_state")
        if isinstance(user_data.get("square_tile_state"), dict)
        else {}
    )

    bg_disabled = bool(
        user_data.get(
            "board_bg_disabled",
            board_state.get("disabled", theme_data.get("board_bg_disabled", False)),
        )
    )
    theme_data["board_bg_disabled"] = bg_disabled

    if bg_disabled:
        theme_data["board_bg_image"] = None
    else:
        if "board_bg_image" in user_data:
            theme_data["board_bg_image"] = user_data.get("board_bg_image")
        elif "active_board_file" in board_state:
            active_board = board_state.get("active_board_file")
            theme_data["board_bg_image"] = (
                active_board
                if not active_board or "/" in str(active_board)
                else f"assets/boards/{active_board}"
            )
        elif "board_bg_image" not in theme_data:
            theme_data["board_bg_image"] = None

    if "dark_square_image" in user_data:
        theme_data["dark_square_image"] = user_data.get("dark_square_image")
    elif "active_dark_tile" in tile_state:
        active_dark = tile_state.get("active_dark_tile")
        theme_data["dark_square_image"] = (
            active_dark
            if not active_dark or "/" in str(active_dark)
            else f"assets/tiles/{active_dark}"
        )

    if "light_square_image" in user_data:
        theme_data["light_square_image"] = user_data.get("light_square_image")
    elif "active_light_tile" in tile_state:
        active_light = tile_state.get("active_light_tile")
        theme_data["light_square_image"] = (
            active_light
            if not active_light or "/" in str(active_light)
            else f"assets/tiles/{active_light}"
        )

    for pill_key, fallback_btn_key in (
        ("pill_bg", "btn_initial"),
        ("pill_hover", "btn_hover"),
        ("pill_border", "border_color"),
    ):
        if not theme_data.get(pill_key):
            theme_data[pill_key] = (
                theme_data.get(fallback_btn_key)
                or yellow_dark.get(pill_key)
                or yellow_dark.get(fallback_btn_key)
                or DEFAULT_THEME[pill_key]
            )

    return theme_data


THEME = load_theme()

LAYOUT = {
    "square_size": 47,
    "board_width": 510,
    "board_height": 425,
    "pv_box_height": 120,
    "analysis_box_height": 90,
}