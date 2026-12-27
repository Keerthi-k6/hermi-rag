---
id: evaluation-metrics
title: Evaluation Metrics for Models and Search
tags: [machine-learning, evaluation, retrieval]
license: MIT
synthetic: false
---

# Evaluation Metrics for Models and Search

A metric compresses a model's behaviour into a number, and every metric leaves something out. Choose it from the cost
of the errors in use, and do so before comparing models.

## The confusion matrix

A binary classifier has four outcomes: true positives, false positives, true negatives and false negatives. Most
classification metrics are ratios of these.

Accuracy is the share of correct predictions. It is misleading for rare classes. If 1% of transactions are fraud, a
model that never flags anything is 99% accurate.

**Precision** is the share of flagged items that are truly positive. **Recall** is the share of true positives that
were flagged. Raising the decision threshold usually raises precision and always keeps recall equal or lowers it.
Favour precision when acting on a false alarm is expensive, and recall when a miss is.

**F1** is the harmonic mean of the two and is low if either is low. It treats both errors as equally important. The
F-beta version weights recall higher for beta above 1.

## Metrics without a threshold

ROC AUC is the probability that a random positive gets a higher score than a random negative. It does not depend on the
class ratio, which makes it look optimistic for rare events: a small false positive rate over millions of negatives is
still a large number of false alarms.

The precision-recall curve ignores true negatives and shows this problem. Its area is a better summary for imbalanced
data. The baseline is the share of positives, not 0.5.

## Calibration

A model is calibrated if, among cases scored 0.7, about 70% are positive. Ranking metrics do not measure it. It matters
whenever the score is used as a probability, for example to compute expected loss. Check it with a reliability diagram
or the Brier score. Platt scaling and isotonic regression can correct it using held-out data.

## Regression metrics

Mean absolute error (MAE) is in the unit of the target and treats errors in proportion to their size. Root mean squared
error (RMSE) gives large errors more weight. Minimising MAE predicts the median, minimising squared error the mean, so
the results differ for skewed targets.

Mean absolute percentage error fails when actual values are near zero and penalises over-forecasting more than
under-forecasting. For demand forecasts, weighted absolute percentage error, total error divided by total demand, is
more stable.

## Ranking and retrieval metrics

Search systems return ordered lists, so position matters.

- **Recall@k:** the share of all relevant items that appear in the top k.
- **Precision@k:** the share of the top k that is relevant.
- **MRR:** the average of 1/rank of the first relevant result. Suitable when one good answer is enough.
- **nDCG@k:** supports graded relevance and discounts lower positions, scaled by the best possible ordering.

In a RAG system, recall@k of the retriever limits the answer quality, because the generator cannot use a passage it was
never given.

## Offline and online evaluation

Offline scores use past data and are cheap. They can disagree with live results, because users react to what the model
shows and past data only contains outcomes of the old system. An A/B test measures the real effect. Decide the primary
metric, the sample size and the duration in advance. Stopping as soon as the result looks significant inflates false
positives.

Add guardrail metrics such as latency, complaints or refund rate, which must not get worse while the main metric
improves.

## Reporting results honestly

Keep a held-out set that is not used for tuning. Each decision based on a test set leaks some information about it.

Give a confidence interval, for example by bootstrapping over questions or users. On 50 test questions, a gap of two
percentage points is a single question and proves nothing. Compare with a simple baseline, and report results for
important segments, since a better average can hide a group that got worse.
