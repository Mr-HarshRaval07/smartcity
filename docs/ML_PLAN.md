# SmartCity: ML Plan

**Version 1.1, 29 December 2026.** Replaces 1.0: only the status notes changed, because the data has since been downloaded and the models trained. The method, split and definitions are as frozen before training. Any change to them needs Harsh's approval and a new version number. Results are in the [evaluation report](../ml/reports/report.md), not here.

## 1. What the model answers

1. **Estimate:** how many days from submission until this complaint is closed?
2. **Delay risk:** how likely is it to be unusually slow for its category?

## 2. Data, as verified on 29 December 2026

Source: [NYC 311 Service Requests from 2020 to Present](https://data.cityofnewyork.us/resource/erm2-nwe9.json). On that date it covered 1 January 2020 to 28 December 2026.

The table shows nine complaint types created in 2025. These counts were queried from the live service before anything was downloaded. The report compares the download with this document: they agree, except for the 2 training rows explained in section 4.

| NYC type | Complaints | Have a closing date | Closed within 30 days | Closed within 60 days |
|---|---|---|---|---|
| Street Condition | 70,330 | 95.1% | 94.4% | 94.8% |
| Dirty Condition | 61,047 | 98.2% | 98.1% | 98.2% |
| Illegal Dumping | 39,002 | 99.2% | 98.5% | 99.2% |
| Missed Collection | 42,977 | 100.0% | 99.5% | 100.0% |
| Street Light Condition | 33,835 | 95.8% | 76.8% | 82.2% |
| Water System | 76,692 | 99.3% | 96.6% | 98.5% |
| Sewer | 25,520 | 98.2% | 97.0% | 97.5% |
| Traffic Signal Condition | 47,998 | 100.0% | 98.5% | 99.2% |
| Damaged Tree | 30,089 | 88.3% | 66.1% | 73.6% |
| **Total** | **427,490** | **97.5%** | | |

The last two columns are shares of all complaints and exclude impossible closing dates.

### What the draft got wrong

| Finding | Effect | Decision |
|---|---|---|
| The record counts were correct | None | Keep them |
| **Average days were misleading.** Damaged Tree averaged 37 days, but about half close within roughly a week | A few very old cases pull the average up | Use medians and percentiles |
| **Those averages ignored open complaints.** 10,849 have no closing date, including 12% of Damaged Tree | Slow cases vanish and results look too good | Keep them (section 3) |
| **833 records close before they open.** 824 are streetlights, the same number as that type's "Pending" cases | The date is not a real closure | Treat as still open, after checking the rows. Five sampled rows were all "Pending", with closing dates 1 to 34 days before opening |
| **25,884 records open and close at the same instant**, 17,077 of them Water System | May be automatic or duplicate closures | Investigate, then report results with and without them |
| **Water System is mostly not leaks.** It includes hydrant emergencies and dirty water | Wrong category match | Match by sub-type |

Closures also cluster on certain days (3,467 Water System closures on 24 June 2025), so bulk closing needs checking.

## 3. Handling unresolved complaints

**Problem:** a complaint still open today has an unknown finish time. Training only on finished ones is survivorship bias: the slowest cases disappear.

**Solution: a fixed 60-day window.**
- Use only complaints filed at least 60 days before the data was downloaded, whatever their status.
- For each one we then know for certain whether it closed within 60 days, and when.
- If it did not, its value is recorded as 60, meaning "60 days or more". **Nothing is dropped for being unresolved.**

**Cost:** the model cannot tell 70 days from 300. The app shows "60+ days" at the limit. This matters most for Damaged Tree and Street Light.

Full survival modelling is outside version 1 and is listed as a limitation.

## 4. Time-ordered split

| Set | Filed | All nine types | **Matched sub-types** | Last outcome known by |
|---|---|---|---|---|
| Training | 1 Jan to **30 Dec** 2024 | 397,604 | **301,425** | 28 Feb 2025 |
| Gap | 31 Dec 2024 to 28 Feb 2025 | | | |
| Validation | 1 Mar to 30 Jun 2025 | 151,212 | **107,274** | 29 Aug 2025 |
| Gap | 1 Jul to 31 Aug 2025 | | | |
| Test | 1 Sep to 31 Dec 2025 | 125,301 | **93,643** | 1 Mar 2026 |

The matched figures use the sub-types in section 5 and are before cleaning. Two Illegal Dumping records with a stray sub-type are left out of later counts, so training may differ by 2.

Training stops on 30 December because a complaint filed on 31 December reaches day 60 on 1 March, the first day of validation. All sets have had well over 60 days to finish.

Every matched complaint falls into exactly one group:

| Set | Closed within 60 days | Closed later | No closing date | Impossible date | Total |
|---|---|---|---|---|---|
| Training | 282,992 | 8,054 | 9,711 | 668 | 301,425 |
| Validation | 100,711 | 2,763 | 3,502 | 298 | 107,274 |
| Test | 88,292 | 2,173 | 3,057 | 121 | 93,643 |

The middle three groups are recorded as 60. They are 6.1%, 6.1% and 5.7% of the sets.

**The validation set** chooses the model, settings and risk cut-offs. **The test set** is scored once, at the end. The final model is not refitted on validation or test data in version 1.

**Known limits**
- The test covers autumn and early winter only, not a full year.
- **Streetlights changed over time:** about half closed within 7 days in training, but only 22% in the test period. Expect weaker streetlight results, and do not hide them.
- These totals for the test period were seen while checking the plan. They were not used to set any rule, and must not be used to tune the model.

## 5. Categories

These names were checked and exist in all three periods.

| SmartCity category | NYC type | Sub-types |
|---|---|---|
| Pothole / road | Street Condition | Pothole; Cave-in; Failed Street Repair; Rough, Pitted or Cracked Roads |
| Garbage | Dirty Condition | Trash |
| | Illegal Dumping | Removal Request; Chronic Dumping |
| | Missed Collection | Trash |
| Streetlight | Street Light Condition | Street Light Out; Multiple Street Lights Out; Lamppost Damaged |
| Water leakage | Water System | Leak (WA2); Possible Water Main Break (WA1); Hydrant Running (WC3); Hydrant Running Full (WA4); Hydrant Leaking (WC1) |
| Drainage | Sewer | Sewer Backup (SA); Catch Basin Clogged/Flooding (SC); Street Flooding (SJ); Manhole Overflow (SA1) |
| Traffic signal | Traffic Signal Condition | Controller; Veh Signal Lamp; Pedestrian Signal |
| Tree | Damaged Tree | All six sub-types |
| Public property, Other | None | **No estimate** |

## 6. Inputs and leakage rules

**App model:** category, sub-type, weekday and hour of submission, in the city's local time (New York for training, India for the app).

**Offline comparison only:** month, borough and reporting channel. This measures what the app model gives up by using only inputs that make sense outside New York. It is never deployed.

| Possible leak | Rule |
|---|---|
| Fields written after filing | Never used as inputs: `closed_date`, `status`, `resolution_description`, `resolution_action_updated_date`, `due_date` |
| Outcomes crossing into the next set | 60-day gaps (section 4) |
| Medians, thresholds and category encoding | Calculated from training data only |
| Risk cut-offs and calibration | Validation data only |
| Counts of other complaints | Not used |
| Priority | Not used; NYC has no matching field |

**One leak cannot be ruled out:** NYC publishes the latest category, not the original. If staff corrected it later, the model sees the corrected value. This is listed in the model card.

**Expect modest results.** With so few inputs, the models may barely beat the median. That is a valid finding and will be reported as it is.

## 7. Models and choice

| Model | Role |
|---|---|
| Category median | Required baseline |
| Category + sub-type median | Stronger check: does ML beat a lookup table? |
| Random Forest | Candidate |
| XGBoost | Candidate |

For delay risk, the baseline is the share of slow cases in each category in training.

**Rule, fixed in advance:** use a complex model only if it cuts validation MAE by at least 5% against the best median baseline. Otherwise the app uses the simple one. Delay risk is chosen separately, by PR-AUC.

## 8. Delay-risk definition

A complaint counts as **delayed** if its recorded time is **equal to or more than** its category's threshold:

> threshold = the 80th percentile of its category in the training data, but at least 1 day and at most 60 days

"Equal to" matters: unresolved complaints are recorded as exactly 60, so "more than 60" would miss every one of them.

Expected thresholds, from the training counts. Phase 5 calculates the exact values.

| Category | 80th percentile falls | Result |
|---|---|---|
| Drainage | 1 to 2 days | Used as is |
| Water leakage | 2 to 3 days | Used as is |
| Pothole / road | 3 to 5 days | Used as is |
| Garbage | 3 to 5 days | Used as is |
| Streetlight | 30 to 45 days | Used as is |
| Traffic signal | Under 1 day | **Raised to 1 day**, so about 11% count as delayed |
| Tree | Over 60 days | **Limited to 60 days**, so about 31% count as delayed |

The rule therefore works as a true "slowest 20%" for five categories, and approximately for the other two. Thresholds are saved with the model and not tuned later.

**Low, Medium and High** are cut-offs on the predicted probability. They are chosen on validation data, aiming for at least 50% precision at High. If that is not reachable, the report says so. Calibration is checked on validation data. If probabilities are poorly calibrated, the app shows only Low, Medium or High.

This is not the chance of missing a SmartCity deadline.

## 9. Reporting

| Task | Measures |
|---|---|
| Estimate | MAE in days (main); median error; results per category |
| Delay risk | PR-AUC (main), next to the share of delayed cases; precision and recall at each cut-off |

Also reported: results with and without same-instant closures, an outlier review, permutation importance (measured on validation data), and calibration. MAE is measured on values capped at 60 days, and will be described that way.

**Outliers:** each unusual group is examined and its rule written down. Long durations are not deleted just for being long.

## 10. Files produced

- Model file and checksum
- `metadata.json`: version, data download date, split dates, thresholds, metrics, library versions
- `model_card.md`: use, results, limits
- `ml/manifest.json`: the checksum of every downloaded file
- Raw data is not committed; the script and checksums make it repeatable

## 11. Limits to state publicly

- Trained on New York City. **No accuracy is claimed for Ahmedabad.**
- "Closed" in NYC does not always mean repaired, and differs from an admin-approved fix in SmartCity.
- Checking it locally would need real SmartCity complaints, which a demo will not have.
