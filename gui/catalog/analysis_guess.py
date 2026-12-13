import re
import threading
from tkinter import messagebox

import chess

from core.chess_engine import ChessEngine


GUESS_MOVE_LOSS_THRESHOLD = 0.5
GUESS_ANALYSIS_DEPTH = 15
GUESS_ANALYSIS_MULTIPV = 5

PIECE_NAMES = {
    chess.PAWN: "pawn",
    chess.KNIGHT: "knight",
    chess.BISHOP: "bishop",
    chess.ROOK: "rook",
    chess.QUEEN: "queen",
    chess.KING: "king",
}


def clean_guess_move(raw_move: str) -> str:
    move = re.sub(r"^\s*\d+\s*\.(?:\.\.)?\s*", "", str(raw_move or ""))
    return re.sub(r"[!?]+$", "", move.strip()).strip()


def parse_guess_move(board: chess.Board, raw_move: str) -> chess.Move:
    move_text = clean_guess_move(raw_move)
    if not move_text:
        raise ValueError("Enter a move in the Move 2 field.")
    return board.parse_san(move_text)


def parse_engine_eval(raw_eval) -> float | None:
    if raw_eval is None:
        return None
    if isinstance(raw_eval, (int, float)):
        return float(raw_eval)
    text = str(raw_eval).strip().upper()
    if not text:
        return None
    if text.startswith(("M", "#")) or "MATE" in text:
        negative = "-" in text
        digits = re.sub(r"[^0-9]", "", text)
        mate_in = int(digits) if digits else 1
        score = 100.0 - min(mate_in, 50) * 0.1
        return -score if negative else score
    try:
        return float(text.lstrip("+"))
    except ValueError:
        return None


class GuessHintCycle:
    def __init__(self):
        self.position_fen = None
        self.piece_types = []
        self.piece_index = 0
        self.misses_for_piece = 0

    def reset(self):
        self.position_fen = None
        self.piece_types = []
        self.piece_index = 0
        self.misses_for_piece = 0

    def next_hint(self, board, best_piece_type, candidate_piece_types):
        position_fen = board.fen()
        if self.position_fen != position_fen:
            self.reset()
            self.position_fen = position_fen

        for piece_type in [best_piece_type, *candidate_piece_types]:
            if piece_type not in self.piece_types:
                self.piece_types.append(piece_type)

        if self.misses_for_piece >= 2:
            if len(self.piece_types) > 1:
                self.piece_index = (self.piece_index + 1) % len(self.piece_types)
            self.misses_for_piece = 0

        piece_type = self.piece_types[self.piece_index]
        strike = self.misses_for_piece
        self.misses_for_piece += 1
        return piece_type, strike


def guess_feedback(
    board: chess.Board,
    guessed_move: chess.Move,
    best_move: chess.Move,
    best_eval_white: float,
    guess_eval_white: float,
    threshold: float = GUESS_MOVE_LOSS_THRESHOLD,
    hint_cycle: GuessHintCycle | None = None,
    candidate_piece_types=(),
) -> str:
    best_san = board.san(best_move)
    best_eval = best_eval_white if board.turn == chess.WHITE else -best_eval_white
    guess_eval = guess_eval_white if board.turn == chess.WHITE else -guess_eval_white
    move_loss = max(0.0, best_eval - guess_eval)

    if guessed_move == best_move:
        if hint_cycle is not None:
            hint_cycle.reset()
        return f"Correct! {best_san} is a top move."
    if move_loss <= threshold + 1e-9:
        if hint_cycle is not None:
            hint_cycle.reset()
        guessed_san = board.san(guessed_move)
        return f"Correct! {guessed_san} is a top move. {best_san} is also a top move."

    best_piece_type = board.piece_type_at(best_move.from_square)
    strike = 0
    if hint_cycle is not None:
        best_piece_type, strike = hint_cycle.next_hint(
            board,
            best_piece_type,
            candidate_piece_types,
        )
    best_piece_name = PIECE_NAMES.get(best_piece_type, "piece")
    guessed_piece_type = board.piece_type_at(guessed_move.from_square)
    piece_count = len(board.pieces(best_piece_type, board.turn))
    article = "the" if piece_count == 1 else "a"
    if strike > 0 or guessed_piece_type == best_piece_type:
        return f"Can {article} {best_piece_name} go to another square?"
    return f"Can {article} {best_piece_name} go to a square?"


class GuessAnalysisWorker(threading.Thread):
    def __init__(self, owner, board, guessed_move, generation):
        super().__init__(daemon=True)
        self.owner = owner
        self.board = board
        self.guessed_move = guessed_move
        self.generation = generation
        self.analysis_mode = getattr(owner, "active_engine_mode", None)
        self.cancel = False
        self.engine_client = None

    def _analyze(self, root_moves=None, multipv=1):
        result = {}
        self.engine_client.analyze_position(
            self.board,
            depths=(GUESS_ANALYSIS_DEPTH,),
            multipv=multipv,
            callback=lambda latest: result.update(latest),
            worker_ref=self,
            max_depth=GUESS_ANALYSIS_DEPTH,
            root_moves=root_moves,
        )
        if self.cancel:
            return None
        lines = result.get("lines") or []
        if not lines:
            return None
        max_depth = max(line.get("depth", 0) for line in lines)
        return sorted(
            (line for line in lines if line.get("depth", 0) == max_depth),
            key=lambda line: line.get("pv_index", 1),
        )

    def run(self):
        try:
            self.engine_client = ChessEngine()
            best_lines = self._analyze(multipv=GUESS_ANALYSIS_MULTIPV)
            if not best_lines or not best_lines[0].get("moves_san"):
                self._apply_result("The engine could not evaluate this position.")
                return

            best_line = best_lines[0]
            best_move = self.board.parse_san(best_line["moves_san"][0])
            best_eval = parse_engine_eval(best_line.get("eval"))
            if best_eval is None:
                self._apply_result("The engine could not evaluate this position.")
                return

            if self.guessed_move == best_move:
                guess_eval = best_eval
            else:
                guess_lines = self._analyze(root_moves=[self.guessed_move])
                if not guess_lines:
                    self._apply_result("The engine could not evaluate your move.")
                    return
                guess_eval = parse_engine_eval(guess_lines[0].get("eval"))
                if guess_eval is None:
                    self._apply_result("The engine could not evaluate your move.")
                    return

            best_side_eval = best_eval if self.board.turn == chess.WHITE else -best_eval
            candidate_piece_types = []
            for line in best_lines:
                if not line.get("moves_san"):
                    continue
                line_eval = parse_engine_eval(line.get("eval"))
                if line_eval is None:
                    continue
                line_side_eval = line_eval if self.board.turn == chess.WHITE else -line_eval
                if best_side_eval - line_side_eval > GUESS_MOVE_LOSS_THRESHOLD + 1e-9:
                    continue
                move = self.board.parse_san(line["moves_san"][0])
                piece_type = self.board.piece_type_at(move.from_square)
                if piece_type not in candidate_piece_types:
                    candidate_piece_types.append(piece_type)

            self._apply_result({
                "best_move": best_move,
                "best_eval": best_eval,
                "guess_eval": guess_eval,
                "candidate_piece_types": candidate_piece_types,
            })
        except Exception as error:
            if not self.cancel:
                self._apply_result(f"Guess analysis failed: {error}")
        finally:
            if self.engine_client is not None:
                try:
                    self.engine_client.stop_active_engine()
                except Exception:
                    pass

    def _apply_result(self, text):
        if self.cancel:
            return
        try:
            self.owner.after(0, lambda: self.owner._show_guess_result(self, text))
        except Exception:
            pass


class AnalysisGuessMixin:
    def _on_analysis_board_move(self, san):
        move_entry = getattr(self, "entry_search_move2", None)
        if move_entry is not None:
            move_entry.delete(0, "end")
            move_entry.insert(0, san)

        board = self._get_guess_board()
        board_widget = getattr(self, "board_widget", None)
        if board is not None and board_widget is not None:
            board_widget.set_board(board)

    def _get_guess_board(self):
        node = getattr(self, "board_node", None) or getattr(self, "current_node", None)
        if node is not None and hasattr(node, "board") and callable(node.board):
            return node.board()
        if isinstance(node, chess.Board):
            return node.copy()
        return None

    def run_guess(self):
        board = self._get_guess_board()
        if board is None:
            messagebox.showerror("Guess", "Select a game position before guessing.", parent=self)
            return

        if not any(board.legal_moves):
            messagebox.showerror("Guess", "There are no legal moves in this position.", parent=self)
            return

        move_entry = getattr(self, "entry_search_move2", None)
        raw_move = move_entry.get() if move_entry is not None else ""
        try:
            guessed_move = parse_guess_move(board, raw_move)
        except ValueError:
            messagebox.showerror(
                "Invalid move",
                "Enter a valid legal move in the Move 2 field (for example, Be3).",
                parent=self,
            )
            return

        self._cancel_guess_analysis()
        if getattr(self, "_engine_running", False) and hasattr(self, "stop_raw_engine_analysis"):
            self.stop_raw_engine_analysis()

        board_snapshot = board.copy()
        generation = self._guess_generation
        self.update_engine_display("Checking your move...\n")
        worker = GuessAnalysisWorker(self, board_snapshot, guessed_move, generation)
        self._guess_worker = worker
        worker.start()

    def _cancel_guess_analysis(self):
        self._guess_generation = getattr(self, "_guess_generation", 0) + 1
        worker = getattr(self, "_guess_worker", None)
        if worker is not None:
            worker.cancel = True
            if worker.engine_client is not None:
                try:
                    worker.engine_client.stop_active_engine()
                except Exception:
                    pass
        self._guess_worker = None

    def _show_guess_result(self, worker, text):
        if worker.cancel or worker.generation != getattr(self, "_guess_generation", None):
            return
        if worker.analysis_mode != getattr(self, "active_engine_mode", None):
            return
        if getattr(self, "_engine_running", False):
            return
        current_board = self._get_guess_board()
        if current_board is None or current_board.fen() != worker.board.fen():
            return
        if isinstance(text, dict):
            hint_cycle = getattr(self, "_guess_hint_cycle", None)
            if hint_cycle is None:
                hint_cycle = GuessHintCycle()
                self._guess_hint_cycle = hint_cycle
            text = guess_feedback(
                worker.board,
                worker.guessed_move,
                text["best_move"],
                text["best_eval"],
                text["guess_eval"],
                hint_cycle=hint_cycle,
                candidate_piece_types=text["candidate_piece_types"],
            )
        self.update_engine_display(f"{text}\n")
        if self._guess_worker is worker:
            self._guess_worker = None