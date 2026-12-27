---
id: clocks-and-event-ordering
title: Clocks and Event Ordering
tags: [distributed-systems, time, consistency]
license: MIT
synthetic: false
---

# Clocks and Event Ordering

On one machine, the order of events is easy to observe. Across machines there is no shared clock, so a question such as
"which update came first" may have no simple answer. Logical clocks replace the question about time with one about
cause and effect.

## Why wall clocks mislead

Quartz clocks drift, commonly by tens of parts per million, which adds up to a few seconds a day if uncorrected. NTP
brings them back in line. Within a data centre the remaining error is often around a millisecond or less, and over the
public internet it can be tens of milliseconds. A misconfigured or overloaded machine can be off by much more.

NTP can also move a clock backwards. A duration computed from two wall-clock readings can therefore be negative. Use
the monotonic clock for timeouts and durations. It never goes back, but its values mean nothing on another machine.

Ordering writes by wall-clock timestamp is risky. If node A's clock is 50 ms ahead of node B's, a write on B that
happens after one on A may get a lower timestamp and be discarded by a last-write-wins rule.

## Happened-before

Event a happened before event b if both are on the same node and a came first, if a is the sending of a message and b
is its receipt, or if a chain of such steps connects them. If neither happened before the other, they are concurrent.
Concurrent does not mean simultaneous. It means that neither could have influenced the other.

## Lamport clocks

Each node keeps a counter. It increases the counter for every local event and attaches it to every message. On
receipt, the node sets its counter to the larger of its own value and the received one, plus one.

If a happened before b, then a has the smaller timestamp. The reverse does not hold: a smaller timestamp does not prove
causality. Adding the node ID as a tie-breaker gives a total order that all nodes agree on, though it is arbitrary for
concurrent events.

## Vector clocks

A vector clock keeps one counter per node. Comparing two vectors element by element shows whether one event preceded
the other or whether they were concurrent. Databases use this idea, often as version vectors with one entry per
replica, to detect conflicting updates and not overwrite one silently.

The size grows with the number of participants. Systems keep it small by counting replicas and not clients, and by
pruning old entries, which can occasionally report a false conflict.

## Hybrid logical clocks

A hybrid logical clock joins physical time and a logical counter in one value. It stays close to wall-clock time, and
it still respects happened-before, because a node that receives a higher timestamp moves its own value forward.
CockroachDB uses this approach. The timestamps can be used for snapshot reads "as of" a time that people understand.

It does not remove uncertainty about real time between nodes that have not communicated. The database must assume a
maximum clock offset and handle values inside that range carefully.

## Bounded uncertainty

Google's Spanner exposes the uncertainty directly. Its TrueTime interface returns an interval that contains the true
time, kept to a few milliseconds with GPS receivers and atomic clocks. A transaction picks a timestamp and waits until
that moment has certainly passed before it reports the commit. The wait makes timestamp order match real order.

## Order in event streams

A partitioned log such as Kafka guarantees order within a partition only. Events that must be processed in sequence
need the same partition key. A total order over the whole topic requires a single partition, which limits throughput.

Even inside a partition, order means the order of arrival at the broker. Mobile devices upload events late and their
clocks are wrong, so event time and arrival order differ. Record both times, and correct obvious device errors by
comparing the device's send time with the server's receive time. For changes to one entity, a version number issued by
its owner is more reliable than any timestamp.
