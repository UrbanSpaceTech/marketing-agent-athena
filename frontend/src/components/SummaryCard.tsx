import { useState, type ReactNode } from "react";
import { useApi } from "../hooks/useApi";
import { api } from "../lib/api";
import { fmtWhen } from "../lib/fmt";
import type { Summary, SummaryKey } from "../types";
import { AiCard } from "./AiCard";

/** An AI summary that is only made when someone presses the button. Opening the page
 *  shows the last one saved, which everyone sees, and calls no AI. */
export function SummaryCard<T>({ summaryKey, title, sub, children }: {
  summaryKey: SummaryKey; title: string; sub: string; children: (content: T) => ReactNode;
}) {
  const saved = useApi(() => api.summary<T>(summaryKey), [summaryKey]);
  const [made, setMade] = useState<Summary<T>>();
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState("");
  const shown = made ?? saved.data;

  async function summarise() {
    setBusy(true);
    setNote("");
    try {
      const result = await api.makeSummary<T>(summaryKey);
      if (result.has_data === false) setNote("There is nothing to summarise yet.");
      else setMade(result);
    } catch (e) {
      setNote(`Could not summarise: ${e instanceof Error ? e.message : String(e)}`);
    } finally {
      setBusy(false);
    }
  }

  return (
    <AiCard title={title} sub={sub} ai={!!shown?.content}>
      {shown?.content && children(shown.content)}
      <div className="summary-foot">
        <button type="button" className={`btn btn-sm ${shown?.content ? "btn-white" : "btn-ora"}`}
          onClick={summarise} disabled={busy || saved.loading}>
          {busy ? "Summarising…" : shown?.content ? "Summarise again" : "Summarise"}
        </button>
        <span className="note" role="status">
          {note || saved.error
            || (shown?.created_at ? `Summarised ${fmtWhen(shown.created_at)}` : saved.loading ? "" : "Not summarised yet.")}
        </span>
      </div>
    </AiCard>
  );
}
