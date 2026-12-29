import sqlite3
from datetime import date

import pytest

from expense_dashboard import data
from conftest import TODAY


def snap(db, month=None):
    conn = data.connect(db)
    try:
        return data.snapshot(conn, TODAY, month)
    finally:
        conn.close()


def sig(db):
    conn = data.connect(db)
    try:
        return data.signature(conn)
    finally:
        conn.close()


def test_missing_database_says_what_to_do(tmp_path):
    with pytest.raises(data.NoDatabase, match="FINANCE_DB"):
        data.connect(tmp_path / "nope.db")


def test_connection_is_read_only(db):
    conn = data.connect(db)
    with pytest.raises(sqlite3.OperationalError, match="readonly"):
        conn.execute("DELETE FROM expenses")
    conn.close()


def test_signature_changes_on_add_delete_and_recategorise(db):
    db.add(450, "Food", "2026-12-20", "Swiggy")
    s1 = sig(db)
    assert sig(db) == s1                      # nothing changed, nothing to send
    new = db.add(120, "Travel", "2026-12-21", "Uber")
    s2 = sig(db)
    assert s2 != s1
    with sqlite3.connect(db) as c:
        c.execute("UPDATE expenses SET category = 'Other' WHERE id = ?", (new,))
    s3 = sig(db)
    assert s3 != s2
    with sqlite3.connect(db) as c:
        c.execute("DELETE FROM expenses WHERE id = ?", (new,))
    assert sig(db) not in (s2, s3)


def test_month_numbers(db):
    db.add(7200, "Rent", "2026-11-01", note="Room rent")
    db.add(800, "Food", "2026-11-05", "Zomato")
    db.add(1000, "Food", "2026-11-28", "Swiggy")      # after day 23: not in "same days last month"
    db.add(7200, "Rent", "2026-12-01", note="Room rent")
    db.add(450, "Food", "2026-12-20", "Swiggy")
    db.add(350, "Travel", "2026-12-23", "Uber")       # today
    s = snap(db)
    assert s["month"] == "2026-12" and s["is_current_month"]
    assert s["total"] == 8000 and s["count"] == 3
    assert s["prev_same_days"] == 8000 and s["change_pct"] == 0
    assert s["today_total"] == 350
    assert s["week_total"] == 800
    assert len(s["cumulative"]) == 23 and s["cumulative"][-1] == 8000 and s["cumulative"][0] == 7200
    assert len(s["prev_cumulative"]) == 30 and s["prev_cumulative"][-1] == 9000
    assert [c["category"] for c in s["categories"]] == ["Rent", "Food", "Travel"]
    assert s["categories"][0]["share"] == 90
    assert s["biggest"] == {"label": "Room rent", "category": "Rent", "amount": 7200}
    assert s["feed"][0]["label"] == "Uber"
    assert s["months"] == ["2026-12", "2026-11"]


def test_past_month_uses_the_whole_month(db):
    db.add(500, "Food", "2026-10-30", "Swiggy")
    db.add(800, "Food", "2026-11-29", "Swiggy")
    s = snap(db, "2026-11")
    assert not s["is_current_month"]
    assert len(s["cumulative"]) == 30
    assert s["prev_same_days"] == 500 and s["change_pct"] == 60


def test_statement_notes_are_not_shown(db):
    db.add(160, "Food", "2026-12-21", "Gupta Tiffin", note="UPI-GUPTA-[upi-id]-SBINXX43-Lunch", source="statement")
    db.add(90, "Food", "2026-12-22", None, note="chai with Mayur")
    labels = [e["label"] for e in snap(db)["feed"]]
    assert labels == ["chai with Mayur", "Gupta Tiffin"]


def test_empty_database(db):
    s = snap(db)
    assert s["total"] == 0 and s["categories"] == [] and s["feed"] == [] and s["change_pct"] is None
    assert s["months"] == ["2026-12"]


def test_bad_month():
    with pytest.raises(ValueError):
        data.month_bounds("2026-13", TODAY)


def test_year_summary(db):
    db.add(30000, "Rent", "2026-01-01")
    db.add(50000, "Shopping", "2026-10-03", "Flipkart")
    db.add(10000, "Food", "2026-12-20", "Swiggy")          # December is not over: not in the average
    db.add(999, "Food", "2025-12-31", "Zomato")            # last year: not in 2026
    y = snap(db)["year"]
    assert y["year"] == 2026 and y["total"] == 90000
    assert [m["amount"] for m in y["months"]][:3] == [30000, 0, 0]
    assert y["months"][11]["amount"] == 10000
    assert y["average_months"] == 11 and y["average"] == round(80000 / 11, 2)
    assert y["top_month"] == {"name": "October", "amount": 50000}
    assert y["top_category"] == {"category": "Shopping", "amount": 50000}


def test_future_months_are_unknown_not_zero(db):
    db.add(500, "Food", "2026-03-02", "Swiggy")
    y = data.year_summary(data.connect(db), 2026, date(2026, 3, 10))
    assert [m["amount"] for m in y["months"]][:4] == [0, 0, 500, None]
    assert y["average_months"] == 2 and y["average"] == 0


def test_an_empty_month_still_appears_in_the_month_list(db):
    db.add(500, "Food", "2026-12-02", "Swiggy")
    assert snap(db, "2026-10")["months"] == ["2026-12", "2026-10"]
