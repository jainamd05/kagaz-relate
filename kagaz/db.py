"""Thin helpers around the embedded Relate store.

Kagaz keeps everything in ONE single-file Relate store (``data/kagaz.rl``).
A connection belongs to the thread that opened it and a writer locks the file,
so every caller opens a short-lived connection, does its work and closes it.
"""
from __future__ import annotations

import datetime as _dt
import os
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

import relate

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = ROOT / "data" / "kagaz.rl"


def _load_dotenv() -> None:
    """Read KEY=VALUE lines from .env without overriding real environment variables."""
    env = ROOT / ".env"
    if not env.exists():
        return
    for line in env.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv()


def db_path() -> Path:
    return Path(os.environ.get("KAGAZ_DB", DEFAULT_DB)).resolve()


def today() -> _dt.date:
    """The planning date. Defaults to the demo date so the seed data tells its story.

    Set KAGAZ_TODAY=YYYY-MM-DD (or KAGAZ_TODAY=real) to change it.
    """
    raw = os.environ.get("KAGAZ_TODAY", "2026-12-09")
    if raw.lower() == "real":
        return _dt.date.today()
    return _dt.date.fromisoformat(raw)


@contextmanager
def session(read_only: bool = False) -> Iterator[relate.Connection]:
    conn = relate.connect(str(db_path()), read_only=read_only)
    try:
        yield conn
    finally:
        conn.close()


def _plain(value: Any) -> Any:
    """Turn Relate values into JSON-friendly Python values."""
    if isinstance(value, (_dt.date, _dt.datetime)):
        return value.isoformat()
    if isinstance(value, list):
        return [_plain(v) for v in value]
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if hasattr(value, "text") and value.__class__.__name__ == "Temporal":
        return value.text
    return value


def rows(conn: relate.Connection, query: str, params: dict | None = None) -> list[dict]:
    return [_plain(dict(r)) for r in conn.execute(query, params or {})]


def run(query: str, params: dict | None = None, read_only: bool = True) -> list[dict]:
    with session(read_only=read_only) as conn:
        return rows(conn, query, params)
