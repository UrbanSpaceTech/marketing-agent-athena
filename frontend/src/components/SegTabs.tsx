/** Pill tabs: one of a few choices, all visible. */
export function SegTabs<T extends string>({ label, options, value, onChange }: {
  label: string; options: ReadonlyArray<{ id: T; label: string }>; value: T; onChange: (id: T) => void;
}) {
  return (
    <div className="seg" role="group" aria-label={label}>
      {options.map((o) => (
        <button key={o.id} type="button" className={o.id === value ? "on" : ""}
          aria-pressed={o.id === value} onClick={() => onChange(o.id)}>
          {o.label}
        </button>
      ))}
    </div>
  );
}
