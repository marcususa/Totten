import re
import tkinter as tk
from pathlib import Path
import chess
import customtkinter as ctk
from core.constants import THEME

# 1/3 larger than 272px -> 360px (45px per square)
COMPARE_BOARD_SIZE = 360
COMPARE_SQUARE_SIZE = COMPARE_BOARD_SIZE // 8
COMPARE_WINDOW_GEOMETRY = "1180x680"

PIECE_CODE_MAP = {
    (chess.WHITE, chess.PAWN): "wp",
    (chess.WHITE, chess.KNIGHT): "wn",
    (chess.WHITE, chess.BISHOP): "wb",
    (chess.WHITE, chess.ROOK): "wr",
    (chess.WHITE, chess.QUEEN): "wq",
    (chess.WHITE, chess.KING): "wk",
    (chess.BLACK, chess.PAWN): "bp",
    (chess.BLACK, chess.KNIGHT): "bn",
    (chess.BLACK, chess.BISHOP): "bb",
    (chess.BLACK, chess.ROOK): "br",
    (chess.BLACK, chess.QUEEN): "bq",
    (chess.BLACK, chess.KING): "bk",
}


def _theme_color(key: str, fallback_key: str | None = None) -> str:
    val = THEME.get(key)
    if val:
        return val
    if fallback_key:
        fb = THEME.get(fallback_key)
        if fb:
            return fb
    return THEME.get("text_primary", "#FFFFFF")


def _resolve_pieces_dir(owner) -> Path:
    root_dir = getattr(owner, "root_dir", None) or Path(__file__).resolve().parent.parent.parent
    return Path(root_dir) / "assets" / "pieces"


def _load_svg_piece_image(svg_path: Path, size_px: int):
    if not svg_path.exists():
        return None
    try:
        import cairosvg
        png_bytes = cairosvg.svg2png(url=str(svg_path), output_width=size_px, output_height=size_px)
        return tk.PhotoImage(data=png_bytes)
    except Exception:
        pass
    try:
        return tk.PhotoImage(file=str(svg_path))
    except Exception:
        return None


def _build_game_snapshot(game_obj, fallback_ply: int | None = None) -> dict | None:
    if game_obj is None:
        return None

    root = game_obj.root() if hasattr(game_obj, "root") and callable(game_obj.root) else game_obj
    headers = dict(getattr(root, "headers", {}) or {})

    boards = [root.board()]
    sans = []
    node = root
    while getattr(node, "variations", None):
        nxt = node.variation(0)
        mv = getattr(nxt, "move", None)
        if mv is None:
            break
        b = boards[-1].copy()
        sans.append(b.san(mv))
        b.push(mv)
        boards.append(b)
        node = nxt

    start_ply = 0
    if fallback_ply is not None:
        start_ply = max(0, min(fallback_ply, len(sans)))

    return {
        "white": headers.get("White", "Unknown"),
        "black": headers.get("Black", "Unknown"),
        "white_elo": headers.get("WhiteElo", ""),
        "black_elo": headers.get("BlackElo", ""),
        "result": headers.get("Result", ""),
        "eco": headers.get("ECO", ""),
        "opening": headers.get("Opening", ""),
        "variation": headers.get("Variation", ""),
        "boards": boards,
        "sans": sans,
        "start_ply": start_ply,
    }


def _format_condensed_group(eco_code: str, opening_name: str, var_name: str) -> str:
    parts = []
    eco_clean = (eco_code or "").strip()
    op_clean = (opening_name or "").strip()
    var_clean = (var_name or "").strip()

    if eco_clean:
        eco_prefix = eco_clean if eco_clean.upper().startswith("ECO ") else f"ECO {eco_clean}"
        parts.append(eco_prefix)
    if op_clean and op_clean.lower() != "unknown opening":
        parts.append(op_clean)
    if var_clean and var_clean.lower() != "main line":
        parts.append(var_clean)

    return ", ".join(parts) if parts else "Game"


def _extract_numeric_elo(raw_elo) -> int | None:
    if raw_elo is None or raw_elo == "":
        return None
    if isinstance(raw_elo, bool):
        return None
    if isinstance(raw_elo, (int, float)):
        val = int(raw_elo)
        return val if val > 0 else None
    m = re.search(r"\d+", str(raw_elo).strip())
    if not m:
        return None
    val = int(m.group(0))
    return val if val > 0 else None


def _matches_comparison_rating(headers: dict, max_rating: int | None) -> bool:
    if max_rating is None:
        return True
    h = headers or {}
    w_elo = _extract_numeric_elo(h.get("WhiteElo"))
    b_elo = _extract_numeric_elo(h.get("BlackElo"))
    known = [e for e in (w_elo, b_elo) if e is not None]
    if not known:
        return False
    return any(e < max_rating for e in known)


class _ComparisonBoardPane(ctk.CTkFrame):
    def __init__(self, master, pieces_dir: Path, board_size: int = COMPARE_BOARD_SIZE, **kwargs):
        super().__init__(
            master,
            fg_color=_theme_color("bg_panel"),
            corner_radius=8,
            border_width=1,
            border_color=_theme_color("border_ring", "bg_surface"),
            **kwargs,
        )
        self.pieces_dir = pieces_dir
        self.board_size = board_size
        self.sq_size = board_size // 8
        self.snapshot = None
        self.current_ply = 0
        self.flipped = False
        self._photo_cache = {}

        self._build_ui()

    def _get_piece_photo(self, color: bool, piece_type: int):
        code = PIECE_CODE_MAP.get((color, piece_type))
        if not code:
            return None
        key = (code, self.sq_size)
        if key not in self._photo_cache:
            svg_file = self.pieces_dir / f"{code}.svg"
            self._photo_cache[key] = _load_svg_piece_image(svg_file, self.sq_size)
        return self._photo_cache[key]

    def _build_ui(self):
        bg_surface = _theme_color("bg_surface")
        btn_initial = _theme_color("btn_initial")
        btn_hover = _theme_color("btn_hover")
        border_ring = _theme_color("border_ring", "bg_surface")
        text_primary = _theme_color("text_primary")
        text_secondary = _theme_color("text_secondary", "text_primary")

        self.sub_info_label = ctk.CTkLabel(
            self,
            text="",
            anchor="w",
            font=ctk.CTkFont(size=11),
            text_color=text_secondary,
        )
        self.sub_info_label.pack(fill="x", padx=8, pady=(8, 4))

        self.top_player_label = ctk.CTkLabel(
            self,
            text="",
            anchor="w",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=text_primary,
        )
        self.top_player_label.pack(fill="x", padx=8, pady=(0, 4))

        board_holder = ctk.CTkFrame(
            self,
            fg_color=bg_surface,
            corner_radius=4,
            border_width=1,
            border_color=border_ring,
        )
        board_holder.pack(padx=8, pady=2)

        self.canvas = tk.Canvas(
            board_holder,
            width=self.board_size,
            height=self.board_size,
            highlightthickness=0,
            bd=0,
            bg=bg_surface,
        )
        self.canvas.pack(padx=2, pady=2)

        self.bottom_player_label = ctk.CTkLabel(
            self,
            text="",
            anchor="w",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=text_primary,
        )
        self.bottom_player_label.pack(fill="x", padx=8, pady=(4, 4))

        self.moves_strip = ctk.CTkFrame(self, fg_color=bg_surface, corner_radius=6)
        self.moves_strip.pack(fill="x", padx=8, pady=(4, 6))

        controls = ctk.CTkFrame(self, fg_color="transparent")
        controls.pack(fill="x", padx=8, pady=(0, 8))

        ctk.CTkButton(
            controls,
            text="◀",
            width=42,
            height=28,
            corner_radius=6,
            fg_color=btn_initial,
            hover_color=btn_hover,
            text_color=text_primary,
            font=ctk.CTkFont(size=11, weight="bold"),
            command=self.step_back,
        ).pack(side="left", padx=(0, 6))

        ctk.CTkButton(
            controls,
            text="▶",
            width=42,
            height=28,
            corner_radius=6,
            fg_color=btn_initial,
            hover_color=btn_hover,
            text_color=text_primary,
            font=ctk.CTkFont(size=11, weight="bold"),
            command=self.step_forward,
        ).pack(side="left", padx=(0, 6))

        ctk.CTkButton(
            controls,
            text="Flip",
            width=54,
            height=28,
            corner_radius=6,
            fg_color=btn_initial,
            hover_color=btn_hover,
            text_color=text_primary,
            font=ctk.CTkFont(size=11),
            command=self.toggle_flip,
        ).pack(side="left")

        ctk.CTkButton(
            controls,
            text="Reset",
            width=68,
            height=28,
            corner_radius=6,
            fg_color=btn_initial,
            hover_color=btn_hover,
            text_color=text_primary,
            font=ctk.CTkFont(size=11, weight="bold"),
            command=self.reset_position,
        ).pack(side="right")

    def _is_analyzing_black_moves(self) -> bool:
        if self.flipped:
            return True
        if not self.snapshot:
            return False
        sans = self.snapshot.get("sans") or []
        if not sans:
            return False
        idx = max(0, min(self.current_ply, len(sans) - 1))
        return (idx % 2) == 1

    def _format_white_line(self) -> str:
        if not self.snapshot:
            return ""
        s = self.snapshot
        w_elo = f" ({s['white_elo']})" if s.get("white_elo") else ""
        return f"White: {s['white']}{w_elo}"

    def _format_black_line(self) -> str:
        if not self.snapshot:
            return ""
        s = self.snapshot
        b_elo = f" ({s['black_elo']})" if s.get("black_elo") else ""
        res = f"  [{s['result']}]" if s.get("result") else ""
        return f"Black: {s['black']}{b_elo}{res}"

    def _update_player_labels(self):
        if not self.snapshot:
            self.top_player_label.configure(text="")
            self.bottom_player_label.configure(text="")
            return

        white_text = self._format_white_line()
        black_text = self._format_black_line()

        # When analyzing white moves (White at bottom), Black sits above and White sits below.
        # When analyzing black moves (Black at bottom), reverse order so Black sits below and White sits above.
        if self._is_analyzing_black_moves():
            self.top_player_label.configure(text=white_text)
            self.bottom_player_label.configure(text=black_text)
        else:
            self.top_player_label.configure(text=black_text)
            self.bottom_player_label.configure(text=white_text)

    def set_snapshot(self, snapshot: dict | None, extra_tag: str = "", flip_to_black: bool | None = None):
        self.snapshot = snapshot
        self._extra_tag = extra_tag
        start_ply = snapshot.get("start_ply", 0) if snapshot else 0
        self.current_ply = start_ply
        if flip_to_black is not None:
            self.flipped = bool(flip_to_black)
        elif snapshot is not None:
            self.flipped = (start_ply % 2) == 1
        else:
            self.flipped = False
        self._refresh()

    def step_back(self):
        if self.snapshot and self.current_ply > 0:
            self.current_ply -= 1
            self._refresh()

    def step_forward(self):
        if self.snapshot and self.current_ply < len(self.snapshot["sans"]):
            self.current_ply += 1
            self._refresh()

    def toggle_flip(self):
        self.flipped = not self.flipped
        self._update_player_labels()
        self._draw_board()

    def reset_position(self):
        if self.snapshot:
            start_ply = self.snapshot.get("start_ply", 0)
            self.current_ply = start_ply
            self.flipped = (start_ply % 2) == 1
            self._refresh()

    def _refresh(self):
        if not self.snapshot:
            self.sub_info_label.configure(text="")
            self.top_player_label.configure(text="")
            self.bottom_player_label.configure(text="")
            self.canvas.delete("all")
            for w in self.moves_strip.winfo_children():
                w.destroy()
            return

        s = self.snapshot
        move_num = (self.current_ply // 2) + 1
        summary = _format_condensed_group(s.get("eco", ""), s.get("opening", ""), s.get("variation", ""))
        ply_text = f"Move {move_num}"
        if self._extra_tag:
            ply_text = f"{ply_text} {self._extra_tag}"
        self.sub_info_label.configure(text=f"{summary} • {ply_text}")

        self._update_player_labels()
        self._draw_board()
        self._draw_move_strip()

    def _draw_board(self):
        self.canvas.delete("all")
        if not self.snapshot:
            return

        boards = self.snapshot["boards"]
        ply = max(0, min(self.current_ply, len(boards) - 1))
        board = boards[ply]

        light_sq = _theme_color("light_square", "text_secondary")
        dark_sq = _theme_color("dark_square", "btn_initial")

        for r in range(8):
            for c in range(8):
                rank = r if self.flipped else (7 - r)
                file_idx = (7 - c) if self.flipped else c
                sq = chess.square(file_idx, rank)

                x0 = c * self.sq_size
                y0 = r * self.sq_size
                x1 = x0 + self.sq_size
                y1 = y0 + self.sq_size

                fill = light_sq if (rank + file_idx) % 2 == 1 else dark_sq
                self.canvas.create_rectangle(x0, y0, x1, y1, fill=fill, outline="")

                piece = board.piece_at(sq)
                if piece:
                    photo = self._get_piece_photo(piece.color, piece.piece_type)
                    if photo is not None:
                        self.canvas.create_image(
                            x0 + self.sq_size / 2,
                            y0 + self.sq_size / 2,
                            image=photo,
                        )

    def _draw_move_strip(self):
        for child in self.moves_strip.winfo_children():
            child.destroy()

        if not self.snapshot:
            return

        sans = self.snapshot["sans"]
        if not sans:
            return

        anchor = self.current_ply
        start = max(0, anchor - 2)
        end = min(len(sans), start + 6)
        start = max(0, end - 6)

        btn_initial = _theme_color("btn_initial")
        btn_hover = _theme_color("btn_hover")
        active_bg = _theme_color("active_tracker_bg", "btn_active")
        active_fg = _theme_color("active_tracker_fg", "text_primary")
        text_primary = _theme_color("text_primary")

        for idx in range(start, end):
            move_no = (idx // 2) + 1
            prefix = f"{move_no}." if idx % 2 == 0 else f"{move_no}..."
            label = f"{prefix}{sans[idx]}"
            is_next_move = (idx == self.current_ply)

            btn = ctk.CTkButton(
                self.moves_strip,
                text=label,
                width=52,
                height=24,
                corner_radius=4,
                fg_color=active_bg if is_next_move else btn_initial,
                hover_color=btn_hover,
                text_color=active_fg if is_next_move else text_primary,
                font=ctk.CTkFont(size=10, weight="bold" if is_next_move else "normal"),
                command=lambda target_ply=idx: self._jump_to_ply(target_ply),
            )
            btn.pack(side="left", padx=2, pady=4)

    def _jump_to_ply(self, ply: int):
        self.current_ply = ply
        self._refresh()


class ComparisonWindowController:
    """Manages the 3-column comparison window (List | Compared Game | Searched Game)."""

    def __init__(self, owner):
        self.owner = owner
        self.win = None
        self.scroll = None
        self.status_label = None
        self.match_pane = None
        self.searched_pane = None
        self.result_buttons = []
        self.flat_records = []
        self.selected_record = None
        self.last_status_text = ""

    def _get_active_rating_filter(self) -> int | None:
        getter = getattr(self.owner, "_get_rating_filter_value", None)
        if callable(getter):
            return getter()
        return None

    def _filter_grouped_records(self, grouped: dict, max_rating: int | None) -> dict:
        if max_rating is None or not grouped:
            return grouped
        filtered = {}
        for eco_code, openings_map in grouped.items():
            for opening_name, vars_map in openings_map.items():
                for var_name, games in vars_map.items():
                    kept = [
                        rec for rec in games
                        if _matches_comparison_rating(rec.get("headers"), max_rating)
                    ]
                    if kept:
                        filtered.setdefault(eco_code, {}).setdefault(opening_name, {})[var_name] = kept
        return filtered

    def ensure_window(self):
        if self.win is not None:
            try:
                if self.win.winfo_exists():
                    self.win.deiconify()
                    self.win.lift()
                    return self.win, self.scroll
            except Exception:
                pass

        win = ctk.CTkToplevel(self.owner)
        win.title("Move Search Results")
        win.geometry(COMPARE_WINDOW_GEOMETRY)
        win.configure(fg_color=_theme_color("bg_panel"))

        board_col_width = COMPARE_BOARD_SIZE + 18
        win.grid_rowconfigure(0, weight=1)
        win.grid_columnconfigure(0, weight=1, minsize=310)
        win.grid_columnconfigure(1, weight=0, minsize=board_col_width)
        win.grid_columnconfigure(2, weight=0, minsize=board_col_width)

        scroll = ctk.CTkScrollableFrame(
            win,
            fg_color=_theme_color("bg_surface"),
            corner_radius=8,
            border_width=1,
            border_color=_theme_color("border_ring", "bg_surface"),
        )
        scroll.grid(row=0, column=0, sticky="nsew", padx=(6, 4), pady=8)
        scroll.grid_columnconfigure(0, weight=1)

        pieces_dir = _resolve_pieces_dir(self.owner)
        match_pane = _ComparisonBoardPane(
            win,
            pieces_dir=pieces_dir,
            board_size=COMPARE_BOARD_SIZE,
            width=board_col_width,
        )
        match_pane.grid(row=0, column=1, sticky="nsew", padx=4, pady=8)
        match_pane.grid_propagate(False)

        searched_pane = _ComparisonBoardPane(
            win,
            pieces_dir=pieces_dir,
            board_size=COMPARE_BOARD_SIZE,
            width=board_col_width,
        )
        searched_pane.grid(row=0, column=2, sticky="nsew", padx=(4, 6), pady=8)
        searched_pane.grid_propagate(False)

        win.bind("<Up>", lambda _e: self.step_selection(-1))
        win.bind("<Down>", lambda _e: self.step_selection(1))

        self.win = win
        self.scroll = scroll
        self.match_pane = match_pane
        self.searched_pane = searched_pane
        return win, scroll

    def _clear_status_label(self):
        lbl = self.status_label
        self.status_label = None
        if lbl is not None:
            try:
                if lbl.winfo_exists():
                    lbl.destroy()
            except Exception:
                pass

    def set_status(self, status_text: str):
        self.last_status_text = (status_text or "").strip()
        if not self.last_status_text:
            self._clear_status_label()
            return

        lbl = self.status_label
        if lbl is not None:
            try:
                if lbl.winfo_exists():
                    lbl.configure(text=self.last_status_text)
                    return
            except Exception:
                pass

        if self.scroll is not None:
            try:
                if self.scroll.winfo_exists():
                    new_lbl = ctk.CTkLabel(
                        self.scroll,
                        text=self.last_status_text,
                        anchor="w",
                        font=ctk.CTkFont(size=11),
                        text_color=_theme_color("text_secondary", "text_primary"),
                    )
                    children = self.scroll.winfo_children()
                    if children:
                        new_lbl.pack(fill="x", padx=6, pady=(6, 4), before=children[0])
                    else:
                        new_lbl.pack(fill="x", padx=6, pady=(6, 4))
                    self.status_label = new_lbl
            except Exception:
                pass

    def select_record(self, record: dict):
        if not record:
            return
        self.selected_record = record

        for rec_id, btn in self.result_buttons:
            try:
                if btn.winfo_exists():
                    is_selected = (rec_id == id(record))
                    btn.configure(
                        fg_color=_theme_color("btn_active", "btn_hover") if is_selected else _theme_color("bg_panel")
                    )
            except Exception:
                pass

        if self.match_pane is None:
            return

        game_obj = self.owner._ensure_game_object(record)
        if game_obj is None:
            self.match_pane.set_snapshot(None)
            return

        matched_indices = record.get("matched_move2_indices") or []
        before_move2_ply = matched_indices[0] if matched_indices else 0
        snapshot = _build_game_snapshot(game_obj, fallback_ply=before_move2_ply)
        ev = record.get("move2_eval")
        ev_str = f"[{ev:+.2f}]" if isinstance(ev, (int, float)) else ""
        self.match_pane.set_snapshot(
            snapshot,
            extra_tag=ev_str,
            flip_to_black=((before_move2_ply % 2) == 1),
        )

    def step_selection(self, delta: int):
        if not self.flat_records:
            return
        try:
            idx = self.flat_records.index(self.selected_record)
        except ValueError:
            idx = -1
        next_idx = (idx + delta) % len(self.flat_records)
        self.select_record(self.flat_records[next_idx])

    def render(self, grouped: dict, status_text: str = "", searched_before_ply: int | None = None):
        self.last_status_text = (status_text or "").strip()
        max_rating = self._get_active_rating_filter()
        grouped = self._filter_grouped_records(grouped or {}, max_rating)

        btn_hover = _theme_color("btn_hover")
        text_primary = _theme_color("text_primary")

        _, results_scroll = self.ensure_window()
        if results_scroll is None:
            return

        if self.searched_pane is not None:
            active_game = getattr(self.owner, "current_game", None) or getattr(self.owner, "active_game", None)
            searched_ply = (
                searched_before_ply
                if searched_before_ply is not None
                else self.owner._get_searched_game_current_ply()
            )
            self.searched_pane.set_snapshot(
                _build_game_snapshot(active_game, fallback_ply=searched_ply),
                flip_to_black=((searched_ply % 2) == 1) if searched_ply is not None else None,
            )

        for widget in results_scroll.winfo_children():
            widget.destroy()

        self.result_buttons = []
        self.flat_records = []
        self.status_label = None

        if self.last_status_text:
            status_lbl = ctk.CTkLabel(
                results_scroll,
                text=self.last_status_text,
                anchor="w",
                font=ctk.CTkFont(size=11),
                text_color=_theme_color("text_secondary", "text_primary"),
            )
            status_lbl.pack(fill="x", padx=6, pady=(6, 4))
            self.status_label = status_lbl

        if not grouped:
            ctk.CTkLabel(
                results_scroll,
                text="No matching games found.",
                anchor="w",
                font=ctk.CTkFont(size=11),
                text_color=_theme_color("text_primary"),
            ).pack(fill="x", padx=6, pady=8)
            if self.match_pane is not None:
                self.match_pane.set_snapshot(None)
            return

        prev_selected = self.selected_record
        first_card = True

        for eco_code in sorted(grouped.keys()):
            openings_map = grouped[eco_code]
            for opening_name in sorted(openings_map.keys()):
                vars_map = openings_map[opening_name]
                for var_name in sorted(vars_map.keys()):
                    games = vars_map[var_name]

                    group_card = ctk.CTkFrame(
                        results_scroll,
                        fg_color=_theme_color("bg_panel"),
                        border_color=_theme_color("border_ring", "bg_surface"),
                        border_width=1,
                        corner_radius=6,
                    )
                    top_pad = (6 if not self.last_status_text and first_card else 4)
                    group_card.pack(fill="x", padx=4, pady=(top_pad, 8))
                    group_card.grid_columnconfigure(0, weight=1)
                    first_card = False

                    ctk.CTkLabel(
                        group_card,
                        text=_format_condensed_group(eco_code, opening_name, var_name),
                        anchor="w",
                        font=ctk.CTkFont(size=11, weight="bold"),
                        text_color=_theme_color("text_primary"),
                    ).grid(row=0, column=0, sticky="ew", padx=6, pady=(6, 4))

                    row_idx = 1
                    for rec in games:
                        self.flat_records.append(rec)
                        ev = rec.get("move2_eval")
                        ev_str = f" [{ev:+.2f}]" if isinstance(ev, (int, float)) else ""
                        w_elo = (rec.get("headers") or {}).get("WhiteElo", "")
                        b_elo = (rec.get("headers") or {}).get("BlackElo", "")
                        elo_tag = f" ({w_elo}/{b_elo})" if (w_elo or b_elo) else ""
                        is_selected = (prev_selected is rec)

                        btn = ctk.CTkButton(
                            group_card,
                            text=f"{rec['white']} vs {rec['black']}{elo_tag}{ev_str}",
                            anchor="w",
                            height=26,
                            corner_radius=5,
                            fg_color=_theme_color("btn_active", "btn_hover") if is_selected else _theme_color("bg_surface"),
                            hover_color=btn_hover,
                            text_color=text_primary,
                            font=ctk.CTkFont(size=11),
                            command=lambda r=rec: self.select_record(r),
                        )
                        pad_bottom = 8 if row_idx == len(games) else 3
                        btn.grid(row=row_idx, column=0, sticky="ew", padx=6, pady=(2, pad_bottom))
                        self.result_buttons.append((id(rec), btn))
                        row_idx += 1

        if self.flat_records:
            target_rec = prev_selected if prev_selected in self.flat_records else self.flat_records[0]
            self.select_record(target_rec)