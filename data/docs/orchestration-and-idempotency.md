---
id: orchestration-and-idempotency
title: Workflow Orchestration and Idempotent Jobs
tags: [data-engineering, orchestration, reliability]
license: MIT
synthetic: false
---

# Workflow Orchestration and Idempotent Jobs

An orchestrator decides what runs, when, and in which order. Airflow, Dagster and Prefect are common examples. It can
restart failed work, but whether a restart is safe depends on how the job was written.

## What an orchestrator does

Workflows are described as a directed acyclic graph (DAG) of tasks. The orchestrator starts a task when its upstream
tasks succeed, limits how many run at once, retries failures, and records the history of each run.

Compared with cron, the main gain is dependency handling. A cron schedule that starts the report at 03:00 assumes the
load finished by then. On the day the load is slow, the report reads partial data and nothing fails visibly.

Keep heavy processing out of the orchestrator. It should submit work to a warehouse or a cluster and wait for the
result. Large in-process data work competes with the scheduler and the other tasks for memory.

## Idempotent tasks

A task is idempotent if running it twice with the same input leaves the same result as running it once. This matters
because retries are normal: a worker may finish its write and die before reporting success, so the orchestrator runs
the task again.

A plain `INSERT INTO ... SELECT` is not idempotent, since the second run duplicates rows. Safer patterns are:

- **Overwrite a partition.** Replace the whole day in one atomic operation. This is simple and suits date-based tables.
- **Merge by key.** Update existing rows and insert new ones. This needs a reliable unique key.
- **Delete and insert in one transaction.** This works in databases with transactions. Without one, a crash between
  the steps leaves a gap.

External side effects need the same care. When a task sends an email or calls a payment API, store an idempotency key
so that a second attempt is recognised.

## Parameterise by interval, not by now

A job that computes "yesterday" from the current clock gives a different answer when it is rerun next week. Pass the
data interval into the task instead. Airflow provides the start and end of the interval for each run, and the query
filters on those values.

The same applies to other hidden inputs. If a job joins to a reference table that changes, a rerun of an old date uses
today's reference data. Use a versioned snapshot when results must be reproducible.

## Retries, timeouts and alerts

Retry errors that may pass, such as a dropped connection, with increasing delays. Do not retry a syntax error or a
failed data check, because the outcome will be the same. Give each task a timeout, otherwise a hung connection can
hold a slot all night.

Alert on a missed deadline as well as on failure. A task that never started raises no error.

## Backfills

A backfill runs past intervals again, after a bug fix or for a new table. With idempotent, interval-based tasks it is
ordinary scheduling. Before starting one:

1. Limit parallel runs, so that a year of history does not starve today's jobs.
2. Check whether tasks depend on the previous run. If so, intervals must run in order.
3. Confirm that the source still has the old data.
4. Tell downstream owners, because their tables may need a rerun too.

When the logic can handle a wide date range, one large query is often cheaper than 365 small ones.

## Dependencies between workflows

Large graphs become hard to operate, so teams split them. Then one workflow must know that another has finished. A
sensor that polls for a file or partition works but can occupy a worker slot while waiting. Data-aware scheduling,
where a run is triggered when an upstream dataset is updated, removes guesswork about times. Whichever you choose,
signal completion explicitly, for example with a success marker or a committed snapshot. The presence of some files
does not mean that the write is done.
