import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { SocialView } from "./SocialView";

afterEach(() => vi.restoreAllMocks());

const ok = (body: unknown) => ({ ok: true, status: 200, statusText: "OK", json: async () => body });
const list = (items: unknown[]) => ok({ items, count: items.length });
const daysAgo = (n: number) => new Date(Date.now() - n * 86_400_000).toISOString();
const post = (id: number, platform: string, content: string, views: number, likes: number, age: number) => ({
  id, source_id: `p${id}`, platform, title: "", content, views, likes, interactions: 1,
  image_b64: "", permalink: `https://example.com/p${id}`, is_video: false, window_date: daysAgo(age),
});

const stat = (network: string, days: number, followers: number, reach: number | null) =>
  ({ network, days, ago: 0, followers, new_followers: 1, reach, engagements: 1 });

function stub(reach: unknown[] = []) {
  vi.stubGlobal("fetch", vi.fn((url: string) => {
    if (url.startsWith("/data/daily-reach")) return Promise.resolve(list(reach));
    if (url.startsWith("/data/last-updated")) return Promise.resolve(ok({ updated_at: daysAgo(0) }));
    if (url.startsWith("/data/channel-stats"))
      return Promise.resolve(list([
        stat("facebook", 30, 400, 269), stat("facebook", 7, 400, 61), stat("instagram", 30, 650, 149),
        stat("linkedin", 30, 35, 19), stat("linkedin_profile", 30, 3, null),
      ]));
    if (url.startsWith("/research/social-reviews"))
      return Promise.resolve(ok({ views: 0, titles: [], prefill_prompt: "",
        insights: { comment_topics: ["access"], review_summary: "Mostly positive." } }));
    if (url.startsWith("/data/own-posts"))
      return Promise.resolve(list([
        post(1, "facebook", "FB quiet", 0, 5, 2), post(2, "facebook", "FB loved", 0, 50, 3),
        post(3, "instagram", "IG post", 500, 30, 4), post(4, "instagram", "IG from spring", 90, 7, 120),
      ]));
    if (url.startsWith("/data/post-comments"))
      return Promise.resolve(list([{ id: 1, source_id: "c1", post_source_id: "p1",
        text: "Prices please!", window_date: daysAgo(2) }]));
    if (url.startsWith("/data/google-reviews"))
      return Promise.resolve(list([
        { id: 1, source_id: "r1", star_rating: 5, comment: "Great!", reviewer: "Priya R.", window_date: daysAgo(9) },
        { id: 2, source_id: "r2", star_rating: 4, comment: "Good.", reviewer: "Tan JW", window_date: daysAgo(9) },
        { id: 3, source_id: "r3", star_rating: 5, comment: "Clean.", reviewer: "Lim K.", window_date: daysAgo(20) },
        { id: 4, source_id: "r4", star_rating: 4, comment: "Old one.", reviewer: "Ng S.", window_date: daysAgo(90) },
      ]));
    return Promise.reject(new Error(`unexpected ${url}`));
  }));
}

const before = (a: string, b: string) =>
  screen.getByText(a).compareDocumentPosition(screen.getByText(b)) & Node.DOCUMENT_POSITION_FOLLOWING;

test("totals each platform and lists posts, comments and reviews, without calling Claude", async () => {
  stub();
  render(<SocialView />);
  expect(await screen.findByText("FB quiet")).toBeInTheDocument();
  // Facebook has never reported a view here, so its card has no Views at all.
  const facebook = screen.getByRole("region", { name: "Facebook" });
  expect(within(facebook).queryByText(/views/i)).toBeNull();
  expect(within(screen.getByRole("region", { name: "Instagram" })).getByText("Views")).toBeInTheDocument();
  expect(within(facebook).getByText("55")).toBeInTheDocument();     // likes
  expect(await within(facebook).findByText("269")).toBeInTheDocument();   // reach, last 30 days
  expect(within(facebook).getByText("400 followers")).toBeInTheDocument();
  expect(within(screen.getByRole("region", { name: "LinkedIn" })).getByText("38 followers (35 page, 3 personal)"))
    .toBeInTheDocument();
  expect(screen.queryByText("IG from spring")).toBeNull();          // older than 30 days
  expect(await screen.findByText("Prices please!")).toBeInTheDocument();
  expect(screen.getByText("Needs reply")).toBeInTheDocument();
  expect(await screen.findByText("★ 4.5 from the latest 4 reviews")).toBeInTheDocument();
  expect(screen.queryByText("Old one.")).toBeNull();                // only three until asked
  await userEvent.click(screen.getByRole("button", { name: "View all (4)" }));
  expect(screen.getByText("Old one.")).toBeInTheDocument();
  // The AI themes card is off, so opening the page must not call Claude.
  expect(screen.queryByText("What people are saying")).toBeNull();
  expect(vi.mocked(fetch).mock.calls.some(([url]) => String(url).startsWith("/research/"))).toBe(false);
});

test("period, platform and sort change the post list", async () => {
  stub();
  render(<SocialView />);
  await screen.findByText("FB quiet");

  await userEvent.click(screen.getByRole("button", { name: "All posts" }));
  expect(screen.getByText("IG from spring")).toBeInTheDocument();

  expect(before("FB quiet", "FB loved")).toBeTruthy();              // newest first
  await userEvent.selectOptions(screen.getByRole("combobox", { name: "Sort posts" }), "likes");
  expect(before("FB loved", "FB quiet")).toBeTruthy();

  await userEvent.click(screen.getByRole("button", { name: "Instagram" }));
  expect(screen.queryByText("FB loved")).toBeNull();
  expect(screen.getByText("IG post")).toBeInTheDocument();
});

test("shows one row for a post that went to several platforms, sharing its picture", async () => {
  const copy = (id: number, platform: string, has_image: boolean) =>
    ({ ...post(id, platform, "Same everywhere", id * 10, id, 2), has_image });
  stub();
  const others = vi.mocked(fetch).getMockImplementation()!;
  vi.mocked(fetch).mockImplementation((url, init) => String(url).startsWith("/data/own-posts")
    ? Promise.resolve(list([copy(1, "linkedin", false), copy(2, "facebook", true), copy(3, "instagram", false)]) as Response)
    : others(url, init));
  render(<SocialView />);
  const row = await screen.findByRole("row", { name: /Same everywhere/ });
  expect(screen.getAllByRole("row")).toHaveLength(2);                 // heading and one post
  expect(within(row).getAllByRole("link", { name: /^Open on/ }).map((a) => a.getAttribute("aria-label")))
    .toEqual(["Open on Instagram", "Open on Facebook", "Open on LinkedIn"]);
  expect(row.querySelector("img")?.getAttribute("src")).toContain("/data/own-posts/2/image");
});

test("shows all posts as a bar a month, starting at the first Instagram post", async () => {
  stub();
  const others = vi.mocked(fetch).getMockImplementation()!;
  vi.mocked(fetch).mockImplementation((url, init) => String(url).startsWith("/data/own-posts")
    ? Promise.resolve(list([post(1, "linkedin", "Very old", 0, 0, 2000), post(2, "instagram", "Recent", 40, 1, 2),
      post(3, "instagram", "Also recent", 2, 1, 2), post(4, "instagram", "Earlier", 90, 1, 70)]) as Response)
    : others(url, init));
  render(<SocialView />);
  await userEvent.click(screen.getByRole("button", { name: "All posts" }));
  const bars = await screen.findAllByRole("listitem", { name: /views, \d+ posts?$/ });
  expect(bars.length).toBeLessThanOrEqual(4);                        // three months or so, not six years
  expect(bars[0]).toHaveAccessibleName(/: 90 views, 1 post$/);
  expect(screen.getByText("Instagram views by month")).toBeInTheDocument();
});

test("charts daily reach, with a tab only for platforms that have it", async () => {
  const day = (network: string, age: number, reach: number) => ({ network, day: daysAgo(age).slice(0, 10), reach });
  stub([day("instagram", 3, 12), day("instagram", 9, 4), day("facebook", 5, 215)]);
  render(<SocialView />);
  const tabs = await screen.findByRole("group", { name: "Reach platform" });
  expect(within(tabs).getAllByRole("button").map((b) => b.textContent)).toEqual(["Instagram", "Facebook"]);
  expect(screen.getByRole("group", { name: /Instagram daily reach.*Highest: 12 on/ })).toBeInTheDocument();
  await userEvent.click(within(tabs).getByRole("button", { name: "Facebook" }));
  expect(screen.getByRole("group", { name: /Facebook daily reach.*Highest: 215 on/ })).toBeInTheDocument();
});

test("marks posting days on the reach chart and labels every day of a week", async () => {
  const day = (age: number, reach: number) => ({ network: "instagram", day: daysAgo(age).slice(0, 10), reach });
  stub([day(4, 12), day(3, 7)]);
  render(<SocialView />);
  const chart = await screen.findByRole("group", { name: /Instagram daily reach/ });
  const marked = await within(chart).findByRole("link", { name: /IG post/ });
  expect(marked).toHaveAttribute("href", "https://example.com/p3");
  expect(within(chart).queryByRole("link", { name: /FB quiet/ })).toBeNull();   // the tab's own posts only
  expect(chart.querySelectorAll(".chart-x span")).toHaveLength(4);
  await userEvent.click(screen.getByRole("button", { name: "Last 7 days" }));
  expect(screen.getByRole("group", { name: /Instagram daily reach/ }).querySelectorAll(".chart-x span"))
    .toHaveLength(8);
});

test("leaves the reach chart out when there are no daily figures", async () => {
  stub();
  render(<SocialView />);
  await screen.findByText("FB quiet", { selector: ".post-caption" });
  expect(screen.queryByText("Daily reach")).toBeNull();
});

test("marks each post day on the chart and opens a post from anywhere on its row", async () => {
  stub();
  const open = vi.spyOn(window, "open").mockImplementation(() => null);
  render(<SocialView />);
  await screen.findByText("FB quiet");
  expect(screen.getByRole("link", { name: /IG post, 500 Instagram views/ }))
    .toHaveAttribute("href", "https://example.com/p3");
  expect(screen.getAllByRole("link", { name: /(Instagram views|Not on Instagram)$/ })).toHaveLength(3);
  await userEvent.hover(screen.getByRole("link", { name: /IG post, 500 Instagram views/ }));
  expect(screen.getByText("500 Instagram views")).toBeInTheDocument();   // the tooltip
  await userEvent.unhover(screen.getByRole("link", { name: /IG post, 500 Instagram views/ }));
  const row = screen.getByRole("row", { name: /IG post/ });
  await userEvent.click(within(row).getByText("500"));
  expect(open).toHaveBeenCalledWith("https://example.com/p3", "_blank", "noopener,noreferrer");
});
