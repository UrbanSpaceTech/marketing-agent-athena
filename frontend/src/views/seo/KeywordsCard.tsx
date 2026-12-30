import { useState, type FormEvent } from "react";
import { api } from "../../lib/api";
import type { SeoKeywordRow } from "../../types";
import { googlePage, place, whole } from "./format";
import { Change, DataTable } from "./parts";

const SHOWN = 10;
const onPageOne = (positions: Array<number | null>) => positions.filter((n) => n !== null && n <= 10).length;

/** The searches we want to rank for, with the list edited in place. */
export function KeywordsCard({ rows, onSaved }: { rows: SeoKeywordRow[]; onSaved: () => void }) {
  const [all, setAll] = useState(false);
  const [draft, setDraft] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  async function save(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError("");
    try {
      await api.saveSeoKeywords((draft ?? "").split("\n"));
      setDraft(null);
      onSaved();
    } catch (err) {
      setError((err instanceof Error && err.message) || "Could not save.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <section className="card">
      <div className="seo-head">
        <h3 className="sec-title">Target keywords</h3>
        {draft === null && (
          <>
            {rows.length > 0 && (
              <p>
                <b>{onPageOne(rows.map((r) => r.position))} of {rows.length}</b> on page 1{" "}
                <Change kind="count" now={onPageOne(rows.map((r) => r.position))}
                  before={onPageOne(rows.map((r) => r.prev_position))} />
              </p>
            )}
            <button type="button" className="btn btn-white btn-sm"
              onClick={() => setDraft(rows.map((r) => r.key).join("\n"))}>
              {rows.length ? "Edit" : "Add keywords"}
            </button>
          </>
        )}
      </div>
      {draft === null ? (
        <>
          <DataTable head={["Keyword", "Clicks", "Views", "Position", "Google page", "Change"]}
            rows={(all ? rows : rows.slice(0, SHOWN)).map((r) => ({
              key: r.key,
              cells: [r.key, whole(r.clicks), whole(r.impressions), place(r.position),
                r.position === null ? "–" : googlePage(r.position),
                <Change now={r.position} before={r.prev_position} kind="rank" />],
            }))} />
          {rows.length > SHOWN && (
            <button type="button" className="btn btn-white btn-sm seo-more" aria-expanded={all}
              onClick={() => setAll(!all)}>
              {all ? "Show fewer" : `Show all ${rows.length}`}
            </button>
          )}
        </>
      ) : (
        <form onSubmit={save}>
          <textarea className="gprompt" aria-label="Keywords, one per line" placeholder="One keyword per line"
            rows={14} autoFocus value={draft} onChange={(e) => setDraft(e.target.value)} />
          {error && <p className="async-note err" role="alert">{error}</p>}
          <div className="seo-buttons">
            <button className="btn btn-ora btn-sm" disabled={saving}>Save</button>
            <button type="button" className="btn btn-white btn-sm" disabled={saving}
              onClick={() => { setDraft(null); setError(""); }}>Cancel</button>
          </div>
        </form>
      )}
    </section>
  );
}
