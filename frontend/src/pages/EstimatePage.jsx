import { useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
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

const methodLabels = {
  user_measured: "User measured",
  reference_based: "Reference based",
  assumption_based: "Assumption based",
  manual_correction: "Manual correction",
};

const currency = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

function getErrorMessage(error, fallback) {
  const detail = error.response?.data?.detail;
  return typeof detail === "string" ? detail : error.message || fallback;
}

function formatNumber(value, maximumFractionDigits = 2) {
  const number = Number(value);
  return Number.isFinite(number)
    ? number.toLocaleString("en-IN", { maximumFractionDigits })
    : "—";
}

function isPositive(value) {
  return value !== "" && Number.isFinite(Number(value)) && Number(value) > 0;
}

function isNonNegative(value) {
  return value !== "" && Number.isFinite(Number(value)) && Number(value) >= 0;
}

function isLinearUnit(unit) {
  return ["running ft", "linear ft", "ft"].includes(unit?.toLowerCase());
}

function regionLabel(region) {
  return regionLabels[region?.type] ?? region?.type ?? "Region";
}

function assignmentDefaults(assignment) {
  return {
    coverage: String(assignment.coverage ?? ""),
    material_rate: String(assignment.material_rate ?? ""),
    labour_rate: String(assignment.labour_rate ?? ""),
    wastage_percentage: String(assignment.wastage_percentage ?? "0"),
    coats: "1",
  };
}

export default function EstimatePage() {
  const { projectId, designId } = useParams();
  const { user } = useAuth();
  const [project, setProject] = useState(null);
  const [regions, setRegions] = useState([]);
  const [design, setDesign] = useState(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [estimateError, setEstimateError] = useState("");
  const [working, setWorking] = useState(false);
  const [measurements, setMeasurements] = useState({});
  const [assignmentEdits, setAssignmentEdits] = useState({});
  const [assumeDoorWidth, setAssumeDoorWidth] = useState(false);
  const [imageSize, setImageSize] = useState(null);
  const [imageError, setImageError] = useState("");
  const [reportError, setReportError] = useState("");
  const [downloadingReport, setDownloadingReport] = useState(false);
  const [drawingReference, setDrawingReference] = useState(false);
  const [referenceLine, setReferenceLine] = useState([]);
  const [referenceRealFeet, setReferenceRealFeet] = useState("");
  const [referencePlane, setReferencePlane] = useState("Front wall");
  const [referenceTargets, setReferenceTargets] = useState([]);
  const [estimate, setEstimate] = useState(null);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setLoadError("");
    setEstimateError("");
    setReportError("");
    setEstimate(null);
    setWorking(false);
    setDownloadingReport(false);
    setProject(null);
    setRegions([]);
    setDesign(null);
    setMeasurements({});
    setAssignmentEdits({});
    setAssumeDoorWidth(false);
    setImageSize(null);
    setImageError("");
    setDrawingReference(false);
    setReferenceLine([]);
    setReferenceRealFeet("");
    setReferencePlane("Front wall");
    setReferenceTargets([]);
    Promise.all([
      api.get(`/api/projects/${projectId}`),
      api.get(`/api/projects/${projectId}/regions`),
      api.get(`/api/projects/${projectId}/design-versions/${designId}`),
    ])
      .then(([projectResponse, regionsResponse, designResponse]) => {
        if (!active) {
          return;
        }
        setProject(projectResponse.data);
        setRegions(regionsResponse.data);
        setDesign(designResponse.data);
        setAssignmentEdits(
          Object.fromEntries(
            (designResponse.data.assignments ?? []).map((assignment) => [
              assignment.region_id,
              assignmentDefaults(assignment),
            ]),
          ),
        );
      })
      .catch((error) => {
        if (active) {
          setLoadError(
            getErrorMessage(error, "Unable to load this design estimate."),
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
  }, [designId, projectId]);

  const assignments = design?.assignments ?? [];
  const assignmentsByRegion = useMemo(
    () => new Map(assignments.map((assignment) => [assignment.region_id, assignment])),
    [assignments],
  );
  const referencePixelLength =
    referenceLine.length === 2
      ? Number(
          Math.hypot(
            referenceLine[1].x - referenceLine[0].x,
            referenceLine[1].y - referenceLine[0].y,
          ).toFixed(2),
        )
      : 0;

  function updateMeasurement(regionId, field, value) {
    setEstimate(null);
    setEstimateError("");
    setMeasurements((current) => ({
      ...current,
      [regionId]: { ...current[regionId], [field]: value },
    }));
  }

  function updateAssignment(regionId, field, value) {
    setEstimate(null);
    setEstimateError("");
    setAssignmentEdits((current) => ({
      ...current,
      [regionId]: { ...current[regionId], [field]: value },
    }));
  }

  function toggleReferenceTarget(regionId) {
    setEstimate(null);
    setEstimateError("");
    setReferenceTargets((current) =>
      current.includes(regionId)
        ? current.filter((id) => id !== regionId)
        : [...current, regionId],
    );
  }

  function placeReferencePoint(event) {
    if (!drawingReference || !imageSize) {
      return;
    }
    const bounds = event.currentTarget.getBoundingClientRect();
    if (bounds.width <= 0 || bounds.height <= 0) {
      setEstimateError("The photo is not ready for reference marking.");
      return;
    }
    const point = {
      x: Math.max(
        0,
        Math.min(
          imageSize.width,
          ((event.clientX - bounds.left) / bounds.width) * imageSize.width,
        ),
      ),
      y: Math.max(
        0,
        Math.min(
          imageSize.height,
          ((event.clientY - bounds.top) / bounds.height) * imageSize.height,
        ),
      ),
    };
    setEstimate(null);
    setEstimateError("");
    const next =
      referenceLine.length >= 2 ? [point] : [...referenceLine, point];
    setReferenceLine(next);
    if (next.length === 2) {
      setDrawingReference(false);
    }
  }

  function startDrawingReference() {
    setReferenceLine([]);
    setReferenceTargets([]);
    setEstimate(null);
    setEstimateError("");
    setDrawingReference(true);
  }

  function validateAndBuildRequest() {
    if (assignments.length === 0) {
      return {
        error: "Assign at least one material before calculating an estimate.",
      };
    }
    const selectedTargets = new Set(referenceTargets);
    if (
      selectedTargets.size > 0 &&
      (referencePixelLength <= 0 ||
        !isPositive(referenceRealFeet) ||
        !referencePlane.trim())
    ) {
      return {
        error:
          "Draw a reference line, enter its real length, and name its plane before using it.",
      };
    }

    for (const region of regions) {
      const draft = measurements[region.id] ?? {};
      for (const field of ["width_ft", "height_ft", "length_ft", "perimeter_ft"]) {
        if (draft[field] !== undefined && !isPositive(draft[field])) {
          return {
            error: `${regionLabel(region)} ${field.replaceAll("_", " ")} must be greater than zero.`,
          };
        }
      }
    }

    for (const assignment of assignments) {
      const region = regions.find((item) => item.id === assignment.region_id);
      if (!region || selectedTargets.has(region.id)) {
        continue;
      }
      const draft = measurements[region.id] ?? {};
      const measuredArea =
        isPositive(draft.width_ft) && isPositive(draft.height_ft);
      const measuredPillar =
        isPositive(draft.height_ft) &&
        (isPositive(draft.perimeter_ft) ||
          (isPositive(draft.width_ft) && isPositive(draft.length_ft)));
      const measuredQuantity = isLinearUnit(assignment.unit)
        ? isPositive(draft.length_ft)
        : region.type === "pillar"
          ? measuredPillar
          : measuredArea;
      if (!measuredQuantity) {
        return {
          error: `Add dimensions or choose the reference for ${regionLabel(region)}.`,
        };
      }
    }

    for (const assignment of assignments) {
      const edit = assignmentEdits[assignment.region_id] ?? {};
      if (
        !isPositive(edit.coverage) ||
        !isNonNegative(edit.material_rate) ||
        !isNonNegative(edit.labour_rate) ||
        !isNonNegative(edit.wastage_percentage) ||
        !Number.isInteger(Number(edit.coats)) ||
        Number(edit.coats) < 1
      ) {
        const region = regions.find(
          (item) => item.id === assignment.region_id,
        );
        return {
          error: `Enter valid positive coverage and coats, and non-negative rates and wastage for ${regionLabel(region)}.`,
        };
      }
    }

    const estimateMeasurements = regions.flatMap((region) => {
      if (selectedTargets.has(region.id)) {
        return [
          {
            region_id: region.id,
            method: "reference_based",
            plane: referencePlane.trim(),
          },
        ];
      }
      const draft = measurements[region.id] ?? {};
      const dimensions = {};
      for (const field of ["width_ft", "height_ft", "length_ft", "perimeter_ft"]) {
        if (draft[field] !== undefined && draft[field] !== "") {
          dimensions[field] = draft[field];
        }
      }
      if (draft.method === "manual_correction") {
        dimensions.method = draft.method;
      }
      return Object.keys(dimensions).length
        ? [{ region_id: region.id, ...dimensions }]
        : [];
    });
    const request = {
      measurements: estimateMeasurements,
      assume_door_width: assumeDoorWidth,
      assignment_overrides: assignments.map((assignment) => {
        const edit = assignmentEdits[assignment.region_id];
        return {
          region_id: assignment.region_id,
          coverage: edit.coverage,
          material_rate: edit.material_rate,
          labour_rate: edit.labour_rate,
          wastage_percentage: edit.wastage_percentage,
          coats: Number(edit.coats),
        };
      }),
    };
    if (selectedTargets.size > 0) {
      request.reference = {
        pixel_length: referencePixelLength,
        real_feet: referenceRealFeet,
        plane: referencePlane.trim(),
      };
    }
    return { request };
  }

  async function recalculate(event) {
    event.preventDefault();
    setEstimate(null);
    setEstimateError("");
    setReportError("");
    const result = validateAndBuildRequest();
    if (result.error) {
      setEstimateError(result.error);
      return;
    }
    setWorking(true);
    try {
      const { data } = await api.post(
        `/api/projects/${projectId}/designs/${designId}/estimate`,
        result.request,
      );
      setEstimate(data);
    } catch (error) {
      setEstimateError(
        getErrorMessage(error, "Unable to calculate this estimate."),
      );
    } finally {
      setWorking(false);
    }
  }

  async function downloadReport() {
    setDownloadingReport(true);
    setReportError("");
    try {
      const { data } = await api.get(
        `/api/projects/${projectId}/designs/${designId}/report`,
        { responseType: "blob" },
      );
      const downloadUrl = URL.createObjectURL(data);
      const link = document.createElement("a");
      link.href = downloadUrl;
      link.download = "elevateiq-report.pdf";
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(downloadUrl);
    } catch (error) {
      let message = getErrorMessage(
        error,
        "Unable to download the PDF report.",
      );
      if (error.response?.data instanceof Blob) {
        try {
          const response = JSON.parse(await error.response.data.text());
          if (typeof response.detail === "string") {
            message = response.detail;
          }
        } catch (parseError) {
          if (!(parseError instanceof SyntaxError)) {
            message = getErrorMessage(parseError, message);
          }
        }
      }
      setReportError(message);
    } finally {
      setDownloadingReport(false);
    }
  }

  if (loading) {
    return (
      <main className="grid min-h-screen place-items-center">
        <p role="status" className="text-sm text-slate-600">
          Loading estimate…
        </p>
      </main>
    );
  }

  if (loadError) {
    return (
      <main className="min-h-screen bg-[#f7f8f5] px-5 py-10 text-slate-900">
        <p role="alert" className="mx-auto max-w-3xl rounded-xl bg-rose-50 p-4 text-rose-800">
          {loadError}
        </p>
      </main>
    );
  }

  const hasAssumedDoor = estimate?.lines?.some(
    (line) => line.measurement_method === "assumption_based",
  );

  return (
    <main className="min-h-screen bg-[#f7f8f5] text-slate-900">
      <div className="mx-auto w-full max-w-7xl px-5 py-6 sm:px-8 sm:py-8">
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
            <Link
              to={`/projects/${projectId}/design`}
              className="rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium hover:bg-slate-50"
            >
              Back to design
            </Link>
          </div>
        </header>

        <section className="py-8">
          <Link
            to={`/projects/${projectId}/design`}
            className="text-sm font-medium text-emerald-900 hover:underline"
          >
            ← Back to materials and design
          </Link>
          <div className="mt-5">
            <p className="text-sm font-medium text-emerald-800">
              {project.name} · {design.name}
            </p>
            <h1 className="mt-1 text-3xl font-semibold tracking-tight text-slate-950">
              Project estimate
            </h1>
            <p className="mt-2 max-w-3xl text-sm leading-6 text-slate-600">
              Enter region dimensions or calibrate selected regions from a
              reference line. Rates and quantities can be adjusted for this
              design before recalculating.
            </p>
          </div>

          {assignments.length === 0 && (
            <p className="mt-6 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-950">
              Assign at least one material on the design page before calculating
              an estimate.
            </p>
          )}

          <form onSubmit={recalculate} className="mt-6 space-y-6">
            {estimateError && (
              <p
                role="alert"
                className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-800"
              >
                {estimateError}
              </p>
            )}

            <section
              aria-label="Region measurements"
              className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6"
            >
              <h2 className="text-lg font-semibold text-slate-950">
                Region measurements
              </h2>
              <p className="mt-1 text-sm text-slate-600">
                Enter width and height for an area, or length for a linear
                region. Use the marked reference only for regions on its plane.
              </p>

              <div className="mt-5 grid gap-5 lg:grid-cols-[minmax(0,1.15fr)_minmax(18rem,0.85fr)]">
                <div>
                  <div
                    data-testid="reference-canvas"
                    role="group"
                    onClick={placeReferencePoint}
                    className={`relative overflow-hidden rounded-xl border bg-slate-100 ${
                      drawingReference
                        ? "cursor-crosshair border-emerald-700"
                        : "border-slate-200"
                    }`}
                    aria-label="House photo reference line canvas"
                  >
                    <img
                      src={`/api/projects/${projectId}/image`}
                      alt="Reference measurement background"
                      onLoad={(event) =>
                        setImageSize({
                          width: event.currentTarget.naturalWidth,
                          height: event.currentTarget.naturalHeight,
                        })
                      }
                      onError={() =>
                        setImageError(
                          "The house photo could not be loaded; enter dimensions manually.",
                        )
                      }
                      className="block h-auto w-full"
                    />
                    {imageSize && (
                      <svg
                        aria-hidden="true"
                        viewBox={`0 0 ${imageSize.width} ${imageSize.height}`}
                        preserveAspectRatio="none"
                        className="pointer-events-none absolute inset-0 h-full w-full"
                      >
                        {referenceLine.length > 0 && (
                          <circle
                            cx={referenceLine[0].x}
                            cy={referenceLine[0].y}
                            r={Math.max(imageSize.width, imageSize.height) / 100}
                            fill="#f97316"
                          />
                        )}
                        {referenceLine.length === 2 && (
                          <>
                            <line
                              x1={referenceLine[0].x}
                              y1={referenceLine[0].y}
                              x2={referenceLine[1].x}
                              y2={referenceLine[1].y}
                              stroke="#f97316"
                              strokeWidth={Math.max(
                                imageSize.width,
                                imageSize.height,
                              ) / 250}
                            />
                            <circle
                              cx={referenceLine[1].x}
                              cy={referenceLine[1].y}
                              r={Math.max(imageSize.width, imageSize.height) / 100}
                              fill="#f97316"
                            />
                          </>
                        )}
                      </svg>
                    )}
                  </div>
                  {imageError && (
                    <p className="mt-2 text-xs text-amber-800">{imageError}</p>
                  )}
                  <div className="mt-3 flex flex-wrap gap-2">
                    <button
                      type="button"
                      onClick={startDrawingReference}
                      disabled={!imageSize}
                      className="rounded-lg bg-emerald-950 px-3.5 py-2.5 text-sm font-semibold text-white hover:bg-emerald-900 disabled:cursor-not-allowed disabled:opacity-50"
                    >
                      Draw reference line
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setReferenceLine([]);
                        setReferenceTargets([]);
                        setDrawingReference(false);
                        setEstimate(null);
                        setEstimateError("");
                      }}
                      disabled={referenceLine.length === 0}
                      className="rounded-lg border border-slate-300 bg-white px-3.5 py-2.5 text-sm font-medium disabled:opacity-50"
                    >
                      Clear line
                    </button>
                  </div>
                  {drawingReference && (
                    <p role="status" className="mt-2 text-sm text-emerald-800">
                      Click two points along a known real-world distance.
                    </p>
                  )}
                  {referencePixelLength > 0 && (
                    <p className="mt-2 text-sm font-medium text-slate-700">
                      Reference pixel length:{" "}
                      {formatNumber(referencePixelLength)} px
                    </p>
                  )}
                </div>

                <div className="space-y-4">
                  <div>
                    <label
                      htmlFor="reference-real-length"
                      className="mb-1 block text-sm font-medium text-slate-700"
                    >
                      Reference real length (ft)
                    </label>
                    <input
                      id="reference-real-length"
                      type="number"
                      min="0"
                      step="any"
                      value={referenceRealFeet}
                      onChange={(event) => {
                        setReferenceRealFeet(event.target.value);
                        setEstimate(null);
                        setEstimateError("");
                      }}
                      className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                    />
                  </div>
                  <div>
                    <label
                      htmlFor="reference-plane"
                      className="mb-1 block text-sm font-medium text-slate-700"
                    >
                      Reference plane
                    </label>
                    <input
                      id="reference-plane"
                      value={referencePlane}
                      onChange={(event) => {
                        setReferencePlane(event.target.value);
                        setEstimate(null);
                        setEstimateError("");
                      }}
                      maxLength={100}
                      className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                    />
                  </div>
                  <fieldset className="space-y-2">
                    <legend className="text-sm font-medium text-slate-700">
                      Apply reference to chosen regions
                    </legend>
                    {regions.map((region) => (
                      <label
                        key={region.id}
                        className="flex items-center gap-2 text-sm text-slate-700"
                      >
                        <input
                          type="checkbox"
                          checked={referenceTargets.includes(region.id)}
                          onChange={() => toggleReferenceTarget(region.id)}
                          disabled={referencePixelLength <= 0}
                          className="size-4 accent-emerald-800"
                        />
                        Use reference for {regionLabel(region)}
                      </label>
                    ))}
                  </fieldset>
                </div>
              </div>

              <div className="mt-6 space-y-4">
                {regions.map((region) => {
                  const draft = measurements[region.id] ?? {};
                  const assignment = assignmentsByRegion.get(region.id);
                  const usingReference = referenceTargets.includes(region.id);
                  return (
                    <fieldset
                      key={region.id}
                      className="rounded-xl border border-slate-200 p-4"
                    >
                      <legend className="px-1 text-sm font-semibold text-slate-900">
                        {regionLabel(region)}
                        {assignment ? ` · ${assignment.material_name}` : ""}
                      </legend>
                      {usingReference ? (
                        <p className="text-sm text-emerald-800">
                          Reference based · {referencePlane || "Unnamed plane"}
                        </p>
                      ) : (
                        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
                          <div>
                            <label
                              htmlFor={`${region.id}-measurement-method`}
                              className="mb-1 block text-xs font-medium text-slate-600"
                            >
                              Measurement method
                            </label>
                            <select
                              id={`${region.id}-measurement-method`}
                              value={draft.method ?? "user_measured"}
                              onChange={(event) =>
                                updateMeasurement(
                                  region.id,
                                  "method",
                                  event.target.value,
                                )
                              }
                              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                            >
                              <option value="user_measured">
                                User measured
                              </option>
                              <option value="manual_correction">
                                Manual correction
                              </option>
                            </select>
                          </div>
                          {[
                            ["width_ft", "Width (ft)"],
                            ["height_ft", "Height (ft)"],
                            ["length_ft", "Length (ft)"],
                            ["perimeter_ft", "Exposed perimeter (ft)"],
                          ].map(([field, label]) => (
                            <div key={field}>
                              <label
                                htmlFor={`${region.id}-${field}`}
                                className="mb-1 block text-xs font-medium text-slate-600"
                              >
                                {label}
                              </label>
                              <input
                                id={`${region.id}-${field}`}
                                type="number"
                                min="0"
                                step="any"
                                value={draft[field] ?? ""}
                                onChange={(event) =>
                                  updateMeasurement(
                                    region.id,
                                    field,
                                    event.target.value,
                                  )
                                }
                                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                              />
                            </div>
                          ))}
                        </div>
                      )}
                      {assignment && (
                        <div className="mt-4 grid gap-3 border-t border-slate-100 pt-4 sm:grid-cols-2 lg:grid-cols-5">
                          {[
                            ["coverage", "Coverage"],
                            ["material_rate", "Material rate (₹)"],
                            ["labour_rate", "Labour rate (₹)"],
                            ["wastage_percentage", "Wastage (%)"],
                            ["coats", "Coats"],
                          ].map(([field, label]) => (
                            <div key={field}>
                              <label
                                htmlFor={`${region.id}-${field}`}
                                className="mb-1 block text-xs font-medium text-slate-600"
                              >
                                {label}
                              </label>
                              <input
                                id={`${region.id}-${field}`}
                                type="number"
                                min={field === "coats" ? "1" : "0"}
                                step={field === "coats" ? "1" : "any"}
                                value={
                                  assignmentEdits[region.id]?.[field] ?? ""
                                }
                                onChange={(event) =>
                                  updateAssignment(
                                    region.id,
                                    field,
                                    event.target.value,
                                  )
                                }
                                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                              />
                            </div>
                          ))}
                        </div>
                      )}
                    </fieldset>
                  );
                })}
                {regions.length === 0 && (
                  <p className="rounded-lg bg-slate-50 px-4 py-3 text-sm text-slate-600">
                    No marked regions are available. Add regions before
                    estimating this design.
                  </p>
                )}
              </div>

              <label className="mt-5 flex items-start gap-2 text-sm text-slate-700">
                <input
                  type="checkbox"
                  checked={assumeDoorWidth}
                  onChange={(event) => {
                    setAssumeDoorWidth(event.target.checked);
                    setEstimate(null);
                    setEstimateError("");
                  }}
                  className="mt-0.5 size-4 accent-emerald-800"
                />
                Assume a 3 ft door width when a door width is not measured
              </label>
              <button
                type="submit"
                disabled={working || assignments.length === 0}
                className="mt-5 rounded-lg bg-emerald-950 px-5 py-3 text-sm font-semibold text-white hover:bg-emerald-900 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {working ? "Recalculating…" : "Recalculate estimate"}
              </button>
            </section>
          </form>

          {estimate && (
            <section className="mt-6 space-y-6" aria-label="Estimate results">
              <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
                <div className="border-b border-slate-200 px-5 py-4 sm:px-6">
                  <h2 className="text-lg font-semibold text-slate-950">
                    Detailed estimate
                  </h2>
                  <div className="mt-3 flex flex-wrap items-center gap-3">
                    <button
                      type="button"
                      onClick={downloadReport}
                      disabled={downloadingReport}
                      className="rounded-lg bg-emerald-950 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-900 disabled:cursor-not-allowed disabled:opacity-50"
                    >
                      {downloadingReport
                        ? "Preparing report…"
                        : "Download PDF report"}
                    </button>
                    {reportError && (
                      <p role="alert" className="text-sm text-rose-800">
                        {reportError}
                      </p>
                    )}
                  </div>
                </div>
                <div className="overflow-x-auto">
                  <table
                    aria-label="Estimate details"
                    className="min-w-full divide-y divide-slate-200 text-left text-sm"
                  >
                    <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-600">
                      <tr>
                        <th className="px-4 py-3">Region / material</th>
                        <th className="px-4 py-3">Method</th>
                        <th className="px-4 py-3 text-right">Area (sq ft)</th>
                        <th className="px-4 py-3 text-right">Length (ft)</th>
                        <th className="px-4 py-3 text-right">Quantity</th>
                        <th className="px-4 py-3 text-right">Material rate</th>
                        <th className="px-4 py-3 text-right">Labour rate</th>
                        <th className="px-4 py-3 text-right">Material cost</th>
                        <th className="px-4 py-3 text-right">Labour cost</th>
                        <th className="px-4 py-3 text-right">Total</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {estimate.lines.map((line) => {
                        const region = regions.find(
                          (item) => item.id === line.region_id,
                        );
                        return (
                          <tr key={line.region_id}>
                            <td className="px-4 py-3">
                              <p className="font-medium text-slate-900">
                                {regionLabel(region)}
                              </p>
                              <p className="mt-1 text-xs text-slate-500">
                                {line.material_name}
                              </p>
                            </td>
                            <td className="px-4 py-3 text-slate-700">
                              {methodLabels[line.measurement_method] ??
                                line.measurement_method}
                            </td>
                            <td className="px-4 py-3 text-right tabular-nums">
                              {formatNumber(line.area_sqft)}
                            </td>
                            <td className="px-4 py-3 text-right tabular-nums">
                              {formatNumber(line.length_ft)}
                            </td>
                            <td className="px-4 py-3 text-right tabular-nums">
                              {formatNumber(line.quantity, 3)} {line.unit}
                            </td>
                            <td className="px-4 py-3 text-right tabular-nums">
                              {currency.format(Number(line.material_rate))} /{" "}
                              {line.material_rate_unit}
                            </td>
                            <td className="px-4 py-3 text-right tabular-nums">
                              {currency.format(Number(line.labour_rate))} /{" "}
                              {["paint", "tile"].includes(line.category)
                                ? "sq ft"
                                : line.unit}
                            </td>
                            <td className="px-4 py-3 text-right tabular-nums">
                              {currency.format(Number(line.material_cost))}
                            </td>
                            <td className="px-4 py-3 text-right tabular-nums">
                              {currency.format(Number(line.labour_cost))}
                            </td>
                            <td className="px-4 py-3 text-right font-semibold tabular-nums">
                              {currency.format(Number(line.total_cost))}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>

              <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(18rem,0.7fr)]">
                <section
                  aria-label="Estimate assumptions"
                  className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm"
                >
                  <h2 className="text-lg font-semibold text-slate-950">
                    Assumptions
                  </h2>
                  <ul className="mt-3 list-inside list-disc space-y-2 text-sm leading-6 text-slate-600">
                    <li>
                      {hasAssumedDoor
                        ? "The 3 ft door width assumption was applied where no width was entered."
                        : "The optional 3 ft door width assumption is used only when selected and a width is missing."}
                    </li>
                    <li>
                      A reference scale is applied only to selected regions on
                      the named plane.
                    </li>
                    <li>
                      Net wall area subtracts overlapping windows, doors,
                      balconies, pillars, parapets, and gates once.
                    </li>
                    <li>
                      Paint uses coats, coverage, and wastage; tile counts round
                      up and material cost uses the purchased tile area.
                    </li>
                    <li>
                      Rates are indicative and may differ from final supplier
                      and contractor quotes.
                    </li>
                  </ul>
                </section>
                <section
                  aria-label="Estimate totals"
                  className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm"
                >
                  <h2 className="text-lg font-semibold text-slate-950">
                    Category totals
                  </h2>
                  <dl className="mt-3 divide-y divide-slate-100">
                    {Object.entries(estimate.category_totals).map(
                      ([name, total]) => (
                        <div
                          key={name}
                          className="flex items-center justify-between gap-3 py-2 text-sm"
                        >
                          <dt className="capitalize text-slate-600">
                            {name.replaceAll("_", " ")}
                          </dt>
                          <dd className="font-medium tabular-nums text-slate-900">
                            {currency.format(Number(total))}
                          </dd>
                        </div>
                      ),
                    )}
                  </dl>
                  <div className="mt-4 flex items-center justify-between gap-3 border-t border-slate-200 pt-4">
                    <h3 className="font-semibold text-slate-950">
                      Grand total
                    </h3>
                    <p className="text-xl font-bold tabular-nums text-emerald-950">
                      {currency.format(Number(estimate.grand_total))}
                    </p>
                  </div>
                </section>
              </div>
            </section>
          )}
        </section>
      </div>
    </main>
  );
}
