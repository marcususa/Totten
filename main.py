# main.py
import json
import os
import sys
import time
from pathlib import Path

# Add the project root directory to Python's module search path to ensure robust absolute imports
ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from core.constants import THEME


def initialize_dynamic_theme():
    """Loads custom mixed or active theme dictionaries from user_themes.json into core.constants.THEME."""
    user_themes_file = ROOT_DIR / "user_themes.json"
    if user_themes_file.exists():
        try:
            with open(user_themes_file, "r", encoding="utf-8") as f:
                u_data = json.load(f)
            custom_themes = u_data.get("custom_themes")
            active_hue = u_data.get("last_active_hue")
            active_tier = u_data.get("last_active_tier", "Dark")
            active_dict = (
                u_data.get("custom_mixed_theme")
                or (
                    custom_themes.get(active_hue, {}).get(active_tier)
                    if isinstance(custom_themes, dict) and active_hue
                    else None
                )
                or u_data.get("active_theme")
            )
            if isinstance(active_dict, dict) and active_dict:
                # Update the imported THEME dictionary in-place with our custom/mixed variables
                THEME.update(active_dict)
                print(f"[THEME] Loaded dynamic theme containing {len(active_dict)} variables.")

            bg_disabled = bool(u_data.get("board_bg_disabled", False))
            THEME["board_bg_disabled"] = bg_disabled
            THEME["board_bg_image"] = None if bg_disabled else u_data.get("board_bg_image")
        except Exception as e:
            print(f"[THEME] Error loading dynamic theme into constants: {e}")


initialize_dynamic_theme()

import tkinter as tk
import customtkinter as ctk
from gui.sidebar import create_sidebar, refresh_sidebar
from gui.catalog import create_workspace
from gui.menus import create_menu
from gui.theme_data import reload_global_theme
import gui.app_state as state
from gui.chess_board import ChessBoardWidget
from gui.mixed_collections.mixed_core import MixedAnalysis
from gui.mixed_collections.edit_core import EditWorkspace
from gui.mixed_collections.edit_constants import load_categories_config


class Totten(ctk.CTk):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.title("Totten")

        self.geometry("1200x720")
        self.minsize(900, 600)

        self.resizable(True, True)

        self.configure(fg_color=THEME["bg_panel"])

        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=1)

        state.app_root = self
        state.app_master = self
        state.show_workspace = self.show_workspace
        state.refresh_sidebar_fn = lambda: refresh_sidebar(self)
        state.refresh_active_ui_fn = self.refresh_active_ui

        # Initialize Interface & Sidebar immediately
        self.menu_bar = create_menu(self)
        self.sidebar = create_sidebar(self)
        self.sidebar.grid(row=0, column=0, sticky="nsew", padx=5, pady=5)
        state.left_frame = self.sidebar

        # --- STREAMLINED STARTUP ROUTING ---
        initial_games = state.catalog_state.get("active_games")
        target_game = state.catalog_state.get("active_focus")
        active_index = state.catalog_state.get("active_index", 0)

        self.show_workspace(
            "analysis",
            initial_games=initial_games,
            target_game=target_game,
            active_index=active_index
        )

        # Keep other workspaces uninitialized until navigated to
        self.edit_workspace = None
        self.mixed_workspace = None
        self.patterns_analysis_workspace = None
        self.patterns_workspace = None
        self.calendar_workspace = None

        # Register references in state
        state.app_root = self
        state.show_workspace = self.show_workspace

        # Hide the status bar progress bar now that loading is complete
        from gui.statusbar import hide_progress
        hide_progress()

        # Defer registering the navigation listener by 300ms to prevent startup event loops and flashing
        self.after(300, lambda: state.register_nav_listener(self._handle_global_navigation))

    def _handle_global_navigation(self, target_view, *args, **kwargs):
        """Catches centralized navigation requests broadcasted from app_state hub (Downstream Analysis Handoff)."""
        if target_view == "catalog_analysis":
            self.show_workspace(
                "analysis",
                initial_games=state.catalog_state.get("active_games"),
                target_game=state.catalog_state.get("active_focus"),
                active_index=state.catalog_state.get("active_index")
            )
        elif target_view == "mixed_analysis":
            self.show_workspace(
                "mixed_analysis",
                initial_games=state.mixed_state.get("active_games"),
                filename=state.mixed_state.get("current_filename"),
                active_focus=state.mixed_state.get("active_focus"),
                active_index=state.mixed_state.get("active_index")
            )
        elif target_view == "patterns_analysis":
            initial_games = kwargs.get("initial_games") or state.patterns_state.get("active_games")
            target_game = kwargs.get("target_game") or state.patterns_state.get("active_focus")
            active_index = kwargs.get("active_index", state.patterns_state.get("active_index", 0))
            target_piece = kwargs.get("target_piece") or state.patterns_state.get("target_piece", "N")
            self.show_workspace(
                "patterns_analysis",
                initial_games=initial_games,
                target_game=target_game,
                active_index=active_index,
                target_piece=target_piece
            )

    def _unmount_cached_workspaces(self):
        """Destroys cached secondary workspaces so they rebuild cleanly on next visit."""
        cached_attrs = [
            "edit_workspace",
            "patterns_workspace",
            "patterns_analysis_workspace",
            "mixed_workspace",
            "calendar_workspace",
            "transient_workspace",
        ]
        for attr in cached_attrs:
            ws = getattr(state, attr, None)
            if ws is not None:
                try:
                    ws.destroy()
                except Exception:
                    pass
                setattr(state, attr, None)
            if hasattr(self, attr):
                setattr(self, attr, None)

    def refresh_active_ui(self):
        """Reloads THEME, unmounts cached workspaces, refreshes sidebar, and rebuilds active workspace."""
        reload_global_theme()

        try:
            self.configure(fg_color=THEME.get("bg_panel"))
        except Exception:
            pass

        if getattr(state, "catalog_workspace", None) is not None:
            try:
                if state.catalog_workspace.winfo_exists():
                    state.catalog_workspace.destroy()
            except Exception:
                pass
            state.catalog_workspace = None

        self._unmount_cached_workspaces()
        refresh_sidebar(self)

        target = state.current_workspace_key or "analysis"
        kwargs = dict(state.current_workspace_kwargs or {})
        if target == "analysis":
            kwargs.setdefault("initial_games", state.catalog_state.get("active_games"))
            kwargs.setdefault("target_game", state.catalog_state.get("active_focus"))
            kwargs.setdefault("active_index", state.catalog_state.get("active_index", 0))

        self.show_workspace(target, **kwargs)
        return True

    def show_workspace(self, target, *args, **kwargs):
        """Persistent switchboard router that toggles or re-creates core workspaces."""
        state.set_current_workspace(target, kwargs)

        # Hide all main workspaces first
        for ws_attr in [
            "catalog_workspace", "edit_workspace", "mixed_workspace",
            "analysis_workspace", "patterns_analysis_workspace",
            "patterns_workspace", "calendar_workspace"
        ]:
            ws = getattr(state, ws_attr, None)
            if ws is not None:
                try:
                    if ws.winfo_exists():
                        ws.grid_remove()
                    else:
                        setattr(state, ws_attr, None)
                except Exception:
                    setattr(state, ws_attr, None)

        if hasattr(state, "transient_workspace") and state.transient_workspace:
            state.transient_workspace.destroy()
            state.transient_workspace = None

        # Route based on target type
        if target == "mixed":
            if not getattr(state, "edit_workspace", None):
                state.edit_workspace = EditWorkspace(self)
            else:
                state.edit_workspace.categories = load_categories_config()
                if hasattr(state.edit_workspace, "_refresh_categories_list"):
                    state.edit_workspace._refresh_categories_list()

            state.edit_workspace.grid(row=0, column=1, sticky="nsew", padx=5, pady=5)
            state.edit_workspace.tkraise()
            state.workspace = state.edit_workspace

            if hasattr(state.edit_workspace, "refresh_view"):
                state.edit_workspace.refresh_view()

        elif target == "patterns":
            # STAGE 1: Always load the selection workspace first (Piece criteria & thresholds)
            if not getattr(state, "patterns_workspace", None):
                from gui.patterns.patterns_workspace import PatternsWorkspace
                state.patterns_workspace = PatternsWorkspace(self)

            state.patterns_workspace.grid(row=0, column=1, sticky="nsew", padx=5, pady=5)
            state.patterns_workspace.tkraise()
            state.workspace = state.patterns_workspace

            if hasattr(state.patterns_workspace, "refresh_view"):
                state.patterns_workspace.refresh_view()

        elif target == "patterns_analysis":
            # STAGE 2: Downstream analysis workspace triggered after a tier is selected
            initial_games = kwargs.get("initial_games") or state.patterns_state.get("active_games")
            target_game = kwargs.get("target_game") or state.patterns_state.get("active_focus")
            active_index = kwargs.get("active_index", state.patterns_state.get("active_index", 0))
            target_piece = kwargs.get("target_piece") or state.patterns_state.get("target_piece", "N")

            if hasattr(state, "patterns_analysis_workspace") and state.patterns_analysis_workspace:
                state.patterns_analysis_workspace.destroy()

            from gui.patterns import create_patterns_analysis_workspace
            state.patterns_analysis_workspace = create_patterns_analysis_workspace(
                self,
                initial_games=initial_games,
                target_game=target_game,
                active_index=active_index,
                target_piece=target_piece
            )

            state.patterns_analysis_workspace.grid(row=0, column=1, sticky="nsew", padx=5, pady=5)
            state.patterns_analysis_workspace.tkraise()
            state.workspace = state.patterns_analysis_workspace

        elif target in ("search_catalog", "catalog"):
            if getattr(state, "catalog_workspace", None) is not None:
                try:
                    if state.catalog_workspace.winfo_exists():
                        state.catalog_workspace.destroy()
                except Exception:
                    pass
                state.catalog_workspace = None

            try:
                state.catalog_workspace = create_workspace(self, name=target, **kwargs)
            except TypeError:
                state.catalog_workspace = create_workspace(self, name=target)

            state.catalog_workspace.grid(row=0, column=1, sticky="nsew", padx=5, pady=5)
            state.catalog_workspace.tkraise()
            state.workspace = state.catalog_workspace

            from gui.statusbar import set_status_message
            set_status_message("Loaded Catalog Search")

        elif target == "mixed_analysis":
            initial_games = kwargs.get("initial_games") or state.mixed_state.get("active_games")
            filename = kwargs.get("filename") or state.mixed_state.get("current_filename")

            if hasattr(state, "mixed_workspace") and state.mixed_workspace:
                state.mixed_workspace.destroy()

            try:
                state.mixed_workspace = MixedAnalysis(
                    self,
                    initial_games=initial_games,
                    filename=filename,
                    active_focus=kwargs.get("active_focus", state.mixed_state.get("active_focus")),
                    active_index=kwargs.get("active_index", state.mixed_state.get("active_index")),
                )
            except TypeError:
                state.mixed_workspace = MixedAnalysis(self)

            state.mixed_workspace.grid(row=0, column=1, sticky="nsew", padx=5, pady=5)
            state.mixed_workspace.tkraise()
            state.workspace = state.mixed_workspace

        elif target == "analysis":
            initial_games = kwargs.get("initial_games") or state.catalog_state.get("active_games")
            target_game = kwargs.get("target_game") or state.catalog_state.get("active_focus")
            active_index = kwargs.get("active_index", state.catalog_state.get("active_index", 0))

            if hasattr(state, "catalog_workspace") and state.catalog_workspace:
                state.catalog_workspace.destroy()

            try:
                state.catalog_workspace = create_workspace(
                    self,
                    initial_games=initial_games,
                    target_game=target_game,
                    active_index=active_index
                )
            except TypeError:
                try:
                    state.catalog_workspace = create_workspace(self, initial_games=initial_games)
                except TypeError:
                    state.catalog_workspace = create_workspace(self)

            state.catalog_workspace.grid(row=0, column=1, sticky="nsew", padx=5, pady=5)
            state.catalog_workspace.tkraise()
            state.workspace = state.catalog_workspace

            from gui.statusbar import set_status_message
            if initial_games:
                set_status_message(f"Loaded {len(initial_games)} filtered games into Catalog Analysis")
            else:
                set_status_message("Loaded full personal_catalog.pgn")

        elif target == "calendar":
            if not getattr(state, "calendar_workspace", None):
                from gui.calendar_workspace import CalendarWorkspace
                state.calendar_workspace = CalendarWorkspace(self)

            state.calendar_workspace.grid(row=0, column=1, sticky="nsew", padx=5, pady=5)
            state.calendar_workspace.tkraise()
            state.workspace = state.calendar_workspace

            if hasattr(state.calendar_workspace, "update_date_display"):
                state.calendar_workspace.update_date_display()


if __name__ == "__main__":
    ctk.set_appearance_mode("Dark")
    ctk.set_default_color_theme("blue")

    ctk.set_widget_scaling(1.0)
    ctk.set_window_scaling(1.0)

    app = Totten()
    app.mainloop()