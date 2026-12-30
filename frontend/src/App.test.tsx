import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { App } from "./App";

afterEach(() => vi.restoreAllMocks());

const hang = () => vi.stubGlobal("fetch", vi.fn(() => new Promise(() => {}))); // pages stay loading

test("shows the three main tabs plus Settings, and no Generate", async () => {
  hang();
  render(<App />);
  expect(screen.getByText("Marketing Agent")).toBeInTheDocument();
  for (const name of ["Home", "Social Media", "Research", "Settings"])
    expect(screen.getByRole("button", { name })).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /generate/i })).toBeNull();
  expect(screen.getByRole("heading", { name: "Home" })).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Settings" }));
  expect(await screen.findByText(/Tracked competitors, data sources/)).toBeInTheDocument();
});

test("a browser that last had Generate open lands on Home", () => {
  hang();
  localStorage.setItem("athena_view", "generate");
  render(<App />);
  expect(screen.getByRole("heading", { name: "Home" })).toBeInTheDocument();
});
