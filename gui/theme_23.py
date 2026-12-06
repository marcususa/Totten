import customtkinter as ctk

from .theme_1 import (
    ThemeChooserBase,
    SURFACE_BG,
    NEUTRAL_RING,
    BTN_BG,
    BTN_HOVER,
    TEXT_PRIMARY,
)
from .theme_data import load_user_data, save_user_data
from . import theme_view


class ThemeMixerSection(ThemeChooserBase):
    """Columns 2 & 3 mixer controls, variable containers, and mixer state handlers."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._build_mixer_column()
        theme_view.populate_variable_lists(self)
        self.fit_window_to_content(center=True)

    def _build_mixer_column(self):
        right_column = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        right_column.grid(row=0, column=1, sticky="nsew", padx=(18, 0), pady=0)
        right_column.grid_columnconfigure(0, weight=1, uniform="mixer_cols")
        right_column.grid_columnconfigure(1, weight=1, uniform="mixer_cols")
        right_column.grid_rowconfigure(1, weight=1)

        dropdowns_container = ctk.CTkFrame(right_column, fg_color="transparent")
        dropdowns_container.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 12))
        dropdowns_container.grid_columnconfigure(0, weight=1, uniform="mixer_cols")
        dropdowns_container.grid_columnconfigure(1, weight=1, uniform="mixer_cols")

        # Color 1 Dropdown & Tiers
        col2_sub = ctk.CTkFrame(dropdowns_container, fg_color="transparent")
        col2_sub.grid(row=0, column=0, sticky="ew", padx=(0, 12), pady=0)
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
            value=self.saved_hue1 if self.saved_hue1 in self.hue_choices else self.default_hue
        )
        self.board_dropdown = ctk.CTkComboBox(
            ctrl_col2,
            values=self.hue_choices,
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
        col3_sub.grid(row=0, column=1, sticky="ew", padx=(12, 0), pady=0)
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
            value=self.saved_hue2 if self.saved_hue2 in self.hue_choices else self.default_hue
        )
        self.ui_dropdown = ctk.CTkComboBox(
            ctrl_col3,
            values=self.hue_choices,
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

        # Variable Containers (unlabeled column headers removed)
        var_containers_frame = ctk.CTkFrame(right_column, fg_color="transparent")
        var_containers_frame.grid(row=1, column=0, columnspan=2, sticky="nsew", pady=0)
        var_containers_frame.grid_columnconfigure(0, weight=1, uniform="mixer_cols")
        var_containers_frame.grid_columnconfigure(1, weight=1, uniform="mixer_cols")
        var_containers_frame.grid_rowconfigure(0, weight=1)

        self.vars_container_col2 = ctk.CTkFrame(var_containers_frame, fg_color="transparent")
        self.vars_container_col2.grid(row=0, column=0, sticky="nsew", padx=(0, 12), pady=0)
        self.vars_container_col2.grid_columnconfigure(0, weight=1)

        self.vars_container_col3 = ctk.CTkFrame(var_containers_frame, fg_color="transparent")
        self.vars_container_col3.grid(row=0, column=1, sticky="nsew", padx=(12, 0), pady=0)
        self.vars_container_col3.grid_columnconfigure(0, weight=1)

    def fit_window_to_content(self, center=False):
        """Sizes the window to show all variables, Board Background controls, and Apply Changes."""
        if not self.winfo_exists():
            return
        self.update_idletasks()
        screen_width = self.winfo_screenwidth()
        screen_height = self.winfo_screenheight()

        req_width = self.winfo_reqwidth() + 72
        req_height = self.winfo_reqheight() + 48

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

    def save_mixer_state(self):
        try:
            color1_hue = self.board_combo_var.get()
            color2_hue = self.ui_combo_var.get()
            c1_tier = self.board_tier_var.get()
            c2_tier = self.ui_tier_var.get()

            user_data = load_user_data()
            existing_mixer = (
                user_data.get("mixer_state")
                if isinstance(user_data.get("mixer_state"), dict)
                else {}
            )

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
                    top_entry["label"] = (
                        f"{color1_hue} ({c1_tier}) + {color2_hue} ({c2_tier}) [Mixed]"
                    )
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