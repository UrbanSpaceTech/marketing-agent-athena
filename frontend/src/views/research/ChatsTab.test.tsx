import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { ChatsTab } from "./ChatsTab";

afterEach(() => vi.restoreAllMocks());

// Made-up chats.
const list = {
  status: "live", message: "", total: 31, partial: false,
  items: [
    { id: "c1", name: "Ada", last_at: "2026-12-01T01:00:00Z", last_from: "team", last_text: "We open at 9." },
    { id: "c2", name: "Customer ··4567", last_at: "2026-11-30T01:00:00Z", last_from: "customer", last_text: "Any small units?" },
  ],
};
const thread = {
  items: [
    { sender: "customer", name: "", text: "What are your hours?", at: "2026-12-01T00:58:00Z" },
    { sender: "bot", name: "", text: "Choose an option", at: "2026-12-01T00:59:00Z" },
    { sender: "team", name: "Ben", text: "We open at 9.", at: "2026-12-01T01:00:00Z" },
  ],
};
const nothingYet = { content: null, created_at: null };
const insights = {
  created_at: "2026-12-01T02:00:00Z",
  content: {
    headline: "Most people want a price.",
    questions: [{ text: "How much is a small unit?", chats: 12 }],
    looking_for: [{ text: "Air conditioning", chats: 1 }],
    days: 30, chats: 40, channels: { WhatsApp: 38, Instagram: 2 }, left_out: ["Facebook"],
  },
};

function serve(answer: (url: string) => unknown, summary: unknown = nothingYet) {
  const fetch = vi.fn((url: string, _init?: RequestInit) => Promise.resolve(
    new Response(JSON.stringify(url.startsWith("/summaries/") ? summary : answer(url)))));
  vi.stubGlobal("fetch", fetch);
  return fetch;
}
const asked = (fetch: ReturnType<typeof serve>) => fetch.mock.calls.map(([url]) => url);

test("lists chats and opens one", async () => {
  const fetch = serve((url) => (url.startsWith("/chats/") ? thread : list));
  render(<ChatsTab />);

  expect(await screen.findByText("Ada")).toBeInTheDocument();
  expect(screen.getByText("You: We open at 9.")).toBeInTheDocument();
  expect(screen.getByText("Any small units?")).toBeInTheDocument();
  expect(screen.getByText("Choose a chat to read it.")).toBeInTheDocument();

  await userEvent.click(screen.getByRole("button", { name: /Ada/ }));
  expect(await screen.findByText("What are your hours?")).toBeInTheDocument();
  expect(screen.getByText("Choose an option")).toBeInTheDocument();
  expect(screen.getByText(/^Ben ·/)).toBeInTheDocument();
  expect(asked(fetch).at(-1)).toBe("/chats/c1?channel=whatsapp");

  // On a narrow screen this is the way back to the list.
  await userEvent.click(screen.getByRole("button", { name: "Back to chats" }));
  expect(screen.getByText("Choose a chat to read it.")).toBeInTheDocument();
});

test("switches between WhatsApp, Instagram and Facebook", async () => {
  const fetch = serve((url) => ({ ...list, partial: url.includes("instagram") }));
  render(<ChatsTab />);
  await screen.findByText("Ada");
  expect(screen.queryByText(/older ones are missing/)).toBeNull();

  await userEvent.click(screen.getByRole("button", { name: "Instagram" }));
  expect(await screen.findByText("Instagram messages")).toBeInTheDocument();
  expect(await screen.findByText(/older ones are missing/)).toBeInTheDocument();
  expect(asked(fetch).at(-1)).toBe("/chats?channel=instagram&offset=0&days=30");
});

test("older chats are a page further on", async () => {
  const fetch = serve(() => list);
  render(<ChatsTab />);
  await screen.findByText("Ada");
  expect(screen.getByRole("button", { name: "Newer" })).toBeDisabled();
  await userEvent.click(screen.getByRole("button", { name: "Older" }));
  expect(asked(fetch).at(-1)).toBe("/chats?channel=whatsapp&offset=30&days=30");
});

test("shows what customers ask and want, without asking the AI", async () => {
  const fetch = serve(() => list, insights);
  render(<ChatsTab />);

  expect(await screen.findByText("Most people want a price.")).toBeInTheDocument();
  expect(screen.getByText("How much is a small unit?").parentElement).toHaveTextContent("12 chats");
  expect(screen.getByText("Air conditioning").parentElement).toHaveTextContent("1 chat");
  expect(screen.getByText(
    "From 40 chats in the last 30 days: WhatsApp 38, Instagram 2. Facebook could not be read.",
  )).toBeInTheDocument();
  expect(fetch.mock.calls.every(([, init]) => init?.method !== "POST")).toBe(true);
});

test("Summarise asks for a new one", async () => {
  const fetch = serve(() => list);
  render(<ChatsTab />);
  const button = await screen.findByRole("button", { name: "Summarise" });
  await screen.findByText("Not summarised yet.");
  await userEvent.click(button);
  expect(fetch.mock.calls.filter(([, init]) => init?.method === "POST").map(([url]) => url))
    .toEqual(["/summaries/chats?days=30"]);
});

test("says so when a source is not connected or cannot be read", async () => {
  serve((url) => (url.includes("instagram")
    ? { status: "error", message: "Instagram messages could not be read from Zoho Social.", items: [], total: 0 }
    : { status: "off", message: "", items: [], total: 0 }));
  render(<ChatsTab />);
  expect(await screen.findByText("WhatsApp chats are not connected")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Instagram" }));
  expect(await screen.findByText("Instagram messages could not be read from Zoho Social.")).toBeInTheDocument();
});

test("the period picker changes the list and the summary", async () => {
  const fetch = serve(() => list, insights);
  render(<ChatsTab />);
  await screen.findByText("Most people want a price.");
  expect(screen.queryByText(/to use the period you have picked/)).toBeNull();

  await userEvent.click(screen.getByRole("button", { name: "3 months" }));
  expect(asked(fetch).at(-1)).toBe("/chats?channel=whatsapp&offset=0&days=90");
  // The saved summary is still of the last 30 days, and says so.
  expect(screen.getByText(/to use the period you have picked/)).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Summarise again" }));
  expect(fetch.mock.calls.filter(([, init]) => init?.method === "POST").map(([url]) => url))
    .toEqual(["/summaries/chats?days=90"]);
});

test("own dates are used once Apply is pressed", async () => {
  const fetch = serve(() => list);
  render(<ChatsTab />);
  await screen.findByText("Ada");
  const before = fetch.mock.calls.length;

  fireEvent.change(screen.getByLabelText("From"), { target: { value: "2026-10-01" } });
  fireEvent.change(screen.getByLabelText("To"), { target: { value: "2026-10-31" } });
  expect(fetch.mock.calls.length).toBe(before);
  await userEvent.click(screen.getByRole("button", { name: "Apply" }));
  expect(asked(fetch).at(-1)).toBe("/chats?channel=whatsapp&offset=0&start=2026-10-01&end=2026-10-31");
  expect(screen.getByRole("button", { name: "30 days" })).toHaveAttribute("aria-pressed", "false");
});
