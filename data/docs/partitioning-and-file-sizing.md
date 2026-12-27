---
id: partitioning-and-file-sizing
title: Table Partitioning and File Sizing
tags: [data-engineering, storage, performance]
license: MIT
synthetic: false
---

# Table Partitioning and File Sizing

The physical layout of a table in object storage decides how much data a query has to open. Two choices matter most:
which columns divide the table into partitions, and how large the files inside each partition are.

## What partitioning does

Partitioning groups rows by the value of one or more columns, traditionally in directories such as
`order_date=2025-03-01/`. When a query filters on the partition column, the planner drops the other partitions before
reading any file. This is partition pruning. It works on metadata alone, so it is cheaper than row group skipping,
which needs file footers.

Partitions are also useful units of work. A job can replace one day, a retention policy can remove one month, and two
jobs can write to different partitions without conflict.

## Choosing a partition key

A good key appears in most filters, has a moderate number of distinct values, and spreads data fairly evenly. Dates
usually qualify. Customer identifiers usually do not: a million customers produce a million directories with tiny
files.

A rough guide is that each partition should hold at least one full-sized file, and preferably several. If a table
grows by 200 MB a day, daily partitions are already on the small side and monthly ones may be better. Combining keys
multiplies the count: 365 days times 50 regions times 24 hours is 438,000 partitions a year.

Pruning only happens when the engine can relate the filter to the key. In a table partitioned by `order_date`, a
filter on `created_at` reads everything. Wrapping the key in a function can have the same effect in some engines.

## The small files problem

Every file costs a listing entry, an open request, a footer read and a scheduling decision. Ten thousand files of 1 MB
take much longer to scan than eighty files of 128 MB, although the bytes are the same. The metadata also grows and
planning slows down.

Small files usually come from frequent commits by streaming writers, from too many partitions, or from a high number
of write tasks. If 200 tasks each hold rows for 30 partitions, a single write can create 6,000 files. Shuffling rows by
partition key before the write brings this down.

## Target file size

Between 128 MB and 1 GB suits most analytical tables. Smaller targets are better when rows are updated often, because
copy-on-write updates rewrite whole files. Very large files limit parallelism if they contain few row groups, and they
make retries expensive.

## Compaction

Compaction rewrites many small files into fewer large ones without changing the logical rows. Run it on partitions
that have stopped receiving writes, such as yesterday's, so that it does not conflict with active writers. Table
formats such as Delta Lake and Iceberg commit compaction as a transaction, so readers see either the old files or the
new ones. The old files remain on storage until a separate cleanup removes them.

## Clustering inside partitions

For columns with too many values to partition by, sort or cluster the rows within files. Sorting by `customer_id`
narrows the minimum and maximum values stored for each row group, so a lookup for one customer skips most of them.
Z-ordering interleaves several columns so that filters on any of them get some benefit. It helps each individual
column less than a plain sort on that column would.

Bucketing hashes rows into a fixed number of files by key. Two tables bucketed the same way on the join key can be
joined without a shuffle. The bucket count is hard to change later.

## Handling skew

A key with one dominant value creates one very large partition and one slow task. Typical fixes are to add a second
key for the heavy value only, to add a random salt and aggregate twice, or to let the engine split skewed partitions
at run time. Check the distribution of the key before choosing it, since averages hide skew.
