import csv
import sqlite3

import pytest

from expense_dashboard import data, demo
from conftest import TODAY


def test_demo_database(tmp_path):
    path = tmp_path / "demo.db"
    n = demo.create(path, today=TODAY)
    assert n > 40
    assert demo.create(path, today=TODAY) == n          # running it again does not double the data
    conn = data.connect(path)
    s = data.snapshot(conn, TODAY)
    assert s["total"] > 0 and s["prev_cumulative"][-1] > 0
    assert max(e["date"] for e in s["feed"]) <= TODAY.isoformat()   # nothing in the future
    conn.close()


def test_add_to_demo(tmp_path):
    path = tmp_path / "demo.db"
    demo.create(path, today=TODAY)
    new_id = demo.add(450, "food", "Barbeque Nation", path=path, when=TODAY)
    with sqlite3.connect(path) as c:
        assert c.execute("SELECT amount, category, merchant FROM expenses WHERE id = ?", (new_id,)).fetchone() == (450, "Food", "Barbeque Nation")
    with pytest.raises(ValueError, match="Unknown category"):
        demo.add(10, "Snacks", path=path)
    with pytest.raises(ValueError):
        demo.add(0, "Food", path=path)


def test_made_up_year_as_a_statement(tmp_path):
    from datetime import date
    from expense_dashboard import demo
    path = tmp_path / "statement.csv"
    n, total = demo.write_statement(path, date(2026, 12, 22))
    rows = list(csv.reader(path.open(encoding="utf-8")))
    header = rows.index(["Date", "Narration", "Chq./Ref.No.", "Value Dt", "Withdrawal Amt.", "Deposit Amt.", "Closing Balance"])
    body = rows[header + 1:]
    debits = [r for r in body if r[4]]
    assert len(debits) == n > 500
    assert round(sum(float(r[4]) for r in debits), 2) == round(total, 2)
    assert body[0][0] == "01/01/26" and body[-1][0] == "22/12/26"
    assert "made-up" in rows[0][0]
    # the demo database holds exactly the same payments
    db = tmp_path / "demo.db"
    assert demo.create(db, today=date(2026, 12, 23)) == n
