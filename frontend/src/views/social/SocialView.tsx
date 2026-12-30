import { useState } from "react";
import { AiCard } from "../../components/AiCard";
import { AsyncSection } from "../../components/AsyncSection";
import { CommentList, ReviewList, reviewAverage } from "../../components/Feedback";
import { Ico } from "../../components/Ico";
import { PageHeader } from "../../components/PageHeader";
import { PlatformTag, Thumb } from "../../components/Posts";
import { SectionHead } from "../../components/SectionHead";
import { SegTabs } from "../../components/SegTabs";
import { Updated } from "../../components/Updated";
import { useApi, useCachedApi } from "../../hooks/useApi";
import { api } from "../../lib/api";
import { CACHE_KEYS } from "../../lib/cacheKeys";
import { channelTotal, groupPosts, newestFirst, pictured, withinDays } from "../../lib/derive";
import { fmt, fmtDate } from "../../lib/fmt";
import { PLATFORMS, PLATFORM_NAMES } from "../../lib/platforms";
import type { ChannelStatRow, GoogleReviewRow, OwnPostRow } from "../../types";
import { ReachChart } from "./ReachChart";
import { MonthlyViews, ViewsChart } from "./ViewsChart";

type Range = "7" | "30" | "all";
type Platform = "all" | (typeof PLATFORMS)[number];
type Sort = "new" | "views" | "likes" | "comments";

const RANGES: Array<{ id: Range; label: string }> = [
  { id: "7", label: "Last 7 days" }, { id: "30", label: "Last 30 days" }, { id: "all", label: "All posts" },
];
const FILTERS: Array<{ id: Platform; label: string }> = [
  { id: "all", label: "All" }, ...PLATFORMS.map((id) => ({ id, label: PLATFORM_NAMES[id] })),
];
/** Sorting adds up a post's copies on every platform shown. */
const SORT_BY: Record<Exclude<Sort, "new">, (p: OwnPostRow) => number> = {
  views: (p) => p.views, likes: (p) => p.likes, comments: (p) => p.interactions,
};
const PAGE = 10;
const REVIEWS_SHOWN = 3;

/** The Zoho accounts behind each card. LinkedIn has a company page and a personal profile. */
const ACCOUNTS: Record<string, string[]> = { linkedin: ["linkedin", "linkedin_profile"] };

function followersLine(stats: ChannelStatRow[], platform: string) {
  const of = (networks: string[]) => channelTotal(stats, 30, 0, (r) => r.followers, networks);
  const total = of(ACCOUNTS[platform] ?? [platform]);
  if (total === null) return null;
  const page = of(["linkedin"]);
  const personal = of(["linkedin_profile"]);
  const split = platform === "linkedin" && page !== null && personal !== null
    ? ` (${fmt(page)} page, ${fmt(personal)} personal)` : "";
  return `${fmt(total)} followers${split}`;
}

const sum = (rows: OwnPostRow[], pick: (p: OwnPostRow) => number) => rows.reduce((a, p) => a + pick(p), 0);

/** One card per platform. Views are left off where Zoho has never given any for that
 *  platform's posts, and zeros are greyed so the real numbers stand out. */
function PlatformCards({ all, inRange, stats: accounts, days }: {
  all: OwnPostRow[]; inRange: OwnPostRow[]; stats: ChannelStatRow[]; days: number | null;
}) {
  const reportsViews = (platform: string) => all.some((p) => p.platform === platform && p.views > 0);
  return (
    <div>
      <div className="plat-grid">
        {PLATFORMS.map((platform) => {
          const rows = inRange.filter((p) => p.platform === platform);
          const followers = followersLine(accounts, platform);
          // Zoho gives reach for a set period, so there is none for "All posts".
          const reach: Array<[string, number | null]> = days === null ? [] : [["Reach",
            channelTotal(accounts, days, 0, (r) => r.reach, ACCOUNTS[platform] ?? [platform])]];
          // Facebook only counts views on videos, so say so rather than imply every post.
          const views: Array<[string, number]> = reportsViews(platform)
            ? [[platform === "facebook" ? "Video views" : "Views", sum(rows, (p) => p.views)]] : [];
          const stats: Array<[string, number | null]> = [
            ["Posts", rows.length],
            ...reach,
            ...views,
            ["Likes", sum(rows, (p) => p.likes)],
            ["Comments", sum(rows, (p) => p.interactions)],
          ];
          return (
            <section className="card plat-card" key={platform} aria-label={PLATFORM_NAMES[platform]}>
              <div className="plat-head">
                <PlatformTag platform={platform} />
                {followers && <span>{followers}</span>}
              </div>
              <dl>
                {stats.map(([name, value]) => (
                  <div key={name}>
                    <dt>{name}</dt>
                    <dd className={value ? "" : "zero"}>{value === null ? "—" : fmt(value)}</dd>
                  </div>
                ))}
              </dl>
            </section>
          );
        })}
      </div>
      <p className="note">
        {days !== null && "Reach counts people who saw anything from the account, older posts included. "}
        {reportsViews("facebook") && "Facebook only counts views on videos."}
      </p>
    </div>
  );
}

/** A click anywhere on a row opens the post. The caption stays a real link for keyboards. */
function open(e: React.MouseEvent, href: string) {
  if (!href || (e.target as Element).closest("a")) return;
  window.open(href, "_blank", "noopener,noreferrer");
}

function Reviews({ reviews }: { reviews: GoogleReviewRow[] }) {
  const [all, setAll] = useState(false);
  return (
    <>
      <ReviewList reviews={all ? reviews : reviews.slice(0, REVIEWS_SHOWN)} />
      {reviews.length > REVIEWS_SHOWN && (
        <div className="card-foot">
          <button type="button" className="btn-underline" onClick={() => setAll(!all)}>
            {all ? "Show fewer" : `View all (${reviews.length})`}
          </button>
        </div>
      )}
    </>
  );
}

/** One row per post, with a line of figures for each platform it went out on. */
function PostTable({ posts }: { posts: OwnPostRow[] }) {
  const [platform, setPlatform] = useState<Platform>("all");
  const [sort, setSort] = useState<Sort>("new");
  const [shown, setShown] = useState(PAGE);

  // Grouped before filtering, so one platform's view can still borrow another's picture.
  const rows = groupPosts(posts)
    .map((group) => ({
      picture: pictured(group),
      copies: group.filter((p) => platform === "all" || p.platform === platform),
    }))
    .filter((row) => row.copies.length > 0)
    .map((row) => ({ ...row, lead: row.copies[0], window_date: row.copies[0].window_date }));
  const filtered = newestFirst(rows);
  if (sort !== "new")
    filtered.sort((a, b) => sum(b.copies, SORT_BY[sort]) - sum(a.copies, SORT_BY[sort]));

  const lines = (copies: OwnPostRow[], show: (p: OwnPostRow) => React.ReactNode) =>
    copies.map((p) => <span className="pline" key={p.id}>{show(p)}</span>);

  return (
    <>
      <div className="toolbar">
        <SegTabs label="Platform" options={FILTERS} value={platform}
          onChange={(id) => { setPlatform(id); setShown(PAGE); }} />
        <select className="select" aria-label="Sort posts" value={sort}
          onChange={(e) => { setSort(e.target.value as Sort); setShown(PAGE); }}>
          <option value="new">Newest first</option>
          <option value="views">Most viewed</option>
          <option value="likes">Most liked</option>
          <option value="comments">Most commented</option>
        </select>
      </div>
      {filtered.length === 0
        ? <div className="empty-note">No posts in this period.</div>
        : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr><th>Post</th><th>Date</th><th>Platform</th><th className="num">Views</th>
                  <th className="num">Likes</th><th className="num">Comments</th></tr>
              </thead>
              <tbody>
                {filtered.slice(0, shown).map(({ lead, picture, copies }) => {
                  const href = copies.find((p) => p.permalink)?.permalink ?? "";
                  return (
                    <tr key={lead.id} className={href ? "row-link" : undefined} onClick={(e) => open(e, href)}>
                      <td>
                        <div className="post-cell">
                          <Thumb post={picture} />
                          {href
                            ? <a className="post-caption" href={href} target="_blank" rel="noreferrer">{lead.title || lead.content}</a>
                            : <div className="post-caption">{lead.title || lead.content}</div>}
                        </div>
                      </td>
                      <td className="nowrap">{fmtDate(lead.window_date)}</td>
                      <td>
                        {lines(copies, (p) => p.permalink
                          ? <a href={p.permalink} target="_blank" rel="noreferrer"
                              aria-label={`Open on ${PLATFORM_NAMES[p.platform]}`}><PlatformTag platform={p.platform} /></a>
                          : <PlatformTag platform={p.platform} />)}
                      </td>
                      <td className="num">{lines(copies, (p) => (p.views > 0 ? fmt(p.views) : "—"))}</td>
                      <td className="num">{lines(copies, (p) => fmt(p.likes))}</td>
                      <td className="num">{lines(copies, (p) => fmt(p.interactions))}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      {filtered.length > shown && (
        <div className="card-foot">
          <button type="button" className="btn-underline" onClick={() => setShown(shown + PAGE)}>
            Show more ({filtered.length - shown} left)
          </button>
        </div>
      )}
    </>
  );
}

/** Switched off for now: this card is the only thing on the page that calls Claude. */
const AI_THEMES_ON: boolean = false;

function Themes() {
  const themes = useCachedApi(CACHE_KEYS.socialReviews, api.socialReviews);
  return (
    <AiCard title="What people are saying" sub="Common themes in comments and reviews"
      ai={themes.data?.has_data !== false}
      action={
        <button type="button" className="btn btn-white btn-sm" onClick={themes.reload} aria-label="Refresh themes">
          <Ico k="refresh" />
        </button>
      }>
      <AsyncSection q={themes}>
        {(t) => (
          <>
            <div className="insight-row">
              <div>
                <div className="insight-title">{t.has_data === false ? "No data yet" : "Summary"}</div>
                <ul className="insight-list">
                  {t.insights.review_summary.split(/(?<=[.!?])\s+/).filter(Boolean)
                    .map((point, i) => <li key={i}>{point}</li>)}
                </ul>
              </div>
            </div>
            <div className="tag-row">
              {t.insights.comment_topics.map((topic, i) => <span className="tag" key={i}>{topic}</span>)}
            </div>
          </>
        )}
      </AsyncSection>
    </AiCard>
  );
}

export function SocialView() {
  const [range, setRange] = useState<Range>("30");
  const posts = useApi(api.ownPosts);
  const comments = useApi(api.postComments);
  const reviews = useApi(api.googleReviews);
  const totals = useApi(api.reviewTotals);
  const stats = useApi(api.channelStats);
  const daily = useApi(api.dailyReach);
  const inRange = (rows: OwnPostRow[]) => (range === "all" ? rows : withinDays(rows, Number(range)));

  return (
    <div className="pgwrap">
      <PageHeader title="Social Media" sub="Your posts, views, likes, comments and Google reviews.">
        <Updated onRefreshed={() => { daily.reload(); stats.reload(); posts.reload(); comments.reload(); reviews.reload(); totals.reload(); }} />
      </PageHeader>
      <SegTabs label="Period" options={RANGES} value={range} onChange={setRange} />

      <section className="card">
        {range === "all"
          ? <SectionHead icon="trend" title="Instagram views by month"
              sub="Views so far on what you posted each month." />
          : <SectionHead icon="trend" title="Instagram views by post date"
              sub="Views so far on what you posted each day. A marker under the line shows each day you posted." />}
        <AsyncSection q={posts}>
          {(p) => range === "all"
            ? <MonthlyViews posts={p.items} />
            : <ViewsChart posts={inRange(p.items)} days={Number(range)} />}
        </AsyncSection>
      </section>

      <ReachChart rows={daily.data?.items ?? []} posts={posts.data?.items ?? []} days={range === "all" ? 90 : Number(range)} />

      <AsyncSection q={posts}>
        {(p) => (
          <PlatformCards all={p.items} inRange={inRange(p.items)} stats={stats.data?.items ?? []}
            days={range === "all" ? null : Number(range)} />
        )}
      </AsyncSection>

      <section className="card">
        <SectionHead icon="doc" title="Posts" sub="One row per post. Click a platform to open it there." />
        <AsyncSection q={posts}>{(p) => <PostTable key={range} posts={inRange(p.items)} />}</AsyncSection>
      </section>

      <div className="grid-2">
        <section className="card">
          <SectionHead icon="msg" title="Comments" sub="Newest first, from all your posts" />
          <div className="feed-scroll">
            <AsyncSection q={comments}>
              {(c) => <CommentList comments={newestFirst(c.items)} posts={posts.data?.items ?? []} />}
            </AsyncSection>
          </div>
        </section>
        <section className="card">
          <SectionHead icon="star" title="Google reviews" sub={reviewAverage(reviews.data?.items ?? [], totals.data)} />
          <AsyncSection q={reviews}>{(r) => <Reviews reviews={newestFirst(r.items)} />}</AsyncSection>
        </section>
      </div>

      {AI_THEMES_ON && <Themes />}
    </div>
  );
}
