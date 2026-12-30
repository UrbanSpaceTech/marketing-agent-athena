import { useId, useLayoutEffect, useRef, useState } from "react";
import type { SeoDay } from "../../types";
import { dayLabel, whole } from "./format";

const H = 250;
const M = { top: 12, right: 8, bottom: 28, left: 40 };

/** Round top for the axis, so its four steps are whole, readable numbers. */
export function axisTop(max: number): number {
  const step = Math.max(1, max / 4);
  const unit = 10 ** Math.floor(Math.log10(step));
  return 4 * unit * ([1, 2, 2.5, 5, 10].find((m) => m * unit >= step && Number.isInteger(m * unit)) ?? 10);
}

/** One figure a day. Pointer or arrow keys read a day; screen readers also get a table. */
export function LineChart({ points, noun }: { points: SeoDay[]; noun: string }) {
  const box = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(600);
  const [at, setAt] = useState<number | null>(null);
  const fade = useId();
  // Before the first paint, so a phone never gets a chart wider than its screen.
  useLayoutEffect(() => {
    const fit = () => setWidth(Math.max(160, box.current?.clientWidth ?? 0));
    fit();
    const watch = new ResizeObserver(fit);
    watch.observe(box.current!);
    return () => watch.disconnect();
  }, []);

  const last = points.length - 1;
  const top = axisTop(Math.max(...points.map((p) => p.value)));
  const x = (i: number) => M.left + (i / Math.max(1, last)) * (width - M.left - M.right);
  const y = (v: number) => H - M.bottom - (v / top) * (H - M.top - M.bottom);
  const gaps = width < 300 ? 1 : 3;   // a phone only has room for the first and last date
  const ticks = [...new Set(Array.from({ length: gaps + 1 }, (_, n) => Math.round((n * last) / gaps)))];
  const picked = at === null ? undefined : points[Math.min(at, last)];
  const px = x(Math.min(at ?? 0, last));
  const path = points.map((p, i) => `${x(i)},${y(p.value)}`).join(" ");

  return (
    <div className="seo-chart" ref={box}>
      <svg width={width} height={H} role="img" tabIndex={0}
        aria-label={`${noun} per day. Use the left and right arrow keys to read each day.`}
        onPointerMove={(e) => {
          const pos = e.clientX - e.currentTarget.getBoundingClientRect().left;
          const i = Math.round(((pos - M.left) / (width - M.left - M.right)) * last);
          setAt(Math.min(last, Math.max(0, i)));
        }}
        onPointerLeave={() => setAt(null)}
        onFocus={() => setAt((i) => i ?? last)}
        onBlur={() => setAt(null)}
        onKeyDown={(e) => {
          const step = e.key === "ArrowLeft" ? -1 : e.key === "ArrowRight" ? 1 : 0;
          if (!step) return;
          e.preventDefault();
          setAt((i) => Math.min(last, Math.max(0, (i ?? last) + step)));
        }}>
        {[0, 1, 2, 3, 4].map((n) => (
          <g key={n}>
            <line className={n ? "grid" : "base"} x1={M.left} x2={width - M.right}
              y1={y((n * top) / 4)} y2={y((n * top) / 4)} />
            <text x={M.left - 8} y={y((n * top) / 4) + 4} textAnchor="end">{whole((n * top) / 4)}</text>
          </g>
        ))}
        {ticks.map((i) => (
          <text key={i} x={x(i)} y={H - 6} textAnchor={i === 0 ? "start" : i === last ? "end" : "middle"}>
            {dayLabel(points[i].date)}
          </text>
        ))}
        <defs>
          <linearGradient id={fade} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor="var(--ora)" stopOpacity="0.2" />
            <stop offset="1" stopColor="var(--ora)" stopOpacity="0" />
          </linearGradient>
        </defs>
        <polygon fill={`url(#${fade})`} points={`${x(0)},${y(0)} ${path} ${x(last)},${y(0)}`} />
        <polyline className="line" points={path} />
        {last === 0 && <circle className="dot" cx={x(0)} cy={y(points[0].value)} r={5} />}
        {picked && (
          <>
            <line className="base" x1={px} x2={px} y1={M.top} y2={H - M.bottom} />
            <circle className="dot" cx={px} cy={y(picked.value)} r={5} />
          </>
        )}
      </svg>
      {picked && (
        <div className="seo-tip" role="status"
          style={px > width / 2 ? { right: width - px + 10 } : { left: px + 10 }}>
          <strong>{whole(picked.value)}</strong> {noun.toLowerCase()}
          <div>{dayLabel(picked.date)}</div>
        </div>
      )}
      <div className="sr-only">
        <table>
          <caption>{noun} per day</caption>
          <tbody>
            {points.map((p) => (
              <tr key={p.date}><th scope="row">{dayLabel(p.date)}</th><td>{whole(p.value)}</td></tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
