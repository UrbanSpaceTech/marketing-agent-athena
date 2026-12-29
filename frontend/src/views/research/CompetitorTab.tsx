import { useState } from "react";
import { AiCard } from "../../components/AiCard";
import { AsyncSection } from "../../components/AsyncSection";
import { ConfidenceBadge } from "../../components/ConfidenceBadge";
import { Ico, type IcoKey } from "../../components/Ico";
import { SectionHead } from "../../components/SectionHead";
import { SegTabs } from "../../components/SegTabs";
import { StatusBadge } from "../../components/StatusBadge";
import { useApi, useCachedApi } from "../../hooks/useApi";
import { api } from "../../lib/api";
import { cacheDeletePrefix } from "../../lib/cache";
import { CACHE_KEYS } from "../../lib/cacheKeys";
import { competitorPlatformStats, newestFirst, withinDays } from "../../lib/derive";
import { useModes } from "../../providers/useModes";
import type {
  CompetitorPostRow, CompetitorReviewRow, CompetitorRow, GoogleReviewRow, IngestSource, OwnPostRow,
} from "../../types";
import { PlatformCard } from "./PlatformCard";

/** Posts a week are averaged over this many weeks. */
const WEEKS = 4;
/** Zoho Social hands over no more than this many reviews at once. */
const REVIEW_CAP = 20;

/** Where this competitor's page is. Without a saved name or ID, offer a search instead. */
function pageLink(platform: CompetitorRow["platform"], name: string, id: string) {
  if (/^https?:\/\//i.test(id)) return { href: id, label: id };
  const q = encodeURIComponent(name);
  const safe = encodeURIComponent(id);
  if (platform === "google") {
    return {
      href: `https://www.google.com/maps/search/?api=1&query=${q}${id ? `&query_place_id=${safe}` : ""}`,
      label: id ? "Open in Google Maps" : "Search Google Maps",
    };
  }
  if (id) return { href: `https://www.${platform}.com/${safe}`, label: `${platform}.com/${id}` };
  return platform === "facebook"
    ? { href: `https://www.facebook.com/search/pages?q=${q}`, label: "Search Facebook (page not saved)" }
    : { href: `https://www.instagram.com/explore/search/keyword/?q=${q}`, label: "Search Instagram (page not saved)" };
}

const PAGES: Array<[CompetitorRow["platform"], string, IcoKey]> = [
  ["facebook", "Facebook", "facebook"], ["instagram", "Instagram", "instagram"], ["google", "Google", "pin"],
];

/** Small icon links to one competitor's pages. A faded icon searches, as no page is saved. */
function PageIcons({ name, rows }: { name: string; rows: CompetitorRow[] }) {
  return (
    <div className="icon-row">
      {PAGES.map(([platform, label, icon]) => {
        const id = rows.find((c) => c.name === name && c.platform === platform)?.external_id ?? "";
        const link = pageLink(platform, name, id);
        return (
          <a key={platform} className={`icon-btn${id ? "" : " dim"}`} href={link.href} target="_blank"
            rel="noreferrer" aria-label={link.label} title={`${label}: ${link.label}`}>
            <Ico k={icon} />
          </a>
        );
      })}
    </div>
  );
}

const missing = <span className="missing">Not loaded</span>;
const perWeek = (posts: Array<{ window_date: string }>) =>
  (withinDays(posts, WEEKS * 7).length / WEEKS).toFixed(1).replace(/\.0$/, "");

/** You and each competitor, one column each. */
function Comparison({ names, rows, posts, reviews, ownPosts, ownReviews }: {
  names: string[]; rows: CompetitorRow[]; posts: CompetitorPostRow[]; reviews: CompetitorReviewRow[];
  ownPosts: OwnPostRow[]; ownReviews: GoogleReviewRow[];
}) {
  // Competitors are only tracked on Facebook and Instagram, so yours are counted there too.
  const comparable = ownPosts.filter((p) => p.platform === "facebook" || p.platform === "instagram");
  const rating = ownReviews.length
    ? ownReviews.reduce((a, r) => a + r.star_rating, 0) / ownReviews.length : null;
  const theirs = names.map((name) => {
    const latest = newestFirst(reviews.filter((r) => r.competitor === name))[0];
    const mine = posts.filter((p) => p.competitor === name);
    return {
      name,
      rating: latest?.place_rating ? `★ ${latest.place_rating.toFixed(1)}` : null,
      count: latest?.place_review_count ? latest.place_review_count.toLocaleString() : null,
      weekly: mine.length ? perWeek(mine) : null,
    };
  });
  const modes = useModes();
  const sampled = !!modes && (
    (theirs.some((t) => t.weekly) && modes.sources.meta !== "live")
    || (theirs.some((t) => t.rating) && modes.sources.google_places !== "live"));
  return (
    <section className="card">
      <SectionHead icon="comp" title="Side by side" sub="You against the competitors you track"
        badge={sampled ? <span className="tag gold">Sample data</span> : undefined} />
      <div className="table-wrap">
        <table className="table compare">
          <thead>
            <tr><th /><th className="you">UrbanSpace (you)</th>{names.map((n) => <th key={n}>{n}</th>)}</tr>
          </thead>
          <tbody>
            <tr>
              <th scope="row">Google rating</th>
              <td className="you">{rating === null ? missing : `★ ${rating.toFixed(1)}`}</td>
              {theirs.map((t) => <td key={t.name}>{t.rating ?? missing}</td>)}
            </tr>
            <tr>
              <th scope="row">Google reviews</th>
              <td className="you">
                {ownReviews.length === 0 ? missing
                  : ownReviews.length >= REVIEW_CAP ? `${ownReviews.length}+` : ownReviews.length}
              </td>
              {theirs.map((t) => <td key={t.name}>{t.count ?? missing}</td>)}
            </tr>
            <tr>
              <th scope="row">Posts a week</th>
              <td className="you">{ownPosts.length ? perWeek(comparable) : missing}</td>
              {theirs.map((t) => <td key={t.name}>{t.weekly ?? missing}</td>)}
            </tr>
            <tr>
              <th scope="row">Their pages</th>
              <td className="you" />
              {names.map((n) => <td key={n}><PageIcons name={n} rows={rows} /></td>)}
            </tr>
          </tbody>
        </table>
      </div>
      <p className="note">
        Posts a week counts Facebook and Instagram over the last {WEEKS} weeks. Your rating and review count
        cover the latest {REVIEW_CAP} reviews Zoho Social returns, so your true total may be higher.
      </p>
    </section>
  );
}

/** Nothing has been pulled for any competitor yet: offer to try. Only connected sources
 *  are asked, because the others would fill the page with made-up sample data. */
function LoadPosts({ onLoaded }: { onLoaded: () => void }) {
  const modes = useModes();
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState("");

  async function load() {
    const sources: IngestSource[] = [];
    const off: string[] = [];
    if (modes?.sources.meta === "live") sources.push("competitor");
    else off.push("posts need Meta access");
    if (modes?.sources.google_places === "live") sources.push("competitor_reviews");
    else off.push("reviews need a Google Places key");
    const notConnected = off.length ? `Not connected yet: ${off.join(", and ")}.` : "";

    setBusy(true);
    setNote("");
    try {
      const results = await Promise.all(sources.map((source) => api.ingest(source)));
      const total = results.reduce((a, r) => a + r.total, 0);
      setNote(notConnected || (total === 0 ? "No posts or reviews were found." : ""));
      if (total > 0) {
        cacheDeletePrefix(CACHE_KEYS.competitor);
        onLoaded();
      }
    } catch (e) {
      setNote(`Could not load: ${e instanceof Error ? e.message : String(e)}`);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card">
      <SectionHead icon="doc" title="Recent activity" sub="No competitor posts or reviews have been loaded yet." />
      <button type="button" className="btn btn-ora" onClick={load} disabled={busy || !modes}>
        {busy ? "Loading…" : "Load recent posts"}
      </button>
      <p className="note" role="status">{note}</p>
    </section>
  );
}

/** One competitor's recent posts and reviews, with advice based on them. */
function Detail({ name, posts, reviews }: {
  name: string; posts: CompetitorPostRow[]; reviews: CompetitorReviewRow[];
}) {
  const mine = posts.filter((p) => p.competitor === name);
  const myReviews = newestFirst(reviews.filter((r) => r.competitor === name));
  // Per-competitor analysis, cached per name; the Research Refresh busts the "competitor" prefix.
  const analysis = useCachedApi(`${CACHE_KEYS.competitor}:${name}`, () => api.competitor(name), [name]);

  return (
    <>
      <div className="comp-3grid">
        <PlatformCard label="Facebook" stat={competitorPlatformStats(mine, "facebook")} />
        <PlatformCard label="Instagram" stat={competitorPlatformStats(mine, "instagram")} />
        <div className="soc-card">
          <div className="soc-hdr">
            <span>Google</span>
            <StatusBadge kind="data" source="google_places" />
          </div>
          {myReviews.length === 0
            ? <div className="empty-note">No Google reviews for this competitor yet.</div>
            : myReviews.slice(0, 5).map((r) => (
              <div className="comp-rev" key={r.id}>
                <span className="cm-name">{r.reviewer}</span>
                <span className="cm-stars">{"★".repeat(r.star_rating)}</span>
                <div className="cm-txt">{r.comment}</div>
              </div>
            ))}
        </div>
      </div>

      {/* With no posts or reviews there is nothing to advise on, so no card. */}
      {analysis.data?.has_data !== false && (
        <AiCard title="How to compete" sub={`Based on ${name}'s reviews and public activity`}>
          <AsyncSection q={analysis}>
            {(a) => (
              <>
                <div className="insight-row">
                  <div>
                    <div className="insight-title">Activity summary</div>
                    <div className="insight-body">{a.insights.activity_summary}</div>
                  </div>
                </div>
                {a.insights.recommendations.map((r, i) => (
                  <div className="insight-row" key={i}>
                    <div style={{ flex: 1 }}>
                      <div className="insight-title">{r.title}</div>
                      <div className="insight-body">{r.detail}</div>
                    </div>
                    <ConfidenceBadge confidence={r.confidence} reason={r.confidence_reason} />
                  </div>
                ))}
              </>
            )}
          </AsyncSection>
        </AiCard>
      )}
    </>
  );
}

export function CompetitorTab() {
  const competitors = useApi(api.listCompetitors);
  const posts = useApi(api.competitorPosts);
  const reviews = useApi(api.competitorReviews);
  const ownPosts = useApi(api.ownPosts);
  const ownReviews = useApi(api.googleReviews);
  const [selected, setSelected] = useState<string | null>(null);

  const enabled = (competitors.data?.items ?? []).filter((c) => c.enabled);
  const names = [...new Set(enabled.map((c) => c.name))];
  // Posts are attributed by platform handle (IG username / FB page name), which may be
  // the config row's external_id rather than its display name — fold both onto the display name.
  const aliasToName = new Map<string, string>();
  for (const c of enabled) {
    aliasToName.set(c.name, c.name);
    if (c.external_id) aliasToName.set(c.external_id, c.name);
  }
  const allPosts = (posts.data?.items ?? []).map((p) =>
    aliasToName.has(p.competitor) ? { ...p, competitor: aliasToName.get(p.competitor)! } : p,
  );
  const allReviews = reviews.data?.items ?? [];
  const current = selected !== null && names.includes(selected) ? selected : names[0];
  const loaded = [...allPosts, ...allReviews].some((row) => names.includes(row.competitor));

  return (
    <AsyncSection q={competitors}>
      {() => names.length === 0
        ? <div className="empty-note">No competitors tracked yet — add them in Settings.</div>
        : (
          <>
            <Comparison names={names} rows={enabled} posts={allPosts} reviews={allReviews}
              ownPosts={ownPosts.data?.items ?? []} ownReviews={ownReviews.data?.items ?? []} />

            {loaded ? (
              <>
                <SegTabs label="Competitor" options={names.map((n) => ({ id: n, label: n }))}
                  value={current} onChange={setSelected} />
                <Detail name={current} posts={allPosts} reviews={allReviews} />
              </>
            ) : (
              posts.data && reviews.data && <LoadPosts onLoaded={() => { posts.reload(); reviews.reload(); }} />
            )}
          </>
        )}
    </AsyncSection>
  );
}
