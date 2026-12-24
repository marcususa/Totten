# gui/patterns/patterns_workspace.py

import os
from pathlib import Path
import customtkinter as ctk

import gui.app_state as state
from gui.statusbar import set_status_message
from core.constants import THEME
from core.db_backend import get_db_path
from gui.patterns.patterns_slider_logic import PatternsSliderLogicMixin
from gui.patterns.patterns_loader import PatternsLoaderMixin
from gui.scrollbar_theme import ctk_scrollable_frame_scrollbar_options


def _theme_text_color():
    """Returns text_primary first, falling back to text_secondary."""
    return THEME.get("text_primary") or THEME.get("text_secondary")


class PatternsWorkspace(ctk.CTkFrame, PatternsSliderLogicMixin, PatternsLoaderMixin):
    def __init__(self, master, app_state=None, stockfish_path=None):
        super().__init__(
            master,
            fg_color=THEME.get("bg_panel", "#172134"),
            corner_radius=0
        )
        self.app_state = app_state or state

        self.db_path = get_db_path()
        self.pgn_path = Path("personal_catalog.pgn")
        self.eco_dir = Path("catalog_eco")

        self.assets_dir = self._find_assets_dir()

        available_engines = getattr(state, "available_engines", {})
        self.stockfish_path = stockfish_path or available_engines.get("stockfish")

        self.all_games_cache = []
        self.aggregated_tiers = {}
        self.tier_collapsed = {"tier1": False, "tier2": False, "tier3": False}

        self.selected_piece = None

        self._init_slider_state()
        self._init_db()
        self._build_ui()
        self.after(200, self.check_and_load_catalog)

    def _find_assets_dir(self):
        current = Path(__file__).resolve().parent
        for parent in [current, *current.parents]:
            candidate = parent / "assets" / "pieces"
            if candidate.exists() and candidate.is_dir():
                return str(candidate)

        return os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "assets",
            "pieces",
        )

    def _build_ui(self):
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

        panel_bg = THEME.get("bg_panel", "#172134")
        surface_bg = THEME.get("bg_surface", "#1e293b")
        border_col = THEME.get("border_color", "#334155")
        text_col = _theme_text_color()
        btn_hover_col = THEME.get("btn_hover", "#2e4a8c")
        btn_initial_col = THEME.get("btn_initial", "#1e3a8a")

        self.panel = ctk.CTkFrame(self, fg_color=panel_bg, corner_radius=0)
        self.panel.grid(row=0, column=0, sticky="nsew", padx=0, pady=0)
        self.panel.grid_rowconfigure(0, weight=1)
        self.panel.grid_columnconfigure(0, weight=1)

        self.master_container = ctk.CTkFrame(
            self.panel,
            fg_color=panel_bg,
            corner_radius=0,
            border_color=border_col,
            border_width=0,
        )
        self.master_container.grid(row=0, column=0, sticky="nsew", padx=0, pady=0)
        self.master_container.grid_propagate(False)

        self.master_container.grid_rowconfigure(0, weight=0)
        self.master_container.grid_rowconfigure(1, weight=1)
        self.master_container.grid_columnconfigure(0, weight=1)

        self.unified_toolbar_ring = ctk.CTkFrame(
            self.master_container,
            fg_color=surface_bg,
            corner_radius=8,
            border_color=border_col,
            border_width=2,
        )
        self.unified_toolbar_ring.grid(
            row=0, column=0, sticky="ew", padx=(6, 6), pady=(5, 3)
        )
        self.unified_toolbar_ring.grid_columnconfigure(0, weight=1)

        self.sliders_frame = ctk.CTkFrame(
            self.unified_toolbar_ring, fg_color="transparent"
        )
        self.sliders_frame.pack(anchor="w", fill="x", padx=6, pady=(6, 2))

        # Slider 1
        s1_box = ctk.CTkFrame(self.sliders_frame, fg_color="transparent")
        s1_box.pack(side="left", padx=4, pady=2)
        self.lbl_s1 = ctk.CTkLabel(
            s1_box,
            text=f"Opening: {self.slider_1_val.get()}–{self.slider_2_val.get() - 1}",
            font=("Arial", 11, "bold"),
            text_color=text_col,
        )
        self.lbl_s1.pack(anchor="w", padx=2)
        self.slider_1 = ctk.CTkSlider(
            s1_box,
            from_=1,
            to=20,
            number_of_steps=19,
            variable=self.slider_1_val,
            width=130,
            height=16,
            fg_color=btn_initial_col,
            progress_color=border_col,
            button_color=btn_initial_col,
            button_hover_color=btn_hover_col,
            command=self.on_slider_changed,
        )
        self.slider_1.pack(anchor="w", padx=2, pady=(2, 0))

        # Slider 2
        s2_box = ctk.CTkFrame(self.sliders_frame, fg_color="transparent")
        s2_box.pack(side="left", padx=4, pady=2)
        self.lbl_s2 = ctk.CTkLabel(
            s2_box,
            text=f"Middlegame: {self.slider_2_val.get()}–{self.slider_3_val.get() - 1}",
            font=("Arial", 11, "bold"),
            text_color=text_col,
        )
        self.lbl_s2.pack(anchor="w", padx=2)
        self.slider_2 = ctk.CTkSlider(
            s2_box,
            from_=2,
            to=40,
            number_of_steps=38,
            variable=self.slider_2_val,
            width=130,
            height=16,
            fg_color=btn_initial_col,
            progress_color=border_col,
            button_color=btn_initial_col,
            button_hover_color=btn_hover_col,
            command=self.on_slider_changed,
        )
        self.slider_2.pack(anchor="w", padx=2, pady=(2, 0))

        # Slider 3
        s3_box = ctk.CTkFrame(self.sliders_frame, fg_color="transparent")
        s3_box.pack(side="left", padx=4, pady=2)
        self.lbl_s3 = ctk.CTkLabel(
            s3_box,
            text=f"Endgame: {self.slider_3_val.get()}+",
            font=("Arial", 11, "bold"),
            text_color=text_col,
        )
        self.lbl_s3.pack(anchor="w", padx=2)
        self.slider_3 = ctk.CTkSlider(
            s3_box,
            from_=5,
            to=60,
            number_of_steps=55,
            variable=self.slider_3_val,
            width=130,
            height=16,
            fg_color=btn_initial_col,
            progress_color=border_col,
            button_color=btn_initial_col,
            button_hover_color=btn_hover_col,
            command=self.on_slider_changed,
        )
        self.slider_3.pack(anchor="w", padx=2, pady=(2, 0))

        self._build_piece_tray()

        self.cards_scroll_frame = ctk.CTkScrollableFrame(
            self.master_container,
            fg_color=panel_bg,
            **ctk_scrollable_frame_scrollbar_options(panel_bg),
            corner_radius=0,
            border_width=0,
        )
        self.cards_scroll_frame.grid(
            row=1, column=0, sticky="nsew", padx=6, pady=(0, 5)
        )
        self.cards_scroll_frame.grid_columnconfigure(0, weight=1)

    def toggle_tier_collapse(self, tier_key):
        self.tier_collapsed[tier_key] = not self.tier_collapsed.get(tier_key, False)
        self.refresh_ui()

    def refresh_ui(self):
        for widget in self.cards_scroll_frame.winfo_children():
            widget.destroy()

        panel_bg = THEME.get("bg_panel")
        surface_bg = THEME.get("bg_surface")
        border_col = THEME.get("border_color")
        hover_col = THEME.get("btn_hover")
        text_col = _theme_text_color()

        has_filtered = bool(getattr(self, "selected_piece_filter", None) or getattr(self, "specific_move_filter", ""))

        if not has_filtered:
            inst_lbl = ctk.CTkLabel(
                self.cards_scroll_frame,
                text="1. Select piece, 2. Give exact move, or click \"Submit Filter\"",
                font=("Arial", 11, "bold"),
                text_color=text_col,
                anchor="w",
                height=22,
                fg_color="transparent"
            )
            inst_lbl.pack(fill="x", padx=4, pady=(0, 4))

        for t_key, t_data in self.aggregated_tiers.items():
            games = t_data["games"]
            theme = t_data["theme"]
            is_collapsed = self.tier_collapsed.get(t_key, False)
            arrow = "▼" if not is_collapsed else "▶"

            tier_frame = ctk.CTkFrame(
                self.cards_scroll_frame,
                fg_color=theme.get("bg", surface_bg),
                border_color=theme.get("border", border_col),
                border_width=2,
                corner_radius=8,
            )
            tier_frame.pack(fill="x", expand=True, padx=2, pady=6)
            tier_frame.grid_columnconfigure(0, weight=1)

            header_btn = ctk.CTkButton(
                tier_frame,
                text=f"{arrow}  {t_data['label']} ({len(games)} games)",
                anchor="w",
                fg_color="transparent",
                hover_color=hover_col,
                text_color=theme.get("fg", text_col),
                font=("Arial", 13, "bold"),
                height=38,
                corner_radius=6,
                command=lambda tk=t_key: self.toggle_tier_collapse(tk),
            )
            header_btn.pack(fill="x", padx=6, pady=4)

            if not is_collapsed:
                preview_container = ctk.CTkFrame(tier_frame, fg_color="transparent")
                preview_container.pack(fill="x", expand=True, padx=10, pady=(0, 8))
                preview_container.grid_columnconfigure(0, weight=1)

                for g in games[:5]:
                    headers = g.get("headers", {})
                    white = headers.get("White", "Unknown")
                    black = headers.get("Black", "Unknown")
                    eco = headers.get("ECO", "???")

                    row_container = ctk.CTkFrame(
                        preview_container,
                        fg_color=panel_bg,
                        border_color=border_col,
                        border_width=2,
                        corner_radius=8,
                        height=36,
                    )
                    row_container.pack(fill="x", padx=2, pady=(3, 4))
                    row_container.grid_columnconfigure(0, weight=1)
                    row_container.grid_propagate(False)

                    row_label = ctk.CTkLabel(
                        row_container,
                        text=f"  {white} vs {black}",
                        anchor="w",
                        fg_color="transparent",
                        text_color=text_col,
                        font=("Arial", 12, "bold"),
                    )
                    row_label.grid(row=0, column=0, sticky="nsew", padx=(6, 4), pady=4)

                    eco_chip = ctk.CTkLabel(
                        row_container,
                        text=f"ECO {eco}",
                        font=("Arial", 11, "bold"),
                        text_color=text_col,
                        fg_color=surface_bg,
                        corner_radius=4,
                        padx=8,
                        pady=2,
                    )
                    eco_chip.grid(row=0, column=1, padx=(4, 8), pady=4, sticky="e")

                    def on_enter(_e, rc=row_container):
                        rc.configure(fg_color=hover_col)

                    def on_leave(_e, rc=row_container):
                        rc.configure(fg_color=panel_bg)

                    def on_click(_e, game_item=g, tier_key=t_key):
                        self.send_tier_games_to_analysis(game_item, tier_key)

                    for widget in (row_container, row_label, eco_chip):
                        widget.bind("<Enter>", on_enter)
                        widget.bind("<Leave>", on_leave)
                        widget.bind("<Button-1>", on_click)

                if len(games) > 5:
                    more_btn = ctk.CTkButton(
                        preview_container,
                        text=f"  ... and {len(games) - 5} more games. Click to open all.",
                        anchor="w",
                        fg_color="transparent",
                        hover_color=hover_col,
                        text_color=text_col,
                        font=("Arial", 11, "bold"),
                        height=28,
                        corner_radius=6,
                        command=lambda tk=t_key: self.send_tier_to_analysis(tk),
                    )
                    more_btn.pack(fill="x", padx=2, pady=(4, 0))

        spacer = ctk.CTkFrame(
            self.cards_scroll_frame, fg_color="transparent", height=40
        )
        spacer.pack(fill="x", padx=0, pady=0)

    def send_tier_games_to_analysis(self, game_data, tier_key):
        headers = game_data.get("headers", {})
        white = headers.get("White", "Unknown")
        black = headers.get("Black", "Unknown")
        set_status_message(f"Sending tier to analysis (starting at top)")

        tier_info = self.aggregated_tiers.get(tier_key, {})
        full_tier_games = [
            g for g in tier_info.get("games", [])
            if g.get("ply_count", 0) > 0
               or any(bool(plies) for plies in (g.get("piece_plies") or {}).values())
               or bool(
                g.get("game_object")
                and hasattr(g.get("game_object"), "mainline_moves")
                and any(True for _ in g.get("game_object").mainline_moves())
            )
        ]

        if game_data not in full_tier_games:
            return

        selected_piece = getattr(self, "selected_piece", None)

        state.patterns_state["active_games"] = full_tier_games
        state.patterns_state["active_focus"] = None
        state.patterns_state["active_index"] = 0

        if selected_piece:
            state.patterns_state["target_piece"] = selected_piece
        else:
            state.patterns_state.pop("target_piece", None)

        workspace_kwargs = {
            "initial_games": full_tier_games,
            "target_game": None,
            "active_index": 0
        }
        if selected_piece:
            workspace_kwargs["target_piece"] = selected_piece

        if hasattr(state, "show_workspace"):
            state.show_workspace("patterns_analysis", **workspace_kwargs)
        else:
            self.app_state.set_active_patterns_collection(full_tier_games, focused_game=None)

    def send_tier_to_analysis(self, tier_key):
        tier_info = self.aggregated_tiers.get(tier_key, {})
        games = tier_info.get("games", [])
        set_status_message(
            f"Sending {len(games)} games from "
            f"{tier_info.get('label', tier_key)} to Analysis Section..."
        )

        selected_piece = getattr(self, "selected_piece", None)

        state.patterns_state["active_games"] = games
        state.patterns_state["active_focus"] = None
        state.patterns_state["active_index"] = 0

        if selected_piece:
            state.patterns_state["target_piece"] = selected_piece
        else:
            state.patterns_state.pop("target_piece", None)

        workspace_kwargs = {
            "initial_games": games,
            "target_game": None,
            "active_index": 0
        }
        if selected_piece:
            workspace_kwargs["target_piece"] = selected_piece

        if hasattr(state, "show_workspace"):
            state.show_workspace("patterns_analysis", **workspace_kwargs)
        else:
            self.app_state.set_active_patterns_collection(games)


def create_patterns_workspace(master, *args, **kwargs):
    instance = PatternsWorkspace(master, *args, **kwargs)
    instance.grid(row=0, column=0, sticky="nsew")
    return instance