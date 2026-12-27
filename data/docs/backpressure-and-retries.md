---
id: backpressure-and-retries
title: Backpressure, Retries and Overload
tags: [distributed-systems, reliability, performance]
license: MIT
synthetic: false
---

# Backpressure, Retries and Overload

Systems usually fail under load through feedback. A component slows down, its callers wait and retry, the extra
requests slow it down more, and the problem spreads. The methods here limit how much work enters a system and how
failures are repeated.

## Backpressure

Backpressure is a signal from a slow consumer that makes the producer slow down. TCP does this with its receive
window. In a stream processor, full network buffers block the upstream operator, and the effect travels back to the
source, which then reads less.

The alternative is an unbounded queue, which hides the problem until memory runs out. A long queue also adds delay:
with 10,000 waiting items and a service rate of 500 per second, a new item waits 20 seconds. By then the caller may
have given up. Use bounded queues, and decide what happens when they are full: block, reject or drop.

Not every producer can be slowed. Users and sensors do not wait. In those cases a durable log absorbs bursts, and the
consumer catches up later. Consumer lag is then the number to watch. If it grows during normal traffic, capacity is
too low.

## Timeouts

A call without a timeout can hold a thread or connection for ever. Set the timeout from observed latency, for example
slightly above the 99.9th percentile. Pass the remaining time along the call chain as a deadline, so that a service
does not work on a request whose caller has already left.

## Retries with backoff and jitter

Retry only errors that may be temporary, such as a connection reset, HTTP 503 or HTTP 429. An invalid request will
fail every time. Also make sure that the operation is idempotent, or send an idempotency key, because a timed-out call
may have succeeded.

Wait longer after each attempt, typically doubling up to a maximum. Add jitter, a random part of the delay. Without
it, clients that failed at the same moment come back at the same moment, and the service receives waves of traffic.
Full jitter picks a random delay between zero and the current maximum. If the server sends a `Retry-After` header,
follow it.

## Retry storms

Retries multiply across layers. If three services in a chain each make three attempts, one user request can become 27
calls at the bottom. Retry at one layer only, usually the one closest to the failing call or the outermost, and let
the others pass the error on.

A retry budget sets a global limit, such as retries being at most 10% of normal requests. During a full outage this
keeps the added load small, whereas a fixed count per request would triple it.

## Circuit breakers

A circuit breaker stops calls to a dependency that is failing. When the error rate passes a threshold, it opens and
calls fail immediately. After a pause it lets a few test requests through. If they succeed it closes, otherwise it
opens again.

This frees the caller's resources and gives the dependency time to recover. Decide what the caller does meanwhile: use
a cached value, leave out a part of the page, or return a clear error.

## Load shedding and rate limiting

When demand exceeds capacity, serving some requests well is better than serving all of them too late. Load shedding
rejects excess work early, before expensive processing, and drops low-priority traffic first.

Rate limiting protects against individual heavy clients. A token bucket allows short bursts up to the bucket size and
a steady rate after that.

Bulkheads separate resources, such as one connection pool per dependency, so that one slow dependency cannot use up
all threads.

## Recovering from overload

A system can stay overloaded after the trigger is gone, because retries and backlog keep it busy. Recovery then
requires reducing load below the normal level: turn off retries, drop the old backlog, or let traffic back in stages.
Caches should be warmed before full traffic returns. Test this in advance, since the settings are hard to get right
during an incident.
