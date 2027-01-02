# theme_editor_view.py
import re
import tkinter as tk
import customtkinter as ctk
from PIL import Image, ImageTk
import colorsys
from core.constants import THEME
from gui.theme_editor_layout import THEME_DEFAULTS
from gui.scrollbar_theme import ctk_scrollable_frame_scrollbar_options

HEX_PATTERN = re.compile(r"^[0-9a-fA-F]{3}$|^[0-9a-fA-F]{6}$")

DARK_BG = "#2b2b2b"
DARK_RING = "#3f434a"


def _theme_color(key, fallback_key="text_primary"):
    """Resolves a theme color from THEME without hardcoded hex values."""
    val = THEME.get(key)
    if val:
        return val
    fb = THEME.get(fallback_key)
    if fb:
        return fb
    return THEME.get("bg_surface", "transparent")


def normalize_hex_code(raw_text):
    """Strips whitespace and '#' prefixes; returns normalized '#rrggbb' or None if blank/invalid."""
    if raw_text is None:
        return None
    cleaned = str(raw_text).strip().lstrip("#").strip()
    if not cleaned or not HEX_PATTERN.match(cleaned):
        return None
    if len(cleaned) == 3:
        cleaned = "".join(ch * 2 for ch in cleaned)
    return f"#{cleaned.lower()}"


def _contrast_text_for_hex(hex_color):
    """Returns readable white or dark text based on background luminance."""
    norm = normalize_hex_code(hex_color)
    if not norm:
        return "#ffffff"
    hx = norm.lstrip("#")
    r, g, b = (int(hx[i:i + 2], 16) for i in (0, 2, 4))
    luminance = (0.299 * r + 0.587 * g + 0.114 * b)
    return "#111111" if luminance > 150 else "#ffffff"


def update_dropdown_thumbnails(self, hue_name, tier_name):
    """Updates the hue pull-down menu color while keeping the Light/Medium/Dark menu fixed."""
    tier_palette = (
        self.active_themes.get(hue_name, {}).get(tier_name)
        or THEME_DEFAULTS.get(hue_name, {}).get(tier_name)
        or {}
    )

    # Color (hue) pull-down reflects the theme's primary/accent color
    hue_bg = (
        normalize_hex_code(tier_palette.get("accent_primary"))
        or normalize_hex_code(tier_palette.get("accent"))
        or normalize_hex_code(tier_palette.get("bg_accent"))
        or "#1e3a8a"
    )
    hue_hover = (
        normalize_hex_code(tier_palette.get("accent_hover"))
        or normalize_hex_code(tier_palette.get("hover_bg"))
        or hue_bg
    )
    hue_text = _contrast_text_for_hex(hue_bg)
    menu_border_color = (
        normalize_hex_code(tier_palette.get("border_color")) or DARK_RING
    )

    if hasattr(self, "hue_menu"):
        try:
            self.hue_menu.configure(border_color=menu_border_color)
            self.hue_menu.option_menu.configure(
                fg_color=hue_bg,
                button_color=hue_bg,
                button_hover_color=hue_hover,
                text_color=hue_text,
                dropdown_hover_color=hue_bg,
            )
        except Exception:
            pass

    # Keep Light / Medium / Dark tier pull-down on a fixed color
    if hasattr(self, "tier_menu"):
        try:
            self.tier_menu.configure(border_color=menu_border_color)
            self.tier_menu.option_menu.configure(
                fg_color="#1e3a8a",
                button_color="#1e3a8a",
                button_hover_color="#172554",
                text_color="#ffffff",
                dropdown_fg_color="#2b2b2b",
                dropdown_hover_color="#1e3a8a",
            )
        except Exception:
            pass


def draw_color_spectrum(self, event=None):
    self.spectrum_canvas.delete("gradient")
    width = self.spectrum_canvas.winfo_width()
    height = self.spectrum_canvas.winfo_height()
    if width < 10:
        width = 400

    img = Image.new("RGB", (width, height))
    pixels = img.load()

    for x in range(width):
        hue = x / width * 360
        r, g, b = colorsys.hsv_to_rgb(hue / 360.0, 0.75, 0.90)
        rgb_val = (int(r * 255), int(g * 255), int(b * 255))
        for y in range(height):
            pixels[x, y] = rgb_val

    self.spectrum_image = ImageTk.PhotoImage(img)
    self.spectrum_canvas.create_image(0, 0, anchor="nw", image=self.spectrum_image, tags="gradient")


def pick_color_from_spectrum(self, event):
    width = self.spectrum_canvas.winfo_width()
    if width < 1:
        return
    x = max(0, min(event.x, width - 1))
    self.current_hue = (x / width) * 360
    self.update_preview_from_hsv()


def on_saturation_changed(self, val):
    self.current_sat = float(val)
    self.update_preview_from_hsv()


def on_brightness_changed(self, val):
    self.current_val = float(val)
    self.update_preview_from_hsv()


def _find_active_coord_key(self):
    if not getattr(self, "active_entry", None):
        return None
    for coord_key, entry_widget in getattr(self, "color_inputs", {}).items():
        if entry_widget == self.active_entry:
            return coord_key
    return None


def update_preview_from_hsv(self):
    r, g, b = colorsys.hsv_to_rgb(
        self.current_hue / 360.0, self.current_sat, self.current_val
    )
    hex_val = f"#{int(r * 255):02x}{int(g * 255):02x}{int(b * 255):02x}"
    self.large_preview.configure(fg_color=hex_val, hover_color=hex_val)
    self.hex_display_lbl.configure(text=f"Hex: {hex_val}")

def set_active_entry(self, entry_widget, color_val):
    self.active_entry = entry_widget
    self.field_selected = True
    raw_val = entry_widget.get()
    normalized = normalize_hex_code(raw_val)
    if not normalized and hasattr(entry_widget, "cget") and entry_widget.cget("placeholder_text"):
        normalized = normalize_hex_code(entry_widget.cget("placeholder_text"))
    resolved_color = normalized if normalized else color_val

    try:
        hx = str(resolved_color).lstrip("#")
        if len(hx) == 6:
            rgb = tuple(int(hx[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
            h, s, v = colorsys.rgb_to_hsv(*rgb)
            self.current_hue = h * 360.0
            self.current_sat = s
            self.current_val = v
            self.saturation_slider.set(self.current_sat)
            self.brightness_slider.set(self.current_val)
    except Exception:
        pass

    self.large_preview.configure(fg_color=resolved_color, hover_color=resolved_color)
    self.hex_display_lbl.configure(text=f"Hex: {resolved_color}")


def validate_hex_input(self, proposed_text):
    if len(proposed_text) > 7:
        return False
    return True


def update_swatch_live(self, swatch_btn, entry_widget, default_val):
    normalized = normalize_hex_code(entry_widget.get())
    target_color = normalized if normalized else (default_val or DARK_BG)
    try:
        swatch_btn.configure(fg_color=target_color, hover_color=target_color)
    except Exception:
        pass


def on_entry_focus_out(self, swatch_btn, entry_widget, hue_name, tier_key, prop, default_val):
    """Restores the property's default hexcode when a field is cleared or left invalid on focus out."""
    normalized = normalize_hex_code(entry_widget.get())
    final_hex = normalized if normalized else default_val

    try:
        entry_widget.delete(0, "end")
        if final_hex:
            entry_widget.insert(0, final_hex)
    except Exception:
        pass

    swatch_color = final_hex if final_hex else DARK_BG
    try:
        swatch_btn.configure(fg_color=swatch_color, hover_color=swatch_color)
    except Exception:
        pass

    if final_hex:
        if hue_name not in self.active_themes:
            self.active_themes[hue_name] = {}
        if tier_key not in self.active_themes[hue_name]:
            self.active_themes[hue_name][tier_key] = {}
        self.active_themes[hue_name][tier_key][prop] = final_hex
        self.update_dropdown_thumbnails(hue_name, self.selected_tier_var.get())


def build_editor_grid(self, hue_name):
    for widget in self.content_container.winfo_children():
        widget.destroy()

    self.color_inputs.clear()
    self.swatch_buttons.clear()
    self.active_entry = None
    self.field_selected = False

    active_tier = self.selected_tier_var.get()

    scroll_container = ctk.CTkScrollableFrame(
        self.content_container,
        fg_color="transparent",
        **ctk_scrollable_frame_scrollbar_options(THEME.get("bg_panel")),
    )
    scroll_container.pack(fill="both", expand=True)

    scroll_container.grid_columnconfigure(0, weight=2)
    scroll_container.grid_columnconfigure(1, weight=1)
    scroll_container.grid_columnconfigure(2, weight=1)
    scroll_container.grid_columnconfigure(3, weight=1)

    tier_keys = ["Light", "Medium", "Dark"]
    row_idx = 0

    ctk.CTkLabel(
        scroll_container, text="Property", font=("Arial", 11, "bold")
    ).grid(row=row_idx, column=0, sticky="w", padx=5, pady=4)
    for col_idx, tier_name in enumerate(tier_keys, start=1):
        ctk.CTkLabel(
            scroll_container, text=tier_name, font=("Arial", 11, "bold")
        ).grid(row=row_idx, column=col_idx, sticky="w", padx=5, pady=4)
    row_idx += 1

    tiers = self.active_themes.get(hue_name, {})
    all_props = set()
    for tier_key in tier_keys:
        t_data = tiers.get(tier_key, {})
        if isinstance(t_data, dict):
            all_props.update(t_data.keys())

    for prop in sorted(all_props):
        ctk.CTkLabel(
            scroll_container, text=prop,
            font=("Arial", 11)
        ).grid(row=row_idx, column=0, sticky="w", padx=(5, 5), pady=3)

        for col_offset, tier_key in enumerate(tier_keys, start=1):
            tier_data = tiers.get(tier_key, {})
            val = tier_data.get(prop, "") if isinstance(tier_data, dict) else ""

            cell_frame = ctk.CTkFrame(scroll_container, fg_color="transparent")
            cell_frame.grid(row=row_idx, column=col_offset, padx=2, pady=3, sticky="w")

            default_val = THEME_DEFAULTS.get(hue_name, {}).get(tier_key, {}).get(prop, "")
            normalized_val = normalize_hex_code(val)
            display_val = normalized_val if normalized_val else default_val
            initial_color = display_val if display_val else DARK_BG

            swatch = ctk.CTkButton(
                cell_frame, text="", width=20, height=16,
                fg_color=initial_color,
                hover_color=initial_color,
                border_width=0,
                corner_radius=2,
                state="disabled"
            )
            swatch.pack(side="left", padx=(0, 4), pady=1)

            is_active_tier = (tier_key == active_tier)

            vcmd = (self.register(self.validate_hex_input), '%P') if is_active_tier else None
            entry = ctk.CTkEntry(
                cell_frame, width=75, height=22,
                font=("Consolas", 12, "bold"),
                fg_color=DARK_BG,
                border_color=DARK_RING,
                border_width=1,
                validate='key' if is_active_tier else 'none',
                validatecommand=vcmd,
                placeholder_text=str(default_val)
            )
            entry.insert(0, str(display_val))
            entry.pack(side="left")

            if is_active_tier:
                entry.bind("<FocusIn>", lambda e, en=entry, col=initial_color: self.set_active_entry(en, col))
                entry.bind("<KeyRelease>", lambda e, s=swatch, en=entry, d_val=default_val: self.update_swatch_live(s, en, d_val))
                entry.bind(
                    "<FocusOut>",
                    lambda e, s=swatch, en=entry, h=hue_name, t=tier_key, p=prop, d_val=default_val:
                        self.on_entry_focus_out(s, en, h, t, p, d_val)
                )
            else:
                entry.bind("<Key>", lambda e: "break")

            self.color_inputs[(tier_key, prop)] = entry
            self.swatch_buttons[(tier_key, prop)] = swatch

            if is_active_tier and self.active_entry is None:
                self.active_entry = entry
                self.set_active_entry(entry, initial_color)
                self.field_selected = False

        row_idx += 1