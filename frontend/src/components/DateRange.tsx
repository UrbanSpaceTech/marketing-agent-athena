import { useState, type FormEvent } from "react";

/** A From and a To date. Nothing loads until Apply, so both can be changed first. */
export function DateRange({ start: from, end: to, min, max, onPick }: {
  start: string; end: string; min?: string; max: string;
  onPick: (start: string, end: string) => void;
}) {
  const [start, setStart] = useState(from);
  const [end, setEnd] = useState(to);
  const changed = start !== from || end !== to;
  return (
    <form className="date-range" onSubmit={(e: FormEvent) => { e.preventDefault(); onPick(start, end); }}>
      <input type="date" aria-label="From" required min={min} max={max}
        value={start} onChange={(e) => setStart(e.target.value)} />
      <span aria-hidden="true">–</span>
      <input type="date" aria-label="To" required min={start || min} max={max}
        value={end} onChange={(e) => setEnd(e.target.value)} />
      {changed && <button className="btn btn-ora btn-sm">Apply</button>}
    </form>
  );
}
