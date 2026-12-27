---
id: parquet-columnar-storage
title: Parquet and Columnar Storage
tags: [data-engineering, storage, file-formats, performance]
license: MIT
synthetic: false
---

# Parquet and Columnar Storage

Analytical queries tend to read a few columns from many rows. A row-oriented file forces the reader through every
field of every row. A columnar file stores the values of each column together, so the reader fetches only what the
query names. Apache Parquet is the most common open columnar file format.

## File layout

A Parquet file is split horizontally into row groups. Within a row group, each column has one column chunk, and each
chunk is divided into pages. Pages are the unit of encoding and compression, about 1 MB by default in many writers.

Metadata sits in a footer at the end of the file. It holds the schema, the position of every column chunk, and
statistics such as minimum, maximum and null count. A reader fetches the footer first, then issues range reads for the
chunks it needs. Because the footer is written last, a file whose writer crashed is unreadable, and a Parquet file
cannot be appended to in place.

## Encoding and compression

Encoding uses knowledge of the data type and value patterns. Compression then works on the encoded bytes.

- **Dictionary encoding** replaces repeated values with small integers that point into a dictionary page. It works
  well for low-cardinality columns such as country. When the dictionary grows past a size limit, writers fall back to
  plain encoding for the rest of the chunk.
- **Run-length encoding and bit packing** store repeated or small integers compactly.
- **Delta encoding** stores differences between neighbours and suits timestamps and increasing identifiers.

For the general codec, Snappy and LZ4 favour speed, while Zstandard usually gives smaller files at a modest CPU cost.
Gzip is small but slow to read. Compression is applied per page, so Parquet files stay splittable whichever codec is
used. This differs from a gzip-compressed CSV file, which one task must read from the start.

## Projection and predicate pushdown

Projection pushdown means reading only the selected columns. `SELECT *` gives up this benefit.

Predicate pushdown uses statistics to avoid reading data. If a filter asks for `amount > 1000` and a row group's
maximum is 800, the whole group is skipped. The optional page index extends the same idea to individual pages. Bloom
filters help with equality lookups on high-cardinality columns, where min and max values are too wide to exclude
anything.

Skipping depends on the order of the data. If values are scattered at random, almost every row group covers the full
range and nothing can be skipped. Sorting by a commonly filtered column before writing makes the ranges narrow. It
also improves compression, because similar values end up next to each other.

## Choosing row group size

Larger row groups mean longer sequential reads, better encoding and less metadata. They also need more memory in the
writer, which buffers a full group before flushing, and they make skipping coarser. Values between 128 MB and 512 MB
are common for distributed engines. DuckDB counts rows instead, with a default of 122,880 rows per group.

One row group is typically the smallest unit of parallel work. A file with a single huge row group may be read by one
thread only.

## Nested data and schema evolution

Parquet stores lists and structs by flattening them to leaf columns with repetition and definition levels, which record
where lists start and where values are null. A query for one nested field can read just that leaf.

Each file has its own schema. Readers can combine files where later ones have extra columns by filling nulls. Matching
is often done by name, so a renamed column appears as a new one. Table formats solve this by assigning stable column
identifiers.

## When not to use it

Parquet is a poor choice for fetching or updating single rows, for tiny files where the footer outweighs the data, and
for record-at-a-time messages. Avro, a row-oriented format, is common for messages and for landing data that will be
read in full. A frequent pattern is to ingest as Avro and convert to Parquet for analysis.
