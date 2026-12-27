---
id: batch-vs-streaming
title: Batch and Stream Processing
tags: [data-engineering, streaming, architecture]
license: MIT
synthetic: false
---

# Batch and Stream Processing

Batch and streaming jobs often compute the same thing. The difference is how they treat input. A batch job reads a
bounded dataset, finishes, and exits. A streaming job reads an unbounded one, so it has to decide when a result is
complete enough to publish even though more input may still arrive.

## How batch processing works

A batch run has a clear start and end. The engine knows the full input before it starts, so it can sort, choose join
strategies from statistics, and retry a failed task by reading the same files again. Resources are released when the
job ends.

The cost is delay. If a job runs hourly and takes ten minutes, a record can be seventy minutes old before it shows up
in a report. Running the job more often reduces the delay but raises overhead, because every run pays for startup,
planning and small output files.

Batch is a good fit for financial close, large backfills, model training sets, and any report that people read once a
day.

## How stream processing works

A streaming job runs continuously and keeps state between records: running counts, open windows, or rows waiting for a
join partner. That state must survive a crash, so engines such as Flink take periodic checkpoints of state together
with the input positions they correspond to. After a failure the job restores the last checkpoint and replays input
from that position.

State is the main operational burden. A join between two streams without a time bound keeps every row forever. Set a
time-to-live or a join window so that old state can be dropped.

## Windows, watermarks and late data

Aggregating an endless stream requires windows. Tumbling windows are fixed and do not overlap. Sliding windows
overlap, so a record can belong to several. Session windows close after a gap in activity for a key.

Windows should normally use event time, meaning when something happened, and not processing time, meaning when the
engine saw it. With processing time, replaying a day of data puts all of it in the wrong windows.

A watermark is the engine's estimate that no more events older than a given time will arrive. When the watermark
passes the end of a window, the window can be emitted. A watermark that trails by five minutes tolerates five minutes
of disorder and delays results by about the same amount. Events that arrive after that are late. The usual choices are
to drop them, send them to a side output, or keep the window open for an allowed lateness and publish a correction.

An idle input partition can hold the watermark back and stop all windows from closing. Most engines have an idleness
setting to exclude such partitions.

## Micro-batching

Micro-batching sits between the two models. Spark Structured Streaming, in its default mode, repeatedly runs small
batch jobs over whatever arrived since the last one. Latency is typically from hundreds of milliseconds to minutes.
It reuses batch planning and makes atomic output commits simpler, at the price of a latency floor.

## Lambda and Kappa architectures

The Lambda architecture runs both paths: a streaming layer for quick approximate results and a batch layer that later
replaces them with accurate ones. It works, but the same logic lives in two codebases that slowly diverge.

The Kappa architecture keeps only the streaming path. History is corrected by replaying the log through a new version
of the job and switching readers to the new output. This needs a log with enough retention, or an archive that can be
read as a stream.

## Choosing between them

Start from the decision that uses the data. If nobody acts on a number within the hour, streaming adds on-call work
without benefit. Good reasons to stream include fraud checks, alerting, inventory that is shown to customers, and
features for online models.

Compare total cost as well. A streaming job holds its resources all day, including at night when traffic is low. An
incremental batch job every fifteen minutes is often enough, and it is easier to test, rerun and reason about.
