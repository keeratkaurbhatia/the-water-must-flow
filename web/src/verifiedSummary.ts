import type { BacktestSummary } from "./api/client";
import forecast from "../../reports/pr08_summary.json";
import intervals from "../../reports/pr09_summary.json";
import routing from "../../reports/pr11_summary.json";
import dispatch from "../../reports/pr12_heat_need_tie_v3_summary.json";

const score = (model: string) => forecast.scores.find((row) =>
  row.block === "test" && row.group === "all" && row.lead === 3 && row.model === model)?.rmse;
const fleetOne = dispatch.rows.filter((row) => row.variant === "planner" && row.fleet_per_depot === 1);
const delivered = fleetOne.reduce((sum, row) => sum + row.person_days, 0);
const harm = fleetOne.reduce((sum, row) => sum + row.realised_harm, 0);

export const verifiedSummary: BacktestSummary = {
  mock: false,
  data_as_of: "2026-05-29T00:00:00Z",
  metrics: {
    coverage_2025_90: intervals.result.test_90_coverage,
    forecast_rmse_2025_lead3: score("LightGBM") ?? 0,
    persistence_rmse_2025_lead3: score("persistence") ?? 0,
    routing_path_gain_median_2026: routing.path_gain_over_timing_median,
    person_days_per_realised_harm_fleet1_2026: harm > 0 ? delivered / harm : 0,
  },
};
