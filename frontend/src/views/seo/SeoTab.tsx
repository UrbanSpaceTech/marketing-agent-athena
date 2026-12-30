import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { ProgressBar } from "../../components/ProgressBar";
import { SegTabs } from "../../components/SegTabs";
import { StatusBadge } from "../../components/StatusBadge";
import { api } from "../../lib/api";
import type { SeoPeriod, SeoReport, SeoRow, SeoSearch, SeoSource, SeoVisits } from "../../types";
import { contactName, dayLabel, deviceName, pagePath, percent, place, whole } from "./format";
import { KeywordsCard } from "./KeywordsCard";
import { LineChart } from "./LineChart";
import { Change, CompareContext, DataTable, Tile } from "./parts";

type Range = "7" | "28" | "90" | "dates";
const RANGES: Array<{ id: Range; label: string }> = [
  { id: "7", label: "7 days" }, { id: "28", label: "28 days" }, { id: "90", label: "90 days" },
];
const TABLES = [{ id: "queries", label: "Searches" }, { id: "pages", label: "Pages" }] as const;
const ROWS = 15;

const move = (r: SeoRow) => <Change now={r.position} before={r.prev_position} kind="rank" />;

function Search({ d, onSaved }: { d: SeoSearch; onSaved: () => void }) {
  const [table, setTable] = useState<"queries" | "pages">("queries");
  return (
    <>
      <dl className="kpis">
        <Tile label="Clicks" value={whole(d.totals.clicks)}>
          <Change now={d.totals.clicks} before={d.prev.clicks} /></Tile>
        <Tile label="Views" value={whole(d.totals.impressions)}>
          <Change now={d.totals.impressions} before={d.prev.impressions} /></Tile>
        <Tile label="Click rate" value={percent(d.totals.ctr)}>
          <Change now={d.totals.ctr} before={d.prev.ctr} kind="points" /></Tile>
        <Tile label="Average position" value={place(d.totals.position)}>
          <Change now={d.totals.position} before={d.prev.position} kind="rank" /></Tile>
      </dl>
      <div className="seo-split">
        <section className="card">
          <h3 className="sec-title">Clicks per day</h3>
          <LineChart noun="Clicks" points={d.daily} />
        </section>
        <section className="card">
          <h3 className="sec-title">Phones and computers</h3>
          <DataTable head={["Device", "Clicks", "Views", "Position", "Change"]}
            rows={d.devices.map((r) => ({ key: r.key, cells: [deviceName(r.key), whole(r.clicks),
              whole(r.impressions), place(r.position), move(r)] }))} />
        </section>
      </div>
      <KeywordsCard rows={d.keywords} onSaved={onSaved} />
      <section className="card">
        <h3 className="sec-title">Searches on page 2 of Google</h3>
        <DataTable head={["Search", "Clicks", "Views", "Position", "Change"]}
          rows={d.near_page_one.map((r) => ({ key: r.key, cells: [r.key, whole(r.clicks),
            whole(r.impressions), place(r.position), move(r)] }))} />
      </section>
      <section className="card">
        <div className="seo-head"><SegTabs label="Show" options={TABLES} value={table} onChange={setTable} /></div>
        <DataTable head={[table === "queries" ? "Search" : "Page", "Clicks", "Views", "Click rate", "Position", "Change"]}
          rows={d[table].slice(0, ROWS).map((r) => ({ key: r.key, cells: [
            table === "queries" ? r.key : pagePath(r.key), whole(r.clicks), whole(r.impressions),
            percent(r.ctr), place(r.position), move(r)] }))} />
      </section>
    </>
  );
}

function Visits({ d }: { d: SeoVisits }) {
  const most = Math.max(1, ...d.channels.map((c) => c.visitors));
  const rate = (x: SeoVisits["totals"]) => (x.visitors ? x.contact_clicks / x.visitors : 0);
  return (
    <>
      <dl className="kpis three">
        <Tile label="Visitors" value={whole(d.totals.visitors)}>
          <Change now={d.totals.visitors} before={d.prev.visitors} /></Tile>
        <Tile label="Contact clicks" value={whole(d.totals.contact_clicks)}
          hint="Clicks on the WhatsApp, phone and email buttons">
          <Change now={d.totals.contact_clicks} before={d.prev.contact_clicks} /></Tile>
        <Tile label="Contact rate" value={percent(rate(d.totals))} hint="Contact clicks per 100 visitors">
          <Change now={rate(d.totals)} before={rate(d.prev)} kind="points" /></Tile>
      </dl>
      <section className="card">
        <h3 className="sec-title">Visitors per day</h3>
        <LineChart noun="Visitors" points={d.daily} />
      </section>
      <div className="seo-split">
        <section className="card">
          <h3 className="sec-title">Sources</h3>
          <DataTable head={["Source", "Visitors", "Contact clicks"]}
            rows={d.channels.map((c) => ({ key: c.name, cells: [
              <div className="seo-bar"><i style={{ width: `${(c.visitors / most) * 100}%` }} /><span>{c.name}</span></div>,
              whole(c.visitors), whole(c.contact_clicks)] }))} />
        </section>
        <section className="card">
          <h3 className="sec-title">Contact clicks</h3>
          <DataTable head={["Button", "Clicks", "Change"]}
            rows={d.contacts.map((c) => ({ key: c.name, cells: [contactName(c.name), whole(c.clicks),
              <Change now={c.clicks} before={c.prev_clicks} />] }))} />
        </section>
      </div>
    </>
  );
}

function Part<T>({ title, by, source, children }: {
  title: string; by: string; source: SeoSource<T>; children: (data: T) => ReactNode;
}) {
  return (
    <section className="seo-part">
      <h2>{title}</h2>
      {source.status === "off" && <div className="banner">{by} is not connected.</div>}
      {source.status === "error" && <div className="banner warn" role="alert">{source.message}</div>}
      {source.data && children(source.data)}
    </section>
  );
}

/** Nothing loads until Apply, so both dates can be changed first. */
function Dates({ period, onPick }: { period: SeoPeriod; onPick: (start: string, end: string) => void }) {
  const [start, setStart] = useState(period.start);
  const [end, setEnd] = useState(period.end);
  const changed = start !== period.start || end !== period.end;
  return (
    <form className="seo-dates" onSubmit={(e: FormEvent) => { e.preventDefault(); onPick(start, end); }}>
      <input type="date" aria-label="From" required min={period.earliest} max={period.latest}
        value={start} onChange={(e) => setStart(e.target.value)} />
      <span aria-hidden="true">–</span>
      <input type="date" aria-label="To" required min={start || period.earliest} max={period.latest}
        value={end} onChange={(e) => setEnd(e.target.value)} />
      {changed && <button className="btn btn-ora btn-sm">Apply</button>}
    </form>
  );
}

export function SeoTab() {
  const [range, setRange] = useState<Range>("28");
  const [dates, setDates] = useState({ start: "", end: "" });
  const [report, setReport] = useState<SeoReport>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(true);
  const [round, setRound] = useState(0);
  const reload = () => setRound((n) => n + 1);

  // Not useApi: that empties the page while loading, and the old figures should stay until then.
  useEffect(() => {
    let alive = true;
    setBusy(true);
    setError("");
    api.seoReport(range === "dates" ? dates : { days: range }).then(
      (r) => { if (alive) { setReport(r); setBusy(false); } },
      (e: unknown) => { if (alive) { setError(e instanceof Error ? e.message : String(e)); setBusy(false); } },
    );
    return () => { alive = false; };
  }, [range, dates, round]);

  const p = report?.period;
  return (
    <>
      <div className="seo-bar-top">
        <SegTabs label="Period" options={RANGES} value={range} onChange={setRange} />
        {p && <Dates key={`${p.start} ${p.end}`} period={p}
          onPick={(start, end) => { setDates({ start, end }); setRange("dates"); }} />}
        {p?.compare && <p>vs {dayLabel(p.prev_start)} – {dayLabel(p.prev_end)}</p>}
        <StatusBadge kind="data" source="seo" />
      </div>
      {error && (
        <div className="async-note err" role="alert">
          Couldn't load this section ({error}).
          <button type="button" className="btn btn-outline btn-sm" onClick={reload}>Retry</button>
        </div>
      )}
      {!report && !error && <ProgressBar />}
      {report && !error && (
        <CompareContext.Provider value={report.period.compare}>
          <div className={busy ? "seo busy" : "seo"} aria-busy={busy}>
            <Part title="Google search" by="Search Console" source={report.search}>
              {(d) => <Search d={d} onSaved={reload} />}
            </Part>
            <Part title="Website" by="Google Analytics" source={report.visits}>
              {(d) => <Visits d={d} />}
            </Part>
          </div>
        </CompareContext.Provider>
      )}
    </>
  );
}
