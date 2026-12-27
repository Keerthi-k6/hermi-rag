---
id: data-quality-checks
title: Data Quality Checks
tags: [data-engineering, data-quality, testing, monitoring]
license: MIT
synthetic: false
---

# Data Quality Checks

A pipeline can finish without errors and still publish wrong numbers. Data quality checks test the data itself, not
only the code that moves it. The aim is that the team learns about a problem before the people who use the table do.

## Dimensions worth measuring

- **Completeness:** required fields are filled, and all expected rows arrived.
- **Uniqueness:** the declared key really identifies one row.
- **Validity:** values follow the allowed type, range or set.
- **Referential integrity:** each foreign key has a matching parent.
- **Consistency:** related numbers agree, such as an order total and the sum of its lines.
- **Freshness:** the newest record is as recent as consumers expect.

Uniqueness deserves priority. A duplicated key on one side of a join multiplies rows on the other, and inflated
revenue is the usual symptom.

## Where to place checks

Check at the boundaries. On ingestion, verify schema, types and row counts against the source, so that bad input is
stopped before it spreads. After transformation, test business rules and keys. Before publication, compare the new
version with the previous one.

The write-audit-publish pattern makes the last step safe. The job writes to a staging table or an unpublished branch,
runs the checks there, and exposes the result only if they pass. Consumers continue to see yesterday's correct data
instead of today's broken data.

## Blocking and warning checks

Not every failure should stop a pipeline. A duplicate primary key or an empty table should block, because publishing
would cause harm. A null rate that moved from 1% to 2% should warn someone and let the run continue.

Give each check a severity, an owner and a note on what to do when it fails. Checks that fail every day and get
ignored are worse than none, since they teach people to skip alerts. Fix them, loosen them or delete them.

## Quarantining bad records

When a few records are invalid, failing the whole load punishes the good ones. Route invalid rows to a quarantine
table with the reason and the source reference, load the rest, and alert if the rejected share passes a threshold.
Someone must review the quarantine table, and there has to be a way to replay corrected rows.

Do not silently replace bad values with a default. A missing price stored as zero looks like a real price afterwards.

## Fixed thresholds and anomaly detection

Fixed rules work for hard constraints: quantity is above zero, discount is between 0 and 1. For volumes and averages,
compare with history instead. Row counts often follow a weekly pattern, so compare a Monday with earlier Mondays.

Statistical detection finds problems that nobody wrote a rule for, but it also flags holidays and promotions. Start
with volume and freshness on important tables, then add column-level monitors where incidents have happened.

## Reconciliation

Reconciliation compares two systems that should agree. Compare row counts and sums per day between source and
warehouse, and set a tolerance for records that are still in transit. For large tables, compare hashes per key range
and drill into the ranges that differ. This catches silent loss, for example a filter that drops rows with an
unexpected status.

## Data contracts

Many failures start with a change made by an upstream team that did not know who depends on the table. A data contract
states the schema, the meaning of fields, the freshness target and the change process. It is most useful when enforced
in the producer's build, so that an incompatible change fails before release and not in the consumer's pipeline at
night.

## Measuring the programme

Track how many incidents were found by checks and how many by users, along with time to detect and time to resolve. If
users still find most problems first, add checks where those incidents occurred. A growing number of tests says little
by itself.
