"""Live expense dashboard for the Finance MCP database.

    uv run dashboard                      start the dashboard (http://127.0.0.1:8000)
    uv run dashboard demo [--reset]       make a demo database (data/demo.db) to try it without the Finance MCP server
    uv run dashboard add 450 Food "Barbeque Nation"    add an expense to the demo database (watch the page update)
    uv run dashboard statement            write the made-up year as a bank statement CSV, for the Finance MCP server to import
"""
import argparse
import sys


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")   # so ₹ prints on Windows consoles

    p = argparse.ArgumentParser(prog="dashboard", description="Live dashboard for your Finance MCP expenses.")
    sub = p.add_subparsers(dest="cmd")
    s = sub.add_parser("serve", help="start the dashboard (default)")
    s.add_argument("--port", type=int)
    d = sub.add_parser("demo", help="make the demo database data/demo.db")
    d.add_argument("--reset", action="store_true", help="delete and recreate it")
    a = sub.add_parser("add", help="add an expense to the demo database")
    a.add_argument("amount", type=float)
    a.add_argument("category")
    a.add_argument("merchant", nargs="?")
    st = sub.add_parser("statement", help="write the made-up year as a bank statement CSV (for import_statement)")
    st.add_argument("--out", default="data/demo_bank_statement_2026.csv")
    st.add_argument("--end", help="last day (YYYY-MM-DD), default yesterday")
    args = p.parse_args()

    from .config import DEMO_DB, Settings
    settings = Settings.load()

    if args.cmd == "demo":
        from . import demo
        n = demo.create(reset=args.reset)
        print(f"Demo database ready: {DEMO_DB} ({n} expenses). Leave FINANCE_DB unset and run: uv run dashboard")
        return

    if args.cmd == "statement":
        from datetime import date, timedelta
        from pathlib import Path

        from . import demo
        end = date.fromisoformat(args.end) if args.end else date.today() - timedelta(days=1)
        n, total = demo.write_statement(Path(args.out), end)
        print(f"Wrote {args.out}: {n} payments from 1 January to {end:%d %B %Y}, {settings.currency}{total:,.0f} in total (made-up data).")
        return

    if args.cmd == "add":
        from . import demo
        try:
            new_id = demo.add(args.amount, args.category, args.merchant)
        except (ValueError, FileNotFoundError) as e:
            sys.exit(str(e))
        print(f"Added #{new_id}: {settings.currency}{args.amount:g} {args.category}{' at ' + args.merchant if args.merchant else ''} (demo database)")
        return

    import uvicorn

    from .data import NoDatabase, connect
    from .web import build_app
    try:
        connect(settings.db_path).close()
    except NoDatabase as e:
        sys.exit(str(e))
    port = getattr(args, "port", None) or settings.port
    print(f"Reading {settings.db_path} (read-only)\nDashboard: http://{settings.host}:{port}")
    uvicorn.run(build_app(settings), host=settings.host, port=port, log_level="warning")
