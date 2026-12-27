---
id: drift-monitoring
title: Drift and Model Monitoring
tags: [machine-learning, monitoring, mlops]
license: MIT
synthetic: false
---

# Drift and Model Monitoring

A deployed model does not change, but the world it was trained on does. Its quality can fall without any error in the
logs. Monitoring has to notice this and help to find the reason.

## Types of drift

**Covariate or data drift** is a change in the input distribution. A new marketing campaign brings younger customers,
for example. The relationship between inputs and outcome may still hold.

**Concept drift** is a change in that relationship. Fraudsters change tactics, so the same behaviour now means
something else. Inputs can look unchanged while predictions become wrong.

**Label or prior drift** is a change in how common each outcome is, such as a default rate that doubles in a recession.

Drift can be sudden, gradual or seasonal. A December pattern that returns each year is not a reason to raise an alarm.

## Rule out pipeline faults first

Most sudden shifts come from data problems. A field changes from dollars to cents, an upstream join begins to return
nulls, or a new category appears. Check schema, null rates, ranges and freshness before looking for changes in the
world. Retraining on broken data makes the fault permanent.

## Measuring input drift

Compare a recent window with a reference, usually the training data or a stable past period.

- **Population stability index (PSI)** compares the shares of binned values. A widely used rule of thumb reads below
  0.1 as stable, 0.1 to 0.25 as moderate, and above 0.25 as large. These limits are convention, not theory.
- **Kolmogorov-Smirnov test** compares two continuous distributions by the largest gap between their cumulative
  curves.
- **Chi-squared test** compares category counts.
- **Jensen-Shannon divergence** gives a bounded distance for either kind.

With millions of rows, statistical tests flag differences too small to matter. Use the size of the effect and not only
the p-value. Univariate tests also miss changes in combinations of features. Training a classifier to tell reference
rows from recent ones can find those: if it does much better than chance, the data has shifted.

## Monitoring without labels

Labels often arrive late. A loan default is known after months. Until then, watch the distribution of predictions, the
average confidence, the share of missing features and the rate of fallback answers. These are indirect signs. They show
that something changed but not whether accuracy fell.

To get earlier evidence, label a small random sample by hand. Sampling only low-confidence cases gives a biased
estimate.

## Monitoring with labels

Once outcomes are known, compute the same metric as in offline evaluation, by prediction date and by segment. Match
each outcome to the prediction made at the time, with a stored prediction ID and model version.

Watch for feedback effects. If the model blocks a payment, nobody learns whether it was fraud. Letting a small random
share pass unblocked keeps the evaluation honest, at a known cost.

## Alerting

An alert on every feature produces noise. Rank features by importance and alert on the few that matter, on prediction
drift, and on business outcomes. Require the condition to last for several windows. Each alert should name an owner
and a first step.

## Responding to drift

1. Confirm that the pipeline is healthy.
2. Find the affected features and segments.
3. Estimate the effect on quality with recent labels.
4. Decide: do nothing, adjust the threshold, retrain, or redesign features.

Drift in an unimportant feature may need no action. Changes in class frequency can sometimes be handled by
recalibration alone.

## Retraining

Scheduled retraining is simple and works when change is gradual. Triggered retraining reacts faster but depends on good
signals. In both cases, evaluate the new model against the current one on recent data, release it to a small part of
the traffic first, and keep the old version ready for rollback.

The training window is a compromise. A short window follows recent behaviour but forgets rare events and seasons. A
long one is stable and slow to adapt. Weighting recent rows more is a middle way.
