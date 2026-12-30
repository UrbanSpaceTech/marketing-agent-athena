import { useState } from "react";
import { api } from "../../lib/api";
import { useModes } from "../../providers/useModes";
import { useToast } from "../../providers/useToast";
import type { IngestSource } from "../../types";
import { SectionCard } from "./SectionCard";

/** The sources a screen shows. Keyword and chat sources are left out until theirs are built. */
function sourcesFor(provider: string | undefined): IngestSource[] {
  const own: IngestSource[] = provider === "zoho_social" ? ["zoho_social"] : ["meta", "google_reviews"];
  return [...own, "competitor", "competitor_reviews"];
}

export function DataSourcesSection() {
  const toast = useToast();
  const [results, setResults] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState<string | null>(null);
  const sources = sourcesFor(useModes()?.social_provider);

  const runOne = async (source: IngestSource) => {
    setBusy(source);
    try {
      const r = await api.ingest(source);
      if (r.skipped) {
        // Not in use with the current settings (social provider, or fixture-pinned in
        // live mode with no fixture DB). Not an error — run-all keeps going.
        setResults((m) => ({ ...m, [source]: "skipped (not in use with current settings)" }));
        toast(`Skipped ${source}`);
      } else {
        const failed = r.failed.length ? ` · failed: ${r.failed.join(", ")}` : "";
        setResults((m) => ({ ...m, [source]: `${r.inserted} new, ${r.updated} updated${failed}` }));
        toast(`Ingested ${source}`);
      }
    } catch (e) {
      toast(`Failed: ${e instanceof Error ? e.message : e}`);
    } finally {
      setBusy(null);
    }
  };
  // Sequential so a shared DB/adapter isn't hit by several ingests at once.
  const runAll = async () => { for (const s of sources) await runOne(s); };

  return (
    <SectionCard title="Data Sources"
      sub="Pull the latest data from each source into the active database (live or fixture, per SOURCE_MODE).">
      {sources.map((s) => (
        <div className="sdraft-row" key={s}>
          <div style={{ flex: 1 }}>
            <div className="sdraft-title">{s}</div>
            {results[s] && <div className="sdraft-meta">{results[s]}</div>}
          </div>
          <button className="btn btn-outline btn-sm" disabled={busy !== null}
            onClick={() => runOne(s)}>
            {busy === s ? "Ingesting…" : "Ingest"}
          </button>
        </div>
      ))}
      <div style={{ marginTop: 12 }}>
        <button className="btn btn-ora btn-sm" disabled={busy !== null} onClick={runAll}>
          Ingest all
        </button>
      </div>
    </SectionCard>
  );
}
