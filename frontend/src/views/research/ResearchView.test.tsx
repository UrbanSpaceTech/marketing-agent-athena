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

test("chats are an empty placeholder that fetches nothing", async () => {
  renderView();
  const calls = vi.mocked(fetch).mock.calls.length;
  await userEvent.click(tab("Customer Chats"));
  expect(screen.getByText("Customer chats are under review")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /refresh/i })).toBeNull();
  expect(vi.mocked(fetch).mock.calls.length).toBe(calls);
});

test("Refresh clears the cached competitor analysis only", async () => {
  renderView();
  cacheSet(`${CACHE_KEYS.competitor}:BigBox`, { a: 1 });
  cacheSet(CACHE_KEYS.socialReviews, { b: 2 });
  await userEvent.click(screen.getByRole("button", { name: /refresh/i }));
  expect(cacheGet(`${CACHE_KEYS.competitor}:BigBox`)).toBeUndefined();
  expect(cacheGet(CACHE_KEYS.socialReviews)).toEqual({ b: 2 });
});
