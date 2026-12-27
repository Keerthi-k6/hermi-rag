---
id: sharding-and-consistent-hashing
title: Sharding and Consistent Hashing
tags: [distributed-systems, databases, scalability]
license: MIT
synthetic: false
---

# Sharding and Consistent Hashing

Sharding splits a dataset across machines so that each holds a part. It raises the limits on storage and write
throughput that a single machine imposes. Replication copies data, sharding divides it, and most large systems do both:
each shard has several replicas.

## When to shard

Sharding complicates queries, transactions and operations, so try cheaper measures first: better indexes, a larger
machine, read replicas, caching, archiving old rows. Shard when the write rate or the data size no longer fits on one
node.

## Range sharding

Range sharding assigns contiguous key ranges to shards, for example A to F on the first. Range scans are efficient
because neighbouring keys sit together. The risk is a hot spot: when the key is a timestamp or an increasing ID, all
new writes go to the last shard. Prefixing the key with another field, such as a device ID, spreads the writes.

Systems with range sharding usually split a shard automatically when it grows too large and move the halves.

## Hash sharding

Hash sharding applies a hash function to the key and uses the result to choose the shard. Keys spread evenly, even
sequential ones. In exchange, a range scan has to ask every shard.

The simple formula `hash(key) mod N` has a serious flaw. When N changes, nearly all keys map to a different shard.
Going from 10 to 11 nodes moves about 91% of the keys, which for a cache means an almost complete loss of hits and for
a database a huge copy.

## Consistent hashing

Consistent hashing places both nodes and keys on a ring of hash values. A key belongs to the first node found clockwise
from its position. When a node joins, it takes over only the keys between itself and the previous node, so on average
about 1/N of the keys move. When a node leaves, its keys go to the next node.

With one point per node, the arcs differ a lot in size, and a failed node's whole load falls on a single neighbour.
Virtual nodes fix both: each physical node appears at many ring positions, often 100 or more. The load evens out,
departures are shared among many nodes, and stronger machines can take more positions.

Rendezvous hashing is an alternative without a ring. It scores every node for a key and picks the highest score. It
also moves few keys and is easy to implement, but costs time proportional to the number of nodes per lookup.

## Fixed slots

Many systems hash keys into a fixed number of slots, far more than there are nodes, and keep a table that maps slots
to nodes. Redis Cluster uses 16,384 slots. Rebalancing moves whole slots and updates the table. This gives operators
direct control over placement, whereas a ring decides placement by hashing alone. The number of slots is normally
fixed at creation, so choose it with growth in mind.

## Choosing a shard key

A good key has many distinct values, spreads both data and traffic, and appears in most queries. A query that includes
the key goes to one shard. A query without it is sent to all shards, and the slowest one determines the response
time.

Think about transactions too. Rows that change together should share a shard, since a transaction across shards needs
two-phase commit. In a multi-tenant application, the tenant ID is often a sensible choice until one tenant outgrows a
shard.

Hashing does not help with a single very popular key, because all its requests still go to one place. Cache it,
replicate it, or split it into several subkeys and combine them on read.

## Secondary indexes

A local index covers only the rows of its own shard. Writes are cheap, but a lookup by the indexed field must ask all
shards. A global index is sharded by the indexed field itself. Lookups go to one shard, but a write may touch several,
so such indexes are often updated asynchronously and can be slightly stale.
