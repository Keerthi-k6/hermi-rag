---
id: cap-and-consistency-models
title: CAP and Consistency Models
tags: [distributed-systems, consistency, databases]
license: MIT
synthetic: false
---

# CAP and Consistency Models

When data is stored on several machines, a read may not see the latest write. A consistency model states which results
are allowed. The CAP theorem describes one unavoidable trade-off between such guarantees and availability.

## What CAP says

CAP concerns three properties. Consistency here means linearizability. Availability means that every request to a
working node gets a non-error response. Partition tolerance means that the system keeps its promises when messages
between nodes are lost.

Networks do fail, so partitions cannot be opted out of. The real choice appears during a partition. A node that cannot
reach the others either refuses to answer, and gives up availability, or answers with possibly old data, and gives up
consistency. The phrase "pick two of three" hides this, because a distributed store cannot simply choose to have no
partitions.

CP systems, such as etcd, stop serving the minority side. AP systems, such as Cassandra with low consistency levels,
continue on both sides and reconcile afterwards. Many databases let the client choose per request, so a label for the
whole product is often misleading.

## PACELC

CAP says nothing about normal operation. PACELC adds it: if there is a Partition, choose Availability or Consistency;
Else, choose Latency or Consistency. Even with a healthy network, a strongly consistent write must wait for other
replicas, which costs at least a round trip. Across continents that can be more than 100 ms. This part of the
trade-off affects every request, not just the rare failure.

## Strong models

**Linearizability** makes the system behave like a single copy. Once a write completes, every later read sees it or
something newer, in real time order. It applies to single objects.

**Serializability** is about transactions over several objects. The result must equal some serial order of the
transactions, but that order does not have to match real time. Combining both gives strict serializability.

**Snapshot isolation** gives each transaction a consistent view from its start. It is weaker than serializable: two
transactions can read the same data, each update a different row, and together break a rule that each checked. This is
write skew.

## Weaker models

**Causal consistency** keeps related operations in order. If one person replies to a comment, nobody sees the reply
without the comment. Unrelated operations may appear in different orders to different readers.

**Eventual consistency** promises only that replicas converge when writes stop. It says nothing about how long that
takes or what is read in the meantime.

## Session guarantees

Users mostly notice anomalies in their own activity. These guarantees apply to one client session and are cheaper than
linearizability:

- **Read your writes:** after saving a profile, you see the new version.
- **Monotonic reads:** once you have seen a value, you do not see an older one later.
- **Monotonic writes:** your writes are applied in the order you issued them.

They can be provided by sending a session to one replica, or by passing the last seen version with each request and
waiting until a replica has caught up.

## Resolving conflicts

If both sides of a partition accept writes, they must be merged. Last-write-wins picks the higher timestamp and
silently discards the other value, and clock errors can discard the newer one. Version vectors detect that two updates
were concurrent and return both to the application. Conflict-free replicated data types (CRDTs) define merge rules
that always converge, such as counters and sets.

## Choosing a model

Decide per operation, starting with the harm that a stale read would cause. Reserving the last seat, checking a unique
username and moving money need strong guarantees. A like counter or a product description does not. Ask what a user
would see if the data were ten seconds old, and what it would cost to correct a wrong decision later.
