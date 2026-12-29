import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { ModesContext } from "../../providers/ModesProvider";
import { CompetitorTab } from "./CompetitorTab";

afterEach(() => vi.restoreAllMocks());
beforeEach(() => localStorage.clear());   // per-competitor cache must not bleed across tests
const ok = (body: unknown) => ({ ok: true, status: 200, statusText: "OK", json: async () => body });
const list = (items: unknown[]) => ok({ items, count: items.length });

const PAGES = [
  { id: 1, platform: "facebook", name: "BigBox", external_id: "", enabled: true, created_at: "", updated_at: "" },
  { id: 2, platform: "instagram", name: "BigBox", external_id: "bigbox_sg", enabled: true, created_at: "", updated_at: "" },
  { id: 3, platform: "google", name: "BigBox", external_id: "place123", enabled: true, created_at: "", updated_at: "" },
];

function stub({ pages = PAGES, posts = [] as unknown[], reviews = [] as unknown[], analysis = {} as object }) {
  vi.stubGlobal("fetch", vi.fn((url: string) => {
    if (url.startsWith("/data/own-posts")) return Promise.resolve(list([]));
    if (url.startsWith("/data/google-reviews"))
      return Promise.resolve(list([{ id: 1, source_id: "g1", star_rating: 5, comment: "Great", reviewer: "A",
        window_date: "2026-07-01T00:00:00Z" }]));
    if (url.startsWith("/ingest/"))
      return Promise.resolve(ok({ source: "competitor", inserted: 0, updated: 0, total: 0, failed: [], skipped: true }));
    if (url.startsWith("/config/competitors")) return Promise.resolve(list(pages));
    if (url.startsWith("/research/competitor"))
      return Promise.resolve(ok({ insights: { activity_summary: "Promo-heavy.",
        recommendations: [{ title: "Publish prices", detail: "They hide pricing.", confidence: 4,
          confidence_reason: "Several reviews." }] },
        titles: [], prefill_prompt: "", ...analysis }));
    if (url.startsWith("/data/competitor-posts")) return Promise.resolve(list(posts));
    if (url.startsWith("/data/competitor-reviews")) return Promise.resolve(list(reviews));
    return Promise.reject(new Error(`unexpected ${url}`));
  }));
}

test("compares you with them and shows their posts, reviews and recommendations", async () => {
  stub({
    posts: [
      { id: 1, source_id: "a", competitor: "BigBox", platform: "facebook",
        text: "BigBox FB promo", like_count: 5, comment_count: 4, window_date: "2026-07-08T00:00:00Z" },
      { id: 2, source_id: "b", competitor: "bigbox_sg", platform: "instagram",
        text: "BigBox IG reel", like_count: 9, comment_count: 6, window_date: "2026-07-07T00:00:00Z" },
    ],
    reviews: [{ id: 1, source_id: "r1", competitor: "BigBox", star_rating: 3, comment: "Queues at peak.",
      reviewer: "Ong K.", place_rating: 4.4, place_review_count: 210, window_date: "2026-07-06T00:00:00Z" }],
  });
  render(<CompetitorTab />);

  expect(await screen.findByRole("link", { name: "instagram.com/bigbox_sg" }))
    .toHaveAttribute("href", "https://www.instagram.com/bigbox_sg");
  expect(screen.getByRole("link", { name: "Search Facebook (page not saved)" })).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Open in Google Maps" }).getAttribute("href"))
    .toContain("query_place_id=place123");
  expect(await screen.findByText("BigBox FB promo")).toBeInTheDocument();
  expect(await screen.findByText("BigBox IG reel")).toBeInTheDocument();       // alias-joined
  expect(screen.getByText("4 comments")).toBeInTheDocument();
  expect(screen.getByText("6 comments")).toBeInTheDocument();
  expect(await screen.findByText("Ong K.")).toBeInTheDocument();
  expect(screen.getByRole("columnheader", { name: "UrbanSpace (you)" })).toBeInTheDocument();
  expect(screen.getByText("★ 5.0")).toBeInTheDocument();              // yours
  expect(screen.getByText("★ 4.4")).toBeInTheDocument();              // theirs, with Google's own total
  expect(screen.getByText("210")).toBeInTheDocument();
  expect(await screen.findByText("Publish prices")).toBeInTheDocument();
});

test("with nothing loaded, offers to load and says why it cannot", async () => {
  stub({});
  const sample = { sources: { meta: "fixture", google_reviews: "fixture", google_ads: "fixture", zoho: "fixture",
    google_places: "fixture" }, ai: { llm: "live", image: "fake", canva: "fake" } };
  render(<ModesContext.Provider value={sample}><CompetitorTab /></ModesContext.Provider>);
  await userEvent.click(await screen.findByRole("button", { name: "Load recent posts" }));
  expect(await screen.findByText("Not connected yet: posts need Meta access, and reviews need a Google Places key."))
    .toBeInTheDocument();
  expect(screen.queryByText("How to compete")).toBeNull();
  // Nothing is pulled from a source that only holds sample data.
  expect(vi.mocked(fetch).mock.calls.some(([url]) => String(url).startsWith("/ingest/"))).toBe(false);
  // No advice to give, so nothing is sent to Claude.
  expect(vi.mocked(fetch).mock.calls.some(([url]) => String(url).startsWith("/research/"))).toBe(false);
});

test("shows empty state when no competitors", async () => {
  stub({ pages: [], analysis: { has_data: false } });
  render(<CompetitorTab />);
  expect(await screen.findByText(/No competitors tracked yet/)).toBeInTheDocument();
});
