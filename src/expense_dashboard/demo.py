"""Made-up data for trying the dashboard: a full year of a Bengaluru developer's spending.

The same year is used two ways:
- `write_statement()` writes it as a bank statement CSV (the format of "Demo Bank", like video 2's sample), which the
  Finance MCP server imports with import_statement. This is what the video uses.
- `create()` writes it straight into data/demo.db, so anyone can try the dashboard without the Finance MCP server.

Everything here is invented: no real account, person or transaction. Only ever writes to data/demo.db or the CSV path given.
"""
import csv
import random
import sqlite3
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from .config import DEMO_DB

# The same table the Finance MCP server creates (finance_mcp/db.py).
SCHEMA = """
CREATE TABLE IF NOT EXISTS expenses (
    id INTEGER NOT NULL PRIMARY KEY,
    amount NUMERIC(12, 2) NOT NULL,
    category VARCHAR(40) NOT NULL,
    merchant VARCHAR(120),
    note VARCHAR(300),
    expense_date DATE NOT NULL,
    source VARCHAR(20) DEFAULT 'manual' NOT NULL,
    fingerprint VARCHAR(80) UNIQUE,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS ix_expenses_expense_date ON expenses (expense_date);
"""

CATEGORIES = ["Food", "Groceries", "Rent", "Travel", "Shopping", "Utilities", "Entertainment", "Health", "Education", "Other"]


@dataclass(frozen=True)
class Shop:
    narration: str      # how the bank writes it, e.g. "UPI-SWIGGY-swiggy.stores@icici-ICIC0DC0099"
    name: str           # the name the Finance MCP server gives it ("Swiggy")
    category: str       # the category the Finance MCP server's rules give it ("Other" for shops it doesn't know)
    memo: str = "Payment"


S = {  # every shop in the made-up year
    "swiggy": Shop("UPI-SWIGGY-swiggy.stores@icici-ICIC0DC0099", "Swiggy", "Food", "Order"),
    "zomato": Shop("UPI-ZOMATO LTD-zomato@paytm-PYTM0123456", "Zomato", "Food", "Order"),
    "starbucks": Shop("UPI-STARBUCKS COFFEE-starbucks@okaxis-UTIB0000553", "Starbucks", "Food", "Coffee"),
    "dominos": Shop("UPI-DOMINOS PIZZA-dominos@ybl-YESB0YBLUPI", "Dominos", "Food", "Order"),
    "restaurant": Shop("POS 4718XXXXXXXX2290 MEGHANA FOODS RESTAURANT", "Restaurant", "Food", ""),
    "cafe": Shop("UPI-THIRD WAVE CAFE-thirdwave@okicici-ICIC0000104", "Cafe", "Food", "Coffee"),
    "tiffin": Shop("UPI-GUPTA TIFFIN CENTRE-guptatiffin@oksbi-SBIN0005943", "Gupta Tiffin Centre", "Other", "Lunch"),
    "blinkit": Shop("UPI-BLINKIT-blinkit@hdfcbank-HDFC0MERUPI", "Blinkit", "Groceries", "Groceries"),
    "zepto": Shop("UPI-ZEPTO-zepto@ybl-YESB0YBLUPI", "Zepto", "Groceries", "Groceries"),
    "dmart": Shop("POS 4718XXXXXXXX2290 DMART AVENUE SUPERMARTS", "Dmart", "Groceries", ""),
    "kirana": Shop("UPI-SHARMA GENERAL STORE-sharmastore@ybl-YESB0YBLUPI", "Sharma General Store", "Other", "Payment"),
    "uber": Shop("UPI-UBER INDIA-uber.rides@hdfcbank-HDFC0MERUPI", "Uber", "Travel", "Ride"),
    "ola": Shop("UPI-OLA CABS-olacabs@ybl-YESB0YBLUPI", "Ola", "Travel", "Ride"),
    "rapido": Shop("UPI-RAPIDO-rapido@ybl-YESB0YBLUPI", "Rapido", "Travel", "Ride"),
    "metro": Shop("UPI-BMRCL METRO-bmrcl@sbi-SBIN0000001", "Metro", "Travel", "Card top-up"),
    "irctc": Shop("UPI-IRCTC-irctc@sbi-SBIN0000001", "Irctc", "Travel", "Train ticket"),
    "indigo": Shop("POS 4718XXXXXXXX2290 INDIGO AIRLINES", "Indigo", "Travel", ""),
    "makemytrip": Shop("UPI-MAKEMYTRIP-mmt@icici-ICIC0000104", "Makemytrip", "Travel", "Hotel booking"),
    "amazon": Shop("POS 4718XXXXXXXX2290 AMAZON PAY INDIA", "Amazon", "Shopping", ""),
    "flipkart": Shop("UPI-FLIPKART-flipkart@axl-UTIB0000553", "Flipkart", "Shopping", "Order"),
    "myntra": Shop("UPI-MYNTRA-myntra@ybl-YESB0YBLUPI", "Myntra", "Shopping", "Order"),
    "rent": Shop("UPI-NOBROKER RENT-nobroker@ybl-YESB0YBLUPI", "Nobroker", "Rent", "Room rent"),
    "airtel": Shop("UPI-AIRTEL PREPAID-airtel@airtel-AIRP0000001", "Airtel", "Utilities", "Recharge"),
    "bescom": Shop("UPI-BESCOM ELECTRICITY-bescom@ybl-YESB0YBLUPI", "Electricity", "Utilities", "Bill"),
    "netflix": Shop("ACH D- NETFLIX ENTERTAINMENT-NFLX7788", "Netflix", "Entertainment", ""),
    "spotify": Shop("ACH D- SPOTIFY INDIA-SPTF5521", "Spotify", "Entertainment", ""),
    "hotstar": Shop("UPI-DISNEY HOTSTAR-hotstar@icici-ICIC0000104", "Hotstar", "Entertainment", "Subscription"),
    "bookmyshow": Shop("UPI-BOOKMYSHOW-bms@icici-ICIC0000104", "Bookmyshow", "Entertainment", "Tickets"),
    "apollo": Shop("UPI-APOLLO PHARMACY-apollo@okicici-ICIC0000104", "Pharmacy", "Health", "Medicines"),
    "pharmeasy": Shop("UPI-PHARMEASY-pharmeasy@ybl-YESB0YBLUPI", "Pharmeasy", "Health", "Medicines"),
    "hospital": Shop("POS 4718XXXXXXXX2290 MANIPAL HOSPITAL", "Hospital", "Health", ""),
    "udemy": Shop("POS 4718XXXXXXXX2290 UDEMY ONLINE COURSES", "Udemy", "Education", ""),
    "coursera": Shop("POS 4718XXXXXXXX2290 COURSERA INC", "Coursera", "Education", ""),
}

# (shop, lowest, highest, times a month): everyday spending, every month
EVERYDAY = [
    ("swiggy", 180, 650, 6), ("zomato", 200, 700, 4), ("starbucks", 290, 420, 2), ("tiffin", 110, 180, 7), ("cafe", 180, 320, 1),
    ("blinkit", 250, 900, 3), ("zepto", 150, 600, 3), ("kirana", 120, 450, 2),
    ("uber", 150, 450, 4), ("rapido", 40, 140, 6), ("ola", 140, 380, 1),
    ("amazon", 300, 1800, 1), ("apollo", 150, 600, 1),
]


@dataclass(frozen=True)
class Row:
    when: date
    shop: Shop | None       # None for money coming in (salary, refunds)
    amount: float
    credit_note: str = ""


def _story(y: int) -> list[tuple[int, int, str, int]]:
    """The one-off moments that make the year look real: (month, day, shop, amount)."""
    return [
        (1, 3, "udemy", 499),                                         # new year, new course
        (1, 26, "bookmyshow", 640),
        (2, 14, "restaurant", 2850),                                  # Valentine's dinner
        (3, 8, "coursera", 2999),
        (3, 20, "hotstar", 299), (4, 20, "hotstar", 299), (5, 20, "hotstar", 299),    # cricket season
        (4, 12, "dmart", 3150),
        (5, 9, "indigo", 8460), (5, 9, "makemytrip", 9600),           # Goa trip
        (5, 16, "restaurant", 3400), (5, 17, "uber", 940),
        (6, 21, "myntra", 2299),
        (7, 4, "amazon", 6499),                                       # new monitor
        (8, 11, "hospital", 2400), (8, 11, "pharmeasy", 860),         # fever
        (8, 15, "bookmyshow", 780),
        (9, 27, "dmart", 2780),
        (10, 3, "flipkart", 14999),                                   # festival sale: new phone
        (10, 5, "myntra", 3499), (10, 18, "amazon", 4299),
        (11, 5, "irctc", 2860),                                       # home for Diwali
        (11, 6, "amazon", 3899), (11, 7, "myntra", 4100), (11, 8, "dmart", 2650),
        (11, 15, "irctc", 2860),
        (12, 6, "bookmyshow", 1200), (12, 19, "restaurant", 4200),    # year-end party
        (12, 20, "zomato", 1380),
    ]


def year_rows(end: date, seed: int = 2026) -> list[Row]:
    """Every transaction from 1 January to `end` (money out and a few credits), sorted by date."""
    y, rng, rows = end.year, random.Random(seed), []
    for m in range(1, end.month + 1):
        first = date(y, m, 1)
        last_day = ((first + timedelta(days=32)).replace(day=1) - timedelta(days=1)).day
        days = lambda: rng.randint(1, last_day)
        rows.append(Row(first, None, 65000.0, "NEFT CR-ACME SOFTWARE PVT LTD-SALARY " + first.strftime("%b").upper()))
        rows.append(Row(first, S["rent"], 7200.0 if m < 7 else 7800.0))                 # rent went up in July
        rows.append(Row(first.replace(day=10), S["netflix"], 649.0))
        rows.append(Row(first.replace(day=5), S["spotify"], 119.0))
        rows.append(Row(first.replace(day=13), S["airtel"], 299.0))
        bill = [980, 920, 1180, 1460, 1520, 1290, 1040, 990, 960, 940, 880, 910][m - 1]   # summer = more AC
        rows.append(Row(first.replace(day=18), S["bescom"], float(bill)))
        for _ in range(2):
            rows.append(Row(first.replace(day=days()), S["metro"], float(rng.choice([300, 500]))))
        festive = m in (10, 11, 12)
        for key, low, high, times in EVERYDAY:
            extra = 2 if festive and S[key].category == "Food" else 0
            for _ in range(times + extra):
                rows.append(Row(first.replace(day=days()), S[key], float(round(rng.randint(low, high), -1))))
        if m == 6:
            rows.append(Row(first.replace(day=22), None, 450.0, "UPI-REFUND-AMAZON PAY INDIA"))
    for m, d, key, amount in _story(y):
        if m <= end.month:
            rows.append(Row(date(y, m, d), S[key], float(amount)))
    return sorted((r for r in rows if r.when <= end), key=lambda r: (r.when, r.shop is not None))


def write_statement(path: Path, end: date, seed: int = 2026) -> tuple[int, float]:
    """Write the year as a Demo Bank CSV statement. Returns (number of debits, total spent)."""
    rows = year_rows(end, seed)
    rng = random.Random(seed + 1)
    balance, spent, debits = 84000.0, 0.0, 0
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["DEMO BANK LTD - Account Statement (made-up data for a video, not a real account)"])
        w.writerow(["Account No :", "XXXXXXXX4821"])
        w.writerow(["Statement From :", f"01/01/{end.year}", "To :", end.strftime("%d/%m/%Y")])
        w.writerow([])
        w.writerow(["Date", "Narration", "Chq./Ref.No.", "Value Dt", "Withdrawal Amt.", "Deposit Amt.", "Closing Balance"])
        for r in rows:
            ref = str(rng.randint(10**11, 10**12 - 1))
            d = r.when.strftime("%d/%m/%y")
            if r.shop is None:
                balance += r.amount
                w.writerow([d, r.credit_note, ref, d, "", f"{r.amount:.2f}", f"{balance:.2f}"])
                continue
            narration = f"{r.shop.narration}-{ref}-{r.shop.memo}" if r.shop.narration.startswith("UPI") else r.shop.narration
            balance -= r.amount
            spent += r.amount
            debits += 1
            w.writerow([d, narration, ref, d, f"{r.amount:.2f}", "", f"{balance:.2f}"])
    return debits, spent


def create(path: Path = DEMO_DB, today: date | None = None, reset: bool = False) -> int:
    """Fill the demo database with the made-up year, up to yesterday. Returns the number of expenses."""
    end = (today or date.today()) - timedelta(days=1)
    path.parent.mkdir(parents=True, exist_ok=True)
    if reset and path.exists():
        path.unlink()
    debits = [r for r in year_rows(end) if r.shop is not None]
    with sqlite3.connect(path) as conn:
        conn.executescript(SCHEMA)
        conn.execute("DELETE FROM expenses WHERE fingerprint LIKE 'demo-%'")
        conn.executemany(
            "INSERT INTO expenses (amount, category, merchant, note, expense_date, source, fingerprint) VALUES (?, ?, ?, NULL, ?, 'statement', ?)",
            [(r.amount, r.shop.category, r.shop.name, r.when.isoformat(), f"demo-{i}") for i, r in enumerate(debits)],
        )
    return len(debits)


def add(amount: float, category: str, merchant: str | None = None, note: str | None = None,
        when: date | None = None, path: Path = DEMO_DB) -> int:
    """Add one expense to the demo database (for trying the live updates without Claude). Returns its id."""
    cat = next((c for c in CATEGORIES if c.lower() == category.strip().lower()), None)
    if cat is None:
        raise ValueError(f"Unknown category {category!r}. Use one of: {', '.join(CATEGORIES)}")
    if amount <= 0:
        raise ValueError("Amount must be more than 0.")
    if not path.exists():
        raise FileNotFoundError("No demo database yet. Run: uv run dashboard demo")
    with sqlite3.connect(path) as conn:
        cur = conn.execute(
            "INSERT INTO expenses (amount, category, merchant, note, expense_date, source) VALUES (?, ?, ?, ?, ?, 'manual')",
            (amount, cat, merchant, note, (when or date.today()).isoformat()),
        )
        return cur.lastrowid
