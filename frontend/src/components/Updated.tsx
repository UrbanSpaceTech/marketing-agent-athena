import { useState } from "react";
import { useApi } from "../hooks/useApi";
import { api } from "../lib/api";
import { fmtWhen } from "../lib/fmt";
import { useModes } from "../providers/useModes";
import type { IngestSource } from "../types";
import { Ico } from "./Ico";
import { StatusBadge } from "./StatusBadge";

/** When posts and reviews were last pulled, with a button to pull them again. */
export function Updated({ onRefreshed }: { onRefreshed: () => void }) {
  const modes = useModes();
  const last = useApi(api.lastUpdated);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState("");
  const zoho = modes?.social_provider === "zoho_social";
  const sample = modes && modes.sources[zoho ? "zoho_social" : "meta"] !== "live";

  async function refresh() {
    setBusy(true);
    setNote("");
    const sources: IngestSource[] = zoho ? ["zoho_social"] : ["meta", "google_reviews"];
    try {
      const results = await Promise.all(sources.map((s) => api.ingest(s)));
      if (results.every((r) => r.skipped)) setNote("Not connected, so nothing was pulled.");
      else if (results.some((r) => r.failed?.length)) setNote("Some data could not be pulled.");
      last.reload();
      onRefreshed();
    } catch {
      setNote("The update failed. Try again.");
    } finally {
      setBusy(false);
    }
  }

  const at = last.data?.updated_at;
  return (
    <div className="updated">
      {sample && <StatusBadge kind="data" source="own_posts" />}
      <span role="status">
        {busy ? "Updating, this can take a few minutes…"
          : note || (last.loading ? "" : at ? `Updated ${fmtWhen(at)}` : "Not updated yet")}
      </span>
      <button type="button" className="btn btn-white btn-sm" onClick={refresh} disabled={busy || !modes}>
        <Ico k="refresh" /> Refresh
      </button>
    </div>
  );
}
