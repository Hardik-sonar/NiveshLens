import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import App from "../app/App";

const HEALTH = {
  status: "ok",
  service: "NiveshLens API",
  version: "0.1.0",
  environment: "local",
  timestamp: "2026-10-21T10:00:00Z",
};

function mockFetchOk() {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => HEALTH }),
  );
}

describe("LandingPage", () => {
  it("shows the product name, disclaimer and unavailable modules", async () => {
    mockFetchOk();
    render(<App />);
    expect(screen.getByRole("heading", { level: 1, name: "NiveshLens" })).toBeInTheDocument();
    expect(screen.getByText(/not investment advice/i)).toBeInTheDocument();
    expect(screen.getAllByText("Not yet available")).toHaveLength(4);
    await screen.findByText("API connected");
  });

  it("shows connected state with version when the API responds", async () => {
    mockFetchOk();
    render(<App />);
    expect(await screen.findByText("API connected")).toBeInTheDocument();
    expect(screen.getByText("Version 0.1.0")).toBeInTheDocument();
  });

  it("shows an unreachable state when the API request fails", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("network down")));
    render(<App />);
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent(/API unreachable/));
  });

  it("shows an unreachable state when the API returns an error status", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: false, status: 503, json: async () => ({}) }));
    render(<App />);
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent(/API unreachable/));
  });

  it("switches the interface to Hindi", async () => {
    mockFetchOk();
    const user = userEvent.setup();
    render(<App />);
    await user.click(screen.getByRole("button", { name: "हिन्दी" }));
    expect(screen.getByText("नियोजित मॉड्यूल")).toBeInTheDocument();
    expect(screen.getAllByText("अभी उपलब्ध नहीं")).toHaveLength(4);
    await screen.findByText("API जुड़ा हुआ है");
  });
});
