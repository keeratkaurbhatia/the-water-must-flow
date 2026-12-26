import type { components } from "./types";

export type Meta = components["schemas"]["Meta"];
export type RiskGrid = components["schemas"]["RiskGrid"];
export type Villages = components["schemas"]["Villages"];
export type Route = components["schemas"]["Route"];
export type Placement = components["schemas"]["Placement"];
export type IntegrityStatus = components["schemas"]["IntegrityStatus"];

export async function getJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  const response = await fetch(path, { headers: { Accept: "application/json" }, signal });
  if (!response.ok) throw new Error(`API ${path} returned ${response.status}`);
  return (await response.json()) as T;
}

export function getRiskGrid(date: string, signal?: AbortSignal): Promise<RiskGrid> {
  return getJson<RiskGrid>(`/risk-grid?date=${encodeURIComponent(date)}`, signal);
}
