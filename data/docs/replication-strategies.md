---
id: replication-strategies
title: Replication Strategies
tags: [distributed-systems, databases, availability]
license: MIT
synthetic: false
---

# Replication Strategies

Replication keeps copies of the same data on several machines. It allows a system to survive the loss of a machine,
serve more reads, and place data closer to users. The difficulty lies entirely in handling changes.

## Single-leader replication

One node, the leader or primary, accepts all writes and sends them to followers in log order. Followers can serve
reads. This is the default model in PostgreSQL and MySQL. Since there is one place where writes are ordered, there are
no write conflicts.

The limits are clear as well: all writes go through one machine, and if it fails, writes stop until another takes
over.

## Synchronous and asynchronous copies

With synchronous replication the leader waits for a follower to confirm before it reports success. A confirmed write
exists on at least two machines. But a slow or dead follower blocks writes.

With asynchronous replication the leader answers immediately. It is fast, and follower problems do not affect
writers, but transactions that have not yet been shipped are lost if the leader's disk dies.

A common compromise is semi-synchronous: wait for any one of several followers. Losing one follower then does not stop
writes, and there is always a second copy.

## Replication lag

Asynchronous followers trail the leader, usually by milliseconds, sometimes by minutes during heavy load or a long
transaction. A user who updates an address and is then sent to a follower may see the old one.

Ways to handle it include reading from the leader for a short time after a write, sending each user to the same
follower, or waiting until the follower has reached a known log position. Monitor lag, and remove followers from the
read pool when they fall too far behind.

## Failover

When the leader fails, a follower is promoted. The steps are to detect the failure, choose the follower with the most
recent log, redirect clients, and keep the old leader from accepting writes when it returns.

Detection uses timeouts. A short timeout causes needless failovers during a brief pause; a long one extends the
outage. The dangerous case is split brain, where two nodes both believe they are leader and accept different writes.
Prevent it with a majority vote on leadership and by fencing off the old leader, for example by cutting its access to
storage.

With asynchronous replication, the promoted follower may lack the last writes. The old leader then has to discard them
or be rebuilt.

## Multi-leader replication

Several nodes accept writes and exchange them, often one per region. Local writes are fast and each region works
during a network cut. The price is conflicts: two regions can change the same row before they hear from each other.
Avoid conflicts by giving each record a home region. Otherwise define a merge rule. Ordinary auto-increment keys and
uniqueness constraints do not work across leaders without extra measures.

## Leaderless replication and quorums

In Dynamo-style systems, the client or a coordinator sends each write to all N replicas and waits for W
confirmations. Reads ask R replicas and take the newest version. If R + W > N, the sets overlap and a read reaches at
least one replica with the latest confirmed write. With N = 3, W = 2 and R = 2 is common.

This is weaker than it sounds. Concurrent writes, failed partial writes and sloppy quorums, where substitute nodes
accept writes, can still give stale results. It is not linearizable by default.

Replicas that missed writes catch up through read repair, when a read notices an old copy, and through anti-entropy, a
background process that compares hash trees and copies the differences.

## Replication is not backup

A mistaken `DELETE` is copied to all replicas within milliseconds. Keep separate backups with point-in-time recovery
and test restoring them. Replication protects against machine failure, while backups protect against human and
software error.
