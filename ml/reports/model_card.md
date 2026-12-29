# Model card

| | |
|---|---|
| Estimate | category + sub-type median: days from report to closure, up to "60+" |
| Delay risk | xgboost: chance of being unusually slow for the category |
| Inputs | Category, sub-type, weekday and hour of the report |
| Data | NYC 311 Service Requests, downloaded 2026-12-29 |
| Test period | 2025-09-01 to 2025-12-31, 93,643 complaints |
| Test MAE | 5.54 days, with times capped at 60 |
| Test PR-AUC | 0.324; random guessing gives 0.187 |

**Use:** helps an admin see which complaints may be slow. It never sets a priority or a deadline.

**Do not use it** to judge officers, to promise citizens a date, or as evidence about any city other than New York.

## Limits

- Delay risk is weak. High is right 46.4% of the time and finds 4.5% of delayed complaints. A lookup by sub-type and weekday does almost as well.
- It has never been used in real work. Nothing shows that it makes repairs faster.
- Trained on New York City. No accuracy is claimed for Ahmedabad.
- "Closed" in New York does not always mean repaired.
- It cannot tell 70 days from 300: both count as 60.
- The test covers autumn and early winter only.
- New York publishes the latest category of a complaint, not the original. If staff corrected it later, the model saw the corrected value.
- Delay risk is not the chance of missing a SmartCity deadline.
- Public property and Other have no matching data, so they get no estimate.

Full results: [report.md](report.md).
