# theme_editor_controller.py
import json
import os
import colorsys
from gui.theme_editor_layout import USER_THEMES_FILE, THEME_DEFAULTS
from gui.theme_editor_view import normalize_hex_code


def detect_active_hue(self):
    if not USER_THEMES_FILE.exists():
        return "Yellow", "Dark"
    try:
        with open(USER_THEMES_FILE, "r", encoding="utf-8") as f:
            user_data = json.load(f)
        if isinstance(user_data, dict):
            hue = user_data.get("last_active_hue") or user_data.get("active_hue")
            tier = user_data.get("last_active_tier") or user_data.get("active_tier")
            if hue:
                return hue, tier if tier in ("Light", "Medium", "Dark") else "Dark"
    except Exception as e:
        print(f"[THEME EDITOR] Error detecting active hue: {e}")
    return "Yellow", "Dark"


def apply_preview_to_active(self):
    if not self.active_entry or not getattr(self, "field_selected", False):
        return
    r, g, b = colorsys.hsv_to_rgb(self.current_hue / 360.0, self.current_sat, self.current_val)
    hex_color = f"#{int(r * 255):02x}{int(g * 255):02x}{int(b * 255):02x}"

    # 1. Update the active entry box text
    try:
        self.active_entry.delete(0, "end")
        self.active_entry.insert(0, hex_color)
    except Exception:
        pass

    # 2. Match the entry to its grid coordinate key and update the swatch button directly
    hue = self.selected_hue_var.get()
    tier = self.selected_tier_var.get()

    if hue not in self.active_themes:
        self.active_themes[hue] = {}
    if tier not in self.active_themes[hue]:
        self.active_themes[hue][tier] = {}

    target_key = None
    for coord_key, entry_widget in self.color_inputs.items():
        if entry_widget == self.active_entry:
            target_key = coord_key
            break

    if target_key:
        _, prop = target_key
        self.active_themes[hue][tier][prop] = hex_color

    if target_key in self.swatch_buttons:
        try:
            self.swatch_buttons[target_key].configure(fg_color=hex_color, hover_color=hex_color)
        except Exception:
            pass

    self.sync_current_view_to_memory()


def on_hue_selected(self, new_hue):
    prev_hue = getattr(self, "last_selected_hue", new_hue)
    self.sync_current_view_to_memory(target_hue=prev_hue)
    self.selected_hue_var.set(new_hue)
    self.last_selected_hue = new_hue
    self.build_editor_grid(new_hue)
    self.update_dropdown_thumbnails(new_hue, self.selected_tier_var.get())


def on_tier_selected(self, new_tier):
    current_hue = self.selected_hue_var.get()
    self.sync_current_view_to_memory(target_hue=current_hue)
    self.selected_tier_var.set(new_tier)
    self.last_selected_tier = new_tier
    self.build_editor_grid(current_hue)
    self.update_dropdown_thumbnails(current_hue, new_tier)


def sync_current_view_to_memory(self, target_hue=None):
    hue = target_hue if target_hue else self.selected_hue_var.get()

    if hue not in self.active_themes:
        self.active_themes[hue] = {}

    for coord_key, entry in self.color_inputs.items():
        if isinstance(coord_key, tuple) and len(coord_key) == 2:
            tier_key, key = coord_key
        else:
            tier_key = self.selected_tier_var.get()
            key = coord_key

        if tier_key not in self.active_themes[hue]:
            self.active_themes[hue][tier_key] = {}

        if entry and hasattr(entry, "get"):
            try:
                normalized = normalize_hex_code(entry.get())
                if normalized:
                    self.active_themes[hue][tier_key][key] = normalized
                else:
                    default_val = THEME_DEFAULTS.get(hue, {}).get(tier_key, {}).get(key)
                    if default_val:
                        self.active_themes[hue][tier_key][key] = default_val
                        entry.delete(0, "end")
                        entry.insert(0, default_val)
            except Exception as e:
                print(f"[THEME EDITOR] Error syncing variable {key}: {e}")


def reset_to_defaults(self):
    """Resets the current active hue/tier back to the master theme_defaults.json values."""
    hue = self.selected_hue_var.get()
    tier = self.selected_tier_var.get()

    # Grab default values from master DEFAULTS_FILE / THEME_DEFAULTS
    default_tier_dict = THEME_DEFAULTS.get(hue, {}).get(tier, {})
    if default_tier_dict:
        if hue not in self.active_themes:
            self.active_themes[hue] = {}
        # Reset the active memory dict for this tier to a copy of the defaults
        self.active_themes[hue][tier] = json.loads(json.dumps(default_tier_dict))

    # Rebuild the grid to reflect the reset values instantly
    self.build_editor_grid(hue)
    print(f"[THEME EDITOR] Reset {hue} ({tier}) to default values.")


def save_user_themes(self):
    """Saves current theme customizations to user_themes.json and refreshes active UI in place."""
    self.sync_current_view_to_memory()

    hue = self.selected_hue_var.get() if hasattr(self, "selected_hue_var") else "Red"
    tier = self.selected_tier_var.get() if hasattr(self, "selected_tier_var") else "Medium"

    # Extract the exact 26-variable dictionary that was just edited
    edited_tier_dict = self.active_themes.get(hue, {}).get(tier, {})

    # Load existing user_themes.json first to preserve mixer state and other history
    existing_data = {}
    if USER_THEMES_FILE.exists():
        try:
            with open(USER_THEMES_FILE, "r", encoding="utf-8") as f:
                existing_data = json.load(f)
        except Exception:
            pass

    # Update fields safely: update custom_themes AND make this edited theme active immediately
    existing_data["custom_themes"] = self.active_themes
    existing_data["active_theme"] = edited_tier_dict

    # If a custom mixed theme override existed, clear it so the editor's direct palette takes precedence
    if "custom_mixed_theme" in existing_data:
        del existing_data["custom_mixed_theme"]

    existing_data["last_active_hue"] = hue
    existing_data["last_active_tier"] = tier

    try:
        with open(USER_THEMES_FILE, "w", encoding="utf-8") as f:
            json.dump(existing_data, f, indent=4)
            f.flush()
            os.fsync(f.fileno())
        print(f"[THEME EDITOR] Successfully saved user themes to {USER_THEMES_FILE}")
    except Exception as e:
        print(f"[THEME EDITOR] Error saving to {USER_THEMES_FILE}: {e}")

    # Close the editor window
    try:
        self.destroy()
    except Exception:
        pass

    # Refresh ONLY the sidebar and currently active workspace in place
    try:
        import gui.app_state as state
        if not state.refresh_active_ui():
            from gui.theme_data import reload_global_theme
            reload_global_theme()
    except Exception as e:
        print(f"[THEME EDITOR] Error refreshing active UI: {e}")