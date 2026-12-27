---
id: delivery-semantics
title: Delivery Semantics and Exactly-Once Processing
tags: [distributed-systems, streaming, messaging, reliability]
license: MIT
synthetic: false
---

# Delivery Semantics and Exactly-Once Processing

A message passes from a producer to a broker and on to a consumer. Any step can fail, and the sender often cannot tell
whether the message was lost or only the acknowledgement. Delivery semantics describe what the system does in that
situation.

## At-most-once

The sender does not retry, or the consumer records its position before it processes the message. A crash can lose
messages but never repeats them. This is acceptable for high-volume metrics where one missing sample does not matter.

## At-least-once

The sender retries until it gets an acknowledgement, and the consumer records its position only after processing. No
message is lost, but some are handled twice: the consumer may crash after doing the work and before saving its
position. This is the usual default, and it requires consumers that can cope with repeats.

## What exactly-once means

No protocol can guarantee that a message crosses an unreliable network precisely one time. The sender must choose
between trying again and giving up. What systems offer is exactly-once processing: messages may be delivered several
times, but the effect on the stored result is as if each was handled once. The term effectively-once describes this
better.

Always ask where the guarantee ends. A stream processor can protect its own state, but it cannot take back an email it
sent before a crash.

## Deduplication and idempotent consumers

Give every message a stable identifier, created by the producer and unchanged when it is resent. The consumer then has
several options:

- Store processed identifiers and skip those already seen. The store needs an expiry, and the expiry sets how old a
  repeat can be and still be caught.
- Write with an upsert keyed by the identifier, so that a second write changes nothing.
- Save the result and the identifier in the same database transaction. Then a crash cannot separate them.

Setting a value is naturally idempotent. Incrementing a counter is not, so convert increments into recorded events
that are summed, or guard them with an identifier.

## Exactly-once in Kafka

Kafka combines several features. The idempotent producer attaches a producer ID and sequence number to each batch, so
the broker drops duplicates caused by retries within one producer session. Transactions let a producer write to several
partitions and commit consumer offsets as a single unit. Consumers with isolation level `read_committed` skip records
from aborted transactions.

Together these cover the consume, transform and produce cycle inside Kafka. Writing to an external database is outside
the transaction. For that, store the offsets in the database next to the results, or make the write idempotent.

## Two-phase commit sinks

Stream processors such as Flink extend the guarantee to outside systems that support transactions. Output is written
to an open transaction, pre-committed when a checkpoint is taken, and committed once the checkpoint is complete on all
workers. If the job fails in between, the restored job finishes or aborts the pending transactions.

A consequence is that results become visible only at checkpoint intervals. A one-minute interval means up to a minute
of extra delay. The transaction timeout in the target system must be longer than the longest expected outage, or
pre-committed data is thrown away.

## Poison messages

At-least-once delivery combined with a message that always fails gives an endless loop that blocks its partition.
Limit the attempts, then move the message to a dead-letter queue with the error attached. Alert on the queue and
provide a way to replay from it. Moving a message aside breaks ordering for its key, which matters if later messages
depend on it.

## Choosing a guarantee

For most pipelines, at-least-once delivery with idempotent writes is the simplest reliable design. Full transactions
add latency and more failure modes, so use them when duplicates are harmful and the sink cannot deduplicate.
