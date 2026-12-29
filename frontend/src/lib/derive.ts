import type { ChannelStatRow, CompetitorPostRow, KeywordVolumeRow, OwnPostRow } from "../types";
import { PLATFORMS } from "./platforms";

interface Windowed { window_date: string }

/** Date-only key so windows compare stably regardless of time component. */
const day = (iso: string) => iso.slice(0, 10);

export function newestFirst<T extends Windowed>(rows: T[]): T[] {
  return [...rows].sort((a, b) =>
    a.window_date < b.window_date ? 1 : a.window_date > b.window_date ? -1 : 0,
  );
}

/** Unique window days, ascending. */
function windowDays(rows: Windowed[]): string[] {
  return [...new Set(rows.map((r) => day(r.window_date)))].sort();
}

/** The change from `prev` to `cur` as a whole percentage; null when there is nothing to compare with. */
export const pct = (cur: number, prev: number): number | null =>
  prev <= 0 ? null : Math.round((100 * (cur - prev)) / prev);

/** One figure added up across accounts for one period; null when none of them reports it. */
export function channelTotal(
  rows: ChannelStatRow[], days: number, ago: number,
  pick: (row: ChannelStatRow) => number | null, networks?: string[],
): number | null {
  const found = rows
    .filter((r) => r.days === days && r.ago === ago && (!networks || networks.includes(r.network)))
    .map(pick)
    .filter((v): v is number => v !== null);
  return found.length ? found.reduce((a, b) => a + b, 0) : null;
}

export type KeywordChange = { kind: "pct"; pct: number } | { kind: "new" };

/** Per-keyword WoW change between the two most recent windows. Null if <2 windows. */
export function keywordChanges(rows: KeywordVolumeRow[]): Map<string, KeywordChange> | null {
  const days = windowDays(rows);
  if (days.length < 2) return null;
  const [prevDay, curDay] = days.slice(-2);
  const volume = (d: string) => new Map(
    rows.filter((r) => day(r.window_date) === d).map((r) => [r.keyword, r.weekly_search_volume]),
  );
  const prev = volume(prevDay);
  const out = new Map<string, KeywordChange>();
  for (const [keyword, vol] of volume(curDay)) {
    const p = prev.get(keyword);
    if ((p === undefined || p === 0) && vol > 0) out.set(keyword, { kind: "new" });
    else if (p !== undefined && p > 0) {
      const change = pct(vol, p);
      if (change !== null) out.set(keyword, { kind: "pct", pct: change });
    }
  }
  return out;
}

export interface CompetitorPlatformStat {
  postsTracked: number;
  lastActive: string | null;
  commentCount: number;
  recent: CompetitorPostRow[];
}

/** Per-platform stats for a single competitor's already-filtered posts. */
export function competitorPlatformStats(
  posts: CompetitorPostRow[], platform: string,
): CompetitorPlatformStat {
  const mine = posts.filter((p) => p.platform === platform);
  const byEngagement = [...mine].sort((a, b) =>
    (b.like_count + b.comment_count) - (a.like_count + a.comment_count));
  return {
    postsTracked: mine.length,
    lastActive: mine.length ? newestFirst(mine)[0].window_date : null,
    commentCount: mine.reduce((a, p) => a + (p.comment_count ?? 0), 0),
    recent: byEngagement.slice(0, 3),
  };
}

/** Rows dated within the last `days` days. */
export function withinDays<T extends Windowed>(rows: T[], days: number): T[] {
  const since = Date.now() - days * 86_400_000;
  return rows.filter((r) => Date.parse(r.window_date) >= since);
}

/** The same rule the server uses for the weekly top post: most comments, then views, likes, date. */
export function bestPost<T extends Windowed & { interactions: number; views: number; likes: number }>(
  posts: T[],
): T | undefined {
  return newestFirst(posts).sort((a, b) =>
    b.interactions - a.interactions || b.views - a.views || b.likes - a.likes)[0];
}

const WEEK = 7 * 86_400_000;

/** A total for each of the last `weeks` 7-day stretches, oldest first. */
export function weeklyTotals<T extends Windowed>(rows: T[], weeks: number, pick: (row: T) => number): number[] {
  const totals = new Array<number>(weeks).fill(0);
  for (const row of rows) {
    const age = Math.floor((Date.now() - Date.parse(row.window_date)) / WEEK);
    if (age >= 0 && age < weeks) totals[weeks - 1 - age] += pick(row);
  }
  return totals;
}

const ASKS_PRICE = /\b(how much|price|prices|pricing|rates?|cost|quote)\b/i;

/** A comment someone is probably waiting on an answer to. */
export const isQuestion = (text: string) =>
  text.includes("?") || /\bhow much\b|\b(price|prices|pricing|quote)\b/i.test(text);

export const asksPrice = (text: string) => ASKS_PRICE.test(text);

/** Copies are matched on this much of the caption; the platforms' wording can differ at the end. */
const SAME_OPENING = 100;

const captionKey = (p: OwnPostRow) => (p.title || p.content).toLowerCase().replace(/[^\p{L}\p{N}]+/gu, "");

/** Joins groups posted the same day with the same caption, never two from one platform. */
function mergeCopies(groups: OwnPostRow[][], length?: number): OwnPostRow[][] {
  const out: OwnPostRow[][] = [];
  for (const group of groups) {
    const caption = captionKey(group[0]).slice(0, length);
    const match = caption && out.find((other) =>
      day(other[0].window_date) === day(group[0].window_date) &&
      captionKey(other[0]).slice(0, length) === caption &&
      !other.some((a) => group.some((b) => a.platform === b.platform)));
    if (match) match.push(...group);
    else out.push([...group]);
  }
  return out;
}

/** One entry per post, holding its copy on each platform in the usual platform order. */
export function groupPosts(posts: OwnPostRow[]): OwnPostRow[][] {
  const order = (p: OwnPostRow) => (PLATFORMS as readonly string[]).indexOf(p.platform);
  // Exact captions first, so two posts with the same opening do not swap copies.
  return mergeCopies(mergeCopies(posts.map((p) => [p])), SAME_OPENING)
    .map((group) => group.sort((a, b) => order(a) - order(b)));
}

/** The copy to take a picture from: some platforms send none for the same post. */
export const pictured = (group: OwnPostRow[]) => group.find((p) => p.has_image) ?? group[0];

/** A percentage only means something once the earlier figure is at least this big. */
export const PERCENT_FROM = 30;

/** The change and the earlier figure: ["+3", "1"], ["Down 13", "16"] or ["+94 (up 27%)", "346"].
 *  `show` writes each number. */
export function changeParts(
  value: number, previous: number, show: (n: number) => string,
): [string, string] {
  const diff = value - previous;
  if (diff === 0) return ["No change", show(previous)];
  const size = show(Math.abs(diff));
  const percent = previous >= PERCENT_FROM ? Math.round((100 * Math.abs(diff)) / previous) : 0;
  const how = diff > 0
    ? `+${size}${percent ? ` (up ${percent}%)` : ""}`
    : percent ? `\u2212${size} (down ${percent}%)` : `Down ${size}`;
  return [how, show(previous)];
}
