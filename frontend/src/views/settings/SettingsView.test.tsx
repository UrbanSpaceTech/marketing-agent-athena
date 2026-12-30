import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { ToastProvider } from "../../providers/ToastProvider";
import { SettingsView } from "./SettingsView";

afterEach(() => vi.restoreAllMocks());
const ok = (body: unknown) => ({ ok: true, status: 200, statusText: "OK", json: async () => body });

function stubFetch() {
  const calls: Array<{ url: string; init?: RequestInit }> = [];
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
    calls.push({ url, init });
    if (url.startsWith("/config/competitors") && init?.method === "POST")
      return Promise.resolve(ok({ id: 9, platform: "facebook", name: "NewCo", external_id: "",
        enabled: true, created_at: "", updated_at: "" }));
    if (url.startsWith("/config/competitors"))
      return Promise.resolve(ok({ items: [{ id: 1, platform: "facebook", name: "BigBox",
        external_id: "bb1", enabled: true, created_at: "", updated_at: "" }], count: 1 }));
    if (url.startsWith("/config/keywords"))
      return Promise.resolve(ok({ items: [{ id: 1, keyword: "self storage", enabled: true,
        created_at: "" }], count: 1 }));
    if (url.startsWith("/config/agents/") && init?.method === "PATCH")
      return Promise.resolve(ok({ id: 1, key: "home_summary", name: "Research Agent",
        system_prompt: "New prompt.", skill_keys: [], updated_at: "" }));
    if (url.startsWith("/config/agents"))
      return Promise.resolve(ok({ items: [{ id: 1, key: "home_summary", name: "Research Agent",
        system_prompt: "You are a researcher.", skill_keys: ["brand-identity"], updated_at: "" }], count: 1 }));
    if (url.startsWith("/config/skills/") && init?.method === "DELETE")
      return Promise.resolve(ok({ deleted: "brand-identity", detached_from: ["home_summary"] }));
    if (url.startsWith("/config/skills"))
      return Promise.resolve(ok({ items: [{ id: 1, key: "brand-identity", name: "Brand Voice",
        content: "Warm, direct.", updated_at: "" }], count: 1 }));
    if (url === "/ingest/google_reviews" && init?.method === "POST")
      return Promise.resolve(ok({ source: "google_reviews", inserted: 0, updated: 0,
        total: 0, failed: [], skipped: true }));
    if (url.startsWith("/ingest/") && init?.method === "POST")
      return Promise.resolve(ok({ source: url.split("/").pop(), inserted: 3, updated: 1,
        total: 4, failed: [], skipped: false }));
    return Promise.reject(new Error(`unexpected ${url}`));
  }));
  return calls;
}

test("renders the config sections with data", async () => {
  stubFetch();
  render(<ToastProvider><SettingsView /></ToastProvider>);
  expect(await screen.findByText("BigBox")).toBeInTheDocument();
  expect(await screen.findByText("Research Agent")).toBeInTheDocument();
  expect(await screen.findByText("Brand Voice")).toBeInTheDocument();
});

test("adds a competitor", async () => {
  const calls = stubFetch();
  render(<ToastProvider><SettingsView /></ToastProvider>);
  const section = (await screen.findByText("Competitors")).closest(".card")!;
  await userEvent.type(within(section as HTMLElement).getByPlaceholderText(/name/i), "NewCo");
  await userEvent.click(within(section as HTMLElement).getByRole("button", { name: /add/i }));
  const post = calls.find((c) => c.url === "/config/competitors" && c.init?.method === "POST");
  expect(post).toBeDefined();
  expect(JSON.parse(post!.init!.body as string).name).toBe("NewCo");
});

test("edits an agent and saves prompt + skills", async () => {
  const calls = stubFetch();
  render(<ToastProvider><SettingsView /></ToastProvider>);
  const section = (await screen.findByText("Research Agent")).closest(".card") as HTMLElement;
  await userEvent.click(within(section).getByRole("button", { name: /edit/i }));
  const ta = within(section).getByLabelText("Agent system prompt");
  await userEvent.clear(ta);
  await userEvent.type(ta, "New prompt.");
  await userEvent.click(within(section).getByRole("button", { name: "Brand Voice" })); // starts attached — toggles OFF
  await userEvent.click(within(section).getByRole("button", { name: /^save$/i }));
  const patch = calls.find((c) => c.url === "/config/agents/home_summary" && c.init?.method === "PATCH");
  expect(patch).toBeDefined();
  const body = JSON.parse(patch!.init!.body as string);
  expect(body.system_prompt).toBe("New prompt.");
  expect(body.skill_keys).toEqual([]);
  await waitFor(() => expect(screen.queryByText(/System prompt — Research Agent/)).toBeNull());
});

test("triggers ingestion for a source from the Data Sources section", async () => {
  const calls = stubFetch();
  render(<ToastProvider><SettingsView /></ToastProvider>);
  const section = (await screen.findByText("Data Sources")).closest(".card") as HTMLElement;
  const row = within(section).getByText("competitor").closest(".sdraft-row") as HTMLElement;
  await userEvent.click(within(row).getByRole("button", { name: /ingest/i }));
  await waitFor(() => expect(calls.find((c) =>
    c.url === "/ingest/competitor" && c.init?.method === "POST")).toBeDefined());
});

test("shows skipped notice for a skip-reported source instead of counts", async () => {
  // The backend reports skipped only in the degenerate single-DB live config
  // (no fixture DB); with one configured, fixture-pinned sources route there instead.
  stubFetch();
  render(<ToastProvider><SettingsView /></ToastProvider>);
  const section = (await screen.findByText("Data Sources")).closest(".card") as HTMLElement;
  const row = within(section).getByText("google_reviews").closest(".sdraft-row") as HTMLElement;
  await userEvent.click(within(row).getByRole("button", { name: /ingest/i }));
  expect(await within(row).findByText(/skipped \(not in use with current settings\)/)).toBeInTheDocument();
  expect(screen.queryByText(/Failed/)).toBeNull(); // a skip is not an error
});

test("run-all continues past a skipped source", async () => {
  const calls = stubFetch();
  render(<ToastProvider><SettingsView /></ToastProvider>);
  const section = (await screen.findByText("Data Sources")).closest(".card") as HTMLElement;
  await userEvent.click(within(section).getByRole("button", { name: /ingest all/i }));
  // google_reviews (2nd of 4) is skipped; the loop must still reach the last source.
  await waitFor(() => expect(calls.find((c) =>
    c.url === "/ingest/competitor_reviews" && c.init?.method === "POST")).toBeDefined());
  expect(calls.filter((c) => c.url.startsWith("/ingest/")).length).toBe(4);
});

test("skill delete surfaces detached agents in one toast", async () => {
  stubFetch();
  render(<ToastProvider><SettingsView /></ToastProvider>);
  const section = (await screen.findByText("Brand Voice")).closest(".card") as HTMLElement;
  await userEvent.click(within(section).getByRole("button", { name: /delete/i }));
  expect(await screen.findByText(/Skill deleted — detached from: home_summary/)).toBeInTheDocument();
});

test("lists only what a screen uses", async () => {
  vi.stubGlobal("fetch", vi.fn((url: string) => {
    const list = (items: unknown[]) => Promise.resolve(ok({ items, count: items.length }));
    if (url.startsWith("/config/agents"))
      return list([
        { id: 1, key: "home_summary", name: "Home summary", system_prompt: "", skill_keys: ["brand-identity"], updated_at: "" },
        { id: 2, key: "caption_writer", name: "Caption writer", system_prompt: "", skill_keys: ["tone-of-voice"], updated_at: "" },
      ]);
    if (url.startsWith("/config/skills"))
      return list([
        { id: 1, key: "brand-identity", name: "Brand identity", content: "a", updated_at: "" },
        { id: 2, key: "tone-of-voice", name: "Tone of voice", content: "b", updated_at: "" },
        { id: 3, key: "my-own", name: "My own skill", content: "c", updated_at: "" },
      ]);
    if (url.startsWith("/config/competitors")) return list([]);
    return Promise.reject(new Error(`unexpected ${url}`));
  }));
  render(<ToastProvider><SettingsView /></ToastProvider>);
  expect(await screen.findByText("Home summary")).toBeInTheDocument();
  expect(await screen.findByText("My own skill")).toBeInTheDocument();
  expect(screen.queryByText("Caption writer")).toBeNull();
  expect(screen.queryByText("Tone of voice")).toBeNull();
  expect(screen.queryByText("Tracked Keywords")).toBeNull();
  for (const source of ["zoho", "google_ads"]) expect(screen.queryByText(source)).toBeNull();
});

test("a Google listing needs its Place ID", async () => {
  const calls = stubFetch();
  render(<ToastProvider><SettingsView /></ToastProvider>);
  const section = (await screen.findByText("Competitors")).closest(".card") as HTMLElement;
  await userEvent.type(await within(section).findByPlaceholderText("Name"), "NewCo");
  await userEvent.selectOptions(within(section).getByLabelText("Competitor platform"), "google");
  const add = within(section).getByRole("button", { name: /add/i });
  expect(add).toBeDisabled();
  await userEvent.type(within(section).getByPlaceholderText("Google Place ID"), "place123");
  await userEvent.click(add);
  const post = calls.find((c) => c.url === "/config/competitors" && c.init?.method === "POST");
  expect(JSON.parse(post!.init!.body as string))
    .toEqual({ platform: "google", name: "NewCo", external_id: "place123" });
});
