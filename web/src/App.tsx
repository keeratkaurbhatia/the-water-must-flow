import { useEffect, useState } from "react";
import { MapView } from "./map/MapView";
import { useIntegrityStatus, useMeta, usePlacement, useRiskGrid, useRoute, useVillages } from "./api/hooks";
import { dateAtIndex, indexForDate, isHeatwaveDay, monthLabel, replayDayCount } from "./scrubber";
import { getJson, postJson, type BacktestSummary, type Dispatch, type Forecast, type IntegrityRecord, type MentatChat, type Route, type TamperDemo } from "./api/client";
import { auditSequence, depotAssignments, istTime, mentatModeLabel, truthLabel } from "./dashboard";
import { verifiedSummary } from "./verifiedSummary";

const tabs = [
  { name: "Forecast", aside: "Shai-Hulud watch", detail: "Heat risk across the study grid." },
  { name: "Dispatch", aside: "Sietch run", detail: "Risk-aware water movement." },
] as const;

export function App() {
  const [dayIndex, setDayIndex] = useState(0);
  const [activeTab, setActiveTab] = useState<(typeof tabs)[number]["name"]>("Forecast");
  const [mentatQuestion, setMentatQuestion] = useState("");
  const [mentatReply, setMentatReply] = useState<MentatChat | null>(null);
  const [mentatError, setMentatError] = useState("");
  const [mentatBusy, setMentatBusy] = useState(false);
  const [inspector, setInspector] = useState<Forecast | null>(null);
  const [inspectorError, setInspectorError] = useState("");
  const [forecastPlace, setForecastPlace] = useState("Grid point");
  const [villageQuery, setVillageQuery] = useState("");
  const [fleet, setFleet] = useState(1);
  const [depot, setDepot] = useState("Jaisalmer");
  const [villageId, setVillageId] = useState("");
  const [plan, setPlan] = useState<Dispatch | null>(null);
  const [selectedRoute, setSelectedRoute] = useState<Route | null>(null);
  const [actionError, setActionError] = useState("");
  const [revealTruth, setRevealTruth] = useState(false);
  const [record, setRecord] = useState<IntegrityRecord | null>(null);
  const [tamper, setTamper] = useState<TamperDemo | null>(null);
  const [scorecards, setScorecards] = useState<BacktestSummary>(verifiedSummary);
  const meta = useMeta();
  const replayDates = meta.data?.mock === false ? meta.data.replay_dates : null;
  const maxDayIndex = (replayDates?.length ?? replayDayCount()) - 1;
  const selectedIndex = Math.min(dayIndex, maxDayIndex);
  const date = replayDates?.[selectedIndex] ?? dateAtIndex(selectedIndex);
  const grid = useRiskGrid(date);
  const villages = useVillages(date);
  const route = useRoute(meta.data?.mock === true);
  const placement = usePlacement(meta.data?.mock === true);
  const integrity = useIntegrityStatus();
  const currentTab = tabs.find((tab) => tab.name === activeTab) ?? tabs[0];
  const heatwaveDays = meta.data?.heatwave_days ?? [];
  const ledgerState = integrity.data?.ok ? "sealed" : integrity.data?.ok === false ? "broken" : "checking";
  useEffect(() => { setPlan(null); setSelectedRoute(null); setVillageId(""); setInspector(null); }, [date]);
  useEffect(() => {
    const controller = new AbortController();
    void getJson<BacktestSummary>("/backtest/summary", controller.signal).then(setScorecards, (error: unknown) => {
      if (!controller.signal.aborted) { void error; setScorecards(verifiedSummary); }
    });
    return () => controller.abort();
  }, []);
  const chooseCell = (lat: number, lon: number, place = "Grid point") => {
    setInspector(null); setInspectorError("");
    setForecastPlace(place);
    void getJson<Forecast>(`/forecast?date=${date}&lat=${lat}&lon=${lon}&lead_days=1&alpha=0.1`).then(
      setInspector, (error: unknown) => setInspectorError(error instanceof Error ? error.message : "Forecast unavailable"));
  };
  const assign = () => {
    setActionError("");
    void postJson<Dispatch>("/dispatch", { date, tanker_count: fleet, alpha: 0.95 }).then(
      setPlan, (error: unknown) => setActionError(error instanceof Error ? error.message : "Dispatch unavailable"));
  };
  const compare = () => {
    if (!villageId) return;
    setActionError("");
    void getJson<Route>(`/route?date=${date}&depot=${encodeURIComponent(depot)}&village_id=${encodeURIComponent(villageId)}&alpha=0.95`).then(
      setSelectedRoute, (error: unknown) => setActionError(error instanceof Error ? error.message : "Route unavailable"));
  };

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
          <strong>{ledgerState === "sealed" ? "Sealed" : ledgerState === "broken" ? `Broken at ${integrity.data?.first_bad_seq ?? "?"}` : "Checking"}</strong>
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
                data-testid={`tab-${tab.name.toLowerCase()}`}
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
            <p>{activeTab === "Dispatch" && plan ? `${plan.assignments.length} tanker trips planned for ${date}` : currentTab.detail}</p>
          </section>
          {activeTab === "Forecast" && <div className="forecast-village"><label htmlFor="forecast-village">Find a village, or click any map cell</label>
            <input id="forecast-village" data-testid="forecast-village" value={villageQuery} onChange={(event) => setVillageQuery(event.target.value)} placeholder="Village name or ID" />
            {villageQuery.trim() && <div className="village-matches">{villages.data?.villages.filter((item) => `${item.name} ${item.id}`.toLowerCase().includes(villageQuery.trim().toLowerCase())).slice(0, 8).map((item) =>
              <button key={item.id} type="button" onClick={() => { chooseCell(item.lat, item.lon, item.name); setVillageQuery(""); }}>{item.name} · {item.id}</button>)}</div>}
          </div>}
          {activeTab === "Dispatch" && <section className="decision-controls" aria-label="Dispatch controls">
            <label>Tankers per depot <small>Planning parameter, not observed data</small><select data-testid="fleet-size" value={fleet} onChange={(event) => setFleet(Number(event.target.value))}>{[1, 2, 4].map((count) => <option key={count} value={count}>{count}</option>)}</select></label>
            <label>Depot<select data-testid="depot-select" value={depot} onChange={(event) => { setDepot(event.target.value); setVillageId(""); setSelectedRoute(null); }}>{["Jaisalmer", "Barmer", "Bikaner", "Jodhpur"].map((name) => <option key={name}>{name}</option>)}</select></label>
            <button data-testid="assign-button" type="button" onClick={assign}>Assign</button>
            {plan && <div data-testid="plan-table"><p>Each tanker carries up to 77 person-days of water. Repeated villages mean separate tanker trips.</p><table><thead><tr><th>Tanker</th><th>Village</th><th>Water (person-days)</th><th>Heat exposure index</th></tr></thead><tbody>{depotAssignments(plan, depot).map((item, index) => <tr key={`${item.tanker}-${index}`}><td>{item.tanker}</td><td>{villages.data?.villages.find((v) => v.id === item.village)?.name ?? item.village}</td><td>{item.person_days.toFixed(1)}</td><td>{item.cvar_harm.toFixed(2)}</td></tr>)}</tbody></table>
              <p className="stillsuit-gauge" data-testid="stillsuit-gauge">Water delivered · {depotAssignments(plan, depot).reduce((sum, item) => sum + item.person_days, 0).toFixed(1)} person-days{plan.totals[`demand_person_days_${depot}`] != null ? ` of ${plan.totals[`demand_person_days_${depot}`]!.toFixed(1)} person-days demand among selected villages` : ""}</p>
              <p>Harm taken: {depotAssignments(plan, depot).reduce((sum, item) => sum + item.cvar_harm, 0).toFixed(2)} CVaR</p></div>}
            {plan && <><label>See route to an assigned village<select data-testid="village-select" value={villageId} onChange={(event) => setVillageId(event.target.value)}><option value="">Choose a village from this plan</option>{[...new Set(depotAssignments(plan, depot).map((item) => item.village))].map((id) => <option key={id} value={id}>{villages.data?.villages.find((v) => v.id === id)?.name ?? id}</option>)}</select></label>
            <p>Route planning uses the worst 5% of heat scenarios (95% risk setting).</p>
            <button data-testid="compare-routes" type="button" onClick={compare} disabled={!villageId}>Show planned route</button></>}
            {selectedRoute && <div data-testid="route-comparison">{Object.entries(selectedRoute.variants).map(([name, item]) => <div key={name}><h3>{name === "survivable" ? "Heat-aware trip" : name}</h3><p>Leave: {istTime(item.depart_utc)}</p><p>Arrive: {istTime(item.arrive_utc)}</p><p>Worst-case heat exposure index: {item.cvar_harm.toFixed(2)}</p>{item.cvar_harm === 0 && <p>The sampled trip hours stay below the configured 40 °C harm threshold.</p>}{item.expected_harm != null && <p>Average heat exposure index: {item.expected_harm.toFixed(2)}</p>}{item.water_delivered_person_days != null && <p>Water delivered: {item.water_delivered_person_days.toFixed(1)} person-days</p>}</div>)}</div>}
            {actionError && <p role="alert">{actionError}</p>}
          </section>}
          <p className="feed-state" aria-live="polite">
            {meta.loading ? "Connecting to replay" : meta.error ? "Replay metadata unavailable" :
              meta.data?.mock ? "Mock API connected" : "Verified replay connected"}
          </p>
        </aside>

        <MapView
          mode={activeTab}
          grid={grid.data}
          villages={villages.data}
          route={selectedRoute ?? route.data}
          placement={placement.data}
          dispatch={plan}
          loading={grid.loading}
          error={grid.error}
          onCellClick={chooseCell}
          onVillageClick={(id) => { const place = villages.data?.villages.find((item) => item.id === id); if (!place) return; if (activeTab === "Forecast") chooseCell(place.lat, place.lon, place.name); else if (plan && depotAssignments(plan, depot).some((item) => item.village === id)) setVillageId(id); }}
          forecast={inspector}
          forecastPlace={forecastPlace}
          forecastError={inspectorError}
          onCloseForecast={() => setInspector(null)}
          revealTruth={revealTruth}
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
              setMentatError(error instanceof Error && error.message.includes("501") ? "Mentat needs the current real API session. Restart the API and try again." : error instanceof Error ? error.message : "Mentat unavailable");
            } finally {
              setMentatBusy(false);
            }
          }}>
            <label className="eyebrow" htmlFor="mentat-question">Ask Mentat</label>
            <input id="mentat-question" data-testid="mentat-question" value={mentatQuestion} maxLength={2000}
              onChange={(event) => setMentatQuestion(event.currentTarget.value)} />
            <button type="submit" data-testid="mentat-ask" disabled={mentatBusy || !mentatQuestion.trim()}>
              {mentatBusy ? "Checking…" : "Ask"}
            </button>
          </form>
          <div className="mentat-examples">Try asking:
            {["Forecast with its interval for Jaisalmer on 2026-05-24.", "Which five villages most need water on 2026-05-24?", "Is the audit log intact?", "What is the measured interval coverage?"].map((question) =>
              <button key={question} type="button" onClick={() => setMentatQuestion(question)}>{question}</button>)}
          </div>
          <p className="mentat-placeholder" aria-live="polite">
            {mentatError || mentatReply?.answer || "Decision explanations will appear here."}
          </p>
          {mentatReply?.warning && <p className="mentat-note" role="alert">{mentatReply.warning}</p>}
          {mentatReply && <><p className="mode-badge" data-testid="mentat-mode">{mentatModeLabel(mentatReply)}</p>
            {!mentatReply.grounded && <p role="alert" data-testid="grounding-warning">Answer contains an unverified number.</p>}
            <details data-testid="tool-calls"><summary>Tool calls</summary>{mentatReply.tool_calls.length ? mentatReply.tool_calls.join(", ") : "None"}</details>
            <div>{mentatReply.run_ids.map((run) => <button data-testid={`run-chip-${run}`} key={run} type="button" onClick={() => { const seq = auditSequence(run); if (seq) void getJson<IntegrityRecord>(`/integrity/record/${seq}`).then(setRecord, () => setActionError("Audit record unavailable")); }}>run {run}</button>)}</div></>}
          <div className="mentat-foot"><span />{mentatReply ? `${mentatReply.mode} · ${mentatReply.grounded ? "grounded" : "check warning"}` : "Waiting for a grounded run"}</div>
        </aside>
      </div>
      <section className="dashboard-bottom corner-panel"><label><input data-testid="reveal-truth" type="checkbox" checked={revealTruth} onChange={(event) => setRevealTruth(event.target.checked)} /> Show observed heat</label>{revealTruth && <p data-testid="truth-score">{truthLabel(date, heatwaveDays)}{plan?.data_as_of.slice(0, 10) === date && plan.totals.realised_harm !== undefined ? ` · This plan's observed heat exposure index: ${plan.totals.realised_harm.toFixed(2)}` : ""}</p>}
        <div data-testid="scorecards"><h2>What the replay found</h2><p>Through {scorecards.data_as_of.slice(0, 10)}</p>
          <p>In 2025, the forecast's 90% temperature range contained the real temperature {(scorecards.metrics.coverage_2025_90! * 100).toFixed(1)}% of the time.</p>
          <p>Three-day temperature error: {scorecards.metrics.forecast_rmse_2025_lead3!.toFixed(2)} °C, versus {scorecards.metrics.persistence_rmse_2025_lead3!.toFixed(2)} °C if we carried the last temperature forward.</p>
          <p>In the 2026 route study, changing the path added {scorecards.metrics.routing_path_gain_median_2026!.toFixed(2)} median gain after choosing the departure time.</p>
          <p>Fleet-one replay delivered {scorecards.metrics.person_days_per_realised_harm_fleet1_2026!.toFixed(1)} person-days per observed heat exposure index unit.</p>
        </div>
        <details className="ledger-proof"><summary>How the audit ledger detects changes</summary><p>The demo changes a temporary copy of an early record and checks whether verification finds it. Your real ledger is untouched.</p><button data-testid="tamper-demo" type="button" onClick={() => void postJson<TamperDemo>("/integrity/tamper-demo", { seq: 1 }).then(setTamper, () => setActionError("Ledger check could not run"))}>Run safe tamper demo</button>{tamper && <p data-testid="tamper-result">Altered copy detected at record {tamper.first_bad_seq ?? "?"}. Original ledger {tamper.original_ok ? "remains sealed" : "needs attention"}.</p>}</details>
      </section>
      {record && <aside className="audit-drawer corner-panel" data-testid="audit-drawer"><button type="button" data-testid="close-audit" onClick={() => setRecord(null)}>Close</button><h2>Audit run {record.seq}</h2><p>{record.event_type} · {record.ts_utc}</p><p>Output digest: {record.output_digest}</p></aside>}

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
            data-testid="replay-day"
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
          {isHeatwaveDay(date, heatwaveDays) ? "Observed heat-wave day." : "Timeline markers show observed heat-wave days."}
        </p>
      </section>
      <footer className="site-footer">Unofficial fan-made tribute, not affiliated with Dune or its rights holders. <a href="/about.html">About &amp; data</a> <span className="footer-credit">Background photo: <a href="https://www.magnific.com" target="_blank" rel="noreferrer">designed by Oleksandr Ryzhkov - Magnific.com</a></span></footer>
    </main>
  );
}
