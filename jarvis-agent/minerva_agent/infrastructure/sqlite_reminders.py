"""Reminders kept in a SQLite file on drive D, so closing Minerva loses none.
Idea from Open Ultron's reminders (Apache-2.0, see third_party/open-ultron)."""

import sqlite3
from contextlib import closing
from pathlib import Path

from minerva_agent.domain.reminder import Reminder

SCHEMA = """CREATE TABLE IF NOT EXISTS reminders (
    id INTEGER PRIMARY KEY,
    due REAL NOT NULL,
    what TEXT NOT NULL,
    message TEXT NOT NULL
)"""


class SqliteReminders:
    """One connection per call: the clock thread and the voice thread both use it."""

    def __init__(self, path: Path) -> None:
        self._path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as db, db:
            db.execute(SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._path, timeout=5)

    def add(self, due: float, what: str, message: str) -> None:
        with closing(self._connect()) as db, db:
            db.execute(
                "INSERT INTO reminders (due, what, message) VALUES (?, ?, ?)", (due, what, message)
            )

    def take_due(self, now: float) -> list[str]:
        """The messages due by `now`, removed in the same transaction so none fires twice."""
        with closing(self._connect()) as db, db:
            rows = db.execute(
                "SELECT id, message FROM reminders WHERE due <= ? ORDER BY due", (now,)
            ).fetchall()
            db.executemany("DELETE FROM reminders WHERE id = ?", [(row[0],) for row in rows])
        return [str(row[1]) for row in rows]

    def pending(self) -> list[Reminder]:
        with closing(self._connect()) as db:
            rows = db.execute("SELECT id, due, what FROM reminders ORDER BY due").fetchall()
        return [Reminder(int(row[0]), float(row[1]), str(row[2])) for row in rows]

    def cancel(self, ids: list[int]) -> None:
        with closing(self._connect()) as db, db:
            db.executemany("DELETE FROM reminders WHERE id = ?", [(id_,) for id_ in ids])
