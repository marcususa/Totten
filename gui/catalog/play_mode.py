import io
import random
import threading
from datetime import datetime
from pathlib import Path

import chess
import chess.engine
import chess.pgn

from core.chess_engine import ChessEngine
import gui.app_state as state
from gui.sidebar import set_status_message


PLAY_LEVELS = tuple(range(1, 21))
DEFAULT_PLAY_LEVEL = 10
PLAY_WILD_CARD_TARGETS = (2.5, 2.0, 1.5, 1.0)
PLAY_LOG_FILENAME = "play_game_log.txt"

PLAY_LEVEL_CATALOG_RATING_BANDS = (
    (1, 4, None, 1900),
    (5, 8, 1900, 2100),
    (9, 12, 2100, 2300),
    (13, 16, 2300, 2500),
    (17, 20, 2500, None),
)
PLAY_LEVEL_CATALOG_PROFILES = {
    level: (min_rating, max_rating)
    for first_level, last_level, min_rating, max_rating
    in PLAY_LEVEL_CATALOG_RATING_BANDS
    for level in range(first_level, last_level + 1)
}
PLAY_FOURTH_WILD_CARD_MOVE_WINDOWS = (
    (9, 12, 30, 39),
    (13, 16, 40, 49),
    (17, 20, 50, 59),
)

PLAY_LEVEL_ERROR_SCHEDULES = (
    (1.5, None, 0.9, None, 1.5, None, 0.6, None, 1.0, None, 0.3, None),
    (0.9, None, 0.9, None, 0.6, None, 1.0, None, 0.3, None),
    (0.9, None, 0.6, None, 1.0, None, 0.3, None),
    (0.6, None, 1.0, None, 0.3, None),
    (0.6, None, 0.6, None, 0.3, None),
)


def get_play_error_target(level, black_move_number, deviation_move_number):
    """Returns this level's scheduled loss target after catalog deviation."""
    try:
        level = int(level)
    except (TypeError, ValueError):
        level = DEFAULT_PLAY_LEVEL
    if level not in PLAY_LEVELS:
        level = DEFAULT_PLAY_LEVEL
    if deviation_move_number is None:
        return None
    move_offset = black_move_number - deviation_move_number
    if move_offset < 0:
        return None
    schedule_index = (level - 1) // 4
    schedule = PLAY_LEVEL_ERROR_SCHEDULES[schedule_index]
    return schedule[move_offset % len(schedule)]


def is_play_wild_card_due(
    level, black_move_number, deviation_move_number, wild_cards_played=0,
    good_moves_since_wild_card=0, fourth_wild_card_move=None,
):
    """Returns whether a wild card is due at this Black move."""
    try:
        level = int(level)
    except (TypeError, ValueError):
        level = DEFAULT_PLAY_LEVEL
    if level not in PLAY_LEVELS or deviation_move_number is None:
        return False
    if wild_cards_played == 0:
        first_move = 14 + ((level - 1) // 4)
        return black_move_number >= max(int(deviation_move_number), first_move)
    if wild_cards_played == 1:
        return good_moves_since_wild_card >= level
    if wild_cards_played == 2:
        return good_moves_since_wild_card >= level + 1
    if wild_cards_played == 3:
        if level <= 8:
            return good_moves_since_wild_card >= level + 2
        return (
            fourth_wild_card_move is not None
            and black_move_number >= fourth_wild_card_move
        )
    return False


def get_play_fourth_wild_card_move(level, rng=random):
    """Returns a per-game move threshold for the fourth wild card, when used."""
    try:
        level = int(level)
    except (TypeError, ValueError):
        level = DEFAULT_PLAY_LEVEL
    if level not in PLAY_LEVELS:
        level = DEFAULT_PLAY_LEVEL
    for first_level, last_level, first_move, last_move in (
        PLAY_FOURTH_WILD_CARD_MOVE_WINDOWS
    ):
        if first_level <= level <= last_level:
            return rng.choice(tuple(range(first_move, last_move + 1)))
    return None


def filter_play_catalog_games(games, level, fallback_to_all=True):
    """Filters by average player rating, optionally falling back to the available pool."""
    try:
        level = int(level)
    except (TypeError, ValueError):
        level = DEFAULT_PLAY_LEVEL
    if level not in PLAY_LEVELS:
        level = DEFAULT_PLAY_LEVEL

    min_rating, max_rating = PLAY_LEVEL_CATALOG_PROFILES[level]
    games = list(games or [])
    filtered = []
    for entry in games:
        game = _resolve_game(entry)
        headers = getattr(game, "headers", {}) if game is not None else {}
        ratings = []
        for key in ("WhiteElo", "BlackElo"):
            try:
                ratings.append(float(headers.get(key, "")))
            except (AttributeError, TypeError, ValueError):
                continue
        if not ratings:
            continue
        average_rating = sum(ratings) / len(ratings)
        if min_rating is not None and average_rating < min_rating:
            continue
        if max_rating is not None and average_rating >= max_rating:
            continue
        filtered.append(entry)
    return filtered or (games if fallback_to_all else [])


def advance_play_error_schedule(schedule_index, error_target, category):
    """Keeps an unavailable scheduled error pending until one is played."""
    if error_target is not None and category in (
        "best", "wild card mistake", "wild card material mistake"
    ):
        return schedule_index
    return schedule_index + 1


def _resolve_game(game):
    if isinstance(game, dict):
        for key in ("game_object", "game", "game_obj", "item"):
            if game.get(key) is not None:
                return _resolve_game(game[key])
        for key in ("pgn_text", "pgn"):
            if isinstance(game.get(key), str):
                return _resolve_game(game[key])
    if isinstance(game, str):
        try:
            return chess.pgn.read_game(io.StringIO(game))
        except (TypeError, ValueError):
            return None
    root = getattr(game, "root", None)
    if callable(root):
        try:
            return root()
        except (AttributeError, RuntimeError, TypeError, ValueError):
            return None
    return game


def find_catalog_reply(games, board, rng=random):
    """Returns a random catalog move matching the complete position history."""
    if board.turn != chess.BLACK:
        return None

    matches = _matching_catalog_continuations(games, board)
    matches_by_opening = {}
    for _, reply, game in matches:
        matches_by_opening.setdefault(_catalog_opening_key(game), []).append(reply)
    if not matches_by_opening:
        return None
    selected_opening = rng.choice([
        opening
        for opening, replies in matches_by_opening.items()
        for _ in replies
    ])
    return rng.choice(matches_by_opening[selected_opening])


def find_catalog_continuation(games, board, rng=random, excluded_replies=()):
    """Returns a matching catalog move and the game that supplied it."""
    if board.turn != chess.BLACK:
        return None, None

    excluded = {
        reply.uci() if isinstance(reply, chess.Move) else str(reply)
        for reply in excluded_replies
    }
    matches_by_opening = {}
    for eco, reply, game in _matching_catalog_continuations(games, board):
        if reply.uci() in excluded:
            continue
        matches_by_opening.setdefault(_catalog_opening_key(game), []).append((reply, game))
    if not matches_by_opening:
        return None, None
    selected_opening = rng.choice([
        opening
        for opening, continuations in matches_by_opening.items()
        for _ in continuations
    ])
    return rng.choice(matches_by_opening[selected_opening])


def find_catalog_game(games, board, rng=random):
    """Returns a random catalog game that continues the current position."""
    matches_by_opening = {}
    for _, _, game in _matching_catalog_continuations(games, board):
        matches_by_opening.setdefault(_catalog_opening_key(game), []).append(game)
    if not matches_by_opening:
        return None
    selected_opening = rng.choice([
        opening
        for opening, source_games in matches_by_opening.items()
        for _ in source_games
    ])
    return rng.choice(matches_by_opening[selected_opening])


def _catalog_opening_key(game):
    headers = getattr(game, "headers", {})
    opening = str(headers.get("Opening", "")).strip()
    if opening and opening.casefold() != "unknown":
        return opening.casefold()
    eco = str(headers.get("ECO", "")).strip()
    return eco or "unknown"


def _matching_catalog_continuations(games, board):
    if board.chess960 or board.root().fen() != chess.STARTING_FEN:
        return []

    history = list(board.move_stack)
    matches = []
    for entry in games or []:
        game = _resolve_game(entry)
        if game is None or not hasattr(game, "mainline_moves"):
            continue
        try:
            initial_board = game.board()
            if initial_board.chess960 or initial_board.fen() != chess.STARTING_FEN:
                continue
            moves = list(game.mainline_moves())
            if len(moves) <= len(history) or moves[:len(history)] != history:
                continue
            reply = moves[len(history)]
            if reply in board.legal_moves:
                eco = str(getattr(game, "headers", {}).get("ECO", ""))
                matches.append((eco, reply, game))
        except (AttributeError, TypeError, ValueError):
            continue
    return matches


PLAY_MATERIAL_VALUES = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
}


def _captured_piece_value(board, move):
    if board.is_en_passant(move):
        return PLAY_MATERIAL_VALUES[chess.PAWN]
    captured_piece = board.piece_at(move.to_square)
    if captured_piece is None:
        return 0
    return PLAY_MATERIAL_VALUES.get(captured_piece.piece_type, 0)


def _best_capture_exchange(board, target_square):
    best_gain = 0
    for move in list(board.legal_moves):
        if move.to_square != target_square or not board.is_capture(move):
            continue
        gain = _captured_piece_value(board, move)
        if move.promotion:
            gain += PLAY_MATERIAL_VALUES[move.promotion] - PLAY_MATERIAL_VALUES[chess.PAWN]
        board.push(move)
        gain -= _best_capture_exchange(board, target_square)
        board.pop()
        best_gain = max(best_gain, gain)
    return max(0, best_gain)


def _material_loss_after_move(board, move):
    position = board.copy()
    position.push(move)
    worst_loss = 0
    for reply in list(position.legal_moves):
        if not position.is_capture(reply):
            continue
        loss = _captured_piece_value(position, reply)
        if reply.promotion:
            loss += PLAY_MATERIAL_VALUES[reply.promotion] - PLAY_MATERIAL_VALUES[chess.PAWN]
        target_square = reply.to_square
        position.push(reply)
        loss -= _best_capture_exchange(position, target_square)
        position.pop()
        worst_loss = max(worst_loss, loss)
    return max(0, worst_loss)


def closest_play_wild_card_target(loss, remaining_targets):
    if not remaining_targets:
        return None
    return min(remaining_targets, key=lambda target: abs(float(loss) - target))


def choose_engine_reply(
    evaluations, error_target=None, rng=random, board=None, wild_card_targets=()
):
    """Selects a scheduled engine mistake, with a bounded material fallback."""
    valid = [(move, float(score)) for move, score in evaluations if move is not None]
    best_white_score = min((score for _, score in valid), default=None)
    best_moves = [
        (move, score) for move, score in valid
        if score - best_white_score <= 0.01
    ] if best_white_score is not None else []

    wild_card_candidates = []
    if wild_card_targets and best_white_score is not None:
        for move, score in valid:
            loss = score - best_white_score
            if 1.0 <= loss < 3.0:
                target = closest_play_wild_card_target(loss, wild_card_targets)
                wild_card_candidates.append(
                    (abs(loss - target), move, loss, "wild card mistake")
                )
        if not wild_card_candidates and board is not None and board.turn == chess.BLACK:
            for move in board.legal_moves:
                loss = _material_loss_after_move(board, move)
                if 1.0 <= loss < 3.0:
                    target = closest_play_wild_card_target(loss, wild_card_targets)
                    wild_card_candidates.append(
                        (abs(loss - target), move, loss, "wild card material mistake")
                    )
        if wild_card_candidates:
            closest_gap = min(gap for gap, _, _, _ in wild_card_candidates)
            candidates = [
                (move, loss, category)
                for gap, move, loss, category in wild_card_candidates
                if gap == closest_gap
            ]
            move, loss, category = rng.choice(candidates)
            return move, category, round(loss, 2)

    error_bands = {
        0.3: (0.0, 0.6, "inaccuracy"),
        0.6: (0.3, 0.9, "inaccuracy"),
        0.9: (0.6, 1.0, "inaccuracy"),
        1.0: (1.0, 1.5, "mistake"),
        1.5: (1.5, 2.5, "mistake"),
        2.5: (2.5, 3.0, "mistake"),
    }
    band = error_bands.get(error_target)
    if band is not None and best_white_score is not None:
        lower_bound, upper_bound, category = band
        losses = [
            (move, score, score - best_white_score)
            for move, score in valid
            if score - best_white_score > 0.01
        ]
        if error_target == 0.6:
            candidates = [
                (move, score) for move, score, loss in losses
                if lower_bound < loss < upper_bound
            ]
        else:
            candidates = [
                (move, score) for move, score, loss in losses
                if lower_bound <= loss < upper_bound
            ]
        if candidates:
            move, score = rng.choice(candidates)
            return move, category, round(score - best_white_score, 2)

        if error_target > 1.0:
            fallback_candidates = [
                (move, score, score - best_white_score)
                for move, score in valid
                if 1.0 <= score - best_white_score < lower_bound
            ]
            if fallback_candidates:
                largest_loss = max(loss for _, _, loss in fallback_candidates)
                moves = [
                    (move, loss) for move, _, loss in fallback_candidates
                    if loss == largest_loss
                ]
                move, loss = rng.choice(moves)
                return move, "mistake", round(loss, 2)

    if (
        error_target is not None
        and error_target >= 1.0
        and board is not None
        and board.turn == chess.BLACK
    ):
        material_candidates = []
        for move in board.legal_moves:
            loss = _material_loss_after_move(board, move)
            if 1.0 <= loss < 3.0:
                material_candidates.append((move, loss))
        if material_candidates:
            largest_loss = max(loss for _, loss in material_candidates)
            candidates = [
                (move, loss) for move, loss in material_candidates
                if loss == largest_loss
            ]
            move, loss = rng.choice(candidates)
            return move, "material mistake", float(loss)

    if best_moves:
        move, _ = rng.choice(best_moves)
        return move, "best", 0.0
    if board is not None:
        legal_moves = list(board.legal_moves)
        if legal_moves:
            return rng.choice(legal_moves), "best", 0.0
    return None, "best", 0.0


class PlayEngineWorker(threading.Thread):
    def __init__(
        self, owner, board, generation, error_target, wild_card_targets=(),
    ):
        super().__init__(daemon=True)
        self.owner = owner
        self.board = board.copy()
        self.generation = generation
        self.error_target = error_target
        self.wild_card_targets = tuple(wild_card_targets)
        self.cancel = False

    def run(self):
        try:
            client = ChessEngine()
            engine_path = client.engine_path
            if not engine_path or not engine_path.is_file():
                raise FileNotFoundError(f"Chess engine not found: {engine_path}")

            with chess.engine.SimpleEngine.popen_uci(str(engine_path)) as engine:
                try:
                    engine.configure({"Threads": 2, "Hash": 64})
                except Exception:
                    pass

                legal_moves = list(self.board.legal_moves)
                if not legal_moves or self.cancel:
                    return

                analysis_limit = chess.engine.Limit(depth=12, time=1.5)
                try:
                    infos = engine.analyse(
                        self.board,
                        analysis_limit,
                        multipv=len(legal_moves),
                    )
                    if isinstance(infos, dict):
                        infos = [infos]
                except (chess.engine.EngineError, chess.engine.EngineTerminatedError):
                    infos = engine.analyse(self.board, analysis_limit, multipv=1)
                    if isinstance(infos, dict):
                        infos = [infos]

                evaluations = []
                for info in infos:
                    pv = info.get("pv") or []
                    score = info.get("score")
                    if pv and score is not None and pv[0] in self.board.legal_moves:
                        value = score.pov(chess.WHITE).score(mate_score=100000)
                        if value is not None:
                            evaluations.append((pv[0], value / 100.0))

                if self.cancel:
                    return
                move, category, loss = choose_engine_reply(
                    evaluations,
                    error_target=self.error_target,
                    board=self.board,
                    wild_card_targets=self.wild_card_targets,
                )
                self._dispatch(move, category, loss, None)
        except Exception as error:
            self._dispatch(None, "best", 0.0, str(error))

    def _dispatch(self, move, category, loss, error):
        if self.cancel:
            return
        try:
            self.owner.after(
                0,
                lambda: self.owner._finish_play_engine_move(
                    self, move, category, loss, error
                ),
            )
        except Exception:
            pass


class PlayModeMixin:
    def _load_next_play_catalog_batch(self):
        root = Path(__file__).resolve().parents[2]
        catalog_path = getattr(self, "_play_catalog_path_override", None)
        if catalog_path is None:
            filename = Path(getattr(self, "filename", "personal_catalog.pgn"))
            if filename.is_absolute():
                catalog_path = filename
            else:
                working_path = Path.cwd() / filename
                catalog_path = working_path if working_path.exists() else root / filename
            if not Path(catalog_path).exists():
                catalog_path = root / "personal_catalog.pgn"
        catalog_path = Path(catalog_path)
        offset_path = Path(
            getattr(self, "_play_catalog_offset_path_override", root / "catalog_offset.txt")
        )
        if not catalog_path.exists():
            return []

        try:
            byte_offset = int(offset_path.read_text(encoding="utf-8").strip())
        except (OSError, ValueError):
            byte_offset = 0

        games = []
        try:
            with catalog_path.open("r", encoding="utf-8", errors="replace") as pgn_file:
                if byte_offset > 0:
                    try:
                        pgn_file.seek(byte_offset)
                    except (OSError, ValueError):
                        pgn_file.seek(0)
                        byte_offset = 0

                while len(games) < 100:
                    position = pgn_file.tell()
                    game = chess.pgn.read_game(pgn_file)
                    if game is None:
                        if position == 0:
                            break
                        pgn_file.seek(0)
                        byte_offset = 0
                        game = chess.pgn.read_game(pgn_file)
                        if game is None:
                            break
                    games.append(game)

                next_offset = pgn_file.tell()
            offset_path.write_text(str(next_offset), encoding="utf-8")
        except (OSError, ValueError) as error:
            print(f"[Play catalog] Could not load another catalog batch: {error}")
        return games

    def _find_play_catalog_continuation(self, board):
        is_opening_reply = len(board.move_stack) == 1
        used_replies = (
            getattr(self, "_play_recent_opening_replies", set())
            if is_opening_reply else set()
        )
        reply, source_game = find_catalog_continuation(
            self._play_games, board, excluded_replies=used_replies
        )
        if not is_opening_reply:
            return reply, source_game

        available_replies = {
            candidate.uci()
            for _, candidate, _ in _matching_catalog_continuations(self._play_games, board)
        }
        should_load_more = (
            (bool(used_replies) and reply is None)
            or (not used_replies and len(available_replies) <= 1)
        )
        if should_load_more:
            additional_games = self._load_next_play_catalog_batch()
            if hasattr(self, "_play_level"):
                additional_games = filter_play_catalog_games(
                    additional_games, self._play_level, fallback_to_all=False
                )
            if additional_games:
                self._play_games.extend(additional_games)
                reply, source_game = find_catalog_continuation(
                    self._play_games, board, excluded_replies=used_replies
                )

        if reply is None and used_replies:
            reply, source_game = find_catalog_continuation(self._play_games, board)
        return reply, source_game

    def _get_play_log_path(self):
        override = getattr(self, "_play_log_path_override", None)
        if override is not None:
            return Path(override)
        return Path(__file__).resolve().parents[2] / PLAY_LOG_FILENAME

    def _write_play_log(self, text):
        timestamp = datetime.now().isoformat(timespec="seconds")
        try:
            with self._get_play_log_path().open("a", encoding="utf-8") as log_file:
                for line in str(text).splitlines() or [""]:
                    log_file.write(f"[{timestamp}] {line}\n")
        except OSError as error:
            print(f"[Play log] Could not write game log: {error}")

    def _log_play_source_game(self, game, label="Catalog source"):
        game = _resolve_game(game)
        if game is None:
            self._write_play_log(f"{label}: unavailable")
            return
        headers = getattr(game, "headers", {})
        description = " | ".join(
            value for value in (
                f"ECO {headers.get('ECO')}" if headers.get("ECO") else "",
                headers.get("Opening", ""),
                headers.get("Variation", ""),
                f"{headers.get('White', 'Unknown')} - {headers.get('Black', 'Unknown')}",
            ) if value
        )
        self._write_play_log(f"{label}: {description}")
        try:
            exporter = chess.pgn.StringExporter(
                headers=True, variations=False, comments=False, columns=None
            )
            self._write_play_log("Source PGN:")
            self._write_play_log(game.accept(exporter))
        except Exception:
            pass

    def _begin_play_log(self):
        self._play_log_session = getattr(self, "_play_log_session", 0) + 1
        self._write_play_log(
            f"\n=== Play session {self._play_log_session} | Level {self._play_level} ==="
        )
        self._write_play_log("Moves (including engine decision details):")
        self._log_play_source_game(self._play_source_game)

    def start_play_mode(self, starting_board=None):
        if getattr(self, "_play_active", False):
            return

        custom_position = starting_board is not None
        if custom_position:
            starting_board = starting_board.copy(stack=False)
            if not starting_board.is_valid():
                set_status_message("The position is invalid and cannot be played.")
                return

        if not getattr(self, "game_list", None):
            if not custom_position:
                self.load_catalog_data()
        games = list(getattr(self, "game_list", None) or [])
        if not games:
            games = list(getattr(self, "_workspace_state", {}).get("active_games") or [])
        if not games and not custom_position:
            set_status_message("No loaded catalog games are available to play.")
            return

        if hasattr(self, "stop_current_analysis"):
            self.stop_current_analysis()
        if hasattr(self, "_cancel_guess_analysis"):
            self._cancel_guess_analysis()
        if getattr(self, "_engine_running", False) and hasattr(self, "stop_raw_engine_analysis"):
            self.stop_raw_engine_analysis()

        self._play_level = self._get_selected_play_level()
        self._play_games = filter_play_catalog_games(games, self._play_level)
        self._set_play_source_game_details(None)
        self._play_custom_position = custom_position
        self._play_source_game = (
            None if custom_position else find_catalog_game(self._play_games, chess.Board())
        )
        if self._play_source_game is not None:
            self._set_play_source_game_details(self._play_source_game)
        self._play_active = True
        self._play_human_color = starting_board.turn if custom_position else chess.WHITE
        if not hasattr(self, "_play_recent_opening_replies"):
            self._play_recent_opening_replies = set()
        self._play_deviation_move = None
        self._play_schedule_index = 0
        self._play_wild_card_targets = random.sample(
            PLAY_WILD_CARD_TARGETS, len(PLAY_WILD_CARD_TARGETS)
        )
        self._play_fourth_wild_card_move = get_play_fourth_wild_card_move(
            self._play_level
        )
        self._play_wild_cards_played = 0
        self._play_good_moves_since_wild_card = 0
        self._play_generation = getattr(self, "_play_generation", 0) + 1
        self._play_worker = None
        self._play_game = (
            chess.pgn.Game.from_board(starting_board)
            if custom_position else chess.pgn.Game()
        )
        self._play_turn_history = []
        self._play_game.headers["Event"] = "Totten Play"
        self._play_game.headers["White"] = "User" if self._play_human_color == chess.WHITE else "Totten"
        self._play_game.headers["Black"] = "User" if self._play_human_color == chess.BLACK else "Totten"
        self._play_node = self._play_game
        self.current_game = self._play_game
        self.root_game_node = self._play_game
        self.current_node = self._play_game
        self.board_node = self._play_game
        self.board_widget.human_color = self._play_human_color
        self.board_widget.on_move_made = self._on_play_user_move
        popout_board = getattr(self.board_widget, "popout_board", None)
        if popout_board is not None:
            popout_board.human_color = self._play_human_color
            popout_board.on_move_made = self._on_play_user_move
        self.board_widget.set_board(starting_board if custom_position else chess.Board())
        self._render_game_pgn_tree(self._play_game)
        self._begin_play_log()
        self._set_play_button_text("Stop")
        self._set_play_takeback_button_state()
        set_status_message("")

    def stop_play_mode(self):
        if not getattr(self, "_play_active", False):
            return
        self._play_active = False
        self._play_generation = getattr(self, "_play_generation", 0) + 1
        worker = getattr(self, "_play_worker", None)
        if worker is not None:
            worker.cancel = True
        self.board_widget.human_color = None
        self._play_human_color = None
        self.board_widget.on_move_made = self._on_analysis_board_move
        popout_board = getattr(self.board_widget, "popout_board", None)
        if popout_board is not None:
            popout_board.human_color = None
            popout_board.on_move_made = self._on_analysis_board_move
        self._set_play_button_text("Play")
        self._set_play_takeback_button_state()
        set_status_message("")

    def _toggle_play_mode(self):
        if getattr(self, "_play_active", False):
            self.stop_play_mode()
        else:
            self.start_play_mode()

    def _get_selected_play_level(self):
        try:
            sidebar = getattr(state, "left_frame", None)
            selected = int(sidebar.play_level_var.get().rsplit(" ", 1)[-1])
            return selected if selected in PLAY_LEVELS else DEFAULT_PLAY_LEVEL
        except (AttributeError, TypeError, ValueError):
            return DEFAULT_PLAY_LEVEL

    def _set_play_button_text(self, text):
        try:
            sidebar = getattr(state, "left_frame", None)
            button = getattr(sidebar, "btn_play", None)
            if button is not None and button.winfo_exists():
                button.configure(text=text)
        except Exception:
            pass

    def _can_takeback_play_turn(self):
        history = getattr(self, "_play_turn_history", ())
        if (
            not getattr(self, "_play_active", False)
            or not history
            or getattr(self, "board_node", None) is not getattr(self, "_play_node", None)
        ):
            return False
        turn = history[-1]
        user_node = turn.get("user_node")
        start_node = turn.get("start_node")
        return (
            self._play_node.board().turn == getattr(self, "_play_human_color", chess.WHITE)
            and self._play_node.parent is user_node
            and user_node is not None
            and user_node.parent is start_node
        )

    def _set_play_takeback_button_state(self):
        try:
            sidebar = getattr(state, "left_frame", None)
            button = getattr(sidebar, "btn_takeback", None)
            if button is not None and button.winfo_exists():
                button.configure(
                    state="normal" if self._can_takeback_play_turn() else "disabled"
                )
        except Exception:
            pass

    def _capture_play_turn_state(self):
        return {
            "deviation_move": getattr(self, "_play_deviation_move", None),
            "schedule_index": getattr(self, "_play_schedule_index", 0),
            "wild_card_targets": list(getattr(self, "_play_wild_card_targets", ())),
            "wild_cards_played": getattr(self, "_play_wild_cards_played", 0),
            "good_moves_since_wild_card": getattr(
                self, "_play_good_moves_since_wild_card", 0
            ),
            "recent_opening_replies": set(
                getattr(self, "_play_recent_opening_replies", set())
            ),
            "source_game": getattr(self, "_play_source_game", None),
        }

    def _takeback_play_turn(self):
        if not self._can_takeback_play_turn():
            return False

        turn = self._play_turn_history[-1]
        start_node = turn["start_node"]
        user_node = turn["user_node"]
        worker = getattr(self, "_play_worker", None)
        if worker is not None:
            worker.cancel = True
        self._play_generation = getattr(self, "_play_generation", 0) + 1
        self._play_worker = None

        start_node.remove_variation(user_node)
        self._play_turn_history.pop()
        self._play_node = start_node
        self.current_node = start_node
        self.board_node = start_node
        self.board_widget.set_board(start_node.board())
        self._play_deviation_move = turn["deviation_move"]
        self._play_schedule_index = turn["schedule_index"]
        self._play_wild_card_targets = list(turn["wild_card_targets"])
        self._play_wild_cards_played = turn["wild_cards_played"]
        self._play_good_moves_since_wild_card = turn["good_moves_since_wild_card"]
        self._play_recent_opening_replies = set(turn["recent_opening_replies"])
        self._play_source_game = turn["source_game"]
        self._set_play_source_game_details(self._play_source_game)
        self._render_game_pgn_tree(self._play_game)
        self._write_play_log("Takeback: removed the last player move and engine reply")
        self._set_play_takeback_button_state()
        set_status_message("")
        return True

    def _set_play_source_game_details(self, game):
        widget = getattr(self, "pgn_data_text", None)
        if not widget:
            return
        inner = getattr(widget, "_textbox", getattr(widget, "textbox", widget))
        try:
            inner.configure(state="normal")
            inner.delete("1.0", "end")
            source_game = _resolve_game(game)
            if source_game is not None:
                exporter = chess.pgn.StringExporter(
                    headers=True, variations=True, comments=True, columns=None
                )
                inner.insert("end", source_game.accept(exporter))
        except Exception:
            pass
        finally:
            try:
                inner.configure(state="disabled")
            except Exception:
                pass

    def _on_play_user_move(self, san):
        if not getattr(self, "_play_active", False):
            return
        if getattr(self, "board_node", None) is not getattr(self, "_play_node", None):
            try:
                self.board_widget.set_board(self.board_node.board())
            except Exception:
                pass
            set_status_message("Return to the latest move to continue playing.")
            return
        board = self.board_widget.board
        human_color = getattr(self, "_play_human_color", chess.WHITE)
        if board.turn == human_color or not board.move_stack:
            return

        move = board.peek()
        turn = self._capture_play_turn_state()
        turn["start_node"] = self._play_node
        if not self._append_play_move(move, log_note="User move"):
            return
        turn["user_node"] = self._play_node
        if not hasattr(self, "_play_turn_history"):
            self._play_turn_history = []
        self._play_turn_history.append(turn)
        self._set_play_takeback_button_state()
        if board.is_game_over():
            self._finish_play_game(board)
            return

        reply, source_game = (None, None)
        if not getattr(self, "_play_custom_position", False):
            reply, source_game = self._find_play_catalog_continuation(board)
        if reply is not None:
            source_changed = source_game is not self._play_source_game
            self._play_source_game = source_game
            self._set_play_source_game_details(source_game)
            if source_changed:
                self._log_play_source_game(source_game, "Catalog continuation source")
            if not self._append_play_move(reply, log_note="Catalog move"):
                return
            if len(board.move_stack) == 1:
                self._play_recent_opening_replies.add(reply.uci())
            self._finish_play_turn()
            return

        if self._play_deviation_move is None:
            self._play_deviation_move = board.fullmove_number
            self._play_schedule_index = 0
        error_target = get_play_error_target(
            self._play_level,
            self._play_deviation_move + self._play_schedule_index,
            self._play_deviation_move,
        )
        wild_card_due = is_play_wild_card_due(
            self._play_level,
            board.fullmove_number,
            self._play_deviation_move,
            self._play_wild_cards_played,
            self._play_good_moves_since_wild_card,
            getattr(self, "_play_fourth_wild_card_move", None),
        )
        wild_card_targets = self._play_wild_card_targets if wild_card_due else ()
        self._play_generation += 1
        worker = PlayEngineWorker(
            self,
            board,
            self._play_generation,
            error_target,
            wild_card_targets,
        )
        self._play_worker = worker
        set_status_message("")
        worker.start()

    def _append_play_move(self, move, log_note=""):
        board = self._play_node.board()
        if move not in board.legal_moves:
            return False
        was_at_live_position = getattr(self, "board_node", None) is self._play_node
        move_number = board.fullmove_number
        color = "White" if board.turn == chess.WHITE else "Black"
        san = board.san(move)
        notation = f"{move_number}. {san}" if color == "White" else f"{move_number}... {san}"
        detail = f" [{log_note}]" if log_note else ""
        self._write_play_log(f"{notation} ({color}){detail}")
        self._play_node = self._play_node.add_variation(move)
        if was_at_live_position:
            self.current_node = self._play_node
            self.board_node = self._play_node
            self.board_widget.set_board(self._play_node.board())
        self._render_game_pgn_tree(self._play_game)
        self._set_play_takeback_button_state()
        return True

    def _finish_play_engine_move(self, worker, move, category, loss, error):
        if (
            not getattr(self, "_play_active", False)
            or worker is not getattr(self, "_play_worker", None)
            or worker.generation != getattr(self, "_play_generation", None)
        ):
            return
        if error:
            self._write_play_log(f"Engine error: {error}")
            self.stop_play_mode()
            set_status_message(f"Play engine error: {error}")
            return
        if move is None or move not in self._play_node.board().legal_moves:
            self.stop_play_mode()
            set_status_message("The engine could not find a legal move; Play stopped.")
            return

        if category == "best":
            detail = "Good move"
            if worker.error_target is not None:
                detail += f"; scheduled target {worker.error_target:.1f} unavailable, still pending"
        elif category.startswith("wild card"):
            target = closest_play_wild_card_target(
                loss, self._play_wild_card_targets
            )
            target_text = f"{target:.1f}" if target is not None else "unavailable"
            unit = "material points" if "material" in category else "pawns"
            detail = (
                f"WILD CARD #{self._play_wild_cards_played + 1}; target {target_text}; "
                f"loss {loss:.2f} {unit}"
            )
        else:
            target_text = (
                f"; scheduled target {worker.error_target:.1f}"
                if worker.error_target is not None else ""
            )
            unit = "material points" if category == "material mistake" else "pawns"
            detail = f"{category.capitalize()} ({loss:.2f} {unit}{target_text})"

        if not self._append_play_move(move, log_note=detail):
            set_status_message("The engine move is no longer legal in this position.")
            return
        self._play_schedule_index = advance_play_error_schedule(
            self._play_schedule_index, worker.error_target, category
        )
        if category.startswith("wild card"):
            target = closest_play_wild_card_target(
                loss, self._play_wild_card_targets
            )
            if target is not None:
                self._play_wild_card_targets.remove(target)
                self._play_wild_cards_played += 1
                self._play_good_moves_since_wild_card = 0
        elif (
            self._play_wild_cards_played
            and self._play_wild_card_targets
            and category == "best"
        ):
            self._play_good_moves_since_wild_card += 1
        self._finish_play_turn()

    def _finish_play_turn(self):
        board = self._play_node.board()
        if board.is_game_over():
            self._finish_play_game(board)
            return
        if board.turn == getattr(self, "_play_human_color", chess.WHITE):
            set_status_message("")

    def _finish_play_game(self, board):
        self._play_game.headers["Result"] = board.result()
        self._render_game_pgn_tree(self._play_game)
        self._write_play_log(f"Game over: {board.result()}")
        set_status_message("")
        self.stop_play_mode()