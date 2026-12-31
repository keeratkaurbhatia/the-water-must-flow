import { describe, expect, it } from "vitest";
import type { Dispatch, Forecast, MentatChat } from "./api/client";
import { auditSequence, depotAssignments, forecastDetails, mentatModeLabel, truthLabel } from "./dashboard";

describe("dashboard decisions", () => {
  it("shows the inspected forecast interval and heat chance", () => {
    const forecast = { cell: { lat: 27, lon: 72, tmax_pred: 43.25, lower: 40.1, upper: 46.4, p_heatwave: 0.37 } } as Forecast;
    expect(forecastDetails(forecast)).toContain("43.3 °C · 90% interval 40.1–46.4 °C · 37%");
  });

  it("keeps the plan table at the selected depot", () => {
    const plan = { assignments: [
      { depot: "Jaisalmer", tanker: "1", village: "A", person_days: 77, cvar_harm: 0 },
      { depot: "Barmer", tanker: "2", village: "B", person_days: 70, cvar_harm: 1 },
    ] } as Dispatch;
    expect(depotAssignments(plan, "Jaisalmer").map((row) => row.village)).toEqual(["A"]);
  });

  it("accepts only a valid audit run chip for the drawer", () => {
    expect(auditSequence("run 412")).toBe(412);
    expect(auditSequence("412")).toBe(412);
    expect(auditSequence("run 0")).toBeNull();
    expect(auditSequence("answer 412")) .toBeNull();
  });

  it("labels the revealed day from observed markers", () => {
    expect(truthLabel("2026-05-27", ["2026-05-27"])).toBe("Realised heat-wave day");
    expect(truthLabel("2026-05-26", ["2026-05-27"])).toBe("No realised heat-wave marker");
  });

  it("makes offline and template answers visible", () => {
    expect(mentatModeLabel({ mode: "gemini", fallback_used: true } as MentatChat)).toBe("Recorded Mentat session");
    expect(mentatModeLabel({ mode: "template mode", fallback_used: false } as MentatChat)).toBe("Template mode");
  });
});
