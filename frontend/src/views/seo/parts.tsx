import { createContext, useContext, type ReactNode } from "react";

/** False when the period before is older than Google keeps, so no change is shown. */
export const CompareContext = createContext(true);

const Arrow = ({ up, children }: { up: boolean; children: ReactNode }) => (
  <span className={`seo-change ${up ? "up" : "down"}`}>
    <span aria-hidden="true">{up ? "↑" : "↓"} </span>
    <span className="sr-only">{up ? "up" : "down"} </span>
    {children}
  </span>
);

/** Change from the period before. For rank, a smaller number is better. */
export function Change({ now, before, kind = "share" }: {
  now: number | null; before: number | null; kind?: "share" | "points" | "rank" | "count";
}) {
  const compare = useContext(CompareContext);
  if (!compare || now === null) return <span className="seo-change">–</span>;
  if (before === null) return <span className="seo-change">New</span>;
  if (kind !== "count" && (!before || !now)) return <span className="seo-change">–</span>;
  const diff = kind === "rank" ? before - now
    : kind === "points" ? (now - before) * 100
      : kind === "count" ? now - before : (now / before - 1) * 100;
  const size = Math.abs(diff).toFixed(kind === "share" || kind === "count" ? 0 : 1);
  if (Number(size) === 0) return <span className="seo-change">0</span>;
  return <Arrow up={diff > 0}>{size}{{ share: "%", points: " pts", rank: "", count: "" }[kind]}</Arrow>;
}

export function Tile({ label, value, hint, children }: {
  label: string; value: string; hint?: string; children: ReactNode;
}) {
  return (
    <div className="kpi" title={hint}>
      <dt className="kpi-lbl">{label}</dt>
      <dd><div className="kpi-val">{value}</div><div className="kpi-delta">{children}</div></dd>
    </div>
  );
}

/** First column is the name; the rest are figures. */
export function DataTable({ head, rows }: { head: string[]; rows: Array<{ key: string; cells: ReactNode[] }> }) {
  if (rows.length === 0) return <div className="empty-note">No data</div>;
  const num = (i: number) => (i ? "num" : undefined);
  return (
    <div className="table-wrap">
      <table className="table seo-table">
        <thead><tr>{head.map((h, i) => <th key={h} scope="col" className={num(i)}>{h}</th>)}</tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.key}>{r.cells.map((c, i) => <td key={head[i]} className={num(i)}>{c}</td>)}</tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
