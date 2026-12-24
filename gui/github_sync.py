import threading
import tkinter as tk
from tkinter import messagebox
from pathlib import Path

import customtkinter as ctk

from core.constants import THEME
from core.github_sync import (
    GitSyncError,
    configure_sync_remote,
    inspect_repository,
    sync_repository,
)


ROOT_DIR = Path(__file__).resolve().parent.parent


def open_github_sync_dialog(parent):
    window = ctk.CTkToplevel(parent)
    window.title("Sync to GitHub")
    window.geometry("760x650")
    window.minsize(620, 560)
    window.transient(parent)
    window.grab_set()

    panel_color = THEME.get("bg_panel", "#172134")
    surface_color = THEME.get("bg_surface", "#1e293b")
    text_color = THEME.get("text_primary", "#cbd5e1")
    muted_color = THEME.get("text_secondary", "#94a3b8")

    container = ctk.CTkFrame(window, fg_color=panel_color)
    container.pack(fill="both", expand=True, padx=16, pady=16)

    ctk.CTkLabel(
        container,
        text="Sync this Totten repository",
        font=("Arial", 20, "bold"),
        text_color=text_color,
    ).pack(anchor="w", padx=12, pady=(12, 4))

    ctk.CTkLabel(
        container,
        text=(
            "Create an empty repository on GitHub, then enter its HTTPS or SSH URL below. "
            "Git uses your existing credential manager or SSH key; Totten will not ask for your password."
        ),
        wraplength=690,
        justify="left",
        text_color=muted_color,
    ).pack(anchor="w", padx=12, pady=(0, 10))

    remote_row = ctk.CTkFrame(container, fg_color="transparent")
    remote_row.pack(fill="x", padx=12, pady=(0, 10))
    remote_entry = ctk.CTkEntry(
        remote_row,
        placeholder_text="https://github.com/username/repository.git",
    )
    remote_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
    save_button = ctk.CTkButton(remote_row, text="Save destination", width=140)
    save_button.pack(side="right")

    summary_label = ctk.CTkLabel(
        container,
        text="",
        justify="left",
        anchor="w",
        wraplength=690,
        text_color=text_color,
    )
    summary_label.pack(fill="x", padx=12, pady=(0, 8))

    preview = ctk.CTkTextbox(container, height=235, wrap="word", fg_color=surface_color)
    preview.pack(fill="both", expand=True, padx=12, pady=(0, 8))
    preview.configure(state="disabled")

    ctk.CTkLabel(
        container,
        text=(
            "Review the file list: sync commits all non-ignored changes, rebases local commits on the "
            "destination branch, then pushes. Tracked catalog/PGN/preferences files may contain personal data."
        ),
        wraplength=690,
        justify="left",
        text_color=muted_color,
    ).pack(anchor="w", padx=12, pady=(0, 8))

    message_entry = ctk.CTkEntry(container, placeholder_text="Commit message")
    message_entry.insert(0, "Sync changes from Totten")
    message_entry.pack(fill="x", padx=12, pady=(0, 10))

    button_row = ctk.CTkFrame(container, fg_color="transparent")
    button_row.pack(fill="x", padx=12, pady=(0, 12))
    sync_button = ctk.CTkButton(button_row, text="Sync to GitHub", state="disabled")
    sync_button.pack(side="left")
    close_button = ctk.CTkButton(button_row, text="Close", command=window.destroy)
    close_button.pack(side="right")

    current_status = {"value": None}
    busy = {"value": False}

    def refresh():
        try:
            status = inspect_repository(ROOT_DIR)
            current_status["value"] = status
            lines = [
                f"Repository: {status.repo_root}",
                f"Branch to sync: {status.branch}",
                f"Destination: {status.remote_url or 'Not configured'}",
            ]
            if status.ahead is not None and status.behind is not None:
                lines.append(
                    f"Compared with last fetched destination state: {status.ahead} local commit(s) ahead, "
                    f"{status.behind} commit(s) behind."
                )
            lines.append(f"Uncommitted or untracked changes: {len(status.changes)}")
            if status.changes:
                file_list = "\n".join(f"  {path}" for path in status.changes)
            else:
                file_list = "  (none)"
            preview.configure(state="normal")
            preview.delete("1.0", "end")
            preview.insert("1.0", "\n".join(lines) + "\n\nFiles to include:\n" + file_list)
            preview.configure(state="disabled")
            sync_button.configure(state="normal" if status.remote_url and not busy["value"] else "disabled")
            summary_label.configure(text="Destination saved." if status.remote_url else "Set a destination to enable sync.")
            save_button.configure(state="disabled" if busy["value"] else "normal")
        except GitSyncError as error:
            current_status["value"] = None
            preview.configure(state="normal")
            preview.delete("1.0", "end")
            preview.insert("1.0", str(error))
            preview.configure(state="disabled")
            sync_button.configure(state="disabled")
            save_button.configure(state="disabled")
            summary_label.configure(text="Git repository unavailable.")

    def save_remote():
        url = remote_entry.get().strip()
        status = current_status["value"]
        if status is None:
            return
        if status.remote_url and not messagebox.askyesno(
            "Change GitHub destination?",
            f"Replace the current destination {status.remote_url} with the URL entered here?",
            parent=window,
        ):
            return
        try:
            configure_sync_remote(ROOT_DIR, url)
            remote_entry.delete(0, "end")
            refresh()
        except GitSyncError as error:
            messagebox.showerror("GitHub destination", str(error), parent=window)

    def close_dialog():
        if not busy["value"]:
            window.destroy()

    def sync_now():
        status = current_status["value"]
        if status is None or not status.remote_url or busy["value"]:
            return

        confirmation = (
            f"Sync branch '{status.branch}' to {status.remote_url}?\n\n"
            f"This will commit {len(status.changes)} listed local change(s), if any, and push local commits. "
            "GitHub will receive the files shown in the preview. Make sure the destination is yours and "
            "that the files contain nothing you do not want to publish."
        )
        if not messagebox.askyesno("Confirm GitHub sync", confirmation, parent=window):
            return

        commit_message = message_entry.get().strip()
        expected_changes = status.changes
        busy["value"] = True
        sync_button.configure(state="disabled")
        save_button.configure(state="disabled")
        close_button.configure(state="disabled")
        summary_label.configure(text="Syncing with GitHub…")

        def do_sync():
            try:
                result = sync_repository(ROOT_DIR, commit_message, expected_changes)
                error = None
            except Exception as sync_error:
                result = None
                error = str(sync_error)

            def finish():
                busy["value"] = False
                close_button.configure(state="normal")
                refresh()
                if error:
                    summary_label.configure(text=f"Sync failed: {error}")
                else:
                    summary_label.configure(text=result)

            try:
                window.after(0, finish)
            except tk.TclError:
                pass

        threading.Thread(target=do_sync, daemon=True).start()

    save_button.configure(command=save_remote)
    sync_button.configure(command=sync_now)
    window.protocol("WM_DELETE_WINDOW", close_dialog)
    refresh()