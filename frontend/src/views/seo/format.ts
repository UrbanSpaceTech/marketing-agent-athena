export const whole = (n: number) => Math.round(n).toLocaleString("en-SG");
export const percent = (n: number) => `${(n * 100).toFixed(1)}%`;
export const place = (n: number | null) => (n ? n.toFixed(1) : "–");

/** "25 Dec", with the year only when it is not this one. The dates are plain days, not times. */
export const dayLabel = (iso: string) =>
  new Date(iso).toLocaleDateString("en-GB", {
    day: "numeric", month: "short", timeZone: "UTC",
    year: iso.startsWith(String(new Date().getFullYear())) ? undefined : "numeric",
  });

const CONTACTS: Array<[RegExp, string]> = [[/whatsapp/, "WhatsApp"], [/phone|call/, "Phone"], [/mail/, "Email"]];
/** x_whatsapp_click reads as WhatsApp. Anything new shows its Analytics name. */
export const contactName = (event: string) =>
  CONTACTS.find(([r]) => r.test(event))?.[1] ?? event.replace(/_/g, " ");

const DEVICES: Record<string, string> = { MOBILE: "Phones", DESKTOP: "Computers", TABLET: "Tablets" };
export const deviceName = (key: string) => DEVICES[key] ?? key;

/** Ten results to a page. */
export const googlePage = (position: number) => Math.max(1, Math.ceil(position / 10));
export const pagePath = (url: string) => url.replace(/^https?:\/\/[^/]+/, "") || "/";
