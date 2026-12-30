import { render, screen, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import userEvent from "@testing-library/user-event";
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

const nothingSaved = { content: null, created_at: null };
const made = { content: { headline: "Storage demand is up.", points: ["Reach went up."],
  next_step: "Answer the price question." }, created_at: daysAgo(0) };

function stubHomeFetch(saved: unknown = nothingSaved, previousReach = 7867,
  totals: unknown = { average_rating: null, total_count: null }) {
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
    if (url.startsWith("/summaries/home")) return Promise.resolve(ok(init?.method === "POST" ? made : saved));
    if (url.startsWith("/data/review-totals")) return Promise.resolve(ok(totals));
    if (url.startsWith("/data/last-updated")) return Promise.resolve(ok({ updated_at: daysAgo(0) }));
    if (url.startsWith("/data/channel-stats"))
      return Promise.resolve(list([stat(30, 0, 11800), stat(30, 1, previousReach), stat(7, 0, 900)]));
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
  stubHomeFetch();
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
});

const posted = () => vi.mocked(fetch).mock.calls.filter(([, init]) => init?.method === "POST");

test("asks for an AI summary only when the button is pressed", async () => {
  stubHomeFetch();
  render(<HomeView onNavigate={() => {}} />);
  expect(await screen.findByText("Not summarised yet.")).toBeInTheDocument();
  expect(await screen.findByText("Prices please!")).toBeInTheDocument();
  expect(posted()).toHaveLength(0);                                  // opening the page costs nothing

  await userEvent.click(screen.getByRole("button", { name: "Summarise" }));
  expect(await screen.findByText("Storage demand is up.")).toBeInTheDocument();
  expect(screen.getByText("Next: Answer the price question.")).toBeInTheDocument();
  expect(screen.getByText(/^Summarised \d/)).toBeInTheDocument();
  expect(posted().map(([url]) => url)).toEqual(["/summaries/home"]);
});

test("shows the saved summary and Google's own rating", async () => {
  stubHomeFetch(made, 7867, { average_rating: 4.7, total_count: 83 });
  render(<HomeView onNavigate={() => {}} />);
  expect(await screen.findByText("Storage demand is up.")).toBeInTheDocument();
  expect(await screen.findByText("\u2605 4.7 from 83 reviews")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Summarise again" })).toBeInTheDocument();
  expect(posted()).toHaveLength(0);
});

test("lists what needs attention", async () => {
  stubHomeFetch(nothingSaved, 20000);
  render(<HomeView onNavigate={() => {}} />);
  const strip = await screen.findByRole("region", { name: "Needs attention" });
  expect(await within(strip).findByText(/Reach \u22128,200 \(down 41%\), from 20,000/)).toBeInTheDocument();
  expect(within(strip).getByText(/2-star review on/)).toBeInTheDocument();
  expect(within(strip).getByText(/Rates question from .*: replied\?/)).toBeInTheDocument();
  expect(within(strip).queryByText(/No new Google review/)).toBeNull();   // one came in this month
});
