import { render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { SuggestedPosts } from "../components/SuggestedPosts";
import { useCachedApi } from "../hooks/useApi";
import { cacheGet, cacheSet } from "../lib/cache";
import { ModesProvider } from "./ModesProvider";

beforeEach(() => localStorage.clear());
afterEach(() => vi.restoreAllMocks());

const modes = { sources: {}, ai: { llm: "live" } };
const stubModes = () => vi.stubGlobal("fetch", vi.fn(async () =>
  ({ ok: true, status: 200, statusText: "OK", json: async () => modes })));

function Probe({ fn }: { fn: () => Promise<{ text: string; has_data?: boolean }> }) {
  const q = useCachedApi("probe", fn);
  return <div>{q.data?.text ?? "loading"}</div>;
}

const show = (fn: Parameters<typeof Probe>[0]["fn"]) =>
  render(<ModesProvider><Probe fn={fn} /></ModesProvider>);

test("a result saved under other settings is dropped, not shown", async () => {
  stubModes();
  cacheSet("probe", { text: "old sample text" });
  show(async () => ({ text: "fresh" }));
  expect(await screen.findByText("fresh")).toBeInTheDocument();
  expect(screen.queryByText("old sample text")).not.toBeInTheDocument();
});

test("a result saved under the same settings is reused", async () => {
  stubModes();
  localStorage.setItem("athena:cache-settings", JSON.stringify(modes));
  cacheSet("probe", { text: "saved" });
  const fn = vi.fn(async () => ({ text: "fresh" }));
  show(fn);
  expect(await screen.findByText("saved")).toBeInTheDocument();
  expect(fn).not.toHaveBeenCalled();
});

test("a no-data result is not saved", async () => {
  stubModes();
  show(async () => ({ text: "nothing yet", has_data: false }));
  expect(await screen.findByText("nothing yet")).toBeInTheDocument();
  expect(cacheGet("probe")).toBeUndefined();
});

test("suggestions with nothing to show say so", () => {
  render(<SuggestedPosts title="Ideas" sub="" titles={[]} subLabel="" onGenerate={() => {}} />);
  expect(screen.getByText(/No data yet/)).toBeInTheDocument();
});
