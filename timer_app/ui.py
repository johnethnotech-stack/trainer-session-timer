"""Windows of the Trainer Session Timer: start screen, setup, workspace, floating timer and reports."""
from __future__ import annotations

import os
import threading
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog

from . import APP_NAME, VERSION
from . import updater
from . import model as M
from . import importer
from . import reports
from . import workbook as WB
from .engine import EngineError
from .store import ProjectStore
from .winutil import work_area

CLOCK_FONT = ("Consolas", 26, "bold")
UI_FONT = ("Segoe UI", 10)
BOLD = ("Segoe UI", 10, "bold")
DANGER = "#b00020"
GREEN_BG = "#d9f2e3"
NEXT_BG = "#fff4c2"
GREY = "#7a7a7a"
ORANGE = "#b26a00"


def _sync_tree(tree: ttk.Treeview, items) -> None:
    """Make a tree show `items` = [(iid, text, values, tags)] while keeping the selection where possible."""
    wanted = [item[0] for item in items]
    existing = set(tree.get_children(""))
    for iid in existing - set(wanted):
        tree.delete(iid)
    for index, (iid, text, values, tags) in enumerate(items):
        if iid in existing:
            tree.item(iid, text=text, values=values, tags=tags)
        else:
            tree.insert("", index, iid=iid, text=text, values=values, tags=tags)
        tree.move(iid, "", index)


def _topic_label(topic: dict, day_name: str) -> str:
    return f"{day_name}  |  {topic['name']}"


# ============================================================ start screen
class StartWindow:
    def __init__(self, app):
        self.app = app
        root = app.root
        root.title(APP_NAME)
        root.geometry("940x500")
        root.minsize(760, 420)
        outer = ttk.Frame(root, padding=14)
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text="Training projects", font=("Segoe UI", 15, "bold")).pack(anchor="w")
        ttk.Label(outer, text="Each training programme is a project. Its records are kept in its tracking workbook.",
                  font=UI_FONT).pack(anchor="w", pady=(0, 8))

        body = ttk.Frame(outer)
        body.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(body, columns=("status", "days", "activity", "workbook"),
                                 selectmode="browse", height=12)
        self.tree.heading("#0", text="Project")
        self.tree.heading("status", text="Status")
        self.tree.heading("days", text="Days")
        self.tree.heading("activity", text="Last activity")
        self.tree.heading("workbook", text="Tracking workbook")
        self.tree.column("#0", width=230)
        self.tree.column("status", width=90, anchor="center")
        self.tree.column("days", width=60, anchor="center")
        self.tree.column("activity", width=150)
        self.tree.column("workbook", width=380)
        scroll = ttk.Scrollbar(body, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.tree.bind("<Double-1>", lambda _e: self.open_selected())

        buttons = ttk.Frame(outer)
        buttons.pack(fill="x", pady=(10, 0))
        ttk.Button(buttons, text="Continue project", command=self.open_selected).pack(side="left")
        ttk.Button(buttons, text="Open for review",
                   command=lambda: self.open_selected(readonly=True)).pack(side="left", padx=6)
        ttk.Button(buttons, text="Create New Training", command=self.create_new).pack(side="left", padx=6)
        ttk.Button(buttons, text="Archive / Restore", command=self.toggle_archive).pack(side="left", padx=6)
        ttk.Button(buttons, text="Mark completed", command=self.mark_completed).pack(side="left", padx=6)
        ttk.Button(buttons, text="Remove from list", command=self.remove_selected).pack(side="right")
        ttk.Button(buttons, text="Check for updates", command=self.check_for_updates).pack(side="right", padx=6)
        ttk.Label(buttons, text=f"Version {VERSION}", font=UI_FONT, foreground=GREY).pack(side="right", padx=6)
        self.hint = ttk.Label(outer, text="", font=UI_FONT, foreground=GREY)
        self.hint.pack(anchor="w", pady=(8, 0))
        root.protocol("WM_DELETE_WINDOW", app.quit_app)

    def refresh(self) -> None:
        entries = self.app.registry.projects()
        items = []
        for entry in entries:
            exists = os.path.exists(entry["workbook_path"])
            workbook = entry["workbook_path"] if exists else f"NOT FOUND: {entry['workbook_path']}"
            items.append((entry["project_id"], entry["name"], (
                entry.get("status", M.PROJECT_ACTIVE), entry.get("days", ""),
                entry.get("last_activity_local", ""), workbook), ("missing",) if not exists else ()))
        _sync_tree(self.tree, items)
        self.tree.tag_configure("missing", foreground=DANGER)
        self.hint.config(text="No projects yet. Click 'Create New Training' to start." if not entries else
                         "Double-click a project to continue it. Records stay in the tracking workbook.")

    def _selected(self) -> dict | None:
        selection = self.tree.selection()
        if not selection:
            messagebox.showinfo(APP_NAME, "Select a project first.", parent=self.app.root)
            return None
        return next((p for p in self.app.registry.projects() if p["project_id"] == selection[0]), None)

    def open_selected(self, readonly: bool = False) -> None:
        entry = self._selected()
        if entry is None:
            return
        if not os.path.exists(entry["workbook_path"]):
            messagebox.showwarning(APP_NAME,
                                   "The tracking workbook for this project cannot be found. It may have been "
                                   "moved or renamed. Please select it again.", parent=self.app.root)
            path = filedialog.askopenfilename(title="Find the tracking workbook",
                                              filetypes=[("Excel workbook", "*.xlsx")], parent=self.app.root)
            if not path:
                return
            entry["workbook_path"] = path
            self.app.registry.upsert(entry)
        self.app.open_project(entry["workbook_path"], readonly=readonly)

    def create_new(self) -> None:
        SetupDialog(self.app)

    def check_for_updates(self) -> None:
        UpdateDialog(self.app)

    def toggle_archive(self) -> None:
        entry = self._selected()
        if entry is None:
            return
        status = M.PROJECT_ACTIVE if entry.get("status") == M.PROJECT_ARCHIVED else M.PROJECT_ARCHIVED
        self.app.set_project_status(entry, status)

    def mark_completed(self) -> None:
        entry = self._selected()
        if entry is None:
            return
        self.app.set_project_status(entry, M.PROJECT_COMPLETED)

    def remove_selected(self) -> None:
        entry = self._selected()
        if entry is None:
            return
        if messagebox.askyesno(APP_NAME, f"Remove '{entry['name']}' from this list?\n\n"
                               "Nothing is deleted: the tracking workbook stays where it is and can be "
                               "opened again later.", parent=self.app.root):
            self.app.registry.remove(entry["project_id"])
            self.refresh()

    def hide(self) -> None:
        self.app.root.withdraw()

    def show(self) -> None:
        self.app.root.deiconify()
        self.app.root.lift()
        self.refresh()


# ============================================================ create new training
class SetupDialog(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app.root)
        self.app = app
        self.title("Create New Training")
        self.transient(app.root)
        self.geometry("880x620")
        self.imported = None
        self.previewed_path = None

        frame = ttk.Frame(self, padding=14)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(1, weight=1)
        ttk.Label(frame, text="Create New Training", font=("Segoe UI", 14, "bold")).grid(
            row=0, column=0, columnspan=3, sticky="w")

        self.name_var = tk.StringVar()
        self.schedule_var = tk.StringVar()
        self.workbook_var = tk.StringVar()

        ttk.Label(frame, text="Project name", font=BOLD).grid(row=1, column=0, sticky="w", pady=6)
        ttk.Entry(frame, textvariable=self.name_var).grid(row=1, column=1, columnspan=2, sticky="ew")

        ttk.Label(frame, text="Training Schedule", font=BOLD).grid(row=2, column=0, sticky="w", pady=6)
        ttk.Entry(frame, textvariable=self.schedule_var).grid(row=2, column=1, sticky="ew")
        ttk.Button(frame, text="Browse...", command=self.browse_schedule).grid(row=2, column=2, padx=(6, 0))

        ttk.Label(frame, text="Training Progress / Tracking Workbook", font=BOLD).grid(
            row=3, column=0, sticky="w", pady=6)
        ttk.Entry(frame, textvariable=self.workbook_var).grid(row=3, column=1, sticky="ew")
        box = ttk.Frame(frame)
        box.grid(row=3, column=2, padx=(6, 0))
        ttk.Button(box, text="Existing...", command=self.browse_workbook).pack(side="left")
        ttk.Button(box, text="New blank...", command=self.create_blank).pack(side="left", padx=(4, 0))

        ttk.Label(frame, font=UI_FONT, foreground=GREY, wraplength=820, justify="left", text=(
            "The schedule file is only read; it is never changed. The tracking workbook is where all "
            "sessions, timings and breaks are recorded. Keep it safe and do not edit it while the app is open.")
        ).grid(row=4, column=0, columnspan=3, sticky="w", pady=(4, 8))

        ttk.Button(frame, text="Preview import", command=self.preview).grid(row=5, column=0, sticky="w")
        self.summary = ttk.Label(frame, text="Choose a schedule and preview it before creating the training.",
                                 font=UI_FONT)
        self.summary.grid(row=5, column=1, columnspan=2, sticky="w")

        tree_frame = ttk.Frame(frame)
        tree_frame.grid(row=6, column=0, columnspan=3, sticky="nsew", pady=(8, 0))
        frame.rowconfigure(6, weight=1)
        self.preview_tree = ttk.Treeview(tree_frame, columns=("duration", "issue"), show="tree headings")
        self.preview_tree.heading("#0", text="Day / topic")
        self.preview_tree.heading("duration", text="Duration")
        self.preview_tree.heading("issue", text="Check")
        self.preview_tree.column("#0", width=380)
        self.preview_tree.column("duration", width=110, anchor="center")
        self.preview_tree.column("issue", width=340)
        self.preview_tree.tag_configure("problem", foreground=ORANGE)
        scroll = ttk.Scrollbar(tree_frame, orient="vertical", command=self.preview_tree.yview)
        self.preview_tree.configure(yscrollcommand=scroll.set)
        self.preview_tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

        bottom = ttk.Frame(frame)
        bottom.grid(row=7, column=0, columnspan=3, sticky="e", pady=(10, 0))
        ttk.Button(bottom, text="Cancel", command=self.destroy).pack(side="right")
        self.create_button = ttk.Button(bottom, text="Create Training", command=self.create, state="disabled")
        self.create_button.pack(side="right", padx=6)
        self.grab_set()

    def browse_schedule(self) -> None:
        path = filedialog.askopenfilename(parent=self, title="Choose the training schedule",
                                          filetypes=[("Schedules", "*.xlsx *.xlsm *.docx"), ("All files", "*.*")])
        if path:
            self.schedule_var.set(path)
            if not self.name_var.get():
                self.name_var.set(os.path.splitext(os.path.basename(path))[0])

    def browse_workbook(self) -> None:
        path = filedialog.askopenfilename(parent=self, title="Choose the tracking workbook",
                                          filetypes=[("Excel workbook", "*.xlsx")])
        if path:
            self.workbook_var.set(path)

    def create_blank(self) -> None:
        path = filedialog.asksaveasfilename(parent=self, title="Create a blank tracking workbook",
                                            defaultextension=".xlsx", filetypes=[("Excel workbook", "*.xlsx")],
                                            initialfile="Training Tracking.xlsx")
        if not path:
            return
        if os.path.exists(path):
            messagebox.showwarning(APP_NAME, "That file already exists. Choose a new name, or use 'Existing...'.",
                                   parent=self)
            return
        WB.create_blank(path)
        self.workbook_var.set(path)

    def preview(self) -> None:
        path = self.schedule_var.get().strip()
        if not path:
            messagebox.showwarning(APP_NAME, "Choose the training schedule first.", parent=self)
            return
        try:
            result = importer.read_schedule(path)
        except importer.ScheduleError as exc:
            messagebox.showerror(APP_NAME, str(exc), parent=self)
            self.imported = None
            self.create_button.config(state="disabled")
            return
        self.imported = result
        self.previewed_path = path
        self.preview_tree.delete(*self.preview_tree.get_children(""))
        for day_index, day in enumerate(result.days):
            day_id = f"day{day_index}"
            self.preview_tree.insert("", "end", iid=day_id, text=day.name, open=True)
            for topic_index, topic in enumerate(day.topics):
                duration = M.fmt_hms(topic.seconds) if topic.seconds else (topic.duration_text or "missing")
                tags = ("problem",) if topic.issue else ()
                topic_iid = f"t{day_index}_{topic_index}"
                self.preview_tree.insert(day_id, "end", iid=topic_iid, text=topic.name,
                                         values=(duration, topic.issue or "OK"), tags=tags, open=True)
                for sub_index, text in enumerate(topic.subtopics):
                    self.preview_tree.insert(topic_iid, "end", iid=f"{topic_iid}_s{sub_index}",
                                             text="Subtopic: " + text, values=("no time", "OK"))
        for issue in result.issues + result.notes:
            self.preview_tree.insert("", "end", text=issue, values=("", ""), tags=("problem",))
        self.summary.config(text=f"{len(result.days)} training day(s), {result.topic_count} topic(s), "
                                 f"{result.problem_count} item(s) to check. Topics without a duration are "
                                 f"created but cannot be started until one is set.")
        if not self.name_var.get().strip():
            self.name_var.set(os.path.splitext(os.path.basename(path))[0])
        self.create_button.config(state="normal")

    def create(self) -> None:
        name = self.name_var.get().strip()
        schedule = self.schedule_var.get().strip()
        workbook_path = self.workbook_var.get().strip()
        if not name:
            messagebox.showwarning(APP_NAME, "Enter a project name.", parent=self)
            return
        if self.imported is None or self.previewed_path != schedule:
            messagebox.showwarning(APP_NAME, "Preview the schedule before creating the training.", parent=self)
            return
        if not workbook_path:
            messagebox.showwarning(APP_NAME, "Choose or create a tracking workbook.", parent=self)
            return
        if os.path.abspath(workbook_path) == os.path.abspath(schedule):
            messagebox.showerror(APP_NAME, "The tracking workbook must be a different file from the schedule. "
                                 "The schedule is never changed.", parent=self)
            return
        try:
            if not os.path.exists(workbook_path):
                WB.create_blank(workbook_path)
            kind = WB.classify(workbook_path)
        except Exception as exc:
            messagebox.showerror(APP_NAME, f"The tracking workbook could not be opened:\n{exc}", parent=self)
            return
        if kind == "foreign":
            messagebox.showerror(APP_NAME, "That workbook already contains other data. Choose a blank workbook, "
                                 "or use 'New blank...' to create one.", parent=self)
            return
        if kind == "tracking":
            if not messagebox.askyesno(APP_NAME, "This workbook already holds records for a training project. "
                                       "It will be opened and its records kept. The schedule will not be "
                                       "imported. Continue?", parent=self):
                return
            self.app.open_project(workbook_path)
            self.destroy()
            return
        try:
            model = importer.model_from_import(self.imported, name, schedule)
            ProjectStore.create(workbook_path, model, self.app.registry.recovery_dir)
        except WB.WorkbookError as exc:
            messagebox.showerror(APP_NAME, str(exc), parent=self)
            return
        self.destroy()
        self.app.open_project(workbook_path)


# ============================================================ workspace
class WorkspaceWindow(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app.root)
        self.app = app
        self.title(APP_NAME)
        self.geometry("1100x640")
        self.minsize(900, 520)
        self.protocol("WM_DELETE_WINDOW", self.app.close_project)
        self.current_day_id: str | None = None

        header = ttk.Frame(self, padding=(12, 10, 12, 4))
        header.pack(fill="x")
        self.title_label = ttk.Label(header, font=("Segoe UI", 14, "bold"))
        self.title_label.pack(anchor="w")
        self.session_label = ttk.Label(header, font=UI_FONT)
        self.session_label.pack(anchor="w", pady=(2, 0))
        self.review_label = ttk.Label(header, text="REVIEW MODE - records are read only", foreground=DANGER,
                                      font=BOLD)

        toolbar = ttk.Frame(self, padding=(12, 4, 12, 8))
        toolbar.pack(fill="x")
        self.session_button = ttk.Button(toolbar, text="Start session", command=self.toggle_session)
        self.session_button.pack(side="left")
        self.break_button = ttk.Button(toolbar, text="Start break", command=self.toggle_break)
        self.break_button.pack(side="left", padx=6)
        ttk.Button(toolbar, text="Show floating timer", command=self.app.show_floating).pack(side="left")
        ttk.Button(toolbar, text="Reports", command=self.app.show_reports).pack(side="left", padx=6)
        ttk.Button(toolbar, text="Close project", command=self.app.close_project).pack(side="right")

        panes = ttk.Panedwindow(self, orient="horizontal")
        panes.pack(fill="both", expand=True, padx=12)

        left = ttk.LabelFrame(panes, text="Training days", padding=6)
        self.day_tree = ttk.Treeview(left, columns=("status",), show="tree headings", selectmode="browse")
        self.day_tree.heading("#0", text="Day")
        self.day_tree.heading("status", text="Status")
        self.day_tree.column("#0", width=170)
        self.day_tree.column("status", width=95, anchor="center")
        self.day_tree.tag_configure("next", background=NEXT_BG, font=BOLD)
        self.day_tree.pack(fill="both", expand=True)
        self.day_tree.bind("<<TreeviewSelect>>", self.on_day_selected)
        day_bar = ttk.Frame(left)
        day_bar.pack(fill="x", pady=(6, 0))
        ttk.Button(day_bar, text="Add day", command=self.add_day).pack(side="left")
        ttk.Button(day_bar, text="Rename", command=self.rename_day).pack(side="left", padx=4)
        ttk.Button(day_bar, text="Remove", command=self.remove_day).pack(side="left")
        panes.add(left, weight=1)

        right = ttk.LabelFrame(panes, text="Topics on the selected day", padding=6)
        self.topic_tree = ttk.Treeview(right, columns=("allocated", "actual", "remaining", "status"),
                                       show="tree headings", selectmode="browse")
        self.topic_tree.heading("#0", text="Topic")
        self.topic_tree.heading("allocated", text="Allocated")
        self.topic_tree.heading("actual", text="Actual")
        self.topic_tree.heading("remaining", text="Remaining / over")
        self.topic_tree.heading("status", text="Status")
        self.topic_tree.column("#0", width=300)
        self.topic_tree.column("allocated", width=85, anchor="center")
        self.topic_tree.column("actual", width=85, anchor="center")
        self.topic_tree.column("remaining", width=120, anchor="center")
        self.topic_tree.column("status", width=150, anchor="center")
        self.topic_tree.tag_configure("running", background=GREEN_BG)
        self.topic_tree.tag_configure("over", foreground=DANGER)
        self.topic_tree.tag_configure("done", foreground=GREY)
        self.topic_tree.tag_configure("nodur", foreground=ORANGE)
        self.topic_tree.pack(fill="both", expand=True)
        self.topic_tree.bind("<Double-1>", lambda _e: self.start_topic())
        actions = ttk.Frame(right)
        actions.pack(fill="x", pady=(6, 0))
        ttk.Button(actions, text="Select for timer", command=self.select_topic).pack(side="left")
        ttk.Button(actions, text="Start", command=self.start_topic).pack(side="left", padx=4)
        ttk.Button(actions, text="Pause", command=self.pause_topic).pack(side="left")
        ttk.Button(actions, text="Complete", command=self.complete_topic).pack(side="left", padx=4)
        ttk.Button(actions, text="Reopen", command=self.reopen_topic).pack(side="left")
        ttk.Button(actions, text="History", command=self.show_history).pack(side="left", padx=4)
        schedule = ttk.Frame(right)
        schedule.pack(fill="x", pady=(6, 0))
        ttk.Button(schedule, text="Add topic", command=self.add_topic).pack(side="left")
        ttk.Button(schedule, text="Rename", command=self.rename_topic).pack(side="left", padx=4)
        ttk.Button(schedule, text="Set duration", command=self.set_duration).pack(side="left")
        ttk.Button(schedule, text="Move up", command=lambda: self.move_topic(-1)).pack(side="left", padx=4)
        ttk.Button(schedule, text="Move down", command=lambda: self.move_topic(1)).pack(side="left")
        ttk.Button(schedule, text="Remove", command=self.remove_topic).pack(side="left", padx=4)

        self.checklist_frame = ttk.LabelFrame(right, text="Subtopics (checklist, no separate time)", padding=6)
        self.checklist_frame.pack(fill="x", pady=(8, 0))
        self.subtopic_tree = ttk.Treeview(self.checklist_frame, columns=("state",), show="tree headings",
                                          selectmode="browse", height=4)
        self.subtopic_tree.heading("#0", text="Subtopic")
        self.subtopic_tree.heading("state", text="State")
        self.subtopic_tree.column("#0", width=380)
        self.subtopic_tree.column("state", width=120, anchor="center")
        self.subtopic_tree.tag_configure("covered", foreground=GREY)
        self.subtopic_tree.pack(fill="x")
        self.subtopic_tree.bind("<Double-1>", lambda _e: self.toggle_subtopic())
        sub_bar = ttk.Frame(self.checklist_frame)
        sub_bar.pack(fill="x", pady=(6, 0))
        ttk.Button(sub_bar, text="Tick / untick", command=self.toggle_subtopic).pack(side="left")
        ttk.Button(sub_bar, text="Add subtopic", command=self.add_subtopic).pack(side="left", padx=4)
        ttk.Button(sub_bar, text="Rename", command=self.rename_subtopic).pack(side="left")
        ttk.Button(sub_bar, text="Move up", command=lambda: self.move_subtopic(-1)).pack(side="left", padx=4)
        ttk.Button(sub_bar, text="Move down", command=lambda: self.move_subtopic(1)).pack(side="left")
        ttk.Button(sub_bar, text="Remove", command=self.remove_subtopic).pack(side="left", padx=4)
        self.topic_tree.bind("<<TreeviewSelect>>", lambda _e: self.refresh_checklist())
        panes.add(right, weight=3)

        footer = ttk.Frame(self, padding=(12, 6, 12, 8))
        footer.pack(fill="x")
        self.save_label = ttk.Label(footer, font=BOLD)
        self.save_label.pack(side="left")
        ttk.Label(footer, text="Only running topic time counts as teaching time. Breaks and paused time are kept "
                  "separately.", foreground=GREY, font=UI_FONT).pack(side="right")

    # ------------------------------------------------------------ helpers
    @property
    def engine(self):
        return self.app.engine

    def _selected_topic_id(self) -> str | None:
        sel = self.topic_tree.selection()
        return sel[0] if sel else None

    def _day_for_session(self) -> str | None:
        if self.current_day_id:
            return self.current_day_id
        nxt = self.engine.next_pending_day()
        return nxt["day_id"] if nxt else None

    # ------------------------------------------------------------ session and breaks
    def toggle_session(self) -> None:
        if self.engine.active_session():
            if messagebox.askyesno(APP_NAME, "End the training session now? The running topic will be paused "
                                   "and the session recorded as ended.", parent=self):
                self.app.act(self.engine.end_session)
        else:
            day_id = self._day_for_session()
            if day_id is None:
                messagebox.showinfo(APP_NAME, "Every training day is completed. Choose a day to revisit.",
                                    parent=self)
                return
            self.app.act(self.engine.start_session, day_id)
            self.app.show_floating()

    def toggle_break(self) -> None:
        if self.engine.open_break():
            self.app.act(self.engine.end_break)
        else:
            self.app.act(self.engine.start_break)

    # ------------------------------------------------------------ topic actions
    def select_topic(self) -> None:
        tid = self._selected_topic_id()
        if tid:
            self.app.act(self.engine.select_topic, tid)

    def start_topic(self) -> None:
        tid = self._selected_topic_id()
        if tid is None:
            tid = self.engine.selected_topic_id
        if tid:
            self.app.act(self.engine.start_topic, tid)
        else:
            messagebox.showinfo(APP_NAME, "Select a topic first.", parent=self)

    def pause_topic(self) -> None:
        self.app.act(self.engine.pause, "Paused.")

    def complete_topic(self) -> None:
        tid = self._selected_topic_id()
        if not tid:
            messagebox.showinfo(APP_NAME, "Select a topic first.", parent=self)
            return
        topic = self.engine.topic(tid)
        text = f"Mark '{topic['name']}' as completed?\n\nThe next pending topic will be selected, but not started."
        missing = self.engine.uncovered_subtopics(tid)
        if missing:
            names = "\n".join(f"  - {s['name']}" for s in missing[:8])
            text = (f"{len(missing)} subtopic(s) are not ticked yet:\n{names}\n\n" + text)
        if messagebox.askyesno(APP_NAME, text, parent=self):
            self.app.act(self.engine.complete_topic, tid)

    def reopen_topic(self) -> None:
        tid = self._selected_topic_id()
        if tid:
            self.app.act(self.engine.reopen_topic, tid)

    def show_history(self) -> None:
        tid = self._selected_topic_id()
        if tid:
            TopicHistory(self.app, tid)

    # ------------------------------------------------------------ schedule editing
    def add_day(self) -> None:
        name = simpledialog.askstring(APP_NAME, "Name of the new training day:", parent=self)
        if name:
            self.app.act(self.engine.add_day, name)

    def rename_day(self) -> None:
        if not self.current_day_id:
            return
        name = simpledialog.askstring(APP_NAME, "New name for the training day:", parent=self,
                                      initialvalue=self.engine.day(self.current_day_id)["name"])
        if name:
            self.app.act(self.engine.rename_day, self.current_day_id, name)

    def remove_day(self) -> None:
        if not self.current_day_id:
            return
        day = self.engine.day(self.current_day_id)
        if messagebox.askyesno(APP_NAME, f"Remove '{day['name']}' from the schedule? Its history is kept.",
                               parent=self):
            self.app.act(self.engine.remove_day, day["day_id"])
            self.current_day_id = None

    def add_topic(self) -> None:
        if not self.current_day_id:
            messagebox.showinfo(APP_NAME, "Select a training day first.", parent=self)
            return
        name = simpledialog.askstring(APP_NAME, "Topic name:", parent=self)
        if not name:
            return
        minutes = simpledialog.askstring(APP_NAME, "Allocated time, e.g. 45 or 1h 30m.\n"
                                         "Leave blank to set it later.", parent=self)
        seconds = None
        if minutes and minutes.strip():
            seconds, problem = importer.parse_duration(minutes)
            if problem:
                messagebox.showwarning(APP_NAME, problem + ". The topic was not added.", parent=self)
                return
        self.app.act(self.engine.add_topic, self.current_day_id, name, seconds)

    def rename_topic(self) -> None:
        tid = self._selected_topic_id()
        if not tid:
            return
        name = simpledialog.askstring(APP_NAME, "New topic name:", parent=self,
                                      initialvalue=self.engine.topic(tid)["name"])
        if name:
            self.app.act(self.engine.edit_topic, tid, name)

    def set_duration(self) -> None:
        tid = self._selected_topic_id()
        if not tid:
            return
        topic = self.engine.topic(tid)
        initial = "" if topic["allocated_seconds"] is None else str(round(topic["allocated_seconds"] / 60))
        text = simpledialog.askstring(APP_NAME, "Allocated time, e.g. 45 or 1h 30m:", parent=self,
                                      initialvalue=initial)
        if not text:
            return
        seconds, problem = importer.parse_duration(text)
        if problem:
            messagebox.showwarning(APP_NAME, problem, parent=self)
            return
        self.app.act(self.engine.edit_topic, tid, None, seconds)

    def move_topic(self, direction: int) -> None:
        tid = self._selected_topic_id()
        if tid:
            self.app.act(self.engine.move_topic, tid, direction)
            self.topic_tree.selection_set(tid)

    def remove_topic(self) -> None:
        tid = self._selected_topic_id()
        if not tid:
            return
        topic = self.engine.topic(tid)
        if messagebox.askyesno(APP_NAME, f"Remove '{topic['name']}' from the schedule?\nIts history is kept.",
                               parent=self):
            self.app.act(self.engine.remove_topic, tid)

    # ------------------------------------------------------------ subtopics
    def _selected_subtopic_id(self) -> str | None:
        sel = self.subtopic_tree.selection()
        return sel[0] if sel else None

    def toggle_subtopic(self) -> None:
        sid = self._selected_subtopic_id()
        if not sid:
            messagebox.showinfo(APP_NAME, "Select a subtopic first.", parent=self)
            return
        self.app.act(self.engine.toggle_subtopic, sid)

    def add_subtopic(self) -> None:
        tid = self._selected_topic_id()
        if not tid:
            messagebox.showinfo(APP_NAME, "Select a topic first.", parent=self)
            return
        name = simpledialog.askstring(APP_NAME, "Subtopic name (it has no time of its own):", parent=self)
        if name:
            self.app.act(self.engine.add_subtopic, tid, name)

    def rename_subtopic(self) -> None:
        sid = self._selected_subtopic_id()
        if not sid:
            return
        name = simpledialog.askstring(APP_NAME, "New name for the subtopic:", parent=self,
                                      initialvalue=self.engine.subtopic(sid)["name"])
        if name:
            self.app.act(self.engine.rename_subtopic, sid, name)

    def move_subtopic(self, direction: int) -> None:
        sid = self._selected_subtopic_id()
        if sid:
            self.app.act(self.engine.move_subtopic, sid, direction)
            self.subtopic_tree.selection_set(sid)

    def remove_subtopic(self) -> None:
        sid = self._selected_subtopic_id()
        if not sid:
            return
        item = self.engine.subtopic(sid)
        if messagebox.askyesno(APP_NAME, f"Remove the subtopic '{item['name']}'? Its history is kept.",
                               parent=self):
            self.app.act(self.engine.remove_subtopic, sid)

    def refresh_checklist(self) -> None:
        e = self.engine
        tid = self._selected_topic_id()
        items = []
        if tid and e is not None:
            topic = e.topic(tid)
            self.checklist_frame.config(text=f"Subtopics of '{topic['name']}' (checklist, no separate time)")
            for s in e.subtopics_of_topic(tid):
                items.append((s["subtopic_id"], s["name"],
                              ("Covered" if s["covered"] else "To cover",),
                              ("covered",) if s["covered"] else ()))
        else:
            self.checklist_frame.config(text="Subtopics (select a topic to see its checklist)")
        _sync_tree(self.subtopic_tree, items)

    # ------------------------------------------------------------ display
    def on_day_selected(self, _event=None) -> None:
        sel = self.day_tree.selection()
        if sel and sel[0] != self.current_day_id:  # only react to real changes, or refresh loops forever
            self.current_day_id = sel[0]
            self.refresh()

    def refresh(self) -> None:
        if self.engine is None:
            return
        e = self.engine
        store = self.app.store
        self.title_label.config(text=store.model["project"]["name"])
        self.review_label.pack_forget()
        if self.app.readonly:
            self.review_label.pack(anchor="w")

        session = e.active_session()
        if session:
            day = e.day(session["day_id"])["name"]
            elapsed = M.fmt_hms(session.get("elapsed_seconds") or 0)
            brk = e.open_break()
            state = "   |   ON BREAK" if brk else ""
            self.session_label.config(text=f"Session running: {day}   |   elapsed {elapsed}{state}")
            self.session_button.config(text="End session")
        else:
            self.session_label.config(text="No session running. Choose a training day and click Start session.")
            self.session_button.config(text="Start session")
        self.break_button.config(text="End break" if e.open_break() else "Start break",
                                 state="normal" if session else "disabled")

        next_day = e.next_pending_day()
        next_id = next_day["day_id"] if next_day else None
        day_items = []
        for day in e.days():
            status = e.day_status(day["day_id"])
            tags = []
            if day["day_id"] == next_id:
                tags.append("next")
            label = day["name"] + ("  (next)" if day["day_id"] == next_id else "")
            day_items.append((day["day_id"], label, (status,), tuple(tags)))
        _sync_tree(self.day_tree, day_items)
        if not (self.current_day_id and self.day_tree.exists(self.current_day_id)) and e.days():
            self.current_day_id = next_id or e.days()[0]["day_id"]
        if self.current_day_id and self.day_tree.selection() != (self.current_day_id,):
            self.day_tree.selection_set(self.current_day_id)

        running = e.running_topic_id()
        topic_items = []
        if self.current_day_id:
            for topic in e.topics_of_day(self.current_day_id):
                tid = topic["topic_id"]
                actual = e.topic_actual(tid)
                remaining = e.remaining(tid)
                tags = []
                if remaining is None:
                    rem_text, alloc_text = "-", "NOT SET"
                    tags.append("nodur")
                else:
                    alloc_text = M.fmt_hms(topic["allocated_seconds"])
                    rem_text = M.fmt_countdown(remaining)
                    if remaining < 0:
                        tags.append("over")
                if tid == running:
                    status = "Running"
                    tags.append("running")
                elif topic["status"] == M.COMPLETED:
                    status = "Completed"
                    tags.append("done")
                elif topic["status"] == M.IN_PROGRESS:
                    status = "Paused / in progress"
                else:
                    status = "Pending"
                if topic["needs_duration"]:
                    status = "Needs duration"
                if e.selected_topic_id == tid:
                    status += "  (on timer)"
                topic_items.append((tid, topic["name"], (alloc_text, M.fmt_hms(actual), rem_text, status),
                                    tuple(tags)))
        _sync_tree(self.topic_tree, topic_items)

        text = store.status_text()
        notice = self.app.current_notice()
        if notice:
            text = f"{notice}     {text}"
        self.save_label.config(text=text, foreground=DANGER if store.dirty else "#1b5e20")
        self.refresh_checklist()


# ============================================================ topic history
class TopicHistory(tk.Toplevel):
    def __init__(self, app, topic_id: str):
        super().__init__(app.root)
        self.title("Topic history")
        self.geometry("720x420")
        topic = app.engine.topic(topic_id)
        ttk.Label(self, text=topic["name"], font=("Segoe UI", 12, "bold"), padding=(12, 10)).pack(anchor="w")
        ttk.Label(self, text="Each row is a period the topic timer ran, followed by the event history. "
                  "Earlier history is never deleted.", font=UI_FONT, padding=(12, 0)).pack(anchor="w")
        tree = ttk.Treeview(self, columns=("time", "event", "detail"), show="headings")
        for col, text, width in (("time", "Time (local)", 160), ("event", "Event", 130), ("detail", "Detail", 400)):
            tree.heading(col, text=text)
            tree.column(col, width=width)
        tree.pack(fill="both", expand=True, padx=12, pady=10)
        rows = []
        for event in app.engine.m["events"]:
            if event["topic_id"] == topic_id:
                rows.append((event["timestamp_utc"], event["local_time"], event["event_type"], event["detail"]))
        for interval in app.engine.m["intervals"]:
            if interval["topic_id"] == topic_id:
                rows.append((interval["start_utc"], M.local_clock(interval["start_utc"]), "Active period",
                             f"{M.fmt_hms(interval['duration_seconds'] or 0)} counted"
                             + ("" if interval["end_utc"] else " (running)")))
        for stamp, local, kind, detail in sorted(rows):
            tree.insert("", "end", values=(local, kind, detail))


# ============================================================ floating timer
class FloatingTimer(tk.Toplevel):
    """Compact always-on-top timer shown above the taskbar in the bottom-right corner."""

    def __init__(self, app):
        super().__init__(app.root)
        self.app = app
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.configure(bg="#eef2f7", highlightbackground="#4b6584", highlightthickness=1)
        self._drag = None
        self._choices: dict[str, str] = {}

        self.frame = tk.Frame(self, bg="#eef2f7", padx=10, pady=6)
        self.frame.pack(fill="both", expand=True)
        self.project_lbl = tk.Label(self.frame, bg="#eef2f7", fg="#4b6584", font=("Segoe UI", 8), anchor="w")
        self.project_lbl.pack(fill="x")
        self.topic_lbl = tk.Label(self.frame, bg="#eef2f7", fg="#1b2a3a", font=("Segoe UI", 10, "bold"),
                                  anchor="w")
        self.topic_lbl.pack(fill="x")
        clock_row = tk.Frame(self.frame, bg="#eef2f7")
        clock_row.pack(fill="x")
        self.clock_lbl = tk.Label(clock_row, bg="#eef2f7", fg="#1b2a3a", font=CLOCK_FONT, anchor="w")
        self.clock_lbl.pack(side="left")
        self.state_lbl = tk.Label(clock_row, bg="#eef2f7", fg="#1b2a3a", font=("Segoe UI", 9, "bold"),
                                  anchor="e", justify="right")
        self.state_lbl.pack(side="right", anchor="s")
        self.session_lbl = tk.Label(self.frame, bg="#eef2f7", fg="#4b6584", font=("Segoe UI", 8), anchor="w")
        self.session_lbl.pack(fill="x")

        self.combo = ttk.Combobox(self.frame, state="readonly", width=40)
        self.combo.pack(fill="x", pady=(4, 4))
        self.combo.bind("<<ComboboxSelected>>", self.on_combo)

        next_row = tk.Frame(self.frame, bg="#eef2f7")
        next_row.pack(fill="x", pady=(0, 4))
        self.next_lbl = tk.Label(next_row, bg="#eef2f7", fg="#1b2a3a", font=("Segoe UI", 9), anchor="w")
        self.next_lbl.pack(side="left", fill="x", expand=True)
        self.btn_tick = ttk.Button(next_row, text="Tick", width=6, command=self.tick_next_subtopic)
        self.btn_tick.pack(side="right")

        buttons = tk.Frame(self.frame, bg="#eef2f7")
        buttons.pack(fill="x")
        self.btn_toggle = ttk.Button(buttons, text="Start", width=9, command=self.toggle_topic)
        self.btn_toggle.pack(side="left")
        self.btn_complete = ttk.Button(buttons, text="Complete", width=9, command=self.complete)
        self.btn_complete.pack(side="left", padx=3)
        self.btn_break = ttk.Button(buttons, text="Break", width=7, command=self.toggle_break)
        self.btn_break.pack(side="left")
        self.btn_session = ttk.Button(buttons, text="End session", width=11, command=self.toggle_session)
        self.btn_session.pack(side="left", padx=3)
        ttk.Button(buttons, text="Workspace", width=10, command=self.app.show_workspace).pack(side="left")

        for widget in (self.frame, self.project_lbl, self.topic_lbl, self.clock_lbl, self.state_lbl,
                       self.session_lbl):
            widget.bind("<ButtonPress-1>", self._drag_start)
            widget.bind("<B1-Motion>", self._drag_move)
            widget.bind("<ButtonRelease-1>", self._drag_end)

        self.update_idletasks()
        width = max(340, min(480, int(self.winfo_screenwidth() * 0.2)))
        self.geometry(f"{width}x{self.winfo_reqheight()}")
        self.update_idletasks()
        self._place()

    # ------------------------------------------------------------ placement and dragging
    def _place(self) -> None:
        width = self.winfo_width() if self.winfo_width() > 1 else self.winfo_reqwidth()
        height = self.winfo_reqheight()
        screen_w = self.winfo_screenwidth()
        screen_h = self.winfo_screenheight()
        x = self.app.registry.get_setting("float_x")
        y = self.app.registry.get_setting("float_y")
        if not (isinstance(x, int) and isinstance(y, int) and 0 <= x <= screen_w - 80 and 0 <= y <= screen_h - 40):
            left, top, right, bottom = work_area(self)
            x, y = right - width - 12, bottom - height - 12
        self.geometry(f"+{int(x)}+{int(y)}")

    def _drag_start(self, event) -> None:
        self._drag = (event.x_root - self.winfo_x(), event.y_root - self.winfo_y())

    def _drag_move(self, event) -> None:
        if self._drag:
            self.geometry(f"+{event.x_root - self._drag[0]}+{event.y_root - self._drag[1]}")

    def _drag_end(self, _event) -> None:
        if self._drag:
            self.app.registry.set_setting("float_x", self.winfo_x())
            self.app.registry.set_setting("float_y", self.winfo_y())
        self._drag = None

    # ------------------------------------------------------------ actions
    def on_combo(self, _event=None) -> None:
        tid = self._choices.get(self.combo.get())
        if tid:
            self.app.act(self.app.engine.select_topic, tid)

    def toggle_topic(self) -> None:
        e = self.app.engine
        if e.running_topic_id():
            self.app.act(e.pause, "Paused.")
        else:
            self.app.act(e.start_topic, e.selected_topic_id)

    def complete(self) -> None:
        e = self.app.engine
        tid = e.selected_topic_id
        if not tid:
            return
        text = f"Mark '{e.topic(tid)['name']}' as completed?"
        missing = e.uncovered_subtopics(tid)
        if missing:
            text = f"{len(missing)} subtopic(s) are not ticked yet.\n\n" + text
        if messagebox.askyesno(APP_NAME, text, parent=self):
            self.app.act(e.complete_topic, tid)

    def toggle_break(self) -> None:
        e = self.app.engine
        if e.open_break():
            self.app.act(e.end_break)
        else:
            self.app.act(e.start_break)

    def toggle_session(self) -> None:
        e = self.app.engine
        if e.active_session():
            self.app.act(e.end_session)
        else:
            day = e.next_pending_day()
            if day:
                self.app.act(e.start_session, day["day_id"])

    def _current_topic_id(self) -> str | None:
        e = self.app.engine
        return e.running_topic_id() or e.selected_topic_id

    def tick_next_subtopic(self) -> None:
        e = self.app.engine
        tid = self._current_topic_id()
        if not tid:
            return
        pending = e.uncovered_subtopics(tid)
        if pending:
            self.app.act(e.toggle_subtopic, pending[0]["subtopic_id"])

    # ------------------------------------------------------------ refresh
    def _rebuild_choices(self) -> None:
        e = self.app.engine
        self._choices = {}
        for day in e.days():
            for topic in e.topics_of_day(day["day_id"]):
                self._choices[_topic_label(topic, day["name"])] = topic["topic_id"]
        current = self.combo.get()
        self.combo["values"] = list(self._choices.keys())
        if e.selected_topic_id:
            for label, tid in self._choices.items():
                if tid == e.selected_topic_id:
                    self.combo.set(label)
                    break
        elif current not in self._choices:
            self.combo.set("")

    def refresh(self) -> None:
        e = self.app.engine
        if e is None:
            return
        if list(self.combo["values"]) != list(self._choices.keys()) or not self._choices:
            self._rebuild_choices()
        store = self.app.store
        self.project_lbl.config(text=store.model["project"]["name"].upper())

        session = e.active_session()
        brk = e.open_break()
        running = e.running_topic_id()
        tid = running or e.selected_topic_id
        day_name = ""
        if session:
            day_name = e.day(session["day_id"])["name"]
        if tid:
            topic = e.topic(tid)
            day_name = day_name or e.day(topic["day_id"])["name"]
            self.topic_lbl.config(text=f"{day_name}: {topic['name']}")
            remaining = e.remaining(tid)
            if remaining is None:
                self.clock_lbl.config(text="--:--", fg="#1b2a3a")
                state = "NO DURATION"
            else:
                over = remaining < 0
                self.clock_lbl.config(text=M.fmt_countdown(remaining), fg=DANGER if over else "#1b2a3a")
                if brk:
                    state = "ON BREAK"
                elif running:
                    state = "OVERTIME" if over else "RUNNING"
                elif topic["status"] == M.COMPLETED:
                    state = "COMPLETED"
                elif topic["status"] == M.IN_PROGRESS:
                    state = "PAUSED"
                else:
                    state = "READY"
            detail = "" if remaining is None else f"  of {M.fmt_hms(topic['allocated_seconds'])}"
            self.state_lbl.config(text=state + detail)
        else:
            self.topic_lbl.config(text=day_name or "No topic selected")
            self.clock_lbl.config(text="--:--", fg="#1b2a3a")
            self.state_lbl.config(text="SELECT A TOPIC")

        if brk:
            self.clock_lbl.config(text=M.fmt_hms(brk.get("duration_seconds") or 0), fg="#4b6584")
        if session:
            session_text = f"Session {M.fmt_hms(session.get('elapsed_seconds') or 0)}"
            self.session_lbl.config(text=session_text)
            self.btn_session.config(text="End session", state="normal")
        else:
            self.session_lbl.config(text="No session running")
            self.btn_session.config(text="Start session",
                                    state="normal" if e.next_pending_day() else "disabled")
        self.btn_toggle.config(text="Pause" if running else ("Resume" if tid and e.topic(tid)["status"] ==
                                                             M.IN_PROGRESS else "Start"))
        can_run = session is not None and brk is None and tid is not None
        self.btn_toggle.config(state="normal" if can_run or running else "disabled")
        self.btn_complete.config(state="normal" if tid and session else "disabled")
        self.btn_break.config(text="End break" if brk else "Break", state="normal" if session else "disabled")
        notice = self.app.current_notice()
        if notice:
            self.state_lbl.config(text=notice[:60], fg=DANGER)
        else:
            self.state_lbl.config(fg="#1b2a3a")

        if tid:
            items = e.subtopics_of_topic(tid)
            pending = [s for s in items if not s["covered"]]
            if not items:
                self.next_lbl.config(text="No subtopics for this topic")
                self.btn_tick.config(state="disabled")
            elif pending:
                done = len(items) - len(pending)
                self.next_lbl.config(text=f"Next: {pending[0]['name'][:34]}  ({done} of {len(items)})")
                self.btn_tick.config(state="normal")
            else:
                self.next_lbl.config(text=f"All {len(items)} subtopics covered")
                self.btn_tick.config(state="disabled")
        else:
            self.next_lbl.config(text="")
            self.btn_tick.config(state="disabled")


# ============================================================ reports
class ReportsWindow(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app.root)
        self.app = app
        self.title("Reports")
        self.geometry("980x620")
        notebook = ttk.Notebook(self)
        notebook.pack(fill="both", expand=True, padx=10, pady=10)

        daily = ttk.Frame(notebook, padding=8)
        notebook.add(daily, text="Daily report")
        top = ttk.Frame(daily)
        top.pack(fill="x")
        ttk.Label(top, text="Training day:").pack(side="left")
        self.day_var = tk.StringVar()
        self.day_combo = ttk.Combobox(top, textvariable=self.day_var, state="readonly", width=30)
        self.day_combo.pack(side="left", padx=6)
        self.day_combo.bind("<<ComboboxSelected>>", lambda _e: self.refresh())
        self.daily_text = self._text(daily)

        overall = ttk.Frame(notebook, padding=8)
        notebook.add(overall, text="Overall programme")
        self.overall_text = self._text(overall)
        self.refresh()

    def _text(self, parent) -> tk.Text:
        text = tk.Text(parent, wrap="none", font=("Consolas", 10), height=24)
        text.pack(fill="both", expand=True, pady=(8, 0))
        text.configure(state="disabled")
        return text

    def _set(self, widget: tk.Text, content: str) -> None:
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", content)
        widget.configure(state="disabled")

    def refresh(self) -> None:
        e = self.app.engine
        if e is None:
            return
        days = e.days()
        self.day_combo["values"] = [d["name"] for d in days]
        if not self.day_var.get() and days:
            self.day_var.set(days[0]["name"])
        day = next((d for d in days if d["name"] == self.day_var.get()), None)
        if day:
            self._set(self.daily_text, reports.format_daily(reports.daily_summary(e, day["day_id"])))
        self._set(self.overall_text, reports.format_overall(reports.overall_summary(e)))


# ============================================================ update
class UpdateDialog(tk.Toplevel):
    """Checks GitHub only when the trainer asks. Downloads and installs only after a second click."""

    def __init__(self, app):
        super().__init__(app.root)
        self.app = app
        self.title("Check for updates")
        self.transient(app.root)
        self.geometry("620x440")
        self.info = None
        self._result = None
        self._busy = False

        frame = ttk.Frame(self, padding=14)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Check for updates", font=("Segoe UI", 14, "bold")).pack(anchor="w")
        self.status = ttk.Label(frame, text=f"You have version {VERSION}.", font=UI_FONT, wraplength=580,
                                justify="left")
        self.status.pack(anchor="w", pady=(6, 6))
        self.notes = tk.Text(frame, height=12, wrap="word", font=UI_FONT)
        self.notes.pack(fill="both", expand=True)
        self.notes.configure(state="disabled")
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(10, 0))
        self.check_button = ttk.Button(buttons, text="Check now", command=self.check)
        self.check_button.pack(side="left")
        self.install_button = ttk.Button(buttons, text="Download and install", command=self.install,
                                         state="disabled")
        self.install_button.pack(side="left", padx=6)
        ttk.Button(buttons, text="Close", command=self.destroy).pack(side="right")
        if not updater.updates_configured():
            self.status.config(text="Updates are not set up for this version yet.")
            self.check_button.config(state="disabled")
        self.grab_set()

    def _run_in_background(self, work, on_done) -> None:
        """Run `work` in a thread (so the window stays responsive), then call on_done(kind, value)."""
        self._busy = True
        result = {}

        def runner():
            try:
                result["value"] = ("ok", work())
            except Exception as exc:  # reported to the trainer by on_done
                result["value"] = ("error", exc)

        threading.Thread(target=runner, daemon=True).start()

        def poll():
            if "value" not in result:
                self.after(150, poll)
                return
            self._busy = False
            on_done(*result["value"])

        self.after(150, poll)

    def _check_failed(self, value) -> None:
        self.status.config(text=str(value) if isinstance(value, updater.UpdateError)
                           else "The update check failed. Please try again later.")
        self.check_button.config(state="normal")

    def check(self) -> None:
        if self._busy:
            return
        self.status.config(text="Checking GitHub for a newer version...")
        self.check_button.config(state="disabled")
        self.install_button.config(state="disabled")

        def done(kind, value):
            if kind == "error":
                self._check_failed(value)
            else:
                self._received(value)

        self._run_in_background(updater.check_latest, done)

    def _received(self, info) -> None:
        self.info = info
        self.check_button.config(state="normal")
        self.notes.configure(state="normal")
        self.notes.delete("1.0", "end")
        if info is None:
            self.status.config(text=f"You have the latest version ({VERSION}).")
        else:
            self.status.config(text=f"Version {info['version']} is available. You have {VERSION}. "
                                    "Click 'Download and install' to update. Your records are kept.")
            self.notes.insert("1.0", info["notes"] or "No release notes were written for this version.")
            self.install_button.config(state="normal")
        self.notes.configure(state="disabled")

    def install(self) -> None:
        if self.info is None or self._busy:
            return
        if not messagebox.askyesno(APP_NAME, "The app will save the current project, close, install the new "
                                   "version and start again. Continue?", parent=self):
            return
        info = self.info
        self.install_button.config(state="disabled")
        self.check_button.config(state="disabled")
        self.status.config(text="Downloading the new version...")

        def done(kind, value):
            if kind == "error":
                self.status.config(text=str(value) if isinstance(value, updater.UpdateError)
                                   else "The download failed. Please try again later.")
                self.install_button.config(state="normal")
                self.check_button.config(state="normal")
            else:
                self._start_installer(value)

        self._run_in_background(lambda: updater.download_installer(info), done)

    def _start_installer(self, path: str) -> None:
        # Save and close the project first, so the installer can replace the program files.
        if self.app.store is not None and not self.app.close_project(ask=True):
            self.status.config(text="The update was cancelled because the project was not closed.")
            self.install_button.config(state="normal")
            self.check_button.config(state="normal")
            return
        updater.start_installer(path)
        self.app.root.destroy()


# ============================================================ time alarm
class AlarmWindow(tk.Toplevel):
    """Stays on top until the trainer presses Snooze (one minute) or Stop."""

    def __init__(self, app, message: str, controller):
        super().__init__(app.root)
        self.app = app
        self.controller = controller
        self.title("Time alert")
        self.attributes("-topmost", True)
        self.resizable(False, False)
        self.protocol("WM_DELETE_WINDOW", self._stop)
        frame = ttk.Frame(self, padding=18)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="TIME ALERT", font=("Segoe UI", 11, "bold"), foreground=DANGER).pack(anchor="w")
        ttk.Label(frame, text=message, font=("Segoe UI", 13, "bold"), wraplength=460,
                  justify="left").pack(anchor="w", pady=(6, 4))
        ttk.Label(frame, text="The alarm keeps ringing until you press Snooze or Stop.",
                  font=UI_FONT, foreground=GREY).pack(anchor="w")
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(14, 0))
        ttk.Button(buttons, text="Snooze 1 minute", command=self._snooze).pack(side="left")
        ttk.Button(buttons, text="Stop", command=self._stop).pack(side="right")
        self.update_idletasks()
        screen_w, screen_h = self.winfo_screenwidth(), self.winfo_screenheight()
        width, height = self.winfo_reqwidth(), self.winfo_reqheight()
        self.geometry(f"+{(screen_w - width) // 2}+{max(40, (screen_h - height) // 3)}")

    def show(self) -> None:
        self.deiconify()
        self.attributes("-topmost", True)
        self.lift()
        self.bell()

    def hide(self) -> None:
        self.withdraw()

    def _snooze(self) -> None:
        self.controller.snooze()

    def _stop(self) -> None:
        self.app.stop_alarm()
