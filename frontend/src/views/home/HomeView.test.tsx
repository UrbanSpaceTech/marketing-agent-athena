import { render, screen, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { HomeView } from "./HomeView";

afterEach(() => vi.restoreAllMocks());

const ok = (body: unknown) => ({ ok: true, status: 200, statusText: "OK", json: async () => body });
const list = (items: unknown[]) => ok({ items, count: items.length });
const daysAgo = (n: number) => new Date(Date.now() - n * 86_400_000).toISOString();
const post = (id: number, content: string, interactions: number, age: number) => ({
  id, source_id: `p${id}`, platform: "instagram", title: "", content, views: 2140, likes: 300,
  interactions, image_b64: "", permalink: `https://example.com/p${id}`, is_video: false,
  window_date: daysAgo(age),
});

const stat = (days: number, ago: number, reach: number) =>
  ({ network: "instagram", days, ago, followers: 650, new_followers: 4, reach, engagements: 3 });

function stubHomeFetch(engagement: unknown, previousReach = 7867) {
  vi.stubGlobal("fetch", vi.fn((url: string) => {
    if (url.startsWith("/data/last-updated")) return Promise.resolve(ok({ updated_at: daysAgo(0) }));
    if (url.startsWith("/data/channel-stats"))
      return Promise.resolve(list([stat(30, 0, 11800), stat(30, 1, previousReach), stat(7, 0, 900)]));
    if (url.startsWith("/home/weekly-engagement")) return Promise.resolve(ok(engagement));
    if (url.startsWith("/data/own-posts"))
      return Promise.resolve(list([post(1, "3 months free promo", 9, 2), post(2, "Old favourite", 99, 40)]));
    if (url.startsWith("/data/post-comments"))
      return Promise.resolve(list([{ id: 1, source_id: "c1", post_source_id: "p1",
        text: "Prices please!", window_date: daysAgo(1) }]));
    if (url.startsWith("/data/google-reviews"))
      return Promise.resolve(list([{ id: 1, source_id: "r1", star_rating: 2, comment: "Gate was locked.",
        reviewer: "Priya R.", window_date: daysAgo(3) }]));
    return Promise.reject(new Error(`unexpected ${url}`));
  }));
}

test("leads with the last 30 days' numbers, top post, comments and reviews", async () => {
  stubHomeFetch({ top_post: null, insights: { summary: "Storage demand is up.", themes: ["pricing"],
    sentiment: "positive", recurring_feedback: ["show prices upfront"] } });
  render(<HomeView onNavigate={() => {}} />);
  expect(await screen.findByText("11.8K")).toBeInTheDocument();
  for (const label of ["Reach", "New followers", "Engagements", "Posts"])
    expect(screen.getByText(label)).toBeInTheDocument();
  expect(screen.queryByText("Likes")).toBeNull();
  expect(screen.getByText("+3,933 (up 50%)")).toBeInTheDocument();
  expect(screen.getByTitle("11,800")).toBeInTheDocument();            // shortened, so exact on hover
  expect(screen.getAllByText("Weekly, last 8 weeks").length).toBeGreaterThan(0);
  expect(await screen.findByText("3 months free promo")).toBeInTheDocument();
  expect(screen.queryByText("Old favourite")).toBeNull();           // older than 30 days
  expect(await screen.findByText("Prices please!")).toBeInTheDocument();
  expect(screen.getByText("Needs reply")).toBeInTheDocument();
  expect(await screen.findByText("Low rating")).toBeInTheDocument();
  expect(screen.getByText(/^Updated \d/)).toBeInTheDocument();
  expect(await screen.findByText("Storage demand is up.")).toBeInTheDocument();
  expect(screen.getByText("pricing")).toBeInTheDocument();
});

test("says so when there is nothing to summarise", async () => {
  stubHomeFetch({ has_data: false, top_post: null,
    insights: { summary: "No comments this week.", themes: [], sentiment: "", recurring_feedback: [] } });
  render(<HomeView onNavigate={() => {}} />);
  expect(await screen.findByText(/No data yet/)).toBeInTheDocument();
});

test("lists what needs attention", async () => {
  stubHomeFetch({ has_data: false, top_post: null,
    insights: { summary: "", themes: [], sentiment: "", recurring_feedback: [] } }, 20000);
  render(<HomeView onNavigate={() => {}} />);
  const strip = await screen.findByRole("region", { name: "Needs attention" });
  expect(await within(strip).findByText(/Reach \u22128,200 \(down 41%\), from 20,000/)).toBeInTheDocument();
  expect(within(strip).getByText(/2-star review on/)).toBeInTheDocument();
  expect(within(strip).getByText(/Rates question from .*: replied\?/)).toBeInTheDocument();
  expect(within(strip).queryByText(/No new Google review/)).toBeNull();   // one came in this month
});
