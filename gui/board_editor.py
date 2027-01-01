from io import BytesIO
from pathlib import Path
from tkinter import messagebox

import chess
import customtkinter as ctk
from PIL import Image

from core.constants import THEME
from gui.chess_board import ChessBoardWidget
from gui.fen_positions import append_fen_position, create_fen_game
import gui.app_state as state


PIECES_DIR = Path(__file__).resolve().parent.parent / "assets" / "pieces"
PIECE_TYPES = (chess.PAWN, chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN, chess.KING)


def _load_piece_icon(piece, size=34):
    color_prefix = "w" if piece.color == chess.WHITE else "b"
    svg_path = PIECES_DIR / f"{color_prefix}{piece.symbol().lower()}.svg"
    try:
        import cairosvg

        png_data = cairosvg.svg2png(url=str(svg_path), output_width=size, output_height=size)
        with Image.open(BytesIO(png_data)) as image:
            rendered = image.copy()
        return ctk.CTkImage(light_image=rendered, dark_image=rendered, size=(size, size))
    except Exception:
        return None


class BoardEditorWindow(ctk.CTkToplevel):
    def __init__(self, parent):
        super().__init__(parent)
        self.title("Board Editor")
        self.geometry("980x620")
        self.minsize(900, 580)
        self.configure(fg_color=THEME["bg_panel"])

        self.board = chess.Board()
        self.selected_piece = chess.Piece(chess.PAWN, chess.WHITE)
        self.piece_images = {}
        self._build_ui()
        self._select_piece(self.selected_piece)
        self._update_fen_field()
        self.transient(parent)
        self.focus_set()

    def _build_ui(self):
        section_gap = 14
        button_color_options = {
            "fg_color": THEME["btn_initial"],
            "hover_color": THEME["btn_hover"],
            "text_color": THEME["text_primary"],
            "border_color": THEME["border_color"],
        }
        text_button_options = {
            "width": 110,
            "height": 28,
            "font": ("Arial", 11, "bold"),
            **button_color_options,
        }
        reset_row_button_options = {**text_button_options, "width": text_button_options["width"] - 16}
        self.grid_columnconfigure(0, weight=0)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        board_holder = ctk.CTkFrame(self, fg_color=THEME["bg_surface"])
        board_holder.grid(row=0, column=0, sticky="n", padx=12, pady=12)
        self.board_widget = ChessBoardWidget(board_holder, square_size=50)
        self.board_widget.control_panel.grid_remove()
        self.board_widget.canvas.grid_configure(column=0)
        self.board_widget.grid_columnconfigure(0, weight=1)
        self.board_widget.grid_columnconfigure(1, weight=0)
        self.board_widget.editor_mode = True
        self.board_widget.editor_piece = self.selected_piece
        self.board_widget.on_position_edited = self._on_board_edited
        self.board_widget.pack(padx=8, pady=8)

        controls = ctk.CTkFrame(self, fg_color="transparent")
        controls.grid(row=0, column=1, sticky="nsew", padx=(0, 14), pady=12)
        controls.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            controls,
            text="Choose a piece, then click a square to place it. Click that same piece again to remove it.",
            font=("Arial", 11, "bold"),
            text_color=THEME["text_primary"],
            wraplength=420,
            justify="left",
        ).grid(row=0, column=0, sticky="w", pady=(0, 2))

        palette = ctk.CTkFrame(controls, fg_color="transparent")
        palette.grid(row=1, column=0, sticky="w")
        self.piece_buttons = {}
        for color_index, color in enumerate((chess.BLACK, chess.WHITE)):
            for piece_index, piece_type in enumerate(PIECE_TYPES):
                piece = chess.Piece(piece_type, color)
                icon = _load_piece_icon(piece)
                if icon is not None:
                    self.piece_images[piece] = icon
                button = ctk.CTkButton(
                    palette,
                    text="" if icon is not None else piece.symbol(),
                    image=icon,
                    width=42,
                    height=42,
                    **button_color_options,
                    command=lambda selected=piece: self._select_piece(selected),
                )
                piece_row_padding = (2, 4) if color_index == 0 else (4, 4)
                button.grid(row=color_index, column=piece_index, padx=2, pady=piece_row_padding)
                self.piece_buttons[piece] = button

        board_actions = ctk.CTkFrame(controls, fg_color="transparent")
        board_actions.grid(row=2, column=0, sticky="w", pady=(4, 0))
        self.reset_button = ctk.CTkButton(
            board_actions,
            text="Reset",
            command=self._reset_board,
            **reset_row_button_options,
        )
        self.reset_button.pack(side="left", padx=(2, 4))
        self.clear_button = ctk.CTkButton(
            board_actions,
            text="Clear",
            command=self._clear_board,
            **reset_row_button_options,
        )
        self.clear_button.pack(side="left", padx=2)
        self.flip_button = ctk.CTkButton(
            board_actions,
            text="Flip",
            command=self.board_widget.toggle_flip,
            **reset_row_button_options,
        )
        self.flip_button.pack(side="left", padx=2)

        ctk.CTkLabel(
            controls,
            text="FEN (turn, castling rights, en passant, and move counters can be edited here):",
            font=("Arial", 11, "bold"),
            text_color=THEME["text_primary"],
            wraplength=420,
            justify="left",
        ).grid(row=3, column=0, sticky="w", pady=(section_gap, 2))
        self.fen_entry = ctk.CTkEntry(
            controls,
            width=440,
            fg_color=THEME["bg_recessed"],
            border_color=THEME["border_color"],
            text_color=THEME["text_primary"],
            placeholder_text_color=THEME["text_secondary"],
        )
        self.fen_entry.grid(row=4, column=0, sticky="ew", pady=(0, 5))

        fen_actions = ctk.CTkFrame(controls, fg_color="transparent")
        fen_actions.grid(row=5, column=0, sticky="w", pady=(0, 10))
        ctk.CTkButton(
            fen_actions, text="Load FEN", command=self._load_fen, **text_button_options
        ).pack(side="left", padx=(0, 5))
        ctk.CTkButton(
            fen_actions, text="Copy FEN", command=self._copy_fen, **text_button_options
        ).pack(side="left", padx=5)

        ctk.CTkLabel(
            controls,
            text="Position name:",
            font=("Arial", 11, "bold"),
            text_color=THEME["text_primary"],
        ).grid(row=6, column=0, sticky="w", pady=(0, 2))
        self.name_entry = ctk.CTkEntry(
            controls,
            width=280,
            placeholder_text="e.g. Rook endgame",
            fg_color=THEME["bg_recessed"],
            border_color=THEME["border_color"],
            text_color=THEME["text_primary"],
            placeholder_text_color=THEME["text_secondary"],
        )
        self.name_entry.grid(row=7, column=0, sticky="w", pady=(0, 0))

        position_actions = ctk.CTkFrame(controls, fg_color="transparent")
        position_actions.grid(row=8, column=0, sticky="w", pady=(section_gap, 0))
        ctk.CTkButton(
            position_actions,
            text="Play",
            command=lambda: self._open_position("play"),
            **text_button_options,
        ).pack(side="left", padx=(0, 4))
        ctk.CTkButton(
            position_actions,
            text="Analyze",
            command=lambda: self._open_position("analyze"),
            **text_button_options,
        ).pack(side="left", padx=4)
        ctk.CTkButton(
            position_actions,
            text="Add to Collection",
            command=self._save_position,
            **text_button_options,
        ).pack(side="left", padx=(4, 0))

    def _select_piece(self, piece):
        self.selected_piece = piece
        self.board_widget.set_editor_piece(piece)
        for candidate, button in self.piece_buttons.items():
            button.configure(
                fg_color=THEME["btn_active"]
                if candidate == piece
                else THEME["btn_initial"]
            )

    def _on_board_edited(self, board):
        self.board = board.copy()
        self._update_fen_field()

    def _update_fen_field(self):
        self.fen_entry.delete(0, "end")
        self.fen_entry.insert(0, self.board.fen())

    def _load_fen(self):
        try:
            board = chess.Board(self.fen_entry.get().strip())
        except ValueError as error:
            messagebox.showerror("Invalid FEN", str(error), parent=self)
            return
        self.board = board
        self.board_widget.set_board(board)

    def _copy_fen(self):
        self.clipboard_clear()
        self.clipboard_append(self.fen_entry.get().strip())

    def _clear_board(self):
        self.board = chess.Board(None)
        self.board.turn = chess.WHITE
        for square, piece in self.board_widget.board.piece_map().items():
            if piece.piece_type == chess.KING:
                self.board.set_piece_at(square, piece)
        self.board_widget.set_board(self.board)
        self._update_fen_field()

    def _reset_board(self):
        self.board = chess.Board()
        self.board_widget.set_board(self.board)
        self._update_fen_field()

    def _save_position(self):
        try:
            board = chess.Board(self.fen_entry.get().strip())
        except ValueError as error:
            messagebox.showerror("Invalid FEN", str(error), parent=self)
            return
        if not board.is_valid():
            messagebox.showerror("Invalid Position", "Add a valid chess position before saving.", parent=self)
            return

        name = self.name_entry.get().strip() or "FEN Position"
        try:
            path = append_fen_position(board, name)
        except (OSError, ValueError) as error:
            messagebox.showerror("Could Not Save Position", str(error), parent=self)
            return

        self.board = board
        self.board_widget.set_board(board)
        self.name_entry.delete(0, "end")
        self.name_entry.insert(0, name)
        messagebox.showinfo("Position Saved", f"Saved to {path.relative_to(path.parents[2])}", parent=self)

    def _open_position(self, mode):
        try:
            board = chess.Board(self.fen_entry.get().strip())
        except ValueError as error:
            messagebox.showerror("Invalid FEN", str(error), parent=self)
            return
        if not board.is_valid():
            messagebox.showerror("Invalid Position", "Add a valid chess position before continuing.", parent=self)
            return

        game = create_fen_game(board, self.name_entry.get().strip())
        show_workspace = getattr(state, "show_workspace", None)
        if not callable(show_workspace):
            messagebox.showerror("Could Not Open Position", "The analysis workspace is unavailable.", parent=self)
            return

        show_workspace("analysis", initial_games=[game], target_game=game, active_index=0)
        workspace = getattr(state, "catalog_workspace", None)
        if mode == "play" and workspace is not None:
            workspace.after(150, lambda: self._start_play(workspace, board.copy(stack=False)))
        self.destroy()

    @staticmethod
    def _start_play(workspace, board):
        try:
            if workspace.winfo_exists():
                workspace.start_play_mode(starting_board=board)
        except Exception:
            return
