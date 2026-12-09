import threading
import chess.pgn
from core.chess_engine import ChessEngine, classify_move_evaluation
from core.constants import THEME


class EngineStandardMixin:
    EVAL_PROFILE = "lichess"  # "lichess" or "chesscom"

    def trigger_engine_mode(self, mode_name):
        if hasattr(self, "clear_notes_active_state"):
            self.clear_notes_active_state()

        self.active_engine_mode = mode_name
        self._selected_mode_button = mode_name

        if hasattr(self, "_update_analysis_buttons_state"):
            try:
                self._update_analysis_buttons_state()
            except Exception:
                pass
        elif hasattr(self, "btn_standard") and self.btn_standard:
            try:
                self.btn_standard.configure(fg_color=THEME.get("btn_hover", ""))
            except Exception:
                pass

        if hasattr(self, "candidates_container"):
            try:
                self.candidates_container.pack_forget()
            except Exception:
                pass
        if hasattr(self, "review_container"):
            try:
                self.review_container.pack(fill="both", expand=True)
            except Exception:
                pass

        target_game = getattr(self, "active_game", None) or getattr(self, "current_game", None)
        if target_game:
            self.active_game = target_game
            self.start_standard_analysis(target_game)

    def toggle_game(self, event):
        item = self.pgn_tree.identify_row(event.y)
        if not item:
            return

        self.pgn_tree.selection_set(item)

        game = self.preview_lookup.get(item)
        if not game:
            return

        self.active_game = game
        self.current_node = game
        self.root_game_node = game

        self._update_active_boards(self.current_node.board())

        exporter = chess.pgn.StringExporter(headers=True, variations=True, comments=True, columns=None)
        pgn_text_export = game.accept(exporter)

        self.pgn_data_text.configure(state="normal")
        self.pgn_data_text.delete("1.0", "end")
        self.pgn_data_text.insert("end", pgn_text_export)
        self.pgn_data_text.configure(state="disabled")

        self._load_plain_game_moves(game)
        if hasattr(self, "reset_notes_mode_state"):
            self.reset_notes_mode_state(game)

    def _load_plain_game_moves(self, game):
        self.analysis_rows = {}
        temp_board = game.board()

        for i, move in enumerate(game.mainline_moves()):
            ply = i + 1
            move_num = (i // 2) + 1
            is_white = (i % 2 == 0)
            played_san = temp_board.san(move)
            temp_board.push(move)

            if move_num not in self.analysis_rows:
                self.analysis_rows[move_num] = {
                    "white": "",
                    "black": "",
                    "white_tag": "default",
                    "black_tag": "default",
                    "white_node": None,
                    "black_node": None,
                }

            if is_white:
                self.analysis_rows[move_num]["white"] = played_san
            else:
                self.analysis_rows[move_num]["black"] = played_san

        self._sync_analysis_selection()

    def start_standard_analysis(self, target_game):
        if hasattr(self, "clear_notes_active_state"):
            self.clear_notes_active_state()
        self._run_analysis_worker(target_game, mode="standard")

    def _run_analysis_worker(self, target_game, mode="standard"):
        if hasattr(self, "clear_notes_active_state"):
            self.clear_notes_active_state()
        if hasattr(self, "cancel_active_analysis_workers"):
            self.cancel_active_analysis_workers()
        if hasattr(self, "set_notes_enabled"):
            self.set_notes_enabled(False)
        if hasattr(self, "_apply_mode_button_visuals"):
            self._apply_mode_button_visuals()

        self.analysis_rows = {}

        if hasattr(self, "_current_analysis_worker") and self._current_analysis_worker:
            self._current_analysis_worker.cancel = True

        profile = getattr(self, "EVAL_PROFILE", "lichess")

        class WorkerThread(threading.Thread):
            def __init__(self, game_obj, outer, analysis_mode, eval_profile):
                super().__init__()
                self.game_obj = game_obj
                self.outer = outer
                self.analysis_mode = analysis_mode
                self.eval_profile = eval_profile
                self.cancel = False
                self.daemon = True
                self.engine_client = None
                self.last_eval = 0.0
                self.white_streak = 0
                self.black_streak = 0

            def stop_engine(self):
                if self.engine_client is not None:
                    try:
                        self.engine_client.stop_active_engine()
                    except (AttributeError, RuntimeError, OSError):
                        pass

            def run(self):
                def stream_callback(res):
                    if self.cancel:
                        return

                    ply = res.get("ply")
                    move_num = res["move_num"]
                    is_white = res["is_white"]
                    curr_eval = res.get("eval_after", 0.0)
                    eval_before = res.get("eval_before", self.last_eval)
                    played_san = res["played_san"]
                    board_before = res.get("board_before")
                    move_obj = res.get("move")

                    if not ply:
                        ply = move_num * 2 - 1 if is_white else move_num * 2
                    curr_n = None
                    if hasattr(self.outer, "_find_node_for_ply"):
                        curr_n = self.outer._find_node_for_ply(self.game_obj, ply)

                    tag, self.white_streak, self.black_streak, _ = classify_move_evaluation(
                        move_num=move_num,
                        is_white=is_white,
                        eval_before=eval_before,
                        eval_after=curr_eval,
                        white_streak=self.white_streak,
                        black_streak=self.black_streak,
                        board_before=board_before,
                        move=move_obj,
                        profile=self.eval_profile,
                    )
                    self.last_eval = curr_eval

                    pv_line = res.get("pv_line", "")
                    eval_str = f" {curr_eval:+.1f}" if abs(curr_eval) >= 1.5 else ""
                    pv_str = f" [{pv_line}]" if pv_line and self.analysis_mode == "standard" else ""

                    move_display = f"{played_san}{eval_str}{pv_str}"

                    if move_num not in self.outer.analysis_rows:
                        self.outer.analysis_rows[move_num] = {
                            "white": "",
                            "black": "",
                            "white_tag": "default",
                            "black_tag": "default",
                            "white_node": None,
                            "black_node": None,
                        }

                    if is_white:
                        self.outer.analysis_rows[move_num]["white"] = move_display
                        self.outer.analysis_rows[move_num]["white_tag"] = tag
                        if curr_n is not None:
                            self.outer.analysis_rows[move_num]["white_node"] = curr_n
                    else:
                        self.outer.analysis_rows[move_num]["black"] = move_display
                        self.outer.analysis_rows[move_num]["black_tag"] = tag
                        if curr_n is not None:
                            self.outer.analysis_rows[move_num]["black_node"] = curr_n

                    self.outer.after(0, self.outer._sync_analysis_selection)

                try:
                    engine_worker = ChessEngine()
                    self.engine_client = engine_worker
                    engine_worker.analyze_game(
                        self.game_obj,
                        mode=self.analysis_mode,
                        callback=stream_callback,
                        worker_ref=self,
                    )
                    if not self.cancel and self.analysis_mode in ("review", "standard"):
                        if not hasattr(self.outer, "analysis_cache"):
                            self.outer.analysis_cache = {}
                        self.outer.analysis_cache[id(self.game_obj)] = {
                            k: dict(v) for k, v in self.outer.analysis_rows.items()
                        }
                        if hasattr(self.outer, "on_analysis_mode_completed"):
                            done_mode = self.analysis_mode
                            done_game = self.game_obj
                            self.outer.after(
                                0,
                                lambda m=done_mode, g=done_game: self.outer.on_analysis_mode_completed(m, g),
                            )
                finally:
                    self.stop_engine()

        self._current_analysis_worker = WorkerThread(target_game, self, mode, profile)
        self._current_analysis_worker.start()
