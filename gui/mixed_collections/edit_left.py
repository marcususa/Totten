from tkinter import ttk
import customtkinter as ctk
import gui.app_state as state
from core.constants import THEME
from gui.mixed_collections.edit_constants import ToolTip
from gui.scrollbar_theme import create_ttk_scrollbar


class EditLeftMixin:
    """Handles left column UI: game table, horizontal online account strips, and time-control filters."""

    def _save_cc_account(self):
        username = self.entry_cc_username.get().strip()
        if not username:
            return
        self.cc_saved_username = username
        self.save_account_to_disk("chess_com", username)

        self.cc_input_row.grid_remove()
        self.btn_cc_quick.configure(text=username)
        self.cc_active_row.grid(row=0, column=1, sticky="ew")

    def _edit_cc_account(self):
        self.cc_active_row.grid_remove()
        self.entry_cc_username.delete(0, "end")
        if self.cc_saved_username:
            self.entry_cc_username.insert(0, self.cc_saved_username)
        self.cc_input_row.grid(row=0, column=1, sticky="ew")
        self.entry_cc_username.focus_set()

    def _save_lich_account(self):
        username = self.entry_lich_username.get().strip()
        if not username:
            return
        self.lich_saved_username = username
        self.save_account_to_disk("lichess", username)

        self.lich_input_row.grid_remove()
        self.btn_lich_quick.configure(text=username)
        self.lich_active_row.grid(row=0, column=1, sticky="ew")

    def _edit_lich_account(self):
        self.lich_active_row.grid_remove()
        self.entry_lich_username.delete(0, "end")
        if self.lich_saved_username:
            self.entry_lich_username.insert(0, self.lich_saved_username)
        self.lich_input_row.grid(row=0, column=1, sticky="ew")
        self.entry_lich_username.focus_set()

    def _build_left_column(self):
        btn_text_color = self._theme_color("text_primary", "text_secondary")

        left_box = ctk.CTkFrame(
            self,
            fg_color=THEME["bg_panel"],
            corner_radius=8,
            border_color=THEME["border_color"],
            border_width=2,
        )
        left_box.grid(row=0, column=0, sticky="nsew", padx=(8, 4), pady=8)

        left_box.grid_rowconfigure(0, weight=20)
        left_box.grid_rowconfigure(1, weight=0)
        left_box.grid_columnconfigure(0, weight=1)

        # Top Half: Game Table View
        self.tree_frame = ctk.CTkFrame(left_box, fg_color="transparent")
        self.tree_frame.grid(row=0, column=0, sticky="nsew", padx=6, pady=(6, 2))
        self.tree_frame.grid_rowconfigure(0, weight=1)
        self.tree_frame.grid_columnconfigure(0, weight=1)

        self.col_tree = ttk.Treeview(
            self.tree_frame,
            columns=("no", "white", "black", "result"),
            show="headings",
            selectmode="browse",
            takefocus=False,
            style="Borderless.Treeview",
        )
        self.col_tree.heading("no", text="No.")
        self.col_tree.heading("white", text="White Player", anchor="w")
        self.col_tree.heading("black", text="Black Player", anchor="w")
        self.col_tree.heading("result", text="Res")

        self.col_tree.column("no", width=35, anchor="center")
        self.col_tree.column("white", width=160, anchor="w")
        self.col_tree.column("black", width=160, anchor="w")
        self.col_tree.column("result", width=45, anchor="center")

        self.col_tree.bind("<<TreeviewSelect>>", self._on_tree_select)
        self.col_tree.bind("<Double-1>", self._on_tree_double_click)

        col_scroll = create_ttk_scrollbar(self.tree_frame, orient="vertical", command=self.col_tree.yview)
        self.col_tree.configure(yscrollcommand=col_scroll.set)

        self.col_tree.grid(row=0, column=0, sticky="nsew")
        col_scroll.grid(row=0, column=1, sticky="ns", padx=(2, 0))

        # Bottom Half: Compact Horizontal Toolbar Strip for Online Accounts
        account_box = ctk.CTkFrame(
            left_box,
            fg_color=THEME["bg_surface"],
            corner_radius=8,
            border_color=THEME["border_color"],
            border_width=2,
        )
        account_box.grid(row=1, column=0, sticky="ew", padx=6, pady=(2, 6))
        account_box.grid_columnconfigure(0, weight=1)

        # ------------------- Row 0: Chess.com Strip -------------------
        cc_row = ctk.CTkFrame(account_box, fg_color="transparent")
        cc_row.grid(row=0, column=0, sticky="ew", padx=8, pady=(6, 3))
        cc_row.grid_columnconfigure(0, minsize=86)
        cc_row.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            cc_row,
            text="Chess.com",
            font=("Arial", 12, "bold"),
            text_color=btn_text_color,
            anchor="w",
        ).grid(row=0, column=0, sticky="w", padx=(0, 6))

        # Chess.com Input State (Entry + Save)
        self.cc_input_row = ctk.CTkFrame(cc_row, fg_color="transparent")
        self.cc_input_row.grid_columnconfigure(0, weight=1)

        self.entry_cc_username = ctk.CTkEntry(
            self.cc_input_row,
            placeholder_text="Chess.com username...",
            height=26,
            font=("Arial", 12),
        )
        self._apply_entry_theme(self.entry_cc_username)
        self.entry_cc_username.bind("<Return>", lambda e: self._save_cc_account())
        self.entry_cc_username.grid(row=0, column=0, sticky="ew", padx=(0, 4))

        btn_cc_save = ctk.CTkButton(
            self.cc_input_row,
            text="Save",
            height=26,
            width=64,
            fg_color=THEME["btn_initial"],
            hover_color=THEME["btn_hover"],
            text_color=btn_text_color,
            font=("Arial", 11, "bold"),
            command=self._save_cc_account,
        )
        self._apply_button_theme(btn_cc_save)
        btn_cc_save.grid(row=0, column=1, sticky="e")

        # Chess.com Active State (Username Quick-Fetch + 100 Batch + Edit)
        self.cc_active_row = ctk.CTkFrame(cc_row, fg_color="transparent")
        self.cc_active_row.grid_columnconfigure(0, weight=1)

        self.btn_cc_quick = ctk.CTkButton(
            self.cc_active_row,
            text="",
            height=26,
            fg_color=THEME["btn_initial"],
            hover_color=THEME["btn_hover"],
            text_color=btn_text_color,
            font=("Arial", 11, "bold"),
            anchor="center",
            command=self._quick_fetch_cc_last,
        )
        self._apply_button_theme(self.btn_cc_quick)
        self.btn_cc_quick.grid(row=0, column=0, sticky="ew", padx=(0, 4))

        btn_cc_100 = ctk.CTkButton(
            self.cc_active_row,
            text="100",
            width=48,
            height=26,
            fg_color=THEME["btn_initial"],
            hover_color=THEME["btn_hover"],
            text_color=btn_text_color,
            font=("Arial", 11, "bold"),
            command=self._batch_cc_download,
        )
        self._apply_button_theme(btn_cc_100)
        btn_cc_100.grid(row=0, column=1, padx=(0, 4))

        btn_cc_edit = ctk.CTkButton(
            self.cc_active_row,
            text="✎",
            width=26,
            height=26,
            fg_color=THEME["btn_initial"],
            hover_color=THEME["btn_hover"],
            text_color=btn_text_color,
            font=("Arial", 11, "bold"),
            command=self._edit_cc_account,
        )
        self._apply_button_theme(btn_cc_edit)
        btn_cc_edit.grid(row=0, column=2)
        ToolTip(btn_cc_edit, "Change Chess.com username")

        # ------------------- Row 1: Lichess.org Strip -------------------
        lich_row = ctk.CTkFrame(account_box, fg_color="transparent")
        lich_row.grid(row=1, column=0, sticky="ew", padx=8, pady=(3, 4))
        lich_row.grid_columnconfigure(0, minsize=86)
        lich_row.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            lich_row,
            text="Lichess.org",
            font=("Arial", 12, "bold"),
            text_color=btn_text_color,
            anchor="w",
        ).grid(row=0, column=0, sticky="w", padx=(0, 6))

        # Lichess Input State (Entry + Save)
        self.lich_input_row = ctk.CTkFrame(lich_row, fg_color="transparent")
        self.lich_input_row.grid_columnconfigure(0, weight=1)

        self.entry_lich_username = ctk.CTkEntry(
            self.lich_input_row,
            placeholder_text="Lichess username...",
            height=26,
            font=("Arial", 12),
        )
        self._apply_entry_theme(self.entry_lich_username)
        self.entry_lich_username.bind("<Return>", lambda e: self._save_lich_account())
        self.entry_lich_username.grid(row=0, column=0, sticky="ew", padx=(0, 4))

        btn_lich_save = ctk.CTkButton(
            self.lich_input_row,
            text="Save",
            height=26,
            width=64,
            fg_color=THEME["btn_initial"],
            hover_color=THEME["btn_hover"],
            text_color=btn_text_color,
            font=("Arial", 11, "bold"),
            command=self._save_lich_account,
        )
        self._apply_button_theme(btn_lich_save)
        btn_lich_save.grid(row=0, column=1, sticky="e")

        # Lichess Active State (Username Quick-Fetch + 100 Batch + Edit)
        self.lich_active_row = ctk.CTkFrame(lich_row, fg_color="transparent")
        self.lich_active_row.grid_columnconfigure(0, weight=1)

        self.btn_lich_quick = ctk.CTkButton(
            self.lich_active_row,
            text="",
            height=26,
            fg_color=THEME["btn_initial"],
            hover_color=THEME["btn_hover"],
            text_color=btn_text_color,
            font=("Arial", 11, "bold"),
            anchor="center",
            command=self._quick_fetch_lich_last,
        )
        self._apply_button_theme(self.btn_lich_quick)
        self.btn_lich_quick.grid(row=0, column=0, sticky="ew", padx=(0, 4))

        btn_lich_100 = ctk.CTkButton(
            self.lich_active_row,
            text="100",
            width=48,
            height=26,
            fg_color=THEME["btn_initial"],
            hover_color=THEME["btn_hover"],
            text_color=btn_text_color,
            font=("Arial", 11, "bold"),
            command=self._batch_lich_download,
        )
        self._apply_button_theme(btn_lich_100)
        btn_lich_100.grid(row=0, column=1, padx=(0, 4))

        btn_lich_edit = ctk.CTkButton(
            self.lich_active_row,
            text="✎",
            width=26,
            height=26,
            fg_color=THEME["btn_initial"],
            hover_color=THEME["btn_hover"],
            text_color=btn_text_color,
            font=("Arial", 11, "bold"),
            command=self._edit_lich_account,
        )
        self._apply_button_theme(btn_lich_edit)
        btn_lich_edit.grid(row=0, column=2)
        ToolTip(btn_lich_edit, "Change Lichess username")

        # Divider between account rows and shared filter bar
        ctk.CTkFrame(account_box, fg_color=THEME["divider"], height=1).grid(
            row=2, column=0, sticky="ew", padx=8, pady=(2, 2)
        )

        # ------------------- Row 3: Shared Time-Control Filters + Help Tooltip -------------------
        filter_bar = ctk.CTkFrame(account_box, fg_color="transparent")
        filter_bar.grid(row=3, column=0, sticky="ew", padx=8, pady=(2, 6))
        filter_bar.grid_columnconfigure(4, weight=1)

        self.filter_vars = {}
        self.filter_checkboxes = {}
        for col_idx, mode in enumerate(("Blitz", "Rapid", "Standard", "All")):
            var = ctk.BooleanVar(value=self.cc_filters.get(mode, mode == "All"))
            chk = ctk.CTkCheckBox(
                filter_bar,
                text=mode,
                variable=var,
                font=("Arial", 11, "bold"),
                checkbox_width=14,
                checkbox_height=14,
                border_width=1,
                corner_radius=2,
                command=lambda m=mode: self._toggle_shared_filter(m),
            )
            self._apply_checkbox_theme(chk)
            chk.grid(row=0, column=col_idx, sticky="w", padx=(0, 10))
            self.filter_vars[mode] = var
            self.filter_checkboxes[mode] = chk

        help_badge = ctk.CTkLabel(
            filter_bar,
            text="?",
            width=20,
            height=20,
            corner_radius=10,
            fg_color=THEME["btn_initial"],
            text_color=btn_text_color,
            font=("Arial", 11, "bold"),
        )
        help_badge.grid(row=0, column=5, sticky="e")
        ToolTip(
            help_badge,
            "1) Type username and press Save (or Enter).\n"
            "2) Click Username to fetch your last game played.\n"
            "3) Select specific time controls or 'All' and click 100.",
        )

        # Activate initial visibility state per platform
        if getattr(self, "cc_saved_username", None):
            self.btn_cc_quick.configure(text=self.cc_saved_username)
            self.cc_active_row.grid(row=0, column=1, sticky="ew")
        else:
            self.cc_input_row.grid(row=0, column=1, sticky="ew")

        if getattr(self, "lich_saved_username", None):
            self.btn_lich_quick.configure(text=self.lich_saved_username)
            self.lich_active_row.grid(row=0, column=1, sticky="ew")
        else:
            self.lich_input_row.grid(row=0, column=1, sticky="ew")

    def _on_tree_select(self, event):
        pass

    def _on_tree_double_click(self, event):
        item_id = self.col_tree.identify_row(event.y)
        if not item_id or not hasattr(self, "tree_map") or item_id not in self.tree_map:
            return

        children = self.col_tree.get_children()
        all_file_games = []
        selected_index = 0

        for idx, child_id in enumerate(children):
            if child_id in self.tree_map:
                game_obj, source_path = self.tree_map[child_id]
                all_file_games.append(game_obj)
                if child_id == item_id:
                    selected_index = idx

        game, source_data = self.tree_map[item_id]

        state.mixed_state["active_index"] = selected_index
        state.mixed_state["active_games"] = all_file_games
        state.mixed_state["active_focus"] = game
        state.mixed_state["current_filename"] = source_data

        top_level = self.winfo_toplevel()
        if hasattr(top_level, "show_workspace"):
            top_level.show_workspace(
                "mixed_analysis",
                initial_games=all_file_games,
                filename=source_data,
                active_focus=game,
                active_index=selected_index,
            )
        else:
            print("[DEBUG] Error: top_level window has no show_workspace method.")
