import sqlite3
from datetime import date
from pathlib import Path

import pytest

from expense_dashboard import demo

TODAY = date(2026, 12, 23)


class DB(Path):
    """A database path that also has an .add() helper."""


@pytest.fixture
def db(tmp_path):
    """An empty database with the Finance MCP table, plus a helper to add rows."""
    path = DB(tmp_path / "finance.db")
    with sqlite3.connect(path) as conn:
        conn.executescript(demo.SCHEMA)

    def add(amount, category, day, merchant=None, note=None, source="manual"):
        with sqlite3.connect(path) as conn:
            return conn.execute(
                "INSERT INTO expenses (amount, category, merchant, note, expense_date, source) VALUES (?, ?, ?, ?, ?, ?)",
                (amount, category, merchant, note, day, source)).lastrowid

    path.add = add
    return path
