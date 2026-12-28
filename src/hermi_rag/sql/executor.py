"""Run validated queries against a read-only DuckDB file.

The guard is the first barrier. The connection settings are the second, and hold even if the guard is wrong.
"""

from __future__ import annotations

import asyncio
import logging
import math
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime
from datetime import time as clock_time
from decimal import Decimal
from pathlib import Path
from typing import Any

from ..models import SqlResult
from .guard import DEFAULT_ROW_LIMIT, MAX_SQL_LENGTH, SqlRejected, validate
from .schema import SCHEMA_PROMPT

logger = logging.getLogger(__name__)

# One aggregated string can be as large as many rows, so cells are capped as well.
MAX_CELL_CHARS = 2000
MAX_COLUMNS = 50
MAX_RESULT_CHARS = 200_000
_INTERRUPT_INTERVAL_SECONDS = 0.05


class DuckDBExecutor:
    """A `ports.SqlExecutor`. Safe to share between concurrent requests."""

    def __init__(
        self,
        path: Path,
        *,
        max_rows: int = DEFAULT_ROW_LIMIT,
        timeout_seconds: float = 5.0,
        memory_limit: str = "512MB",
        threads: int = 2,
    ) -> None:
        """Open the database. `path` is operator configuration, never request input."""
        import duckdb  # type: ignore[import-not-found,unused-ignore]

        if max_rows < 1 or timeout_seconds <= 0:
            raise ValueError("max_rows and timeout_seconds must be positive")
        self._duckdb = duckdb
        self._max_rows = max_rows
        self._timeout_seconds = timeout_seconds
        self._cursor_lock = threading.Lock()
        self._connection = duckdb.connect(
            str(path),
            read_only=True,
            config={
                "enable_external_access": "false",
                "autoinstall_known_extensions": "false",
                "autoload_known_extensions": "false",
                "memory_limit": memory_limit,
                "max_temp_directory_size": memory_limit,
                "threads": str(threads),
            },
        )
        # Locked last, so that no setting above can be refused because of the lock.
        self._connection.execute("SET lock_configuration = true")

    @property
    def schema_prompt(self) -> str:
        return SCHEMA_PROMPT

    async def execute(self, sql: str) -> SqlResult:
        # In a thread: parsing is slow for some inputs and must not stall other requests.
        return await asyncio.to_thread(self.execute_sync, sql)

    def execute_sync(self, sql: str) -> SqlResult:
        """Validate and run a query. Rejections and failures are reported in `SqlResult.error`."""
        try:
            # One extra row shows whether the result was cut.
            safe_sql = validate(sql, max_rows=self._max_rows + 1)
        except SqlRejected as error:
            return SqlResult(sql=sql[:MAX_SQL_LENGTH], error=f"Query rejected: {error}")
        return self._run(safe_sql)

    def close(self) -> None:
        self._connection.close()

    def _run(self, sql: str) -> SqlResult:
        started = time.perf_counter()
        timed_out = threading.Event()
        try:
            with self._cursor() as cursor, _time_limit(cursor, self._timeout_seconds, timed_out):
                cursor.execute(sql)
                columns = [str(column[0]) for column in cursor.description]
                if len(columns) > MAX_COLUMNS:
                    return SqlResult(sql=sql, error=f"The result has more than {MAX_COLUMNS} columns")
                fetched = cursor.fetchmany(self._max_rows + 1)
        except Exception as error:
            message = "Query timed out" if timed_out.is_set() else self._describe(error)
            return SqlResult(sql=sql, elapsed_ms=_elapsed_ms(started), error=message)
        cut = any(_is_cut(value) for row in fetched for value in row)
        rows = _within_size([[_json_safe(value) for value in row] for row in fetched[: self._max_rows]])
        return SqlResult(
            sql=sql,
            columns=columns,
            rows=rows,
            row_count=len(rows),
            truncated=len(fetched) > len(rows) or cut,
            elapsed_ms=_elapsed_ms(started),
        )

    @contextmanager
    def _cursor(self) -> Iterator[Any]:
        """A cursor is a separate connection to the same database, so queries do not share state."""
        with self._cursor_lock:
            cursor = self._connection.cursor()
        try:
            yield cursor
        finally:
            cursor.close()

    def _describe(self, error: Exception) -> str:
        """Explain errors caused by the query text. Others may contain file paths, so they are hidden."""
        # Type only: the full message can hold query text and cell values.
        logger.warning("SQL query failed: %s", type(error).__name__)
        if isinstance(error, self._duckdb.OutOfMemoryException):
            return "Query exceeded the memory limit"
        if isinstance(error, (self._duckdb.BinderException, self._duckdb.ConversionException)):
            return str(error).partition("\n")[0]
        return "Query failed"


@contextmanager
def _time_limit(cursor: Any, seconds: float, timed_out: threading.Event) -> Iterator[None]:
    """Interrupt the cursor once `seconds` have passed."""
    finished = threading.Event()

    def watch() -> None:
        if finished.wait(seconds):
            return
        timed_out.set()
        cursor.interrupt()
        # An interrupt sent just before the query starts has no effect, so repeat it until the query stops.
        while not finished.wait(_INTERRUPT_INTERVAL_SECONDS):
            cursor.interrupt()

    watcher = threading.Thread(target=watch, name="sql-time-limit", daemon=True)
    watcher.start()
    try:
        yield
    finally:
        finished.set()
        watcher.join()


def _elapsed_ms(started: float) -> float:
    return round((time.perf_counter() - started) * 1000, 3)


def _within_size(rows: list[list[object]]) -> list[list[object]]:
    """Keep whole rows until the result reaches its size limit."""
    size = 0
    for count, row in enumerate(rows):
        size += sum(len(str(value)) for value in row)
        if size > MAX_RESULT_CHARS:
            return rows[:count]
    return rows


def _is_cut(value: object) -> bool:
    return isinstance(value, str) and len(value) > MAX_CELL_CHARS


def _json_safe(value: object) -> object:
    if value is None or isinstance(value, (bool, int)):
        return value
    if isinstance(value, (float, Decimal)):
        number = float(value)
        return number if math.isfinite(number) else None
    if isinstance(value, (datetime, date, clock_time)):
        return value.isoformat()
    return str(value)[:MAX_CELL_CHARS]
