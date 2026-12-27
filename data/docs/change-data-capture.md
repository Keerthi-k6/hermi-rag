---
id: change-data-capture
title: Change Data Capture
tags: [data-engineering, ingestion, databases, streaming]
license: MIT
synthetic: false
---

# Change Data Capture

Change data capture (CDC) turns inserts, updates and deletes in a source database into a feed that other systems can
consume. It is used to keep a warehouse, cache or search index close to an operational database without copying whole
tables again and again.

## Query-based capture

The simplest method polls the source: select rows where `updated_at` is greater than the last value seen. It needs
only read access and an index on that column.

It has three gaps. Deleted rows vanish without trace, because there is nothing left to select. Several updates between
two polls collapse into the last one. And rows can be missed when a transaction sets its timestamp early but commits
after the poll has already moved past that time. Re-reading a short overlap period on each poll and deduplicating by
key reduces the last problem.

## Log-based capture

Databases already record every committed change in a log: the write-ahead log in PostgreSQL, the binary log in MySQL.
A log-based connector such as Debezium reads it as a replica would. It sees deletes, sees every intermediate update,
preserves commit order, and puts little load on query processing.

The setup needs more care. In PostgreSQL the connector uses a logical replication slot, and the server keeps log
segments until the slot's consumer confirms them. If the connector stops for a weekend, the log can fill the disk of
the production database. Monitor slot lag and set a limit on how much log a slot may retain, accepting that a
connector past the limit needs a new snapshot.

Whether the old row values appear in an update event also depends on configuration. PostgreSQL's replica identity
controls this: by default only the key columns of the old row are logged.

## Trigger-based capture

Triggers write each change to a side table inside the same transaction. This works on databases whose log is not
accessible, but every write now does extra work, and the triggers have to be maintained as tables change.

## Snapshots and the handover

A new consumer needs the existing rows as well as future changes. The connector records a log position, reads the full
table, then streams changes from the recorded position. Some changes will appear both in the snapshot and in the
stream, so the consumer must handle duplicates. Incremental snapshot methods read the table in chunks by primary key
while streaming continues, which avoids one long-running read.

## Applying changes downstream

A change event usually carries an operation type, the before and after images, a source position and a commit
timestamp. To apply a set of events to a target table:

1. Partition the feed by primary key so that changes to one row stay in order.
2. Keep only the latest event per key within the set, using the log position and not the wall-clock timestamp.
3. Merge into the target: delete, update or insert according to the operation.
4. Ignore events whose position is not newer than the one stored on the target row.

Steps 2 and 4 make the merge safe to repeat. A delete should be kept as a tombstone for a while, otherwise a delayed
older update could bring the row back.

Many teams also append the raw events to a history table. It costs storage, but the current state can be rebuilt from
it, and it is a natural input for dimension history.

## Schema changes

A column added at the source appears in new events only. Adding a nullable column is usually safe. Renames look like a
drop plus an add, and type changes may break the merge. Use a schema registry with compatibility checks, and agree
with the owning team on how changes are announced.

## The outbox pattern

Raw table changes expose internal table design to every consumer. With an outbox, the application writes a business
event to an outbox table in the same transaction as its state change, and CDC publishes only that table. This avoids
the dual-write problem, where a service updates its database and then fails before publishing a message.
