import { expect, test } from "vitest";
import { changeParts, competitorPlatformStats, keywordChanges, channelTotal, groupPosts, pct, newestFirst,
} from "./derive";
import { fmt } from "./fmt";
import type { CompetitorPostRow, KeywordVolumeRow, OwnPostRow } from "../types";

const own = (o: Partial<OwnPostRow>): OwnPostRow => ({
  id: 1, source_id: "s", platform: "instagram", title: "", content: "",
  views: 0, likes: 0, interactions: 0, image_b64: "", permalink: "", is_video: false,
  window_date: "2026-07-01T00:00:00Z", ...o,
});
const kw = (o: Partial<KeywordVolumeRow>): KeywordVolumeRow => ({
  id: 1, source_id: "s", keyword: "k", weekly_search_volume: 0,
  window_date: "2026-07-01T00:00:00Z", ...o,
});

test("fmt: thousands get a k suffix", () => {
  expect(fmt(11800)).toBe("11.8k");
  expect(fmt(1000)).toBe("1k");
  expect(fmt(950)).toBe("950");
});

test("fmt: millions get an M suffix", () => {
  expect(fmt(1_000_000)).toBe("1M");
  expect(fmt(2_500_000)).toBe("2.5M");
});

test("newestFirst sorts by window_date descending", () => {
  const rows = [own({ id: 1, window_date: "2026-07-01T00:00:00Z" }),
                own({ id: 2, window_date: "2026-07-08T00:00:00Z" })];
  expect(newestFirst(rows)[0].id).toBe(2);
});


test("channelTotal adds up the accounts that report a figure, for one period", () => {
  const row = (network: string, ago: number, reach: number | null) =>
    ({ network, days: 30, ago, followers: null, new_followers: 0, reach, engagements: 0 });
  const rows = [row("facebook", 0, 200), row("instagram", 0, 100), row("linkedin_profile", 0, null),
    row("facebook", 1, 999)];
  expect(channelTotal(rows, 30, 0, (r) => r.reach)).toBe(300);
  expect(channelTotal(rows, 30, 0, (r) => r.reach, ["linkedin_profile"])).toBeNull();
  expect(channelTotal(rows, 7, 0, (r) => r.reach)).toBeNull();
});

test("pct has nothing to compare with when the earlier total is 0", () => {
  expect(pct(150, 100)).toBe(50);
  expect(pct(80, 0)).toBeNull();
});

test("keywordChanges: zero previous volume counts as a first appearance", () => {
  const rows = [
    kw({ keyword: "surge", weekly_search_volume: 0, window_date: "2026-07-01T00:00:00Z" }),
    kw({ keyword: "surge", weekly_search_volume: 100, window_date: "2026-07-08T00:00:00Z" }),
  ];
  expect(keywordChanges(rows)!.get("surge")).toEqual({ kind: "new" });
});

test("keywordChanges: pct for persisting keywords, new tag for first appearance, null with one window", () => {
  expect(keywordChanges([kw({})])).toBeNull();
  const rows = [
    kw({ keyword: "storage", weekly_search_volume: 100, window_date: "2026-07-01T00:00:00Z" }),
    kw({ keyword: "storage", weekly_search_volume: 141, window_date: "2026-07-08T00:00:00Z" }),
    kw({ keyword: "fulfilment", weekly_search_volume: 50, window_date: "2026-07-08T00:00:00Z" }),
  ];
  const ch = keywordChanges(rows)!;
  expect(ch.get("storage")).toEqual({ kind: "pct", pct: 41 });
  expect(ch.get("fulfilment")).toEqual({ kind: "new" });
});

test("keywordChanges: dead 0-to-0 keyword is omitted, not NEW", () => {
  const rows = [
    kw({ keyword: "dead", weekly_search_volume: 0, window_date: "2026-07-01T00:00:00Z" }),
    kw({ keyword: "dead", weekly_search_volume: 0, window_date: "2026-07-08T00:00:00Z" }),
  ];
  const ch = keywordChanges(rows)!;
  expect(ch.get("dead")).toBeUndefined();
});

test("competitorPlatformStats aggregates one competitor's posts for a platform", () => {
  const posts: CompetitorPostRow[] = [
    { id: 1, source_id: "a", competitor: "X", platform: "facebook", text: "newest",
      comment_count: 3, like_count: 10, window_date: "2026-07-10T00:00:00Z",
      image_b64: "", permalink: "", is_video: false },
    { id: 2, source_id: "b", competitor: "X", platform: "facebook", text: "older",
      comment_count: 2, like_count: 5, window_date: "2026-07-01T00:00:00Z",
      image_b64: "", permalink: "", is_video: false },
    { id: 3, source_id: "c", competitor: "X", platform: "instagram", text: "ig",
      comment_count: 9, like_count: 1, window_date: "2026-07-05T00:00:00Z",
      image_b64: "", permalink: "", is_video: false },
  ];
  const fb = competitorPlatformStats(posts, "facebook");
  expect(fb.postsTracked).toBe(2);
  expect(fb.commentCount).toBe(5);                 // 3 + 2
  expect(fb.lastActive).toBe("2026-07-10T00:00:00Z");
  expect(fb.recent[0].text).toBe("newest");        // newest first
  expect(competitorPlatformStats(posts, "instagram").postsTracked).toBe(1);
});

test("groupPosts joins a post's copies, allowing a different ending but not a repeat platform", () => {
  const row = (id: number, platform: string, content: string, day = "2026-12-18") =>
    ({ id, platform, title: "", content, window_date: `${day}T08:00:00Z` }) as OwnPostRow;
  const opening = "Need space for your collection? Every piece in its place, stacked and easy to find. Storage units for all, big or small, near the city. ";
  const groups = groupPosts([
    row(1, "linkedin", `${opening}Visit us.`), row(2, "instagram", `${opening}Link in bio.`),
    row(3, "facebook", `${opening}Visit us.`), row(4, "facebook", `${opening}Visit us.`),
    row(5, "instagram", `${opening}Visit us.`, "2026-12-19"),
  ]);
  expect(groups.map((g) => g.map((p) => p.id))).toEqual([[2, 3, 1], [4], [5]]);
});

test("shows a change as a count, adding a percentage once the earlier figure is 30 or more", () => {
  const show = (n: number) => String(n);
  expect(changeParts(4, 1, show)).toEqual(["+3", "1"]);
  expect(changeParts(3, 16, show)).toEqual(["Down 13", "16"]);
  expect(changeParts(440, 346, show)).toEqual(["+94 (up 27%)", "346"]);
  expect(changeParts(252, 346, show)).toEqual(["\u221294 (down 27%)", "346"]);
  expect(changeParts(40, 29, show)).toEqual(["+11", "29"]);
  expect(changeParts(5, 0, show)).toEqual(["+5", "0"]);
  expect(changeParts(501, 500, show)).toEqual(["+1", "500"]);       // too small for a percentage
  expect(changeParts(7, 7, show)).toEqual(["No change", "7"]);
});
