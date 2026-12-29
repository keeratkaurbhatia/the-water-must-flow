# PR-11 baseline sensitivity

This is a post hoc operational sensitivity analysis proposed after the first ablation result. It does not replace that result.
The original `routing_ablation.md` remains unchanged.
All times below are local IST on the day after the issue date. Scoring uses the available hourly UTC bins; 11:00 IST is 05:30 UTC.
The daytime baseline is the mean of CVaR scores at each hour from 08:00 through 18:00 IST, inclusive.

Original result: 1/30 positive scenario baselines; 0/30 paths better than timing alone; 0/30 nonzero realised fastest-route harm scores.

| Baseline | Compared with | Positive scenario baselines | Median scenario CVaR reduction | Median arrival change (h) | Positive realised baselines | Median realised harm reduction |
|---|---|---:|---:|---:|---:|---:|
| original_fastest | best_hour | 1/30 | 1.000 | 0.000 | 0/30 | n/a |
| original_fastest | best_hour_and_path | 1/30 | 1.000 | 0.000 | 0/30 | n/a |
| fixed_11_ist | best_hour | 30/30 | 1.000 | -5.500 | 13/30 | 1.000 |
| fixed_11_ist | best_hour_and_path | 30/30 | 1.000 | -5.500 | 13/30 | 1.000 |
| daytime_mean_ist | best_hour | 30/30 | 1.000 | -7.500 | 27/30 | 1.000 |
| daytime_mean_ist | best_hour_and_path | 30/30 | 1.000 | -7.500 | 27/30 | 1.000 |

Path improved on timing alone in 0/30 pair-days.
Scenario CVaR is a planning score, not an observed health outcome. A reduction percentage is undefined when its baseline is zero.
