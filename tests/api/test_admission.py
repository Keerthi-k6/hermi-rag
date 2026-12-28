import asyncio

import pytest

from hermi_rag.api.admission import Admission, Overloaded, RateLimiter


async def test_work_beyond_the_limits_is_turned_away() -> None:
    admission = Admission(max_running=1, max_waiting=1, max_wait_s=5)
    release = asyncio.Event()
    finished: list[int] = []

    async def work(i: int) -> None:
        async with admission.slot():
            await release.wait()
            finished.append(i)

    first, second = asyncio.create_task(work(1)), asyncio.create_task(work(2))
    await asyncio.sleep(0.01)
    with pytest.raises(Overloaded):
        await work(3)
    release.set()
    await asyncio.gather(first, second)
    assert finished == [1, 2]
    await work(4)


async def test_waiting_too_long_gives_up_and_leaks_no_slot() -> None:
    admission = Admission(max_running=1, max_waiting=5, max_wait_s=0.01)
    async with admission.slot():
        with pytest.raises(Overloaded):
            async with admission.slot():
                pass
    async with admission.slot():
        pass


async def test_a_failed_or_cancelled_run_frees_its_slot() -> None:
    admission = Admission(max_running=1, max_waiting=0, max_wait_s=1)

    async def hang() -> None:
        async with admission.slot():
            await asyncio.sleep(60)

    task = asyncio.create_task(hang())
    await asyncio.sleep(0.01)
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)
    with pytest.raises(ValueError):
        async with admission.slot():
            raise ValueError
    admission.check()


def test_rate_limit_is_per_client_and_refills() -> None:
    limiter = RateLimiter(per_minute=60, burst=2)
    assert [limiter.retry_after("a", now=0) for _ in range(3)] == [0, 0, pytest.approx(1)]
    assert limiter.retry_after("b", now=0) == 0
    assert limiter.retry_after("a", now=1.01) == 0


def test_client_table_is_bounded() -> None:
    limiter = RateLimiter(per_minute=60, burst=2)
    for i in range(limiter.MAX_CLIENTS + 10):
        limiter.retry_after(str(i), now=0)
    assert len(limiter._buckets) == limiter.MAX_CLIENTS
