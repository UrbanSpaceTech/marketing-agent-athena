import type { View } from "../../App";
import { AiCard } from "../../components/AiCard";
import { AsyncSection } from "../../components/AsyncSection";
import { CommentList, ReviewList, reviewAverage } from "../../components/Feedback";
import { Ico } from "../../components/Ico";
import { PageHeader } from "../../components/PageHeader";
import { Picture, PlatformTag, PostLink } from "../../components/Posts";
import { SectionHead } from "../../components/SectionHead";
import { Sparkline } from "../../components/Sparkline";
import { Updated } from "../../components/Updated";
import { useApi, useCachedApi } from "../../hooks/useApi";
import { api } from "../../lib/api";
import { CACHE_KEYS } from "../../lib/cacheKeys";
import { asksPrice, bestPost, changeParts, channelTotal, groupPosts, isQuestion, newestFirst, pct, pictured, weeklyTotals, withinDays } from "../../lib/derive";
import { fmt, fmtDate, fmtShort } from "../../lib/fmt";
import type { ChannelStatRow, GoogleReviewRow, OwnPostRow, PostCommentRow } from "../../types";

/** Home looks at the last 30 days, the window of Zoho Social's own Brand Health table. */
const DAYS = 30;
const WEEKS = 8;
/** A fall of this much or more against the 30 days before is worth a look. */
const BIG_DROP = -20;

/** One headline number; `series` is a point a week for the last eight weeks. */
interface Figure { label: string; value: number | null; previous: number | null; series: number[] }

const exact = (n: number) => n.toLocaleString("en-US");

const change = ({ value, previous }: Figure) =>
  value === null || previous === null ? null : pct(value, previous);

function figures(stats: ChannelStatRow[], posts: OwnPostRow[]): Figure[] {
  const account = (label: string, pick: (r: ChannelStatRow) => number | null): Figure => ({
    label,
    value: channelTotal(stats, DAYS, 0, pick),
    previous: channelTotal(stats, DAYS, 1, pick),
    series: Array.from({ length: WEEKS }, (_, i) => channelTotal(stats, 7, WEEKS - 1 - i, pick) ?? 0),
  });
  const recent = withinDays(posts, DAYS).length;
  return [
    account("Reach", (r) => r.reach),
    account("New followers", (r) => r.new_followers),
    account("Engagements", (r) => r.engagements),
    { label: "Posts", value: recent, previous: withinDays(posts, DAYS * 2).length - recent,
      series: weeklyTotals(posts, WEEKS, () => 1) },
  ];
}

interface Alert { text: string; link?: { href?: string; label: string; go?: () => void } }

/** What someone should act on: big drops, quiet reviews and unanswered questions. */
function alerts(
  numbers: Figure[], reviews: GoogleReviewRow[], comments: PostCommentRow[],
  posts: OwnPostRow[], seeSocial: () => void,
): Alert[] {
  const out: Alert[] = [];
  for (const figure of numbers) {
    const delta = change(figure);
    if (delta !== null && delta <= BIG_DROP) {
      const [how, from] = changeParts(figure.value!, figure.previous!, exact);
      out.push({ text: `${figure.label} ${how.replace(/^Down/, "down")}, from ${from}` });
    }
  }
  const social = { label: "See reviews", go: seeSocial };
  const latest = newestFirst(reviews)[0];
  if (latest && withinDays([latest], 30).length === 0)
    out.push({ text: `No new Google review since ${fmtDate(latest.window_date)}`, link: social });
  for (const r of withinDays(reviews, 30).filter((r) => r.star_rating <= 3))
    out.push({ text: `${r.star_rating}-star review on ${fmtDate(r.window_date)}`, link: social });
  for (const c of newestFirst(withinDays(comments, 180).filter((c) => isQuestion(c.text))).slice(0, 2)) {
    const post = posts.find((p) => p.source_id === c.post_source_id);
    out.push({
      text: `${asksPrice(c.text) ? "Rates question" : "Question"} from ${fmtDate(c.window_date)}: replied?`,
      link: post?.permalink ? { label: "Open post", href: post.permalink } : undefined,
    });
  }
  return out;
}

function Attention({ items }: { items: Alert[] }) {
  if (items.length === 0) return null;
  return (
    <section className="attention" aria-label="Needs attention">
      <h2><Ico k="alert" /> Needs attention</h2>
      <ul>
        {items.map(({ text, link }) => (
          <li key={text}>
            {text}
            {link?.href && <a href={link.href} target="_blank" rel="noreferrer">{link.label}</a>}
            {link?.go && <button type="button" className="btn-underline" onClick={link.go}>{link.label}</button>}
          </li>
        ))}
      </ul>
    </section>
  );
}

function Kpi({ figure }: { figure: Figure }) {
  const { label, value, previous, series } = figure;
  const compared = value !== null && previous !== null;
  const [how, from] = compared ? changeParts(value, previous, fmtShort) : ["", ""];
  // Where a number is shortened on the card, the exact one shows on hover.
  const full = compared ? changeParts(value, previous, exact).join(", from ") : "";
  return (
    <div className="kpi">
      <div className="kpi-lbl">{label}</div>
      <div className={`kpi-val${value ? "" : " zero"}`}
        title={value !== null && fmtShort(value) !== exact(value) ? exact(value) : undefined}>
        {value === null ? "—" : fmtShort(value)}
      </div>
      <div className="kpi-delta" title={full !== [how, from].join(", from ") ? full : undefined}>
        {value === null ? "Press Refresh to load it" : compared && (
          <>
            <b className={value > previous ? "up" : value < previous ? "down" : ""}>{how}</b>, from {from}
          </>
        )}
      </div>
      {series.some((v) => v > 0) && (
        <>
          <Sparkline values={series} label={label} />
          <div className="spark-lbl">Weekly, last {series.length} weeks</div>
        </>
      )}
    </div>
  );
}

export function HomeView({ onNavigate }: { onNavigate: (v: View) => void }) {
  const stats = useApi(api.channelStats);
  const posts = useApi(api.ownPosts);
  const comments = useApi(api.postComments);
  const reviews = useApi(api.googleReviews);
  const summary = useCachedApi(CACHE_KEYS.weeklyEngagement, api.weeklyEngagement);
  const goSocial = () => onNavigate("social");
  const seeAll = (
    <div className="card-foot">
      <button type="button" className="btn-underline" onClick={goSocial}>See all on Social Media</button>
    </div>
  );
  const own = posts.data?.items ?? [];
  const numbers = figures(stats.data?.items ?? [], own);
  const noComments = summary.data?.has_data === false;

  const topPost = (
    <section className="card">
      <SectionHead icon="trend" title="Top post in the last 30 days" sub="Most comments, then views and likes" />
      <AsyncSection q={posts}>
        {(p) => {
          const top = bestPost(withinDays(p.items, DAYS));
          if (!top) return <div className="empty-note">No posts in the last 30 days.</div>;
          const copies = groupPosts(p.items).find((group) => group.includes(top)) ?? [top];
          return (
            <div className="best-post">
              <Picture post={top.has_image ? top : pictured(copies)} />
              <div className="best-post-body">
                <div className="feed-meta" style={{ marginBottom: 8 }}>
                  <PlatformTag platform={top.platform} />
                  <span>{fmtDate(top.window_date)}</span>
                  <PostLink href={top.permalink} />
                </div>
                <div className="clamp">{top.title || top.content}</div>
                <div className="post-stats">
                  {top.views > 0 && <span><b>{fmt(top.views)}</b> views</span>}
                  <span><b>{fmt(top.likes)}</b> likes</span>
                  <span><b>{fmt(top.interactions)}</b> comments</span>
                </div>
              </div>
            </div>
          );
        }}
      </AsyncSection>
    </section>
  );

  return (
    <div className="pgwrap">
      <PageHeader title="Home" sub="How UrbanSpace's social media did in the last 30 days.">
        <Updated onRefreshed={() => { stats.reload(); posts.reload(); comments.reload(); reviews.reload(); }} />
      </PageHeader>

      <Attention items={alerts(stats.data ? numbers : [], reviews.data?.items ?? [], comments.data?.items ?? [], own, goSocial)} />

      <AsyncSection q={stats}>
        {() => (
          <div>
            <section className="kpis" aria-label="Last 30 days against the 30 days before">
              {numbers.map((figure) => <Kpi key={figure.label} figure={figure} />)}
            </section>
            <p className="note">
              Changes are against the {DAYS} days before. Reach, new followers and engagements are Zoho
              Social's figures. Reach adds up Facebook,
              Instagram and the LinkedIn page.
            </p>
          </div>
        )}
      </AsyncSection>

      {/* With no comments there is nothing to summarise, so the AI card shrinks to a line. */}
      {noComments ? (
        <>
          {topPost}
          <div className="ai-line">
            <Ico k="sparkle" />
            <span><b>AI summary:</b> No data yet. It appears once posts from the last {DAYS} days get comments.</span>
            <button type="button" className="btn-underline" onClick={summary.reload}>Check again</button>
          </div>
        </>
      ) : (
        <div className="grid-2">
          {topPost}
          <AiCard title="AI summary" sub={`Comments on posts from the last ${DAYS} days`}
            action={
              <button type="button" className="btn btn-white btn-sm" onClick={summary.reload}
                aria-label="Refresh AI summary">
                <Ico k="refresh" />
              </button>
            }>
            <AsyncSection q={summary}>
              {(e) => (
                <>
                  <div className="insight-row">
                    <div>
                      <div className="insight-title">{e.insights.summary}</div>
                      <div className="insight-body">Sentiment: {e.insights.sentiment}</div>
                      {e.insights.recurring_feedback.length > 0 && (
                        <ul className="insight-list">
                          {e.insights.recurring_feedback.map((f, i) => <li key={i}>{f}</li>)}
                        </ul>
                      )}
                    </div>
                  </div>
                  <div className="tag-row">
                    {e.insights.themes.map((t) => <span className="tag" key={t}>{t}</span>)}
                  </div>
                </>
              )}
            </AsyncSection>
          </AiCard>
        </div>
      )}

      <div className="grid-2">
        <section className="card">
          <SectionHead icon="msg" title="Latest comments" sub="On your own posts" />
          <AsyncSection q={comments}>
            {(c) => <CommentList comments={newestFirst(c.items).slice(0, 4)} posts={posts.data?.items ?? []} />}
          </AsyncSection>
          {seeAll}
        </section>
        <section className="card">
          <SectionHead icon="star" title="Latest Google reviews"
            sub={reviewAverage(reviews.data?.items ?? [])} />
          <AsyncSection q={reviews}>
            {(r) => <ReviewList reviews={newestFirst(r.items).slice(0, 4)} />}
          </AsyncSection>
          {seeAll}
        </section>
      </div>
    </div>
  );
}
