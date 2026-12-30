import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import type { SeoReport } from "../../types";
import { contactName, googlePage } from "./format";
import { axisTop } from "./LineChart";
import { SeoTab } from "./SeoTab";

const row = (key: string, position: number, prev: number | null) =>
  ({ key, clicks: 4, impressions: 100, ctr: 0.04, position, prev_position: prev });

function report(over: Partial<SeoReport> = {}): SeoReport {
  return {
    period: { start: "2026-12-18", end: "2026-12-24", prev_start: "2026-12-11", prev_end: "2026-12-17",
      compare: true, earliest: "2025-08-27", latest: "2026-12-24" },
    search: { status: "live", message: "", data: {
      totals: { clicks: 120, impressions: 3000, ctr: 0.04, position: 12 },
      prev: { clicks: 100, impressions: 3000, ctr: 0.05, position: 10 },
      daily: [{ date: "2026-12-18", value: 50 }, { date: "2026-12-19", value: 70 }],
      queries: [row("boxes", 12, 15)], pages: [row("https://shop.test/units", 4, 4)],
      near_page_one: [row("boxes", 12, 15)], devices: [row("MOBILE", 8, 9)],
      keywords: [row("boxes", 9, 12), { key: "crates", clicks: 0, impressions: 0, position: null, prev_position: 8 },
        ...Array.from({ length: 10 }, (_, i) => row(`extra ${i}`, 30, 30))] } },
    visits: { status: "live", message: "", data: {
      totals: { visitors: 200, contact_clicks: 8 }, prev: { visitors: 100, contact_clicks: 8 },
      daily: [{ date: "2026-12-18", value: 90 }],
      channels: [{ name: "Direct", visitors: 200, contact_clicks: 8 }],
      contacts: [{ name: "x_whatsapp_click", clicks: 8, prev_clicks: 0 }] } },
    ...over,
  };
}

let answer: (url: string, init?: RequestInit) => { status?: number; body: unknown };
const calls = () => vi.mocked(fetch).mock.calls.map(([url]) => String(url));

beforeEach(() => {
  answer = () => ({ body: report() });
  vi.stubGlobal("ResizeObserver", class { observe() {} disconnect() {} });
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const { status = 200, body } = answer(url, init);
    return { ok: status < 400, status, statusText: "", json: async () => body };
  }));
});
afterEach(() => vi.unstubAllGlobals());

const card = async (name: string) =>
  within((await screen.findByRole("heading", { name })).closest("section")!);

test("shows both sources with changes, where a lower position is better", async () => {
  render(<SeoTab />);
  const search = await card("Google search");
  expect(search.getAllByText("120")[0].closest(".kpi")).toHaveTextContent("up 20%");
  expect(search.getByText("Average position").closest(".kpi")).toHaveTextContent("down 2.0");
  expect((await card("Phones and computers")).getByRole("row", { name: /Phones.*up 1\.0/ })).toBeInTheDocument();
  const site = await card("Website");
  expect(site.getByText("Contact rate").closest(".kpi")).toHaveTextContent("4.0%");
  expect(site.getByText("WhatsApp")).toBeInTheDocument();
  expect(screen.getByText("vs 11 Dec – 17 Dec")).toBeInTheDocument();
});

test("counts target keywords on page 1 and can show them all", async () => {
  render(<SeoTab />);
  const keywords = await card("Target keywords");
  // boxes came onto page 1 and crates dropped off it, so the count did not move.
  expect(keywords.getByText("1 of 12").parentElement).toHaveTextContent("1 of 12 on page 1 0");
  expect(keywords.queryByText("extra 9")).toBeNull();
  await userEvent.click(keywords.getByRole("button", { name: "Show all 12" }));
  expect(keywords.getByText("extra 9")).toBeInTheDocument();
});

test("saving keywords reloads the report, and a refusal keeps what was typed", async () => {
  let refuse = true;
  answer = (_url, init) => init?.method !== "PUT" ? { body: report() }
    : refuse ? { status: 422, body: { detail: "Use up to 200 keywords." } } : { body: { keywords: [] } };
  render(<SeoTab />);
  const keywords = await card("Target keywords");
  await userEvent.click(keywords.getByRole("button", { name: "Edit" }));
  const box = keywords.getByLabelText("Keywords, one per line");
  await userEvent.clear(box);
  await userEvent.type(box, "one{enter}two");
  await userEvent.click(keywords.getByRole("button", { name: "Save" }));
  expect(await screen.findByText("Use up to 200 keywords.")).toBeInTheDocument();
  expect(box).toHaveValue("one\ntwo");
  refuse = false;
  await userEvent.click(keywords.getByRole("button", { name: "Save" }));
  await waitFor(() => expect(calls().filter((u) => u.startsWith("/seo/report"))).toHaveLength(2));
  const put = vi.mocked(fetch).mock.calls.filter(([, init]) => init?.method === "PUT").at(-1)!;
  expect(JSON.parse(String(put[1]!.body))).toEqual({ keywords: ["one", "two"] });
});

test("chosen dates load only on Apply", async () => {
  render(<SeoTab />);
  fireEvent.change(await screen.findByLabelText("From"), { target: { value: "2026-12-01" } });
  expect(calls()).toEqual(["/seo/report?days=28"]);
  await userEvent.click(screen.getByRole("button", { name: "Apply" }));
  expect(calls().at(-1)).toBe("/seo/report?start=2026-12-01&end=2026-12-24");
  expect(screen.getByRole("button", { name: "28 days" })).toHaveAttribute("aria-pressed", "false");
});

test("one source can be off and the other failing", async () => {
  answer = () => ({ body: report({
    search: { status: "error", message: "Search Console refused access.", data: null },
    visits: { status: "off", message: "", data: null } }) });
  render(<SeoTab />);
  expect(await screen.findByRole("alert")).toHaveTextContent("Search Console refused access.");
  expect(screen.getByText("Google Analytics is not connected.")).toBeInTheDocument();
});

test("a failed load can be retried", async () => {
  answer = () => ({ status: 500, body: {} });
  render(<SeoTab />);
  const retry = await screen.findByRole("button", { name: "Retry" });
  answer = () => ({ body: report() });
  await userEvent.click(retry);
  expect(await screen.findByRole("heading", { name: "Google search" })).toBeInTheDocument();
});

test("no change is shown when Google has nothing older to compare with", async () => {
  const old = report();
  answer = () => ({ body: { ...old, period: { ...old.period, compare: false } } });
  render(<SeoTab />);
  const tile = (await screen.findByText("Average position")).closest(".kpi");
  expect(tile).toHaveTextContent("–");
  expect(screen.queryByText(/^vs /)).toBeNull();
});

test("labels", () => {
  expect(contactName("fpd_whatsapp_click")).toBe("WhatsApp");
  expect(contactName("new_form")).toBe("new form");
  expect([1, 10, 10.1, 24].map(googlePage)).toEqual([1, 1, 2, 3]);
  expect([0, 4, 9, 120].map(axisTop)).toEqual([4, 4, 20, 200]);
});
