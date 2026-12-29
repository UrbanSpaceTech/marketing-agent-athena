/** 2500000 -> "2.5M", 11800 -> "11.8k", 1000 -> "1k", 950 -> "950". */
export const fmt = (n: number): string =>
  n >= 1_000_000
    ? `${(n / 1_000_000).toFixed(1).replace(/\.0$/, "")}M`
    : n >= 1000
      ? `${(n / 1000).toFixed(1).replace(/\.0$/, "")}k`
      : n.toLocaleString();

/** 1240 -> "1,240"; from 10,000 up it is shortened, 12480 -> "12.5K". */
export const fmtShort = (n: number): string =>
  n >= 10_000 ? fmt(n).toUpperCase() : n.toLocaleString("en-US");

/** "25 Dec", with the year only when it is not this one. Singapore time. */
export function fmtDate(iso: string): string {
  const d = new Date(iso);
  const sameYear = d.getFullYear() === new Date().getFullYear();
  return d.toLocaleDateString("en-GB", {
    day: "numeric", month: "short", year: sameYear ? undefined : "numeric", timeZone: "Asia/Singapore",
  });
}

/** "3:44 pm" today, "28 Dec, 3:44 pm" otherwise. Singapore time. */
export function fmtWhen(iso: string): string {
  const at = new Date(iso);
  const time = at.toLocaleTimeString("en-US", {
    hour: "numeric", minute: "2-digit", timeZone: "Asia/Singapore",
  }).replace(/\s?([AP])M$/, (_, half: string) => ` ${half.toLowerCase()}m`);
  const day = (d: Date) => d.toLocaleDateString("en-CA", { timeZone: "Asia/Singapore" });
  return day(at) === day(new Date()) ? time : `${fmtDate(iso)}, ${time}`;
}
