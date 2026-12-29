import { useState } from "react";
import { groupPosts } from "../../lib/derive";
import { fmt, fmtDate } from "../../lib/fmt";
import type { OwnPostRow } from "../../types";

export const DAY = 86_400_000;
/** Singapore calendar day, as a whole number of days. */
export const dayNumber = (when: number) => Math.floor((when + 8 * 3_600_000) / DAY);

/** The next tidy number at or above the largest bar. */
export function ceiling(max: number) {
  const unit = 10 ** Math.floor(Math.log10(Math.max(max, 1)));
  return [1, 2, 4, 5, 10].map((m) => m * unit).find((v) => v >= max) ?? max;
}

/** The start of a caption, enough to tell which post it is. */
function short(text: string) {
  const line = text.trim().split("\n")[0];
  return line.length > 48 ? `${line.slice(0, 48).trimEnd()}…` : line;
}

interface Entry { key: number; caption: string; views: number | null }
interface Day { views: number; link: string; when: string; posts: Entry[] }

/** One entry per post on each day, however many platforms it went to. */
export function postDays(posts: OwnPostRow[]): Array<[number, Day]> {
  const byDay = new Map<number, Day>();
  for (const copies of groupPosts(posts)) {
    const first = copies[0];
    const n = dayNumber(Date.parse(first.window_date));
    const day = byDay.get(n) ?? { views: 0, link: "", when: first.window_date, posts: [] };
    const instagram = copies.find((p) => p.platform === "instagram");
    day.views += instagram?.views ?? 0;
    day.link ||= copies.find((p) => p.permalink)?.permalink ?? "";
    day.posts.push({ key: first.id, caption: short(first.title || first.content),
      views: instagram ? instagram.views : null });
    byDay.set(n, day);
  }
  return [...byDay.entries()].sort((a, b) => a[0] - b[0]);
}

const viewsText = (views: number | null) =>
  views === null ? "Not on Instagram" : `${fmt(views)} Instagram views`;

/** Dates under a daily chart, each centred on its own day. A week's worth labels every day. */
export function DayAxis({ first, span }: { first: number; span: number }) {
  const every = span <= 8;
  const days = every
    ? Array.from({ length: span }, (_, i) => first + i)
    : [0, 1, 2, 3].map((i) => first + Math.round((i * (span - 1)) / 3));
  return (
    <div className={every ? "chart-x every" : "chart-x"} aria-hidden="true">
      {days.map((n, i) => {
        const [day, ...month] = fmtDate(new Date(n * DAY).toISOString()).split(" ");
        return (
          <span key={n} style={{ left: `${((n - first + 0.5) / span) * 100}%`,
            width: every ? `${100 / span}%` : undefined }}>
            {/* On a phone only the first day and the 1st of a month keep the month. */}
            {day} <em className={i === 0 || day === "1" ? undefined : "mon"}>{month.join(" ")}</em>
          </span>
        );
      })}
    </div>
  );
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const MONTHS_SHOWN = 12;

/** Singapore calendar month, counted from year 0. */
const monthNumber = (when: number) => {
  const d = new Date(when + 8 * 3_600_000);
  return d.getUTCFullYear() * 12 + d.getUTCMonth();
};

/** All posts, a bar a month: a timeline by day would be mostly empty space. It starts at the
 *  first Instagram post, so an old post on another platform does not stretch it. */
export function MonthlyViews({ posts }: { posts: OwnPostRow[] }) {
  const totals = new Map<number, { views: number; count: number }>();
  for (const p of posts.filter((p) => p.platform === "instagram")) {
    const m = monthNumber(Date.parse(p.window_date));
    const month = totals.get(m) ?? { views: 0, count: 0 };
    totals.set(m, { views: month.views + p.views, count: month.count + 1 });
  }
  if (totals.size === 0) return <div className="empty-note">No Instagram posts yet.</div>;

  const last = Math.max(monthNumber(Date.now()), ...totals.keys());
  const first = Math.max(Math.min(...totals.keys()), last - MONTHS_SHOWN + 1);
  const months = Array.from({ length: last - first + 1 }, (_, i) => first + i);
  const max = Math.max(1, ...months.map((m) => totals.get(m)?.views ?? 0));
  const older = [...totals].reduce((n, [m, t]) => (m < first ? n + t.count : n), 0);
  const name = (m: number) => `${MONTHS[m % 12]} ${Math.floor(m / 12)}`;
  const posted = (count: number) => `${count} ${count === 1 ? "post" : "posts"}`;

  return (
    <>
      <ol className="months">
        {months.map((m) => {
          const { views, count } = totals.get(m) ?? { views: 0, count: 0 };
          return (
            <li key={m} aria-label={`${name(m)}: ${fmt(views)} views, ${posted(count)}`}>
              <div className="month-bar" aria-hidden="true">
                <span>{fmt(views)}</span>
                <i style={{ height: `${(views / max) * 140}px` }} />
              </div>
              <b aria-hidden="true">{m === first || m % 12 === 0 ? name(m) : MONTHS[m % 12]}</b>
              <small aria-hidden="true">{posted(count)}</small>
            </li>
          );
        })}
      </ol>
      {older > 0 && <p className="note">{posted(older)} from before {name(first)} not shown.</p>}
    </>
  );
}

/** Instagram views by the day each post went up, with every post day marked.
 *  Views are running totals per post, so this is not views received on each day. */
export function ViewsChart({ posts, days }: { posts: OwnPostRow[]; days: number }) {
  const [tip, setTip] = useState<number | null>(null);
  if (posts.length === 0) return <div className="empty-note">No posts in this period.</div>;

  const byDay = postDays(posts);
  const last = Math.max(dayNumber(Date.now()), ...byDay.map(([n]) => n));
  const first = last - days;
  const span = last - first + 1;
  const top = ceiling(Math.max(...byDay.map(([, d]) => d.views)));
  const left = (n: number) => ((n - first + 0.5) / span) * 100;

  return (
    <div className="chart">
      <div className="chart-y" aria-hidden="true"><span>{fmt(top)}</span><span>{fmt(top / 2)}</span><span>0</span></div>
      <div className="chart-plot" style={{ ["--slot" as string]: `${100 / span}%` }}>
        {byDay.map(([n, d]) => {
          const what = d.posts.map((p) => `${fmtDate(d.when)}: ${p.caption}, ${viewsText(p.views)}`).join("; ");
          const edge = left(n) > 75 ? " at-end" : left(n) < 25 ? " at-start" : "";
          return (
            <a key={n} className={`chart-day${edge}`} style={{ left: `${left(n)}%` }}
              aria-label={what} href={d.link || undefined} target="_blank" rel="noreferrer"
              onMouseEnter={() => setTip(n)} onMouseLeave={() => setTip(null)}
              onFocus={() => setTip(n)} onBlur={() => setTip(null)}>
              {d.views > 0 && <i style={{ height: `${(d.views / top) * 100}%` }} />}
              <b />
              {tip === n && (
                <span className="chart-tip" aria-hidden="true">
                  <em>{fmtDate(d.when)}</em>
                  {d.posts.map((p) => (
                    <span key={p.key}>{p.caption}<strong>{viewsText(p.views)}</strong></span>
                  ))}
                </span>
              )}
            </a>
          );
        })}
      </div>
      <DayAxis first={first} span={span} />
    </div>
  );
}
