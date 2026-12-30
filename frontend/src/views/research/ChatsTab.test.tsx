import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { ChatsTab } from "./ChatsTab";

afterEach(() => vi.restoreAllMocks());

// Made-up chats.
const list = {
  status: "live", message: "", total: 31,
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

function serve(answer: (url: string) => unknown) {
  const fetch = vi.fn((url: string) => Promise.resolve(new Response(JSON.stringify(answer(url)))));
  vi.stubGlobal("fetch", fetch);
  return fetch;
}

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
  expect(fetch.mock.calls.at(-1)?.[0]).toBe("/chats/c1");

  // On a narrow screen this is the way back to the list.
  await userEvent.click(screen.getByRole("button", { name: "Back to chats" }));
  expect(screen.getByText("Choose a chat to read it.")).toBeInTheDocument();
});

test("older chats are a page further on", async () => {
  const fetch = serve(() => list);
  render(<ChatsTab />);
  await screen.findByText("Ada");
  expect(screen.getByRole("button", { name: "Newer" })).toBeDisabled();
  await userEvent.click(screen.getByRole("button", { name: "Older" }));
  expect(fetch.mock.calls.at(-1)?.[0]).toBe("/chats?offset=30");
});

test("says so when chats are not connected or cannot be read", async () => {
  serve(() => ({ status: "off", message: "", items: [], total: 0 }));
  const first = render(<ChatsTab />);
  expect(await screen.findByText("Customer chats are not connected")).toBeInTheDocument();
  first.unmount();

  serve(() => ({ status: "error", message: "The Sales chats could not be read.", items: [], total: 0 }));
  render(<ChatsTab />);
  expect(await screen.findByText("The Sales chats could not be read.")).toBeInTheDocument();
});
