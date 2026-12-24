from pathlib import Path
import customtkinter as ctk
import chess
import json
import chess.pgn
import gui.app_state as state
from core.db_backend import connect_db, get_db_path, table_exists
from core.constants import THEME
from core.analysis_panel import AnalysisPanelMixin

from gui.catalog.analysis_layout import AnalysisLayoutMixin
from gui.catalog.analysis_pgn import AnalysisPgnMixin
from gui.catalog.analysis_data import AnalysisDataMixin
from gui.catalog.analysis_search import AnalysisSearchMixin
from gui.catalog.analysis_guess import AnalysisGuessMixin
from gui.mixed_collections.mixed_navigation import MixedAnalysisNavigation
from gui.mixed_collections.mixed_engine import MixedAnalysisEngine


class MixedAnalysis(
    ctk.CTkFrame,
    AnalysisLayoutMixin,
    AnalysisPgnMixin,
    AnalysisDataMixin,
    AnalysisSearchMixin,
    AnalysisGuessMixin,
    MixedAnalysisNavigation,
    MixedAnalysisEngine,
    AnalysisPanelMixin,
):
    """
    Dedicated self-contained workspace controller for Mixed Analysis.
    Absorbs the complete layout grid, tree view navigation, board management, PGN state handling, and engine analysis modes.
    """

    def __init__(self, parent, filename=None, initial_games=None, active_focus=None, active_index=None, *args,
                 **kwargs):
        super().__init__(parent, fg_color=THEME["bg_panel"], corner_radius=0, *args, **kwargs)

        if not filename and hasattr(state, "mixed_state"):
            filename = state.mixed_state.get("current_filename")
        if not initial_games and hasattr(state, "mixed_state"):
            initial_games = state.mixed_state.get("active_games")
        if not active_focus and hasattr(state, "mixed_state"):
            active_focus = state.mixed_state.get("active_focus")
        if active_index is None and hasattr(state, "mixed_state"):
            active_index = state.mixed_state.get("active_index")

        self.filename = filename
        self._workspace_state = state.mixed_state
        self.game_list = []
        self.current_game = None
        self.board_node = None
        self.preview_lookup = {}

        self.active_game = None
        self.root_game_node = None
        self.current_node = None
        self.active_engine_mode = state.mixed_state.get("active_engine_mode") if hasattr(state, "mixed_state") else None
        self.analysis_rows = {}
        self._current_analysis_worker = None
        self._guess_worker = None
        self._guess_generation = 0

        from core.db_backend import get_db_path
        self.root_dir = Path(__file__).resolve().parent.parent.parent
        self.db_path = get_db_path(self.root_dir)

        self.init_layout()

        # Prevent the player panel treeview from capturing arrow keys so the board keeps exclusive control
        if hasattr(self, "pgn_tree") and self.pgn_tree:
            try:
                self.pgn_tree.unbind("<Up>")
                self.pgn_tree.unbind("<Down>")
            except Exception:
                pass

        if hasattr(self, "moves_textbox") and self.moves_textbox:
            try:
                self.moves_textbox.configure(wrap="word")
            except Exception:
                pass

        if hasattr(self, "analysis_textbox") and self.analysis_textbox:
            try:
                self.analysis_textbox.configure(wrap="word")
            except Exception:
                pass

        if initial_games:
            self.game_list = list(initial_games)
        elif self.filename and Path(self.filename).exists():
            self.load_games_from_file(self.filename)
        else:
            self.load_catalog_data()

        if hasattr(state, "mixed_state"):
            state.mixed_state["active_games"] = self.game_list

        if self.game_list and hasattr(self, "pgn_tree"):
            self.populate_catalog_tree(self.game_list, active_game=active_focus, active_index=active_index)

        self._bind_engine_buttons()
        self._bind_search_triggers()

        # Bind navigation and flip keys to both top-level and self
        top = self.winfo_toplevel()
        for target in (top, self):
            target.bind("<Left>", self.on_prev_move)
            target.bind("<Right>", self.on_next_move)
            target.bind("<Up>", self.on_first_move)
            target.bind("<Down>", self.on_last_move)
            target.bind("<Home>", self.on_first_move)
            target.bind("<End>", self.on_last_move)
            target.bind("<Key-f>", self.on_flip_board)
            target.bind("<Key-F>", self.on_flip_board)
            target.bind("f", self.on_flip_board)
            target.bind("F", self.on_flip_board)

        if hasattr(self, "board_widget") and self.board_widget:
            self.board_widget.on_step_back = self.on_prev_move
            self.board_widget.on_step_forward = self.on_next_move
            self.board_widget.on_jump_start = self.on_first_move
            self.board_widget.on_jump_end = self.on_last_move
            self.board_widget.on_move_made = self._on_analysis_board_move

            # Instantly grab focus back to the workspace when clicking the board
            self.board_widget.bind("<Button-1>", lambda e: self.focus_set(), add="+")
            for child in self.board_widget.winfo_children():
                child.bind("<Button-1>", lambda e: self.focus_set(), add="+")

        self.after(100, self.focus_set)

    def on_flip_board(self, event=None):
        """Flips the board orientation, dynamically locating the board widget if needed."""
        board = getattr(self, "board_widget", None)
        if not board:
            def find_board(widget):
                if hasattr(widget, "flip_board") or hasattr(widget, "invert") or hasattr(widget, "toggle_flip"):
                    return widget
                for child in widget.winfo_children():
                    res = find_board(child)
                    if res:
                        return res
                return None

            board = find_board(self)

        if board:
            try:
                if hasattr(board, "flip_board"):
                    board.flip_board()
                elif hasattr(board, "invert"):
                    board.invert()
                elif hasattr(board, "toggle_flip"):
                    board.toggle_flip()
            except Exception as e:
                print(f"[FLIP BOARD ERROR] {e}")
        return "break"

    def _bind_engine_buttons(self):
        """Binds UI buttons to engine mode triggers."""
        for btn_name in ("btn_review", "btn_review_mode"):
            btn = getattr(self, btn_name, None)
            if btn is not None:
                btn.configure(command=lambda: self.trigger_engine_mode("review"), hover_color=THEME["btn_hover"])

        for btn_name in ("btn_candidates", "btn_candidate_moves"):
            btn = getattr(self, btn_name, None)
            if btn is not None:
                btn.configure(command=lambda: self.trigger_engine_mode("candidates"), hover_color=THEME["btn_hover"])

        for btn_name in ("btn_standard", "btn_standard_mode", "btn_engines"):
            btn = getattr(self, btn_name, None)
            if btn is not None:
                btn.configure(command=lambda: self.trigger_engine_mode("standard"), hover_color=THEME["btn_hover"])

        if self.active_engine_mode:
            self.trigger_engine_mode(self.active_engine_mode)

    def _bind_search_triggers(self):
        """Binds two-move search triggers for Mixed Analysis only."""
        for btn_name in ("btn_two_move_search", "btn_search", "btn_find_moves"):
            btn = getattr(self, btn_name, None)
            if btn is not None and hasattr(self, "run_two_move_search"):
                btn.configure(command=self.run_two_move_search)

        for entry_name in ("entry_search_move1", "entry_search_move2", "entry_search_rating"):
            entry = getattr(self, entry_name, None)
            if entry is not None and hasattr(self, "run_two_move_search"):
                entry.bind("<Return>", lambda event: self.run_two_move_search())

    def write_analysis(self, text):
        self.update_engine_display(text)

    def write(self, text):
        self.update_engine_display(text)

    def append(self, text):
        self.update_engine_display(text)

    def _update_active_boards(self, board_obj):
        """Updates the board widget position when navigating review steps."""
        if hasattr(self, "board_widget") and self.board_widget and board_obj:
            try:
                self.board_widget.set_position_fen(board_obj.fen())
            except Exception:
                pass

    def load_games_list(self, games_list, focused_game=None):
        """Populates the analysis view with a filtered subset of games and loads the board."""
        if not games_list:
            return

        self.game_list = list(games_list)
        state.mixed_state["active_games"] = self.game_list
        selected_game, _ = state.resolve_active_selection(
            self.game_list,
            focused_game if focused_game is not None else state.mixed_state.get("active_focus"),
            state.mixed_state.get("active_index", 0),
        )
        if hasattr(self, "populate_catalog_tree"):
            self.populate_catalog_tree(self.game_list, active_game=selected_game)

    def pop_out_board(self, *args, **kwargs):
        if hasattr(self, "board_widget") and self.board_widget and hasattr(self.board_widget, "toggle_popout"):
            self.board_widget.toggle_popout()

    def load_games_from_file(self, filepath):
        """Loads all games from a specific PGN file path."""
        source_games = []
        try:
            with open(filepath, "r", encoding="utf-8", errors="replace") as f:
                while True:
                    g = chess.pgn.read_game(f)
                    if g is None:
                        break
                    source_games.append(g)
            self.game_list = source_games
            if hasattr(state, "all_games"):
                state.all_games = source_games
        except Exception as e:
            print(f"[MIXED ANALYSIS ERROR] Failed to load PGN file {filepath}: {e}")

    def load_catalog_data(self):
        if self.game_list:
            if hasattr(self, "pgn_tree"):
                self.populate_catalog_tree(self.game_list)
            return

        source_games = []
        target_path = None
        if self.filename and Path(self.filename).exists():
            target_path = self.filename
        else:
            base_dir = Path(__file__).resolve().parent.parent / "pgn"
            target_path = base_dir / "open_events.pgn"
            if not target_path.exists():
                pgn_files = list(base_dir.rglob("*.pgn"))
                if pgn_files:
                    target_path = pgn_files[0]

        if target_path and Path(target_path).exists():
            self.load_games_from_file(target_path)

        if self.game_list and hasattr(self, "pgn_tree"):
            self.populate_catalog_tree(self.game_list)

    def populate_catalog_tree(self, games_to_display, active_game=None, active_index=None):
        if not hasattr(self, "pgn_tree") or not hasattr(self, "preview_lookup"):
            return

        self.pgn_tree.delete(*self.pgn_tree.get_children())
        self.preview_lookup.clear()

        if hasattr(self, "lbl_empty_state") and self.lbl_empty_state and games_to_display:
            try:
                self.lbl_empty_state.pack_forget()
            except Exception:
                pass

        item_ids = []
        for idx, g in enumerate(games_to_display, start=1):
            headers = g.headers
            white = headers.get("White", "Unknown")
            black = headers.get("Black", "Unknown")
            result = headers.get("Result", "*")

            item_id = self.pgn_tree.insert("", "end", values=(idx, white, black, result))
            self.preview_lookup[item_id] = g
            item_ids.append(item_id)

        if active_index is None and hasattr(state, "mixed_state"):
            active_index = state.mixed_state.get("active_index")
        _, target_idx = state.resolve_active_selection(
            games_to_display,
            active_game if active_game is not None else state.mixed_state.get("active_focus"),
            active_index,
        )
        target_item = item_ids[target_idx] if target_idx is not None else None

        if target_item:
            self.pgn_tree.selection_set(target_item)
            self.pgn_tree.see(target_item)
            self.load_game(self.preview_lookup[target_item])

    def load_games_by_eco(self, eco_code, active_game=None):
        if not eco_code:
            return

        eco_clean = str(eco_code).strip().upper()

        if not self.game_list and hasattr(state, "all_games") and state.all_games:
            self.game_list = state.all_games
        elif not self.game_list:
            self.load_catalog_data()

        eco_games = [
            g for g in self.game_list
            if hasattr(g, "headers") and g.headers.get("ECO", "").strip().upper() == eco_clean
        ]

        target_game = active_game or (eco_games[0] if eco_games else None)

        if eco_games:
            if hasattr(state, "active_category_source"):
                state.active_category_source = eco_games

            self.populate_catalog_tree(eco_games, active_game=target_game)

    def on_hardwired_tree_select(self, game):
        self.load_game(game)

    def _safe_load_game(self, game_node, category_source=None):
        if category_source and category_source not in ("catalog", "mixed"):
            return

        if isinstance(game_node, int):
            active_games = (
                state.mixed_state.get("active_games", [])
                if hasattr(state, "mixed_state") and isinstance(state.mixed_state, dict)
                else []
            )
            if 0 <= game_node < len(active_games):
                game_node = active_games[game_node]

        if hasattr(game_node, "root") and callable(game_node.root):
            game_node = game_node.root()

        self.current_game = game_node
        self.active_game = game_node
        self.root_game_node = game_node
        self.current_node = game_node
        self.board_node = game_node
        self._move1_user_edited = False

        if hasattr(state, "mixed_state") and isinstance(state.mixed_state, dict):
            state.record_active_selection(state.mixed_state, game_node)

        if hasattr(self, "_update_active_boards") and hasattr(self.current_node, "board"):
            self.current_board = self.current_node.board()
            self._update_active_boards(self.current_board)

        if hasattr(self, "_render_game_pgn_tree"):
            self._render_game_pgn_tree(game_node)
        if hasattr(self, "sync_move1_from_tracker"):
            self.sync_move1_from_tracker(force=True)

    def update_active_move_highlight(self):
        """Ensures navigation steps trigger analysis panel position highlights and Move 1 sync."""
        if hasattr(self, "board_node") and self.board_node and not getattr(self, "current_node", None):
            self.current_node = self.board_node
        if hasattr(self, "sync_move1_from_tracker"):
            self.sync_move1_from_tracker(force=True)
        if hasattr(self, "_sync_analysis_selection"):
            self._sync_analysis_selection()


def create_workspace(master, initial_games=None, filename=None, active_focus=None, active_index=None, **kwargs):
    """Instantiates MixedAnalysis, utilizing filtered games and files from the PGN folder structure."""
    import gui.app_state as state_mod

    if initial_games is None and hasattr(state_mod, "mixed_state"):
        initial_games = state_mod.mixed_state.get("active_games")

    if filename is None and hasattr(state_mod, "mixed_state"):
        filename = state_mod.mixed_state.get("current_filename")

    if active_focus is None and hasattr(state_mod, "mixed_state"):
        active_focus = state_mod.mixed_state.get("active_focus")

    if active_index is None and hasattr(state_mod, "mixed_state"):
        active_index = state_mod.mixed_state.get("active_index")

    instance = MixedAnalysis(
        master,
        filename=filename,
        initial_games=initial_games,
        active_focus=active_focus,
        active_index=active_index
    )

    state_mod.workspace = instance
    return instance


def _get_selected_pgn_game(self):
    game = getattr(self, "current_game", None) or getattr(self, "active_game", None)
    if hasattr(game, "headers"):
        return game
    node = getattr(self, "current_node", None) or getattr(self, "board_node", None)
    if node is not None and hasattr(node, "root"):
        root = node.root()
        if hasattr(root, "headers"):
            return root
    return None


def add_selected_game_to_catalog(self, root_dir=None, skip_duplicates=True):
    game = self._get_selected_pgn_game()
    if game is None:
        return False

    base_dir = Path(root_dir) if root_dir else Path(__file__).resolve().parent.parent.parent
    db_path = get_db_path(base_dir)
    pgn_path = base_dir / "personal_catalog.pgn"

    exporter = chess.pgn.StringExporter(headers=True, variations=True, comments=True)
    pgn_string = game.accept(exporter).strip()
    if not pgn_string:
        return False

    headers = {
        k.strip(): (v.strip() if isinstance(v, str) else v)
        for k, v in (game.headers or {}).items()
    }

    def _header(key, default):
        if key in headers and headers[key]:
            return headers[key]
        low = key.lower()
        for k, v in headers.items():
            if k.lower() == low and v:
                return v
        return default

    eco = _header("ECO", "A00")
    opening = _header("Opening", "Unknown")
    variation = _header("Variation", "")
    white = _header("White", "Unknown")
    black = _header("Black", "Unknown")

    con = connect_db(db_path)
    try:
        con.execute("""
            CREATE TABLE IF NOT EXISTS catalog_headers (
                game_index INTEGER,
                eco VARCHAR,
                opening VARCHAR,
                variation VARCHAR,
                white VARCHAR,
                black VARCHAR,
                headers_json VARCHAR,
                pgn_text VARCHAR
            )
        """)

        if skip_duplicates and table_exists(con, "catalog_headers"):
            existing = con.execute(
                """
                SELECT 1 FROM catalog_headers
                WHERE pgn_text = ?
                   OR (
                       COALESCE(white, '') = ?
                       AND COALESCE(black, '') = ?
                       AND COALESCE(eco, '') = ?
                       AND COALESCE(pgn_text, '') = ?
                   )
                LIMIT 1
                """,
                [pgn_string, white, black, eco, pgn_string],
            ).fetchone()
            if existing:
                return True

        max_row = con.execute("SELECT MAX(game_index) FROM catalog_headers").fetchone()
        next_idx = (max_row[0] + 1) if (max_row and max_row[0] is not None) else 0

        con.execute(
            """
            INSERT INTO catalog_headers (
                game_index, eco, opening, variation, white, black, headers_json, pgn_text
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [next_idx, eco, opening, variation, white, black, json.dumps(headers), pgn_string],
        )
    finally:
        con.close()

    with open(pgn_path, "a", encoding="utf-8") as f_out:
        f_out.write(pgn_string + "\n\n")

    return True