import unittest

from gui.scrollbar_theme import (
    configure_ttk_scrollbar_styles,
    ctk_scrollable_frame_scrollbar_options,
    ctk_scrollbar_options,
    ctk_textbox_scrollbar_options,
)


class FakeTtkStyle:
    def __init__(self):
        self.configured = {}
        self.mapped = {}

    def configure(self, style_name, **options):
        self.configured[style_name] = options

    def map(self, style_name, **options):
        self.mapped[style_name] = options


class ScrollbarThemeTests(unittest.TestCase):
    def setUp(self):
        self.theme = {
            "bg_panel": "#182238",
            "bg_surface": "#101827",
            "btn_initial": "#2455a4",
            "btn_hover": "#3977d3",
            "border_color": "#78a6e8",
            "text_primary": "#f8fafc",
            "text_secondary": "#cbd5e1",
        }

    def test_ttk_scrollbars_use_theme_colors_in_both_orientations(self):
        style = FakeTtkStyle()

        configure_ttk_scrollbar_styles(style, self.theme)

        for style_name in ("Vertical.TScrollbar", "Horizontal.TScrollbar"):
            self.assertEqual(style.configured[style_name]["background"], "#2455a4")
            self.assertEqual(style.configured[style_name]["troughcolor"], "#101827")
            self.assertEqual(style.configured[style_name]["bordercolor"], "#78a6e8")
            self.assertEqual(
                style.mapped[style_name]["background"],
                [("pressed", "#3977d3"), ("active", "#3977d3")],
            )

    def test_customtkinter_scrollbar_options_follow_the_theme(self):
        self.assertEqual(
            ctk_scrollable_frame_scrollbar_options(theme=self.theme),
            {
                "scrollbar_fg_color": "#182238",
                "scrollbar_button_color": "#2455a4",
                "scrollbar_button_hover_color": "#3977d3",
            },
        )
        self.assertEqual(
            ctk_textbox_scrollbar_options(self.theme),
            {
                "scrollbar_button_color": "#2455a4",
                "scrollbar_button_hover_color": "#3977d3",
            },
        )
        self.assertEqual(
            ctk_scrollbar_options(self.theme),
            {
                "fg_color": "#182238",
                "button_color": "#2455a4",
                "button_hover_color": "#3977d3",
            },
        )

    def test_scrollable_frame_track_can_match_its_surface(self):
        options = ctk_scrollable_frame_scrollbar_options("#101827", self.theme)

        self.assertEqual(options["scrollbar_fg_color"], "#101827")


if __name__ == "__main__":
    unittest.main()