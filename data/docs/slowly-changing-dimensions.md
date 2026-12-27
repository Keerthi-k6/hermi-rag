---
id: slowly-changing-dimensions
title: Slowly Changing Dimensions
tags: [data-engineering, data-modeling, warehousing]
license: MIT
synthetic: false
---

# Slowly Changing Dimensions

Dimension tables describe the things that facts refer to: customers, products, stores. Their attributes change now and
then. A customer moves to another region, or a product gets a new category. The modelling question is whether past
facts should be reported with the old attribute or the new one.

## Type 1: overwrite

Type 1 replaces the old value. The table stays small and queries are simple. The cost is that history is rewritten: if
a customer moves from North to South, last year's sales for that customer now appear under South, and a report run
today does not match the one saved last year.

Use it for corrections, such as a misspelled name, and for attributes nobody analyses over time.

## Type 2: add a row

Type 2 keeps every version. When a tracked attribute changes, the current row is closed and a new one is inserted.
Typical columns are:

- a surrogate key, unique for each version;
- the natural or business key, shared by all versions;
- `valid_from` and `valid_to`;
- an `is_current` flag for convenience.

Facts store the surrogate key of the version that was valid when the event happened. Joining on it gives the
historically correct attributes without a date condition.

If facts carry only the business key, the join needs a range condition: the event time is at or after `valid_from` and
before `valid_to`. Use half-open intervals so that a moment on the boundary matches exactly one version. Joining on
the business key alone matches all versions and multiplies the facts, a common cause of inflated totals.

## Type 3 and other variants

Type 3 adds a column for the previous value, such as `previous_region`. It supports a before-and-after comparison for
one planned change, for example a sales territory reorganisation. It cannot hold a longer history.

Type 0 never changes the attribute, which suits an original signup date. Type 4 moves fast-changing attributes to a
separate history or mini-dimension. Type 6 combines types 1, 2 and 3: history rows that also carry the current value,
so reports can group by either.

One table can mix types. A customer dimension might track region as type 2 and overwrite the phone number.

## Loading a type 2 dimension

For each incoming record, compare the tracked attributes with the current version. Hashing the tracked columns makes
the comparison short, as long as nulls and separators are handled consistently.

1. If the business key is new, insert a version.
2. If the hash is unchanged, do nothing.
3. If it changed, set `valid_to` on the current row and insert the new version starting at the same moment.

Do both writes of step 3 in one transaction. A `MERGE` statement can do this by feeding changed records twice, once to
close and once to insert. Running the load again should create no new versions.

Snapshot-based loads only see the state at load time. If an attribute changes twice in a day, a daily snapshot misses
the middle value. A change data capture feed provides each change with its commit time.

## Late arrivals

A fact can arrive before its dimension record. Insert a placeholder row with the business key and unknown attributes,
then fill it in later. Do not drop the fact.

A dimension change can also arrive late, with an effective date in the past. Then an existing version must be split,
and facts already loaded for that period may need their surrogate keys updated.

## Practical limits

Tracking too many attributes creates many versions and a table that is no longer slowly changing. Track only what
someone will analyse. For values that change daily, such as an account balance, use a periodic snapshot fact table.

Some teams store a full daily copy of each dimension instead. Storage is cheap, and the join on date is easy to
understand. It becomes wasteful for very large dimensions with few changes.
