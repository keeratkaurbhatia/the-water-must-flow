import type { components } from "./types";

export type Meta = components["schemas"]["Meta"];
export type RiskGrid = components["schemas"]["RiskGrid"];
export type Villages = components["schemas"]["Villages"];
export type Route = components["schemas"]["Route"];
export type Dispatch = components["schemas"]["Dispatch"];
export type Placement = components["schemas"]["Placement"];
export type IntegrityStatus = components["schemas"]["IntegrityStatus"];
export type MentatChat = components["schemas"]["MentatChat"];
export type Forecast = components["schemas"]["Forecast"];
export type BacktestSummary = components["schemas"]["BacktestSummary"];
export type IntegrityRecord = components["schemas"]["IntegrityRecord"];
export type TamperDemo = components["schemas"]["TamperDemo"];

export async function getJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  const response = await fetch(path, { headers: { Accept: "application/json" }, signal });
  if (!response.ok) throw new Error(`API ${path} returned ${response.status}`);
  return (await response.json()) as T;
}

export async function postJson<T>(path: string, body: object, signal?: AbortSignal): Promise<T> {
  const response = await fetch(path, {
    method: "POST", headers: { Accept: "application/json", "Content-Type": "application/json" },
    body: JSON.stringify(body), signal,
  });
  if (!response.ok) throw new Error(`API ${path} returned ${response.status}`);
  return (await response.json()) as T;
}

export function getRiskGrid(date: string, signal?: AbortSignal): Promise<RiskGrid> {
  return getJson<RiskGrid>(`/risk-grid?date=${encodeURIComponent(date)}`, signal);
}
