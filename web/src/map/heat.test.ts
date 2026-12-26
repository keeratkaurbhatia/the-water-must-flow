import { describe, expect, it } from "vitest";
import { heatColor, opacityFromInterval } from "./heat";

describe("risk surface styling", () => {
  it("moves monotonically from sand through spice, ember, and scorch", () => {
    const samples = [0, 1 / 3, 2 / 3, 1].map((heat) => heatColor(heat));
    expect(samples).toEqual([
      [169, 155, 135],
      [183, 101, 61],
      [217, 135, 85],
      [233, 196, 154],
    ]);
    expect(samples.map(([red]) => red)).toEqual([169, 183, 217, 233]);
  });

  it("reduces risk-surface opacity as interval width increases", () => {
    expect(opacityFromInterval(1)).toBeGreaterThan(opacityFromInterval(6));
    expect(opacityFromInterval(6)).toBeGreaterThan(opacityFromInterval(12));
    expect(opacityFromInterval(100)).toBe(opacityFromInterval(12));
  });
});
