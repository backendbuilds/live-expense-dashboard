"""The web server: one page, one JSON endpoint, and one live stream (Server-Sent Events)."""
import asyncio
import json
import time
from collections.abc import Callable
from datetime import date
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import data
from .config import Settings

STATIC = Path(__file__).parent / "static"
MONTH = Query(None, pattern=r"^\d{4}-\d{2}$")


def build_app(settings: Settings, today: Callable[[], date] = date.today, heartbeat_seconds: float = 15.0) -> FastAPI:
    app = FastAPI(title="Expense dashboard", docs_url=None, redoc_url=None)
    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    def read(month: str | None) -> tuple[str, dict]:
        conn = data.connect(settings.db_path)
        try:
            return data.signature(conn), data.snapshot(conn, today(), month) | {"currency": settings.currency}
        finally:
            conn.close()

    @app.get("/")
    def index():
        return FileResponse(STATIC / "index.html")

    @app.get("/api/snapshot")
    def snapshot(month: str | None = MONTH):
        try:
            return read(month)[1]
        except data.NoDatabase as e:
            return JSONResponse({"error": str(e)}, status_code=503)
        except ValueError as e:
            raise HTTPException(400, str(e))

    @app.get("/api/stream")
    async def stream(request: Request, month: str | None = MONTH):
        """Sends a snapshot now, then again every time the data changes. The browser's EventSource reconnects by itself."""

        async def events():
            last_sig, last_beat = None, time.monotonic()
            while not await request.is_disconnected():
                try:
                    sig, snap = await asyncio.to_thread(read, month)
                    if sig != last_sig:
                        last_sig = sig
                        yield f"event: snapshot\ndata: {json.dumps(snap)}\n\n"
                        last_beat = time.monotonic()
                except data.NoDatabase as e:
                    yield f"event: problem\ndata: {json.dumps({'error': str(e)})}\n\n"
                    last_sig = None
                except Exception as e:  # e.g. the database is busy for a moment: say so, keep going
                    yield f"event: problem\ndata: {json.dumps({'error': f'Could not read the database: {e}'})}\n\n"
                    last_sig = None
                if time.monotonic() - last_beat >= heartbeat_seconds:
                    yield ": still here\n\n"          # a comment line keeps proxies and the browser from closing the stream
                    last_beat = time.monotonic()
                await asyncio.sleep(settings.poll_seconds)

        return StreamingResponse(events(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    return app
