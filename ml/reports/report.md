# Evaluation report

Written by `evaluate.py`. Method and definitions: [ML plan](../../docs/ML_PLAN.md).
Data: NYC 311, downloaded 2026-12-29. Sets by filing date: train 2024-01-01 to 2024-12-30; validation 2025-03-01 to 2025-06-30; test 2025-09-01 to 2025-12-31.

**Every time is capped at 60 days**, including in the error figures. Unresolved complaints count as 60.

## Result

- **Time estimate: category + sub-type median.** The best machine learning model changed validation MAE by -0.6% against the best median. The rule set in advance needed a cut of at least 5%. Test MAE: 5.54 days.
- **Delay risk: xgboost.** Test PR-AUC 0.324, against 0.190 for the category baseline and 0.187 for guessing at random.

## Data check

| Set | Closed within 60 days | Closed later | No date | Impossible date | Total |
|---|---|---|---|---|---|
| Train, plan | 282,992 | 8,054 | 9,711 | 668 | 301,425 |
| Train, downloaded | 282,990 | 8,054 | 9,711 | 668 | 301,423 |
| Validation, plan | 100,711 | 2,763 | 3,502 | 298 | 107,274 |
| Validation, downloaded | 100,711 | 2,763 | 3,502 | 298 | 107,274 |
| Test, plan | 88,292 | 2,173 | 3,057 | 121 | 93,643 |
| Test, downloaded | 88,292 | 2,173 | 3,057 | 121 | 93,643 |

Two Illegal Dumping rows with an unmatched sub-type explain the difference of 2 in training, as the plan expected.

## Time estimate

Validation, used to choose:

| Model | MAE (days) | Median error (days) |
|---|---|---|
| category median | 5.86 | 0.82 |
| category + sub-type median | 5.68 | 0.84 |
| random forest | 5.65 | 0.77 |
| xgboost | 5.74 | 1.03 |

Test, scored once on 2026-12-29:

| Model | MAE (days) | Median error (days) |
|---|---|---|
| category median | 5.75 | 0.92 |
| category + sub-type median | 5.54 | 0.94 |
| random forest | 5.54 | 0.89 |
| xgboost | 5.59 | 1.08 |

Test MAE in days for each category:

| Category | category median | category + sub-type median | random forest | xgboost |
|---|---|---|---|---|
| Drainage | 1.31 | 1.13 | 1.14 | 1.23 |
| Garbage | 2.41 | 2.24 | 2.20 | 2.24 |
| Pothole / road | 5.92 | 5.82 | 5.70 | 5.86 |
| Streetlight | 13.13 | 12.93 | 12.98 | 12.79 |
| Traffic signal | 0.70 | 0.71 | 0.70 | 0.83 |
| Tree | 17.72 | 16.77 | 16.97 | 17.01 |
| Water leakage | 3.78 | 3.75 | 3.76 | 3.96 |

Test median error in days for each category:

| Category | category median | category + sub-type median | random forest | xgboost |
|---|---|---|---|---|
| Drainage | 0.14 | 0.23 | 0.20 | 0.35 |
| Garbage | 0.82 | 0.85 | 0.83 | 0.91 |
| Pothole / road | 0.78 | 0.90 | 0.65 | 0.96 |
| Streetlight | 3.39 | 3.44 | 4.01 | 3.37 |
| Traffic signal | 0.06 | 0.07 | 0.06 | 0.25 |
| Tree | 8.03 | 8.34 | 9.52 | 9.19 |
| Water leakage | 0.23 | 0.37 | 0.37 | 1.04 |

## Delay risk

A complaint is delayed if it takes at least as long as its category's threshold:

| Category | Threshold (days) |
|---|---|
| Drainage | 1.46 |
| Garbage | 3.94 |
| Pothole / road | 3.98 |
| Streetlight | 43.01 |
| Traffic signal | 1.00 |
| Tree | 60.00 |
| Water leakage | 2.25 |

Validation (20.4% delayed):

| Model | PR-AUC | Medium or above: precision / recall (flagged) | High: same |
|---|---|---|---|
| category share | 0.237 | 30.1% / 13.6% (9,900) | none flagged / 0.0% (0) |
| random forest | 0.367 | 32.0% / 75.9% (51,916) | 49.0% / 4.6% (2,061) |
| xgboost | 0.368 | 32.2% / 74.6% (50,760) | 51.0% / 3.5% (1,523) |

Test (18.7% delayed):

| Model | PR-AUC | Medium or above: precision / recall (flagged) | High: same |
|---|---|---|---|
| category share | 0.190 | 19.1% / 11.2% (10,295) | none flagged / 0.0% (0) |
| random forest | 0.322 | 27.3% / 72.7% (46,757) | 44.5% / 5.7% (2,238) |
| xgboost | 0.324 | 27.2% / 71.5% (46,195) | 46.4% / 4.5% (1,709) |

### How much the model adds

The category baseline is weak, because it gives every complaint in a category the same risk. Simple lookup tables that also use the sub-type come much closer to the model:

| Validation | PR-AUC |
|---|---|
| category + sub-type share | 0.340 |
| sub-type + weekday share | 0.361 |
| xgboost | 0.368 |

These tables were added after the test set had been scored, so they are compared on validation only and took no part in choosing the model. The chosen model is ahead of the best one by 0.007. Most of the improvement over the category baseline therefore comes from knowing the sub-type, not from machine learning. High finds only 4.5% of the delayed complaints in the test set, so most delays are not flagged.

Cut-offs, chosen on validation: Medium from 0.204, High from 0.465. High is the lowest cut-off with at least 50% precision on 500 or more rows. Medium is the average share of delayed complaints.

### Calibration

| Validation rows | Predicted | Actually delayed |
|---|---|---|
| 37,005 | 6.0% | 6.6% |
| 18,673 | 15.0% | 15.8% |
| 21,620 | 25.1% | 25.9% |
| 22,347 | 34.4% | 33.5% |
| 6,932 | 43.9% | 43.9% |
| 585 | 55.9% | 54.7% |
| 112 | 64.4% | 62.5% |

Average gap: 0.007 on validation, 0.030 on test. The app shows probabilities only if the validation gap is 0.05 or less, so it shows them.

## Which inputs matter

How much worse the validation score gets when one input is shuffled: extra days of MAE for the estimate, lost PR-AUC for risk. Category and sub-type overlap, so their figures should be read together.

| Input | Estimate | Delay risk |
|---|---|---|
| sub_type | 0.595 | 0.149 |
| weekday | 0.000 | 0.023 |
| category | 0.526 | 0.010 |
| hour | 0.000 | 0.008 |

Adding month, borough and reporting channel, which the app does not use, gives a validation MAE of 5.66 with XGBoost and a PR-AUC of 0.397.

## Unusual records

| Category | Usual closures a day | Busiest day | Opened and closed at the same instant |
|---|---|---|---|
| Drainage | 41 | 228 | 374 |
| Garbage | 272 | 784 | 0 |
| Pothole / road | 136 | 375 | 4,362 |
| Streetlight | 7 | 153 | 761 |
| Traffic signal | 57 | 423 | 616 |
| Tree | 8 | 366 | 0 |
| Water leakage | 77 | 782 | 3,867 |

Training set. Closures cluster on some days, which suggests bulk closing. Same-instant closures may be automatic. The rule for both is to keep them, because nothing in the data proves which ones are wrong. Closing dates before the opening date are treated as unresolved.

Test results without same-instant closures: category + sub-type median MAE 5.68 days; xgboost PR-AUC 0.327.

## Settings

Settings were tried on 60,000 training rows and compared on validation, then the best was fitted on the full training set.

| Model | Estimate | Delay risk |
|---|---|---|
| random forest | {'min_samples_leaf': 100} | {'min_samples_leaf': 100} |
| xgboost | {'max_depth': 3, 'n_estimators': 300, 'learning_rate': 0.1} | {'max_depth': 3, 'n_estimators': 300, 'learning_rate': 0.1} |
