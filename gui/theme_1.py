import json
from pathlib import Path
import customtkinter as ctk

from .theme_defaults import (
    BOARD_DEFAULTS_PATH,
    resolve_board_default,
    resolve_user_default_assets,
)
from .theme_data import load_all_themes, load_user_data
from . import theme_view

AVAILABLE_THEMES = load_all_themes()

WINDOW_BG = "#363636"
SURFACE_BG = "#2b2b2b"
NEUTRAL_RING = "#000000"
BTN_BG = "#1e3a8a"
BTN_HOVER = "#172554"
TEXT_PRIMARY = "#ffffff"
TEXT_SECONDARY = "#e5e7eb"


def _load_board_defaults_map() -> dict:
    if not BOARD_DEFAULTS_PATH.exists():
        return {}
    try:
        data = json.loads(BOARD_DEFAULTS_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


BOARD_DEFAULTS_MAP = _load_board_defaults_map()


class ThemeChooserBase(ctk.CTkToplevel):
    """Window shell, saved state loading, and left-column theme swatch grid."""

    def __init__(self, *args, on_refresh=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.on_refresh = on_refresh
        self.title("Theme Chooser & Mixer")

        self.configure(fg_color=WINDOW_BG)
        self.resizable(True, True)
        self.attributes("-topmost", True)

        self.variable_groups = {
            "Background": ["bg_panel", "bg_surface"],
            "Layout": ["border_ring", "divider", "shadow_color"],
            "Text": ["text_primary"],
            "Status": ["status_text", "error_color", "success_color"],
            "Board": ["dark_square", "light_square", "highlight_square"],
            "Board Elements": [
                "valid_move_dot",
                "check_indicator",
                "border_color",
                "active_tracker_bg",
                "active_tracker_fg",
            ],
            "Buttons": ["btn_initial", "btn_hover", "btn_active", "btn_disabled"],
            "Pills": ["pill_bg", "pill_hover", "pill_border"],
            "Extras": [
                "accent_color",
                "link_color",
                "progress_bg",
                "progress_fill",
                "text_secondary",
                "eval_default",
            ],
        }

        default_group_columns = {
            "Background": 2,
            "Layout": 2,
            "Text": 2,
            "Status": 2,
            "Board": 3,
            "Board Elements": 3,
            "Buttons": 3,
            "Pills": 3,
            "Extras": 3,
        }

        user_data = load_user_data()
        mixer_state = (
            user_data.get("mixer_state")
            if isinstance(user_data.get("mixer_state"), dict)
            else {}
        )
        current_themes_list = (
            user_data.get("current_themes")
            if isinstance(user_data.get("current_themes"), list)
            else []
        )
        latest_theme = (
            current_themes_list[0]
            if (current_themes_list and isinstance(current_themes_list[0], dict))
            else {}
        )

        self.saved_hue1 = (
            mixer_state.get("color1_hue")
            or latest_theme.get("color1_hue")
            or user_data.get("last_active_hue")
        )
        self.saved_hue2 = (
            mixer_state.get("color2_hue")
            or latest_theme.get("color2_hue")
            or self.saved_hue1
            or user_data.get("last_active_hue")
        )
        saved_tier1 = (
            mixer_state.get("color1_tier")
            or latest_theme.get("color1_tier")
            or user_data.get("last_active_tier")
            or "Dark"
        )
        saved_tier2 = (
            mixer_state.get("color2_tier")
            or latest_theme.get("color2_tier")
            or saved_tier1
            or user_data.get("last_active_tier")
            or "Dark"
        )

        saved_group_cols = (
            latest_theme.get("group_columns")
            or mixer_state.get("group_columns", {})
        )
        saved_var_cols = (
            latest_theme.get("var_columns")
            or mixer_state.get("var_columns", {})
        )

        self.hue_choices = list(AVAILABLE_THEMES.keys())
        self.default_hue = (
            "Yellow"
            if "Yellow" in self.hue_choices
            else (self.hue_choices[0] if self.hue_choices else "Yellow")
        )

        self.group_columns = dict(default_group_columns)
        for g, col in saved_group_cols.items():
            if g in self.group_columns:
                self.group_columns[g] = col

        self.group_locked = {g: True for g in self.variable_groups}

        self.var_columns = {}
        for group_name, variables in self.variable_groups.items():
            g_col = self.group_columns[group_name]
            for var in variables:
                if var in saved_var_cols and saved_var_cols[var] in (2, 3):
                    self.var_columns[var] = saved_var_cols[var]
                else:
                    self.var_columns[var] = g_col

        self.board_tier_var = ctk.StringVar(
            value=saved_tier1 if saved_tier1 in ["Light", "Medium", "Dark"] else "Dark"
        )
        self.ui_tier_var = ctk.StringVar(
            value=saved_tier2 if saved_tier2 in ["Light", "Medium", "Dark"] else "Dark"
        )

        self.selected_board_asset_var = ctk.StringVar(value=theme_view.NONE_OPTION_LABEL)
        self.selected_dark_tile_var = ctk.StringVar(value=theme_view.NONE_OPTION_LABEL)
        self.selected_light_tile_var = ctk.StringVar(
            value=theme_view.SKIP_LIGHT_TILE_LABEL
        )
        self._init_asset_selectors_from_state()

        # Main Layout Container
        self.main_frame = ctk.CTkFrame(self, fg_color=WINDOW_BG, corner_radius=0)
        self.main_frame.pack(fill="both", expand=True, padx=15, pady=15)
        self.main_frame.grid_columnconfigure(0, weight=1)
        self.main_frame.grid_columnconfigure(1, weight=2)
        self.main_frame.grid_rowconfigure(0, weight=1)

        self._build_swatches_column()

    def _init_asset_selectors_from_state(self):
        user_data = load_user_data()
        hue = user_data.get("last_active_hue") or "Yellow"
        tier = user_data.get("last_active_tier") or "Dark"
        assets = resolve_user_default_assets(hue, tier)

        # If no explicit user asset is set yet, check board_defaults.json for (hue, tier)
        has_explicit = bool(
            user_data.get("board_bg_image")
            or user_data.get("dark_square_image")
            or user_data.get("light_square_image")
            or (
                isinstance(user_data.get("board_background_state"), dict)
                and user_data["board_background_state"].get("active_board_file")
            )
            or (
                isinstance(user_data.get("square_tile_state"), dict)
                and (
                    user_data["square_tile_state"].get("active_dark_tile")
                    or user_data["square_tile_state"].get("active_light_tile")
                )
            )
            or user_data.get("board_bg_disabled") is True
        )
        if not has_explicit:
            preset = resolve_board_default(hue, tier)
            if any(preset.values()):
                assets = {
                    "board_bg_image": preset.get("board_bg_image"),
                    "dark_square_image": preset.get("dark_square_image"),
                    "light_square_image": preset.get("light_square_image"),
                    "board_bg_disabled": False,
                }

        dark_tile = (
            Path(assets["dark_square_image"]).name
            if assets.get("dark_square_image")
            else None
        )
        light_tile = (
            Path(assets["light_square_image"]).name
            if assets.get("light_square_image")
            else None
        )
        board_file = (
            Path(assets["board_bg_image"]).name
            if assets.get("board_bg_image")
            else None
        )

        self.selected_board_asset_var.set(board_file or theme_view.NONE_OPTION_LABEL)
        self.selected_dark_tile_var.set(dark_tile or theme_view.NONE_OPTION_LABEL)
        self.selected_light_tile_var.set(light_tile or theme_view.SKIP_LIGHT_TILE_LABEL)

    def _resolve_swatch_color(self, tier_data: dict, hue_name: str, tier_key: str) -> str:
        if hue_name == "Red" and tier_key == "Medium":
            return tier_data.get("dark_square") or tier_data.get("btn_initial") or "#591010"
        board_entry = BOARD_DEFAULTS_MAP.get(hue_name, {}).get(tier_key, {})
        if isinstance(board_entry, dict) and board_entry.get("dark_square_image"):
            return tier_data.get("dark_square") or tier_data.get("btn_initial") or BTN_BG
        return (
            tier_data.get("dark_square")
            or tier_data.get("light_square")
            or BTN_BG
        )

    def _build_swatches_column(self):
        left_column = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        left_column.grid(row=0, column=0, sticky="nsew", padx=(0, 12), pady=0)

        header_frame = ctk.CTkFrame(left_column, fg_color="transparent")
        header_frame.pack(anchor="w", pady=(0, 4))
        self.header_lbl = ctk.CTkLabel(
            header_frame,
            text="Theme Colors",
            font=("Arial", 16, "bold"),
            text_color=TEXT_PRIMARY,
        )
        self.header_lbl.pack(side="left")

        instruction_frame = ctk.CTkFrame(left_column, fg_color="transparent")
        instruction_frame.pack(anchor="w", pady=(0, 8))
        self.instruction_lbl = ctk.CTkLabel(
            instruction_frame,
            text="Select a theme color below, or mix combinations on the right.",
            font=("Arial", 11),
            text_color=TEXT_SECONDARY,
        )
        self.instruction_lbl.pack(anchor="w")

        grid_container = ctk.CTkFrame(left_column, fg_color="transparent")
        grid_container.pack(fill="both", expand=False)
        for i in range(4):
            grid_container.grid_columnconfigure(i, weight=2 if i == 0 else 1)

        self.hue_labels = []
        self.swatch_buttons = []
        row_idx = 0
        tier_keys = ["Light", "Medium", "Dark"]
        for hue_name, tiers in AVAILABLE_THEMES.items():
            lbl = ctk.CTkLabel(
                grid_container,
                text=hue_name,
                font=("Arial", 12, "bold"),
                text_color=TEXT_PRIMARY,
            )
            lbl.grid(row=row_idx, column=0, sticky="w", padx=5, pady=4)
            self.hue_labels.append(lbl)

            for col_offset, tier_key in enumerate(tier_keys, start=1):
                tier_data = tiers.get(tier_key)
                if tier_data and isinstance(tier_data, dict):
                    swatch_color = self._resolve_swatch_color(tier_data, hue_name, tier_key)
                    swatch = ctk.CTkButton(
                        grid_container,
                        text="",
                        width=45,
                        height=24,
                        fg_color=swatch_color,
                        hover_color=swatch_color,
                        border_width=2,
                        border_color="#000000",
                        corner_radius=4,
                        command=lambda h=hue_name, t=tier_key: self.apply_theme_live(h, t),
                    )
                    swatch.grid(row=row_idx, column=col_offset, padx=4, pady=4)
                    self.swatch_buttons.append(swatch)
                else:
                    ctk.CTkLabel(
                        grid_container,
                        text="—",
                        font=("Arial", 11),
                        text_color=TEXT_SECONDARY,
                    ).grid(row=row_idx, column=col_offset, padx=4, pady=4)
            row_idx += 1