import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import api from "../api.js";
import { useAuth } from "../auth/AuthContext.jsx";

const regionLabels = {
  main_wall: "Main wall",
  window: "Window",
  door: "Door",
  balcony: "Balcony",
  pillar: "Pillar",
  parapet: "Parapet",
  gate: "Gate",
  roof_edge: "Roof edge",
  railing: "Railing",
};

function getErrorMessage(error, fallback) {
  const detail = error.response?.data?.detail;
  return typeof detail === "string" ? detail : error.message || fallback;
}

function formatValue(value) {
  const number = Number(value);
  return Number.isFinite(number)
    ? number.toLocaleString(undefined, { maximumFractionDigits: 2 })
    : String(value ?? "");
}

function categoryLabel(category) {
  return category
    .split(/[_\s-]+/)
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
    .join(" ");
}

function materialRateUnit(material) {
  return material.unit === "litre" ? "litre" : material.unit;
}

function labourRateUnit(material) {
  return material.unit === "litre" ? "sq ft" : material.unit;
}

function coverageLabel(material) {
  const coveredUnit = material.unit === "litre" ? "sq ft" : material.unit;
  return `${formatValue(material.coverage)} ${coveredUnit} per ${material.unit}`;
}

function unsuitableReason(material, region) {
  if (!region) {
    return "Select a region first.";
  }
  if (region.type === "window" || region.type === "door") {
    return "Materials cannot be assigned to windows or doors.";
  }
  if (material.category === "railing" && region.type !== "railing") {
    return "Railing materials can only be assigned to railing regions.";
  }
  return "";
}

export default function DesignPage() {
  const { projectId } = useParams();
  const { user } = useAuth();
  const navigate = useNavigate();
  const [project, setProject] = useState(null);
  const [regions, setRegions] = useState([]);
  const [materials, setMaterials] = useState([]);
  const [versions, setVersions] = useState([]);
  const [selectedVersionId, setSelectedVersionId] = useState("");
  const [selectedRegionId, setSelectedRegionId] = useState("");
  const [newVersionName, setNewVersionName] = useState("");
  const [renameName, setRenameName] = useState("");
  const [category, setCategory] = useState("all");
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [actionError, setActionError] = useState("");
  const [previewError, setPreviewError] = useState("");
  const [previewVersionId, setPreviewVersionId] = useState("");
  const [previewRevision, setPreviewRevision] = useState(0);
  const [previewMode, setPreviewMode] = useState("");
  const [previewNotice, setPreviewNotice] = useState("");
  const [comparisonPosition, setComparisonPosition] = useState(50);
  const [useAiPreview, setUseAiPreview] = useState(false);
  const [aiConsent, setAiConsent] = useState(false);
  const [working, setWorking] = useState("");
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setLoadError("");
    setProject(null);
    setRegions([]);
    setMaterials([]);
    setVersions([]);
    setSelectedVersionId("");
    setSelectedRegionId("");
    setActionError("");
    setPreviewError("");
    setPreviewVersionId("");
    setPreviewRevision(0);
    setPreviewMode("");
    setPreviewNotice("");
    setUseAiPreview(false);
    setAiConsent(false);
    setComparisonPosition(50);
    setWorking("");
    Promise.all([
      api.get(`/api/projects/${projectId}`),
      api.get(`/api/projects/${projectId}/regions`),
      api.get("/api/materials"),
      api.get(`/api/projects/${projectId}/design-versions`),
    ])
      .then(([projectResponse, regionsResponse, materialsResponse, versionsResponse]) => {
        if (!active) {
          return;
        }
        const nextVersions = versionsResponse.data;
        setProject(projectResponse.data);
        setRegions(regionsResponse.data);
        setMaterials(materialsResponse.data);
        setVersions(nextVersions);
        setSelectedVersionId(nextVersions[0]?.id ?? "");
      })
      .catch((error) => {
        if (active) {
          setLoadError(
            getErrorMessage(error, "Unable to load materials and designs."),
          );
        }
      })
      .finally(() => {
        if (active) {
          setLoading(false);
        }
      });
    return () => {
      active = false;
    };
  }, [projectId, reloadKey]);

  const activeVersion = versions.find(
    (version) => version.id === selectedVersionId,
  );
  const selectedRegion = regions.find(
    (region) => region.id === selectedRegionId,
  );
  const activeAssignment = activeVersion?.assignments?.find(
    (assignment) => assignment.region_id === selectedRegionId,
  );
  const categories = [...new Set(materials.map((material) => material.category))];
  const visibleMaterials =
    category === "all"
      ? materials
      : materials.filter((material) => material.category === category);

  useEffect(() => {
    setRenameName(activeVersion?.name ?? "");
  }, [activeVersion?.id, activeVersion?.name]);

  function replaceVersion(updatedVersion) {
    setVersions((current) =>
      current.map((version) =>
        version.id === updatedVersion.id
          ? {
              ...version,
              ...updatedVersion,
              assignments:
                updatedVersion.assignments ?? version.assignments ?? [],
            }
          : version,
      ),
    );
  }

  async function createVersion(event) {
    event.preventDefault();
    const name = newVersionName.trim();
    if (!name || working) {
      return;
    }
    setActionError("");
    setWorking("version");
    try {
      const { data } = await api.post(
        `/api/projects/${projectId}/design-versions`,
        { name },
      );
      setVersions((current) => [...current, data]);
      setSelectedVersionId(data.id);
      setNewVersionName("");
    } catch (error) {
      setActionError(getErrorMessage(error, "Unable to create this version."));
    } finally {
      setWorking("");
    }
  }

  async function renameVersion(event) {
    event.preventDefault();
    const name = renameName.trim();
    if (!activeVersion || !name || working) {
      return;
    }
    setActionError("");
    setWorking("version");
    try {
      const { data } = await api.put(
        `/api/projects/${projectId}/design-versions/${activeVersion.id}`,
        { name },
      );
      replaceVersion(data);
    } catch (error) {
      setActionError(getErrorMessage(error, "Unable to rename this version."));
    } finally {
      setWorking("");
    }
  }

  async function deleteVersion() {
    if (
      !activeVersion ||
      working ||
      !window.confirm(`Delete "${activeVersion.name}" design version?`)
    ) {
      return;
    }
    setActionError("");
    setWorking("version");
    try {
      await api.delete(
        `/api/projects/${projectId}/design-versions/${activeVersion.id}`,
      );
      const remaining = versions.filter(
        (version) => version.id !== activeVersion.id,
      );
      setVersions(remaining);
      setSelectedVersionId(remaining[0]?.id ?? "");
    } catch (error) {
      setActionError(getErrorMessage(error, "Unable to delete this version."));
    } finally {
      setWorking("");
    }
  }

  async function assignMaterial(material) {
    if (!activeVersion || !selectedRegion || working) {
      return;
    }
    const reason = unsuitableReason(material, selectedRegion);
    if (reason) {
      return;
    }
    setActionError("");
    setWorking("assignment");
    const url = `/api/projects/${projectId}/design-versions/${activeVersion.id}/assignments`;
    try {
      const { data } = activeAssignment
        ? await api.put(`${url}/${selectedRegion.id}`, {
            material_id: material.id,
          })
        : await api.post(url, {
            region_id: selectedRegion.id,
            material_id: material.id,
          });
      setVersions((current) =>
        current.map((version) =>
          version.id === activeVersion.id
            ? {
                ...version,
                assignments: [
                  ...(version.assignments ?? []).filter(
                    (assignment) => assignment.region_id !== selectedRegion.id,
                  ),
                  data,
                ],
              }
            : version,
        ),
      );
      setPreviewError("");
      setPreviewVersionId("");
      setPreviewMode("");
      setPreviewNotice("");
    } catch (error) {
      setActionError(getErrorMessage(error, "Unable to assign this material."));
    } finally {
      setWorking("");
    }
  }

  async function removeAssignment() {
    if (!activeVersion || !selectedRegion || !activeAssignment || working) {
      return;
    }
    setActionError("");
    setWorking("assignment");
    try {
      await api.delete(
        `/api/projects/${projectId}/design-versions/${activeVersion.id}/assignments/${selectedRegion.id}`,
      );
      setVersions((current) =>
        current.map((version) =>
          version.id === activeVersion.id
            ? {
                ...version,
                assignments: (version.assignments ?? []).filter(
                  (assignment) => assignment.region_id !== selectedRegion.id,
                ),
              }
            : version,
        ),
      );
      setPreviewError("");
      setPreviewVersionId("");
      setPreviewMode("");
      setPreviewNotice("");
    } catch (error) {
      setActionError(getErrorMessage(error, "Unable to remove this assignment."));
    } finally {
      setWorking("");
    }
  }

  async function generatePreview() {
    if (!activeVersion || working) {
      return;
    }
    setPreviewError("");
    setPreviewVersionId("");
    setPreviewMode("");
    setPreviewNotice("");
    setWorking("preview");
    try {
      const { headers } = await api.post(
        `/api/projects/${projectId}/designs/${activeVersion.id}/preview`,
        {
          use_ai: useAiPreview,
          consent: useAiPreview && aiConsent,
        },
      );
      setPreviewVersionId(activeVersion.id);
      setPreviewMode(headers?.["x-preview-mode"] ?? "opencv");
      setPreviewNotice(headers?.["x-preview-notice"] ?? "");
      setPreviewRevision((current) => current + 1);
    } catch (error) {
      setPreviewError(getErrorMessage(error, "Unable to generate preview."));
    } finally {
      setWorking("");
    }
  }

  if (loading) {
    return (
      <main className="grid min-h-screen place-items-center">
        <p role="status" className="text-sm text-slate-600">
          Loading materials and designs…
        </p>
      </main>
    );
  }

  if (loadError) {
    return (
      <main className="min-h-screen bg-[#f7f8f5] px-5 py-10 text-slate-900">
        <section className="mx-auto max-w-3xl rounded-xl bg-white p-6">
          <p role="alert" className="text-sm text-rose-800">
            {loadError}
          </p>
          <button
            type="button"
            onClick={() => setReloadKey((current) => current + 1)}
            className="mt-4 rounded-lg border border-slate-300 px-3 py-2 text-sm font-medium hover:bg-slate-50"
          >
            Try again
          </button>
        </section>
      </main>
    );
  }

  return (
    <main className="min-h-screen bg-[#f7f8f5] text-slate-900">
      <div className="mx-auto w-full max-w-6xl px-5 py-6 sm:px-8 sm:py-8">
        <header className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-200 pb-5">
          <Link
            to="/dashboard"
            className="text-lg font-semibold tracking-tight text-emerald-950"
          >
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
            <Link
              to={`/projects/${projectId}/regions`}
              className="rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium hover:bg-slate-50"
            >
              Back to regions
            </Link>
          </div>
        </header>

        <section className="py-8">
          <Link
            to={`/projects/${projectId}/regions`}
            className="text-sm font-medium text-emerald-900 hover:underline"
          >
            ← Back to region editor
          </Link>
          <div className="mt-5">
            <p className="text-sm font-medium text-emerald-800">
              Project workspace
            </p>
            <h1 className="mt-1 text-3xl font-semibold tracking-tight text-slate-950">
              Materials &amp; design versions
            </h1>
            <p className="mt-2 text-sm text-slate-600">{project.name}</p>
          </div>

          {actionError && (
            <p
              role="alert"
              className="mt-5 rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-800"
            >
              {actionError}
            </p>
          )}

          <section
            aria-label="Design versions"
            className="mt-6 grid gap-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm lg:grid-cols-2"
          >
            <div className="space-y-3">
              <label
                htmlFor="current-design-version"
                className="block text-sm font-medium text-slate-700"
              >
                Current design version
              </label>
              <select
                id="current-design-version"
                value={selectedVersionId}
                onChange={(event) => {
                  setSelectedVersionId(event.target.value);
                  setPreviewError("");
                }}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm"
              >
                <option value="">Select a version</option>
                {versions.map((version) => (
                  <option key={version.id} value={version.id}>
                    {version.name}
                  </option>
                ))}
              </select>
              <form className="flex gap-2" onSubmit={createVersion}>
                <label className="sr-only" htmlFor="new-design-version-name">
                  New design version name
                </label>
                <input
                  id="new-design-version-name"
                  value={newVersionName}
                  onChange={(event) => setNewVersionName(event.target.value)}
                  maxLength={100}
                  placeholder="Name a new version"
                  className="min-w-0 flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
                <button
                  type="submit"
                  disabled={!newVersionName.trim() || working === "version"}
                  className="rounded-lg bg-emerald-950 px-3 py-2 text-sm font-semibold text-white hover:bg-emerald-900 disabled:opacity-50"
                >
                  Create version
                </button>
              </form>
            </div>
            <div className="space-y-3">
              <form className="space-y-2" onSubmit={renameVersion}>
                <label
                  htmlFor="rename-design-version"
                  className="block text-sm font-medium text-slate-700"
                >
                  Rename design version
                </label>
                <div className="flex gap-2">
                  <input
                    id="rename-design-version"
                    value={renameName}
                    onChange={(event) => setRenameName(event.target.value)}
                    maxLength={100}
                    disabled={!activeVersion}
                    className="min-w-0 flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm disabled:bg-slate-50"
                  />
                  <button
                    type="submit"
                    disabled={
                      !activeVersion ||
                      !renameName.trim() ||
                      renameName.trim() === activeVersion.name ||
                      working === "version"
                    }
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm font-medium hover:bg-slate-50 disabled:opacity-50"
                  >
                    Rename version
                  </button>
                </div>
              </form>
              <button
                type="button"
                onClick={deleteVersion}
                disabled={!activeVersion || working === "version"}
                className="rounded-lg px-3 py-2 text-sm font-medium text-rose-700 hover:bg-rose-50 disabled:opacity-50"
              >
                Delete version
              </button>
            </div>
          </section>

          <section className="mt-6 grid gap-5 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm lg:grid-cols-[minmax(15rem,0.8fr)_minmax(0,1.2fr)]">
            <div>
              <div className="flex flex-wrap items-center justify-between gap-3">
                <h2 className="text-lg font-semibold tracking-tight text-slate-950">
                  Selected materials
                </h2>
                {activeVersion && (
                  <Link
                    to={`/projects/${projectId}/designs/${activeVersion.id}/estimate`}
                    className="rounded-lg bg-emerald-950 px-3.5 py-2.5 text-sm font-semibold text-white hover:bg-emerald-900"
                  >
                    Estimate this design
                  </Link>
                )}
              </div>
              {activeVersion?.assignments?.length ? (
                <ul className="mt-3 divide-y divide-slate-100">
                  {activeVersion.assignments.map((assignment) => {
                    const region = regions.find(
                      (item) => item.id === assignment.region_id,
                    );
                    return (
                      <li
                        key={assignment.id ?? assignment.region_id}
                        className="flex items-center justify-between gap-3 py-3 first:pt-0 last:pb-0"
                      >
                        <div>
                          <p className="text-sm font-medium text-slate-900">
                            {assignment.material_name}
                          </p>
                          <p className="mt-1 text-xs text-slate-500">
                            {regionLabels[region?.type] ?? "Region"}
                          </p>
                        </div>
                        {assignment.colour && (
                          <span className="shrink-0 rounded-full bg-slate-100 px-2.5 py-1 text-xs text-slate-600">
                            {assignment.colour}
                          </span>
                        )}
                      </li>
                    );
                  })}
                </ul>
              ) : (
                <p className="mt-2 text-sm text-slate-600">
                  {activeVersion
                    ? "No materials assigned to this design version."
                    : "Select a design version to view its materials."}
                </p>
              )}
              <p className="mt-5 text-xs leading-5 text-slate-500">
                Conceptual preview, not a construction drawing
              </p>
            </div>

            <div className="min-w-0">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="text-lg font-semibold tracking-tight text-slate-950">
                    Renovation preview
                  </h2>
                  <p className="mt-1 text-sm text-slate-600">
                    Compare the original photo with your selected materials.
                  </p>
                </div>
                <button
                  type="button"
                  onClick={generatePreview}
                  disabled={
                    !activeVersion ||
                    Boolean(working) ||
                    (useAiPreview && !aiConsent)
                  }
                  className="rounded-lg bg-emerald-950 px-4 py-2.5 text-sm font-semibold text-white hover:bg-emerald-900 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  {working === "preview" ? "Generating preview…" : "Generate preview"}
                </button>
              </div>
              <div className="mt-4 space-y-3 rounded-xl bg-slate-50 p-3">
                <label className="flex items-center gap-2 text-sm font-medium text-slate-800">
                  <input
                    type="checkbox"
                    checked={useAiPreview}
                    onChange={(event) => {
                      setUseAiPreview(event.target.checked);
                      setAiConsent(false);
                    }}
                    className="accent-emerald-900"
                  />
                  Use optional AI preview
                </label>
                {useAiPreview && (
                  <div className="space-y-2">
                    <p className="text-xs leading-5 text-slate-600">
                      Your project photo will be sent to Cloudflare for AI
                      processing. AI previews are limited to three per day.
                    </p>
                    <label className="flex items-start gap-2 text-sm text-slate-700">
                      <input
                        type="checkbox"
                        checked={aiConsent}
                        onChange={(event) =>
                          setAiConsent(event.target.checked)
                        }
                        className="mt-1 accent-emerald-900"
                      />
                      I consent to sending my project photo to Cloudflare for
                      AI processing.
                    </label>
                  </div>
                )}
              </div>
              {working === "preview" && (
                <p role="status" className="mt-3 text-sm text-slate-600">
                  Generating preview…
                </p>
              )}
              {previewError && (
                <p
                  role="alert"
                  className="mt-3 rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-800"
                >
                  {previewError}
                </p>
              )}
              {previewNotice && (
                <p role="status" className="mt-3 text-sm text-amber-800">
                  {previewNotice}
                </p>
              )}
              {activeVersion && previewVersionId === activeVersion.id && (
                <div className="mt-4">
                  <p className="mb-2 text-sm font-medium text-emerald-900">
                    {previewMode === "ai"
                      ? "AI renovation preview"
                      : "Material preview"}
                  </p>
                  <div className="relative mx-auto max-w-4xl overflow-hidden rounded-xl bg-slate-100">
                    <img
                      src={`/api/projects/${projectId}/image`}
                      alt="Original exterior"
                      className="block h-auto max-h-[65vh] w-full object-contain"
                    />
                    <div
                      className="absolute inset-0 overflow-hidden"
                      style={{
                        clipPath: `inset(0 ${100 - comparisonPosition}% 0 0)`,
                      }}
                    >
                      <img
                        src={`/api/projects/${projectId}/designs/${activeVersion.id}/preview?revision=${previewRevision}`}
                        alt="Redesigned exterior"
                        className="h-full w-full object-contain"
                      />
                    </div>
                    <span className="absolute left-3 top-3 rounded-md bg-slate-950/75 px-2 py-1 text-xs font-medium text-white">
                      Original
                    </span>
                    <span className="absolute right-3 top-3 rounded-md bg-emerald-950/85 px-2 py-1 text-xs font-medium text-white">
                      Redesigned
                    </span>
                    <span
                      aria-hidden="true"
                      className="absolute bottom-0 top-0 w-0.5 bg-white shadow"
                      style={{ left: `${comparisonPosition}%` }}
                    />
                  </div>
                  <label
                    htmlFor="before-after-comparison"
                    className="mb-1 mt-3 block text-sm font-medium text-slate-700"
                  >
                    Before and after comparison
                  </label>
                  <input
                    id="before-after-comparison"
                    type="range"
                    min="0"
                    max="100"
                    value={comparisonPosition}
                    onChange={(event) =>
                      setComparisonPosition(Number(event.target.value))
                    }
                    className="w-full accent-emerald-900"
                  />
                </div>
              )}
            </div>
          </section>

          <section className="mt-6 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label
                  htmlFor="selected-design-region"
                  className="mb-2 block text-sm font-medium text-slate-700"
                >
                  Select a region
                </label>
                <select
                  id="selected-design-region"
                  value={selectedRegionId}
                  onChange={(event) => setSelectedRegionId(event.target.value)}
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm"
                >
                  <option value="">Choose a saved region</option>
                  {regions.map((region) => (
                    <option key={region.id} value={region.id}>
                      {regionLabels[region.type] ?? region.type}
                    </option>
                  ))}
                </select>
              </div>
              <div className="rounded-xl bg-slate-50 px-4 py-3">
                {activeAssignment ? (
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <p className="text-sm text-slate-700">
                      Assigned to {regionLabels[selectedRegion?.type] ?? "region"}:{" "}
                      <span className="font-semibold text-slate-950">
                        {activeAssignment.material_name}
                      </span>
                    </p>
                    <button
                      type="button"
                      onClick={removeAssignment}
                      disabled={working === "assignment"}
                      className="text-sm font-medium text-rose-700 hover:underline disabled:opacity-50"
                    >
                      Remove assignment from{" "}
                      {regionLabels[selectedRegion?.type] ?? "region"}
                    </button>
                  </div>
                ) : (
                  <p className="text-sm text-slate-600">
                    {selectedRegion
                      ? "Choose a suitable material below for this region."
                      : "Select a region to view its material assignment."}
                  </p>
                )}
              </div>
            </div>
          </section>

          <section className="mt-8">
            <div className="flex flex-wrap items-end justify-between gap-4">
              <div>
                <h2 className="text-xl font-semibold tracking-tight text-slate-950">
                  Material catalogue
                </h2>
                <p className="mt-1 text-sm text-slate-600">
                  Demo values · indicative rates, not live supplier quotes.
                </p>
              </div>
              <div>
                <label
                  htmlFor="material-category-filter"
                  className="mb-1 block text-xs font-medium text-slate-600"
                >
                  Category
                </label>
                <select
                  id="material-category-filter"
                  aria-label="Filter materials by category"
                  value={category}
                  onChange={(event) => setCategory(event.target.value)}
                  className="min-w-44 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                >
                  <option value="all">All categories</option>
                  {categories.map((value) => (
                    <option key={value} value={value}>
                      {categoryLabel(value)}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {!activeVersion && (
              <p className="mt-4 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-950">
                Create or select a design version before assigning materials.
              </p>
            )}
            {regions.length === 0 && (
              <p className="mt-4 rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm text-slate-600">
                Add a region in the region editor before assigning materials.
              </p>
            )}
            <div className="mt-4 grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
              {visibleMaterials.map((material) => {
                const reason = unsuitableReason(material, selectedRegion);
                const isAssigned =
                  activeAssignment?.material_id === material.id;
                const disabled =
                  !activeVersion ||
                  !selectedRegion ||
                  Boolean(reason) ||
                  Boolean(working) ||
                  isAssigned;
                const buttonText = activeAssignment
                  ? `Change to ${material.name}`
                  : `Assign ${material.name}`;
                return (
                  <article
                    key={material.id}
                    className="flex flex-col rounded-2xl border border-slate-200 bg-white p-5 shadow-sm"
                  >
                    <div className="flex items-start gap-3">
                      <span
                        role="img"
                        aria-label={
                          material.colour
                            ? `Colour: ${material.colour}`
                            : "No material colour"
                        }
                        className="mt-0.5 size-10 shrink-0 rounded-xl border border-slate-200"
                        style={{
                          backgroundColor: material.colour ?? "#e2e8f0",
                        }}
                      />
                      <div className="min-w-0">
                        <p className="text-xs font-medium uppercase tracking-wide text-emerald-800">
                          {categoryLabel(material.category)}
                        </p>
                        <h3 className="mt-1 text-base font-semibold text-slate-950">
                          {material.name}
                        </h3>
                      </div>
                    </div>
                    <p className="mt-3 min-h-10 text-sm leading-5 text-slate-600">
                      {material.description}
                    </p>
                    <dl className="mt-4 space-y-2 border-t border-slate-100 pt-4 text-sm">
                      <div className="flex justify-between gap-3">
                        <dt className="text-slate-500">Demo material rate</dt>
                        <dd className="text-right font-medium text-slate-900">
                          {formatValue(material.material_rate)} /{" "}
                          {materialRateUnit(material)}
                        </dd>
                      </div>
                      <div className="flex justify-between gap-3">
                        <dt className="text-slate-500">Demo labour rate</dt>
                        <dd className="text-right font-medium text-slate-900">
                          {formatValue(material.labour_rate)} /{" "}
                          {labourRateUnit(material)}
                        </dd>
                      </div>
                      <div className="flex justify-between gap-3">
                        <dt className="text-slate-500">Coverage</dt>
                        <dd className="text-right font-medium text-slate-900">
                          {coverageLabel(material)}
                        </dd>
                      </div>
                    </dl>
                    <button
                      type="button"
                      onClick={() => assignMaterial(material)}
                      disabled={disabled}
                      title={reason || undefined}
                      aria-label={
                        isAssigned ? `Assigned ${material.name}` : buttonText
                      }
                      className="mt-5 rounded-lg bg-emerald-950 px-3 py-2.5 text-sm font-semibold text-white hover:bg-emerald-900 disabled:cursor-not-allowed disabled:bg-slate-300"
                    >
                      {isAssigned ? "Assigned" : buttonText}
                    </button>
                    {reason && selectedRegion && (
                      <p className="mt-2 text-xs text-slate-500">{reason}</p>
                    )}
                  </article>
                );
              })}
            </div>
            {visibleMaterials.length === 0 && (
              <p className="mt-4 rounded-xl border border-dashed border-slate-300 bg-white p-6 text-center text-sm text-slate-600">
                No materials found in this category.
              </p>
            )}
          </section>
        </section>
      </div>
    </main>
  );
}
