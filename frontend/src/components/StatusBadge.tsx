import { useModes } from "../providers/useModes";
import type { Modes } from "../types";

/** Live/Fixture dot + text (spec §4). kind="data" reads sources[source];
 *  kind="ai" reads ai.llm. Renders nothing until modes are known. `light` is
 *  for colored headers. "own_posts" and "reviews" follow whichever social
 *  provider supplies them. */
export function StatusBadge({ kind, source, light }: {
  kind: "data" | "ai"; source?: keyof Modes["sources"] | "own_posts" | "reviews"; light?: boolean;
}) {
  const modes = useModes();
  if (!modes || (kind === "data" && !source)) return null;
  const zoho = modes.social_provider === "zoho_social";
  const key = source === "own_posts" ? (zoho ? "zoho_social" : "meta")
    : source === "reviews" ? (zoho ? "zoho_social" : "google_reviews")
    : source;
  const live = kind === "ai" ? modes.ai.llm === "live" : modes.sources[key!] === "live";
  const text = kind === "ai" ? (live ? "Live AI" : "Sample AI") : (live ? "Live" : "Fixture");
  return (
    <span className={`stat-badge${light ? " light" : ""}`}>
      <span className="stat-dot" style={{ background: live ? "var(--green)" : "var(--gold)" }} />
      {text}
    </span>
  );
}
