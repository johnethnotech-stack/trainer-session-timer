"""Per-user list of recent projects and window settings.

This file lives in %APPDATA%\\TrainerSessionTimer and is not part of the training
records; the Excel tracking workbook holds those. Losing it only empties the
recent-projects list, and the projects can be opened again from their workbooks.
"""
from __future__ import annotations

import json
import os


def default_data_dir() -> str:
    base = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Roaming")
    folder = os.path.join(base, "TrainerSessionTimer")
    os.makedirs(folder, exist_ok=True)
    return folder


class Registry:
    def __init__(self, folder: str | None = None):
        self.folder = folder or default_data_dir()
        os.makedirs(self.folder, exist_ok=True)
        self.path = os.path.join(self.folder, "registry.json")
        self.recovery_dir = os.path.join(self.folder, "recovery")
        os.makedirs(self.recovery_dir, exist_ok=True)
        self.data = self._load()

    def _load(self) -> dict:
        try:
            with open(self.path, encoding="utf-8") as handle:
                data = json.load(handle)
            data.setdefault("projects", [])
            data.setdefault("settings", {})
            return data
        except (OSError, ValueError):
            return {"projects": [], "settings": {}}

    def save(self) -> None:
        temp = self.path + ".tmp"
        with open(temp, "w", encoding="utf-8") as handle:
            json.dump(self.data, handle, indent=2)
        os.replace(temp, self.path)

    def projects(self) -> list[dict]:
        return sorted(self.data["projects"], key=lambda p: p.get("last_activity") or "", reverse=True)

    def upsert(self, entry: dict) -> None:
        existing = next((p for p in self.data["projects"] if p["project_id"] == entry["project_id"]), None)
        if existing:
            existing.update(entry)
        else:
            self.data["projects"].append(entry)
        self.save()

    def remove(self, project_id: str) -> None:
        self.data["projects"] = [p for p in self.data["projects"] if p["project_id"] != project_id]
        self.save()

    def get_setting(self, key: str, default=None):
        return self.data["settings"].get(key, default)

    def set_setting(self, key: str, value) -> None:
        self.data["settings"][key] = value
        self.save()
