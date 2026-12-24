import unittest

from gui.theme_contrast import (
    contrast_ratio,
    ensure_foreground_contrast,
    ensure_theme_contrast,
)


class ThemeContrastTests(unittest.TestCase):
    def test_light_text_is_corrected_for_light_surfaces(self):
        theme = {
            "bg_panel": "#fef2f2",
            "bg_surface": "#fee2e2",
            "bg_elevated": "#eed4d4",
            "bg_recessed": "#e9dede",
            "text_primary": "#ffffff",
            "text_secondary": "#eeeeee",
            "status_text": "#ddddff",
            "eval_green": "#1fa73b",
        }

        adjusted = ensure_theme_contrast(theme)

        for foreground_key in (
            "text_primary",
            "text_secondary",
            "status_text",
            "eval_green",
        ):
            for background_key in ("bg_panel", "bg_surface", "bg_elevated", "bg_recessed"):
                self.assertGreaterEqual(
                    contrast_ratio(adjusted[foreground_key], theme[background_key]),
                    4.5,
                    f"{foreground_key} is unreadable on {background_key}",
                )

    def test_active_tracker_text_is_checked_against_its_own_background(self):
        theme = {
            "active_tracker_bg": "#f87171",
            "active_tracker_fg": "#ffffff",
        }

        adjusted = ensure_theme_contrast(theme)

        self.assertGreaterEqual(
            contrast_ratio(adjusted["active_tracker_fg"], theme["active_tracker_bg"]),
            4.5,
        )

    def test_readable_colors_and_input_theme_are_preserved(self):
        theme = {
            "bg_panel": "#1f2937",
            "bg_surface": "#111827",
            "text_primary": "#ffffff",
            "text_secondary": "#d1d5db",
        }

        adjusted = ensure_theme_contrast(theme)

        self.assertEqual(adjusted["text_primary"], theme["text_primary"])
        self.assertEqual(adjusted["text_secondary"], theme["text_secondary"])
        self.assertEqual(theme["text_primary"], "#ffffff")

    def test_button_foreground_improves_contrast_across_blue_states(self):
        text_color = "#1f2937"
        button_backgrounds = ("#3b82f6", "#1d4ed8")

        adjusted_text_color = ensure_foreground_contrast(text_color, button_backgrounds)

        self.assertGreater(
            min(contrast_ratio(adjusted_text_color, background) for background in button_backgrounds),
            min(contrast_ratio(text_color, background) for background in button_backgrounds),
        )


if __name__ == "__main__":
    unittest.main()