import { afterEach, describe, expect, it, vi } from "vitest";
import { getRiskGrid } from "./client";

const mockServerGrid = {
  mock: true,
  data_as_of: "2026-01-01T00:00:00Z",
  cells: [{ lat: 29.45, lon: 69.55, p_heatwave: 0.2, interval_width: 3 }],
};

afterEach(() => vi.unstubAllGlobals());

describe("typed mock API client", () => {
  it("fetches the selected replay date from the mock server", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => mockServerGrid,
    });
    vi.stubGlobal("fetch", fetchMock);

    const result = await getRiskGrid("2026-05-12");

    expect(fetchMock).toHaveBeenCalledWith("/risk-grid?date=2026-05-12", {
      headers: { Accept: "application/json" },
      signal: undefined,
    });
    expect(result.mock).toBe(true);
    expect(result.cells[0]?.lat).toBe(29.45);
  });

  it("returns a readable error when the mock API responds unsuccessfully", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: false, status: 503 }));
    await expect(getRiskGrid("2026-05-12")).rejects.toThrow("API /risk-grid?date=2026-05-12 returned 503");
  });
});
