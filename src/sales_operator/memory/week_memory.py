"""Week-based customer memory under ``memory/``.

Persists per-prospect summaries per ISO week so history survives restarts and
week boundaries. The SQLite database remains the source of truth; files provide
human-readable week snapshots and a durable fallback index.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def iso_week(dt: datetime | None = None) -> tuple[int, int]:
    dt = dt or datetime.now(timezone.utc)
    iso = dt.isocalendar()
    return iso.year, iso.week


def _memory_path(memory_dir: Path, year: int, week: int) -> Path:
    return memory_dir / f"week-{year}-W{week:02d}.json"


class WeekMemory:
    def __init__(self, memory_dir: Path | str) -> None:
        self.dir = Path(memory_dir)
        self.dir.mkdir(parents=True, exist_ok=True)

    def _load(self, year: int, week: int) -> dict[str, Any]:
        path = _memory_path(self.dir, year, week)
        if not path.exists():
            return {"year": year, "week": week, "prospects": {}}
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {"year": year, "week": week, "prospects": {}, "corrupted": True}

    def record(self, *, prospect_id: str, summary: str,
              facts: dict[str, Any] | None = None,
              when: datetime | None = None) -> None:
        year, week = iso_week(when)
        data = self._load(year, week)
        entry = data["prospects"].setdefault(
            prospect_id, {"summary": "", "facts": {}, "updated_at": None}
        )
        entry["summary"] = (entry["summary"] + "\n" + summary).strip()
        if facts:
            entry["facts"].update(facts)
        entry["updated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        data["prospects"][prospect_id] = entry
        self._write(year, week, data)

    def recall(self, prospect_id: str, *, weeks_back: int = 4,
               when: datetime | None = None) -> list[dict[str Any]]:
        """Return entries for a prospect from recent ISO weeks (oldest first)."""
        when = when or datetime.now(timezone.utc)
        current_year, current_week = iso_week(when)
        results: list[dict[str, Any]] = []
        # simple approach: scan recent week files
        for offset in range(weeks_back):
            year, week = current_year, current_week
            # approximate rollover by looking at files that exist; exact week
            # arithmetic is handled by _shift_week
            year, week = _shift_week(current_year, current_week, -offset)
            data = self._load(year, week)
            entry = data.get("prospects", {}).get(prospect_id)
            if entry:
                results.append({"week": f"{year}-W{week:02d}", **entry})
        results.reverse()
        return results

    def all_weeks(self) -> list[dict[str, Any]]:
        weeks = []
        for path in sorted(self.dir.glob("week-*.json")):
            try:
                weeks.append(json.loads(path.read_text(encoding="utf-8")))
            except json.JSONDecodeError:
                continue
        return weeks

    def _write(self, year: int, week: int, data: dict[str, Any]) -> None:
        path = _memory_path(self.dir, year, week)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False, default=str),
                       encoding="utf-8")
        os.replace(tmp, path)


def _shift_week(year: int, week: int, delta: int) -> tuple[int, int]:
    """Shift an ISO week by delta weeks (handles year boundaries)."""
    from datetime import timedelta

    dt = datetime.fromisocalendar(year, week, 1)
    dt = dt + timedelta(weeks=delta)
    iso = dt.isocalendar()
    return iso.year, iso.week


__all__ = ["WeekMemory", "iso_week"]