export const REPLAY_START = "2026-03-01";
export const REPLAY_END = "2026-06-30";

const DAY_MS = 86_400_000;
const startMs = Date.parse(`${REPLAY_START}T00:00:00Z`);
const endMs = Date.parse(`${REPLAY_END}T00:00:00Z`);

export function replayDayCount(): number {
  return Math.floor((endMs - startMs) / DAY_MS) + 1;
}

export function dateAtIndex(index: number): string {
  const safeIndex = Math.max(0, Math.min(replayDayCount() - 1, Math.trunc(index)));
  return new Date(startMs + safeIndex * DAY_MS).toISOString().slice(0, 10);
}

export function indexForDate(date: string): number {
  const value = Date.parse(`${date}T00:00:00Z`);
  if (!Number.isFinite(value)) return 0;
  return Math.max(0, Math.min(replayDayCount() - 1, Math.round((value - startMs) / DAY_MS)));
}

export function monthLabel(date: string): string {
  return new Date(`${date}T00:00:00Z`).toLocaleDateString("en", {
    month: "long",
    timeZone: "UTC",
  });
}

export function isHeatwaveDay(date: string, heatwaveDays: readonly string[]): boolean {
  return heatwaveDays.includes(date);
}
