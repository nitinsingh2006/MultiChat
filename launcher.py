#!/usr/bin/env python3
"""MultiChat — Cross-platform isolated Claude.ai & ChatGPT.com launcher GUI.

Zero external dependencies — Python 3.9+ standard library (tkinter) only.
"""

from __future__ import annotations

import platform
import sys
import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Dict, Optional

from core import (
    APP_NAME,
    MAX_PROFILES,
    MIN_PROFILES,
    RAM_WARNING_THRESHOLD,
    WM_CLASS,
    Profile,
    ProfileManager,
    infer_browser_name,
)

# Dark theme palette (clean slate charcoal with warm Claude & teal ChatGPT accents)
BG_APP = "#0F1320"
BG_CARD = "#171C2E"
BG_CARD_ACTIVE = "#1B2238"
BG_INPUT = "#0E1220"
BG_TOOLBAR = "#131828"
BORDER = "#262E48"

FG_PRIMARY = "#F1F5F9"
FG_SECONDARY = "#94A3B8"
FG_MUTED = "#64748B"

ACCENT_CLAUDE = "#D96B43"
ACCENT_CLAUDE_HOVER = "#E67B53"
ACCENT_CHATGPT = "#10A37F"
ACCENT_CHATGPT_HOVER = "#14B88F"
ACCENT_PRIMARY = "#4F46E5"
ACCENT_PRIMARY_HOVER = "#6366F1"
ACCENT_DANGER = "#DC2626"
ACCENT_DANGER_HOVER = "#EF4444"
ACCENT_STOP = "#B45309"
ACCENT_STOP_HOVER = "#D97706"
STATUS_RUNNING = "#34D399"
STATUS_STOPPED = "#64748B"
BTN_NEUTRAL = "#232B42"
BTN_NEUTRAL_HOVER = "#2E3856"

POLL_INTERVAL_MS = 1500
ASSETS_DIR = Path(__file__).resolve().parent / "assets"


def _make_button(
    parent: tk.Misc,
    text: str,
    command,
    bg: str = BTN_NEUTRAL,
    hover_bg: str = BTN_NEUTRAL_HOVER,
    fg: str = FG_PRIMARY,
    padx: int = 12,
    pady: int = 6,
    font_size: int = 9,
    bold: bool = False,
) -> tk.Button:
    weight = "bold" if bold else "normal"
    btn = tk.Button(
        parent,
        text=text,
        command=command,
        bg=bg,
        fg=fg,
        activebackground=hover_bg,
        activeforeground=fg,
        disabledforeground=FG_MUTED,
        relief="flat",
        bd=0,
        highlightthickness=0,
        cursor="hand2",
        padx=padx,
        pady=pady,
        font=("TkDefaultFont", font_size, weight),
    )

    def _on_enter(_event):
        if str(btn["state"]) != "disabled":
            btn.configure(bg=hover_bg)

    def _on_leave(_event):
        if str(btn["state"]) != "disabled":
            btn.configure(bg=bg)

    btn.bind("<Enter>", _on_enter)
    btn.bind("<Leave>", _on_leave)
    return btn


class ScratchpadDialog:
    """Lightweight local Notes / Prompt Scratchpad for copying context across profiles."""

    def __init__(self, parent: tk.Tk, manager: ProfileManager, status_cb) -> None:
        self.parent = parent
        self.manager = manager
        self.status_cb = status_cb
        self.window: Optional[tk.Toplevel] = None
        self.text_widget: Optional[tk.Text] = None

    def show(self) -> None:
        if self.window is not None and self.window.winfo_exists():
            self.window.lift()
            self.window.focus_set()
            return

        win = tk.Toplevel(self.parent)
        win.title(f"{APP_NAME} — Prompt Scratchpad")
        win.geometry("560x380")
        win.minsize(420, 260)
        win.configure(bg=BG_APP)
        win.transient(self.parent)
        self.window = win

        header = tk.Frame(win, bg=BG_TOOLBAR, padx=14, pady=10)
        header.pack(fill="x")
        tk.Label(
            header,
            text="Local Notes / Prompt Scratchpad",
            bg=BG_TOOLBAR,
            fg=FG_PRIMARY,
            font=("TkDefaultFont", 11, "bold"),
        ).pack(side="left")
        tk.Label(
            header,
            text="Stored locally only",
            bg=BG_TOOLBAR,
            fg=FG_MUTED,
            font=("TkDefaultFont", 8),
        ).pack(side="right")

        footer = tk.Frame(win, bg=BG_APP, padx=14, pady=10)
        footer.pack(side="bottom", fill="x")

        _make_button(footer, "Save", self.save, bg=ACCENT_PRIMARY, hover_bg=ACCENT_PRIMARY_HOVER, bold=True).pack(
            side="left", padx=(0, 8)
        )
        _make_button(footer, "Copy All", self.copy_all).pack(side="left", padx=(0, 8))
        _make_button(footer, "Clear", self.clear_text).pack(side="left")
        _make_button(footer, "Close", self.close).pack(side="right")

        body = tk.Frame(win, bg=BG_APP, padx=14, pady=10)
        body.pack(fill="both", expand=True)

        text = tk.Text(
            body,
            bg=BG_INPUT,
            fg=FG_PRIMARY,
            insertbackground=FG_PRIMARY,
            relief="flat",
            bd=0,
            highlightthickness=1,
            highlightbackground=BORDER,
            highlightcolor=ACCENT_PRIMARY,
            wrap="word",
            padx=10,
            pady=10,
            font=("TkFixedFont", 10),
        )
        text.pack(fill="both", expand=True)
        text.insert("1.0", self.manager.load_scratchpad())
        self.text_widget = text

        win.protocol("WM_DELETE_WINDOW", self.close)

    def _current_text(self) -> str:
        if self.text_widget is None or not self.text_widget.winfo_exists():
            return ""
        return self.text_widget.get("1.0", "end-1c")

    def save(self) -> None:
        try:
            self.manager.save_scratchpad(self._current_text())
            self.status_cb("Scratchpad saved locally.")
        except OSError as exc:
            messagebox.showerror(APP_NAME, f"Could not save scratchpad:\n{exc}", parent=self.window)

    def copy_all(self) -> None:
        content = self._current_text()
        self.parent.clipboard_clear()
        self.parent.clipboard_append(content)
        self.parent.update_idletasks()
        self.status_cb("Scratchpad copied to clipboard.")

    def clear_text(self) -> None:
        if self.text_widget is None or not self.text_widget.winfo_exists():
            return
        if not self._current_text().strip():
            return
        if messagebox.askyesno(APP_NAME, "Clear all text in the local scratchpad?", parent=self.window):
            self.text_widget.delete("1.0", "end")
            self.save()

    def close(self) -> None:
        if self.window is not None and self.window.winfo_exists():
            try:
                self.manager.save_scratchpad(self._current_text())
            except OSError:
                pass
            self.window.destroy()
        self.window = None
        self.text_widget = None


class ProfileRow:
    """Visual card representing one isolated profile in the main list."""

    def __init__(self, parent: tk.Misc, profile: Profile, app: "MultiChatApp") -> None:
        self.profile_id = profile.id
        self.app = app
        self.label_var = tk.StringVar(value=profile.label)

        self.frame = tk.Frame(
            parent,
            bg=BG_CARD,
            highlightthickness=1,
            highlightbackground=BORDER,
            padx=14,
            pady=12,
        )
        self.frame.pack(fill="x", padx=2, pady=5)

        # Left column: status indicator + editable label
        left = tk.Frame(self.frame, bg=BG_CARD)
        left.pack(side="left", fill="x", expand=True, padx=(0, 12))

        top_line = tk.Frame(left, bg=BG_CARD)
        top_line.pack(fill="x", anchor="w")

        self.index_label = tk.Label(
            top_line,
            text=f"#{profile.id}",
            bg=BG_CARD,
            fg=FG_MUTED,
            font=("TkDefaultFont", 8, "bold"),
        )
        self.index_label.pack(side="left", padx=(0, 8))

        self.status_label = tk.Label(
            top_line,
            text="○ Stopped",
            bg=BG_CARD,
            fg=STATUS_STOPPED,
            font=("TkDefaultFont", 8, "bold"),
        )
        self.status_label.pack(side="left")

        self.entry = tk.Entry(
            left,
            textvariable=self.label_var,
            bg=BG_INPUT,
            fg=FG_PRIMARY,
            insertbackground=FG_PRIMARY,
            relief="flat",
            bd=0,
            highlightthickness=1,
            highlightbackground=BORDER,
            highlightcolor=ACCENT_PRIMARY,
            font=("TkDefaultFont", 10),
        )
        self.entry.pack(fill="x", pady=(6, 0), ipady=5)
        self.entry.bind("<Return>", self._commit_label)
        self.entry.bind("<FocusOut>", self._commit_label)

        # Right column: action buttons
        actions = tk.Frame(self.frame, bg=BG_CARD)
        actions.pack(side="right")

        self.claude_btn = _make_button(
            actions,
            "Claude",
            lambda: self.app.launch_profile(self.profile_id, "claude"),
            bg=ACCENT_CLAUDE,
            hover_bg=ACCENT_CLAUDE_HOVER,
            bold=True,
            padx=12,
        )
        self.claude_btn.pack(side="left", padx=(0, 6))

        self.chatgpt_btn = _make_button(
            actions,
            "ChatGPT",
            lambda: self.app.launch_profile(self.profile_id, "chatgpt"),
            bg=ACCENT_CHATGPT,
            hover_bg=ACCENT_CHATGPT_HOVER,
            bold=True,
            padx=12,
        )
        self.chatgpt_btn.pack(side="left", padx=(0, 6))

        self.stop_btn = _make_button(
            actions,
            "Stop",
            lambda: self.app.stop_profile(self.profile_id),
            bg=ACCENT_STOP,
            hover_bg=ACCENT_STOP_HOVER,
            bold=True,
            padx=10,
        )
        self.stop_btn.pack(side="left", padx=(0, 6))

        self.cache_btn = _make_button(
            actions,
            "Clear Cache",
            lambda: self.app.clear_cache(self.profile_id),
            padx=10,
        )
        self.cache_btn.pack(side="left", padx=(0, 6))

        self.reset_btn = _make_button(
            actions,
            "Reset",
            lambda: self.app.reset_profile(self.profile_id),
            bg="#3A1E24",
            hover_bg=ACCENT_DANGER_HOVER,
            fg="#FCA5A5",
            padx=10,
        )
        self.reset_btn.pack(side="left")

    def _commit_label(self, _event=None) -> None:
        self.app.save_label(self.profile_id, self.label_var.get())

    def set_running(self, running: bool) -> None:
        bg = BG_CARD_ACTIVE if running else BG_CARD
        self.frame.configure(bg=bg, highlightbackground=STATUS_RUNNING if running else BORDER)
        for child in self.frame.winfo_children():
            if isinstance(child, tk.Frame):
                child.configure(bg=bg)
                for sub in child.winfo_children():
                    if isinstance(sub, (tk.Frame, tk.Label)):
                        sub.configure(bg=bg)
                    if isinstance(sub, tk.Frame):
                        for inner in sub.winfo_children():
                            if isinstance(inner, tk.Label):
                                inner.configure(bg=bg)

        if running:
            self.status_label.configure(text="● Running", fg=STATUS_RUNNING)
            self.stop_btn.configure(state="normal", bg=ACCENT_STOP)
            self.cache_btn.configure(state="disabled")
            self.reset_btn.configure(state="disabled")
        else:
            self.status_label.configure(text="○ Stopped", fg=STATUS_STOPPED)
            self.stop_btn.configure(state="disabled", bg=BTN_NEUTRAL)
            self.cache_btn.configure(state="normal")
            self.reset_btn.configure(state="normal")


class MultiChatApp:
    """Main Tkinter desktop application for MultiChat."""

    def __init__(self, root: tk.Tk, manager: Optional[ProfileManager] = None) -> None:
        self.root = root
        self.manager = manager or ProfileManager()
        self._async_queue = queue.Queue()
        self._async_pending = 0
        self.rows: Dict[int, ProfileRow] = {}
        self.icon_photo: Optional[tk.PhotoImage] = None
        self.status_var = tk.StringVar(value="Ready")
        self.count_var = tk.StringVar(value=str(len(self.manager.config.profiles)))
        self.browser_var = tk.StringVar(value="")
        self._poll_job: Optional[str] = None
        self.scratchpad = ScratchpadDialog(self.root, self.manager, self.set_status)

        self._configure_window()
        self._build_ui()
        self._update_browser_indicator()
        self._rebuild_rows()
        self._refresh_statuses()
        self._schedule_poll()

    def _configure_window(self) -> None:
        self.root.title(APP_NAME)
        self.root.geometry("820x580")
        self.root.minsize(720, 440)
        self.root.configure(bg=BG_APP)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        # Configure clean ttk styling for Spinbox / Scrollbar
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure(
            "Vertical.TScrollbar",
            background=BTN_NEUTRAL,
            troughcolor=BG_APP,
            bordercolor=BG_APP,
            arrowcolor=FG_SECONDARY,
        )

        # Apply bundled custom icons
        ico_path = ASSETS_DIR / "icon.ico"
        png_path = ASSETS_DIR / "icon.png"
        if platform.system().lower() == "windows" and ico_path.exists():
            try:
                self.root.iconbitmap(default=str(ico_path))
            except tk.TclError:
                pass
        if png_path.exists():
            try:
                self.icon_photo = tk.PhotoImage(file=str(png_path))
                self.root.iconphoto(True, self.icon_photo)
            except tk.TclError:
                self.icon_photo = None

    def _build_ui(self) -> None:
        # Header
        header = tk.Frame(self.root, bg=BG_TOOLBAR, padx=20, pady=16)
        header.pack(fill="x")

        title_block = tk.Frame(header, bg=BG_TOOLBAR)
        title_block.pack(side="left")

        tk.Label(
            title_block,
            text=APP_NAME,
            bg=BG_TOOLBAR,
            fg=FG_PRIMARY,
            font=("TkDefaultFont", 18, "bold"),
        ).pack(anchor="w")
        tk.Label(
            title_block,
            text="Isolated Claude.ai & ChatGPT.com workspace launcher",
            bg=BG_TOOLBAR,
            fg=FG_SECONDARY,
            font=("TkDefaultFont", 9),
        ).pack(anchor="w", pady=(2, 0))

        browser_block = tk.Frame(header, bg=BG_TOOLBAR)
        browser_block.pack(side="right")

        self.browser_label = tk.Label(
            browser_block,
            textvariable=self.browser_var,
            bg=BG_CARD,
            fg=FG_SECONDARY,
            font=("TkDefaultFont", 9),
            padx=10,
            pady=5,
        )
        self.browser_label.pack(side="left", padx=(0, 6))

        self.pick_browser_btn = _make_button(
            browser_block,
            "Select Browser",
            self._pick_browser,
            bg=ACCENT_PRIMARY,
            hover_bg=ACCENT_PRIMARY_HOVER,
            font_size=8,
            padx=10,
            pady=5,
        )
        # Shown automatically when no supported browser is detected.

        tk.Frame(self.root, bg=BORDER, height=1).pack(fill="x")

        # Controls toolbar
        toolbar = tk.Frame(self.root, bg=BG_APP, padx=20, pady=12)
        toolbar.pack(fill="x")

        left_ctrl = tk.Frame(toolbar, bg=BG_APP)
        left_ctrl.pack(side="left")

        tk.Label(
            left_ctrl,
            text="Profiles:",
            bg=BG_APP,
            fg=FG_SECONDARY,
            font=("TkDefaultFont", 9, "bold"),
        ).pack(side="left", padx=(0, 8))

        self.spinbox = tk.Spinbox(
            left_ctrl,
            from_=MIN_PROFILES,
            to=MAX_PROFILES,
            width=4,
            textvariable=self.count_var,
            bg=BG_INPUT,
            fg=FG_PRIMARY,
            buttonbackground=BTN_NEUTRAL,
            insertbackground=FG_PRIMARY,
            relief="flat",
            bd=0,
            highlightthickness=1,
            highlightbackground=BORDER,
            highlightcolor=ACCENT_PRIMARY,
            font=("TkDefaultFont", 10),
        )
        self.spinbox.pack(side="left", padx=(0, 8), ipady=3)

        _make_button(
            left_ctrl,
            "Sync",
            self._sync_profiles,
            bg=ACCENT_PRIMARY,
            hover_bg=ACCENT_PRIMARY_HOVER,
            bold=True,
            padx=12,
        ).pack(side="left")

        right_ctrl = tk.Frame(toolbar, bg=BG_APP)
        right_ctrl.pack(side="right")

        _make_button(
            right_ctrl,
            "Notes",
            self.scratchpad.show,
            padx=12,
        ).pack(side="left", padx=(0, 8))

        self.stop_all_btn = _make_button(
            right_ctrl,
            "Stop All",
            self._stop_all,
            bg=ACCENT_DANGER,
            hover_bg=ACCENT_DANGER_HOVER,
            bold=True,
            padx=12,
        )
        self.stop_all_btn.pack(side="left")

        # Scrollable profile list container
        list_outer = tk.Frame(self.root, bg=BG_APP, padx=18)
        list_outer.pack(fill="both", expand=True)

        self.canvas = tk.Canvas(list_outer, bg=BG_APP, highlightthickness=0, bd=0)
        self.scrollbar = ttk.Scrollbar(list_outer, orient="vertical", command=self.canvas.yview)
        self.list_frame = tk.Frame(self.canvas, bg=BG_APP)

        self.list_frame.bind(
            "<Configure>",
            lambda _e: self.canvas.configure(scrollregion=self.canvas.bbox("all")),
        )
        self._canvas_window = self.canvas.create_window((0, 0), window=self.list_frame, anchor="nw")
        self.canvas.bind(
            "<Configure>",
            lambda e: self.canvas.itemconfigure(self._canvas_window, width=e.width),
        )
        self.canvas.configure(yscrollcommand=self.scrollbar.set)

        self.canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar.pack(side="right", fill="y", padx=(4, 0))

        # Mouse wheel scrolling (Linux / macOS / Windows)
        self.root.bind_all("<MouseWheel>", self._on_mousewheel)
        self.root.bind_all("<Button-4>", lambda _e: self.canvas.yview_scroll(-1, "units"))
        self.root.bind_all("<Button-5>", lambda _e: self.canvas.yview_scroll(1, "units"))

        # Footer
        tk.Frame(self.root, bg=BORDER, height=1).pack(fill="x", pady=(8, 0))
        footer = tk.Frame(self.root, bg=BG_TOOLBAR, padx=20, pady=9)
        footer.pack(fill="x")

        tk.Label(
            footer,
            textvariable=self.status_var,
            bg=BG_TOOLBAR,
            fg=FG_SECONDARY,
            font=("TkDefaultFont", 8),
        ).pack(side="left")

        tk.Label(
            footer,
            text="Local session isolation only • Cloud chats stay separate per account",
            bg=BG_TOOLBAR,
            fg=FG_MUTED,
            font=("TkDefaultFont", 8),
        ).pack(side="right")

    def _on_mousewheel(self, event) -> None:
        if self.canvas.winfo_exists():
            delta = int(-1 * (event.delta / 120)) if event.delta else 0
            if delta:
                self.canvas.yview_scroll(delta, "units")

    def set_status(self, message: str) -> None:
        self.status_var.set(message)

    def _update_browser_indicator(self) -> None:
        browser = self.manager.get_browser()
        if browser is not None:
            self.browser_var.set(f"Browser: {browser.name}")
            self.browser_label.configure(fg=STATUS_RUNNING)
            self.pick_browser_btn.pack_forget()
        else:
            self.browser_var.set("No browser detected")
            self.browser_label.configure(fg="#FBBF24")
            self.pick_browser_btn.pack(side="left")

    def _pick_browser(self) -> None:
        filetypes = [("Executable", "*.exe")] if platform.system().lower() == "windows" else [("All files", "*")]
        chosen = filedialog.askopenfilename(
            title=f"Select Chromium Browser for {APP_NAME}",
            filetypes=filetypes,
            parent=self.root,
        )
        if not chosen:
            return
        self.manager.set_browser_path(chosen)
        self._update_browser_indicator()
        self.set_status(f"Browser set to {infer_browser_name(chosen)}.")

    def _commit_all_labels(self) -> None:
        for pid, row in self.rows.items():
            self.save_label(pid, row.label_var.get(), quiet=True)

    def save_label(self, profile_id: int, raw_label: str, quiet: bool = False) -> None:
        try:
            current = self.manager.get_profile(profile_id)
            if current is None:
                return
            cleaned = self.manager.set_profile_label(profile_id, raw_label)
            if profile_id in self.rows and self.rows[profile_id].label_var.get() != cleaned:
                self.rows[profile_id].label_var.set(cleaned)
            if not quiet and cleaned != current.label:
                self.set_status(f"Renamed profile #{profile_id} to {cleaned}.")
        except OSError as exc:
            messagebox.showerror(APP_NAME, f"Could not save profile label:\n{exc}", parent=self.root)

    def _rebuild_rows(self) -> None:
        for child in self.list_frame.winfo_children():
            child.destroy()
        self.rows.clear()
        for profile in self.manager.config.profiles:
            self.rows[profile.id] = ProfileRow(self.list_frame, profile, self)
        self.count_var.set(str(len(self.manager.config.profiles)))
        self.set_status(f"Ready • {len(self.manager.config.profiles)} profile(s)")

    def _sync_profiles(self) -> None:
        self._commit_all_labels()
        try:
            requested = int(self.count_var.get().strip())
        except ValueError:
            messagebox.showwarning(
                APP_NAME,
                f"Please enter a number between {MIN_PROFILES} and {MAX_PROFILES}.",
                parent=self.root,
            )
            self.count_var.set(str(len(self.manager.config.profiles)))
            return

        clamped = max(MIN_PROFILES, min(MAX_PROFILES, requested))
        if requested != clamped:
            self.count_var.set(str(clamped))

        self.manager.sync_profile_count(clamped)
        self._rebuild_rows()
        self._refresh_statuses()
        self.set_status(f"Synced {clamped} profile(s).")

    def launch_profile(self, profile_id: int, service: str) -> None:
        self._commit_all_labels()

        browser = self.manager.get_browser()
        if browser is None:
            choose = messagebox.askyesno(
                APP_NAME,
                "No supported Chromium browser was auto-detected.\n\n"
                "Please install Google Chrome, Brave, Chromium, or Microsoft Edge.\n"
                "Would you like to select a browser executable manually?",
                parent=self.root,
            )
            if choose:
                self._pick_browser()
                browser = self.manager.get_browser()
            if browser is None:
                return

        running_ids = self.manager.running_profile_ids()
        if profile_id not in running_ids and len(running_ids) >= RAM_WARNING_THRESHOLD:
            proceed = messagebox.askyesno(
                APP_NAME,
                f"You already have {len(running_ids)} profiles running.\n\n"
                "Each isolated browser window uses extra RAM. Launch another profile anyway?",
                parent=self.root,
            )
            if not proceed:
                return

        row = self.rows.get(profile_id)
        if row:
            for button in (row.claude_btn, row.chatgpt_btn):
                if button.winfo_exists():
                    button.configure(state="disabled")
        self.set_status(f"Launching profile #{profile_id}…")

        def _done(result, err: Optional[Exception]) -> None:
            if row:
                for button in (row.claude_btn, row.chatgpt_btn):
                    if button.winfo_exists():
                        button.configure(state="normal")
            if err is not None:
                messagebox.showerror(APP_NAME, f"Could not launch profile #{profile_id}:\n{err}", parent=self.root)
                self.set_status(f"Could not launch profile #{profile_id}.")
            elif not result.ok:
                messagebox.showerror(APP_NAME, result.message, parent=self.root)
                self.set_status(result.message)
            else:
                self.set_status(result.message)
            self._refresh_statuses()

        self._run_async(lambda: self.manager.launch(profile_id, service), _done)

    def _drain_async_queue(self) -> None:
        while True:
            try:
                on_done, result, err = self._async_queue.get_nowait()
            except queue.Empty:
                break
            self._async_pending = max(0, self._async_pending - 1)
            on_done(result, err)
        if self._async_pending > 0:
            try:
                self.root.after(25, self._drain_async_queue)
            except tk.TclError:
                pass

    def _run_async(self, work, on_done) -> None:
        """Run blocking *work* off the Tkinter main thread and deliver *on_done(result, exc)* via queue."""
        self._async_pending += 1
        if self._async_pending == 1:
            try:
                self.root.after(25, self._drain_async_queue)
            except tk.TclError:
                pass

        def _worker() -> None:
            result = None
            err: Optional[Exception] = None
            try:
                result = work()
            except Exception as exc:  # noqa: BLE001
                err = exc
            self._async_queue.put((on_done, result, err))

        threading.Thread(target=_worker, daemon=True).start()

    def stop_profile(self, profile_id: int) -> None:
        profile = self.manager.get_profile(profile_id)
        name = profile.label if profile else f"Profile {profile_id}"
        row = self.rows.get(profile_id)
        if row and row.stop_btn.winfo_exists():
            row.stop_btn.configure(state="disabled", bg=BTN_NEUTRAL)
        self.set_status(f"Stopping {name}…")

        def _done(stopped: Optional[bool], err: Optional[Exception]) -> None:
            if err is not None:
                messagebox.showerror(APP_NAME, f"Could not stop {name}:\n{err}", parent=self.root)
            else:
                self.set_status(f"Stopped {name}." if stopped else f"{name} is already stopped.")
            self._refresh_statuses()

        self._run_async(lambda: self.manager.stop_profile(profile_id), _done)

    def _stop_all(self) -> None:
        running = self.manager.running_profile_ids()
        if not running:
            self.set_status("No profiles are currently running.")
            return
        self.stop_all_btn.configure(state="disabled", bg=BTN_NEUTRAL, text="Stopping…")
        self.set_status(f"Stopping {len(running)} running profile(s)…")
        self._run_async(self.manager.stop_all, lambda count, _err: self._on_stop_all_done(count or 0))

    def _on_stop_all_done(self, count: int) -> None:
        if self.stop_all_btn.winfo_exists():
            self.stop_all_btn.configure(text="Stop All")
        self.set_status(f"Stopped {count} running profile(s).")
        self._refresh_statuses()

    def clear_cache(self, profile_id: int) -> None:
        profile = self.manager.get_profile(profile_id)
        name = profile.label if profile else f"Profile {profile_id}"
        if self.manager.is_running(profile_id):
            messagebox.showwarning(APP_NAME, f"Please stop {name} before clearing cache.", parent=self.root)
            return
        self.set_status(f"Clearing cache for {name}…")

        def _done(removed: Optional[int], err: Optional[Exception]) -> None:
            if isinstance(err, RuntimeError):
                messagebox.showwarning(APP_NAME, str(err), parent=self.root)
                return
            if err is not None:
                messagebox.showerror(APP_NAME, f"Failed to clear cache for {name}:\n{err}", parent=self.root)
                return
            if removed:
                self.set_status(f"Cleared cache for {name} (logins kept intact).")
            else:
                self.set_status(f"Cache is already clean for {name}.")

        self._run_async(lambda: self.manager.clear_cache(profile_id), _done)

    def reset_profile(self, profile_id: int) -> None:
        profile = self.manager.get_profile(profile_id)
        name = profile.label if profile else f"Profile {profile_id}"
        if self.manager.is_running(profile_id):
            messagebox.showwarning(APP_NAME, f"Please stop {name} before resetting it.", parent=self.root)
            return

        confirm = messagebox.askyesno(
            APP_NAME,
            f"Reset '{name}'?\n\n"
            "This deletes all saved logins, cookies, and browser data for this profile only. "
            "Other profiles will not be affected.",
            icon="warning",
            parent=self.root,
        )
        if not confirm:
            return

        self.set_status(f"Resetting {name}…")

        def _done(_res: object, err: Optional[Exception]) -> None:
            if err is not None:
                messagebox.showerror(APP_NAME, f"Could not reset {name}:\n{err}", parent=self.root)
                return
            self.set_status(f"Reset complete for {name}.")

        self._run_async(lambda: self.manager.reset_profile(profile_id), _done)

    def _refresh_statuses(self) -> None:
        running_ids = set(self.manager.running_profile_ids())
        for pid, row in self.rows.items():
            row.set_running(pid in running_ids)
        if running_ids:
            self.stop_all_btn.configure(state="normal", bg=ACCENT_DANGER)
        else:
            self.stop_all_btn.configure(state="disabled", bg=BTN_NEUTRAL)

    def _schedule_poll(self) -> None:
        self._poll_job = self.root.after(POLL_INTERVAL_MS, self._poll)

    def _poll(self) -> None:
        self._refresh_statuses()
        self._schedule_poll()

    def _on_close(self) -> None:
        self._commit_all_labels()
        running = self.manager.running_profile_ids()
        if running:
            answer = messagebox.askyesnocancel(
                APP_NAME,
                f"{len(running)} profile(s) are still running.\n\n"
                "Yes — Stop all profiles cleanly and quit\n"
                "No — Leave them running and quit\n"
                "Cancel — Return to MultiChat",
                parent=self.root,
            )
            if answer is None:
                return
            if answer is True:
                self.stop_all_btn.configure(state="disabled", bg=BTN_NEUTRAL, text="Stopping…")
                self.set_status(f"Stopping {len(running)} running profile(s) before exit…")
                self._run_async(self.manager.stop_all, lambda _res, _err: self._finalize_close())
                return
        self._finalize_close()

    def _finalize_close(self) -> None:
        if self._poll_job is not None:
            try:
                self.root.after_cancel(self._poll_job)
            except tk.TclError:
                pass
        try:
            self.root.destroy()
        except tk.TclError:
            pass


def main() -> int:
    try:
        root = tk.Tk(className=WM_CLASS)
    except tk.TclError as exc:
        print(f"Error: Unable to start {APP_NAME} GUI ({exc}).", file=sys.stderr)
        return 1
    MultiChatApp(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
