import shutil
from pathlib import Path
from tkinter import messagebox
import customtkinter as ctk
from PIL import Image, ImageTk
from core.constants import THEME
from gui.scrollbar_theme import ctk_scrollable_frame_scrollbar_options

from .theme_data import (
    load_user_data,
    save_user_data,
    reload_global_theme,
    handle_board_background_upload,
    handle_remove_board_background,
)

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp"}

THUMB_WIDTH = 48
THUMB_HEIGHT = 32
PREVIEW_WIDTH = THUMB_WIDTH * 3
PREVIEW_HEIGHT = THUMB_HEIGHT * 3

# Half thumbnail size for square tiles
TILE_THUMB_WIDTH = THUMB_WIDTH // 2
TILE_THUMB_HEIGHT = THUMB_HEIGHT // 2
TILE_PREVIEW_WIDTH = TILE_THUMB_WIDTH * 3
TILE_PREVIEW_HEIGHT = TILE_THUMB_HEIGHT * 3


def get_project_root() -> Path:
    return Path(__file__).resolve().parent.parent


def get_boards_dir() -> Path:
    boards_dir = get_project_root() / "assets" / "boards"
    boards_dir.mkdir(parents=True, exist_ok=True)
    return boards_dir


def get_tiles_dir() -> Path:
    tiles_dir = get_project_root() / "assets" / "tiles"
    tiles_dir.mkdir(parents=True, exist_ok=True)
    return tiles_dir


class ThemeBoardsWindow(ctk.CTkToplevel):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.title("Theme Boards")
        self.resizable(True, True)
        self.attributes("-topmost", True)

        self.boards_dir = get_boards_dir()
        self.tiles_dir = get_tiles_dir()

        self.user_data = load_user_data()
        self.board_state = dict(self.user_data.get("board_background_state", {}))
        self.tile_state = dict(self.user_data.get("square_tile_state", {}))

        self.active_board_name: str | None = self.board_state.get("active_board_file") or None
        self.active_dark_tile: str | None = self.tile_state.get("active_dark_tile") or None
        self.active_light_tile: str | None = self.tile_state.get("active_light_tile") or None

        self.recent_boards: list[str] = [
            name for name in self.board_state.get("recent_boards", []) if isinstance(name, str)
        ]
        if self.active_board_name and self.active_board_name not in self.recent_boards:
            self.recent_boards.insert(0, self.active_board_name)

        self.recent_dark_tiles: list[str] = [
            name for name in self.tile_state.get("recent_dark_tiles", []) if isinstance(name, str)
        ]
        self.recent_light_tiles: list[str] = [
            name for name in self.tile_state.get("recent_light_tiles", []) if isinstance(name, str)
        ]

        # Single highlighted selection across the entire window: (section, file_name)
        # section is one of: "dark", "light", "board"
        self.selected_item: tuple[str, str] | None = self._resolve_initial_selection()

        self._preview_photos: dict[str, ImageTk.PhotoImage] = {}

        self._build_ui()
        self.refresh_all_grids()
        self._fit_window_to_content()

    def _resolve_initial_selection(self) -> tuple[str, str] | None:
        """Select at most one existing asset on open, prioritizing dark square."""
        if self.active_dark_tile and (self.tiles_dir / self.active_dark_tile).exists():
            return ("dark", self.active_dark_tile)
        if self.active_light_tile and (self.tiles_dir / self.active_light_tile).exists():
            return ("light", self.active_light_tile)
        if self.active_board_name and (self.boards_dir / self.active_board_name).exists():
            return ("board", self.active_board_name)
        return None

    def _fit_window_to_content(self):
        self.update_idletasks()
        window_width = max(self.winfo_reqwidth() + 40, (PREVIEW_WIDTH * 3) + 100)
        window_height = min(max(self.winfo_reqheight() + 40, 440), 680)
        screen_width = self.winfo_screenwidth()
        screen_height = self.winfo_screenheight()
        x_coord = int((screen_width / 2) - (window_width / 2))
        y_coord = int((screen_height / 2) - (window_height / 2))
        self.geometry(f"{window_width}x{window_height}+{x_coord}+{y_coord}")
        self.minsize(window_width, 380)

    def _build_ui(self):
        outer_frame = ctk.CTkFrame(self, fg_color="transparent")
        outer_frame.pack(fill="both", expand=True, padx=12, pady=12)

        self.scroll_frame = ctk.CTkScrollableFrame(
            outer_frame,
            fg_color="transparent",
            **ctk_scrollable_frame_scrollbar_options(THEME.get("bg_panel")),
        )
        self.scroll_frame.pack(fill="both", expand=True)

        # 1. Custom Full Board Themes
        ctk.CTkLabel(
            self.scroll_frame,
            text="Custom Boards",
            font=("Arial", 12, "bold"),
            anchor="w",
        ).pack(fill="x", pady=(0, 4))

        self.grid_container = ctk.CTkFrame(self.scroll_frame, fg_color="transparent")
        self.grid_container.pack(fill="x")
        for col in range(3):
            self.grid_container.grid_columnconfigure(col, weight=1)

        # 2. Dark Square Tiles (Priority default when adding)
        ctk.CTkLabel(
            self.scroll_frame,
            text="Dark Square Tiles",
            font=("Arial", 12, "bold"),
            anchor="w",
        ).pack(fill="x", pady=(12, 2))

        self.dark_tiles_container = ctk.CTkFrame(self.scroll_frame, fg_color="transparent")
        self.dark_tiles_container.pack(fill="x")

        # 3. Light Square Tiles
        ctk.CTkLabel(
            self.scroll_frame,
            text="Light Square Tiles",
            font=("Arial", 12, "bold"),
            anchor="w",
        ).pack(fill="x", pady=(12, 2))

        self.light_tiles_container = ctk.CTkFrame(self.scroll_frame, fg_color="transparent")
        self.light_tiles_container.pack(fill="x")

        # Action bar with verb-only labels: Add, Apply, Delete
        actions_outer = ctk.CTkFrame(outer_frame, fg_color="transparent")
        actions_outer.pack(fill="x", pady=(10, 0))

        actions_frame = ctk.CTkFrame(actions_outer, fg_color="transparent")
        actions_frame.pack(anchor="center")

        ctk.CTkButton(
            actions_frame,
            text="Add",
            height=28,
            command=self.handle_add_action,
        ).pack(side="left", padx=6)

        ctk.CTkButton(
            actions_frame,
            text="Apply",
            height=28,
            command=self.handle_apply_action,
        ).pack(side="left", padx=6)

        ctk.CTkButton(
            actions_frame,
            text="Delete",
            height=28,
            command=self.handle_delete_action,
        ).pack(side="left", padx=6)

    def _set_single_selection(self, section: str, file_name: str):
        """Highlight only one item across board, dark square, and light square sections."""
        self.selected_item = (section, file_name)
        if section == "board":
            if file_name in self.recent_boards:
                self.recent_boards.remove(file_name)
            self.recent_boards.insert(0, file_name)
        elif section == "dark":
            if file_name in self.recent_dark_tiles:
                self.recent_dark_tiles.remove(file_name)
            self.recent_dark_tiles.insert(0, file_name)
        elif section == "light":
            if file_name in self.recent_light_tiles:
                self.recent_light_tiles.remove(file_name)
            self.recent_light_tiles.insert(0, file_name)

    def _persist_all_state(self):
        try:
            user_data = load_user_data()

            b_state = dict(user_data.get("board_background_state", {}))
            b_state["recent_boards"] = list(self.recent_boards)
            if self.active_board_name:
                b_state["active_board_file"] = self.active_board_name
                b_state["resolved_board_file"] = self.active_board_name
                b_state["disabled"] = False
            else:
                b_state.pop("active_board_file", None)
                b_state.pop("resolved_board_file", None)
                if self.active_dark_tile or self.active_light_tile:
                    b_state["disabled"] = True
            user_data["board_background_state"] = b_state

            t_state = dict(user_data.get("square_tile_state", {}))
            t_state["active_dark_tile"] = self.active_dark_tile
            t_state["active_light_tile"] = self.active_light_tile
            t_state["recent_dark_tiles"] = list(self.recent_dark_tiles)
            t_state["recent_light_tiles"] = list(self.recent_light_tiles)
            user_data["square_tile_state"] = t_state

            for theme_key in ("active_theme", "custom_mixed_theme"):
                t_dict = user_data.get(theme_key)
                if isinstance(t_dict, dict):
                    if self.active_dark_tile:
                        t_dict["dark_square_image"] = f"assets/tiles/{self.active_dark_tile}"
                    else:
                        t_dict.pop("dark_square_image", None)
                    if self.active_light_tile:
                        t_dict["light_square_image"] = f"assets/tiles/{self.active_light_tile}"
                    else:
                        t_dict.pop("light_square_image", None)

            save_user_data(user_data)
        except Exception as e:
            print(f"[THEME BOARDS] State save failed: {e}")

    def _confirm_dialog(self, title: str, message: str) -> bool:
        was_topmost = bool(self.attributes("-topmost"))
        self.attributes("-topmost", False)
        try:
            return messagebox.askyesno(title=title, message=message, parent=self)
        finally:
            self.attributes("-topmost", was_topmost)

    def _existing_disk_files(self, directory: Path) -> dict[str, Path]:
        found: dict[str, Path] = {}
        if not directory.exists():
            return found
        for entry in sorted(directory.iterdir(), key=lambda p: p.name.lower()):
            if entry.is_file() and entry.suffix.lower() in IMAGE_EXTENSIONS:
                found[entry.name] = entry
        return found

    def get_board_slot_entries(self) -> list[dict]:
        """Return custom board images plus a single '+' slot."""
        found = self._existing_disk_files(self.boards_dir)
        slots: list[dict] = []
        used_names: set[str] = set()

        for name in list(self.recent_boards):
            if name in found and name not in used_names:
                used_names.add(name)
                slots.append({
                    "key": Path(name).stem.lower(),
                    "label": Path(name).stem.replace("_", " ").title(),
                    "path": found[name],
                    "exists": True,
                    "is_add_button": False,
                })

        for name in sorted(found.keys(), key=lambda s: s.lower()):
            if name not in used_names:
                used_names.add(name)
                slots.append({
                    "key": Path(name).stem.lower(),
                    "label": Path(name).stem.replace("_", " ").title(),
                    "path": found[name],
                    "exists": True,
                    "is_add_button": False,
                })

        slots.append({
            "key": "add_custom_board",
            "label": "+",
            "path": self.boards_dir / "custom_board.png",
            "exists": False,
            "is_add_button": True,
        })
        return slots

    def get_tile_slot_entries(self, side: str) -> list[dict]:
        """Return shared tiles from assets/tiles plus a single '+' slot."""
        found = self._existing_disk_files(self.tiles_dir)
        recent = self.recent_light_tiles if side == "light" else self.recent_dark_tiles

        slots: list[dict] = []
        used_names: set[str] = set()

        for name in list(recent):
            if name in found and name not in used_names:
                used_names.add(name)
                slots.append({
                    "key": Path(name).stem.lower(),
                    "label": Path(name).stem.replace("_", " ").title(),
                    "path": found[name],
                    "exists": True,
                    "is_add_button": False,
                })

        for name in sorted(found.keys(), key=lambda s: s.lower()):
            if name not in used_names:
                used_names.add(name)
                slots.append({
                    "key": Path(name).stem.lower(),
                    "label": Path(name).stem.replace("_", " ").title(),
                    "path": found[name],
                    "exists": True,
                    "is_add_button": False,
                })

        slots.append({
            "key": f"add_{side}_tile",
            "label": "+",
            "path": self.tiles_dir / f"custom_{side}_tile.png",
            "exists": False,
            "is_add_button": True,
        })

        return slots

    def _draw_plus_slot(
        self,
        canvas: ctk.CTkCanvas,
        width: int,
        height: int,
        compact: bool = False,
    ):
        """Draw a single '+' symbol with no text label."""
        canvas.delete("all")
        canvas.create_rectangle(2, 2, width - 2, height - 2, outline="#666666", dash=(4, 2))
        cx, cy = width // 2, height // 2
        arm = 4 if compact else 7
        line_width = 2
        canvas.create_line(cx - arm, cy, cx + arm, cy, fill="#9ca3af", width=line_width)
        canvas.create_line(cx, cy - arm, cx, cy + arm, fill="#9ca3af", width=line_width)

    def _render_tile_row(self, container: ctk.CTkFrame, side: str):
        for widget in container.winfo_children():
            widget.destroy()

        slots = self.get_tile_slot_entries(side)

        for slot in slots:
            file_name = slot["path"].name
            exists = slot["exists"]
            is_add = slot["is_add_button"]
            photo_key = f"{side}:{file_name}"

            is_selected = (not is_add and exists and self.selected_item == (side, file_name))
            card = ctk.CTkFrame(
                container,
                border_width=2,
                border_color="#3b82f6" if is_selected else "#555555",
                corner_radius=5,
            )
            card.pack(side="left", padx=4, pady=2)

            canvas = ctk.CTkCanvas(
                card,
                width=TILE_PREVIEW_WIDTH,
                height=TILE_PREVIEW_HEIGHT,
                bg="#2b2b2b",
                highlightthickness=0,
                cursor="hand2",
            )
            canvas.pack(padx=4, pady=4)

            if exists:
                try:
                    img = Image.open(slot["path"]).convert("RGB")
                    img = img.resize((TILE_PREVIEW_WIDTH, TILE_PREVIEW_HEIGHT), Image.Resampling.LANCZOS)
                    photo = ImageTk.PhotoImage(img)
                    self._preview_photos[photo_key] = photo
                    canvas.create_image(TILE_PREVIEW_WIDTH // 2, TILE_PREVIEW_HEIGHT // 2, image=photo)
                    canvas.bind("<Button-1>", lambda _event, s=side, fn=file_name: self.select_item(s, fn))
                    card.bind("<Button-1>", lambda _event, s=side, fn=file_name: self.select_item(s, fn))
                    continue
                except Exception:
                    pass

            self._draw_plus_slot(canvas, TILE_PREVIEW_WIDTH, TILE_PREVIEW_HEIGHT, compact=True)
            canvas.bind("<Button-1>", lambda _event, s=side: self.add_square_tile(s))
            card.bind("<Button-1>", lambda _event, s=side: self.add_square_tile(s))

    def refresh_all_grids(self):
        for widget in self.grid_container.winfo_children():
            widget.destroy()
        self._preview_photos.clear()

        slots = self.get_board_slot_entries()

        for idx, slot in enumerate(slots):
            row_idx = idx // 3
            col_slot = idx % 3
            file_name = slot["path"].name
            exists = slot["exists"]
            is_add = slot["is_add_button"]

            is_selected = (not is_add and exists and self.selected_item == ("board", file_name))
            card = ctk.CTkFrame(
                self.grid_container,
                border_width=2,
                border_color="#3b82f6" if is_selected else "#555555",
                corner_radius=6,
            )
            card.grid(row=row_idx, column=col_slot, padx=5, pady=4, sticky="nsew")

            canvas = ctk.CTkCanvas(
                card,
                width=PREVIEW_WIDTH,
                height=PREVIEW_HEIGHT,
                bg="#2b2b2b",
                highlightthickness=0,
                cursor="hand2",
            )
            canvas.pack(padx=6, pady=6)

            if exists:
                try:
                    img = Image.open(slot["path"]).convert("RGB")
                    img = img.resize((PREVIEW_WIDTH, PREVIEW_HEIGHT), Image.Resampling.LANCZOS)
                    photo = ImageTk.PhotoImage(img)
                    self._preview_photos[f"board:{file_name}"] = photo
                    canvas.create_image(PREVIEW_WIDTH // 2, PREVIEW_HEIGHT // 2, image=photo)
                    canvas.bind("<Button-1>", lambda _event, fn=file_name: self.select_item("board", fn))
                    card.bind("<Button-1>", lambda _event, fn=file_name: self.select_item("board", fn))
                    continue
                except Exception:
                    pass

            self._draw_plus_slot(canvas, PREVIEW_WIDTH, PREVIEW_HEIGHT, compact=False)
            canvas.bind("<Button-1>", lambda _event: self.add_board_background())
            card.bind("<Button-1>", lambda _event: self.add_board_background())

        self._render_tile_row(self.dark_tiles_container, "dark")
        self._render_tile_row(self.light_tiles_container, "light")

    def select_item(self, section: str, file_name: str):
        self._set_single_selection(section, file_name)
        self.refresh_all_grids()

    def handle_add_action(self):
        """Generic Add button prioritizes Dark Square Tiles unless Light or Board is targeted."""
        if self.selected_item and self.selected_item[0] == "light":
            self.add_square_tile("light")
        elif self.selected_item and self.selected_item[0] == "board":
            self.add_board_background()
        else:
            self.add_square_tile("dark")

    def add_square_tile(self, side: str):
        side_title = "Light Square Tile" if side == "light" else "Dark Square Tile"

        self.attributes("-topmost", False)
        try:
            file_path = ctk.filedialog.askopenfilename(
                title=f"Add {side_title}",
                filetypes=[("Image Files", "*.png *.jpg *.jpeg *.bmp *.gif *.webp")],
                parent=self,
            )
        finally:
            self.attributes("-topmost", True)

        if not file_path:
            return

        src = Path(file_path)
        dest = self.tiles_dir / src.name

        if dest.exists() and src.resolve() != dest.resolve():
            if not self._confirm_dialog(
                "File Already Exists",
                f'"{src.name}" already exists. Do you want to replace it?',
            ):
                return
            dest.unlink()

        try:
            if src.resolve() != dest.resolve():
                shutil.copy2(src, dest)

            self._set_single_selection(side, dest.name)
            self._persist_all_state()
            self.refresh_all_grids()
            self._fit_window_to_content()
        except Exception as e:
            print(f"[THEME BOARDS] Tile save failed ({dest.name}): {e}")

    def add_board_background(self):
        self.attributes("-topmost", False)
        try:
            file_path = ctk.filedialog.askopenfilename(
                title="Add Custom Board Image",
                filetypes=[("Image Files", "*.png *.jpg *.jpeg *.bmp *.gif *.webp")],
                parent=self,
            )
        finally:
            self.attributes("-topmost", True)

        if not file_path:
            return

        src = Path(file_path)
        dest = self.boards_dir / src.name
        if dest.exists() and src.resolve() != dest.resolve():
            if not self._confirm_dialog(
                "File Already Exists",
                f'"{src.name}" already exists. Do you want to replace it?',
            ):
                return
            dest.unlink()

        try:
            if src.resolve() != dest.resolve():
                shutil.copy2(src, dest)
            self._set_single_selection("board", dest.name)
            self._persist_all_state()
            self.refresh_all_grids()
            self._fit_window_to_content()
        except Exception as e:
            print(f"[THEME BOARDS] Board copy failed: {e}")

    def handle_apply_action(self):
        """Apply the single highlighted selection to the board configuration."""
        if not self.selected_item:
            return

        section, file_name = self.selected_item

        if section == "dark":
            chosen_path = self.tiles_dir / file_name
            if not chosen_path.exists():
                return
            self.active_dark_tile = file_name
            self.active_board_name = None
            handle_remove_board_background(clear_tiles=False)
            self._persist_all_state()

        elif section == "light":
            chosen_path = self.tiles_dir / file_name
            if not chosen_path.exists():
                return
            self.active_light_tile = file_name
            self.active_board_name = None
            handle_remove_board_background(clear_tiles=False)
            self._persist_all_state()

        elif section == "board":
            chosen_path = self.boards_dir / file_name
            if not chosen_path.exists():
                return
            self.active_board_name = file_name
            self.active_dark_tile = None
            self.active_light_tile = None
            handle_board_background_upload(str(chosen_path))
            self._persist_all_state()

        reload_global_theme()
        self.refresh_all_grids()
        self._refresh_live_ui()

    def _refresh_live_ui(self) -> bool:
        """Refresh open ChessBoardWidget instances and workspace hooks without restarting."""
        refreshed = False

        try:
            import gui.app_state as app_state
            workspace = getattr(app_state, "workspace", None)
            if workspace is not None:
                for hook_name in ("refresh_theme", "on_theme_applied", "apply_theme", "refresh_board"):
                    hook = getattr(workspace, hook_name, None)
                    if callable(hook):
                        hook()
                        refreshed = True
                        break
        except Exception as e:
            print(f"[THEME BOARDS] Workspace refresh hook failed: {e}")

        roots = []
        if self.master is not None:
            try:
                roots.append(self.master.winfo_toplevel())
            except Exception:
                roots.append(self.master)
        roots.append(self)

        visited = set()
        stack = list(roots)
        while stack:
            widget = stack.pop()
            if widget is None or id(widget) in visited:
                continue
            visited.add(id(widget))

            if widget.__class__.__name__ == "ChessBoardWidget":
                try:
                    if hasattr(widget, "tile_cache"):
                        widget.tile_cache.clear()
                    if hasattr(widget, "image_cache"):
                        widget.image_cache.clear()
                    if hasattr(widget, "_canvas_images"):
                        widget._canvas_images.clear()
                    if hasattr(widget, "render_board"):
                        widget.render_board()
                        refreshed = True
                    popout = getattr(widget, "popout_board", None)
                    if popout is not None and hasattr(popout, "render_board"):
                        if hasattr(popout, "tile_cache"):
                            popout.tile_cache.clear()
                        if hasattr(popout, "_canvas_images"):
                            popout._canvas_images.clear()
                        popout.render_board()
                except Exception as e:
                    print(f"[THEME BOARDS] Board live refresh failed: {e}")

            try:
                stack.extend(widget.winfo_children())
            except Exception:
                pass

        return refreshed

    def handle_delete_action(self):
        """Confirm deletion via pop-out dialog, then delete the single selected asset."""
        if not self.selected_item:
            return

        section, target_name = self.selected_item
        if not self._confirm_dialog(
            "Confirm Delete",
            f'Are you sure you want to delete "{target_name}"?',
        ):
            return

        if section in ("dark", "light"):
            target_path = self.tiles_dir / target_name
            if target_name in self.recent_dark_tiles:
                self.recent_dark_tiles.remove(target_name)
            if target_name in self.recent_light_tiles:
                self.recent_light_tiles.remove(target_name)
            if self.active_dark_tile == target_name:
                self.active_dark_tile = None
            if self.active_light_tile == target_name:
                self.active_light_tile = None

        else:
            target_path = self.boards_dir / target_name
            if target_name in self.recent_boards:
                self.recent_boards.remove(target_name)
            if self.active_board_name == target_name:
                self.active_board_name = None
            try:
                handle_remove_board_background()
            except Exception as e:
                print(f"[THEME BOARDS] Clear active background failed: {e}")

        try:
            if target_path.exists() and target_path.is_file():
                target_path.unlink()
        except Exception as e:
            print(f"[THEME BOARDS] Delete failed ({target_name}): {e}")

        self.selected_item = None
        self._persist_all_state()
        self.refresh_all_grids()
        self._fit_window_to_content()