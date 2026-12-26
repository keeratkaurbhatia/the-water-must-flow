import { useState } from "react";
import { MapView } from "./map/MapView";
import { useIntegrityStatus, useMeta, usePlacement, useRiskGrid, useRoute, useVillages } from "./api/hooks";
import { dateAtIndex, indexForDate, isHeatwaveDay, monthLabel, replayDayCount } from "./scrubber";

const tabs = [
  { name: "Forecast", aside: "Shai-Hulud watch", detail: "Heat risk across the study grid." },
  { name: "Dispatch", aside: "Sietch run", detail: "Risk-aware water movement." },
  { name: "Sensors", aside: "Listening posts", detail: "Signals from the replay." },
] as const;

export function App() {
  const [dayIndex, setDayIndex] = useState(0);
  const [activeTab, setActiveTab] = useState<(typeof tabs)[number]["name"]>("Forecast");
  const date = dateAtIndex(dayIndex);
  const meta = useMeta();
  const grid = useRiskGrid(date);
  const villages = useVillages();
  const route = useRoute();
  const placement = usePlacement();
  const integrity = useIntegrityStatus();
  const currentTab = tabs.find((tab) => tab.name === activeTab) ?? tabs[0];
  const heatwaveDays = meta.data?.heatwave_days ?? [];
  const ledgerState = integrity.data?.ok ? "sealed" : integrity.data?.ok === false ? "broken" : "checking";

  return (
    <main className="app-shell">
      <header className="topbar">
        <div className="brand-lockup">
          <div>
            <h1>The Water Must Flow</h1>
            <p className="brand-subtitle">Heat-wave water relief · Rajasthan · 2026 replay</p>
          </div>
        </div>
        <div className={`ledger-badge ledger-${ledgerState}`} aria-live="polite">
          <span className="ledger-light" />
          <span>Litany ledger</span>
          <strong>{ledgerState === "sealed" ? "Sealed" : ledgerState === "broken" ? "Broken" : "Checking"}</strong>
        </div>
      </header>

      <div className="workspace">
        <aside className="control-panel corner-panel" aria-label="Replay controls">
          <p className="eyebrow">Study area</p>
          <h2>Western Rajasthan</h2>
          <p className="panel-copy">Jaisalmer, Barmer, Bikaner and Jodhpur</p>
          <div className="panel-rule" />
          <div className="tab-list" role="tablist" aria-label="Decision views">
            {tabs.map((tab) => (
              <button
                className={`view-tab${activeTab === tab.name ? " is-active" : ""}`}
                key={tab.name}
                type="button"
                role="tab"
                aria-selected={activeTab === tab.name}
                onClick={() => setActiveTab(tab.name)}
              >
                <span>{tab.name}</span>
                <small>({tab.aside})</small>
              </button>
            ))}
          </div>
          <section className="tab-detail" aria-live="polite">
            <p className="eyebrow">{currentTab.name}</p>
            <p>{currentTab.detail}</p>
          </section>
          <p className="feed-state" aria-live="polite">
            {meta.loading ? "Connecting to replay" : meta.error ? "Replay metadata unavailable" : "Mock API connected"}
          </p>
        </aside>

        <MapView
          grid={grid.data}
          villages={villages.data}
          route={route.data}
          placement={placement.data}
          loading={grid.loading}
          error={grid.error}
        />

        <aside className="mentat-panel corner-panel" aria-label="Mentat panel reserved">
          <div className="mentat-heading">
            <p className="eyebrow">Explanation</p>
            <h2>Mentat</h2>
          </div>
          <p className="mentat-placeholder">Decision explanations will appear here.</p>
          <p className="mentat-note">Grounded in the replay, forecast intervals and route risk.</p>
          <div className="mentat-foot"><span />Waiting for a grounded run</div>
        </aside>
      </div>

      <section className="time-panel corner-panel" aria-label="Replay time scrubber">
        <div className="time-heading">
          <div>
            <p className="eyebrow">Replay window</p>
            <h2>March — June <span className="numeric">2026</span></h2>
          </div>
          <output className="date-readout numeric" htmlFor="replay-day">{date}</output>
        </div>
        <div className="scrubber-wrap">
          <div className="heatwave-markers" aria-hidden="true">
            {heatwaveDays.map((heatDay) => (
              <span
                className="heatwave-mark"
                key={heatDay}
                style={{ left: `${(indexForDate(heatDay) / (replayDayCount() - 1)) * 100}%` }}
              />
            ))}
          </div>
          <input
            id="replay-day"
            className="scrubber numeric"
            aria-label="Replay date"
            type="range"
            min={0}
            max={replayDayCount() - 1}
            value={dayIndex}
            onChange={(event) => setDayIndex(Number(event.currentTarget.value))}
          />
          <div className="month-ticks" aria-hidden="true">
            {["2026-03-01", "2026-04-01", "2026-05-01", "2026-06-01"].map((month) => (
              <span key={month} style={{ left: `${(indexForDate(month) / (replayDayCount() - 1)) * 100}%` }}>
                {monthLabel(month)}
              </span>
            ))}
          </div>
        </div>
        <p className="heatwave-caption" aria-live="polite">
          {isHeatwaveDay(date, heatwaveDays) ? "Heat-wave day marked from replay metadata." : "Heat-wave markers follow /meta."}
        </p>
      </section>
      <footer className="site-footer">Unofficial fan-made tribute, not affiliated with Dune or its rights holders. <span className="footer-credit">Background photo: <a href="https://www.magnific.com" target="_blank" rel="noreferrer">designed by Oleksandr Ryzhkov - Magnific.com</a></span></footer>
    </main>
  );
}
