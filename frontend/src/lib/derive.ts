import type { CompetitorPostRow, KeywordVolumeRow, KpiSnapshot } from "../types";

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

const pct = (cur: number, prev: number): number | null =>
  prev === 0 ? null : Math.round((100 * (cur - prev)) / prev);

export interface KpiDeltas {
  views: number | null; likes: number | null; interactions: number | null; posts: number | null;
}

/** The last 7 days against the 7 days before. Null where the earlier week's total is 0. */
export function kpiDeltas({ previous, ...current }: KpiSnapshot): KpiDeltas {
  return {
    views: pct(current.views, previous.views),
    likes: pct(current.likes, previous.likes),
    interactions: pct(current.interactions, previous.interactions),
    posts: pct(current.posts, previous.posts),
  };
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
