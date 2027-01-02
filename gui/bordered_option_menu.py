import customtkinter as ctk


class BorderedOptionMenu(ctk.CTkFrame):
    """Adds a theme-colored border around a CustomTkinter option menu."""

    def __init__(self, master, *, border_color, border_width=1, **menu_kwargs):
        border_width = max(0, int(border_width))
        corner_radius = menu_kwargs.get("corner_radius", 6)

        super().__init__(
            master,
            fg_color="transparent",
            border_color=border_color,
            border_width=border_width,
            corner_radius=corner_radius,
        )

        menu_kwargs["corner_radius"] = max(0, corner_radius - border_width)
        self.option_menu = ctk.CTkOptionMenu(self, **menu_kwargs)
        self.option_menu.pack(
            fill="both",
            expand=True,
            padx=border_width,
            pady=border_width,
        )