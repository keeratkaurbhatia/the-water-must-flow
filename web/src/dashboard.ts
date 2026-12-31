import type { Dispatch, Forecast, MentatChat } from "./api/client";

export function forecastDetails(forecast: Forecast): string {
  const cell = forecast.cell;
  return `${cell.tmax_pred.toFixed(1)} °C · 90% interval ${cell.lower.toFixed(1)}–${cell.upper.toFixed(1)} °C · ${Math.round(cell.p_heatwave * 100)}% heat-wave chance`;
}

export function depotAssignments(plan: Dispatch, depot: string) {
  return plan.assignments.filter((assignment) => assignment.depot === depot);
}

export function auditSequence(chip: string): number | null {
  const match = /^(?:run\s+)?(\d+)$/i.exec(chip.trim());
  return match && Number(match[1]) > 0 ? Number(match[1]) : null;
}

export function mentatModeLabel(reply: MentatChat): string {
  if (reply.mode === "template mode") return "Template mode";
  return reply.fallback_used || reply.mode === "offline" ? "Recorded Mentat session" : "Live Mentat";
}

export function truthLabel(day: string, heatwaveDays: string[]): string {
  return heatwaveDays.includes(day) ? "Realised heat-wave day" : "No realised heat-wave marker";
}

export function istTime(utc: string): string {
  return new Intl.DateTimeFormat("en-IN", { timeZone: "Asia/Kolkata", day: "numeric", month: "short",
    hour: "numeric", minute: "2-digit", hour12: true }).format(new Date(utc)) + " IST";
}
