---
id: feature-stores-and-leakage
title: Feature Stores and Data Leakage
tags: [machine-learning, features, mlops]
license: MIT
synthetic: false
---

# Feature Stores and Data Leakage

A model learns from features computed over history and later receives features computed live. If the two differ, or if
training data contains information that would not have been available, the model looks good offline and disappoints in
production. Feature stores exist largely to prevent these two problems.

## What a feature store contains

A feature store has two storage layers. The offline store holds the full history of feature values, usually in a
warehouse or lake, and is used to build training sets. The online store holds the latest value for each entity in a
key-value database, and answers within milliseconds during inference.

Around them sit a registry with definitions, owners and versions, and jobs that compute features and write them to
both layers. Loading values from offline to online is often called materialisation.

## Training-serving skew

Skew arises when training and serving compute a feature differently. A typical case is a data scientist who writes the
feature in SQL and an engineer who writes it again in Java for the service. Small differences in time zones, null
handling or rounding are enough to shift predictions.

Remedies are to define each feature once and use that definition in both paths, or to log the feature values used at
prediction time and train on the log. Logging is simple and exact, but a new feature needs weeks of logging before
there is enough data to train on.

To detect skew, sample live requests, recompute their features offline, and compare.

## Kinds of leakage

Leakage means that training uses information that would be missing when the prediction is made.

- **Target leakage:** a feature is a consequence of the label. A `cancellation_reason` column predicts churn perfectly
  because it is filled in only after a customer has left.
- **Temporal leakage:** a feature includes later data, such as an average over the whole year used for a prediction in
  March.
- **Train-test contamination:** a scaler, imputer or feature selection step is fitted on all rows before the split.
- **Group leakage:** records of the same patient or customer are in both training and test sets, so the model
  recognises the individual.

An offline score that seems too good is the most common sign. Check the most important features first and ask when each
value became known.

## Point-in-time joins

A point-in-time join prevents temporal leakage. For each labelled event at time t, it takes the most recent feature
value with a timestamp at or before t. Joining to the latest value instead would give the model knowledge of the
future.

Two details are easily missed. First, use the time at which the value became available, not only the time it describes.
Yesterday's totals that are computed at 06:00 were not known at 02:00. Second, set a maximum age, so that a value from
two years ago is treated as missing.

This resembles joining facts to a type 2 dimension, where validity ranges select the right version.

## Splitting data correctly

For data with a time order, train on the past and test on a later period. A random split lets the model learn from days
that surround the test rows. Leave a gap between the periods if labels take time to arrive: when churn is defined over
30 days, the last 30 days before the test period have labels that overlap with it.

Fit all preprocessing on the training part only. Putting it in one pipeline object with the model makes this automatic
during cross-validation.

## Freshness

Each feature needs a freshness target. A customer's country can be updated daily, while the number of card payments in
the last ten minutes is useful only if it is computed from a stream. Streaming features cost more to run and to
backfill, so confirm offline that freshness improves the model.

## When you do not need one

A team with one batch model that scores a table every night can use well-tested SQL and dated snapshots. A feature
store pays off with several models that share features, or with online inference that needs fast lookups.
