"""Application controller: owns the Tk root, the open project and the one-second clock."""
from __future__ import annotations

import logging
import os
import time
import tkinter as tk
from tkinter import ttk, messagebox
from types import SimpleNamespace

from . import APP_NAME
from . import model as M
from . import ui
from .alarm import AlarmController
from .engine import EngineError, TimerEngine
from .registry import Registry, default_data_dir
from .store import ProjectStore
from .winutil import enable_dpi_awareness
from .workbook import WorkbookError

HEARTBEAT_SECONDS = 15   # how often timing is saved while a session is open
RETRY_SECONDS = 10       # how often a workbook that could not be saved is retried
NOTICE_SECONDS = 20      # how long a notice (for example "Paused: computer was asleep") stays visible
ALERT_BEFORE_END_SECONDS = 120  # the alarm starts when this much allocated time is left

log = logging.getLogger("trainer_timer")


class App:
    def __init__(self):
        enable_dpi_awareness()
        self.root = tk.Tk()
        style = ttk.Style(self.root)
        for theme in ("vista", "clam"):
            if theme in style.theme_names():
                style.theme_use(theme)
                break
        self.registry = Registry()
        self.store: ProjectStore | None = None
        self.engine: TimerEngine | None = None
        self.readonly = False
        self.workspace: ui.WorkspaceWindow | None = None
        self.floating: ui.FloatingTimer | None = None
        self.reports: ui.ReportsWindow | None = None
        self._notice: str | None = None
        self._notice_until = 0.0
        self._last_heartbeat = 0.0
        self._last_retry = 0.0
        self._alerted: set = set()  # (topic_id, threshold) pairs already announced this session
        self.alarm = None           # the ringing alarm, if any (controller and window)
        self.root.report_callback_exception = self._on_tk_error
        self.start = ui.StartWindow(self)
        self.start.refresh()
        self.root.after(1000, self._tick)

    # ------------------------------------------------------------ notices and errors
    def notify(self, message: str) -> None:
        self._notice = message
        self._notice_until = time.monotonic() + NOTICE_SECONDS

    def current_notice(self) -> str | None:
        if self._notice and time.monotonic() < self._notice_until:
            return self._notice
        return None

    def _on_tk_error(self, exc_type, exc, tb) -> None:
        log.error("Unexpected error", exc_info=(exc_type, exc, tb))
        messagebox.showerror(APP_NAME, f"Something unexpected happened:\n{exc}\n\n"
                             "Your saved records are safe. Details were written to the app log.")

    # ------------------------------------------------------------ opening and closing
    def _parent(self):
        return self.workspace if self.workspace is not None and self.workspace.winfo_exists() else self.root

    def open_project(self, path: str, readonly: bool = False) -> bool:
        if self.store is not None and not self.close_project(ask=True):
            return False
        try:
            store = ProjectStore.open(path, self.registry.recovery_dir)
        except WorkbookError as exc:
            messagebox.showerror(APP_NAME, str(exc), parent=self.root)
            return False
        except Exception as exc:
            messagebox.showerror(APP_NAME, f"The tracking workbook could not be opened:\n{exc}", parent=self.root)
            return False

        if not readonly:
            pending = store.pending_recovery()
            if pending:
                if messagebox.askyesno(APP_NAME, "Some changes from an earlier run were not saved to the workbook "
                                       "(it was probably open in Excel, or the app stopped unexpectedly).\n\n"
                                       "Restore them now?", parent=self.root):
                    store.restore_recovery(pending)
                else:
                    store.discard_recovery()

        self.store = store
        self.engine = TimerEngine(store)
        self.readonly = readonly
        self._alerted = set()
        if not readonly:
            messages = self.engine.recover_after_interruption()
            if messages:
                self.notify("Previous session was interrupted. Times were kept up to the last saved moment.")
            if self.engine.active_session() is not None:
                resume = messagebox.askyesno(
                    APP_NAME, "A training session was still open.\n\n"
                    "Yes = resume it (topics stay paused until you click Start).\n"
                    "No = end it now.", parent=self.root)
                if not resume:
                    self.act(self.engine.end_session)
        self._register()
        self.start.hide()
        self.workspace = ui.WorkspaceWindow(self)
        self.workspace.protocol("WM_DELETE_WINDOW", self.close_project)
        if self.engine.active_session() is not None and not readonly:
            self.show_floating()
        self.refresh_views()
        return True

    def _register(self) -> None:
        if self.store is None:
            return
        project = self.store.model["project"]
        now = M.utc_now()
        self.registry.upsert({
            "project_id": project["project_id"],
            "name": project["name"],
            "workbook_path": self.store.path,
            "schedule_path": project.get("schedule_file") or "",
            "status": project.get("status") or M.PROJECT_ACTIVE,
            "days": sum(1 for d in self.store.model["days"] if not d["removed"]),
            "last_activity": now,
            "last_activity_local": M.parse_utc(now).astimezone().strftime("%d %b %Y %H:%M"),
        })

    def close_project(self, ask: bool = True) -> bool:
        if self.store is None:
            return True
        if not self.readonly and self.engine is not None:
            try:
                self.engine.suspend_for_close()
            except Exception:
                log.exception("Could not pause cleanly when closing")
        self.store.retry()
        if self.store.dirty and ask:
            if not messagebox.askyesno(
                    APP_NAME, "Some changes are not saved to the tracking workbook yet (it may be open in "
                    "Excel). They are kept in a recovery file and will be restored next time.\n\nClose anyway?",
                    parent=self.root):
                return False
        self._register()
        self.stop_alarm()
        for window in (self.floating, self.reports, self.workspace):
            if window is not None:
                try:
                    window.destroy()
                except tk.TclError:
                    pass
        self.floating = self.reports = self.workspace = None
        self.store = None
        self.engine = None
        self.readonly = False
        self.start.show()
        return True

    def quit_app(self) -> None:
        if self.close_project(ask=True):
            self.root.destroy()

    def set_project_status(self, entry: dict, status: str) -> None:
        entry["status"] = status
        self.registry.upsert(entry)
        try:
            if os.path.exists(entry["workbook_path"]):
                store = ProjectStore.open(entry["workbook_path"], self.registry.recovery_dir)
                if not store.set_project_status(status):
                    messagebox.showwarning(APP_NAME, "The status was changed, but the tracking workbook could not "
                                           "be saved. It will be saved when the workbook is free.", parent=self.root)
        except Exception as exc:
            messagebox.showwarning(APP_NAME, f"The status could not be written to the workbook:\n{exc}",
                                   parent=self.root)
        self.start.refresh()

    # ------------------------------------------------------------ actions
    def act(self, fn, *args, **kwargs):
        """Run a timer or schedule action, showing a friendly message if it is not allowed right now."""
        if self.readonly:
            messagebox.showinfo(APP_NAME, "This project is open for review only. Records cannot be changed.",
                                parent=self._parent())
            return None
        result = None
        try:
            result = fn(*args, **kwargs)
        except EngineError as exc:
            messagebox.showwarning(APP_NAME, str(exc), parent=self._parent())
        self.refresh_views()
        return result

    def show_workspace(self) -> None:
        if self.workspace is None or not self.workspace.winfo_exists():
            if self.store is not None:
                self.workspace = ui.WorkspaceWindow(self)
                self.workspace.protocol("WM_DELETE_WINDOW", self.close_project)
        if self.workspace is not None:
            self.workspace.deiconify()
            self.workspace.lift()
            self.workspace.refresh()

    def show_floating(self) -> None:
        if self.engine is None:
            return
        try:
            alive = self.floating is not None and self.floating.winfo_exists()
        except tk.TclError:
            alive = False
        if not alive:
            self.floating = ui.FloatingTimer(self)
        self.floating.lift()
        self.floating.refresh()

    def show_reports(self) -> None:
        if self.engine is None:
            return
        try:
            alive = self.reports is not None and self.reports.winfo_exists()
        except tk.TclError:
            alive = False
        if not alive:
            self.reports = ui.ReportsWindow(self)
        self.reports.lift()
        self.reports.refresh()

    def refresh_views(self) -> None:
        for view in (self.workspace, self.floating, self.reports):
            if view is None:
                continue
            try:
                if view.winfo_exists():
                    view.refresh()
            except tk.TclError:
                pass

    # ------------------------------------------------------------ time alerts
    def _check_time_alerts(self) -> None:
        """One short sound, not a long alarm: at 2 minutes left and when the allocated time runs out."""
        if self.readonly or self.engine is None:
            return
        topic_id = self.engine.running_topic_id()
        if topic_id is None:
            return
        remaining = self.engine.remaining(topic_id)
        if remaining is None:
            return
        for threshold, label in ((ALERT_BEFORE_END_SECONDS, "two minutes left"), (0, "time is up")):
            key = (topic_id, threshold)
            if key in self._alerted:
                continue
            if remaining <= threshold:
                self._alerted.add(key)
                self._raise_alarm(f"{self.engine.topic(topic_id)['name']}: {label}.")
                break

    def _raise_alarm(self, message: str) -> None:
        """Start the repeating alarm. It rings until the trainer presses Snooze or Stop."""
        if self.alarm is not None:
            return  # one alarm at a time; the next alert follows when this one is dealt with
        controller = AlarmController(scheduler=self.root.after, cancel=self.root.after_cancel)
        window = ui.AlarmWindow(self, message, controller)
        controller.on_show = window.show
        controller.on_hide = window.hide
        self.alarm = SimpleNamespace(controller=controller, window=window)
        self.notify(message)
        controller.start()

    def stop_alarm(self) -> None:
        if self.alarm is None:
            return
        self.alarm.controller.stop()
        try:
            self.alarm.window.destroy()
        except tk.TclError:
            pass
        self.alarm = None

    # ------------------------------------------------------------ the clock
    def _tick(self) -> None:
        try:
            if self.engine is not None and self.store is not None:
                message = self.engine.tick()
                if message:
                    self.notify(message)
                now = time.monotonic()
                if not self.readonly and self.engine.active_session() is not None \
                        and now - self._last_heartbeat >= HEARTBEAT_SECONDS:
                    self.engine.heartbeat()
                    self._last_heartbeat = now
                if self.store.dirty and now - self._last_retry >= RETRY_SECONDS:
                    self.store.retry()
                    self._last_retry = now
                self._check_time_alerts()
                self.refresh_views()
        except Exception:
            log.exception("Clock tick failed")
        finally:
            self.root.after(1000, self._tick)


def _setup_logging() -> None:
    log_path = os.path.join(default_data_dir(), "app.log")
    logging.basicConfig(filename=log_path, level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def main() -> None:
    _setup_logging()
    app = App()
    app.root.mainloop()
