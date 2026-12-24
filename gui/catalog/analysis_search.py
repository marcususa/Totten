import io
import json
import re
import threading
from pathlib import Path
import chess
import chess.pgn
from core.chess_engine import ChessEngine
from core.constants import THEME
from core.db_backend import USE_DUCKDB, connect_db, table_exists
from .analysis_comparison import ComparisonWindowController

# Opening to early middlegame scan cap (in plies / half-moves; 50 plies = 25 full moves)
MAX_SCAN_PLIES = 50
# Window around Move 2 (in plies / half-moves; 10 plies = +/- 5 moves)
MOVE_WINDOW_PLIES = 10
# Engine evaluation depth for ranking Move 2 occurrences
ENGINE_RANK_DEPTH = 15
# Default rating ceiling when entry_search_rating is present
DEFAULT_RATING_THRESHOLD = 1900


def _strip_move_prefix(move_str: str) -> str:
    s = (move_str or "").strip()
    s = re.sub(r"^\d+\s*\.\.\.", "", s)
    s = re.sub(r"^\d+\s*\.", "", s)
    return s.strip()


def _normalize_san(move_str: str) -> str:
    s = _strip_move_prefix(move_str)
    return s.rstrip("+!?#").lower()


def _clean_move_input(raw_val: str, placeholder: str) -> str:
    cleaned = _strip_move_prefix(raw_val)
    if not cleaned:
        return ""
    if placeholder and cleaned.lower() == placeholder.strip().lower():
        return ""
    return cleaned


def _parse_rating_threshold(raw_val) -> int | None:
    if raw_val is None or raw_val == "":
        return None
    if isinstance(raw_val, bool):
        return None
    if isinstance(raw_val, (int, float)):
        val = int(raw_val)
        return val if val > 0 else None
    s = str(raw_val).strip()
    if not s or s.lower() in {"rating", "elo", "any", "all"}:
        return None
    match = re.search(r"\d+", s)
    if not match:
        return None
    val = int(match.group(0))
    return val if val > 0 else None


def _parse_elo_value(raw_elo) -> int | None:
    if raw_elo is None or raw_elo == "":
        return None
    if isinstance(raw_elo, bool):
        return None
    if isinstance(raw_elo, (int, float)):
        val = int(raw_elo)
        return val if val > 0 else None
    s = str(raw_elo).strip()
    if not s or s in {"?", "-", "0"}:
        return None
    match = re.search(r"\d+", s)
    if not match:
        return None
    val = int(match.group(0))
    return val if val > 0 else None


def _matches_rating_filter(headers: dict, max_rating: int | None) -> bool:
    """
    Returns True if max_rating is None or at least one player has a known Elo below max_rating.
    If neither player has a valid numeric Elo, returns False when a rating filter is active.
    """
    if max_rating is None:
        return True
    h = headers or {}
    w_elo = _parse_elo_value(h.get("WhiteElo"))
    b_elo = _parse_elo_value(h.get("BlackElo"))
    known_elos = [e for e in (w_elo, b_elo) if e is not None]
    if not known_elos:
        return False
    return any(elo < max_rating for elo in known_elos)


def _tokenize_pgn_moves_fast(pgn_text: str, max_plies: int = MAX_SCAN_PLIES) -> list[str]:
    if not pgn_text:
        return []

    body = re.sub(r"^\[[^\]]*\]\s*", "", pgn_text, flags=re.MULTILINE)
    body = re.sub(r"\{[^}]*\}", " ", body)

    while "(" in body and ")" in body:
        updated = re.sub(r"\([^()]*\)", " ", body)
        if updated == body:
            break
        body = updated

    body = re.sub(r"\$\d+", " ", body)
    body = re.sub(r"\b(?:1-0|0-1|1/2-1/2|\*)\s*$", "", body.strip())

    moves: list[str] = []
    for tok in body.split():
        cleaned = _normalize_san(tok)
        if cleaned and cleaned not in {"1-0", "0-1", "1/2-1/2", "*"}:
            moves.append(cleaned)
        if len(moves) >= max_plies:
            break
    return moves


def _ply_matches_side(ply_idx: int, side: str | None) -> bool:
    # White moves sit at even plies (0, 2, 4, ...); Black moves sit at odd plies (1, 3, 5, ...).
    if side == "white":
        return (ply_idx % 2) == 0
    if side == "black":
        return (ply_idx % 2) == 1
    return True


def _matching_move2_indices(
    moves: list[str],
    move1: str,
    move2: str,
    window_plies: int = MOVE_WINDOW_PLIES,
    target_side: str | None = None,
) -> list[int]:
    """
    Matches Move 2 and Move 1 strictly on the same side (White = even ply, Black = odd ply),
    and strictly filtered to target_side ("white" or "black") when specified.
    """
    m1 = _normalize_san(move1)
    m2 = _normalize_san(move2)

    if not moves:
        return []

    if not m2:
        if not m1:
            return [idx for idx in range(len(moves)) if _ply_matches_side(idx, target_side)]
        return [
            idx for idx, m in enumerate(moves)
            if m == m1 and _ply_matches_side(idx, target_side)
        ]

    move2_positions = [
        idx for idx, m in enumerate(moves)
        if m == m2 and _ply_matches_side(idx, target_side)
    ]
    if not move2_positions:
        return []

    if not m1:
        return move2_positions

    move1_positions = [
        idx for idx, m in enumerate(moves)
        if m == m1 and _ply_matches_side(idx, target_side)
    ]
    if not move1_positions:
        return []

    valid_m2 = []
    for i2 in move2_positions:
        side = i2 % 2
        if any((i1 % 2) == side and abs(i1 - i2) <= window_plies for i1 in move1_positions):
            valid_m2.append(i2)
    return valid_m2


def _matches_move2_priority_window(
    moves: list[str],
    move1: str,
    move2: str,
    window_plies: int = MOVE_WINDOW_PLIES,
    target_side: str | None = None,
) -> bool:
    m1 = _normalize_san(move1)
    m2 = _normalize_san(move2)
    if not m1 and not m2:
        return any(_ply_matches_side(idx, target_side) for idx in range(len(moves)))
    return len(_matching_move2_indices(moves, move1, move2, window_plies, target_side=target_side)) > 0


def _parse_eval_to_float(raw_eval) -> float | None:
    if raw_eval is None:
        return None
    if isinstance(raw_eval, (int, float)):
        return float(raw_eval)
    s = str(raw_eval).strip().upper()
    if not s:
        return None
    if s.startswith("M") or s.startswith("#") or "MATE" in s:
        neg = "-" in s
        digits = re.sub(r"[^0-9]", "", s)
        mate_in = int(digits) if digits else 1
        val = 100.0 - min(mate_in, 50) * 0.1
        return -val if neg else val
    try:
        return float(s.lstrip("+"))
    except ValueError:
        return None


class AnalysisSearchMixin:
    """Mixin class for game loading into analysis and two-move search."""

    def _get_comparison_controller(self) -> ComparisonWindowController:
        ctrl = getattr(self, "_comparison_controller", None)
        if ctrl is None:
            ctrl = ComparisonWindowController(self)
            self._comparison_controller = ctrl
        return ctrl

    def _get_target_analysis_side(self) -> str:
        for attr in ("analysis_side", "search_side", "active_side"):
            val = getattr(self, attr, None)
            if isinstance(val, str) and val.strip().lower() in {"white", "black"}:
                return val.strip().lower()

        entry_side = getattr(self, "entry_search_side", None)
        if entry_side is not None and hasattr(entry_side, "get"):
            try:
                raw_side = str(entry_side.get() or "").strip().lower()
                if raw_side in {"white", "black"}:
                    return raw_side
            except Exception:
                pass

        # In chess move notation, ply 0 is White's 1st move (even), ply 1 is Black's 1st move (odd).
        ply = self._get_searched_game_current_ply()
        return "black" if (ply % 2) == 1 else "white"

    def _get_active_game_eco(self) -> str:
        active_game = getattr(self, "current_game", None) or getattr(self, "active_game", None)
        if active_game is None:
            return ""
        root = active_game.root() if hasattr(active_game, "root") and callable(active_game.root) else active_game
        headers = getattr(root, "headers", {}) or {}
        return str(headers.get("ECO", "")).strip()

    def _get_rating_filter_value(self) -> int | None:
        entry = getattr(self, "entry_search_rating", None)
        if entry is None:
            return None
        try:
            raw = entry.get()
        except Exception:
            return None
        parsed = _parse_rating_threshold(raw)
        if parsed is not None:
            return parsed
        cleaned = (raw or "").strip()
        if not cleaned:
            return DEFAULT_RATING_THRESHOLD
        return None

    def _get_searched_game_current_ply(self) -> int:
        node = getattr(self, "board_node", None) or getattr(self, "current_node", None)
        ply = 0
        while node is not None and getattr(node, "parent", None) is not None:
            ply += 1
            node = node.parent
        return ply

    def get_active_tracker_move_notation(self) -> str:
        node = getattr(self, "board_node", None) or getattr(self, "current_node", None)
        if node is None:
            return ""

        variations = getattr(node, "variations", None)
        if not variations:
            return ""

        try:
            next_node = node.variation(0)
        except Exception:
            next_node = variations[0] if len(variations) > 0 else None

        if next_node is None or getattr(next_node, "move", None) is None:
            return ""

        if hasattr(node, "board"):
            try:
                return _strip_move_prefix(node.board().san(next_node.move))
            except Exception:
                pass

        if hasattr(next_node, "san"):
            try:
                san_val = next_node.san()
                if san_val:
                    return _strip_move_prefix(str(san_val))
            except Exception:
                pass

        try:
            return next_node.move.uci()
        except Exception:
            return ""

    def sync_move1_from_tracker(self, force: bool = False):
        entry = getattr(self, "entry_search_move1", None)
        if entry is None:
            return
        try:
            if not entry.winfo_exists():
                return
        except Exception:
            return

        node = getattr(self, "board_node", None) or getattr(self, "current_node", None)
        at_start = node is None or getattr(node, "parent", None) is None

        san_only = "" if at_start else self.get_active_tracker_move_notation()
        target_text = "Move 1" if at_start else san_only

        placeholder_color = entry.cget("placeholder_text_color")
        normal_color = THEME.get("text_primary")

        current_val = entry.get().strip()
        last_auto = getattr(self, "_last_auto_move1", "")
        user_edited = getattr(self, "_move1_user_edited", False)

        if user_edited and current_val:
            entry.configure(text_color=normal_color)
            return

        if force or not user_edited or not current_val or current_val == last_auto:
            entry.delete(0, "end")
            if target_text:
                entry.insert(0, target_text)
            entry.configure(
                text_color=placeholder_color if target_text == "Move 1" else normal_color
            )
            self._last_auto_move1 = target_text
            self._move1_user_edited = False

    def _safe_load_game(self, game_node, category_source=None):
        if category_source and category_source != "catalog":
            return

        if isinstance(game_node, int):
            import gui.app_state as state
            active_games = state.catalog_state.get("active_games", [])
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

        import gui.app_state as state
        if hasattr(state, "catalog_state") and isinstance(state.catalog_state, dict):
            state.record_active_selection(state.catalog_state, game_node)

        if hasattr(self, "_update_active_boards") and hasattr(self.current_node, "board"):
            self.current_board = self.current_node.board()
            self._update_active_boards(self.current_board)

        self._render_game_pgn_tree(game_node)
        self.sync_move1_from_tracker(force=True)

    def _resolve_catalog_db_path(self):
        db_path = getattr(self, "db_path", None)
        if db_path:
            return Path(db_path)
        root_dir = getattr(self, "root_dir", None) or Path(__file__).resolve().parent.parent.parent
        return Path(root_dir) / ("catalog.duckdb" if USE_DUCKDB else "catalog.sqlite")

    def _resolve_pgn_file_path(self):
        fname = getattr(self, "filename", None) or "personal_catalog.pgn"
        p = Path(fname)
        if p.exists():
            return p
        root_dir = getattr(self, "root_dir", None) or Path(__file__).resolve().parent.parent.parent
        candidate = Path(root_dir) / p.name
        return candidate if candidate.exists() else None

    def _split_pgn_blocks(self, raw_pgn: str):
        if not raw_pgn:
            return []
        blocks = []
        current_lines = []
        seen_moves_in_block = False

        for line in raw_pgn.splitlines():
            stripped = line.strip()
            if stripped.startswith("[Event ") and seen_moves_in_block and current_lines:
                blocks.append("\n".join(current_lines))
                current_lines = [line]
                seen_moves_in_block = False
            else:
                current_lines.append(line)
            if stripped and not stripped.startswith("["):
                seen_moves_in_block = True

        if current_lines:
            blocks.append("\n".join(current_lines))
        return blocks

    def _parse_header_tags_fast(self, pgn_block: str) -> dict:
        headers = {}
        for line in pgn_block.splitlines():
            s = line.strip()
            if not s.startswith("["):
                if headers:
                    break
                continue
            m = re.match(r'^\[([A-Za-z0-9_]+)\s+"(.*)"\]$', s)
            if m:
                headers[m.group(1)] = m.group(2)
        return headers

    def _collect_candidate_games(self):
        candidates = []
        seen_signatures = set()

        def _add_candidate(eco, opening, variation, white, black, game_index, headers, pgn_text, game_obj, moves):
            merged_headers = dict(headers or {})
            if white and not merged_headers.get("White"):
                merged_headers["White"] = white
            if black and not merged_headers.get("Black"):
                merged_headers["Black"] = black

            eco_val = (eco or merged_headers.get("ECO") or "A00").strip() or "A00"
            opening_val = (opening or merged_headers.get("Opening") or "Unknown Opening").strip() or "Unknown Opening"
            variation_val = (variation or merged_headers.get("Variation") or "Main Line").strip() or "Main Line"
            white_val = white or merged_headers.get("White", "Unknown")
            black_val = black or merged_headers.get("Black", "Unknown")
            sig = (eco_val, opening_val, variation_val, white_val, black_val, tuple(moves))
            if sig in seen_signatures:
                return
            seen_signatures.add(sig)
            candidates.append({
                "eco": eco_val,
                "opening": opening_val,
                "variation": variation_val,
                "white": white_val,
                "black": black_val,
                "game_index": game_index,
                "headers": merged_headers,
                "pgn_text": pgn_text or "",
                "game_object": game_obj,
                "moves": moves,
            })

        db_path = self._resolve_catalog_db_path()
        if db_path.exists():
            try:
                con = connect_db(db_path, read_only=True)
                if table_exists(con, "catalog_headers"):
                    rows = con.execute(
                        "SELECT eco, opening, variation, white, black, game_index, headers_json, pgn_text FROM catalog_headers"
                    ).fetchall()
                    for eco, opening, variation, white, black, game_index, headers_json, pgn_text in rows:
                        if not pgn_text:
                            continue
                        moves = _tokenize_pgn_moves_fast(pgn_text)
                        if not moves:
                            continue
                        try:
                            headers = json.loads(headers_json) if headers_json else {}
                        except Exception:
                            headers = {}
                        _add_candidate(eco, opening, variation, white, black, game_index, headers, pgn_text, None, moves)
                con.close()
            except Exception as e:
                print(f"[TWO-MOVE SEARCH DB ERROR] {e}")

        in_memory_games = []
        for g in (getattr(self, "game_list", None) or []):
            in_memory_games.append(g)
        try:
            import gui.app_state as state
            if hasattr(state, "catalog_state") and isinstance(state.catalog_state, dict):
                for g in (state.catalog_state.get("active_games") or []):
                    in_memory_games.append(g)
                for g in (getattr(state, "all_games", None) or []):
                    in_memory_games.append(g)
        except Exception:
            pass

        for idx, g in enumerate(in_memory_games, start=1):
            if g is None or not hasattr(g, "headers"):
                continue
            pgn_str = str(g)
            moves = _tokenize_pgn_moves_fast(pgn_str)
            if not moves:
                continue
            h = dict(g.headers)
            _add_candidate(
                h.get("ECO"),
                h.get("Opening"),
                h.get("Variation"),
                h.get("White"),
                h.get("Black"),
                idx,
                h,
                pgn_str,
                g,
                moves,
            )

        pgn_path = self._resolve_pgn_file_path()
        if pgn_path and pgn_path.exists():
            try:
                raw_text = pgn_path.read_text(encoding="utf-8", errors="replace")
                for idx, block in enumerate(self._split_pgn_blocks(raw_text), start=1):
                    moves = _tokenize_pgn_moves_fast(block)
                    if not moves:
                        continue
                    h = self._parse_header_tags_fast(block)
                    _add_candidate(
                        h.get("ECO"),
                        h.get("Opening"),
                        h.get("Variation"),
                        h.get("White"),
                        h.get("Black"),
                        idx,
                        h,
                        block,
                        None,
                        moves,
                    )
            except Exception as e:
                print(f"[TWO-MOVE SEARCH PGN ERROR] {e}")

        return candidates

    def _ensure_game_object(self, record: dict):
        game_obj = record.get("game_object")
        if game_obj is not None:
            return game_obj
        pgn_text = record.get("pgn_text")
        if not pgn_text:
            return None
        try:
            game_obj = chess.pgn.read_game(io.StringIO(pgn_text))
            record["game_object"] = game_obj
            return game_obj
        except Exception as e:
            print(f"[TWO-MOVE SEARCH PARSE ERROR] {e}")
            return None

    def _show_two_move_search_matches(self, grouped: dict):
        populate_tree = getattr(self, "populate_catalog_tree", None)
        if not callable(populate_tree):
            return

        matched_games = []
        seen_games = set()
        for openings_map in (grouped or {}).values():
            for variations_map in openings_map.values():
                for records in variations_map.values():
                    for record in records:
                        game = self._ensure_game_object(record)
                        if game is not None and id(game) not in seen_games:
                            seen_games.add(id(game))
                            matched_games.append(game)

        populate_tree(matched_games, load_game=False)

    def _eval_position_at_depth(self, engine: ChessEngine, board: chess.Board, depth: int, cache: dict) -> float | None:
        fen_key = (board.fen(), depth)
        if fen_key in cache:
            return cache[fen_key]

        result_holder = {}

        def on_eval(res):
            result_holder["latest"] = res

        engine.analyze_position(
            board.copy(),
            depths=(depth,),
            multipv=1,
            callback=on_eval,
            max_depth=depth,
        )

        res = result_holder.get("latest") or {}
        raw_val = res.get("eval")
        if raw_val is None and res.get("lines"):
            raw_val = res["lines"][0].get("eval")

        score = _parse_eval_to_float(raw_val)
        if score is not None:
            if board.turn == chess.BLACK:
                score = -score
            cache[fen_key] = score
            return score
        return None

    def _score_record_move2_at_depth(
        self,
        engine: ChessEngine,
        record: dict,
        move2_target: str,
        target_indices: list[int],
        depth: int,
        cache: dict,
        target_side: str | None = None,
    ) -> float | None:
        game_obj = self._ensure_game_object(record)
        if game_obj is None:
            return None

        side = target_side or record.get("analysis_side")
        m2_norm = _normalize_san(move2_target)
        target_set = {idx for idx in target_indices if _ply_matches_side(idx, side)}
        best_score = None

        board = game_obj.board()
        ply_idx = 0
        node = game_obj

        while node.variations and ply_idx <= MAX_SCAN_PLIES:
            node = node.variation(0)
            mv = node.move
            if mv is None:
                break

            san_norm = _normalize_san(board.san(mv))

            if _ply_matches_side(ply_idx, side) and (not m2_norm or san_norm == m2_norm) and (not target_set or ply_idx in target_set):
                score = self._eval_position_at_depth(engine, board, depth, cache)
                if score is not None:
                    if best_score is None or score > best_score:
                        best_score = score

            board.push(mv)
            ply_idx += 1

        return best_score

    def _sort_grouped_by_eval(self, grouped: dict) -> dict:
        sorted_grouped = {}
        for eco_code, openings_map in grouped.items():
            sorted_openings = {}
            for opening_name in sorted(openings_map.keys()):
                vars_map = openings_map[opening_name]
                sorted_vars = {}
                for var_name in sorted(vars_map.keys()):
                    games = list(vars_map[var_name])
                    games.sort(
                        key=lambda r: (
                            r.get("move2_eval") is not None,
                            r.get("move2_eval") if r.get("move2_eval") is not None else float("-inf"),
                        ),
                        reverse=True,
                    )
                    sorted_vars[var_name] = games
                sorted_openings[opening_name] = sorted_vars
            sorted_grouped[eco_code] = sorted_openings
        return sorted_grouped

    def _query_two_move_search_games(
        self,
        move1: str,
        move2: str,
        max_rating: int | None = None,
        target_side: str | None = None,
    ):
        side = target_side or self._get_target_analysis_side()
        grouped = {}
        active_eco = self._get_active_game_eco().casefold()
        candidates = self._collect_candidate_games()
        candidates.sort(
            key=lambda cand: not (
                active_eco and (cand.get("eco") or "").strip().casefold() == active_eco
            )
        )
        for cand in candidates:
            if not _matches_rating_filter(cand.get("headers"), max_rating):
                continue
            matched_indices = _matching_move2_indices(
                cand["moves"],
                move1,
                move2,
                target_side=side,
            )
            if not matched_indices or not _matches_move2_priority_window(
                cand["moves"],
                move1,
                move2,
                target_side=side,
            ):
                continue

            record = {
                "eco": cand["eco"],
                "opening": cand["opening"],
                "variation": cand["variation"],
                "white": cand["white"],
                "black": cand["black"],
                "game_index": cand["game_index"],
                "headers": cand["headers"],
                "pgn_text": cand["pgn_text"],
                "game_object": cand["game_object"],
                "matched_move2_indices": matched_indices,
                "analysis_side": side,
                "move2_eval": None,
            }
            grouped.setdefault(cand["eco"], {}).setdefault(cand["opening"], {}).setdefault(cand["variation"], []).append(record)

        return grouped

    def _start_depth_ranking_worker(
        self,
        move1: str,
        move2: str,
        grouped: dict,
        depth: int = ENGINE_RANK_DEPTH,
        target_side: str | None = None,
    ):
        self._rank_search_gen = getattr(self, "_rank_search_gen", 0) + 1
        gen_token = self._rank_search_gen
        side = target_side or self._get_target_analysis_side()

        all_records = [
            rec
            for openings_map in grouped.values()
            for vars_map in openings_map.values()
            for games in vars_map.values()
            for rec in games
        ]
        if not all_records or not _normalize_san(move2):
            self.after(0, lambda g=gen_token: self._apply_final_ranked_order(g, grouped, "", target_side=side))
            return

        def worker_fn():
            cache = getattr(self, "_search_eval_cache", None)
            if cache is None:
                cache = {}
                self._search_eval_cache = cache

            engine = None
            try:
                engine = ChessEngine()
                for idx, rec in enumerate(all_records, start=1):
                    if getattr(self, "_rank_search_gen", gen_token) != gen_token:
                        return
                    rec_side = rec.get("analysis_side") or side
                    score = self._score_record_move2_at_depth(
                        engine=engine,
                        record=rec,
                        move2_target=move2,
                        target_indices=rec.get("matched_move2_indices") or [],
                        depth=depth,
                        cache=cache,
                        target_side=rec_side,
                    )
                    rec["move2_eval"] = score

                    if idx % 10 == 0:
                        status_txt = f"Depth {depth}: {idx}/{len(all_records)}"
                        self.after(0, lambda g=gen_token, st=status_txt: self._apply_status_only(g, st))

                if getattr(self, "_rank_search_gen", gen_token) == gen_token:
                    sorted_grouped = self._sort_grouped_by_eval(grouped)
                    self.after(
                        0,
                        lambda g=gen_token, sg=sorted_grouped: self._apply_final_ranked_order(g, sg, "", target_side=side),
                    )
            except Exception as e:
                print(f"[TWO-MOVE ENGINE RANK ERROR] {e}")
            finally:
                if engine is not None and hasattr(engine, "stop_active_engine"):
                    try:
                        engine.stop_active_engine()
                    except Exception:
                        pass

        threading.Thread(target=worker_fn, daemon=True).start()

    def _apply_status_only(self, gen_token: int, status_text: str):
        if getattr(self, "_rank_search_gen", gen_token) != gen_token:
            return
        ctrl = self._get_comparison_controller()
        ctrl.set_status(status_text)

    def _apply_final_ranked_order(self, gen_token: int, sorted_grouped: dict, status_text: str, target_side: str | None = None):
        if getattr(self, "_rank_search_gen", gen_token) != gen_token:
            return
        ctrl = self._get_comparison_controller()
        if ctrl.win is None:
            return
        try:
            if not ctrl.win.winfo_exists():
                return
        except Exception:
            return
        searched_ply = self._get_searched_game_current_ply()
        ctrl.render(sorted_grouped, status_text=status_text, searched_before_ply=searched_ply)

    def run_two_move_search(self):
        raw_m1 = self.entry_search_move1.get() if hasattr(self, "entry_search_move1") else ""
        raw_m2 = self.entry_search_move2.get() if hasattr(self, "entry_search_move2") else ""
        move1 = _clean_move_input(raw_m1, "Move 1")
        move2 = _clean_move_input(raw_m2, "Move 2")
        max_rating = self._get_rating_filter_value()
        target_side = self._get_target_analysis_side()

        ctrl = self._get_comparison_controller()
        ctrl.selected_record = None
        grouped = self._query_two_move_search_games(
            move1,
            move2,
            max_rating=max_rating,
            target_side=target_side,
        )
        self._show_two_move_search_matches(grouped)
        total_games = sum(
            len(games)
            for openings_map in grouped.values()
            for vars_map in openings_map.values()
            for games in vars_map.values()
        )
        initial_status = f"Depth {ENGINE_RANK_DEPTH} (0/{total_games})" if _normalize_san(move2) and total_games else ""
        searched_ply = self._get_searched_game_current_ply()
        ctrl.render(grouped, status_text=initial_status, searched_before_ply=searched_ply)
        self._start_depth_ranking_worker(move1, move2, grouped, depth=ENGINE_RANK_DEPTH, target_side=target_side)