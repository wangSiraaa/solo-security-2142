"""JSON-backed workshop ledger (append-friendly audit trail)."""
from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

from .models import default_workshop_data, load_json, save_json


class Workshop:
    def __init__(
        self,
        path: str | Path | None = None,
        data: dict[str, Any] | None = None,
    ):
        self.path = Path(path) if path else None
        if data is not None:
            self.data = data
        elif self.path and self.path.exists():
            self.data = load_json(self.path)
            for key, value in default_workshop_data().items():
                self.data.setdefault(key, copy.deepcopy(value))
        else:
            self.data = default_workshop_data()

    def save(self) -> "Workshop":
        if self.path is not None:
            save_json(self.data, self.path)
        return self

    # ---------- lookups ----------

    def find(self, collection: str, row_id: str) -> dict[str, Any] | None:
        for row in self.data.get(collection, []):
            if row.get("id") == row_id:
                return row
        return None

    def get(self, collection: str, row_id: str) -> dict[str, Any]:
        row = self.find(collection, row_id)
        if row is None:
            raise KeyError(f"{collection} id not found: {row_id}")
        return row

    def find_one(self, collection: str, **matches: Any) -> dict[str, Any] | None:
        for row in self.data.get(collection, []):
            if all(row.get(k) == v for k, v in matches.items()):
                return row
        return None

    def sheet(self, sheet_id: str) -> dict[str, Any]:
        row = self.find("sheets", sheet_id)
        if row is None:
            raise KeyError(f"sheet not registered: {sheet_id}")
        return row

    def next_seq(self) -> int:
        self.data["sequence"] = int(self.data.get("sequence", 0)) + 1
        return self.data["sequence"]

    def audit(self, actor: str, action: str, detail: dict[str, Any] | None = None) -> dict[str, Any]:
        event = {
            "id": f"AUDIT-{self.next_seq():04d}",
            "actor": actor,
            "action": action,
            "shift": self.data.get("current_shift"),
            "detail": detail or {},
        }
        self.data.setdefault("audit_events", []).append(event)
        return event
