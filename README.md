# Live Expense Dashboard

A dashboard for the **Finance MCP server** (the expense tracker Claude uses, from the previous Backend Builds video). Tell Claude "Spent 400 at Barbeque Nation for dinner", and the dashboard updates **live**, within about a second, with no refresh.

- This month's total, compared with the same days last month
- The whole year, month by month, with your average month and most expensive month (click a month to open it)
- Today, the last 7 days, the biggest expense
- Spending through the month (running total), this month vs last month
- Spending by category
- The latest expenses; new ones flash green

Built with **FastAPI** and one HTML page. The charts are plain SVG and JavaScript: no chart library, nothing loaded from the internet.

## How "live" works

```
Claude Desktop ──MCP──▶ Finance MCP server ──writes──▶ finance.db (SQLite)
                                                           │  read-only
Browser ◀──Server-Sent Events── dashboard ◀── checks every second
```

The dashboard checks a small *signature* of the data every second: the number of expenses, the newest id, and the total per category. When the signature changes, it sends a fresh snapshot to the browser over **Server-Sent Events** (SSE), a plain HTTP response that stays open. The browser's built-in `EventSource` receives it, and reconnects by itself if the connection drops.

It works with anything that writes to the database: Claude Desktop, Claude Code, a statement import, or a script.

## Safety

- **Read-only.** The database is opened in SQLite's read-only mode (`mode=ro`), so the dashboard cannot change or delete an expense.
- **Only on your computer.** It listens on `127.0.0.1`, so other devices on your Wi-Fi can't see your spending.
- Bank statement rows show only the merchant name, never the raw bank text.

## Setup (Windows, PowerShell)

1. Install [uv](https://docs.astral.sh/uv/), then:
   ```powershell
   uv sync
   ```
2. Point it at the Finance MCP database: copy `.env.example` to `.env` and set
   ```
   FINANCE_DB=C:/path/to/finance-mcp/data/finance.db
   ```
3. Start it, then open http://127.0.0.1:8000
   ```powershell
   uv run dashboard
   ```

### No Finance MCP server? Try the demo

```powershell
uv run dashboard demo                              # makes data/demo.db with a made-up year of expenses
uv run dashboard                                   # with FINANCE_DB unset, it reads the demo database
uv run dashboard add 400 Food "Barbeque Nation"    # in a second terminal: watch the page update
```

`add` only ever writes to the demo database.

To try the whole flow with the Finance MCP server, write the same made-up year as a bank statement, put it in the server's statements folder, and ask Claude to import it:

```powershell
uv run dashboard statement --out "$HOME\FinanceMCP\statements\demo_bank_statement_2026.csv"
```

Everything in it is invented: no real account, person or payment.

## The prompt

The exact prompt I gave Claude Code is in [PROMPT.md](PROMPT.md).

## Project layout

| File | What it does |
|---|---|
| `src/expense_dashboard/data.py` | All the queries: the signature, and the snapshot of numbers the page shows |
| `src/expense_dashboard/web.py` | FastAPI: the page, `/api/snapshot`, and the live stream `/api/stream` |
| `src/expense_dashboard/static/` | `index.html`, `style.css`, `app.js` (charts and live updates) |
| `src/expense_dashboard/demo.py` | The made-up year: as a demo database (same table as the Finance MCP server) or as a bank statement CSV |

## Tests

```powershell
uv run pytest
```
