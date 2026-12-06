from pathlib import Path
import customtkinter as ctk

from .theme_defaults import resolve_board_default
from .theme_data import (
    load_all_themes,
    load_user_data,
    save_user_data,
    reload_global_theme,
    apply_and_save_theme,
    handle_board_background_upload,
    handle_remove_board_background,
    select_existing_board_asset,
    select_existing_square_tiles,
)
from . import theme_view
import gui.app_state as state

AVAILABLE_THEMES = load_all_themes()

WINDOW_BG = "#363636"
SURFACE_BG = "#2b2b2b"
NEUTRAL_RING = "#000000"
BTN_BG = "#1e3a8a"
BTN_HOVER = "#172554"
TEXT_PRIMARY = "#ffffff"
TEXT_SECONDARY = "#e5e7eb"


class ThemeChooserWindow(ctk.CTkToplevel):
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
                "valid_move_dot", "check_indicator", "border_color",
                "active_tracker_bg", "active_tracker_fg",
            ],
            "Buttons": ["btn_initial", "btn_hover", "btn_active", "btn_disabled"],
            "Pills": ["pill_bg", "pill_hover", "pill_border"],
            "Extras": [
                "accent_color", "link_color",
                "progress_bg", "progress_fill", "text_secondary", "eval_default",
            ],
        }

        default_group_columns = {
            "Background": 2, "Layout": 2, "Text": 2, "Status": 2,
            "Board": 3, "Board Elements": 3, "Buttons": 3, "Pills": 3, "Extras": 3,
        }

        user_data = load_user_data()
        mixer_state = user_data.get("mixer_state") if isinstance(user_data.get("mixer_state"), dict) else {}
        current_themes_list = user_data.get("current_themes") if isinstance(user_data.get("current_themes"), list) else []
        latest_theme = current_themes_list[0] if (current_themes_list and isinstance(current_themes_list[0], dict)) else {}

        saved_hue1 = (
            mixer_state.get("color1_hue")
            or latest_theme.get("color1_hue")
            or user_data.get("last_active_hue")
        )
        saved_hue2 = (
            mixer_state.get("color2_hue")
            or latest_theme.get("color2_hue")
            or saved_hue1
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

        saved_group_cols = latest_theme.get("group_columns") or mixer_state.get("group_columns", {})
        saved_group_locks = latest_theme.get("group_locks") or mixer_state.get("group_locks", {})
        saved_var_cols = latest_theme.get("var_columns") or mixer_state.get("var_columns", {})

        hue_choices = list(AVAILABLE_THEMES.keys())
        default_hue = "Yellow" if "Yellow" in hue_choices else (hue_choices[0] if hue_choices else "Yellow")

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
        self.selected_light_tile_var = ctk.StringVar(value=theme_view.SKIP_LIGHT_TILE_LABEL)
        self.sync_asset_selectors_from_state()

        # Main Layout Container
        main_frame = ctk.CTkFrame(self, fg_color=WINDOW_BG, corner_radius=0)
        main_frame.pack(fill="both", expand=True, padx=15, pady=15)
        main_frame.grid_columnconfigure(0, weight=1)
        main_frame.grid_columnconfigure(1, weight=1)
        main_frame.grid_rowconfigure(0, weight=1)

        # LEFT COLUMN: Theme Swatches Grid
        left_column = ctk.CTkFrame(main_frame, fg_color="transparent")
        left_column.grid(row=0, column=0, sticky="nsew", padx=(0, 10), pady=0)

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
                    swatch_color = (
                        tier_data.get("dark_square")
                        or tier_data.get("light_square")
                        or BTN_BG
                    )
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

        # RIGHT COLUMN: Mixer Controls & Variables
        right_column = ctk.CTkFrame(main_frame, fg_color="transparent")
        right_column.grid(row=0, column=1, sticky="nsew", padx=(10, 0), pady=0)
        right_column.grid_columnconfigure(0, weight=1)
        right_column.grid_columnconfigure(1, weight=1)
        right_column.grid_rowconfigure(2, weight=1)

        dropdowns_container = ctk.CTkFrame(right_column, fg_color="transparent")
        dropdowns_container.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 10))
        dropdowns_container.grid_columnconfigure(0, weight=1)
        dropdowns_container.grid_columnconfigure(1, weight=1)

        # Color 1 Dropdown & Tiers
        col2_sub = ctk.CTkFrame(dropdowns_container, fg_color="transparent")
        col2_sub.grid(row=0, column=0, sticky="ew", padx=(0, 5), pady=0)
        self.color1_lbl = ctk.CTkLabel(
            col2_sub,
            text="Color 1",
            font=("Arial", 14, "bold"),
            text_color=TEXT_PRIMARY,
        )
        self.color1_lbl.pack(anchor="w", pady=(0, 4))
        ctrl_col2 = ctk.CTkFrame(col2_sub, fg_color="transparent")
        ctrl_col2.pack(fill="x")

        self.board_combo_var = ctk.StringVar(
            value=saved_hue1 if saved_hue1 in hue_choices else default_hue
        )
        self.board_dropdown = ctk.CTkComboBox(
            ctrl_col2,
            values=hue_choices,
            variable=self.board_combo_var,
            font=("Arial", 11),
            height=26,
            width=95,
            fg_color=SURFACE_BG,
            border_color=NEUTRAL_RING,
            button_color=BTN_BG,
            button_hover_color=BTN_HOVER,
            text_color=TEXT_PRIMARY,
            command=self._on_color1_changed,
        )
        self.board_dropdown.pack(side="left", padx=(0, 4))

        tiers_frame_col2 = ctk.CTkFrame(ctrl_col2, fg_color="transparent")
        tiers_frame_col2.pack(side="left", fill="x", expand=True)
        self.board_tier_btns = {}
        for t_code, t_name in [("L", "Light"), ("M", "Medium"), ("D", "Dark")]:
            btn = ctk.CTkButton(
                tiers_frame_col2,
                text=t_code,
                width=22,
                height=22,
                corner_radius=3,
                font=("Arial", 10, "bold"),
                border_width=1.5,
                border_color=NEUTRAL_RING,
                command=lambda name=t_name: theme_view.set_tier(self, self.board_tier_var, name),
            )
            btn.pack(side="left", padx=2)
            self.board_tier_btns[t_name] = btn
        theme_view.update_tier_buttons(self.board_tier_var, self.board_tier_btns)

        # Color 2 Dropdown & Tiers
        col3_sub = ctk.CTkFrame(dropdowns_container, fg_color="transparent")
        col3_sub.grid(row=0, column=1, sticky="ew", padx=(5, 0), pady=0)
        self.color2_lbl = ctk.CTkLabel(
            col3_sub,
            text="Color 2",
            font=("Arial", 14, "bold"),
            text_color=TEXT_PRIMARY,
        )
        self.color2_lbl.pack(anchor="w", pady=(0, 4))
        ctrl_col3 = ctk.CTkFrame(col3_sub, fg_color="transparent")
        ctrl_col3.pack(fill="x")

        self.ui_combo_var = ctk.StringVar(
            value=saved_hue2 if saved_hue2 in hue_choices else default_hue
        )
        self.ui_dropdown = ctk.CTkComboBox(
            ctrl_col3,
            values=hue_choices,
            variable=self.ui_combo_var,
            font=("Arial", 11),
            height=26,
            width=95,
            fg_color=SURFACE_BG,
            border_color=NEUTRAL_RING,
            button_color=BTN_BG,
            button_hover_color=BTN_HOVER,
            text_color=TEXT_PRIMARY,
            command=self._on_color2_changed,
        )
        self.ui_dropdown.pack(side="left", padx=(0, 4))

        tiers_frame_col3 = ctk.CTkFrame(ctrl_col3, fg_color="transparent")
        tiers_frame_col3.pack(side="left", fill="x", expand=True)
        self.ui_tier_btns = {}
        for t_code, t_name in [("L", "Light"), ("M", "Medium"), ("D", "Dark")]:
            btn = ctk.CTkButton(
                tiers_frame_col3,
                text=t_code,
                width=22,
                height=22,
                corner_radius=3,
                font=("Arial", 10, "bold"),
                border_width=1.5,
                border_color=NEUTRAL_RING,
                command=lambda name=t_name: theme_view.set_tier(self, self.ui_tier_var, name),
            )
            btn.pack(side="left", padx=2)
            self.ui_tier_btns[t_name] = btn
        theme_view.update_tier_buttons(self.ui_tier_var, self.ui_tier_btns)

        # Variable Headers & Containers
        var_headers_frame = ctk.CTkFrame(right_column, fg_color="transparent")
        var_headers_frame.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(4, 4))
        var_headers_frame.grid_columnconfigure(0, weight=1)
        var_headers_frame.grid_columnconfigure(1, weight=1)
        self.col1_var_lbl = ctk.CTkLabel(
            var_headers_frame,
            text="Column 1 Variables:",
            font=("Arial", 11, "bold"),
            text_color=TEXT_PRIMARY,
        )
        self.col1_var_lbl.grid(row=0, column=0, sticky="w", padx=(0, 5))
        self.col2_var_lbl = ctk.CTkLabel(
            var_headers_frame,
            text="Column 2 Variables:",
            font=("Arial", 11, "bold"),
            text_color=TEXT_PRIMARY,
        )
        self.col2_var_lbl.grid(row=0, column=1, sticky="w", padx=(5, 0))

        var_containers_frame = ctk.CTkFrame(right_column, fg_color="transparent")
        var_containers_frame.grid(row=2, column=0, columnspan=2, sticky="nsew", pady=0)
        var_containers_frame.grid_columnconfigure(0, weight=1)
        var_containers_frame.grid_columnconfigure(1, weight=1)
        var_containers_frame.grid_rowconfigure(0, weight=1)

        self.vars_container_col2 = ctk.CTkFrame(var_containers_frame, fg_color="transparent")
        self.vars_container_col2.grid(row=0, column=0, sticky="nsew", padx=(0, 5), pady=0)
        self.vars_container_col2.grid_columnconfigure(0, weight=1)

        self.vars_container_col3 = ctk.CTkFrame(var_containers_frame, fg_color="transparent")
        self.vars_container_col3.grid(row=0, column=1, sticky="nsew", padx=(5, 0), pady=0)
        self.vars_container_col3.grid_columnconfigure(0, weight=1)

        theme_view.populate_variable_lists(self)
        self.fit_window_to_content(center=True)

    def sync_asset_selectors_from_state(self):
        """Syncs Board, Dark Tile, and Light Tile pull-down values from saved state."""
        user_data = load_user_data()
        b_state = user_data.get("board_background_state") if isinstance(user_data.get("board_background_state"), dict) else {}
        t_state = user_data.get("square_tile_state") if isinstance(user_data.get("square_tile_state"), dict) else {}
        active_theme = user_data.get("active_theme") if isinstance(user_data.get("active_theme"), dict) else {}

        dark_tile = t_state.get("active_dark_tile")
        if not dark_tile and isinstance(active_theme.get("dark_square_image"), str):
            dark_tile = Path(active_theme["dark_square_image"]).name

        light_tile = t_state.get("active_light_tile")
        if not light_tile and isinstance(active_theme.get("light_square_image"), str):
            light_tile = Path(active_theme["light_square_image"]).name

        board_file = None
        if not bool(user_data.get("board_bg_disabled", False)) and not dark_tile and not light_tile:
            board_file = b_state.get("active_board_file") or b_state.get("resolved_board_file")
            if not board_file and isinstance(user_data.get("board_bg_image"), str):
                board_file = Path(user_data["board_bg_image"]).name
            if not board_file and isinstance(active_theme.get("board_bg_image"), str):
                board_file = Path(active_theme["board_bg_image"]).name

        self.selected_board_asset_var.set(board_file or theme_view.NONE_OPTION_LABEL)
        self.selected_dark_tile_var.set(dark_tile or theme_view.NONE_OPTION_LABEL)
        self.selected_light_tile_var.set(light_tile or theme_view.SKIP_LIGHT_TILE_LABEL)

    def on_board_asset_selected(self, selected_name: str):
        chosen = None if (not selected_name or selected_name == theme_view.NONE_OPTION_LABEL) else selected_name
        select_existing_board_asset(chosen)
        self.sync_asset_selectors_from_state()
        self._refresh_parent()

    def on_tile_selection_changed(self, _selected_value: str):
        raw_dark = self.selected_dark_tile_var.get()
        raw_light = self.selected_light_tile_var.get()

        dark_tile = None if (not raw_dark or raw_dark == theme_view.NONE_OPTION_LABEL) else raw_dark
        light_tile = (
            None
            if (not raw_light or raw_light in (theme_view.SKIP_LIGHT_TILE_LABEL, theme_view.NONE_OPTION_LABEL))
            else raw_light
        )

        select_existing_square_tiles(dark_tile, light_tile)
        self.sync_asset_selectors_from_state()
        self._refresh_parent()

    def fit_window_to_content(self, center=False):
        """Sizes the window to show all variables, Board Background controls, and Apply Changes."""
        if not self.winfo_exists():
            return
        self.update_idletasks()
        screen_width = self.winfo_screenwidth()
        screen_height = self.winfo_screenheight()

        req_width = self.winfo_reqwidth() + 40
        req_height = self.winfo_reqheight() + 40

        window_width = min(req_width, screen_width - 40)
        window_height = min(req_height, screen_height - 60)

        self.minsize(window_width, window_height)
        if center:
            x_coord = max(0, int((screen_width / 2) - (window_width / 2)))
            y_coord = max(0, int((screen_height / 2) - (window_height / 2)))
            self.geometry(f"{window_width}x{window_height}+{x_coord}+{y_coord}")
        else:
            x_coord = max(0, min(self.winfo_x(), screen_width - window_width))
            y_coord = max(0, min(self.winfo_y(), screen_height - window_height))
            self.geometry(f"{window_width}x{window_height}+{x_coord}+{y_coord}")

    def _on_color1_changed(self, selected_hue):
        if selected_hue:
            self.board_combo_var.set(selected_hue)
            self.save_mixer_state()

    def _on_color2_changed(self, selected_hue):
        if selected_hue:
            self.ui_combo_var.set(selected_hue)
            self.save_mixer_state()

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

    def save_mixer_state(self):
        try:
            color1_hue = self.board_combo_var.get()
            color2_hue = self.ui_combo_var.get()
            c1_tier = self.board_tier_var.get()
            c2_tier = self.ui_tier_var.get()

            user_data = load_user_data()
            existing_mixer = user_data.get("mixer_state") if isinstance(user_data.get("mixer_state"), dict) else {}

            updated_mixer = {
                **existing_mixer,
                "color1_hue": color1_hue,
                "color2_hue": color2_hue,
                "color1_tier": c1_tier,
                "color2_tier": c2_tier,
                "group_columns": dict(self.group_columns),
                "group_locks": dict(self.group_locked),
                "var_columns": dict(self.var_columns),
            }
            user_data["mixer_state"] = updated_mixer

            current_themes = user_data.get("current_themes")
            if isinstance(current_themes, list) and current_themes and isinstance(current_themes[0], dict):
                top_entry = dict(current_themes[0])
                if top_entry.get("type") == "mixed":
                    top_entry["color1_hue"] = color1_hue
                    top_entry["color2_hue"] = color2_hue
                    top_entry["color1_tier"] = c1_tier
                    top_entry["color2_tier"] = c2_tier
                    top_entry["label"] = f"{color1_hue} ({c1_tier}) + {color2_hue} ({c2_tier}) [Mixed]"
                    top_entry["group_columns"] = dict(self.group_columns)
                    top_entry["group_locks"] = dict(self.group_locked)
                    top_entry["var_columns"] = dict(self.var_columns)
                current_themes = [top_entry, *current_themes[1:]]
                user_data["current_themes"] = current_themes

            save_user_data(user_data)
        except Exception as e:
            print(f"[THEME] Error saving mixer state: {e}")

    def toggle_group_lock(self, group_name):
        """Expands/collapses a group's variable rows without resetting individual variable columns."""
        self.group_locked[group_name] = not self.group_locked[group_name]
        theme_view.populate_variable_lists(self)
        self.fit_window_to_content(center=False)
        self.save_mixer_state()

    def swap_group_column(self, group_name):
        """Moves an entire collapsed group between Column 2 and Column 3 on explicit user click."""
        current_col = self.group_columns[group_name]
        new_col = 3 if current_col == 2 else 2
        self.group_columns[group_name] = new_col
        for var in self.variable_groups[group_name]:
            self.var_columns[var] = new_col
        theme_view.populate_variable_lists(self)
        self.fit_window_to_content(center=False)
        self.save_mixer_state()

    def swap_variable_column(self, var_name):
        """Moves a single variable between Column 2 and Column 3 on explicit user click."""
        current_col = self.var_columns[var_name]
        self.var_columns[var_name] = 3 if current_col == 2 else 2
        theme_view.populate_variable_lists(self)
        self.fit_window_to_content(center=False)
        self.save_mixer_state()

    def _apply_board_default_for_hue_tier(self, hue: str, tier: str):
        slot_cfg = resolve_board_default(hue, tier)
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
        elif dark_tile or light_tile:
            active_theme.pop("board_bg_image", None)
            active_theme["board_bg_disabled"] = True
            b_state["disabled"] = True
            b_state.pop("active_board_file", None)
            b_state.pop("resolved_board_file", None)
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
            active_theme.pop("board_bg_image", None)
            active_theme.pop("dark_square_image", None)
            active_theme.pop("light_square_image", None)
            active_theme["board_bg_disabled"] = False
            b_state["disabled"] = False
            t_state["active_dark_tile"] = None
            t_state["active_light_tile"] = None
            b_state.pop("active_board_file", None)
            b_state.pop("resolved_board_file", None)

        user_data.pop("board_bg_image", None)
        user_data.pop("board_bg_disabled", None)
        user_data["active_theme"] = active_theme
        user_data["square_tile_state"] = t_state
        user_data["board_background_state"] = b_state
        save_user_data(user_data, replace=True)

    def _resolve_layered_tier_palette(self, hue, tier):
        """Resolves (hue, tier) across: 1) user_themes.json custom_themes, 2) theme_defaults.json, 3) Red Medium fallback."""
        user_data = load_user_data()
        custom_themes = user_data.get("custom_themes") if isinstance(user_data.get("custom_themes"), dict) else {}

        def lookup_in(source_root, target_hue, target_tier):
            if not isinstance(source_root, dict) or not target_hue:
                return None
            hue_block = source_root.get(target_hue)
            if not isinstance(hue_block, dict):
                for k, v in source_root.items():
                    if isinstance(k, str) and k.lower() == str(target_hue).lower() and isinstance(v, dict):
                        hue_block = v
                        break
            if not isinstance(hue_block, dict):
                return None
            if target_tier and isinstance(hue_block.get(target_tier), dict):
                return hue_block[target_tier]
            if target_tier:
                for k, v in hue_block.items():
                    if isinstance(k, str) and k.lower() == str(target_tier).lower() and isinstance(v, dict):
                        return v
            return None

        user_tier = lookup_in(custom_themes, hue, tier)
        if isinstance(user_tier, dict) and user_tier:
            return user_tier

        from .theme_data import DEFAULTS_FILE, _load_json_dict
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
                    val = c1_base.get(var) if c1_base.get(var) is not None else c2_base.get(var)
                else:
                    val = c2_base.get(var) if c2_base.get(var) is not None else c1_base.get(var)
                if val is None:
                    val = (
                        c1_base.get("btn_initial")
                        or c2_base.get("btn_initial")
                        or WINDOW_BG
                    )
                mixed_tier[var] = val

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
            reload_global_theme()
            self.sync_asset_selectors_from_state()

            self.board_combo_var.set(color1_hue)
            self.ui_combo_var.set(color2_hue)
            self.board_tier_var.set(c1_tier)
            self.ui_tier_var.set(c2_tier)
            self._refresh_parent()
        except Exception as e:
            print(f"[THEME] Error applying mixed theme: {e}")
