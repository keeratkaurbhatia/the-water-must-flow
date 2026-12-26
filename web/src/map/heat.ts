const ramp = ["#a99b87", "#b7653d", "#d98755", "#e9c49a"] as const;

function rgb(hex: string): [number, number, number] {
  return [1, 3, 5].map((index) => Number.parseInt(hex.slice(index, index + 2), 16)) as
    [number, number, number];
}

export function heatColor(heat: number): [number, number, number] {
  const value = Math.max(0, Math.min(1, heat));
  const scaled = value * (ramp.length - 1);
  const segment = Math.min(ramp.length - 2, Math.floor(scaled));
  const fraction = scaled - segment;
  const from = rgb(ramp[segment]);
  const to = rgb(ramp[segment + 1]);
  return from.map((channel, index) => Math.round(channel + (to[index] - channel) * fraction)) as
    [number, number, number];
}

export function opacityFromInterval(intervalWidth: number): number {
  const bounded = Math.max(0, Math.min(12, intervalWidth));
  return 0.82 - (bounded / 12) * 0.52;
}
