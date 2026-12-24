# gui/patterns/engine_piece_mixin.py

import queue
import threading
import chess.pgn
import gui.app_state as state
from core.chess_engine import ChessEngine
from core.constants import THEME
from gui.statusbar import set_status_message


class EnginePieceMixin:
    ENDGAME_SCAN_DEPTH = 12
    ENDGAME_RECHECK_DEPTH = 14
    ENDGAME_CONFIRM_DEPTH = 16
    ENDGAME_MIN_EVAL = 4.5

    def trigger_engine_mode(self, mode_name):
        self.active_engine_mode = mode_name

        if mode_name == "calculation_pattern_mode":
            self.start_endgame_calculation()
            return

        if hasattr(self, "btn_standard") and self.btn_standard:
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

        if self.active_game:
            self.start_piece_pattern_analysis(self.active_game)

    @staticmethod
    def _resolve_calculation_game(game):
        if hasattr(game, "mainline_moves") and hasattr(game, "headers"):
            return game
        if isinstance(game, dict):
            for key in ("game_object", "game", "game_obj", "node", "pgn", "item", "target_game"):
                resolved = EnginePieceMixin._resolve_calculation_game(game.get(key))
                if resolved is not None:
                    return resolved
        return None

    def _get_calculation_source_games(self):
        if getattr(self, "_endgame_calculation_results_active", False):
            source_games = getattr(self, "_calculation_source_games", None)
            return list(source_games if source_games is not None else getattr(self, "game_list", []))

        tree = getattr(self, "pgn_tree", None)
        if tree is not None:
            preview_lookup = getattr(self, "preview_lookup", {})
            try:
                return [preview_lookup[item] for item in tree.get_children() if item in preview_lookup]
            except Exception:
                return []

        source_games = getattr(self, "_calculation_source_games", None)
        return list(source_games if source_games is not None else getattr(self, "game_list", []))

    def _find_endgame_advantage(self, game, engine, worker_ref=None, on_match=None):
        window_results = []

        def result_ply(result):
            try:
                if result.get("ply") is not None:
                    return int(result["ply"])
                move_num = int(result.get("move_num", 1))
                return (move_num - 1) * 2 + (1 if result.get("is_white", True) else 2)
            except (TypeError, ValueError):
                return None

        def position_from_result(result):
            try:
                score = float(result.get("eval_after"))
                board = result.get("board")
                piece_count = len(board.piece_map())
                move_num = int(result.get("move_num"))
                target_ply = result_ply(result)
                if target_ply is None:
                    return None
            except (TypeError, ValueError, AttributeError):
                return None

            return (
                piece_count,
                move_num,
                target_ply,
                score,
                result.get("played_san", ""),
                result.get("is_white", True),
            )

        def on_analysis(result):
            if worker_ref and getattr(worker_ref, "cancel", False):
                return
            window_results.append(result)

        end_move = min(game.end().board().fullmove_number, 39)
        engine.analyze_game(
            game,
            mode="review",
            start_move=30,
            end_move=end_move,
            callback=on_analysis,
            worker_ref=worker_ref,
            depth=self.ENDGAME_SCAN_DEPTH,
        )

        if worker_ref and getattr(worker_ref, "cancel", False):
            return None

        def is_candidate(result):
            try:
                return abs(float(result.get("eval_after"))) >= self.ENDGAME_MIN_EVAL
            except (TypeError, ValueError):
                return False

        if not any(is_candidate(result) for result in window_results):
            return None

        window_results.clear()
        engine.analyze_game(
            game,
            mode="review",
            start_move=30,
            end_move=end_move,
            callback=on_analysis,
            worker_ref=worker_ref,
            depth=self.ENDGAME_RECHECK_DEPTH,
        )

        if worker_ref and getattr(worker_ref, "cancel", False):
            return None

        qualifying_results = [
            result
            for result in window_results
            if is_candidate(result) and result_ply(result) is not None
        ]

        if not qualifying_results:
            return None

        qualifying_result = min(qualifying_results, key=result_ply)
        qualifying_position = position_from_result(qualifying_result)
        if qualifying_position is None:
            return None

        direction = 1 if qualifying_position[3] >= self.ENDGAME_MIN_EVAL else -1
        try:
            score_before = float(qualifying_result.get("eval_before"))
        except (TypeError, ValueError):
            score_before = None

        onset_result = qualifying_result
        if score_before is None or score_before * direction >= self.ENDGAME_MIN_EVAL:
            earlier_results = []

            def on_earlier_analysis(result):
                if worker_ref and getattr(worker_ref, "cancel", False):
                    return
                target_ply = result_ply(result)
                if target_ply is not None and target_ply < qualifying_position[2]:
                    earlier_results.append(result)

            if worker_ref and getattr(worker_ref, "cancel", False):
                return None

            earlier_end_move = qualifying_position[1] - (1 if qualifying_position[5] else 0)
            engine.analyze_game(
                game,
                mode="review",
                start_move=1,
                end_move=earlier_end_move,
                callback=on_earlier_analysis,
                worker_ref=worker_ref,
                depth=self.ENDGAME_RECHECK_DEPTH,
            )

            if worker_ref and getattr(worker_ref, "cancel", False):
                return None

            history_by_ply = {
                target_ply: result
                for result in earlier_results
                if (target_ply := result_ply(result)) is not None
            }
            for result in window_results:
                target_ply = result_ply(result)
                if target_ply is not None and target_ply <= qualifying_position[2]:
                    history_by_ply[target_ply] = result

            history = sorted(history_by_ply.items())
            qualifying_index = next(
                (index for index, (target_ply, _) in enumerate(history) if target_ply == qualifying_position[2]),
                None,
            )
            if qualifying_index is not None:
                onset_index = qualifying_index
                for index in range(qualifying_index - 1, -1, -1):
                    try:
                        score = float(history[index][1].get("eval_after"))
                    except (TypeError, ValueError):
                        break
                    if score * direction < self.ENDGAME_MIN_EVAL:
                        break
                    onset_index = index
                onset_result = history[onset_index][1]

        onset_position = position_from_result(onset_result) or qualifying_position
        if worker_ref and getattr(worker_ref, "cancel", False):
            return None

        confirmed_results = []
        confirm_start_move = max(1, onset_position[1] - 1)
        engine.analyze_game(
            game,
            mode="review",
            start_move=confirm_start_move,
            end_move=onset_position[1],
            callback=confirmed_results.append,
            worker_ref=worker_ref,
            depth=self.ENDGAME_CONFIRM_DEPTH,
        )

        if worker_ref and getattr(worker_ref, "cancel", False):
            return None

        confirmed_result = next(
            (result for result in confirmed_results if result_ply(result) == onset_position[2]),
            None,
        )
        if confirmed_result is None:
            return None

        try:
            confirmed_score = float(confirmed_result.get("eval_after"))
        except (TypeError, ValueError):
            return None
        if confirmed_score * direction < self.ENDGAME_MIN_EVAL:
            return None

        try:
            confirmed_score_before = float(confirmed_result.get("eval_before"))
        except (TypeError, ValueError):
            confirmed_score_before = None

        if confirmed_score_before is not None and confirmed_score_before * direction >= self.ENDGAME_MIN_EVAL:
            confirmed_history = []
            engine.analyze_game(
                game,
                mode="review",
                start_move=1,
                end_move=onset_position[1],
                callback=confirmed_history.append,
                worker_ref=worker_ref,
                depth=self.ENDGAME_CONFIRM_DEPTH,
            )

            if worker_ref and getattr(worker_ref, "cancel", False):
                return None

            history_by_ply = {}
            for result in confirmed_history:
                target_ply = result_ply(result)
                if target_ply is not None and target_ply <= onset_position[2]:
                    history_by_ply[target_ply] = result
            ordered_history = sorted(history_by_ply.items())
            confirmed_index = next(
                (index for index, (ply, _) in enumerate(ordered_history) if ply == onset_position[2]),
                None,
            )
            if confirmed_index is not None:
                confirmed_result = ordered_history[confirmed_index][1]
                onset_index = confirmed_index
                for index in range(confirmed_index - 1, -1, -1):
                    try:
                        score = float(ordered_history[index][1].get("eval_after"))
                    except (TypeError, ValueError):
                        break
                    if score * direction < self.ENDGAME_MIN_EVAL:
                        break
                    onset_index = index
                onset_result = ordered_history[onset_index][1]
                onset_position = position_from_result(onset_result) or onset_position
                confirmed_result = onset_result

        try:
            confirmed_score = float(confirmed_result.get("eval_after"))
        except (TypeError, ValueError):
            return None
        if confirmed_score * direction < self.ENDGAME_MIN_EVAL:
            return None

        confirmed_position = position_from_result(confirmed_result)
        if confirmed_position is None:
            return None

        if on_match:
            on_match(confirmed_position)
        return confirmed_position

    def start_endgame_calculation(self):
        source_games = self._get_calculation_source_games()
        if not source_games:
            set_status_message("Endgame calculation: no games to analyze.")
            return

        self._calculation_source_games = list(source_games)
        self._endgame_calculation_results_active = True

        self._endgame_calculation_generation = getattr(self, "_endgame_calculation_generation", 0) + 1
        generation = self._endgame_calculation_generation
        previous_worker = getattr(self, "_endgame_calculation_worker", None)
        if previous_worker:
            previous_worker.cancel = True
            if previous_worker.engine_client:
                previous_worker.engine_client.stop_active_engine()

        outer = self
        updates = queue.Queue()
        self._endgame_calculation_updates = updates

        class EndgameCalculationWorker(threading.Thread):
            def __init__(self):
                super().__init__(daemon=True)
                self.cancel = False
                self.engine_client = None

            def run(self):
                matching_games = []

                def progress_message(index):
                    return (
                        f"Evaluating game {index + 1}, "
                        f"{len(matching_games)}/{len(source_games)} matches found."
                    )

                def publish_match(rank, index, raw_game):
                    existing = next((item for item in matching_games if item[1] == index), None)
                    if existing and existing[0] == rank:
                        return
                    matching_games[:] = [item for item in matching_games if item[1] != index]
                    matching_games.append((rank, index, raw_game))
                    ordered_matches = sorted(matching_games, key=lambda item: (item[0][:2], item[1]))
                    ordered_games = [item[2] for item in ordered_matches]
                    positions = {
                        id(item[2]): {
                            "piece_count": item[0][0],
                            "move_num": item[0][1],
                            "ply": item[0][2],
                            "score": item[0][3],
                            "played_san": item[0][4] if len(item[0]) > 4 else "",
                            "is_white": item[0][5] if len(item[0]) > 5 else True,
                        }
                        for item in ordered_matches
                        if len(item[0]) >= 4
                    }
                    updates.put(("results", ordered_games, False, positions))
                    updates.put(("status", progress_message(index)))

                try:
                    engine_name = outer._get_current_engine_name() if hasattr(outer, "_get_current_engine_name") else "Stockfish"
                    self.engine_client = ChessEngine(current_engine=engine_name)
                    verify_health = getattr(self.engine_client, "verify_health", None)
                    if callable(verify_health) and not verify_health():
                        raise RuntimeError("The configured chess engine is unavailable.")

                    for index, raw_game in enumerate(source_games):
                        if self.cancel or generation != getattr(outer, "_endgame_calculation_generation", generation):
                            return

                        updates.put(("status", progress_message(index)))
                        game = outer._resolve_calculation_game(raw_game)
                        if game is not None:
                            rank = outer._find_endgame_advantage(
                                game,
                                self.engine_client,
                                self,
                                on_match=lambda match_rank, idx=index, raw=raw_game: publish_match(
                                    match_rank, idx, raw
                                ),
                            )
                            if rank is not None:
                                publish_match(rank, index, raw_game)

                    if self.cancel or generation != getattr(outer, "_endgame_calculation_generation", generation):
                        return

                    ordered_matches = sorted(matching_games, key=lambda item: (item[0][:2], item[1]))
                    ordered_games = [item[2] for item in ordered_matches]
                    positions = {
                        id(item[2]): {
                            "piece_count": item[0][0],
                            "move_num": item[0][1],
                            "ply": item[0][2],
                            "score": item[0][3],
                            "played_san": item[0][4] if len(item[0]) > 4 else "",
                            "is_white": item[0][5] if len(item[0]) > 5 else True,
                        }
                        for item in ordered_matches
                        if len(item[0]) >= 4
                    }
                    updates.put(("results", ordered_games, True, positions))
                    updates.put((
                        "status",
                        f"Evaluated {len(source_games)} games, "
                        f"{len(matching_games)}/{len(source_games)} matches found.",
                    ))
                except Exception as error:
                    print(f"[ENDGAME CALCULATION ERROR] {error}")
                    updates.put(("error", "Endgame calculation failed; check the engine configuration."))
                finally:
                    if self.engine_client:
                        self.engine_client.stop_active_engine()

        self._endgame_calculation_worker = EndgameCalculationWorker()
        set_status_message(f"Evaluating game 1, 0/{len(source_games)} matches found.")

        worker = self._endgame_calculation_worker

        def publish_updates():
            if generation != getattr(self, "_endgame_calculation_generation", generation):
                return

            while True:
                try:
                    update = updates.get_nowait()
                except queue.Empty:
                    break

                if update[0] == "results":
                    self._show_endgame_calculation_results(
                        generation,
                        update[1],
                        complete=update[2],
                        positions=update[3] if len(update) > 3 else None,
                    )
                elif update[0] == "status":
                    self._set_endgame_calculation_status(generation, update[1])
                elif update[0] == "error":
                    self._set_endgame_calculation_status(generation, update[1])

            if worker.is_alive() or not updates.empty():
                self.after(50, publish_updates)

        self.after(50, publish_updates)
        self._endgame_calculation_worker.start()

    def _set_endgame_calculation_status(self, generation, message):
        if generation == getattr(self, "_endgame_calculation_generation", generation):
            set_status_message(message)

    def _show_endgame_calculation_results(self, generation, games, complete=True, positions=None):
        if generation != getattr(self, "_endgame_calculation_generation", generation):
            return

        self.game_list = list(games)
        self._endgame_calculation_results_active = True
        self._endgame_calculation_positions = dict(positions or {})
        if hasattr(self, "populate_catalog_tree"):
            self.populate_catalog_tree(
                self.game_list,
                preserve_order=True,
                select_first=False,
            )

    def toggle_game(self, event):
        if not hasattr(self, "pgn_tree") or not self.pgn_tree:
            return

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

        if hasattr(self, "_update_active_boards"):
            self._update_active_boards(self.current_node.board())

        if hasattr(self, "pgn_data_text") and self.pgn_data_text:
            try:
                exporter = chess.pgn.StringExporter(headers=True, variations=True, comments=True, columns=None)
                pgn_text_export = game.accept(exporter)

                self.pgn_data_text.configure(state="normal")
                self.pgn_data_text.delete("1.0", "end")
                self.pgn_data_text.insert("end", pgn_text_export)
                self.pgn_data_text.configure(state="disabled")
            except Exception as e:
                print(f"[PGN EXPORT ERROR] {e}")

        self._load_piece_pattern_moves(game)

    def _load_piece_pattern_moves(self, game):
        self.analysis_rows = {}

        # Resolve target piece dynamically from state or instance
        if hasattr(state, "patterns_state") and isinstance(state.patterns_state, dict):
            p_val = state.patterns_state.get("target_piece")
            if p_val:
                self.target_piece = p_val
        elif hasattr(state, "selected_piece") and state.selected_piece:
            self.target_piece = state.selected_piece
        elif not hasattr(self, "target_piece") or not self.target_piece:
            self.target_piece = "wp"

        temp_board = game.board()

        # Parse two-letter code (e.g. 'wb' -> color=WHITE, type=BISHOP) or single letter fallback
        p_id = str(self.target_piece).strip().lower()
        target_color = None
        target_type_char = None

        if len(p_id) == 2:
            target_color = chess.WHITE if p_id[0] == 'w' else chess.BLACK
            target_type_char = p_id[1]
        elif len(p_id) == 1:
            target_type_char = p_id
            target_color = None

        expected_type = {
            "p": chess.PAWN,
            "n": chess.KNIGHT,
            "b": chess.BISHOP,
            "r": chess.ROOK,
            "q": chess.QUEEN,
            "k": chess.KING
        }.get(target_type_char, chess.PAWN)

        for i, move in enumerate(game.mainline_moves()):
            move_num = (i // 2) + 1
            is_white = (i % 2 == 0)
            played_san = temp_board.san(move)

            piece_type = temp_board.piece_type_at(move.from_square)
            piece_color = temp_board.color_at(move.from_square)

            # Check if this move matches our target piece pattern and color
            type_matches = (piece_type == expected_type)
            color_matches = (target_color is None) or (piece_color == target_color)
            is_match = (type_matches and color_matches)

            temp_board.push(move)

            if move_num not in self.analysis_rows:
                self.analysis_rows[move_num] = {
                    "white": "", "black": "",
                    "white_tag": "default", "black_tag": "default"
                }

            display_san = f"[{played_san}]" if is_match else played_san
            tag_val = "green" if is_match else "default"

            if is_white:
                self.analysis_rows[move_num]["white"] = display_san
                self.analysis_rows[move_num]["white_tag"] = tag_val
            else:
                self.analysis_rows[move_num]["black"] = display_san
                self.analysis_rows[move_num]["black_tag"] = tag_val

        if hasattr(self, "_sync_analysis_selection"):
            self._sync_analysis_selection()

    def start_piece_pattern_analysis(self, target_game):
        self._run_piece_analysis_worker(target_game)

    def _run_piece_analysis_worker(self, target_game):
        self._load_piece_pattern_moves(target_game)

        if hasattr(self, '_current_analysis_worker') and self._current_analysis_worker:
            self._current_analysis_worker.cancel = True

        class PieceWorkerThread(threading.Thread):
            def __init__(self, game_obj, outer):
                super().__init__()
                self.game_obj = game_obj
                self.outer = outer
                self.cancel = False
                self.daemon = True

            def run(self):
                # Placeholder for background pattern evaluations if needed
                pass

        self._current_analysis_worker = PieceWorkerThread(target_game, self)
        self._current_analysis_worker.start()