from pathlib import Path
import customtkinter as ctk

from .theme_23 import ThemeMixerSection
from .theme_1 import AVAILABLE_THEMES, WINDOW_BG
from .theme_defaults import (
    ROOT_DIR,
    BOARD_DEFAULTS_PATH,
    resolve_user_default_assets,
    resolve_board_default,
    _find_tier_entry,
)
from .theme_data import (
    load_user_data,
    save_user_data,
    reload_global_theme,
    apply_and_save_theme,
    handle_board_background_upload,
    handle_remove_board_background,
    select_existing_board_asset,
    select_existing_square_tiles,
    DEFAULTS_FILE,
    _load_json_dict,
)
from .theme_contrast import darken_medium_border_ring, ensure_theme_contrast
from . import theme_view
import gui.app_state as state

BOARD_THEMES_PATH = ROOT_DIR / "board_themes.json"


class ThemeChooserWindow(ThemeMixerSection):
    """Theme/palette application, board/tile asset selection, and UI refresh."""

    def sync_asset_selectors_from_state(self):
        """Syncs Board, Dark Tile, and Light Tile pull-down values from resolved state."""
        user_data = load_user_data()
        hue = user_data.get("last_active_hue") or "Yellow"
        tier = user_data.get("last_active_tier") or "Dark"
        assets = resolve_user_default_assets(hue, tier)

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

    def on_board_asset_selected(self, selected_name: str):
        chosen = (
            None
            if (not selected_name or selected_name == theme_view.NONE_OPTION_LABEL)
            else selected_name
        )
        select_existing_board_asset(chosen)
        self.sync_asset_selectors_from_state()
        self._refresh_parent()

    def on_tile_selection_changed(self, _selected_value: str):
        raw_dark = self.selected_dark_tile_var.get()
        raw_light = self.selected_light_tile_var.get()

        dark_tile = (
            None
            if (not raw_dark or raw_dark == theme_view.NONE_OPTION_LABEL)
            else raw_dark
        )
        light_tile = (
            None
            if (
                not raw_light
                or raw_light
                in (theme_view.SKIP_LIGHT_TILE_LABEL, theme_view.NONE_OPTION_LABEL)
            )
            else raw_light
        )

        select_existing_square_tiles(dark_tile, light_tile)
        self.sync_asset_selectors_from_state()
        self._refresh_parent()

    def _refresh_parent(self):
        reload_global_theme()
        if hasattr(theme_view, "refresh_theme_view"):
            try:
                theme_view.refresh_theme_view(self)
            except Exception as e:
                print(f"[THEME CHOOSER] Error refreshing theme view: {e}")
        try:
            if callable(self.on_refresh):
                self.on_refresh()
            elif hasattr(state, "refresh_active_ui") and state.refresh_active_ui():
                pass
            elif self.master is not None and hasattr(self.master, "refresh_theme"):
                self.master.refresh_theme()
        except Exception as e:
            import traceback

            traceback.print_exc()
            print(f"[THEME CHOOSER] Error refreshing parent UI: {e}")

    def select_board_background(self):
        self.attributes("-topmost", False)
        try:
            file_path = ctk.filedialog.askopenfilename(
                title="Select Board Background Image",
                filetypes=[("Image Files", "*.png *.jpg *.jpeg *.bmp *.gif")],
                parent=self,
            )
        finally:
            if self.winfo_exists():
                self.attributes("-topmost", True)
        if file_path:
            handle_board_background_upload(file_path)
            self.sync_asset_selectors_from_state()
            self._refresh_parent()

    def remove_board_background(self):
        handle_remove_board_background()
        self.sync_asset_selectors_from_state()
        self._refresh_parent()

    def _lookup_board_theme_entry(self, hue: str, tier: str) -> dict:
        """Looks up (hue, tier) board/tile assignment from board_defaults.json first."""
        if str(hue).lower() == "red" and str(tier).lower() == "medium":
            return {}

        board_defaults = _load_json_dict(BOARD_DEFAULTS_PATH)
        default_entry = _find_tier_entry(board_defaults, hue, tier)
        if isinstance(default_entry, dict) and default_entry:
            return default_entry

        board_themes = _load_json_dict(BOARD_THEMES_PATH)
        entry = _find_tier_entry(board_themes, hue, tier)
        if isinstance(entry, dict) and entry:
            return entry

        return resolve_board_default(hue, tier) or {}

    def _apply_board_default_for_hue_tier(self, hue: str, tier: str):
        slot_cfg = self._lookup_board_theme_entry(hue, tier)
        board_bg = slot_cfg.get("board_bg_image")
        dark_tile = slot_cfg.get("dark_square_image")
        light_tile = slot_cfg.get("light_square_image")

        user_data = load_user_data()
        active_theme = dict(user_data.get("active_theme") or {})
        t_state = dict(user_data.get("square_tile_state") or {})
        b_state = dict(user_data.get("board_background_state") or {})

        if board_bg:
            active_theme["board_bg_image"] = board_bg
            active_theme["board_bg_disabled"] = False
            active_theme.pop("dark_square_image", None)
            active_theme.pop("light_square_image", None)
            t_state["active_dark_tile"] = None
            t_state["active_light_tile"] = None
            b_state["active_board_file"] = Path(board_bg).name
            b_state["resolved_board_file"] = Path(board_bg).name
            b_state["disabled"] = False
            user_data["board_bg_image"] = board_bg
            user_data["board_bg_disabled"] = False
        elif dark_tile or light_tile:
            active_theme.pop("board_bg_image", None)
            active_theme["board_bg_disabled"] = True
            b_state["disabled"] = True
            b_state.pop("active_board_file", None)
            b_state.pop("resolved_board_file", None)
            user_data["board_bg_image"] = None
            user_data["board_bg_disabled"] = True
            if dark_tile:
                active_theme["dark_square_image"] = dark_tile
                t_state["active_dark_tile"] = Path(dark_tile).name
            else:
                active_theme.pop("dark_square_image", None)
                t_state["active_dark_tile"] = None
            if light_tile:
                active_theme["light_square_image"] = light_tile
                t_state["active_light_tile"] = Path(light_tile).name
            else:
                active_theme.pop("light_square_image", None)
                t_state["active_light_tile"] = None
        else:
            active_theme["board_bg_image"] = None
            active_theme.pop("dark_square_image", None)
            active_theme.pop("light_square_image", None)
            active_theme["board_bg_disabled"] = False
            b_state["disabled"] = False
            t_state["active_dark_tile"] = None
            t_state["active_light_tile"] = None
            b_state.pop("active_board_file", None)
            b_state.pop("resolved_board_file", None)
            user_data["board_bg_image"] = None
            user_data["board_bg_disabled"] = False

        if isinstance(user_data.get("custom_mixed_theme"), dict):
            mixed_copy = dict(user_data["custom_mixed_theme"])
            mixed_copy["board_bg_image"] = active_theme.get("board_bg_image")
            mixed_copy["board_bg_disabled"] = active_theme.get("board_bg_disabled", False)
            if "dark_square_image" in active_theme:
                mixed_copy["dark_square_image"] = active_theme["dark_square_image"]
            else:
                mixed_copy.pop("dark_square_image", None)
            if "light_square_image" in active_theme:
                mixed_copy["light_square_image"] = active_theme["light_square_image"]
            else:
                mixed_copy.pop("light_square_image", None)
            user_data["custom_mixed_theme"] = mixed_copy

        user_data["active_theme"] = active_theme
        user_data["square_tile_state"] = t_state
        user_data["board_background_state"] = b_state
        save_user_data(user_data, replace=True)

    def _resolve_layered_tier_palette(self, hue, tier):
        """Resolves (hue, tier) across: 1) user_themes.json custom_themes, 2) theme_defaults.json, 3) Red Medium fallback."""
        user_data = load_user_data()
        custom_themes = (
            user_data.get("custom_themes")
            if isinstance(user_data.get("custom_themes"), dict)
            else {}
        )

        def lookup_in(source_root, target_hue, target_tier):
            if not isinstance(source_root, dict) or not target_hue:
                return None
            hue_block = source_root.get(target_hue)
            if not isinstance(hue_block, dict):
                for k, v in source_root.items():
                    if (
                        isinstance(k, str)
                        and k.lower() == str(target_hue).lower()
                        and isinstance(v, dict)
                    ):
                        hue_block = v
                        break
            if not isinstance(hue_block, dict):
                return None
            if target_tier and isinstance(hue_block.get(target_tier), dict):
                return hue_block[target_tier]
            if target_tier:
                for k, v in hue_block.items():
                    if (
                        isinstance(k, str)
                        and k.lower() == str(target_tier).lower()
                        and isinstance(v, dict)
                    ):
                        return v
            return None

        user_tier = lookup_in(custom_themes, hue, tier)
        if isinstance(user_tier, dict) and user_tier:
            return user_tier

        defaults_root = _load_json_dict(DEFAULTS_FILE)
        default_tier = lookup_in(defaults_root, hue, tier)
        if isinstance(default_tier, dict) and default_tier:
            return default_tier

        red_medium = lookup_in(defaults_root, "Red", "Medium")
        if isinstance(red_medium, dict) and red_medium:
            return red_medium

        return {}

    def apply_theme_live(self, hue, tier):
        try:
            tier_data = self._resolve_layered_tier_palette(hue, tier)
            if not tier_data:
                tiers = AVAILABLE_THEMES.get(hue, {})
                if tiers:
                    tier_data = list(tiers.values())[0]
            tier_data = darken_medium_border_ring(tier_data, tier)

            mixer_state = {
                "color1_hue": hue,
                "color2_hue": hue,
                "color1_tier": tier,
                "color2_tier": tier,
                "group_columns": self.group_columns,
                "group_locks": self.group_locked,
                "var_columns": self.var_columns,
            }
            entry = {
                "label": f"{hue} ({tier})",
                "type": "standard",
                **mixer_state,
            }

            user_data = load_user_data()
            user_data["active_theme"] = tier_data
            user_data.pop("custom_mixed_theme", None)
            user_data["last_active_hue"] = hue
            user_data["last_active_tier"] = tier
            user_data["mixer_state"] = mixer_state

            themes_list = list(user_data.get("current_themes", []))
            themes_list.insert(0, entry)
            user_data["current_themes"] = themes_list[:10]

            save_user_data(user_data, replace=True)
            self._apply_board_default_for_hue_tier(hue, tier)

            reload_global_theme()
            self.sync_asset_selectors_from_state()

            self.board_combo_var.set(hue)
            self.ui_combo_var.set(hue)
            self.board_tier_var.set(tier)
            self.ui_tier_var.set(tier)
            self._refresh_parent()
        except Exception as e:
            print(f"[THEME] Error applying standard theme: {e}")

    def apply_mixed_theme(self):
        color1_hue = self.board_combo_var.get()
        color2_hue = self.ui_combo_var.get()
        c1_tier = self.board_tier_var.get()
        c2_tier = self.ui_tier_var.get()

        try:
            c1_base = self._resolve_layered_tier_palette(color1_hue, c1_tier)
            c2_base = self._resolve_layered_tier_palette(color2_hue, c2_tier)

            mixed_tier = {}
            for var, col in self.var_columns.items():
                if col == 2:
                    val = (
                        c1_base.get(var)
                        if c1_base.get(var) is not None
                        else c2_base.get(var)
                    )
                else:
                    val = (
                        c2_base.get(var)
                        if c2_base.get(var) is not None
                        else c1_base.get(var)
                    )
                if val is None:
                    val = (
                        c1_base.get("btn_initial")
                        or c2_base.get("btn_initial")
                        or WINDOW_BG
                    )
                mixed_tier[var] = val

            ring_tier = (
                c1_tier if self.var_columns.get("border_ring") == 2 else c2_tier
            )
            mixed_tier = darken_medium_border_ring(mixed_tier, ring_tier)
            mixed_tier = ensure_theme_contrast(mixed_tier)

            theme_entry = {
                "label": f"{color1_hue} ({c1_tier}) + {color2_hue} ({c2_tier}) [Mixed]",
                "type": "mixed",
                "color1_hue": color1_hue,
                "color1_tier": c1_tier,
                "color2_hue": color2_hue,
                "color2_tier": c2_tier,
                "group_columns": self.group_columns,
                "group_locks": self.group_locked,
                "var_columns": self.var_columns,
            }
            apply_and_save_theme(mixed_tier, entry_metadata=theme_entry)
            user_data = load_user_data()
            user_data["custom_mixed_theme"] = mixed_tier
            user_data["mixer_state"] = {
                "color1_hue": color1_hue,
                "color2_hue": color2_hue,
                "color1_tier": c1_tier,
                "color2_tier": c2_tier,
                "group_columns": dict(self.group_columns),
                "group_locks": dict(self.group_locked),
                "var_columns": dict(self.var_columns),
            }
            save_user_data(user_data, replace=True)
            self._apply_board_default_for_hue_tier(color1_hue, c1_tier)
            reload_global_theme()
            self.sync_asset_selectors_from_state()

            self.board_combo_var.set(color1_hue)
            self.ui_combo_var.set(color2_hue)
            self.board_tier_var.set(c1_tier)
            self.ui_tier_var.set(c2_tier)
            self._refresh_parent()
        except Exception as e:
            print(f"[THEME] Error applying mixed theme: {e}")