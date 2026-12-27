---
id: open-table-formats
title: Open Table Formats
tags: [data-engineering, storage, lakehouse, transactions]
license: MIT
synthetic: false
---

# Open Table Formats

A directory of Parquet files is not a table in the database sense. Nothing says which files belong together, two
writers can overwrite each other, and a reader can see half of a write. Open table formats such as Apache Iceberg,
Delta Lake and Apache Hudi add a metadata layer that solves these problems on ordinary object storage.

## Tracking files explicitly

The older Hive convention defines a table as whatever files are in its directories. Reading it needs directory
listings, and a job that fails halfway leaves stray files that readers pick up.

A table format instead records the exact list of data files. Delta Lake keeps an ordered transaction log of JSON
commits with periodic checkpoint files. Iceberg uses a tree: a metadata file points to snapshots, a snapshot points to
a manifest list, and manifests list data files with column statistics. A file that is not listed is not part of the
table, whatever the directory contains.

## Atomic commits and concurrency

A writer first uploads its data files, which nobody can see yet. It then publishes them in one atomic step: swapping a
pointer in a catalog for Iceberg, or creating the next numbered log entry for Delta.

Concurrency is optimistic. Each writer assumes it is alone, and at commit time checks whether someone else committed
first. If the other change does not conflict, for example an append to a different partition, the writer retries the
commit on top of it. If both modified the same files, one fails and must redo its work. Many small concurrent updates
to one table therefore perform badly.

Readers use the snapshot they started with, so a long query is not affected by later commits. This is snapshot
isolation.

## Time travel and rollback

Because old snapshots stay available, a query can read the table as of an earlier version or timestamp. This helps to
reproduce a report, compare results before and after a change, or restore a table after a bad write.

Time travel is limited by retention. Expiring snapshots, or running `VACUUM` in Delta, deletes data files that no
retained version needs. After that, those versions cannot be read. It is not a replacement for backups, because
dropping the table or deleting the bucket loses the history too.

## Schema and partition evolution

Iceberg gives each column a permanent numeric identifier, so renaming or reordering columns is a metadata change and
old files are still read correctly. Delta offers similar behaviour through column mapping.

Iceberg also has hidden partitioning. The table declares a transform such as `day(event_ts)`, and a filter on
`event_ts` is pruned automatically, without a separate date column. The partition scheme can change over time: new
data uses the new layout and old files keep the old one.

## Updates and deletes

There are two strategies for changing rows:

- **Copy-on-write** rewrites every file that contains a changed row. Reads stay fast, writes are expensive.
- **Merge-on-read** writes small delete files or change logs next to the existing data, and readers combine them.
  Writes are fast, but reads slow down until compaction folds the changes in.

Use copy-on-write for tables that are read often and changed in daily batches. Use merge-on-read for frequent small
changes, such as a change data capture feed, and schedule compaction with it.

## Maintenance tasks

Tables need regular care: compact small files, expire old snapshots, remove orphan files left by failed writes, and in
Iceberg rewrite manifests when there are too many. Set the orphan file age well above the longest running write.
Otherwise the cleanup can delete files that a writer has uploaded but not yet committed.

## Choosing a format

The formats have become similar, so engine support usually decides. Check that every engine you use can both read and
write the format version you plan to enable, since newer features such as deletion vectors make a table unreadable for
older clients. Also check catalog support, because access control and multi-engine commits depend on the catalog.
