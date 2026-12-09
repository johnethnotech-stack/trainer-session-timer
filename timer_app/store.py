"""Keeps a project in memory and makes sure every change reaches the workbook.

Every change is first written to a local recovery file (a write-ahead copy of the
whole project). Then the workbook is saved. If the workbook cannot be saved (for
example it is open in Excel) the change stays in the recovery file and saving is
retried later. The recovery file is removed only after a successful save.
"""
from __future__ import annotations

import json
import os
from datetime import datetime

from . import model as M
from . import workbook as WB


class ProjectStore:
    def __init__(self, path: str, model: dict, recovery_dir: str):
        self.path = path
        self.model = model
        self.recovery_dir = recovery_dir
        self.dirty = False
        self.last_saved_local: str | None = None
        self.last_error: str | None = None
        os.makedirs(recovery_dir, exist_ok=True)

    # ----- opening and creating -------------------------------------------------
    @classmethod
    def open(cls, path: str, recovery_dir: str) -> "ProjectStore":
        return cls(path, WB.read_model(path), recovery_dir)

    @classmethod
    def create(cls, path: str, model: dict, recovery_dir: str) -> "ProjectStore":
        store = cls(path, model, recovery_dir)
        try:
            WB.write_model(path, model)
        except OSError as exc:
            raise WB.WorkbookError(f"The tracking workbook could not be written:\n{exc}") from exc
        store.last_saved_local = datetime.now().strftime("%H:%M:%S")
        return store

    @property
    def project_id(self) -> str:
        return self.model["project"]["project_id"]

    @property
    def recovery_path(self) -> str:
        return os.path.join(self.recovery_dir, f"{self.project_id}.recovery.json")

    # ----- recovery file --------------------------------------------------------
    def pending_recovery(self) -> dict | None:
        """Return the unsaved model left by an earlier run, if there is one."""
        if not os.path.exists(self.recovery_path):
            return None
        try:
            with open(self.recovery_path, encoding="utf-8") as handle:
                data = json.load(handle)
            return data if "model" in data else None
        except (OSError, ValueError):
            return None

    def restore_recovery(self, recovered: dict) -> None:
        self.model = recovered["model"]
        self.commit()

    def discard_recovery(self) -> None:
        """Keep the recovery file under a new name rather than deleting it."""
        if os.path.exists(self.recovery_path):
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            os.replace(self.recovery_path, self.recovery_path.replace(
                ".recovery.json", f".discarded-{stamp}.json"))

    def _write_recovery(self) -> None:
        payload = {"saved_at": M.utc_now(), "model": self.model}
        temp = self.recovery_path + ".tmp"
        with open(temp, "w", encoding="utf-8") as handle:
            json.dump(payload, handle)
        os.replace(temp, self.recovery_path)

    # ----- saving ---------------------------------------------------------------
    def commit(self) -> bool:
        """Record a change. Returns True when the workbook is up to date."""
        self.dirty = True
        try:
            self._write_recovery()
        except OSError as exc:
            self.last_error = f"Recovery file could not be written: {exc}"
        return self.retry()

    def retry(self) -> bool:
        if not self.dirty:
            return True
        try:
            WB.write_model(self.path, self.model)
        except PermissionError:
            self.last_error = "The tracking workbook is open in another program (for example Excel)."
            return False
        except Exception as exc:  # any other save problem: keep data, report it
            self.last_error = f"The workbook could not be saved: {exc}"
            return False
        self.dirty = False
        self.last_error = None
        self.last_saved_local = datetime.now().strftime("%H:%M:%S")
        try:
            if os.path.exists(self.recovery_path):
                os.remove(self.recovery_path)
        except OSError:
            pass
        return True

    def status_text(self) -> str:
        if not self.dirty:
            return f"All changes saved at {self.last_saved_local or '-'}"
        reason = self.last_error or "waiting to save"
        return f"NOT SAVED - {reason} Changes are kept safely and saving will be retried."

    def set_project_status(self, status: str) -> bool:
        self.model["project"]["status"] = status
        return self.commit()
