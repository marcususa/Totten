from tkinter import ttk

from core.constants import THEME


def _theme_colors(theme=None):
    palette = theme if theme is not None else THEME
    bg_surface = palette.get("bg_surface") or palette.get("bg_panel") or "transparent"
    return {
        "track": palette.get("bg_panel") or bg_surface,
        "surface": bg_surface,
        "button": palette.get("btn_initial") or bg_surface,
        "hover": palette.get("btn_hover") or palette.get("btn_initial") or bg_surface,
        "border": palette.get("border_color") or bg_surface,
        "text": palette.get("text_primary") or palette.get("text_secondary") or bg_surface,
        "secondary_text": palette.get("text_secondary") or palette.get("text_primary") or bg_surface,
    }


def configure_ttk_scrollbar_styles(style, theme=None):
    colors = _theme_colors(theme)
    for style_name in ("Vertical.TScrollbar", "Horizontal.TScrollbar"):
        style.configure(
            style_name,
            background=colors["button"],
            troughcolor=colors["surface"],
            bordercolor=colors["border"],
            arrowcolor=colors["text"],
            darkcolor=colors["button"],
            lightcolor=colors["button"],
        )
        style.map(
            style_name,
            background=[("pressed", colors["hover"]), ("active", colors["hover"])],
            arrowcolor=[("disabled", colors["secondary_text"])],
        )


def apply_ttk_scrollbar_theme(master=None):
    style = ttk.Style(master)
    try:
        if style.theme_use() != "clam":
            style.theme_use("clam")
    except Exception:
        pass
    configure_ttk_scrollbar_styles(style)


def create_ttk_scrollbar(master, orient, command=None):
    apply_ttk_scrollbar_theme(master)
    options = {"orient": orient}
    if command is not None:
        options["command"] = command
    return ttk.Scrollbar(master, **options)


def ctk_scrollable_frame_scrollbar_options(track_color=None, theme=None):
    colors = _theme_colors(theme)
    return {
        "scrollbar_fg_color": track_color or colors["track"],
        "scrollbar_button_color": colors["button"],
        "scrollbar_button_hover_color": colors["hover"],
    }


def ctk_textbox_scrollbar_options(theme=None):
    colors = _theme_colors(theme)
    return {
        "scrollbar_button_color": colors["button"],
        "scrollbar_button_hover_color": colors["hover"],
    }


def ctk_scrollbar_options(theme=None):
    colors = _theme_colors(theme)
    return {
        "fg_color": colors["track"],
        "button_color": colors["button"],
        "button_hover_color": colors["hover"],
    }