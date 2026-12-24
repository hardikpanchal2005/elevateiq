import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import api from "../api.js";
import { useAuth } from "../auth/AuthContext.jsx";

function getErrorMessage(error, fallback) {
  const detail = error.response?.data?.detail;
  return typeof detail === "string" ? detail : error.message || fallback;
}

function newOriginalPath() {
  const id =
    globalThis.crypto?.randomUUID?.() ??
    `${Date.now()}-${Math.random().toString(36).slice(2)}`;
  return `projects/${id}/original.jpg`;
}

export default function DashboardPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [projects, setProjects] = useState([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [actionError, setActionError] = useState("");
  const [projectName, setProjectName] = useState("");
  const [creating, setCreating] = useState(false);
  const [renamingId, setRenamingId] = useState("");
  const [newName, setNewName] = useState("");
  const [savingName, setSavingName] = useState(false);
  const [deletingId, setDeletingId] = useState("");
  const [reloadKey, setReloadKey] = useState(0);

  const loadProjects = useCallback(async () => {
    setLoading(true);
    setLoadError("");
    try {
      const { data } = await api.get("/api/projects");
      setProjects(data);
    } catch (error) {
      setLoadError(getErrorMessage(error, "Unable to load projects."));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadProjects();
  }, [loadProjects, reloadKey]);

  async function createProject(event) {
    event.preventDefault();
    setCreating(true);
    setActionError("");
    try {
      const { data } = await api.post("/api/projects", {
        name: projectName.trim(),
        original_path: newOriginalPath(),
      });
      setProjects((current) => [data, ...current]);
      setProjectName("");
    } catch (error) {
      setActionError(getErrorMessage(error, "Unable to create the project."));
    } finally {
      setCreating(false);
    }
  }

  async function saveProjectName(projectId) {
    setSavingName(true);
    setActionError("");
    try {
      const { data } = await api.put(`/api/projects/${projectId}`, {
        name: newName.trim(),
      });
      setProjects((current) =>
        current.map((project) => (project.id === projectId ? data : project)),
      );
      setRenamingId("");
      setNewName("");
    } catch (error) {
      setActionError(getErrorMessage(error, "Unable to rename the project."));
    } finally {
      setSavingName(false);
    }
  }

  async function deleteProject(project) {
    const confirmed = window.confirm(
      `Delete "${project.name}"? Its stored files will also be removed.`,
    );
    if (!confirmed) {
      return;
    }
    setDeletingId(project.id);
    setActionError("");
    try {
      await api.delete(`/api/projects/${project.id}`);
      setProjects((current) =>
        current.filter((item) => item.id !== project.id),
      );
    } catch (error) {
      setActionError(getErrorMessage(error, "Unable to delete the project."));
    } finally {
      setDeletingId("");
    }
  }

  return (
    <main className="min-h-screen bg-[#f7f8f5] text-slate-900">
      <div className="mx-auto min-h-screen w-full max-w-6xl px-5 py-6 sm:px-8 sm:py-8">
        <header className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-200 pb-5">
          <Link to="/" className="text-lg font-semibold tracking-tight text-emerald-950">
            ElevateIQ
          </Link>
          <div className="flex items-center gap-3">
            <span className="hidden text-sm text-slate-600 sm:inline">
              {user.email}
            </span>
            <button
              type="button"
              onClick={() => navigate("/logout")}
              className="rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium hover:bg-slate-50"
            >
              Sign out
            </button>
          </div>
        </header>

        <section className="py-9 sm:py-12">
          <div className="flex flex-col justify-between gap-5 sm:flex-row sm:items-end">
            <div>
              <p className="text-sm font-medium text-emerald-800">Your workspace</p>
              <h1 className="mt-2 text-3xl font-semibold tracking-tight text-slate-950 sm:text-4xl">
                Your projects
              </h1>
              <p className="mt-2 max-w-xl text-sm leading-6 text-slate-600">
                Keep your exterior ideas together and pick up where you left off.
              </p>
            </div>
            <form
              className="flex w-full flex-col gap-2 sm:w-auto sm:flex-row"
              onSubmit={createProject}
            >
              <label className="sr-only" htmlFor="new-project-name">
                New project name
              </label>
              <input
                id="new-project-name"
                type="text"
                value={projectName}
                maxLength={100}
                required
                onChange={(event) => setProjectName(event.target.value)}
                placeholder="Name your project"
                className="min-w-0 flex-1 rounded-xl border border-slate-300 bg-white px-3.5 py-3 text-sm outline-none focus:border-emerald-800 focus:ring-2 focus:ring-emerald-800/15 sm:w-56"
              />
              <button
                type="submit"
                disabled={creating}
                className="rounded-xl bg-emerald-950 px-4 py-3 text-sm font-semibold text-white hover:bg-emerald-900 disabled:cursor-wait disabled:opacity-60"
              >
                {creating ? "Creating…" : "Create project"}
              </button>
            </form>
          </div>

          {actionError && (
            <p role="alert" className="mt-6 rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-800">
              {actionError}
            </p>
          )}

          {loading ? (
            <p role="status" className="mt-10 text-sm text-slate-600">
              Loading projects…
            </p>
          ) : loadError ? (
            <div className="mt-10 rounded-2xl border border-rose-200 bg-white p-6">
              <p role="alert" className="text-sm text-rose-800">
                {loadError}
              </p>
              <button
                type="button"
                onClick={() => setReloadKey((value) => value + 1)}
                className="mt-4 rounded-lg border border-slate-300 px-3.5 py-2 text-sm font-medium hover:bg-slate-50"
              >
                Try again
              </button>
            </div>
          ) : projects.length === 0 ? (
            <div className="mt-10 rounded-2xl border border-dashed border-slate-300 bg-white px-6 py-12 text-center">
              <h2 className="text-lg font-semibold text-slate-900">No projects yet</h2>
              <p className="mt-2 text-sm text-slate-600">
                Create a project to start planning your exterior redesign.
              </p>
            </div>
          ) : (
            <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {projects.map((project) => (
                <article
                  key={project.id}
                  className="flex min-h-56 flex-col rounded-2xl border border-slate-200 bg-white p-5 shadow-sm"
                >
                  <div className="flex-1">
                    <p className="text-xs font-semibold uppercase tracking-[0.12em] text-emerald-800">
                      {project.status}
                    </p>
                    {renamingId === project.id ? (
                      <div className="mt-3">
                        <label
                          htmlFor={`rename-${project.id}`}
                          className="mb-2 block text-xs font-medium text-slate-600"
                        >
                          New name for {project.name}
                        </label>
                        <input
                          id={`rename-${project.id}`}
                          value={newName}
                          maxLength={100}
                          required
                          onChange={(event) => setNewName(event.target.value)}
                          className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm outline-none focus:border-emerald-800"
                        />
                      </div>
                    ) : (
                      <h2 className="mt-3 break-words text-xl font-semibold tracking-tight text-slate-950">
                        {project.name}
                      </h2>
                    )}
                    <p className="mt-2 text-xs text-slate-500">
                      Updated {new Date(project.created_at).toLocaleDateString()}
                    </p>
                  </div>
                  <div className="mt-6 flex flex-wrap items-center gap-2">
                    {renamingId === project.id ? (
                      <>
                        <button
                          type="button"
                          disabled={savingName || !newName.trim()}
                          onClick={() => saveProjectName(project.id)}
                          className="rounded-lg bg-emerald-950 px-3 py-2 text-xs font-semibold text-white hover:bg-emerald-900 disabled:opacity-50"
                        >
                          {savingName ? "Saving…" : "Save name"}
                        </button>
                        <button
                          type="button"
                          onClick={() => setRenamingId("")}
                          className="rounded-lg px-3 py-2 text-xs font-medium text-slate-600 hover:bg-slate-100"
                        >
                          Cancel
                        </button>
                      </>
                    ) : (
                      <>
                        <Link
                          to={`/projects/${project.id}`}
                          className="rounded-lg bg-emerald-950 px-3 py-2 text-xs font-semibold text-white hover:bg-emerald-900"
                        >
                          Open {project.name}
                        </Link>
                        <button
                          type="button"
                          onClick={() => {
                            setRenamingId(project.id);
                            setNewName(project.name);
                          }}
                          className="rounded-lg border border-slate-300 px-3 py-2 text-xs font-medium hover:bg-slate-50"
                        >
                          Rename {project.name}
                        </button>
                        <button
                          type="button"
                          disabled={deletingId === project.id}
                          onClick={() => deleteProject(project)}
                          className="rounded-lg px-3 py-2 text-xs font-medium text-rose-700 hover:bg-rose-50 disabled:opacity-50"
                        >
                          {deletingId === project.id
                            ? "Deleting…"
                            : `Delete ${project.name}`}
                        </button>
                      </>
                    )}
                  </div>
                </article>
              ))}
            </div>
          )}
        </section>
      </div>
    </main>
  );
}
