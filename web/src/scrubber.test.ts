import { describe, expect, it } from "vitest";
import { dateAtIndex, indexForDate, isHeatwaveDay, replayDayCount } from "./scrubber";

describe("replay scrubber", () => {
  it("covers March 1 through June 30, 2026 inclusively", () => {
    expect(dateAtIndex(0)).toBe("2026-03-01");
    expect(dateAtIndex(replayDayCount() - 1)).toBe("2026-06-30");
    expect(replayDayCount()).toBe(122);
  });

  it("clamps indices and maps dates back to their day index", () => {
    expect(dateAtIndex(-1)).toBe("2026-03-01");
    expect(dateAtIndex(999)).toBe("2026-06-30");
    expect(indexForDate("2026-04-01")).toBe(31);
  });

  it("marks only dates supplied by replay metadata", () => {
    expect(isHeatwaveDay("2026-05-12", ["2026-05-12"])).toBe(true);
    expect(isHeatwaveDay("2026-05-13", ["2026-05-12"])).toBe(false);
  });
});
