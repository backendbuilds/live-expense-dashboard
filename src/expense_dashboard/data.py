"""Everything the dashboard reads. The database is always opened read-only, so this code cannot change an expense."""
import json
import sqlite3
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import quote


class NoDatabase(Exception):
    pass


def connect(db_path: Path) -> sqlite3.Connection:
    """Open the Finance MCP database in SQLite's read-only mode. A fresh connection each time sees the latest data."""
    if not Path(db_path).exists():
        raise NoDatabase(f"No database at {db_path}. Set FINANCE_DB in .env, or run: uv run dashboard demo")
    uri = f"file:{quote(Path(db_path).resolve().as_posix(), safe='/:')}?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=5)
    conn.row_factory = sqlite3.Row
    return conn


def signature(conn: sqlite3.Connection) -> str:
    """A small fingerprint of the data. It changes when an expense is added, deleted, edited or re-categorised."""
    count, last_id = conn.execute("SELECT count(*), coalesce(max(id), 0) FROM expenses").fetchone()
    per_cat = conn.execute(
        "SELECT category, round(total(amount), 2), count(*), max(expense_date) FROM expenses GROUP BY category ORDER BY category"
    ).fetchall()
    return json.dumps([count, last_id, [tuple(r) for r in per_cat]])


# ---------- months ----------
def month_bounds(month: str | None, today: date) -> tuple[date, date]:
    """'2026-11' -> (2026-11-01, 2026-12-01). None means the current month."""
    if month:
        y, m = (int(x) for x in month.split("-"))
        if not 1 <= m <= 12:
            raise ValueError(f"Bad month {month!r}")
    else:
        y, m = today.year, today.month
    start = date(y, m, 1)
    return start, date(y + (m == 12), m % 12 + 1, 1)


def previous_month(start: date) -> date:
    return (start - timedelta(days=1)).replace(day=1)


def available_months(conn: sqlite3.Connection, today: date) -> list[str]:
    rows = conn.execute("SELECT DISTINCT substr(expense_date, 1, 7) FROM expenses ORDER BY 1 DESC").fetchall()
    months = [r[0] for r in rows]
    current = today.strftime("%Y-%m")
    return months if current in months else [current, *months]


# ---------- queries ----------
def _total(conn, start: date, end: date) -> tuple[float, int]:
    total, n = conn.execute(
        "SELECT round(total(amount), 2), count(*) FROM expenses WHERE expense_date >= ? AND expense_date < ?",
        (start.isoformat(), end.isoformat()),
    ).fetchone()
    return float(total), n


def _daily(conn, start: date, end: date) -> list[float]:
    """Spending per day of the month, as a list (index 0 = day 1)."""
    days = (end - start).days
    out = [0.0] * days
    for d, amount in conn.execute(
        "SELECT expense_date, total(amount) FROM expenses WHERE expense_date >= ? AND expense_date < ? GROUP BY expense_date",
        (start.isoformat(), end.isoformat()),
    ):
        out[int(d[8:10]) - 1] = round(float(amount), 2)
    return out


def _cumulative(values: list[float]) -> list[float]:
    run, out = 0.0, []
    for v in values:
        run += v
        out.append(round(run, 2))
    return out


def _label(row: sqlite3.Row) -> str:
    """What to call an expense in the feed. Imported statement notes are raw bank text, so those show the merchant only."""
    if row["source"] == "statement":
        return row["merchant"] or row["category"]
    return row["merchant"] or row["note"] or row["category"]


def year_summary(conn: sqlite3.Connection, year: int, today: date) -> dict:
    """Month by month for one calendar year. Months that haven't happened yet are None, not 0."""
    totals = {int(m): round(float(a), 2) for m, a in conn.execute(
        "SELECT substr(expense_date, 6, 2), total(amount) FROM expenses WHERE expense_date >= ? AND expense_date < ? GROUP BY 1",
        (f"{year}-01-01", f"{year + 1}-01-01"))}
    last = 12 if year < today.year else (today.month if year == today.year else 0)
    months = [{"month": f"{year}-{m:02d}", "name": date(year, m, 1).strftime("%b"),
               "amount": totals.get(m, 0.0) if m <= last else None} for m in range(1, 13)]
    done = [x["amount"] for x in months if x["amount"] is not None]
    # the average leaves out the current month, which is only part-way through
    full = [x["amount"] for x in months[: last - 1 if year == today.year else last]]
    top = max((x for x in months if x["amount"]), key=lambda x: x["amount"], default=None)
    cat = conn.execute(
        "SELECT category, total(amount) AS a FROM expenses WHERE expense_date >= ? AND expense_date < ? GROUP BY category ORDER BY a DESC LIMIT 1",
        (f"{year}-01-01", f"{year + 1}-01-01")).fetchone()
    return {
        "year": year,
        "months": months,
        "total": round(sum(done), 2),
        "average": round(sum(full) / len(full), 2) if full else None,
        "average_months": len(full),
        "top_month": None if top is None else {"name": date(year, int(top["month"][5:]), 1).strftime("%B"), "amount": top["amount"]},
        "top_category": None if cat is None else {"category": cat[0], "amount": round(float(cat[1]), 2)},
    }


def snapshot(conn: sqlite3.Connection, today: date, month: str | None = None, feed_size: int = 8) -> dict:
    """All the numbers the page shows, in one JSON-ready dict."""
    start, end = month_bounds(month, today)
    prev = previous_month(start)
    is_current = start == today.replace(day=1)
    days_in_month = (end - start).days

    total, count = _total(conn, start, end)
    daily = _daily(conn, start, end)
    prev_daily = _daily(conn, prev, start)

    # Compare like with like: in the current month, only the days so far (1st to today) against the same days last month.
    upto = today.day if is_current else days_in_month
    so_far = round(sum(daily[:upto]), 2)
    prev_same_days = round(sum(prev_daily[:upto]), 2)
    change_pct = round((so_far - prev_same_days) / prev_same_days * 100) if prev_same_days else None

    categories = [
        {"category": c, "amount": round(float(a), 2), "count": n, "share": round(float(a) / total * 100) if total else 0}
        for c, a, n in conn.execute(
            "SELECT category, total(amount) AS a, count(*) FROM expenses WHERE expense_date >= ? AND expense_date < ? "
            "GROUP BY category ORDER BY a DESC, category",
            (start.isoformat(), end.isoformat()),
        )
    ]

    feed = [
        {"id": r["id"], "date": r["expense_date"], "label": _label(r), "category": r["category"],
         "amount": round(float(r["amount"]), 2), "source": r["source"]}
        for r in conn.execute(
            "SELECT id, expense_date, merchant, note, category, amount, source FROM expenses ORDER BY id DESC LIMIT ?", (feed_size,)
        )
    ]

    today_total, _ = _total(conn, today, today + timedelta(days=1))
    week_total, _ = _total(conn, today - timedelta(days=6), today + timedelta(days=1))
    biggest = conn.execute(
        "SELECT merchant, note, category, amount, source FROM expenses WHERE expense_date >= ? AND expense_date < ? "
        "ORDER BY amount DESC, id DESC LIMIT 1",
        (start.isoformat(), end.isoformat()),
    ).fetchone()

    return {
        "month": start.strftime("%Y-%m"),
        "month_name": start.strftime("%B %Y"),
        "prev_month_name": prev.strftime("%B"),
        "is_current_month": is_current,
        "today": today.isoformat(),
        "upto_day": upto,
        "total": total,
        "count": count,
        "so_far": so_far,
        "prev_same_days": prev_same_days,
        "change_pct": change_pct,
        "today_total": today_total,
        "week_total": week_total,
        "biggest": None if biggest is None else {"label": _label(biggest), "category": biggest["category"], "amount": round(float(biggest["amount"]), 2)},
        "days_in_month": days_in_month,
        "cumulative": _cumulative(daily)[:upto] if is_current else _cumulative(daily),
        "prev_cumulative": _cumulative(prev_daily),
        "categories": categories,
        "feed": feed,
        "months": sorted(set(available_months(conn, today)) | {start.strftime("%Y-%m")}, reverse=True),
        "year": year_summary(conn, start.year, today),
    }

