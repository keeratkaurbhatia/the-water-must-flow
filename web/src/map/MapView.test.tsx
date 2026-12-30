import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import type { RiskGrid, Villages } from "../api/client";
import { MapView } from "./MapView";

describe("MapView mock geometry handling", () => {
  it("omits an off-grid placeholder village and reports it instead of crashing the shell", () => {
    const grid: RiskGrid = {
      mock: true,
      data_as_of: "2026-01-01T00:00:00Z",
      cells: [
        { lat: 29.45, lon: 69.55, p_heatwave: 0.1, interval_width: 2 },
        { lat: 29.45, lon: 69.65, p_heatwave: 0.2, interval_width: 2 },
        { lat: 29.35, lon: 69.55, p_heatwave: 0.3, interval_width: 2 },
        { lat: 29.35, lon: 69.65, p_heatwave: 0.4, interval_width: 2 },
      ],
    };
    const villages: Villages = {
      mock: true,
      data_as_of: "2026-01-01T00:00:00Z",
      villages: [{
        id: "mock-village-1",
        name: "Mock village 1",
        lat: 0,
        lon: 0,
        population: 100,
        population_known: true,
        need_score: 0.5,
        district: "Mock district 1",
      }],
    };

    const markup = renderToStaticMarkup(
      <MapView mode="Forecast" grid={grid} villages={villages} route={null} placement={null} dispatch={null} loading={false} error={null} />,
    );

    expect(markup).toContain("1 off-grid mock village omitted");
  });
});
