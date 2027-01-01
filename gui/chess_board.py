import io
import json
import tkinter as tk
from pathlib import Path
from PIL import Image, ImageTk, ImageDraw
import customtkinter as ctk
import chess
from core.constants import THEME
import gui.app_state as state

PIECE_PATH = "assets/pieces/"

BOARD_SPACING = {
    "outer_padx": 0,
    "outer_pady": 0,
    "canvas_padx": (2, 0),
    "canvas_pady": 0,
    "control_gap_main": 6,
    "control_gap_popout": 4,
    "popout_top_pad": 5,
}

ROOT_DIR = Path(__file__).resolve().parent
while ROOT_DIR != ROOT_DIR.parent:
    if (ROOT_DIR / "main.py").exists() or (ROOT_DIR / "core").exists():
        break
    ROOT_DIR = ROOT_DIR.parent


def load_piece_image(filename, size=64):
    """Loads SVG piece using cairosvg and converts to PIL Image for canvas rendering."""
    import cairosvg
    try:
        png_data = cairosvg.svg2png(
            url=str(ROOT_DIR / PIECE_PATH / filename),
            output_width=max(15, size),
            output_height=max(15, size)
        )
        with Image.open(io.BytesIO(png_data)) as image:
            return image.convert("RGBA")
    except Exception as e:
        print(f"Error loading piece image {filename}: {e}")
        return None


def _load_persisted_square_tiles() -> tuple[Path | None, Path | None]:
    """Resolve active dark and light square tile image paths from user_defaults.json priority."""
    dark_name: str | None = None
    light_name: str | None = None

    try:
        from gui.theme_defaults import resolve_user_default_assets
        from gui.theme_data import load_user_data

        user_data = load_user_data()
        hue = user_data.get("last_active_hue") or "Yellow"
        tier = user_data.get("last_active_tier") or "Dark"
        assets = resolve_user_default_assets(hue, tier)

        if assets.get("dark_square_image"):
            dark_name = Path(assets["dark_square_image"]).name
        if assets.get("light_square_image"):
            light_name = Path(assets["light_square_image"]).name
    except Exception:
        for candidate_json in (ROOT_DIR / "user_data.json", ROOT_DIR / "data" / "user_data.json"):
            if candidate_json.exists():
                try:
                    data = json.loads(candidate_json.read_text(encoding="utf-8"))
                    t_state = data.get("square_tile_state", {})
                    if isinstance(t_state, dict):
                        dark_name = t_state.get("active_dark_tile")
                        light_name = t_state.get("active_light_tile")
                    break
                except Exception:
                    pass

    tiles_dir = ROOT_DIR / "assets" / "tiles"
    dark_path = (tiles_dir / dark_name) if dark_name else None
    light_path = (tiles_dir / light_name) if light_name else None

    if dark_path and not dark_path.exists():
        dark_path = None
    if light_path and not light_path.exists():
        light_path = None

    return dark_path, light_path


PIECE_MAP = {
    'P': 'wp.svg', 'R': 'wr.svg', 'N': 'wn.svg', 'B': 'wb.svg', 'Q': 'wq.svg', 'K': 'wk.svg',
    'p': 'bp.svg', 'r': 'br.svg', 'n': 'bn.svg', 'b': 'bb.svg', 'q': 'bq.svg', 'k': 'bk.svg'
}


def legal_moves_for_squares(board, from_square, to_square):
    """Returns legal moves matching the selected source and destination squares."""
    return tuple(
        move for move in board.legal_moves
        if move.from_square == from_square and move.to_square == to_square
    )


class ChessBoardWidget(ctk.CTkFrame):
    def __init__(self, parent, square_size=64, is_popout=False, **kwargs):
        super().__init__(parent, fg_color=THEME.get("bg_panel", "#0f172a"), corner_radius=0, **kwargs)
        self.square_size = square_size
        self.is_popout = is_popout
        self.board = chess.Board()
        self.flipped = False
        self.popout_window = None
        self.is_analyzing = False
        self.on_move_made = None
        self.human_color = None
        self.editor_mode = False
        self.editor_piece = None
        self.on_position_edited = None
        self.editor_dragging = False
        self._promotion_picker = None

        # Interaction state tracking for dragging and clicking
        self.dragging_piece = None
        self.drag_start_square = None
        self.drag_image_ref = None
        self.drag_image_item = None
        self.selected_square = None

        # Press tracking for hybrid click/drag motion
        self.press_x = 0
        self.press_y = 0
        self.press_square = None
        self.press_piece = None
        self.is_dragging = False

        self.image_cache = {}
        self.tile_cache = {}

        self._build_ui()
        self.render_board()

    def _build_ui(self):
        """Builds control panel layout tailored specifically for main vs pop-out views."""
        for widget in self.winfo_children():
            widget.destroy()

        self.grid_columnconfigure(0, weight=0)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        panel_width = 45 if self.is_popout else 72
        board_pixel_size = self.square_size * 8

        self.control_panel = ctk.CTkFrame(self, fg_color="transparent", width=panel_width, corner_radius=0)
        self.control_panel.grid(
            row=0,
            column=0,
            sticky="ns",
            padx=BOARD_SPACING["outer_padx"],
            pady=BOARD_SPACING["outer_pady"],
        )
        self.control_panel.grid_propagate(False)

        self.buttons_container = ctk.CTkFrame(self.control_panel, fg_color="transparent", corner_radius=0)
        self.buttons_container.place(relx=0.5, rely=0.5, anchor="center")

        btn_fg = THEME.get("btn_initial", THEME.get("bg_surface", "#0f172a"))
        btn_hover = THEME.get("btn_hover", btn_fg)
        text_color = THEME.get("text_primary", "#0f172a")

        if self.is_popout:
            button_width = panel_width - 4
            button_height = 35
            gap = BOARD_SPACING["control_gap_popout"]

            self.flip_button = ctk.CTkButton(
                self.buttons_container, text="↻",
                width=button_width, height=button_height, fg_color=btn_fg,
                hover_color=btn_hover, text_color=text_color, font=("Arial", 14),
                command=self.toggle_flip
            )
            self.flip_button.pack(side="top", pady=(0, gap), anchor="center")

            self.popout_button = ctk.CTkButton(
                self.buttons_container, text=chr(9704),
                width=button_width, height=button_height, fg_color=btn_fg,
                hover_color=btn_hover, text_color=text_color, font=("Arial", 14),
                command=self.toggle_popout
            )
            self.popout_button.pack(side="top", pady=(0, gap), anchor="center")

            self.analysis_button = ctk.CTkButton(
                self.buttons_container, text="A",
                width=button_width, height=button_height, fg_color=btn_fg,
                hover_color=btn_hover, text_color=text_color, font=("Arial", 14, "bold"),
                command=self.toggle_analysis
            )
            self.analysis_button.pack(side="top", pady=(0, gap), anchor="center")

            self.prev_button = ctk.CTkButton(
                self.buttons_container, text="◀",
                width=button_width, height=button_height, fg_color=btn_fg,
                hover_color=btn_hover, text_color=text_color, font=("Arial", 12),
                command=self._on_left_arrow
            )
            self.prev_button.pack(side="top", pady=(0, gap), anchor="center")

            self.next_button = ctk.CTkButton(
                self.buttons_container, text="▶",
                width=button_width, height=button_height, fg_color=btn_fg,
                hover_color=btn_hover, text_color=text_color, font=("Arial", 12),
                command=self._on_right_arrow
            )
            self.next_button.pack(side="top", anchor="center")

        else:
            button_width = panel_width - 8
            button_height = 32
            gap = BOARD_SPACING["control_gap_main"]

            self.flip_button = ctk.CTkButton(
                self.buttons_container, text="↻ Flip",
                width=button_width, height=button_height, fg_color=btn_fg,
                hover_color=btn_hover, text_color=text_color, font=("Arial", 14, "bold"),
                command=self.toggle_flip
            )
            self.flip_button.pack(side="top", pady=(0, gap), anchor="center")

            self.popout_button = ctk.CTkButton(
                self.buttons_container, text="Pop Out",
                width=button_width, height=button_height, fg_color=btn_fg,
                hover_color=btn_hover, text_color=text_color, font=("Arial", 13, "bold"),
                command=self.toggle_popout
            )
            self.popout_button.pack(side="top", pady=(0, gap), anchor="center")

            self.prev_button = ctk.CTkButton(
                self.buttons_container, text="◀ Prev",
                width=button_width, height=button_height, fg_color=btn_fg,
                hover_color=btn_hover, text_color=text_color, font=("Arial", 13, "bold"),
                command=self._on_left_arrow
            )
            self.prev_button.pack(side="top", pady=(0, gap), anchor="center")

            self.next_button = ctk.CTkButton(
                self.buttons_container, text="Next ▶",
                width=button_width, height=button_height, fg_color=btn_fg,
                hover_color=btn_hover, text_color=text_color, font=("Arial", 13, "bold"),
                command=self._on_right_arrow
            )
            self.next_button.pack(side="top", anchor="center")

        self.canvas = ctk.CTkCanvas(
            self,
            width=board_pixel_size,
            height=board_pixel_size,
            bg=THEME.get("bg_panel", "#0f172a"),
            highlightthickness=0
        )
        self.canvas.grid(
            row=0,
            column=1,
            sticky="nsew",
            padx=BOARD_SPACING["canvas_padx"],
            pady=BOARD_SPACING["canvas_pady"],
        )

        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag_motion)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.canvas.bind("<Configure>", self._on_canvas_resize)

    def toggle_analysis(self):
        """Toggles analysis mode for independent pop-out variation testing."""
        self.is_analyzing = not self.is_analyzing
        if self.is_analyzing:
            active_bg = THEME.get("btn_hover", "#2563eb")
            self.analysis_button.configure(
                fg_color=active_bg,
                text_color=THEME.get("text_primary", "#ffffff"),
            )
        else:
            btn_fg = THEME.get("btn_initial", THEME.get("bg_surface", "#0f172a"))
            text_color = THEME.get("text_primary", "#0f172a")
            self.analysis_button.configure(fg_color=btn_fg, text_color=text_color)

    def _get_chess_square(self, row, col):
        if self.flipped:
            chess_rank = row
            chess_file = 7 - col
        else:
            chess_rank = 7 - row
            chess_file = col
        return chess.square(chess_file, chess_rank)

    def _get_row_col_from_chess_square(self, chess_square):
        chess_file = chess.square_file(chess_square)
        chess_rank = chess.square_rank(chess_square)
        if self.flipped:
            row = chess_rank
            col = 7 - chess_file
        else:
            row = 7 - chess_rank
            col = chess_file
        return row, col

    def _get_row_col_from_coords(self, x, y):
        col = int(x // self.square_size)
        row = int(y // self.square_size)
        if 0 <= row < 8 and 0 <= col < 8:
            return row, col
        return None, None

    def _on_press(self, event):
        row, col = self._get_row_col_from_coords(event.x, event.y)
        if row is None or col is None:
            return

        clicked_square = self._get_chess_square(row, col)
        if self.editor_mode:
            self.press_x = event.x
            self.press_y = event.y
            self.press_square = clicked_square
            self.press_piece = self.board.piece_at(clicked_square)
            self.is_dragging = False
            self.dragging_piece = None
            self.drag_start_square = None
            self.editor_dragging = False
            return

        piece = self.board.piece_at(clicked_square)
        if self.human_color is not None and (
            self.board.turn != self.human_color or (piece and piece.color != self.human_color)
        ):
            piece = None

        self.press_x = event.x
        self.press_y = event.y
        self.press_square = clicked_square
        self.press_piece = piece
        self.is_dragging = False

    def _on_drag_motion(self, event):
        if not self.press_piece:
            return

        if not self.is_dragging:
            dx = abs(event.x - self.press_x)
            dy = abs(event.y - self.press_y)
            if dx > 3 or dy > 3:
                self.is_dragging = True
                self.editor_dragging = bool(self.editor_mode)
                self.dragging_piece = self.press_piece
                self.drag_start_square = self.press_square

        if not self.dragging_piece:
            return

        self.render_board()

        filename = PIECE_MAP.get(self.dragging_piece.symbol())
        pil_img = self.image_cache.get((filename, self.square_size))
        if not pil_img:
            pil_img = load_piece_image(filename, size=self.square_size)
            if pil_img:
                self.image_cache[(filename, self.square_size)] = pil_img

        if pil_img:
            self.drag_image_ref = ImageTk.PhotoImage(pil_img)
            self.drag_image_item = self.canvas.create_image(
                event.x, event.y, image=self.drag_image_ref, anchor="center"
            )

        if self.is_dragging and self.drag_image_item:
            self.canvas.coords(self.drag_image_item, event.x, event.y)

    def _on_release(self, event):
        if self.editor_mode:
            row, col = self._get_row_col_from_coords(event.x, event.y)
            changed = False
            if self.editor_dragging:
                if (
                    self.dragging_piece is not None
                    and self.drag_start_square is not None
                    and row is not None
                    and col is not None
                ):
                    target_square = self._get_chess_square(row, col)
                    changed = self._move_editor_piece(self.drag_start_square, target_square)
            elif row is not None and col is not None:
                self._apply_editor_square(self._get_chess_square(row, col))
                changed = True

            if self.drag_image_item:
                self.canvas.delete(self.drag_image_item)
            self.drag_image_item = None
            self.drag_image_ref = None
            self.dragging_piece = None
            self.drag_start_square = None
            self.press_square = None
            self.press_piece = None
            self.is_dragging = False
            self.editor_dragging = False
            if not changed:
                self.render_board()
            return

        if self.drag_image_item:
            self.canvas.delete(self.drag_image_item)
            self.drag_image_item = None
            self.drag_image_ref = None

        row, col = self._get_row_col_from_coords(event.x, event.y)

        if self.is_dragging:
            if self.dragging_piece is not None and self.drag_start_square is not None:
                if row is not None and col is not None:
                    target_square = self._get_chess_square(row, col)
                    self._attempt_move(self.drag_start_square, target_square)

            self.dragging_piece = None
            self.drag_start_square = None
            self.is_dragging = False
            self.selected_square = None
            self.render_board()
            return

        if row is None or col is None:
            self.selected_square = None
            self.render_board()
            return

        clicked_square = self._get_chess_square(row, col)

        if self.selected_square is None:
            piece = self.board.piece_at(clicked_square)
            if piece and (
                self.human_color is None
                or (self.board.turn == self.human_color and piece.color == self.human_color)
            ):
                self.selected_square = clicked_square
                self.render_board()
        else:
            target_square = clicked_square

            if self.selected_square == target_square:
                self.selected_square = None
                self.render_board()
                return

            self._attempt_move(self.selected_square, target_square)

            self.selected_square = None
            self.render_board()

    def _attempt_move(self, from_square, to_square):
        moves = legal_moves_for_squares(self.board, from_square, to_square)
        if not moves:
            return False

        promotion_moves = tuple(move for move in moves if move.promotion is not None)
        if promotion_moves:
            self._show_promotion_picker(from_square, to_square, promotion_moves)
            return True

        self._commit_move(moves[0])
        return True

    def _commit_move(self, move):
        san = self.board.san(move)
        self.board.push(move)
        self.sync_with_twin()
        self._notify_move_made(san)

    def _show_promotion_picker(self, from_square, to_square, promotion_moves):
        if self._promotion_picker is not None:
            try:
                self._promotion_picker.destroy()
            except Exception:
                pass

        picker = ctk.CTkToplevel(self)
        picker.title("Promote pawn")
        picker.resizable(False, False)
        picker.transient(self.winfo_toplevel())
        picker.configure(fg_color=THEME["bg_panel"])

        pieces = ctk.CTkFrame(picker, fg_color="transparent")
        pieces.pack(padx=8, pady=8)
        for move in promotion_moves:
            promoting_piece = self.board.piece_at(from_square)
            piece = chess.Piece(move.promotion, promoting_piece.color)
            filename = PIECE_MAP.get(piece.symbol())
            piece_image = load_piece_image(filename, size=34) if filename else None
            piece_icon = (
                ctk.CTkImage(light_image=piece_image, dark_image=piece_image, size=(34, 34))
                if piece_image is not None
                else None
            )
            button = ctk.CTkButton(
                pieces,
                text="" if piece_icon is not None else piece.symbol().upper(),
                image=piece_icon,
                width=38,
                height=38,
                fg_color=THEME["btn_initial"],
                hover_color=THEME["btn_hover"],
                text_color=THEME["text_primary"],
                border_color=THEME["border_color"],
                command=lambda selected=move: self._finish_promotion(picker, selected),
            )
            button.pack(side="left", padx=2)

        picker.protocol("WM_DELETE_WINDOW", lambda: self._close_promotion_picker(picker))
        picker.bind("<Escape>", lambda event: self._close_promotion_picker(picker))
        picker.update_idletasks()
        width = picker.winfo_reqwidth()
        height = picker.winfo_reqheight()
        row, col = self._get_row_col_from_chess_square(to_square)
        x = self.canvas.winfo_rootx() + col * self.square_size
        y = self.canvas.winfo_rooty() + row * self.square_size
        x = min(x, picker.winfo_screenwidth() - width - 8)
        y = min(y, picker.winfo_screenheight() - height - 8)
        picker.geometry(f"{width}x{height}+{max(0, x)}+{max(0, y)}")
        picker.grab_set()
        self._promotion_picker = picker

    def _finish_promotion(self, picker, move):
        self._close_promotion_picker(picker)
        if move in self.board.legal_moves:
            self._commit_move(move)
            self.render_board()

    def _close_promotion_picker(self, picker):
        try:
            if picker.grab_current() is picker:
                picker.grab_release()
        except Exception:
            pass
        try:
            picker.destroy()
        except Exception:
            pass
        if self._promotion_picker is picker:
            self._promotion_picker = None

    def set_editor_piece(self, piece):
        """Selects a piece to place or remove by clicking its square in editor mode."""
        self.editor_piece = piece

    def _apply_editor_square(self, square):
        if self.board.piece_at(square) == self.editor_piece:
            self.board.remove_piece_at(square)
        else:
            self.board.set_piece_at(square, self.editor_piece)
        self.board.ep_square = None
        self.board.castling_rights = self.board.clean_castling_rights()
        self.render_board()
        if callable(self.on_position_edited):
            self.on_position_edited(self.board)

    def _move_editor_piece(self, from_square, to_square):
        if from_square == to_square:
            return False
        piece = self.board.piece_at(from_square)
        if piece is None:
            return False
        self.board.remove_piece_at(from_square)
        self.board.set_piece_at(to_square, piece)
        self.board.ep_square = None
        self.board.castling_rights = self.board.clean_castling_rights()
        self.render_board()
        if callable(self.on_position_edited):
            self.on_position_edited(self.board)
        return True

    def _on_canvas_resize(self, event):
        new_size = min(event.width, event.height) // 8
        if new_size > 10 and new_size != self.square_size:
            self.resize_board(new_size)

    def resize_board(self, new_square_size):
        if new_square_size == self.square_size or new_square_size < 15:
            return
        self.square_size = new_square_size
        self.image_cache.clear()
        self.tile_cache.clear()
        board_pixel_size = new_square_size * 8
        self.canvas.configure(width=board_pixel_size, height=board_pixel_size)
        if hasattr(self, 'control_panel') and self.control_panel:
            self.control_panel.configure(height=board_pixel_size)
        self.render_board()

    def set_position(self, position):
        if isinstance(position, str):
            self.set_position_fen(position)
        elif isinstance(position, chess.Board):
            self.set_board(position)
        else:
            try:
                self.set_position_fen(str(position))
            except Exception as e:
                print(f"Error in set_position: {e}")

    def set_position_fen(self, fen: str):
        self.board.set_fen(fen)
        self.render_board()
        if self.popout_window and hasattr(self, 'popout_board'):
            try:
                self.popout_board.set_position_fen(fen)
            except Exception:
                pass

    def set_board(self, board_obj: chess.Board):
        self.board = board_obj.copy()
        self.render_board()
        if self.popout_window and hasattr(self, 'popout_board'):
            try:
                self.popout_board.set_board(self.board)
            except Exception:
                pass

    def toggle_flip(self):
        self.flipped = not self.flipped
        self.render_board()
        if self.popout_window and hasattr(self, 'popout_board'):
            try:
                self.popout_board.flipped = self.flipped
                self.popout_board.render_board()
            except Exception:
                pass

    def _on_left_arrow(self):
        targets = [
            getattr(self, 'master_widget', None),
            self.master,
            getattr(state, 'workspace', None)
        ]
        for target in targets:
            if target is not None:
                for method_name in ('on_prev_move', 'prev_move', 'step_backward', 'previous_move', 'go_back', 'prev'):
                    if hasattr(target, method_name):
                        getattr(target, method_name)()
                        return

    def _on_right_arrow(self):
        targets = [
            getattr(self, 'master_widget', None),
            self.master,
            getattr(state, 'workspace', None)
        ]
        for target in targets:
            if target is not None:
                for method_name in ('on_next_move', 'next_move', 'step_forward', 'next', 'forward'):
                    if hasattr(target, method_name):
                        getattr(target, method_name)()
                        return

    def sync_with_twin(self):
        if self.is_popout and self.is_analyzing:
            return

        if self.is_popout and hasattr(self, 'master_widget') and self.master_widget:
            if hasattr(self.master_widget, 'board'):
                self.master_widget.board = self.board.copy()
                self.master_widget.render_board()
        elif not self.is_popout and self.popout_window and hasattr(self, 'popout_board'):
            if self.popout_board and not getattr(self.popout_board, 'is_analyzing', False):
                self.popout_board.board = self.board.copy()
                self.popout_board.render_board()

    def _notify_move_made(self, san):
        if self.on_move_made is not None:
            self.on_move_made(san)

    def _get_square_tile_tk(self, tile_path: Path | None) -> ImageTk.PhotoImage | None:
        """Load and scale a square tile to exact 1:1 (square_size x square_size) aspect."""
        if not tile_path or not tile_path.exists():
            return None

        cache_key = (str(tile_path), self.square_size)
        if cache_key in self.tile_cache:
            return self.tile_cache[cache_key]

        try:
            img = Image.open(tile_path).convert("RGBA")
            # Center-crop to 1:1 square aspect before resizing so images never stretch
            w, h = img.size
            side = min(w, h)
            left = (w - side) // 2
            top = (h - side) // 2
            img = img.crop((left, top, left + side, top + side))
            img = img.resize((self.square_size, self.square_size), Image.Resampling.LANCZOS)
            tk_img = ImageTk.PhotoImage(img)
            self.tile_cache[cache_key] = tk_img
            return tk_img
        except Exception as e:
            print(f"Error loading square tile {tile_path}: {e}")
            return None

    def render_board(self):
        import core.constants as const
        active_theme = const.THEME if isinstance(const.THEME, dict) else THEME

        self.tile_cache.clear()
        self.canvas.delete("all")
        self._canvas_images = []

        bg_surface = active_theme.get("bg_surface", "#1e293b")
        light_color = active_theme.get("light_square", "#f0d9b5")
        dark_color = active_theme.get("dark_square", "#b58863")
        default_highlight = active_theme.get("border_color", "#ea580c")
        highlight_color = active_theme.get("btn_hover", default_highlight)
        border_color = active_theme.get("border_color", bg_surface)
        bg_disabled = bool(active_theme.get("board_bg_disabled", False))

        board_pixel_size = self.square_size * 8

        # 1. Check square tile images first (dark square has priority; unconfigured side uses theme hex)
        persisted_dark, persisted_light = _load_persisted_square_tiles()
        dark_tile_path = persisted_dark
        light_tile_path = persisted_light

        cfg_dark_tile = active_theme.get("dark_square_image")
        if cfg_dark_tile:
            p = Path(cfg_dark_tile) if Path(cfg_dark_tile).is_absolute() else (ROOT_DIR / cfg_dark_tile)
            if p.exists():
                dark_tile_path = p

        cfg_light_tile = active_theme.get("light_square_image")
        if cfg_light_tile:
            p = Path(cfg_light_tile) if Path(cfg_light_tile).is_absolute() else (ROOT_DIR / cfg_light_tile)
            if p.exists():
                light_tile_path = p

        dark_tile_tk = self._get_square_tile_tk(dark_tile_path)
        light_tile_tk = self._get_square_tile_tk(light_tile_path)
        has_square_tiles = (dark_tile_tk is not None) or (light_tile_tk is not None)

        # 2. Only check explicit custom full-board image when no square tiles are active
        bg_img_file = None
        if not has_square_tiles and not bg_disabled:
            configured_bg = active_theme.get("board_bg_image")
            if configured_bg:
                candidate_cfg = Path(configured_bg)
                if not candidate_cfg.is_absolute():
                    candidate_cfg = ROOT_DIR / candidate_cfg
                if candidate_cfg.exists():
                    bg_img_file = candidate_cfg

        base_pil_img = None
        if bg_img_file:
            try:
                img = Image.open(bg_img_file).convert("RGBA")
                base_pil_img = img.resize((board_pixel_size, board_pixel_size), Image.Resampling.LANCZOS)
            except Exception as e:
                print(f"Error loading custom board background image: {e}")

        def hex_to_rgba(hex_str, alpha=140):
            hex_str = hex_str.lstrip('#')
            if len(hex_str) == 6:
                r = int(hex_str[0:2], 16)
                g = int(hex_str[2:4], 16)
                b = int(hex_str[4:6], 16)
                return (r, g, b, alpha)
            return (181, 136, 99, alpha)

        if base_pil_img:
            overlay = Image.new("RGBA", base_pil_img.size, (0, 0, 0, 0))
            draw = ImageDraw.Draw(overlay)

            for row in range(8):
                for col in range(8):
                    x1 = col * self.square_size
                    y1 = row * self.square_size
                    x2 = x1 + self.square_size
                    y2 = y1 + self.square_size

                    chess_square = self._get_chess_square(row, col)
                    is_dark = (row + col) % 2 == 1
                    sq_color = hex_to_rgba(dark_color, alpha=200) if is_dark else hex_to_rgba(light_color, alpha=140)

                    if self.selected_square == chess_square:
                        sq_color = hex_to_rgba(highlight_color, alpha=180)

                    draw.rectangle([x1, y1, x2 - 1, y2 - 1], fill=sq_color)

            composite_img = Image.alpha_composite(base_pil_img, overlay)
            bg_tk_img = ImageTk.PhotoImage(composite_img)
            self._canvas_images.append(bg_tk_img)
            self.canvas.create_image(0, 0, image=bg_tk_img, anchor="nw")
        else:
            # Square-by-square rendering: custom tile image where configured, hex color fallback otherwise
            for row in range(8):
                for col in range(8):
                    x1 = col * self.square_size
                    y1 = row * self.square_size
                    x2 = x1 + self.square_size
                    y2 = y1 + self.square_size

                    chess_square = self._get_chess_square(row, col)
                    is_dark = (row + col) % 2 == 1
                    tile_tk = dark_tile_tk if is_dark else light_tile_tk
                    square_color = dark_color if is_dark else light_color

                    if tile_tk is not None:
                        self._canvas_images.append(tile_tk)
                        self.canvas.create_image(x1, y1, image=tile_tk, anchor="nw")
                        if self.selected_square == chess_square:
                            hl_overlay = Image.new(
                                "RGBA",
                                (self.square_size, self.square_size),
                                hex_to_rgba(highlight_color, alpha=120),
                            )
                            hl_tk = ImageTk.PhotoImage(hl_overlay)
                            self._canvas_images.append(hl_tk)
                            self.canvas.create_image(x1, y1, image=hl_tk, anchor="nw")
                    else:
                        if self.selected_square == chess_square:
                            square_color = highlight_color
                        self.canvas.create_rectangle(
                            x1, y1, x2, y2,
                            fill=square_color,
                            outline=""
                        )

        # Render pieces
        for row in range(8):
            for col in range(8):
                x1 = col * self.square_size
                y1 = row * self.square_size
                chess_square = self._get_chess_square(row, col)

                piece = self.board.piece_at(chess_square)
                if piece and not (self.is_dragging and chess_square == self.drag_start_square):
                    filename = PIECE_MAP.get(piece.symbol())
                    cache_key = (filename, self.square_size)
                    if cache_key not in self.image_cache:
                        if len(self.image_cache) > 64:
                            self.image_cache.clear()
                        pil_img = load_piece_image(filename, size=self.square_size)
                        if pil_img:
                            self.image_cache[cache_key] = pil_img

                    pil_img = self.image_cache.get(cache_key)
                    if pil_img:
                        img_tk = ImageTk.PhotoImage(pil_img)
                        self._canvas_images.append(img_tk)
                        cx = x1 + (self.square_size / 2)
                        cy = y1 + (self.square_size / 2)
                        self.canvas.create_image(cx, cy, image=img_tk, anchor="center")

        self.canvas.create_rectangle(
            0, 0, board_pixel_size, board_pixel_size,
            outline=border_color,
            width=2
        )

    def toggle_popout(self):
        if self.is_popout:
            try:
                if self.master and hasattr(self.master, 'destroy'):
                    self.master.destroy()
            except Exception:
                pass
            return

        if self.popout_window is not None:
            try:
                self.popout_window.destroy()
            except Exception:
                pass
            self.popout_window = None
            return

        self.popout_window = ctk.CTkToplevel(self)
        self.popout_window.title("Analysis Mode")
        self.popout_window.configure(fg_color=THEME.get("bg_panel", "#0f172a"))

        win_w = (self.square_size * 8) + 45
        win_h = (self.square_size * 8) + 15

        self.popout_window.update_idletasks()
        screen_w = self.popout_window.winfo_screenwidth()
        screen_h = self.popout_window.winfo_screenheight()
        pos_x = (screen_w // 2) - (win_w // 2)
        pos_y = (screen_h // 2) - (win_h // 2)

        self.popout_window.geometry(f"{win_w}x{win_h}+{pos_x}+{pos_y}")
        self.popout_window.minsize(200, 200)
        self.popout_window.attributes("-topmost", True)

        self.popout_window.grid_rowconfigure(0, weight=1)
        self.popout_window.grid_columnconfigure(0, weight=1)

        self.popout_board = ChessBoardWidget(self.popout_window, square_size=self.square_size, is_popout=True)
        self.popout_board.master_widget = self
        self.popout_board.human_color = self.human_color
        self.popout_board.on_move_made = self.on_move_made
        self.popout_board.grid(row=0, column=0, sticky="nsew", padx=0, pady=(BOARD_SPACING["popout_top_pad"], 0))
        self.popout_board.set_board(self.board)

        def on_window_resize(event):
            if event.widget == self.popout_window:
                new_size = min(event.width - 45, event.height - 15) // 8
                if new_size > 15 and new_size != self.popout_board.square_size:
                    self.popout_board.resize_board(new_size)

        self.popout_window.bind("<Configure>", on_window_resize)

        def on_close():
            if self.popout_window:
                self.popout_window.destroy()
                self.popout_window = None

        self.popout_window.protocol("WM_DELETE_WINDOW", on_close)