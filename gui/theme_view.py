import customtkinter as ctk
from core.constants import THEME
from gui.bordered_option_menu import BorderedOptionMenu
from .theme_data import (
    get_active_theme_dict,
    list_board_assets,
    list_tile_assets,
)

WINDOW_BG = "#363636"
SURFACE_BG = "#2b2b2b"
NEUTRAL_RING = "#000000"
BTN_BG = "#1e3a8a"
BTN_HOVER = "#172554"
TEXT_PRIMARY = "#ffffff"
TEXT_SECONDARY = "#e5e7eb"

SKIP_LIGHT_TILE_LABEL = "None (Theme)"
NONE_OPTION_LABEL = "None"


def set_tier(window, tier_var, selected_name):
    """Sets the selected tier variable mutually exclusively and updates button appearances."""
    tier_var.set(selected_name)
    if tier_var == window.board_tier_var:
        update_tier_buttons(window.board_tier_var, window.board_tier_btns)
    else:
        update_tier_buttons(window.ui_tier_var, window.ui_tier_btns)
    window.save_mixer_state()


def update_tier_buttons(tier_var, btn_dict):
    """Styles the square tier buttons with black borders matching the theme editor."""
    current = tier_var.get()
    for t_name, btn in btn_dict.items():
        if not btn or not btn.winfo_exists():
            continue
        try:
            if t_name == current:
                btn.configure(
                    fg_color=BTN_BG,
                    hover_color=BTN_HOVER,
                    text_color=TEXT_PRIMARY,
                    border_color=NEUTRAL_RING,
                )
            else:
                btn.configure(
                    fg_color=SURFACE_BG,
                    hover_color=BTN_HOVER,
                    text_color=TEXT_SECONDARY,
                    border_color=NEUTRAL_RING,
                )
        except Exception as e:
            print(f"[THEME VIEW] Error updating tier button '{t_name}': {e}")


def _reconcile_zero_variable_categories(window):
    """Moves a category card to the target column when zero of its variables remain in its current column."""
    for group_name, variables in window.variable_groups.items():
        if not variables:
            continue
        current_col = window.group_columns.get(group_name, 2)
        other_col = 3 if current_col == 2 else 2
        remaining = [v for v in variables if window.var_columns.get(v, current_col) == current_col]
        if len(remaining) == 0 and any(window.var_columns.get(v) == other_col for v in variables):
            window.group_columns[group_name] = other_col


def populate_variable_lists(window):
    """Re-renders variable categories, moved variables, Apply Changes (col 2), and Board Background (col 3)."""
    if not window or not window.winfo_exists():
        return
    if not getattr(window, "vars_container_col2", None) or not getattr(window, "vars_container_col3", None):
        return
    if not window.vars_container_col2.winfo_exists() or not window.vars_container_col3.winfo_exists():
        return

    _reconcile_zero_variable_categories(window)

    for widget in window.vars_container_col2.winfo_children():
        widget.destroy()
    for widget in window.vars_container_col3.winfo_children():
        widget.destroy()

    for group_name, variables in window.variable_groups.items():
        g_col = window.group_columns[group_name]
        is_expanded = not window.group_locked[group_name]
        target_frame = window.vars_container_col2 if g_col == 2 else window.vars_container_col3

        group_frame = ctk.CTkFrame(
            target_frame,
            fg_color=SURFACE_BG,
            border_width=2,
            border_color=NEUTRAL_RING,
            corner_radius=8,
        )
        group_frame.pack(fill="x", pady=(4, 6), padx=1)

        g_header = ctk.CTkFrame(group_frame, fg_color="transparent")
        g_header.pack(fill="x", padx=6, pady=4)

        ctk.CTkLabel(
            g_header,
            text=group_name,
            font=("Arial", 11, "bold"),
            text_color=TEXT_PRIMARY,
        ).pack(side="left")

        right_ctrls = ctk.CTkFrame(g_header, fg_color="transparent")
        right_ctrls.pack(side="right")

        toggle_text = "-" if is_expanded else "+"
        ctk.CTkButton(
            right_ctrls,
            text=toggle_text,
            width=26,
            height=26,
            font=("Arial", 11, "bold"),
            fg_color=BTN_BG,
            hover_color=BTN_HOVER,
            text_color=TEXT_PRIMARY,
            border_width=1,
            border_color=NEUTRAL_RING,
            command=lambda g=group_name: window.toggle_group_lock(g),
        ).pack(side="left")

        if is_expanded:
            for var in variables:
                v_col = window.var_columns[var]
                if v_col != g_col:
                    continue

                v_row = ctk.CTkFrame(group_frame, fg_color="transparent")
                v_row.pack(fill="x", padx=6, pady=2)
                ctk.CTkLabel(
                    v_row,
                    text=var,
                    font=("Arial", 9),
                    text_color=TEXT_SECONDARY,
                ).pack(side="left", padx=(4, 0))

                var_arrow = "▶" if v_col == 2 else "◀"
                ctk.CTkButton(
                    v_row,
                    text=var_arrow,
                    width=26,
                    height=26,
                    font=("Arial", 11, "bold"),
                    fg_color=BTN_BG,
                    hover_color=BTN_HOVER,
                    text_color=TEXT_PRIMARY,
                    border_width=1,
                    border_color=NEUTRAL_RING,
                    command=lambda v=var: window.swap_variable_column(v),
                ).pack(side="right", padx=(2, 0))

        for var in variables:
            v_col = window.var_columns[var]
            if v_col != g_col:
                other_frame = (
                    window.vars_container_col2
                    if v_col == 2
                    else window.vars_container_col3
                )
                ind_row = ctk.CTkFrame(
                    other_frame,
                    fg_color=SURFACE_BG,
                    border_width=2,
                    border_color=NEUTRAL_RING,
                    corner_radius=8,
                )
                ind_row.pack(fill="x", pady=(2, 4), padx=1)

                inner = ctk.CTkFrame(ind_row, fg_color="transparent")
                inner.pack(fill="x", padx=6, pady=4)
                ctk.CTkLabel(
                    inner,
                    text=f"{group_name}: {var}",
                    font=("Arial", 9),
                    text_color=TEXT_SECONDARY,
                ).pack(side="left", padx=(4, 0))

                var_arrow = "▶" if v_col == 2 else "◀"
                ctk.CTkButton(
                    inner,
                    text=var_arrow,
                    width=26,
                    height=26,
                    font=("Arial", 11, "bold"),
                    fg_color=BTN_BG,
                    hover_color=BTN_HOVER,
                    text_color=TEXT_PRIMARY,
                    border_width=1,
                    border_color=NEUTRAL_RING,
                    command=lambda v=var: window.swap_variable_column(v),
                ).pack(side="right", padx=(2, 0))

    # Column 2 bottom action: Apply Changes
    apply_btn_frame = ctk.CTkFrame(window.vars_container_col2, fg_color="transparent")
    apply_btn_frame.pack(anchor="w", pady=(6, 0), padx=1)

    window.apply_changes_btn = ctk.CTkButton(
        apply_btn_frame,
        text="Apply Changes",
        font=("Arial", 11, "bold"),
        height=28,
        width=120,
        fg_color=BTN_BG,
        hover_color=BTN_HOVER,
        text_color=TEXT_PRIMARY,
        border_width=1,
        border_color=NEUTRAL_RING,
        command=window.apply_mixed_theme,
    )
    window.apply_changes_btn.pack(anchor="w")

    # Column 3 bottom section: Board Background controls (moved from Column 2)
    board_container_frame = ctk.CTkFrame(
        window.vars_container_col3,
        fg_color=SURFACE_BG,
        border_width=1,
        border_color=NEUTRAL_RING,
        corner_radius=6,
    )
    board_container_frame.pack(fill="x", pady=(4, 6), padx=1)

    board_row_frame = ctk.CTkFrame(board_container_frame, fg_color="transparent")
    board_row_frame.pack(fill="x", padx=6, pady=(4, 2))
    ctk.CTkLabel(
        board_row_frame,
        text="Board Background",
        font=("Arial", 11, "bold"),
        text_color=TEXT_PRIMARY,
    ).pack(side="left")

    right_bg_ctrls = ctk.CTkFrame(board_row_frame, fg_color="transparent")
    right_bg_ctrls.pack(side="right")

    ctk.CTkButton(
        right_bg_ctrls,
        text="+",
        width=26,
        height=26,
        font=("Arial", 11, "bold"),
        fg_color=BTN_BG,
        hover_color=BTN_HOVER,
        text_color=TEXT_PRIMARY,
        border_width=1,
        border_color=NEUTRAL_RING,
        command=window.select_board_background,
    ).pack(side="left", padx=(2, 0))

    ctk.CTkButton(
        right_bg_ctrls,
        text="X",
        width=26,
        height=26,
        font=("Arial", 11, "bold"),
        fg_color=BTN_BG,
        hover_color=BTN_HOVER,
        text_color=TEXT_PRIMARY,
        border_width=1,
        border_color=NEUTRAL_RING,
        command=window.remove_board_background,
    ).pack(side="left", padx=(2, 0))

    board_choices = [NONE_OPTION_LABEL, *list_board_assets()]
    tile_choices = list_tile_assets()
    dark_tile_choices = [NONE_OPTION_LABEL, *tile_choices]
    light_tile_choices = [SKIP_LIGHT_TILE_LABEL, *tile_choices]

    active_board_val = getattr(window, "selected_board_asset_var", None)
    if active_board_val is None:
        window.selected_board_asset_var = ctk.StringVar(value=NONE_OPTION_LABEL)
    current_board = window.selected_board_asset_var.get()
    if current_board not in board_choices:
        window.selected_board_asset_var.set(NONE_OPTION_LABEL)

    if getattr(window, "selected_dark_tile_var", None) is None:
        window.selected_dark_tile_var = ctk.StringVar(value=NONE_OPTION_LABEL)
    if window.selected_dark_tile_var.get() not in dark_tile_choices:
        window.selected_dark_tile_var.set(NONE_OPTION_LABEL)

    if getattr(window, "selected_light_tile_var", None) is None:
        window.selected_light_tile_var = ctk.StringVar(value=SKIP_LIGHT_TILE_LABEL)
    if window.selected_light_tile_var.get() not in light_tile_choices:
        window.selected_light_tile_var.set(SKIP_LIGHT_TILE_LABEL)

    selectors_frame = ctk.CTkFrame(board_container_frame, fg_color="transparent")
    selectors_frame.pack(fill="x", padx=6, pady=(2, 6))
    selectors_frame.grid_columnconfigure(1, weight=1)

    def _add_picker_row(row_idx, label_text, variable, values, on_select):
        ctk.CTkLabel(
            selectors_frame,
            text=label_text,
            font=("Arial", 10),
            text_color=TEXT_SECONDARY,
        ).grid(row=row_idx, column=0, sticky="w", padx=(2, 6), pady=2)

        menu = BorderedOptionMenu(
            selectors_frame,
            border_color=THEME.get("border_color", NEUTRAL_RING),
            values=values,
            variable=variable,
            font=("Arial", 10),
            height=24,
            fg_color=WINDOW_BG,
            button_color=BTN_BG,
            button_hover_color=BTN_HOVER,
            dropdown_fg_color=SURFACE_BG,
            dropdown_hover_color=BTN_HOVER,
            text_color=TEXT_PRIMARY,
            command=on_select,
        )
        menu.grid(row=row_idx, column=1, sticky="ew", pady=2)

    _add_picker_row(
        0,
        "Board:",
        window.selected_board_asset_var,
        board_choices,
        window.on_board_asset_selected,
    )
    _add_picker_row(
        1,
        "Dark Tile:",
        window.selected_dark_tile_var,
        dark_tile_choices,
        window.on_tile_selection_changed,
    )
    _add_picker_row(
        2,
        "Light Tile:",
        window.selected_light_tile_var,
        light_tile_choices,
        window.on_tile_selection_changed,
    )


def refresh_theme_view(window):
    """Refreshes chooser controls and variable lists without tracebacks."""
    if not window or not window.winfo_exists():
        return
    get_active_theme_dict()
    if hasattr(window, "sync_asset_selectors_from_state"):
        window.sync_asset_selectors_from_state()
    if hasattr(window, "board_tier_var") and hasattr(window, "board_tier_btns"):
        update_tier_buttons(window.board_tier_var, window.board_tier_btns)
    if hasattr(window, "ui_tier_var") and hasattr(window, "ui_tier_btns"):
        update_tier_buttons(window.ui_tier_var, window.ui_tier_btns)
    populate_variable_lists(window)
    if hasattr(window, "fit_window_to_content"):
        window.fit_window_to_content(center=False)