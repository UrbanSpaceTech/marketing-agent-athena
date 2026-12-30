import { useState } from "react";
import { Ico } from "../../components/Ico";
import { PageHeader } from "../../components/PageHeader";
import { SegTabs } from "../../components/SegTabs";
import { cacheDeletePrefix } from "../../lib/cache";
import { CACHE_KEYS } from "../../lib/cacheKeys";
import { SeoTab } from "../seo/SeoTab";
import { ChatsTab } from "./ChatsTab";
import { CompetitorTab } from "./CompetitorTab";

export type TopicId = "seo" | "zo" | "cp";

const TOPICS: Array<{ id: TopicId; label: string }> = [
  { id: "seo", label: "SEO" },
  { id: "zo", label: "Customer Chats" },
  { id: "cp", label: "Competitor Analysis" },
];

export function ResearchView() {
  const [active, setActive] = useState<TopicId>("cp");
  const [refreshKey, setRefreshKey] = useState(0);

  return (
    <div className="pgwrap">
      <PageHeader title="Research" sub="SEO, customer chats and what competitors are doing.">
        {active !== "seo" && (
          <button type="button" className="btn btn-white"
            onClick={() => { cacheDeletePrefix(CACHE_KEYS.competitor); setRefreshKey((k) => k + 1); }}>
            <Ico k="refresh" /> Refresh
          </button>
        )}
      </PageHeader>
      <SegTabs label="Research topic" options={TOPICS} value={active} onChange={setActive} />
      {active === "seo" && <SeoTab />}
      {active === "zo" && <ChatsTab key={refreshKey} />}
      {/* bump refreshKey to remount the tab so Refresh re-runs its fetches */}
      {active === "cp" && <CompetitorTab key={refreshKey} />}
    </div>
  );
}
