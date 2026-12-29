/** A small trend line for a headline number, one point a week, oldest first. */
export function Sparkline({ values, label }: { values: number[]; label: string }) {
  // A week can be below zero (followers lost), so the line is scaled from its lowest point.
  const min = Math.min(...values, 0);
  const max = Math.max(...values, 1);
  const step = 112 / Math.max(values.length - 1, 1);
  const x = (i: number) => 4 + i * step;
  const y = (v: number) => 25 - ((v - min) / (max - min)) * 21;
  const weeksAgo = (i: number) => values.length - 1 - i;
  return (
    <svg className="spark" width="120" height="30" viewBox="0 0 120 30" role="img"
      aria-label={`${label}, last ${values.length} weeks: ${values.join(", ")}`}>
      <polyline points={values.map((v, i) => `${x(i)},${y(v)}`).join(" ")} />
      <circle cx={x(values.length - 1)} cy={y(values[values.length - 1])} r="3.5" />
      {values.map((v, i) => (
        <rect key={i} x={x(i) - step / 2} y="0" width={step} height="30">
          <title>{`${weeksAgo(i) === 0 ? "Last 7 days" : `${weeksAgo(i)} weeks before`}: ${v}`}</title>
        </rect>
      ))}
    </svg>
  );
}
