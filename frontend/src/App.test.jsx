import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import axios from "axios";
import App from "./App.jsx";

vi.mock("axios", () => ({
  default: {
    defaults: {},
    get: vi.fn(),
    post: vi.fn(),
    put: vi.fn(),
    delete: vi.fn(),
  },
}));

const user = { id: "user-1", email: "owner@example.com" };
const project = {
  id: "project-1",
  user_id: user.id,
  name: "Cedar house",
  original_path: "projects/cedar/original.jpg",
  status: "draft",
  created_at: "2026-01-01T12:00:00Z",
};

function setAnonymous() {
  axios.get.mockImplementation((url) => {
    if (url === "/api/auth/me") {
      return Promise.reject({ response: { status: 401 } });
    }
    if (url === "/api/projects") {
      return Promise.resolve({ data: [] });
    }
    return Promise.resolve({ data: { status: "ok" } });
  });
}

function setSignedIn(projects = []) {
  axios.get.mockImplementation((url) => {
    if (url === "/api/auth/me") {
      return Promise.resolve({ data: user });
    }
    if (url === "/api/projects") {
      return Promise.resolve({ data: projects });
    }
    if (url === `/api/projects/${project.id}`) {
      return Promise.resolve({ data: project });
    }
    return Promise.resolve({ data: { status: "ok" } });
  });
}

function renderAt(path) {
  window.history.replaceState({}, "", path);
  return render(<App />);
}

afterEach(() => {
  cleanup();
  window.history.replaceState({}, "", "/");
  vi.restoreAllMocks();
  vi.resetAllMocks();
});

describe("home page", () => {
  it("shows the app name and online backend status", async () => {
    setAnonymous();

    renderAt("/");

    expect(
      within(screen.getByRole("banner")).getByText("ElevateIQ", { exact: true }),
    ).toBeInTheDocument();
    expect(await screen.findByRole("status")).toHaveTextContent(
      "Backend status: Online",
    );
    expect(axios.get).toHaveBeenCalledWith("/api/health");
  });

  it("shows an offline backend status when the health request fails", async () => {
    setAnonymous();
    axios.get.mockImplementation((url) => {
      if (url === "/api/auth/me") {
        return Promise.reject({ response: { status: 401 } });
      }
      return Promise.reject(new Error("Network Error"));
    });

    renderAt("/");

    expect(await screen.findByRole("status")).toHaveTextContent(
      "Backend status: Offline",
    );
  });
});

describe("authentication", () => {
  it("registers and navigates to the dashboard without storing a token", async () => {
    setAnonymous();
    axios.post.mockResolvedValueOnce({ data: user });

    renderAt("/register");

    fireEvent.change(await screen.findByLabelText("Email"), {
      target: { value: user.email },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "secure-password" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Create account" }));

    expect(await screen.findByRole("heading", { name: "Your projects" })).toBeInTheDocument();
    expect(axios.post).toHaveBeenCalledWith("/api/auth/register", {
      email: user.email,
      password: "secure-password",
    });
    expect(window.localStorage.length).toBe(0);
    expect(axios.defaults.withCredentials).toBe(true);
  });

  it("logs in and shows server errors on failure", async () => {
    setAnonymous();
    axios.post.mockRejectedValueOnce({
      response: { data: { detail: "Invalid email or password" } },
    });

    renderAt("/login");

    fireEvent.change(await screen.findByLabelText("Email"), {
      target: { value: user.email },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "incorrect" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Invalid email or password",
    );
  });

  it("logs in and navigates to the dashboard", async () => {
    setAnonymous();
    axios.post.mockResolvedValueOnce({ data: user });

    renderAt("/login");

    fireEvent.change(await screen.findByLabelText("Email"), {
      target: { value: user.email },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "secure-password" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));

    expect(await screen.findByRole("heading", { name: "Your projects" })).toBeInTheDocument();
    expect(axios.post).toHaveBeenCalledWith("/api/auth/login", {
      email: user.email,
      password: "secure-password",
    });
  });

  it("redirects unauthenticated users from protected routes to login", async () => {
    setAnonymous();

    renderAt("/dashboard");

    expect(await screen.findByRole("heading", { name: "Welcome back" })).toBeInTheDocument();
  });

  it("logs out through the API", async () => {
    setSignedIn();
    axios.post.mockResolvedValueOnce({ data: {} });

    renderAt("/dashboard");
    fireEvent.click(await screen.findByRole("button", { name: "Sign out" }));

    expect(axios.post).toHaveBeenCalledWith("/api/auth/logout");
    expect(await screen.findByRole("heading", { name: "Welcome back" })).toBeInTheDocument();
  });

  it("shows a logout error and retries from the logout page", async () => {
    setSignedIn();
    axios.post
      .mockRejectedValueOnce(new Error("Network Error"))
      .mockResolvedValueOnce({ data: {} });

    renderAt("/dashboard");
    fireEvent.click(await screen.findByRole("button", { name: "Sign out" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Network Error");
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("heading", { name: "Welcome back" })).toBeInTheDocument();
    expect(axios.post).toHaveBeenCalledTimes(2);
  });
});

describe("project dashboard", () => {
  it("creates, renames, and deletes projects with confirmation", async () => {
    setSignedIn([project]);
    const createdProject = {
      ...project,
      id: "project-2",
      name: "Garage refresh",
      original_path: "projects/project-2/original.jpg",
    };
    const renamedProject = { ...createdProject, name: "Garage redo" };
    axios.post.mockResolvedValueOnce({ data: createdProject });
    axios.put.mockResolvedValueOnce({ data: renamedProject });
    axios.delete.mockResolvedValueOnce({ status: 204 });
    vi.spyOn(window, "confirm").mockReturnValue(true);

    renderAt("/dashboard");

    fireEvent.change(await screen.findByLabelText("New project name"), {
      target: { value: "Garage refresh" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Create project" }));
    expect(await screen.findByRole("heading", { name: "Garage refresh" })).toBeInTheDocument();
    expect(axios.post).toHaveBeenCalledWith(
      "/api/projects",
      expect.objectContaining({
        name: "Garage refresh",
        original_path: expect.stringMatching(/^projects\//),
      }),
    );

    fireEvent.click(screen.getByRole("button", { name: "Rename Garage refresh" }));
    fireEvent.change(await screen.findByLabelText("New name for Garage refresh"), {
      target: { value: "Garage redo" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save name" }));
    expect(await screen.findByRole("heading", { name: "Garage redo" })).toBeInTheDocument();
    expect(axios.put).toHaveBeenCalledWith("/api/projects/project-2", {
      name: "Garage redo",
    });

    fireEvent.click(screen.getByRole("button", { name: "Delete Garage redo" }));
    await waitFor(() => {
      expect(axios.delete).toHaveBeenCalledWith("/api/projects/project-2");
    });
    expect(window.confirm).toHaveBeenCalled();
    expect(screen.queryByRole("heading", { name: "Garage redo" })).not.toBeInTheDocument();
  });

  it("opens a project and shows an empty state", async () => {
    setSignedIn([project]);

    renderAt("/dashboard");

    fireEvent.click(await screen.findByRole("link", { name: "Open Cedar house" }));
    expect(await screen.findByRole("heading", { name: "Cedar house" })).toBeInTheDocument();
    expect(axios.get).toHaveBeenCalledWith(`/api/projects/${project.id}`);
  });

  it("shows a loading state while projects are fetched", async () => {
    let resolveProjects;
    axios.get.mockImplementation((url) => {
      if (url === "/api/auth/me") {
        return Promise.resolve({ data: user });
      }
      if (url === "/api/projects") {
        return new Promise((resolve) => {
          resolveProjects = resolve;
        });
      }
      return Promise.resolve({ data: { status: "ok" } });
    });

    renderAt("/dashboard");

    expect(await screen.findByText("Loading projects…")).toBeInTheDocument();
    resolveProjects({ data: [] });
    expect(await screen.findByText("No projects yet")).toBeInTheDocument();
  });

  it("shows an empty state and dashboard errors", async () => {
    setSignedIn([]);

    renderAt("/dashboard");
    expect(await screen.findByText("No projects yet")).toBeInTheDocument();

    cleanup();
    setSignedIn([]);
    axios.get.mockImplementation((url) => {
      if (url === "/api/auth/me") {
        return Promise.resolve({ data: user });
      }
      if (url === "/api/projects") {
        return Promise.reject(new Error("Network Error"));
      }
      return Promise.resolve({ data: { status: "ok" } });
    });
    renderAt("/dashboard");
    expect(await screen.findByRole("alert")).toHaveTextContent("Network Error");
  });
});
