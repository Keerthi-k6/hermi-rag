"""Run SQL in worker processes that can be killed.

A query that ignores its timeout, stalls the parser or exhausts memory costs one worker, not the API.
"""

from __future__ import annotations

import asyncio
import logging
import multiprocessing
import queue
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from multiprocessing.connection import Connection
from pathlib import Path
from typing import Any

from ..models import SqlResult
from ..observability.metrics import SQL_WORKER_RESTARTS
from .executor import DuckDBExecutor
from .guard import MAX_SQL_LENGTH
from .schema import SCHEMA_PROMPT

logger = logging.getLogger(__name__)

# Time for DuckDB to stop by itself before the process is killed.
GRACE_SECONDS = 1.0
START_SECONDS = 30.0
_ADDRESS_SPACE_BYTES = 4 * 1024**3


def _serve(connection: Connection, path: str, options: dict[str, Any]) -> None:
    if sys.platform == "linux":
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (_ADDRESS_SPACE_BYTES, _ADDRESS_SPACE_BYTES))
    executor = DuckDBExecutor(Path(path), **options)
    connection.send("ready")
    while True:
        try:
            sql = connection.recv()
        except (EOFError, KeyboardInterrupt):
            return
        connection.send(executor.execute_sync(sql).model_dump())


class _Worker:
    def __init__(self, path: Path, options: dict[str, Any]) -> None:
        # Spawn, not fork: the parent runs threads, whose locks a forked child would inherit.
        context = multiprocessing.get_context("spawn")
        self._connection, child = context.Pipe()
        self._process = context.Process(target=_serve, args=(child, str(path), options), daemon=True)
        self._process.start()
        child.close()
        try:
            if not self._connection.poll(START_SECONDS):
                raise RuntimeError("the SQL worker did not start in time")
            self._connection.recv()
        except (EOFError, RuntimeError):
            self.kill()
            raise RuntimeError("the SQL worker failed to start") from None

    def run(self, sql: str, seconds: float) -> dict[str, Any] | None:
        """Return the result, or None when the worker did not answer in time."""
        self._connection.send(sql)
        if not self._connection.poll(seconds):
            return None
        result: dict[str, Any] = self._connection.recv()
        return result

    def kill(self) -> None:
        self._process.kill()
        self._process.join()
        self._connection.close()


class SqlWorkerPool:
    """A `ports.SqlExecutor` with one query per worker process at a time."""

    def __init__(
        self, path: Path, *, workers: int = 2, timeout_seconds: float = 5.0, max_rows: int = 200
    ) -> None:
        if workers < 1:
            raise ValueError("workers must be positive")
        self._path = path
        self._options = {"max_rows": max_rows, "timeout_seconds": timeout_seconds}
        self._deadline = timeout_seconds + GRACE_SECONDS
        self._idle: queue.SimpleQueue[_Worker | None] = queue.SimpleQueue()
        self._closing = threading.Event()
        # As many threads as workers, so a thread always finds a worker waiting.
        self._threads = ThreadPoolExecutor(workers, thread_name_prefix="sql")
        self._workers = workers
        for _ in range(workers):
            self._idle.put(_Worker(path, self._options))

    @property
    def schema_prompt(self) -> str:
        return SCHEMA_PROMPT

    async def execute(self, sql: str) -> SqlResult:
        return await asyncio.get_running_loop().run_in_executor(self._threads, self._run, sql)

    async def aclose(self) -> None:
        self._closing.set()
        await asyncio.to_thread(self._threads.shutdown, True, cancel_futures=True)
        for _ in range(self._workers):
            if worker := self._idle.get():
                worker.kill()

    def _run(self, sql: str) -> SqlResult:
        worker = self._idle.get()
        try:
            # None marks a worker that could not be replaced earlier.
            worker = worker or _Worker(self._path, self._options)
            try:
                result = worker.run(sql, self._deadline)
            except (EOFError, OSError):
                worker = self._replace(worker, "died")
                return SqlResult(sql=sql[:MAX_SQL_LENGTH], error="Query failed")
            if result is None:
                worker = self._replace(worker, "timeout")
                return SqlResult(sql=sql[:MAX_SQL_LENGTH], error="Query timed out")
            return SqlResult.model_validate(result)
        finally:
            self._idle.put(worker)

    def _replace(self, worker: _Worker, reason: str) -> _Worker | None:
        SQL_WORKER_RESTARTS.labels(reason).inc()
        logger.warning("replacing a SQL worker: %s", reason)
        worker.kill()
        if self._closing.is_set():
            return None
        try:
            return _Worker(self._path, self._options)
        except RuntimeError as error:
            logger.error("%s", error)
            return None
