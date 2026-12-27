"""Regenerate the 2026 replay-window note from the heat-wave calendar CSV."""

from pathlib import Path

import pandas as pd

from arrakis.features.climatology import select_replay_window


def main() -> None:
    calendar_path = Path("reports/heatwave_calendar.csv")
    calendar = pd.read_csv(calendar_path)
    window = select_replay_window(calendar, 2026)
    dates = window["dates"]
    text = (
        "# 2026 replay window\n\n"
        "Selected the contiguous seven-day window with the greatest total flagged cells, "
        "plus the three observed days immediately before it. Ties select the earlier "
        "window. Missing dates are rejected rather than filled.\n\n"
        f"Seven-day total flagged cells: {window['seven_day_total']}\n\n"
        "Replay dates (10 consecutive observed days):\n\n"
        + "\n".join(f"- {day}" for day in dates)
        + "\n"
    )
    Path("reports/replay_window.md").write_text(text, encoding="utf-8")
    print(f"Wrote reports/replay_window.md ({dates[0]} through {dates[-1]})")


if __name__ == "__main__":
    main()
