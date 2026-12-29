import { StatusBadge } from "../../components/StatusBadge";
import type { CompetitorPlatformStat } from "../../lib/derive";
import { CompetitorRankRows } from "./CompetitorRankRows";

export function PlatformCard({ label, stat }: { label: string; stat: CompetitorPlatformStat }) {
  return (
    <div className="soc-card">
      <div className="soc-hdr">
        <span>{label}</span><small>{stat.commentCount} comments</small>
        <StatusBadge kind="data" source="meta" />
      </div>
      <div className="comp-block">
        <div className="comp-num-lbl">Posts tracked</div>
        <div className="comp-num-val">{stat.postsTracked}</div>
        <div className="comp-last-active">Last active: {stat.lastActive ? stat.lastActive.slice(0, 10) : "—"}</div>
      </div>
      <CompetitorRankRows posts={stat.recent} />
    </div>
  );
}
