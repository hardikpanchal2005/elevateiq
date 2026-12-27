import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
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

vi.mock("react-konva", async () => {
  const React = await import("react");
  const Stage = ({ children, onMouseDown, width, height }) =>
    React.createElement(
      "div",
      {
        "data-testid": "region-canvas",
        "data-width": width,
        "data-height": height,
        onClick: (event) => {
          if (event.target !== event.currentTarget) {
            return;
          }
          const stage = {
            getStage: () => stage,
            getPointerPosition: () => ({
              x: event.clientX,
              y: event.clientY,
            }),
          };
          onMouseDown({ target: stage });
        },
      },
      children,
    );
  const Layer = ({ children }) => React.createElement("div", null, children);
  const Line = () => React.createElement("div", { "aria-hidden": true });
  const Circle = ({ x, y, onDragEnd, pointIndex }) =>
    React.createElement(
      "button",
      {
        type: "button",
        "aria-label": `Drag vertex ${pointIndex + 1}`,
        onClick: () =>
          onDragEnd({
            target: {
              x: () => x + 10,
              y: () => y + 10,
            },
          }),
      },
      `Vertex ${pointIndex + 1}`,
    );
  const Image = () => React.createElement("div", { "aria-hidden": true });
  return { Stage, Layer, Line, Circle, Image };
});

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
const originalImage = window.Image;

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
  window.Image = originalImage;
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
    await waitFor(() => expect(resolveProjects).toBeTypeOf("function"));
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
    expect(window.location.pathname).toBe(`/projects/${project.id}/regions`);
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

  it("continues to the protected region editor and reloads saved regions", async () => {
    setSignedIn();
    URL.createObjectURL = vi.fn(() => "blob:saved-house");
    URL.revokeObjectURL = vi.fn();
    const savedRegion = {
      id: "region-1",
      project_id: project.id,
      type: "main_wall",
      points: [[10, 20], [100, 20], [100, 80], [10, 80]],
      confirmed: true,
    };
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
      if (url === `/api/projects/${project.id}/regions`) {
        return Promise.resolve({ data: [savedRegion] });
      }
      return Promise.resolve({ data: { status: "ok" } });
    });

    renderAt(`/projects/${project.id}/regions`);

    expect(await screen.findByRole("heading", { name: "Mark exterior regions" }))
      .toBeInTheDocument();
    expect(await screen.findByRole("button", { name: /main wall/i }))
      .toHaveTextContent("Confirmed");
    expect(screen.getByRole("list", { name: "Region type legend" }))
      .toHaveTextContent("Window");
    expect(
      screen.getByRole("link", { name: "Choose materials" }),
    ).toHaveAttribute("href", `/projects/${project.id}/design`);
    expect(axios.get).toHaveBeenCalledWith(
      `/api/projects/${project.id}/regions`,
    );
  });

  describe("design preview", () => {
    const previewUrl = `/api/projects/${project.id}/designs/version-1/preview`;

    function mockDesignPage() {
      setSignedIn();
      axios.get.mockImplementation((url) => {
        if (url === "/api/auth/me") {
          return Promise.resolve({ data: user });
        }
        if (url === `/api/projects/${project.id}`) {
          return Promise.resolve({ data: project });
        }
        if (url === `/api/projects/${project.id}/regions`) {
          return Promise.resolve({
            data: [
              {
                id: "wall-1",
                project_id: project.id,
                type: "main_wall",
                points: [[10, 20], [100, 20], [100, 80]],
                confirmed: true,
              },
            ],
          });
        }
        if (url === "/api/materials") {
          return Promise.resolve({
            data: [
              {
                id: "paint-white",
                name: "Exterior Paint - White",
                category: "paint",
                unit: "litre",
                coverage: "100.00",
                material_rate: "350.00",
                labour_rate: "20.00",
                wastage_percentage: "10.00",
                colour: "White",
                description: "Exterior paint in White.",
              },
            ],
          });
        }
        if (url === `/api/projects/${project.id}/design-versions`) {
          return Promise.resolve({
            data: [
              {
                id: "version-1",
                project_id: project.id,
                name: "Initial",
                assignments: [
                  {
                    id: "assignment-1",
                    region_id: "wall-1",
                    material_id: "paint-white",
                    material_name: "Exterior Paint - White",
                    category: "paint",
                    colour: "White",
                  },
                ],
              },
            ],
          });
        }
        return Promise.resolve({ data: { status: "ok" } });
      });
    }

    it("generates a preview and shows material summary and comparison slider", async () => {
      mockDesignPage();
      axios.post.mockResolvedValue({ data: {} });

      renderAt(`/projects/${project.id}/design`);

      expect(
        await screen.findByRole("heading", { name: "Selected materials" }),
      ).toBeInTheDocument();
      expect(screen.getAllByText("Exterior Paint - White").length).toBeGreaterThan(1);
      expect(screen.getAllByText("Main wall").length).toBeGreaterThan(1);
      expect(
        screen.getByText("Conceptual preview, not a construction drawing"),
      ).toBeInTheDocument();
      fireEvent.click(screen.getByRole("button", { name: "Generate preview" }));

      await waitFor(() => {
        expect(axios.post).toHaveBeenCalledWith(previewUrl, {
          use_ai: false,
          consent: false,
        });
      });
      expect(await screen.findByRole("img", { name: "Original exterior" }))
        .toHaveAttribute("src", `/api/projects/${project.id}/image`);
      expect(screen.getByRole("img", { name: "Redesigned exterior" }))
        .toHaveAttribute("src", expect.stringContaining(previewUrl));
      const slider = screen.getByRole("slider", {
        name: "Before and after comparison",
      });
      expect(slider).toHaveValue("50");
      fireEvent.change(slider, { target: { value: "25" } });
      expect(slider).toHaveValue("25");
    });

    it("shows preview loading and error states", async () => {
      mockDesignPage();
      let rejectPreview;
      axios.post.mockReturnValue(
        new Promise((_, reject) => {
          rejectPreview = reject;
        }),
      );

      renderAt(`/projects/${project.id}/design`);
      fireEvent.click(
        await screen.findByRole("button", { name: "Generate preview" }),
      );
      expect(await screen.findByRole("status")).toHaveTextContent(
        "Generating preview…",
      );

      await act(async () => {
        rejectPreview({ response: { data: { detail: "Preview failed." } } });
      });
      expect(await screen.findByRole("alert")).toHaveTextContent("Preview failed.");
      expect(screen.getByRole("button", { name: "Generate preview" }))
        .toBeEnabled();
    });

    it("requires explicit consent before requesting an AI preview", async () => {
      mockDesignPage();
      axios.post.mockResolvedValue({ data: {} });

      renderAt(`/projects/${project.id}/design`);

      const aiToggle = await screen.findByRole("checkbox", {
        name: "Use optional AI preview",
      });
      fireEvent.click(aiToggle);
      const consent = screen.getByRole("checkbox", {
        name: /sending my project photo to cloudflare/i,
      });
      fireEvent.click(screen.getByRole("button", { name: "Generate preview" }));

      expect(axios.post).not.toHaveBeenCalled();
      fireEvent.click(consent);
      fireEvent.click(screen.getByRole("button", { name: "Generate preview" }));

      await waitFor(() => {
        expect(axios.post).toHaveBeenCalledWith(previewUrl, {
          use_ai: true,
          consent: true,
        });
      });
    });
  });

  describe("design estimates", () => {
    it("links to estimation, draws a reference, and reports INR totals", async () => {
      setSignedIn();
      const region = {
        id: "wall-1",
        project_id: project.id,
        type: "main_wall",
        points: [[10, 20], [210, 20], [210, 120], [10, 120]],
        confirmed: true,
      };
      const assignment = {
        id: "assignment-1",
        region_id: region.id,
        material_id: "paint-white",
        material_name: "Exterior Paint - White",
        category: "paint",
        unit: "litre",
        coverage: "100",
        material_rate: "350",
        labour_rate: "20",
        wastage_percentage: "10",
        colour: "White",
        description: "Exterior paint",
      };
      const design = {
        id: "version-1",
        project_id: project.id,
        name: "Initial",
        assignments: [assignment],
      };
      const estimateUrl =
        `/api/projects/${project.id}/designs/${design.id}/estimate`;
      axios.get.mockImplementation((url) => {
        if (url === "/api/auth/me") {
          return Promise.resolve({ data: user });
        }
        if (url === `/api/projects/${project.id}`) {
          return Promise.resolve({ data: project });
        }
        if (url === `/api/projects/${project.id}/regions`) {
          return Promise.resolve({ data: [region] });
        }
        if (url === "/api/materials") {
          return Promise.resolve({ data: [] });
        }
        if (url === `/api/projects/${project.id}/design-versions`) {
          return Promise.resolve({ data: [design] });
        }
        if (
          url ===
          `/api/projects/${project.id}/design-versions/${design.id}`
        ) {
          return Promise.resolve({ data: design });
        }
        return Promise.resolve({ data: { status: "ok" } });
      });
      const estimateResult = {
        lines: [
          {
            region_id: region.id,
            material_name: assignment.material_name,
            category: "paint",
            unit: "litre",
            material_rate_unit: "litre",
            measurement_method: "reference_based",
            area_sqft: "50",
            length_ft: "0",
            quantity: "0.55",
            material_rate: "350",
            labour_rate: "20",
            material_cost: "192.5",
            labour_cost: "1000",
            total_cost: "1192.5",
          },
        ],
        category_totals: { paint: "1192.5" },
        grand_total: "1192.5",
      };
      axios.post.mockImplementation((url, request) => {
        if (url !== estimateUrl) {
          return Promise.resolve({ data: {} });
        }
        const method =
          request.measurements[0]?.method ?? "user_measured";
        const usingReference = method === "reference_based";
        const materialCost = usingReference ? "192.5" : "770";
        const labourCost = usingReference ? "1000" : "4000";
        const total = usingReference ? "1192.5" : "4770";
        return Promise.resolve({
          data: {
            ...estimateResult,
            lines: [
              {
                ...estimateResult.lines[0],
                measurement_method: method,
                area_sqft: usingReference ? "50" : "200",
                quantity: usingReference ? "0.55" : "2.2",
                material_cost: materialCost,
                labour_cost: labourCost,
                total_cost: total,
              },
            ],
            category_totals: { paint: total },
            grand_total: total,
          },
        });
      });

      renderAt(`/projects/${project.id}/design`);

      fireEvent.click(
        await screen.findByRole("link", { name: "Estimate this design" }),
      );
      expect(
        await screen.findByRole("heading", { name: "Project estimate" }),
      ).toBeInTheDocument();
      fireEvent.click(screen.getByRole("button", { name: "Recalculate estimate" }));
      expect(await screen.findByRole("alert")).toHaveTextContent(
        "Add dimensions or choose the reference for Main wall.",
      );
      expect(axios.post).not.toHaveBeenCalledWith(
        estimateUrl,
        expect.anything(),
      );

      const image = screen.getByRole("img", {
        name: "Reference measurement background",
      });
      Object.defineProperty(image, "naturalWidth", {
        configurable: true,
        value: 640,
      });
      Object.defineProperty(image, "naturalHeight", {
        configurable: true,
        value: 480,
      });
      fireEvent.load(image);
      fireEvent.click(screen.getByRole("button", { name: "Draw reference line" }));
      expect(screen.getByRole("status")).toHaveTextContent(
        "Click two points along a known real-world distance.",
      );
      const canvas = screen.getByTestId("reference-canvas");
      Object.defineProperty(canvas, "getBoundingClientRect", {
        configurable: true,
        value: () => ({
          left: 0,
          top: 0,
          width: 640,
          height: 480,
          right: 640,
          bottom: 480,
        }),
      });
      fireEvent.click(canvas, { clientX: 0, clientY: 0 });
      expect(screen.getByRole("status")).toHaveTextContent(
        "Click two points along a known real-world distance.",
      );
      fireEvent.click(canvas, { clientX: 480, clientY: 0 });
      expect(screen.getByText("Reference pixel length: 480 px"))
        .toBeInTheDocument();
      fireEvent.change(screen.getByLabelText("Reference real length (ft)"), {
        target: { value: "24" },
      });
      fireEvent.change(screen.getByLabelText("Reference plane"), {
        target: { value: "Front wall" },
      });
      fireEvent.click(
        screen.getByLabelText("Use reference for Main wall"),
      );
      fireEvent.click(
        screen.getByRole("button", { name: "Recalculate estimate" }),
      );

      await waitFor(() => {
        expect(axios.post).toHaveBeenCalledWith(
          estimateUrl,
          expect.objectContaining({
            reference: {
              pixel_length: 480,
              real_feet: "24",
              plane: "Front wall",
            },
            measurements: [
              {
                region_id: region.id,
                method: "reference_based",
                plane: "Front wall",
              },
            ],
          }),
        );
      });
      expect(await screen.findAllByText("₹1,192.50")).toHaveLength(3);
      expect(screen.getByText("Reference based")).toBeInTheDocument();
      expect(screen.getByRole("table", { name: "Estimate details" }))
        .toBeInTheDocument();
      expect(screen.getByText(/3 ft door width assumption/i))
        .toBeInTheDocument();
      const reportUrl =
        `/api/projects/${project.id}/designs/${design.id}/report`;
      URL.createObjectURL = vi.fn(() => "blob:estimate-report");
      URL.revokeObjectURL = vi.fn();
      vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(
        () => {},
      );
      axios.get.mockResolvedValue({
        data: new Blob(["pdf"], { type: "application/pdf" }),
      });
      fireEvent.click(
        screen.getByRole("button", { name: "Download PDF report" }),
      );
      await waitFor(() => {
        expect(axios.get).toHaveBeenCalledWith(reportUrl, {
          responseType: "blob",
        });
      });
      expect(HTMLAnchorElement.prototype.click).toHaveBeenCalled();

      fireEvent.click(screen.getByLabelText("Use reference for Main wall"));
      fireEvent.change(screen.getByLabelText("Width (ft)"), {
        target: { value: "20" },
      });
      fireEvent.change(screen.getByLabelText("Height (ft)"), {
        target: { value: "10" },
      });
      fireEvent.change(screen.getByLabelText("Material rate (₹)"), {
        target: { value: "400" },
      });
      fireEvent.click(screen.getByRole("button", { name: "Recalculate estimate" }));
      await waitFor(() => {
        expect(axios.post).toHaveBeenLastCalledWith(
          estimateUrl,
          expect.objectContaining({
            measurements: [
              {
                region_id: region.id,
                width_ft: "20",
                height_ft: "10",
              },
            ],
            assignment_overrides: [
              expect.objectContaining({
                region_id: region.id,
                material_rate: "400",
              }),
            ],
          }),
        );
      });
      expect(
        within(screen.getByRole("table", { name: "Estimate details" })).getByText(
          "User measured",
        ),
      ).toBeInTheDocument();
      expect(await screen.findAllByText("₹4,770.00")).toHaveLength(3);
    });
  });

  it("redirects anonymous users away from the design page", async () => {
    setAnonymous();

    renderAt(`/projects/${project.id}/design`);

    expect(await screen.findByRole("heading", { name: "Welcome back" }))
      .toBeInTheDocument();
  });

  it("filters the catalogue, assigns materials, and manages design versions", async () => {
    setSignedIn();
    const regions = [
      {
        id: "wall-1",
        project_id: project.id,
        type: "main_wall",
        points: [[10, 20], [100, 20], [100, 80]],
        confirmed: true,
      },
      {
        id: "railing-1",
        project_id: project.id,
        type: "railing",
        points: [[10, 20], [100, 20], [100, 80]],
        confirmed: true,
      },
      {
        id: "window-1",
        project_id: project.id,
        type: "window",
        points: [[10, 20], [100, 20], [100, 80]],
        confirmed: true,
      },
    ];
    const materials = [
      {
        id: "paint-white",
        name: "Exterior Paint - White",
        category: "paint",
        unit: "litre",
        coverage: "100.00",
        material_rate: "350.00",
        labour_rate: "20.00",
        wastage_percentage: "10.00",
        colour: "White",
        description: "Exterior paint in White.",
      },
      {
        id: "paint-ivory",
        name: "Exterior Paint - Ivory",
        category: "paint",
        unit: "litre",
        coverage: "100.00",
        material_rate: "350.00",
        labour_rate: "20.00",
        wastage_percentage: "10.00",
        colour: "Ivory",
        description: "Exterior paint in Ivory.",
      },
      {
        id: "metal-railing",
        name: "Metal Railing",
        category: "railing",
        unit: "running ft",
        coverage: "1.00",
        material_rate: "700.00",
        labour_rate: "150.00",
        wastage_percentage: "0.00",
        colour: null,
        description: "Powder-coated metal railing.",
      },
    ];
    const initialVersions = [
      { id: "version-1", project_id: project.id, name: "Initial", assignments: [] },
      { id: "version-2", project_id: project.id, name: "Alternate", assignments: [] },
    ];
    const createdVersion = {
      id: "version-3",
      project_id: project.id,
      name: "Summer",
      assignments: [],
    };
    const versionsUrl = `/api/projects/${project.id}/design-versions`;
    const assignmentUrl = `${versionsUrl}/version-1/assignments`;

    axios.get.mockImplementation((url) => {
      if (url === "/api/auth/me") {
        return Promise.resolve({ data: user });
      }
      if (url === `/api/projects/${project.id}`) {
        return Promise.resolve({ data: project });
      }
      if (url === `/api/projects/${project.id}/regions`) {
        return Promise.resolve({ data: regions });
      }
      if (url === "/api/materials") {
        return Promise.resolve({ data: materials });
      }
      if (url === versionsUrl) {
        return Promise.resolve({ data: initialVersions });
      }
      return Promise.resolve({ data: { status: "ok" } });
    });
    axios.post.mockImplementation((url, payload) => {
      if (url === versionsUrl) {
        return Promise.resolve({ data: createdVersion });
      }
      const material = materials.find((item) => item.id === payload.material_id);
      return Promise.resolve({
        data: {
          ...material,
          id: "assignment-1",
          material_id: material.id,
          material_name: material.name,
          design_version_id: "version-1",
          region_id: payload.region_id,
          created_at: "2026-01-01T12:00:00Z",
        },
      });
    });
    axios.put.mockImplementation((url, payload) => {
      if (url === `${versionsUrl}/version-3`) {
        return Promise.resolve({
          data: { ...createdVersion, name: payload.name },
        });
      }
      const material = materials.find((item) => item.id === payload.material_id);
      return Promise.resolve({
        data: {
          ...material,
          id: "assignment-1",
          material_id: material.id,
          material_name: material.name,
          design_version_id: "version-1",
          region_id: "wall-1",
          created_at: "2026-01-01T12:00:00Z",
        },
      });
    });
    axios.delete.mockResolvedValue({ status: 204 });
    vi.spyOn(window, "confirm").mockReturnValue(true);

    renderAt(`/projects/${project.id}/design`);

    expect(
      await screen.findByRole("heading", {
        name: "Materials & design versions",
      }),
    ).toBeInTheDocument();
    expect(screen.getByText(/demo values/i)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Filter materials by category"), {
      target: { value: "paint" },
    });
    expect(
      screen.getByRole("heading", { name: "Exterior Paint - White" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Colour: White" }))
      .toBeInTheDocument();
    expect(screen.getAllByText("350 / litre").length).toBeGreaterThan(0);
    expect(
      screen.getAllByText("100 sq ft per litre").length,
    ).toBeGreaterThan(0);
    expect(
      screen.queryByRole("heading", { name: "Metal Railing" }),
    ).not.toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Select a region"), {
      target: { value: "wall-1" },
    });
    fireEvent.click(
      screen.getByRole("button", { name: "Assign Exterior Paint - White" }),
    );
    await waitFor(() => {
      expect(axios.post).toHaveBeenCalledWith(assignmentUrl, {
        region_id: "wall-1",
        material_id: "paint-white",
      });
    });
    fireEvent.click(
      screen.getByRole("button", { name: "Change to Exterior Paint - Ivory" }),
    );
    await waitFor(() => {
      expect(axios.put).toHaveBeenCalledWith(`${assignmentUrl}/wall-1`, {
        material_id: "paint-ivory",
      });
    });
    fireEvent.click(
      screen.getByRole("button", {
        name: "Remove assignment from Main wall",
      }),
    );
    await waitFor(() => {
      expect(axios.delete).toHaveBeenCalledWith(`${assignmentUrl}/wall-1`);
    });

    fireEvent.change(screen.getByLabelText("Filter materials by category"), {
      target: { value: "railing" },
    });
    expect(
      screen.getByRole("button", { name: "Assign Metal Railing" }),
    ).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Select a region"), {
      target: { value: "railing-1" },
    });
    expect(
      screen.getByRole("button", { name: "Assign Metal Railing" }),
    ).toBeEnabled();
    fireEvent.change(screen.getByLabelText("Select a region"), {
      target: { value: "window-1" },
    });
    expect(
      screen.getByRole("button", { name: "Assign Metal Railing" }),
    ).toBeDisabled();

    fireEvent.change(screen.getByLabelText("New design version name"), {
      target: { value: "Summer" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Create version" }));
    await waitFor(() => {
      expect(axios.post).toHaveBeenCalledWith(versionsUrl, { name: "Summer" });
    });
    const renameInput = screen.getByLabelText("Rename design version");
    await waitFor(() => expect(renameInput).toHaveValue("Summer"));
    fireEvent.change(renameInput, {
      target: { value: "Autumn" },
    });
    expect(renameInput).toHaveValue("Autumn");
    fireEvent.click(screen.getByRole("button", { name: "Rename version" }));
    await waitFor(() => {
      expect(axios.put).toHaveBeenCalledWith(`${versionsUrl}/version-3`, {
        name: "Autumn",
      });
    });
    fireEvent.change(screen.getByLabelText("Current design version"), {
      target: { value: "version-2" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Delete version" }));
    await waitFor(() => {
      expect(axios.delete).toHaveBeenCalledWith(`${versionsUrl}/version-2`);
    });
    expect(window.confirm).toHaveBeenCalled();
  });

  it("redirects anonymous users away from the region editor", async () => {
    setAnonymous();

    renderAt(`/projects/${project.id}/regions`);

    expect(await screen.findByRole("heading", { name: "Welcome back" }))
      .toBeInTheDocument();
  });

  it("draws, undoes, saves, moves, changes, confirms, and deletes a region", async () => {
    const savedRegion = {
      id: "region-2",
      project_id: project.id,
      type: "main_wall",
      points: [[200, 200], [400, 200], [400, 400]],
      confirmed: false,
    };
    window.Image = class {
      naturalWidth = 1600;
      naturalHeight = 1200;

      set src(_value) {
        queueMicrotask(() => this.onload?.());
      }
    };
    URL.createObjectURL = vi.fn(() => "blob:editor-house");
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
      if (url === `/api/projects/${project.id}/regions`) {
        return Promise.resolve({ data: [] });
      }
      if (url === `/api/projects/${project.id}/regions/sam-status`) {
        return Promise.resolve({ data: { enabled: true } });
      }
      return Promise.resolve({ data: { status: "ok" } });
    });
    axios.post.mockImplementation((url, payload) =>
      Promise.resolve({
        data:
          url.endsWith("/sam-selection")
            ? {
                points: [
                  [200, 200],
                  [400, 200],
                  [400, 400],
                  [200, 400],
                ],
              }
            : {
                ...savedRegion,
                ...(payload.confirmed ? { id: "region-sam" } : {}),
                ...payload,
              },
      }),
    );
    axios.put.mockImplementation((url, payload) =>
      Promise.resolve({
        data: {
          ...savedRegion,
          ...payload,
          points: payload.points ?? savedRegion.points,
        },
      }),
    );
    axios.delete.mockResolvedValueOnce({ status: 204 });

    renderAt(`/projects/${project.id}/regions`);

    await screen.findByRole("heading", { name: "Mark exterior regions" });
    const canvas = await screen.findByTestId("region-canvas");
    fireEvent.click(
      await screen.findByRole("button", { name: "Use SAM selection" }),
    );
    fireEvent.click(canvas, { clientX: 100, clientY: 100 });
    await waitFor(() => {
      expect(axios.post).toHaveBeenCalledWith(
        `/api/projects/${project.id}/regions/sam-selection`,
        { x: 200, y: 200 },
      );
    });
    expect(screen.getByRole("button", { name: "Drag vertex 1" }))
      .toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Drag vertex 1" }));
    fireEvent.change(screen.getByLabelText("New region type"), {
      target: { value: "door" },
    });
    fireEvent.click(
      screen.getByRole("button", { name: "Confirm suggested region" }),
    );
    await waitFor(() => {
      expect(axios.post).toHaveBeenCalledWith(
        `/api/projects/${project.id}/regions`,
        {
          type: "door",
          points: [[220, 220], [400, 200], [400, 400], [200, 400]],
          confirmed: true,
        },
      );
    });

    axios.post.mockClear();
    fireEvent.click(screen.getByRole("button", { name: "Start new region" }));
    fireEvent.click(canvas, { clientX: 100, clientY: 100 });
    fireEvent.click(canvas, { clientX: 200, clientY: 100 });
    fireEvent.click(canvas, { clientX: 300, clientY: 200 });
    fireEvent.click(canvas, { clientX: 400, clientY: 300 });
    fireEvent.click(screen.getByRole("button", { name: "Undo last point" }));
    expect(screen.getByText("3 points")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Close polygon" }));
    fireEvent.change(screen.getByLabelText("New region type"), {
      target: { value: "main_wall" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save region" }));
    await waitFor(() => {
      expect(axios.post).toHaveBeenCalledWith(
        `/api/projects/${project.id}/regions`,
        {
          type: "main_wall",
          points: [[200, 200], [400, 200], [600, 400]],
        },
      );
    });

    fireEvent.click(await screen.findByRole("button", { name: "Drag vertex 1" }));
    await waitFor(() => {
      expect(axios.put).toHaveBeenCalledWith(
        `/api/projects/${project.id}/regions/region-2`,
        { points: [[220, 220], [400, 200], [600, 400]] },
      );
    });
    fireEvent.change(screen.getByLabelText("Selected region type"), {
      target: { value: "door" },
    });
    await waitFor(() => {
      expect(axios.put).toHaveBeenCalledWith(
        `/api/projects/${project.id}/regions/region-2`,
        { type: "door" },
      );
    });
    fireEvent.click(screen.getByRole("button", { name: "Confirm region" }));
    await waitFor(() => {
      expect(axios.put).toHaveBeenCalledWith(
        `/api/projects/${project.id}/regions/region-2`,
        { confirmed: true },
      );
    });
    fireEvent.click(screen.getByRole("button", { name: "Delete selected region" }));
    await waitFor(() => {
      expect(axios.delete).toHaveBeenCalledWith(
        `/api/projects/${project.id}/regions/region-2`,
      );
    });
  });

  it("hides SAM selection when the backend feature flag is disabled", async () => {
    setSignedIn();
    window.Image = class {
      naturalWidth = 1600;
      naturalHeight = 1200;

      set src(_value) {
        queueMicrotask(() => this.onload?.());
      }
    };
    URL.createObjectURL = vi.fn(() => "blob:editor-house-disabled-sam");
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
      if (url === `/api/projects/${project.id}/regions`) {
        return Promise.resolve({ data: [] });
      }
      if (url === `/api/projects/${project.id}/regions/sam-status`) {
        return Promise.resolve({ data: { enabled: false } });
      }
      return Promise.resolve({ data: { status: "ok" } });
    });

    renderAt(`/projects/${project.id}/regions`);

    await screen.findByRole("heading", { name: "Mark exterior regions" });
    expect(
      screen.queryByRole("button", { name: "Use SAM selection" }),
    ).not.toBeInTheDocument();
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
