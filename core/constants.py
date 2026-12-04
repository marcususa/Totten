import json
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
while ROOT_DIR != ROOT_DIR.parent:
    if (ROOT_DIR / "main.py").exists() or (ROOT_DIR / "core").exists():
        break
    ROOT_DIR = ROOT_DIR.parent

USER_THEMES_FILE = ROOT_DIR / "user_themes.json"
DEFAULTS_FILE = ROOT_DIR / "theme_defaults.json"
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
}


def get_default_board_path() -> Path | None:
    return DEFAULT_BOARD_FILE if DEFAULT_BOARD_FILE.exists() else None


def _load_yellow_dark_defaults() -> dict:
    defaults: dict = {}
    if DEFAULTS_FILE.exists():
        try:
            with open(DEFAULTS_FILE, "r", encoding="utf-8") as f:
                all_defaults = json.load(f)
            if isinstance(all_defaults, dict):
                yellow_dark = all_defaults.get("Yellow", {}).get("Dark")
                if isinstance(yellow_dark, dict) and yellow_dark:
                    defaults.update(yellow_dark)
        except Exception as e:
            print(f"[THEME] Error loading defaults from {DEFAULTS_FILE}: {e}")
    return defaults


def load_theme():
    theme_data = DEFAULT_THEME.copy()
    yellow_dark = _load_yellow_dark_defaults()
    has_user_theme = False
    user_data: dict = {}

    # 1. Check user_themes.json if present and containing an active theme
    if USER_THEMES_FILE.exists():
        try:
            with open(USER_THEMES_FILE, "r", encoding="utf-8") as f:
                loaded_user = json.load(f)
            if isinstance(loaded_user, dict):
                user_data = loaded_user
                custom_themes = user_data.get("custom_themes")
                hue = user_data.get("last_active_hue")
                tier = user_data.get("last_active_tier", "Dark")

                user_theme = (
                    user_data.get("active_theme")
                    or user_data.get("custom_mixed_theme")
                    or (
                        custom_themes.get(hue, {}).get(tier)
                        if isinstance(custom_themes, dict) and hue and isinstance(custom_themes.get(hue), dict)
                        else None
                    )
                )
                if isinstance(user_theme, dict) and user_theme:
                    theme_data.update(user_theme)
                    has_user_theme = True
        except Exception as e:
            print(f"[THEME] Error reading user_themes: {e}")

    # 2. Apply Yellow -> Dark defaults when no user theme is active
    if not has_user_theme and yellow_dark:
        theme_data.update(yellow_dark)

    # 3. Resolve board background / disable flag
    bg_disabled = bool(
        user_data.get("board_bg_disabled", theme_data.get("board_bg_disabled", False))
    )
    theme_data["board_bg_disabled"] = bg_disabled

    if bg_disabled:
        theme_data["board_bg_image"] = None
    else:
        explicit_bg = (
                user_data.get("board_bg_image")
                or theme_data.get("board_bg_image")
                or (yellow_dark.get("board_bg_image") if yellow_dark else None)
        )
        if not explicit_bg and not has_user_theme:
            default_board = get_default_board_path()
            explicit_bg = str(default_board) if default_board else "assets/boards/wood.png"
        theme_data["board_bg_image"] = explicit_bg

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