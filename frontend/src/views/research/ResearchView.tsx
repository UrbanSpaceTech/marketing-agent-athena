import { useState } from "react";
import { Ico, type IcoKey } from "../../components/Ico";
import { PageHeader } from "../../components/PageHeader";
import { SegTabs } from "../../components/SegTabs";
import { cacheDeletePrefix } from "../../lib/cache";
import { CACHE_KEYS } from "../../lib/cacheKeys";
import { CompetitorTab } from "./CompetitorTab";

export type TopicId = "tr" | "zo" | "cp";

const TOPICS: Array<{ id: TopicId; label: string }> = [
  { id: "tr", label: "Internet Trends" },
  { id: "zo", label: "Customer Chats" },
  { id: "cp", label: "Competitor Analysis" },
];

/** A tab with nothing to show yet. */
function ComingSoon({ icon, title, text }: { icon: IcoKey; title: string; text: string }) {
  return (
    <section className="card empty-state">
      <div className="sec-ico"><Ico k={icon} /></div>
      <h2 className="sec-title">{title}</h2>
      <p>{text}</p>
    </section>
  );
}

export function ResearchView() {
  // Opens on the one tab that has something in it so far.
  const [active, setActive] = useState<TopicId>("cp");
  const [refreshKey, setRefreshKey] = useState(0);

  return (
    <div className="pgwrap">
      <PageHeader title="Research" sub="Search trends, customer chats and what competitors are doing.">
        {active === "cp" && (
          <button type="button" className="btn btn-white"
            onClick={() => { cacheDeletePrefix(CACHE_KEYS.competitor); setRefreshKey((k) => k + 1); }}>
            <Ico k="refresh" /> Refresh
          </button>
        )}
      </PageHeader>
      <SegTabs label="Research topic" options={TOPICS} value={active} onChange={setActive} />
      {active === "tr" && (
        <ComingSoon icon="trend" title="Internet trends are not connected yet"
          text="Search trends will show here once Nazrin's work is connected." />
      )}
      {active === "zo" && (
        <ComingSoon icon="chat" title="Customer chats are under review"
          text="Nothing is shown here until the review is done." />
      )}
      {/* bump refreshKey to remount the tab so Refresh re-runs its fetches */}
      {active === "cp" && <CompetitorTab key={refreshKey} />}
    </div>
  );
}
