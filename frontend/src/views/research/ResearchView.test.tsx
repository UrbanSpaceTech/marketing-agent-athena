import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { cacheGet, cacheSet } from "../../lib/cache";
import { CACHE_KEYS } from "../../lib/cacheKeys";
import { ResearchView } from "./ResearchView";

// setupTests.ts already clears localStorage after each test.
afterEach(() => vi.restoreAllMocks());

const tab = (name: string) => screen.getByRole("button", { name });
const renderView = () => {
  vi.stubGlobal("fetch", vi.fn(() => new Promise(() => {}))); // competitor tab stays loading
  render(<ResearchView />);
};

test("has the three research topics and opens on competitors", () => {
  renderView();
  for (const name of ["SEO", "Customer Chats", "Competitor Analysis"])
    expect(tab(name)).toBeInTheDocument();
  expect(tab("Competitor Analysis")).toHaveAttribute("aria-pressed", "true");
});

test("SEO loads its report", async () => {
  renderView();
  await userEvent.click(tab("SEO"));
  expect(vi.mocked(fetch).mock.calls.at(-1)?.[0]).toBe("/seo/report?days=28");
});

test("chats load only when their tab is opened", async () => {
  renderView();
  const chats = () => vi.mocked(fetch).mock.calls.filter(([url]) => String(url).startsWith("/chats"));
  expect(chats()).toHaveLength(0);
  await userEvent.click(tab("Customer Chats"));
  expect(chats().map(([url]) => url)).toEqual(["/chats?channel=whatsapp&offset=0&days=30"]);
});

test("Refresh clears the cached competitor analysis only", async () => {
  renderView();
  cacheSet(`${CACHE_KEYS.competitor}:BigBox`, { a: 1 });
  cacheSet(CACHE_KEYS.socialReviews, { b: 2 });
  await userEvent.click(screen.getByRole("button", { name: /refresh/i }));
  expect(cacheGet(`${CACHE_KEYS.competitor}:BigBox`)).toBeUndefined();
  expect(cacheGet(CACHE_KEYS.socialReviews)).toEqual({ b: 2 });
});

test("Refresh on the chats tab has Zoho read again and stays on the channel", async () => {
  const fetch = vi.fn((url: string) => Promise.resolve(url === "/chats/refresh"
    ? new Response(null, { status: 204 })
    : new Response(JSON.stringify({ status: "live", message: "", items: [], total: 0, content: null }))));
  vi.stubGlobal("fetch", fetch);
  render(<ResearchView />);
  await userEvent.click(tab("Customer Chats"));
  await userEvent.click(tab("Instagram"));
  fetch.mockClear();

  await userEvent.click(screen.getByRole("button", { name: /refresh/i }));

  expect(fetch.mock.calls.map(([url]) => url)).toEqual(
    ["/chats/refresh", "/chats?channel=instagram&offset=0&days=30"]);
  expect(tab("Instagram")).toHaveAttribute("aria-pressed", "true");
});
