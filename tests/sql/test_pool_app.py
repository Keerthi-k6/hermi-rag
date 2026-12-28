"""The worker pool with real processes and a real DuckDB file."""

import asyncio
import os
import signal
from collections.abc import AsyncIterator
from pathlib import Path

import pytest

from hermi_rag.sql import SqlWorkerPool
from hermi_rag.sql.generate import build_database

pytestmark = pytest.mark.app

COUNT = "SELECT COUNT(*) AS n FROM stores"
SLOW = "SELECT COUNT(*) FROM order_items a, order_items b, order_items c WHERE a.quantity * b.quantity > 1"


@pytest.fixture
async def workers(tmp_path: Path) -> AsyncIterator[SqlWorkerPool]:
    build_database(tmp_path / "retail.duckdb")
    instance = SqlWorkerPool(tmp_path / "retail.duckdb", workers=2, timeout_seconds=0.5, max_rows=5)
    yield instance
    await instance.aclose()


async def test_queries_run_and_rejections_are_reported(workers: SqlWorkerPool) -> None:
    results = await asyncio.gather(*(workers.execute(COUNT) for _ in range(8)))
    assert all(result.rows == [[12]] for result in results)
    assert "rejected" in str((await workers.execute("DROP TABLE orders")).error)


async def test_a_slow_query_times_out_without_blocking_the_other_worker(workers: SqlWorkerPool) -> None:
    slow, fast = await asyncio.gather(workers.execute(SLOW), workers.execute(COUNT))
    assert slow.error == "Query timed out"
    assert fast.rows == [[12]]


async def test_a_dead_worker_is_replaced(workers: SqlWorkerPool) -> None:
    for _ in range(2):
        worker = workers._idle.get()
        assert worker is not None
        os.kill(worker._process.pid or 0, signal.SIGKILL)
        worker._process.join()
        workers._idle.put(worker)
    failed = await asyncio.gather(workers.execute(COUNT), workers.execute(COUNT))
    assert [result.error for result in failed] == ["Query failed"] * 2
    assert (await workers.execute(COUNT)).rows == [[12]]


async def test_a_stuck_worker_is_killed(workers: SqlWorkerPool) -> None:
    # A stopped process ignores DuckDB's own timeout, like a parser that never returns.
    stuck = workers._idle.get()
    assert stuck is not None
    os.kill(stuck._process.pid or 0, signal.SIGSTOP)
    workers._idle.put(stuck)
    results = await asyncio.gather(workers.execute(COUNT), workers.execute(COUNT))
    assert sorted(str(result.error) for result in results) == ["None", "Query timed out"]
    assert not stuck._process.is_alive()


def test_a_missing_database_fails_at_startup(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match="failed to start"):
        SqlWorkerPool(tmp_path / "missing.duckdb", workers=1)
