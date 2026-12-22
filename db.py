"""
Database adapter for the Healthcare Payer Governed Data Agents POC.
Uses DuckDB when installed (default reference stack), or falls back cleanly
to Python's built-in sqlite3 for zero-dependency local testing.
"""
from __future__ import annotations

import os
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

DEFAULT_DUCKDB_PATH = Path("facets_synthetic.duckdb")
DEFAULT_SQLITE_PATH = Path("facets_synthetic.sqlite")


def _detect_backend() -> str:
    env_backend = os.getenv("DB_BACKEND", "").strip().lower()
    if env_backend in {"duckdb", "sqlite"}:
        return env_backend
    try:
        import duckdb  # noqa: F401
        return "duckdb"
    except ImportError:
        return "sqlite"


class PayerDB:
    def __init__(self, db_path: Optional[str | Path] = None, backend: Optional[str] = None):
        self.backend = (backend or _detect_backend()).lower()
        if db_path is not None:
            self.db_path = Path(db_path)
        else:
            self.db_path = DEFAULT_DUCKDB_PATH if self.backend == "duckdb" else DEFAULT_SQLITE_PATH

        if self.backend == "duckdb":
            import duckdb
            self._conn = duckdb.connect(str(self.db_path))
        elif self.backend == "sqlite":
            self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
            self._conn.row_factory = sqlite3.Row
        else:
            raise ValueError(f"Unsupported backend: {self.backend}")

    def execute(self, sql: str, params: Tuple[Any, ...] = ()) -> None:
        self._conn.execute(sql, params)
        if self.backend == "sqlite":
            self._conn.commit()

    def executescript(self, sql_script: str) -> None:
        if self.backend == "sqlite":
            self._conn.executescript(sql_script)
            self._conn.commit()
        else:
            for stmt in sql_script.split(";"):
                s = stmt.strip()
                if s:
                    self._conn.execute(s)

    def fetch_all(self, sql: str, params: Tuple[Any, ...] = ()) -> List[Dict[str, Any]]:
        cur = self._conn.execute(sql, params)
        if self.backend == "sqlite":
            return [dict(r) for r in cur.fetchall()]
        cols = [d[0] for d in cur.description] if cur.description else []
        return [dict(zip(cols, row)) for row in cur.fetchall()]

    def fetch_one(self, sql: str, params: Tuple[Any, ...] = ()) -> Optional[Dict[str, Any]]:
        rows = self.fetch_all(sql, params)
        return rows[0] if rows else None

    def close(self) -> None:
        self._conn.close()
