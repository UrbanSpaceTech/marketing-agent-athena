import { useState } from "react";
import { SectionHead } from "../../components/SectionHead";
import { SegTabs } from "../../components/SegTabs";
import { fmt, fmtDate } from "../../lib/fmt";
import { PLATFORMS, PLATFORM_NAMES } from "../../lib/platforms";
import type { DailyReachRow, OwnPostRow } from "../../types";
import { ceiling, DAY, DayAxis, dayNumber, postDays } from "./ViewsChart";

const dateOf = (n: number) => fmtDate(new Date(n * DAY).toISOString());
const reached = (reach: number | undefined) =>
  reach === undefined ? "No reach figure yet" : `${fmt(reach)} ${reach === 1 ? "person" : "people"} reached`;
/** Zoho dates reach a day off from the post behind it: seen across 90 days of figures. */
const OFF_BY: Record<string, string> = { instagram: "the day before", facebook: "the day after" };

/** People reached each day, one platform at a time. Only platforms with figures get a tab,
 *  and with none there is no chart: the cards still carry the totals. */
export function ReachChart({ rows, posts, days }: { rows: DailyReachRow[]; posts: OwnPostRow[]; days: number }) {
  const [picked, setPicked] = useState<string>("");
  const [tip, setTip] = useState<number | null>(null);
  const tabs = PLATFORMS.filter((p) => rows.some((r) => r.network === p));
  if (tabs.length === 0) return null;

  const platform = tabs.find((p) => p === picked) ?? tabs[0];
  const last = dayNumber(Date.now());
  const first = last - days;
  const span = days + 1;
  const shown = rows
    .filter((r) => r.network === platform)
    .map((r) => ({ n: Date.parse(r.day) / DAY, reach: r.reach }))
    .filter((d) => d.n >= first && d.n <= last);
  const peak = shown.reduce((a, b) => (b.reach > a.reach ? b : a), { n: first, reach: 0 });
  const top = ceiling(Math.max(peak.reach, 1));
  const left = (n: number) => ((n - first + 0.5) / span) * 100;
  const marks = new Map(postDays(posts.filter((p) => p.platform === platform)));
  const byDay = new Map(shown.map((d) => [d.n, d.reach]));
  const plotted = [...new Set([...byDay.keys(), ...marks.keys()])]
    .filter((n) => n >= first && n <= last)
    .sort((a, b) => a - b);
  const summary = `${PLATFORM_NAMES[platform]} daily reach, ${dateOf(first)} to ${dateOf(last)}. ` +
    (peak.reach ? `Highest: ${fmt(peak.reach)} on ${dateOf(peak.n)}.` : "Nobody reached.");

  return (
    <section className="card">
      <SectionHead icon="trend" title="Daily reach"
        sub={`People reached each day${platform === "linkedin" ? " by your company page" : ""}${
          days > 30 ? `, for the last ${days} days` : ""
        }. Someone who comes back another day counts again. A marker shows each day you posted there.`} />
      <div className="reach-tabs">
        <SegTabs label="Reach platform" value={platform} onChange={setPicked}
          options={tabs.map((id) => ({ id: id as string, label: PLATFORM_NAMES[id] }))} />
      </div>
      <div className={`chart ${platform}`} role="group" aria-label={summary}>
        <div className="chart-y" aria-hidden="true"><span>{fmt(top)}</span><span>{fmt(top / 2)}</span><span>0</span></div>
        <div className="chart-plot" style={{ ["--slot" as string]: `${100 / span}%` }}>
          {plotted.map((n) => {
            const reach = byDay.get(n);
            const mark = marks.get(n);
            const edge = left(n) > 75 ? " at-end" : left(n) < 25 ? " at-start" : "";
            // A day you posted is a link to the post, like on the views chart.
            const Day = (mark ? "a" : "span") as "a";
            const link = mark && {
              href: mark.link || undefined, target: "_blank", rel: "noreferrer",
              "aria-label": `${dateOf(n)}: ${mark.posts.map((p) => p.caption).join("; ")}, ${reached(reach)}`,
              onFocus: () => setTip(n), onBlur: () => setTip(null),
            };
            return (
              <Day key={n} {...link} className={`chart-day${edge}`} style={{ left: `${left(n)}%` }}
                data-day={dateOf(n)} onMouseEnter={() => setTip(n)} onMouseLeave={() => setTip(null)}>
                {!!reach && <i style={{ height: `${(reach / top) * 100}%` }} />}
                {mark && <b />}
                {tip === n && (
                  <span className="chart-tip" aria-hidden="true">
                    <em>{dateOf(n)}</em>
                    <strong>{reached(reach)}</strong>
                    {mark?.posts.map((p) => <span key={p.key}>Posted: {p.caption}</span>)}
                  </span>
                )}
              </Day>
            );
          })}
        </div>
        <DayAxis first={first} span={span} />
      </div>
      {OFF_BY[platform] && (
        <p className="note">
          Dates are Zoho's. On {PLATFORM_NAMES[platform]}, a post's reach often shows {OFF_BY[platform]} its marker.
        </p>
      )}
    </section>
  );
}
