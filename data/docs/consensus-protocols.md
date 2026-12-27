---
id: consensus-protocols
title: Consensus with Raft and Paxos
tags: [distributed-systems, consensus, fault-tolerance]
license: MIT
synthetic: false
---

# Consensus with Raft and Paxos

Consensus lets a group of machines agree on a value, or on an ordered list of values, even when some of them crash or
messages are lost. It sits under coordination services such as etcd and ZooKeeper, and under databases that keep
several copies of each shard in agreement.

## What must hold

A consensus protocol has a safety property and a liveness property. Safety: no two nodes decide different values.
Liveness: a decision is eventually reached.

The FLP result shows that in a fully asynchronous network, with even one node that may crash, no deterministic
protocol can guarantee both. Practical protocols keep safety always and make progress only when the network behaves
well enough for timeouts to be useful. During a bad period they stall. They do not return conflicting answers.

## Majorities

Decisions require a majority of the members. Any two majorities share at least one node, so a later decision always
involves someone who knows about the earlier one.

A cluster of 2f + 1 nodes survives f failures. Three nodes tolerate one failure and five tolerate two. Four nodes also
tolerate only one, because the majority is then three, so even sizes add cost without adding tolerance. Larger
clusters are slower to write, since more acknowledgements are needed.

## Raft in outline

Raft organises the work around a leader and splits time into numbered terms.

**Leader election.** Followers expect regular heartbeats. If a follower hears nothing for its election timeout, it
becomes a candidate, increases the term and asks for votes. Each node votes once per term, and a majority wins.
Timeouts are randomised so that two candidates rarely split the vote repeatedly.

**Log replication.** Clients send commands to the leader, which appends them to its log and sends them to followers.
An entry is committed once a majority has stored it, with one restriction: a leader only counts replicas for entries
from its own term, and older entries are committed along with them. Committed entries are applied to the state machine
in log order.

**Election restriction.** A node refuses to vote for a candidate whose log is less up to date than its own. This
ensures that a new leader already holds every committed entry.

## Terms and stale leaders

A leader that is cut off may not know it was replaced. It cannot commit anything, because it cannot reach a majority,
and when it sees a higher term it steps down. It could still answer reads with old data, however. To give linearizable
reads, the leader confirms its position with a round of heartbeats first, or relies on a time-based lease that assumes
bounded clock drift.

Outside systems need protection too. A process that held a lock, paused, and woke up after the lock expired may still
write. A fencing token, a number that grows with each lock grant, lets the storage reject the older holder.

## Paxos and its relatives

Basic Paxos agrees on a single value in two phases. In the prepare phase a proposer collects promises from a majority
and learns of any value that was already accepted. In the accept phase it asks the majority to accept a value.
Multi-Paxos keeps a stable leader so that the first phase can be skipped for most entries.

Raft and Multi-Paxos do similar work. Raft restricts leadership and log shape more strictly, which makes it easier to
explain and implement.

These protocols assume nodes that crash or go silent but do not lie. Byzantine fault tolerant protocols handle
arbitrary behaviour and need at least 3f + 1 nodes to survive f faulty ones.

## Operating a consensus cluster

Every commit waits for a disk flush on a majority, so slow disks cause leader changes. Give the cluster fast disks and
watch flush latency. Set the election timeout well above the usual round-trip time.

Change membership one node at a time, or with the protocol's joint configuration, to avoid two separate majorities.
Take snapshots so that the log does not grow forever.

Use consensus for small, important state: configuration, leader identity, shard maps. Passing all bulk data through a
single group limits throughput to what one leader can handle. Databases avoid this by running many groups, one per
shard.
