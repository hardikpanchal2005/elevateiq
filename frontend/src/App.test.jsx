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
const originalCreateObjectURL = URL.createObjectURL;
const originalRevokeObjectURL = URL.revokeObjectURL;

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
    if (url === `/api/projects/${project.id}/image`) {
      return Promise.reject({ response: { status: 404 } });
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
  if (originalCreateObjectURL) {
    URL.createObjectURL = originalCreateObjectURL;
  } else {
    delete URL.createObjectURL;
  }
  if (originalRevokeObjectURL) {
    URL.revokeObjectURL = originalRevokeObjectURL;
  } else {
    delete URL.revokeObjectURL;
  }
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

describe("project image upload", () => {
  it("shows an image already saved to the project", async () => {
    setSignedIn();
    URL.createObjectURL = vi.fn(() => "blob:saved-house");
    URL.revokeObjectURL = vi.fn();
    axios.get.mockImplementation((url) => {
      if (url === "/api/auth/me") {
        return Promise.resolve({ data: user });
      }
      if (url === `/api/projects/${project.id}`) {
        return Promise.resolve({ data: project });
      }
      if (url === `/api/projects/${project.id}/image`) {
        return Promise.resolve({ data: new Blob(["saved image"]) });
      }
      return Promise.resolve({ data: [] });
    });

    renderAt(`/projects/${project.id}`);

    expect(
      await screen.findByRole("img", { name: "House exterior preview" }),
    ).toHaveAttribute("src", "blob:saved-house");
    expect(
      screen.getByRole("button", { name: "Replace image" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Continue" })).toBeInTheDocument();
  });

  it("uploads a selected photo with progress, preview, warnings, and continue state", async () => {
    setSignedIn();
    let resolveUpload;
    axios.post.mockImplementationOnce((url, formData, config) => {
      config.onUploadProgress({ loaded: 45, total: 100 });
      return new Promise((resolve) => {
        resolveUpload = resolve;
      });
    });
    URL.createObjectURL = vi.fn(() => "blob:house-preview");
    URL.revokeObjectURL = vi.fn();

    renderAt(`/projects/${project.id}`);

    expect(await screen.findByText(/JPG or PNG/i)).toBeInTheDocument();
    const input = screen.getByLabelText("Choose a house photo");
    expect(input).toHaveAttribute("accept", expect.stringContaining(".jpg"));
    const photo = new File(["house image"], "house.jpg", { type: "image/jpeg" });
    fireEvent.change(input, { target: { files: [photo] } });

    expect(screen.getByRole("progressbar", { name: "Upload progress" })).toHaveValue(45);
    expect(screen.getByRole("status")).toHaveTextContent(/Uploading/i);
    expect(axios.post).toHaveBeenCalledWith(
      `/api/projects/${project.id}/image`,
      expect.any(FormData),
      expect.objectContaining({ onUploadProgress: expect.any(Function) }),
    );
    expect(screen.getByRole("img", { name: "House exterior preview" })).toHaveAttribute(
      "src",
      "blob:house-preview",
    );

    resolveUpload({
      data: { width: 1600, height: 1200, warnings: ["blurry"] },
    });
    expect(await screen.findByText("1600 × 1200 pixels")).toBeInTheDocument();
    expect(screen.getByRole("list", { name: "Image quality warnings" })).toHaveTextContent(
      "blurry",
    );

    fireEvent.click(screen.getByRole("button", { name: "Continue" }));
    expect(
      screen.getByRole("status"),
    ).toHaveTextContent(/ready for the next phase/i);

  });

  it("accepts a dropped photo and shows the server upload error", async () => {
    setSignedIn();
    URL.createObjectURL = vi.fn(() => "blob:house-preview");
    URL.revokeObjectURL = vi.fn();
    axios.post.mockRejectedValueOnce({
      response: { data: { detail: "Image files must be 10 MB or smaller." } },
    });

    renderAt(`/projects/${project.id}`);

    const dropArea = await screen.findByRole("region", {
      name: "House photo upload area",
    });
    const photo = new File(["large image"], "house.png", { type: "image/png" });
    fireEvent.dragOver(dropArea);
    fireEvent.drop(dropArea, { dataTransfer: { files: [photo] } });

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Image files must be 10 MB or smaller.",
    );
    expect(axios.post).toHaveBeenCalledWith(
      `/api/projects/${project.id}/image`,
      expect.any(FormData),
      expect.objectContaining({ onUploadProgress: expect.any(Function) }),
    );
  });

  it("warns before replacing an uploaded image", async () => {
    setSignedIn();
    axios.post.mockResolvedValue({
      data: { width: 800, height: 640, warnings: [] },
    });
    vi.spyOn(window, "confirm").mockReturnValue(false);
    URL.createObjectURL = vi.fn(() => "blob:house-preview");
    URL.revokeObjectURL = vi.fn();

    renderAt(`/projects/${project.id}`);

    const input = await screen.findByLabelText("Choose a house photo");
    const firstPhoto = new File(["first"], "house.png", { type: "image/png" });
    fireEvent.change(input, { target: { files: [firstPhoto] } });
    fireEvent.click(await screen.findByRole("button", { name: "Replace image" }));

    expect(window.confirm).toHaveBeenCalledWith(
      expect.stringMatching(/saved regions will be lost/i),
    );
    expect(axios.post).toHaveBeenCalledTimes(1);

    window.confirm.mockReturnValue(true);
    fireEvent.click(screen.getByRole("button", { name: "Replace image" }));
    const replacement = new File(["replacement"], "new-house.jpg", {
      type: "image/jpeg",
    });
    fireEvent.change(input, { target: { files: [replacement] } });

    await waitFor(() => {
      expect(axios.post).toHaveBeenCalledTimes(2);
    });
  });
});
