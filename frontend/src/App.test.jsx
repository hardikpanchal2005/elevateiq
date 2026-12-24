import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import axios from "axios";
import App from "./App.jsx";

vi.mock("axios", () => ({
  default: {
    get: vi.fn(),
  },
}));

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

describe("home page", () => {
  it("shows the app name and online backend status", async () => {
    axios.get.mockResolvedValueOnce({ data: { status: "ok" } });

    render(<App />);

    expect(
      within(screen.getByRole("banner")).getByText("ElevateIQ", { exact: true }),
    ).toBeInTheDocument();
    expect(await screen.findByRole("status")).toHaveTextContent(
      "Backend status: Online",
    );
    expect(axios.get).toHaveBeenCalledWith("/api/health");
  });

  it("shows an offline backend status when the health request fails", async () => {
    axios.get.mockRejectedValueOnce(new Error("Network Error"));

    render(<App />);

    expect(await screen.findByRole("status")).toHaveTextContent(
      "Backend status: Offline",
    );
  });
});
