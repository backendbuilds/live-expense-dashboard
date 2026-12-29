"""Settings, read from the environment or from code/.env (next to this project, never from the current folder)."""
import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEMO_DB = ROOT / "data" / "demo.db"


def _load_env_file(path: Path) -> None:
    """Tiny .env reader (KEY=value lines), so the project needs no extra package. Real environment variables win."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


@dataclass(frozen=True)
class Settings:
    db_path: Path          # the Finance MCP database (SQLite file); opened read-only
    host: str = "127.0.0.1"
    port: int = 8000
    poll_seconds: float = 1.0
    currency: str = "₹"

    @classmethod
    def load(cls) -> "Settings":
        _load_env_file(ROOT / ".env")
        db = os.getenv("FINANCE_DB")
        return cls(
            db_path=Path(db).expanduser() if db else DEMO_DB,
            host=os.getenv("DASHBOARD_HOST", "127.0.0.1"),
            port=int(os.getenv("DASHBOARD_PORT", "8000")),
            poll_seconds=float(os.getenv("DASHBOARD_POLL_SECONDS", "1")),
            currency=os.getenv("CURRENCY_SYMBOL", "₹"),
        )
