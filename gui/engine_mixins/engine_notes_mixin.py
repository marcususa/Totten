import re
import sqlite3
import sys
import threading
import traceback
import chess
import chess.pgn
from core.chess_engine import ChessEngine, classify_move_evaluation
from core.constants import THEME
from core.db_backend import USE_DUCKDB, connect_db


PIECE_NAMES = {
    chess.PAWN: "pawn",
    chess.KNIGHT: "knight",
    chess.BISHOP: "bishop",
    chess.ROOK: "rook",
    chess.QUEEN: "queen",
    chess.KING: "king",
}

PIECE_VALUES = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
    chess.KING: 100,
}

# Non-pawn pieces eligible for pin/skewer ray checks
SLIDING_PIECES = (chess.BISHOP, chess.ROOK, chess.QUEEN)
NON_PAWN_TYPES = (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN, chess.KING)


class NotesDBManager:
    """Embedded database manager handling DuckDB or SQLite3 storage for review notes."""

    def __init__(self, db_path=None):
        if db_path is None:
            db_path = "catalog_comments.duckdb" if USE_DUCKDB else "catalog_comments.sqlite3"
        self.db_path = db_path
        self._init_db()

    def _init_db(self):
        with connect_db(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS position_records (
                    position_id VARCHAR PRIMARY KEY,
                    fen VARCHAR NOT NULL
                );
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS review_notes (
                    note_id VARCHAR PRIMARY KEY,
                    position_id VARCHAR,
                    move_ply INTEGER,
                    note_text TEXT NOT NULL
                );
            """)

    def save_note(self, position_id, fen, move_ply, note_text):
        note_id = f"{position_id}_{move_ply}_{hash(note_text)}"
        with connect_db(self.db_path) as conn:
            conn.execute("""
                INSERT OR REPLACE INTO position_records (position_id, fen)
                VALUES (?, ?)
            """, [position_id, fen])
            conn.execute("""
                INSERT OR REPLACE INTO review_notes (note_id, position_id, move_ply, note_text)
                VALUES (?, ?, ?, ?)
            """, [note_id, position_id, move_ply, note_text])

    def get_notes_for_position(self, position_id):
        with connect_db(self.db_path) as conn:
            rows = conn.execute("""
                SELECT move_ply, note_text FROM review_notes
                WHERE position_id = ?
                ORDER BY move_ply ASC
            """, [position_id]).fetchall()
            return rows or []


class NotesWorker(threading.Thread):
    """Background worker that runs Review analysis and builds {} principle notes."""

    def __init__(self, game_obj, outer):
        super().__init__()
        self.game_obj = game_obj
        self.outer = outer
        self.cancel = False
        self.daemon = True
        self.engine_client = None
        self.white_streak = 0
        self.black_streak = 0
        self.last_eval = 0.0

    def stop_engine(self):
        if self.engine_client is not None:
            try:
                self.engine_client.stop_active_engine()
            except (AttributeError, RuntimeError, OSError):
                pass

    def run(self):
        outer_ref = self.outer

        def stream_callback(res):
            if self.cancel:
                return
            try:
                move_num = res["move_num"]
                is_white = res["is_white"]
                ply = res.get("ply") or ((move_num * 2 - 1) if is_white else (move_num * 2))
                played_san = res["played_san"]
                curr_eval = res.get("eval_after", 0.0)
                eval_before = res.get("eval_before", self.last_eval)

                parent_node = outer_ref._find_node_for_ply(self.game_obj, ply - 1) or self.game_obj
                curr_node = outer_ref._find_node_for_ply(self.game_obj, ply)
                board_before = parent_node.board() if parent_node else None
                move_obj = curr_node.move if curr_node else None

                review_tag = res.get("tag")
                if not review_tag:
                    review_tag, self.white_streak, self.black_streak, _ = classify_move_evaluation(
                        move_num=move_num,
                        is_white=is_white,
                        eval_before=eval_before,
                        eval_after=curr_eval,
                        white_streak=self.white_streak,
                        black_streak=self.black_streak,
                        board_before=board_before,
                        move=move_obj,
                        mode="review",
                    )

                is_first_turning_point = outer_ref._is_first_turning_point(
                    move_num=move_num,
                    is_white=is_white,
                    eval_before=eval_before,
                    eval_after=curr_eval,
                    review_tag=review_tag,
                )

                if move_num >= 8 and (review_tag in ("orange", "red") or is_first_turning_point):
                    note_text = outer_ref._build_principle_note(
                        board_before,
                        move_obj,
                        review_tag=review_tag,
                        eval_before=eval_before,
                        eval_after=curr_eval,
                        best_move_san=res.get("best_move_san", ""),
                        pv_line=res.get("pv_line", ""),
                    )
                else:
                    note_text = ""

                self.last_eval = curr_eval

                if not hasattr(outer_ref, "analysis_rows"):
                    outer_ref.analysis_rows = {}
                if move_num not in outer_ref.analysis_rows:
                    outer_ref.analysis_rows[move_num] = {
                        "white": "",
                        "black": "",
                        "white_tag": "default",
                        "black_tag": "default",
                        "white_node": None,
                        "black_node": None,
                    }
                review_display = (
                    f"{played_san} {{{curr_eval:+.2f}}}"
                    if (move_num >= 8 and review_tag != "default")
                    else played_san
                )

                if move_num not in outer_ref.note_rows:
                    outer_ref.note_rows[move_num] = {
                        "white_move": "",
                        "white_note": "",
                        "white_node": None,
                        "black_move": "",
                        "black_note": "",
                        "black_node": None,
                    }

                if is_white:
                    outer_ref.analysis_rows[move_num]["white"] = review_display
                    outer_ref.analysis_rows[move_num]["white_tag"] = review_tag
                    outer_ref.analysis_rows[move_num]["white_node"] = curr_node
                    outer_ref.note_rows[move_num]["white_move"] = f"{move_num}. {played_san}"
                    outer_ref.note_rows[move_num]["white_note"] = note_text
                    if curr_node:
                        outer_ref.note_rows[move_num]["white_node"] = curr_node
                else:
                    outer_ref.analysis_rows[move_num]["black"] = review_display
                    outer_ref.analysis_rows[move_num]["black_tag"] = review_tag
                    outer_ref.analysis_rows[move_num]["black_node"] = curr_node
                    outer_ref.note_rows[move_num]["black_move"] = played_san
                    outer_ref.note_rows[move_num]["black_note"] = note_text
                    if curr_node:
                        outer_ref.note_rows[move_num]["black_node"] = curr_node

                outer_ref.after(0, outer_ref.sync_notes_selection)
            except (KeyError, ValueError, TypeError, AttributeError) as ex:
                print(f"[NOTES STREAM ERROR] {ex}")
                sys.stdout.flush()

        try:
            engine_worker = ChessEngine()
            self.engine_client = engine_worker
            engine_worker.analyze_game(
                self.game_obj,
                mode="review",
                callback=stream_callback,
                worker_ref=self,
            )
            if not self.cancel:
                if not hasattr(outer_ref, "analysis_cache"):
                    outer_ref.analysis_cache = {}
                outer_ref.analysis_cache[id(self.game_obj)] = {
                    k: dict(v) for k, v in getattr(outer_ref, "analysis_rows", {}).items()
                }
                outer_ref.after(0, lambda: outer_ref.on_analysis_mode_completed("review", self.game_obj))
        except (RuntimeError, OSError, ValueError) as e:
            if not self.cancel:
                print(f"[NOTES WORKER CRASH]: {e}")
                sys.stdout.flush()
                traceback.print_exc()
        finally:
            self.stop_engine()


class EngineNotesMixin:
    """
    Mixin providing a dedicated 'notes' mode that unlocks once Standard or Review
    finishes, reuses completed analysis rows when available, and highlights
    mistake-or-worse moves with chess principles inside {} comment brackets.
    """

    def __init__(self, *args, **kwargs):
        try:
            super().__init__(*args, **kwargs)
        except TypeError:
            pass
        self._notes_db_manager = None
        self.active_engine_mode = None
        self._engine_running = False
        self.active_game = None
        self.current_game = None
        self.current_node = None
        self.board_node = None
        self.note_rows = {}
        self._notes_lock = threading.Lock()
        self._current_notes_worker = None
        self._notes_enabled = False
        self._last_completed_mode = None
        self._completed_modes_by_game = {}

    @property
    def notes_db_manager(self):
        if getattr(self, "_notes_db_manager", None) is None:
            self._notes_db_manager = NotesDBManager()
        return self._notes_db_manager

    def _get_notes_buttons(self):
        buttons = []
        for btn_name in ("btn_notes", "btn_review_notes"):
            btn = getattr(self, btn_name, None)
            if btn is not None and btn not in buttons:
                buttons.append(btn)
        return buttons

    def _get_notes_frames(self):
        frames = []
        for frm_name in ("frame_notes",):
            frm = getattr(self, frm_name, None)
            if frm is not None and frm not in frames:
                frames.append(frm)
        return frames

    def _get_mode_buttons(self, mode_name):
        name_map = {
            "review": ("btn_review", "btn_review_mode"),
            "standard": ("btn_standard", "btn_standard_mode", "btn_engines"),
        }
        buttons = []
        for attr_name in name_map.get(mode_name, ()):
            btn = getattr(self, attr_name, None)
            if btn is not None and btn not in buttons:
                buttons.append(btn)
        return buttons

    def clear_notes_active_state(self):
        """Ensures Notes is NOT in active/pressed visual mode whenever another button is clicked."""
        if getattr(self, "active_engine_mode", None) == "notes":
            self.active_engine_mode = None
        if getattr(self, "_selected_mode_button", None) == "notes":
            self._selected_mode_button = None

        prev_notes = getattr(self, "_current_notes_worker", None)
        if prev_notes is not None:
            prev_notes.cancel = True
            stop_fn = getattr(prev_notes, "stop_engine", None)
            if callable(stop_fn):
                stop_fn()

        self.set_notes_enabled(getattr(self, "_notes_enabled", False))
        for frm in self._get_notes_frames():
            try:
                frm.configure(border_width=1)
            except (AttributeError, RuntimeError, ValueError):
                pass

    def _apply_mode_button_visuals(self):
        """
        Updates Review, Standard, and Notes buttons so:
        - Active mode gets btn_hover and border_width=0
        - Most recently completed mode for the current game gets an 'inactive'
          completed look when not currently running
        - Notes stays in btn_hover while active_engine_mode == "notes", otherwise
          reflects enabled (btn_initial) or disabled (btn_disabled) state
        """
        completed_for_game = getattr(self, "_last_completed_mode", None)
        active_mode = getattr(self, "active_engine_mode", None)
        inactive_color = THEME.get("btn_inactive", THEME.get("bg_panel", THEME.get("btn_initial", "")))
        initial_color = THEME.get("btn_initial", "")
        hover_color = THEME.get("btn_hover", "")

        for mode_key in ("review", "standard"):
            for btn in self._get_mode_buttons(mode_key):
                try:
                    if active_mode == mode_key:
                        color = hover_color
                    elif completed_for_game == mode_key:
                        color = inactive_color
                    else:
                        color = initial_color
                    btn.configure(fg_color=color)
                    if active_mode != mode_key and hasattr(btn, "_on_leave"):
                        btn._on_leave(None)
                except (AttributeError, RuntimeError, ValueError):
                    pass

        for frame_attr, m_key in (
            ("frame_review", "review"),
            ("frame_standard", "standard"),
        ):
            frm = getattr(self, frame_attr, None)
            if frm is not None:
                try:
                    frm.configure(border_width=0 if active_mode == m_key else 1)
                except (AttributeError, RuntimeError, ValueError):
                    pass

        self.set_notes_enabled(getattr(self, "_notes_enabled", False))

    def set_notes_enabled(self, enabled: bool):
        """Shows and enables Notes only after analysis completes, syncing active styling."""
        self._notes_enabled = bool(enabled)
        is_notes_active = (
            self._notes_enabled
            and getattr(self, "active_engine_mode", None) == "notes"
        )
        disabled_color = THEME.get("btn_disabled", THEME.get("bg_panel", THEME.get("btn_initial", "")))
        enabled_color = (
            THEME.get("btn_hover", "")
            if is_notes_active
            else THEME.get("btn_initial", "")
        )
        for btn in self._get_notes_buttons():
            try:
                if self._notes_enabled:
                    btn.configure(state="normal", fg_color=enabled_color)
                    if not is_notes_active and hasattr(btn, "_on_leave"):
                        btn._on_leave(None)
                else:
                    btn.configure(state="disabled", fg_color=disabled_color)
            except (AttributeError, RuntimeError, ValueError):
                pass

        for frm in self._get_notes_frames():
            try:
                if self._notes_enabled:
                    if frm.winfo_manager() != "pack":
                        pack_options = {"side": "left", "padx": 2, "pady": 0}
                        divider = getattr(self, "analysis_mode_divider", None)
                        if divider is not None:
                            pack_options["before"] = divider
                        frm.pack(**pack_options)
                elif frm.winfo_manager() == "pack":
                    frm.pack_forget()
                frm.configure(border_width=0 if is_notes_active else 1)
            except (AttributeError, RuntimeError, ValueError):
                pass

    def on_analysis_mode_completed(self, completed_mode: str, game_obj=None):
        """
        Called when Standard or Review finishes for a game:
        - Marks completed_mode as the latest completed mode for that game
        - Enables the Notes button (without forcing it into pressed state unless active)
        - Styles the completed mode button as 'inactive' (completed)
        """
        if completed_mode not in ("standard", "review"):
            return

        target = game_obj or getattr(self, "active_game", None) or getattr(self, "current_game", None)
        if not hasattr(self, "_completed_modes_by_game") or self._completed_modes_by_game is None:
            self._completed_modes_by_game = {}

        if target is not None:
            self._completed_modes_by_game[id(target)] = completed_mode

        if target is None or target in (getattr(self, "active_game", None), getattr(self, "current_game", None)):
            self._last_completed_mode = completed_mode
            self.set_notes_enabled(True)
            self._apply_mode_button_visuals()

    def reset_notes_mode_state(self, game_obj=None):
        """
        Resets Notes and completed-mode indicators when loading a different game,
        restoring enabled state only if that specific game already has cached analysis results.
        """
        if not hasattr(self, "_completed_modes_by_game") or self._completed_modes_by_game is None:
            self._completed_modes_by_game = {}

        if getattr(self, "active_engine_mode", None) == "notes":
            self.active_engine_mode = None
        if getattr(self, "_selected_mode_button", None) == "notes":
            self._selected_mode_button = None

        cache = getattr(self, "analysis_cache", None) or {}
        game_key = id(game_obj) if game_obj is not None else None
        cached_mode = self._completed_modes_by_game.get(game_key) if game_key is not None else None

        if cached_mode is None and game_key is not None and game_key in cache and cache[game_key]:
            cached_mode = "review"

        self._last_completed_mode = cached_mode
        self.set_notes_enabled(bool(cached_mode))
        self._apply_mode_button_visuals()

    def cancel_active_analysis_workers(self):
        """Stops any running analysis or notes worker and shuts down its Stockfish process."""
        prev_analysis = getattr(self, "_current_analysis_worker", None)
        if prev_analysis is not None:
            prev_analysis.cancel = True
            stop_fn = getattr(prev_analysis, "stop_engine", None)
            if callable(stop_fn):
                stop_fn()
            elif getattr(prev_analysis, "engine_client", None):
                try:
                    prev_analysis.engine_client.stop_active_engine()
                except (AttributeError, RuntimeError, OSError):
                    pass

        prev_notes = getattr(self, "_current_notes_worker", None)
        if prev_notes is not None:
            prev_notes.cancel = True
            stop_fn = getattr(prev_notes, "stop_engine", None)
            if callable(stop_fn):
                stop_fn()
            elif getattr(prev_notes, "engine_client", None):
                try:
                    prev_notes.engine_client.stop_active_engine()
                except (AttributeError, RuntimeError, OSError):
                    pass

    def reset_notes_button_visual(self):
        """Returns the Notes button from pressed/active color back to its enabled/disabled state."""
        self.clear_notes_active_state()
        self._apply_mode_button_visuals()

    def _reset_notes_button_visual(self):
        self.reset_notes_button_visual()

    def trigger_engine_mode(self, mode_name):
        if mode_name is None:
            self.active_engine_mode = None
            self._selected_mode_button = None
            self.cancel_active_analysis_workers()
            self.clear_notes_active_state()
            self._apply_mode_button_visuals()
            return

        if mode_name != "notes":
            self.clear_notes_active_state()
            return

        # If Notes is clicked before Review or Standard finishes, ensure it cannot stay active/pressed
        if not getattr(self, "_notes_enabled", False):
            self.clear_notes_active_state()
            return

        self.cancel_active_analysis_workers()
        self.active_engine_mode = "notes"
        self._selected_mode_button = "notes"

        if getattr(self, "_engine_running", False) and hasattr(self, "stop_raw_engine_analysis"):
            try:
                self.stop_raw_engine_analysis()
            except (AttributeError, RuntimeError, OSError):
                pass
            self._engine_running = False

        self.set_notes_enabled(True)
        self._apply_mode_button_visuals()

        if hasattr(self, "review_container"):
            try:
                self.review_container.pack_forget()
            except (AttributeError, RuntimeError):
                try:
                    self.review_container.grid_forget()
                except (AttributeError, RuntimeError):
                    pass

        shown = False
        for c_name in ("candidates_container", "candidates_frame", "engine_container", "analysis_container", "analysis_frame"):
            if hasattr(self, c_name):
                try:
                    container = getattr(self, c_name)
                    try:
                        manager = container.winfo_manager()
                    except (AttributeError, RuntimeError):
                        manager = ""
                    if manager == "grid":
                        container.grid(sticky="nsew")
                    else:
                        container.pack(fill="both", expand=True)
                    shown = True
                except (AttributeError, RuntimeError, ValueError) as e:
                    print(f"[NOTES UI DEBUG] Could not display {c_name}: {e}")
                    sys.stdout.flush()

        if not shown and hasattr(self, "pv_textbox") and self.pv_textbox:
            try:
                parent = getattr(self.pv_textbox, "master", None)
                if parent:
                    try:
                        p_manager = parent.winfo_manager()
                    except (AttributeError, RuntimeError):
                        p_manager = ""
                    if p_manager == "grid":
                        parent.grid(sticky="nsew")
                    else:
                        parent.pack(fill="both", expand=True)
            except (AttributeError, RuntimeError, ValueError) as e:
                print(f"[NOTES UI DEBUG] Could not display pv_textbox parent: {e}")
                sys.stdout.flush()

        selected_game = (
            getattr(self, "current_game", None)
            or getattr(self, "active_game", None)
            or getattr(self, "root_game_node", None)
            or (getattr(self, "game_list", None) or [None])[0]
        )
        if selected_game:
            self.active_game = selected_game
            self.note_rows = {}
            self.start_notes_analysis(selected_game)

    def activate_notes_mode(self):
        """Runs the Notes workflow when the enabled Notes button is clicked."""
        if not getattr(self, "_notes_enabled", False):
            return
        EngineNotesMixin.trigger_engine_mode(self, "notes")

    @staticmethod
    def _captured_piece_type(board_before, move):
        if board_before.is_en_passant(move):
            return chess.PAWN
        captured = board_before.piece_at(move.to_square)
        return captured.piece_type if captured else None

    @staticmethod
    def _detect_pin_or_skewer(board_after, mover_color, target_sq):
        """Finds pins and significant skewers along unobstructed slider rays."""
        piece = board_after.piece_at(target_sq)
        if not piece or piece.piece_type not in SLIDING_PIECES:
            return None

        ortho_dirs = ((1, 0), (-1, 0), (0, 1), (0, -1))
        diag_dirs = ((1, 1), (1, -1), (-1, 1), (-1, -1))

        if piece.piece_type == chess.ROOK:
            dirs = ortho_dirs
        elif piece.piece_type == chess.BISHOP:
            dirs = diag_dirs
        else:
            dirs = ortho_dirs + diag_dirs

        enemy_color = not mover_color
        found_pin = False
        found_skewer = False

        for df, dr in dirs:
            f = chess.square_file(target_sq) + df
            r = chess.square_rank(target_sq) + dr
            non_pawn_enemies = []

            while 0 <= f < 8 and 0 <= r < 8:
                sq = chess.square(f, r)
                occupant = board_after.piece_at(sq)
                if occupant is not None:
                    if occupant.color != enemy_color:
                        break
                    if occupant.piece_type == chess.PAWN:
                        break
                    if occupant.piece_type in NON_PAWN_TYPES:
                        non_pawn_enemies.append(occupant)
                        if len(non_pawn_enemies) == 2:
                            break
                f += df
                r += dr

            if len(non_pawn_enemies) == 2:
                front_val = PIECE_VALUES.get(non_pawn_enemies[0].piece_type, 0)
                rear_val = PIECE_VALUES.get(non_pawn_enemies[1].piece_type, 0)
                if front_val < rear_val:
                    found_pin = True
                elif (
                    non_pawn_enemies[0].piece_type == chess.KING
                    and board_after.is_check()
                    and rear_val - PIECE_VALUES.get(piece.piece_type, 0) >= 3
                ):
                    found_skewer = True

        if found_skewer:
            return "Skewering"
        if found_pin:
            return "Pinning"
        return None

    @staticmethod
    def _is_first_turning_point(move_num, is_white, eval_before, eval_after, review_tag):
        """Catches early evaluation swings when pawn-loss thresholds are borderline."""
        if move_num < 8 or review_tag in ("orange", "red"):
            return False
        if is_white:
            delta = eval_before - eval_after
        else:
            delta = eval_after - eval_before
        return delta >= 0.75

    @staticmethod
    def _find_alternative_captures(board_before, move):
        """Finds legal alternative captures that do not lose material on paper."""
        alt_captures = []
        for legal_mv in board_before.legal_moves:
            if legal_mv == move:
                continue
            if board_before.is_capture(legal_mv):
                mover_piece = board_before.piece_at(legal_mv.from_square)
                cap_type = EngineNotesMixin._captured_piece_type(board_before, legal_mv)
                if mover_piece and cap_type:
                    mover_val = PIECE_VALUES.get(mover_piece.piece_type, 0)
                    cap_val = PIECE_VALUES.get(cap_type, 0)
                    if cap_val < mover_val:
                        continue
                    cap_label = PIECE_NAMES.get(cap_type, "piece")
                    alt_captures.append(f"{board_before.san(legal_mv)} (takes {cap_label})")

        return alt_captures[:2]

    @staticmethod
    def _find_principal_opponent_reply(board_before, best_move, pv_line):
        """Returns the opponent's reply from the principal line after the best move."""
        if not best_move or not pv_line:
            return ""

        pv_moves = pv_line.split()
        if len(pv_moves) < 2:
            return ""

        pv_board = board_before.copy()
        try:
            pv_best_move = pv_board.parse_san(pv_moves[0])
            if pv_best_move != best_move:
                return ""
            pv_board.push(pv_best_move)
            opponent_reply = pv_board.parse_san(pv_moves[1])
            return pv_board.san(opponent_reply)
        except ValueError:
            return ""

    @staticmethod
    def _extract_eval_from_display(display_str):
        """Extracts a float eval like +1.66 or +1.6 from strings like 'Qd6 {+1.66}' or 'Qd6 +1.6' if present."""
        if not display_str:
            return None
        s = str(display_str)
        match = re.search(r"\{([+-]?\d+(?:\.\d+)?)\}", s)
        if not match:
            match = re.search(r"(?:^|\s)([+-]\d+(?:\.\d+)?)(?:\s|\[|$)", s)
        if match:
            try:
                return float(match.group(1))
            except ValueError:
                return None
        return None

    def _build_principle_note(
        self,
        board_before,
        move,
        review_tag="orange",
        eval_before=None,
        eval_after=None,
        best_move_san="",
        pv_line="",
    ):
        """Builds a chess-principle explanation inside {} brackets."""
        if board_before is None or move is None:
            return ""

        mover = board_before.piece_at(move.from_square)
        if mover is None:
            return ""

        mover_color = mover.color
        mover_name = PIECE_NAMES.get(mover.piece_type, "piece")
        board_after = board_before.copy()
        board_after.push(move)

        point_loss = None
        if isinstance(eval_before, (int, float)) and isinstance(eval_after, (int, float)):
            point_loss = round(
                eval_before - eval_after if mover_color == chess.WHITE else eval_after - eval_before,
                2,
            )
        if point_loss is None:
            severity = "Blunder" if review_tag == "red" else "Mistake"
        elif point_loss >= 2.6:
            severity = "Blunder"
        elif point_loss >= 1.0:
            severity = "Mistake"
        else:
            severity = "Inaccuracy"

        principles = []
        best_move = None
        if best_move_san:
            try:
                best_move = board_before.parse_san(best_move_san)
            except ValueError:
                best_move = None

        if best_move is not None:
            principles.append(f"best move: {best_move_san}")
            opponent_reply = self._find_principal_opponent_reply(board_before, best_move, pv_line)
            if opponent_reply:
                principles.append(f"threat: {opponent_reply}")
        else:
            alt_captures = self._find_alternative_captures(board_before, move)
            if alt_captures:
                principles.append(f"consider capture {', '.join(alt_captures)}")

        tactic = self._detect_pin_or_skewer(board_after, mover_color, move.to_square)
        if tactic:
            principles.append(tactic)

        enemy_color = not mover_color
        attackers = board_after.attackers(enemy_color, move.to_square)
        defenders = board_after.attackers(mover_color, move.to_square)
        if attackers and len(defenders) < len(attackers):
            principles.append(f"leaves {mover_name} undefended/overloaded")

        if mover.piece_type == chess.QUEEN and board_before.fullmove_number <= 18:
            principles.append("early queen move; coordinate rooks and central control first")
        elif mover.piece_type == chess.KING and not board_before.is_castling(move):
            if board_after.is_check():
                principles.append("king exposed/check")
        elif mover.piece_type == chess.ROOK:
            to_file = chess.square_file(move.to_square)
            file_has_pawns = any(
                board_after.piece_type_at(chess.square(to_file, r)) == chess.PAWN
                for r in range(8)
            )
            if not file_has_pawns:
                principles.append("rook off open/semi-open file")

        if board_before.is_capture(move):
            cap_type = self._captured_piece_type(board_before, move)
            if cap_type:
                cap_name = PIECE_NAMES.get(cap_type, "piece")
                if PIECE_VALUES.get(mover.piece_type, 0) > PIECE_VALUES.get(cap_type, 0) and attackers:
                    principles.append(f"unfavorable trade ({mover_name} for {cap_name})")

        if not principles:
            principles.append("loses central control, piece coordination, or tempo")

        eval_part = f" ({-point_loss:+.2f})" if point_loss is not None else ""
        detail = "; ".join(principles)
        return f"{{{severity}{eval_part}: {detail}}}"

    @staticmethod
    def _find_node_for_ply(game_obj, ply):
        if not game_obj or not ply or ply < 1:
            return None
        curr = game_obj
        for _ in range(ply):
            if curr.variations:
                curr = curr.variation(0)
            else:
                return None
        return curr

    def _load_plain_game_notes(self, game):
        self.note_rows = {}
        temp_board = game.board()

        for i, move in enumerate(game.mainline_moves()):
            ply = i + 1
            move_num = (i // 2) + 1
            is_white = (i % 2 == 0)
            played_san = temp_board.san(move)
            temp_board.push(move)
            node_obj = self._find_node_for_ply(game, ply)

            if move_num not in self.note_rows:
                self.note_rows[move_num] = {
                    "white_move": "",
                    "white_note": "",
                    "white_node": None,
                    "black_move": "",
                    "black_note": "",
                    "black_node": None,
                }

            if is_white:
                self.note_rows[move_num]["white_move"] = f"{move_num}. {played_san}"
                self.note_rows[move_num]["white_node"] = node_obj
            else:
                self.note_rows[move_num]["black_move"] = played_san
                self.note_rows[move_num]["black_node"] = node_obj

        self.sync_notes_selection()

    def _populate_notes_from_cached_rows(self, game_obj, cached_rows):
        """Builds Notes directly from completed Review or Standard rows without re-running Stockfish."""
        self.note_rows = {}
        prev_eval = 0.0
        for move_num in sorted(cached_rows.keys()):
            src = cached_rows[move_num]
            w_raw = src.get("white", "")
            w_tag = src.get("white_notes_tag", src.get("white_tag", "default"))
            w_node = src.get("white_node") or self._find_node_for_ply(game_obj, move_num * 2 - 1)

            b_raw = src.get("black", "")
            b_tag = src.get("black_notes_tag", src.get("black_tag", "default"))
            b_node = src.get("black_node") or self._find_node_for_ply(game_obj, move_num * 2)

            w_san = re.sub(r"\s*\{[^}]*\}\s*$", "", w_raw).strip()
            w_san = re.sub(r"\s*\[[^\]]*\]\s*$", "", w_san).strip()
            w_san = re.sub(r"\s+[+-]?\d+(?:\.\d+)?$", "", w_san).strip()

            b_san = re.sub(r"\s*\{[^}]*\}\s*$", "", b_raw).strip()
            b_san = re.sub(r"\s*\[[^\]]*\]\s*$", "", b_san).strip()
            b_san = re.sub(r"\s+[+-]?\d+(?:\.\d+)?$", "", b_san).strip()

            w_eval = self._extract_eval_from_display(w_raw)
            w_before = src.get("white_eval_before")
            w_after = src.get("white_eval_after", w_eval)
            if not isinstance(w_before, (int, float)):
                w_before = prev_eval
            if not isinstance(w_after, (int, float)):
                w_after = w_eval if w_eval is not None else prev_eval
            w_note = ""
            if w_node and w_node.parent:
                if move_num >= 8 and (
                    w_tag in ("orange", "red")
                    or self._is_first_turning_point(move_num, True, prev_eval, w_after, w_tag)
                ):
                    w_note = self._build_principle_note(
                        w_node.parent.board(),
                        w_node.move,
                        review_tag=w_tag,
                        eval_before=w_before,
                        eval_after=w_after,
                        best_move_san=src.get("white_best_move", ""),
                        pv_line=src.get("white_pv_line", ""),
                    )
            if isinstance(w_after, (int, float)):
                prev_eval = w_after

            b_eval = self._extract_eval_from_display(b_raw)
            b_before = src.get("black_eval_before")
            b_after = src.get("black_eval_after", b_eval)
            if not isinstance(b_before, (int, float)):
                b_before = prev_eval
            if not isinstance(b_after, (int, float)):
                b_after = b_eval if b_eval is not None else prev_eval
            b_note = ""
            if b_node and b_node.parent:
                if move_num >= 8 and (
                    b_tag in ("orange", "red")
                    or self._is_first_turning_point(move_num, False, prev_eval, b_after, b_tag)
                ):
                    b_note = self._build_principle_note(
                        b_node.parent.board(),
                        b_node.move,
                        review_tag=b_tag,
                        eval_before=b_before,
                        eval_after=b_after,
                        best_move_san=src.get("black_best_move", ""),
                        pv_line=src.get("black_pv_line", ""),
                    )
            if isinstance(b_after, (int, float)):
                prev_eval = b_after

            self.note_rows[move_num] = {
                "white_move": f"{move_num}. {w_san}" if w_san else "",
                "white_note": w_note,
                "white_node": w_node,
                "black_move": b_san if b_san else "",
                "black_note": b_note,
                "black_node": b_node,
            }

        self.sync_notes_selection()
        self.set_notes_enabled(True)

    def start_notes_analysis(self, target_game=None):
        if not getattr(self, "_notes_enabled", False):
            self.clear_notes_active_state()
            return

        if not target_game:
            target_game = (
                getattr(self, "current_game", None)
                or getattr(self, "active_game", None)
                or getattr(self, "root_game_node", None)
                or (getattr(self, "game_list", None) or [None])[0]
            )
        if not target_game:
            print("[NOTES ERROR] No active game available for notes.")
            sys.stdout.flush()
            return

        self.active_game = target_game
        self.current_game = target_game

        review_cache = getattr(self, "analysis_cache", None) or {}
        game_key = id(target_game)
        if game_key in review_cache and review_cache[game_key]:
            self._populate_notes_from_cached_rows(target_game, review_cache[game_key])
            return

        current_rows = getattr(self, "analysis_rows", None) or {}
        if current_rows and getattr(self, "_last_completed_mode", None) in ("review", "standard"):
            self._populate_notes_from_cached_rows(target_game, current_rows)
            return

        self._load_plain_game_notes(target_game)

        if getattr(self, "_notes_lock", None) is None:
            self._notes_lock = threading.Lock()

        with self._notes_lock:
            self.cancel_active_analysis_workers()
            worker = NotesWorker(target_game, self)
            self._current_notes_worker = worker
            worker.start()

    def jump_to_node(self, node):
        self.current_node = node
        self.board_node = node
        if hasattr(self, "board_widget") and self.board_widget and node:
            try:
                self.board_widget.set_position_fen(node.board().fen())
            except (AttributeError, RuntimeError, ValueError):
                pass
        elif hasattr(self, "_update_active_boards") and node:
            self._update_active_boards(node.board())
        self.sync_notes_selection()

    def sync_notes_selection(self):
        """Renders mistake notes into pv_textbox using the same inline layout as Candidates."""
        box = getattr(self, "pv_textbox", None) or getattr(self, "_cached_analysis_box", None)
        if not box:
            return

        try:
            box.configure(fg_color=THEME.get("bg_surface", ""))
        except (AttributeError, RuntimeError, ValueError):
            pass

        target_box = getattr(box, "_textbox", getattr(box, "textbox", box))

        try:
            target_box.configure(state="normal")
            target_box.delete("1.0", "end")

            rows = getattr(self, "note_rows", None) or {}
            if not rows:
                target_box.insert("end", "[No notes available]\n")
                target_box.configure(state="disabled")
                return

            text_primary = THEME.get("text_primary", "")
            text_secondary = THEME.get("text_secondary", "")
            target_box.tag_config("move_tag", foreground=text_primary)
            target_box.tag_config("comment_tag", foreground=text_secondary)

            for m_num in sorted(rows.keys()):
                entry = rows[m_num]
                w_move = entry.get("white_move", "")
                w_note = entry.get("white_note", "")
                w_node = entry.get("white_node")

                b_move = entry.get("black_move", "")
                b_note = entry.get("black_note", "")
                b_node = entry.get("black_node")

                if w_move:
                    w_tag_name = f"nw_{m_num}_{id(w_node)}" if w_node else f"nw_{m_num}"
                    target_box.insert("end", f"{w_move} ", (w_tag_name, "move_tag"))
                    if w_node:
                        target_box.tag_bind(
                            w_tag_name,
                            "<Button-1>",
                            lambda e, n=w_node: self.jump_to_node(n),
                        )
                if w_note:
                    target_box.insert("end", f"{w_note} ", ("comment_tag",))

                if b_move:
                    b_tag_name = f"nb_{m_num}_{id(b_node)}" if b_node else f"nb_{m_num}"
                    target_box.insert("end", f"{b_move} ", (b_tag_name, "move_tag"))
                    if b_node:
                        target_box.tag_bind(
                            b_tag_name,
                            "<Button-1>",
                            lambda e, n=b_node: self.jump_to_node(n),
                        )
                if b_note:
                    target_box.insert("end", f"{b_note} ", ("comment_tag",))

            target_box.configure(state="disabled")

        except (AttributeError, RuntimeError, ValueError, sqlite3.Error) as e:
            print(f"[SYNC NOTES ERROR]: {e}")
            sys.stdout.flush()
            traceback.print_exc()

    def _sync_notes_selection(self):
        self.sync_notes_selection()
