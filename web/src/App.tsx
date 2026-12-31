import { useState } from "react";
import { MapView } from "./map/MapView";
import { useDispatch, useIntegrityStatus, useMeta, usePlacement, useRiskGrid, useRoute, useVillages } from "./api/hooks";
import { dateAtIndex, indexForDate, isHeatwaveDay, monthLabel, replayDayCount } from "./scrubber";
import { postJson, type MentatChat } from "./api/client";

const tabs = [
  { name: "Forecast", aside: "Shai-Hulud watch", detail: "Heat risk across the study grid." },
  { name: "Dispatch", aside: "Sietch run", detail: "Risk-aware water movement." },
  { name: "Sensors", aside: "Listening posts", detail: "No sensor observations are in this replay bundle." },
] as const;

export function App() {
  const [dayIndex, setDayIndex] = useState(0);
  const [activeTab, setActiveTab] = useState<(typeof tabs)[number]["name"]>("Forecast");
  const [mentatQuestion, setMentatQuestion] = useState("");
  const [mentatReply, setMentatReply] = useState<MentatChat | null>(null);
  const [mentatError, setMentatError] = useState("");
  const [mentatBusy, setMentatBusy] = useState(false);
  const meta = useMeta();
  const replayDates = meta.data?.mock === false ? meta.data.replay_dates : null;
  const maxDayIndex = (replayDates?.length ?? replayDayCount()) - 1;
  const selectedIndex = Math.min(dayIndex, maxDayIndex);
  const date = replayDates?.[selectedIndex] ?? dateAtIndex(selectedIndex);
  const grid = useRiskGrid(date);
  const villages = useVillages(date);
  const route = useRoute(meta.data?.mock === true);
  const placement = usePlacement(meta.data?.mock === true);
  const dispatch = useDispatch(date, activeTab === "Dispatch");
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
            <p>{activeTab === "Dispatch" ? dispatch.loading ? "Loading dispatch assignments" : dispatch.error ? dispatch.error :
              dispatch.data ? `${dispatch.data.assignments.length} assignments for ${date}` : currentTab.detail : currentTab.detail}</p>
          </section>
          <p className="feed-state" aria-live="polite">
            {meta.loading ? "Connecting to replay" : meta.error ? "Replay metadata unavailable" :
              meta.data?.mock ? "Mock API connected" : "Verified replay connected"}
          </p>
        </aside>

        <MapView
          mode={activeTab}
          grid={grid.data}
          villages={villages.data}
          route={route.data}
          placement={placement.data}
          dispatch={dispatch.data}
          loading={grid.loading}
          error={grid.error}
        />

        <aside className="mentat-panel corner-panel" aria-label="Mentat">
          <div className="mentat-heading">
            <p className="eyebrow">Explanation</p>
            <h2>Mentat</h2>
          </div>
          <form onSubmit={async (event) => {
            event.preventDefault();
            if (!mentatQuestion.trim() || mentatBusy) return;
            setMentatBusy(true);
            setMentatError("");
            try {
              setMentatReply(await postJson<MentatChat>("/mentat/chat", { message: mentatQuestion.trim() }));
            } catch (error) {
              setMentatError(error instanceof Error ? error.message : "Mentat unavailable");
            } finally {
              setMentatBusy(false);
            }
          }}>
            <label className="eyebrow" htmlFor="mentat-question">Ask Mentat</label>
            <input id="mentat-question" value={mentatQuestion} maxLength={2000}
              onChange={(event) => setMentatQuestion(event.currentTarget.value)} />
            <button type="submit" disabled={mentatBusy || !mentatQuestion.trim()}>
              {mentatBusy ? "Checking…" : "Ask"}
            </button>
          </form>
          <p className="mentat-placeholder" aria-live="polite">
            {mentatError || mentatReply?.answer || "Decision explanations will appear here."}
          </p>
          {mentatReply?.warning && <p className="mentat-note" role="alert">{mentatReply.warning}</p>}
          <div className="mentat-foot"><span />{mentatReply ? `${mentatReply.mode} · ${mentatReply.grounded ? "grounded" : "check warning"}` : "Waiting for a grounded run"}</div>
        </aside>
      </div>

      <section className="time-panel corner-panel" aria-label="Replay time scrubber">
        <div className="time-heading">
          <div>
            <p className="eyebrow">Replay window</p>
            <h2>{replayDates ? "May" : "March — June"} <span className="numeric">2026</span></h2>
          </div>
          <output className="date-readout numeric" htmlFor="replay-day">{date}</output>
        </div>
        <div className="scrubber-wrap">
          <div className="heatwave-markers" aria-hidden="true">
            {heatwaveDays.map((heatDay) => (
              <span
                className="heatwave-mark"
                key={heatDay}
                style={{ left: `${((replayDates ? replayDates.indexOf(heatDay) : indexForDate(heatDay)) / maxDayIndex) * 100}%` }}
              />
            ))}
          </div>
          <input
            id="replay-day"
            className="scrubber numeric"
            aria-label="Replay date"
            type="range"
            min={0}
            max={maxDayIndex}
            value={selectedIndex}
            onChange={(event) => setDayIndex(Number(event.currentTarget.value))}
          />
          <div className="month-ticks" aria-hidden="true">
            {(replayDates ? [replayDates[0], replayDates[maxDayIndex]] :
              ["2026-03-01", "2026-04-01", "2026-05-01", "2026-06-01"]).map((month) => (
              <span key={month} style={{ left: `${((replayDates ? replayDates.indexOf(month) : indexForDate(month)) / maxDayIndex) * 100}%` }}>
                {replayDates ? month.slice(5) : monthLabel(month)}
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
