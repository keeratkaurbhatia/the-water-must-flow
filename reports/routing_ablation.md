# PR-11 routing ablation

Scenario harm is a planning score, not observed health outcomes.
PR-09 nominal 90% intervals covered 80.74% on 2025, so scenario tails are exploratory.
PR-10 cosine hourly shape had 2.342 C RMSE; realised harm uses real 2026 hourly data.
Scenarios per forecast: 200, sampled with replacement from 2024 whole-day maps {'1': 122, '2': 122, '3': 122}.
Candidate search is a two-pass approximation: risk uses free-flow arrival hours. Every candidate's final CVaR uses true edge arrival times over all scenarios.
Real pairs: 10; evaluated pair-days: 30; population unknown: 30; issue days: ['2026-05-27', '2026-05-28', '2026-05-29'].
Positive fastest-route CVaR: 1/30 pair-days. Percentage reductions below use only that positive-baseline subset.
Path better than timing alone: 0/30; nonzero realised fastest-route harm: 0/30.
Connected candidate villages by depot: {'Jaisalmer': 16800, 'Barmer': 16800, 'Bikaner': 16800, 'Jodhpur': 16800}.
Corridor nodes min/max: [14939, 212035]; edges min/max: [28685, 386499].
Median extra snap distance: 2.117 km; last-mile travel time uses config/router.yaml and is included in arrival; harm scoring covers graph edges only.
One-plan median/max seconds: 1.954/9.643.
Single-search and full-plan benchmark: {'search_seconds': 0.058305694999944535, 'plan_seconds': 3.2557420900000125, 'corridor_nodes': 82205, 'corridor_edges': 150306}

| Variant | CVaR reduction median [Q25,Q75] vs fastest | Arrival increase h median [Q25,Q75] | Realised harm median |
|---|---:|---:|---:|
| fastest_hour | 0.000 [0.000,0.000] | 0.00 [0.00,0.00] | 0.000 |
| timing_only | 1.000 [1.000,1.000] | 0.00 [0.00,0.00] | 0.000 |
| timing_and_path | 1.000 [1.000,1.000] | 0.00 [0.00,0.00] | 0.000 |

Median path gain over timing alone: 0.000. A nonpositive value means the path optimiser did not improve this sample.
No sampled path improved CVaR beyond departure timing.
All sampled fastest-route realised harm scores were zero; this ablation cannot establish a realised harm reduction.
