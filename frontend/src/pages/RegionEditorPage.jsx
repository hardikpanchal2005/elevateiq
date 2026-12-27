import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Circle, Image as CanvasImage, Layer, Line, Stage } from "react-konva";
import api from "../api.js";
import { useAuth } from "../auth/AuthContext.jsx";
import {
  displayToImagePoint,
  imageToDisplayPoint,
} from "../utils/regionCoordinates.js";

const regionTypes = [
  { value: "main_wall", label: "Main wall", color: "#0f766e" },
  { value: "window", label: "Window", color: "#2563eb" },
  { value: "door", label: "Door", color: "#c2410c" },
  { value: "balcony", label: "Balcony", color: "#7c3aed" },
  { value: "pillar", label: "Pillar", color: "#be123c" },
  { value: "parapet", label: "Parapet", color: "#4d7c0f" },
  { value: "gate", label: "Gate", color: "#a16207" },
  { value: "roof_edge", label: "Roof edge", color: "#475569" },
  { value: "railing", label: "Railing", color: "#a21caf" },
];

function regionColor(type) {
  return regionTypes.find((item) => item.value === type)?.color ?? "#0f766e";
}

function regionLabel(type) {
  return regionTypes.find((item) => item.value === type)?.label ?? type;
}

function errorMessage(error, fallback) {
  const detail = error.response?.data?.detail;
  return typeof detail === "string" ? detail : error.message || fallback;
}

export default function RegionEditorPage() {
  const { projectId } = useParams();
  const { user } = useAuth();
  const navigate = useNavigate();
  const canvasContainerRef = useRef(null);
  const [project, setProject] = useState(null);
  const [regions, setRegions] = useState([]);
  const [selectedRegionId, setSelectedRegionId] = useState("");
  const [imageUrl, setImageUrl] = useState("");
  const [imageElement, setImageElement] = useState(null);
  const [imageSize, setImageSize] = useState(null);
  const [canvasWidth, setCanvasWidth] = useState(800);
  const [draftPoints, setDraftPoints] = useState([]);
  const [newRegionType, setNewRegionType] = useState("main_wall");
  const [isDrawing, setIsDrawing] = useState(true);
  const [draftClosed, setDraftClosed] = useState(false);
  const [samEnabled, setSamEnabled] = useState(false);
  const [samSelectionMode, setSamSelectionMode] = useState(false);
  const [samWorking, setSamWorking] = useState(false);
  const [samDraft, setSamDraft] = useState(false);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [actionError, setActionError] = useState("");

  useEffect(() => {
    let active = true;
    let nextImageUrl = "";
    setLoading(true);
    setLoadError("");
    setProject(null);
    setRegions([]);
    setSelectedRegionId("");
    setImageElement(null);
    setImageSize(null);
    setImageUrl("");
    setSamEnabled(false);
    Promise.all([
      api.get(`/api/projects/${projectId}`),
      api.get(`/api/projects/${projectId}/regions`),
      api.get(`/api/projects/${projectId}/image`, { responseType: "blob" }),
      api.get(`/api/projects/${projectId}/regions/sam-status`),
    ])
      .then(
        ([
          projectResponse,
          regionsResponse,
          imageResponse,
          samStatusResponse,
        ]) => {
        if (!active) {
          return;
        }
        setProject(projectResponse.data);
        setRegions(regionsResponse.data);
        setSamEnabled(samStatusResponse.data.enabled === true);
        nextImageUrl = URL.createObjectURL(imageResponse.data);
        setImageUrl(nextImageUrl);
        },
      )
      .catch((error) => {
        if (active) {
          setLoadError(errorMessage(error, "Unable to load this project."));
        }
      })
      .finally(() => {
        if (active) {
          setLoading(false);
        }
      });
    return () => {
      active = false;
      if (nextImageUrl) {
        URL.revokeObjectURL(nextImageUrl);
      }
    };
  }, [projectId]);

  useEffect(() => {
    if (!imageUrl) {
      return undefined;
    }
    let active = true;
    const image = new window.Image();
    image.onload = () => {
      if (active) {
        setImageElement(image);
        setImageSize({
          width: image.naturalWidth,
          height: image.naturalHeight,
        });
      }
    };
    image.onerror = () => {
      if (active) {
        setLoadError("The project image could not be displayed.");
      }
    };
    image.src = imageUrl;
    return () => {
      active = false;
    };
  }, [imageUrl]);

  useEffect(() => {
    const container = canvasContainerRef.current;
    if (!container || typeof ResizeObserver === "undefined") {
      return undefined;
    }
    const observer = new ResizeObserver(([entry]) => {
      setCanvasWidth(Math.max(1, Math.round(entry.contentRect.width)));
    });
    observer.observe(container);
    return () => observer.disconnect();
  }, []);

  const selectedRegion = regions.find(
    (region) => region.id === selectedRegionId,
  );
  const stageWidth = imageSize
    ? Math.max(1, Math.min(canvasWidth, imageSize.width))
    : 0;
  const stageHeight = imageSize
    ? Math.round((stageWidth * imageSize.height) / imageSize.width)
    : 0;
  const displaySize = { width: stageWidth, height: stageHeight };

  function toCanvasPoints(points) {
    return points.flatMap(([x, y]) => {
      const point = imageToDisplayPoint({ x, y }, displaySize, imageSize);
      return [point.x, point.y];
    });
  }

  function addDraftPoint(event) {
    const stage = event.target.getStage();
    if (
      !isDrawing ||
      draftClosed ||
      (event.target !== stage && event.target.name?.() !== "house-image") ||
      !imageSize
    ) {
      return;
    }
    const pointer = stage.getPointerPosition();
    setDraftPoints((current) => [
      ...current,
      displayToImagePoint(pointer, displaySize, imageSize),
    ]);
  }

  function moveDraftPoint(pointIndex, event) {
    const pointer = { x: event.target.x(), y: event.target.y() };
    const imagePoint = displayToImagePoint(
      pointer,
      displaySize,
      imageSize,
    );
    setDraftPoints((current) =>
      current.map((point, index) =>
        index === pointIndex ? imagePoint : point,
      ),
    );
  }

  async function requestSamSelection(event) {
    const stage = event.target.getStage();
    if (
      (event.target !== stage &&
        event.target.name?.() !== "house-image" &&
        event.target.name?.() !== "region-overlay") ||
      !imageSize ||
      samWorking
    ) {
      return;
    }
    const imagePoint = displayToImagePoint(
      stage.getPointerPosition(),
      displaySize,
      imageSize,
    );
    setActionError("");
    setSamWorking(true);
    try {
      const { data } = await api.post(
        `/api/projects/${projectId}/regions/sam-selection`,
        imagePoint,
      );
      setDraftPoints(data.points.map(([x, y]) => ({ x, y })));
      setDraftClosed(true);
      setSamDraft(true);
      setSelectedRegionId("");
      setSamSelectionMode(false);
      setIsDrawing(false);
    } catch (error) {
      setActionError(
        errorMessage(error, "SAM could not select this region. Try another point or draw it manually."),
      );
    } finally {
      setSamWorking(false);
    }
  }

  function handleCanvasMouseDown(event) {
    if (samSelectionMode) {
      requestSamSelection(event);
      return;
    }
    addDraftPoint(event);
  }

  async function saveRegion() {
    setActionError("");
    try {
      const regionData = {
        type: newRegionType,
        points: draftPoints.map(({ x, y }) => [x, y]),
      };
      if (samDraft) {
        regionData.confirmed = true;
      }
      const { data } = await api.post(
        `/api/projects/${projectId}/regions`,
        regionData,
      );
      setRegions((current) => [...current, data]);
      setSelectedRegionId(data.id);
      setDraftPoints([]);
      setDraftClosed(false);
      setSamDraft(false);
      setSamSelectionMode(false);
      setIsDrawing(false);
    } catch (error) {
      setActionError(errorMessage(error, "Unable to save this region."));
    }
  }

  async function updateRegion(regionId, changes) {
    setActionError("");
    try {
      const { data } = await api.put(
        `/api/projects/${projectId}/regions/${regionId}`,
        changes,
      );
      setRegions((current) =>
        current.map((region) => (region.id === regionId ? data : region)),
      );
    } catch (error) {
      setActionError(errorMessage(error, "Unable to update this region."));
    }
  }

  function movePoint(region, pointIndex, event) {
    const pointer = { x: event.target.x(), y: event.target.y() };
    const imagePoint = displayToImagePoint(
      pointer,
      displaySize,
      imageSize,
    );
    const points = region.points.map(([x, y], index) =>
      index === pointIndex ? [imagePoint.x, imagePoint.y] : [x, y],
    );
    updateRegion(region.id, { points });
  }

  async function deleteSelectedRegion() {
    setActionError("");
    try {
      await api.delete(
        `/api/projects/${projectId}/regions/${selectedRegionId}`,
      );
      setRegions((current) =>
        current.filter((region) => region.id !== selectedRegionId),
      );
      setSelectedRegionId("");
    } catch (error) {
      setActionError(errorMessage(error, "Unable to delete this region."));
    }
  }

  if (loading) {
    return (
      <main className="grid min-h-screen place-items-center">
        <p role="status" className="text-sm text-slate-600">
          Loading region editor…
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
            <button
              type="button"
              onClick={() => navigate("/logout")}
              className="rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium hover:bg-slate-50"
            >
              Sign out
            </button>
          </div>
        </header>

        <section className="py-8">
          <Link
            to={`/projects/${projectId}`}
            className="text-sm font-medium text-emerald-900 hover:underline"
          >
            ← Back to photo
          </Link>
          <div className="mt-5 flex flex-wrap items-end justify-between gap-4">
            <div>
              <p className="text-sm font-medium text-emerald-800">
                Project workspace
              </p>
              <h1 className="mt-1 text-3xl font-semibold tracking-tight text-slate-950">
                Mark exterior regions
              </h1>
              <p className="mt-2 text-sm text-slate-600">{project.name}</p>
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <p className="text-sm text-slate-500">
                Points are saved in original image pixels.
              </p>
              <Link
                to={`/projects/${projectId}/design`}
                className="rounded-lg bg-emerald-950 px-3.5 py-2.5 text-sm font-semibold text-white hover:bg-emerald-900"
              >
                Choose materials
              </Link>
            </div>
          </div>

          {actionError && (
            <p role="alert" className="mt-5 rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-800">
              {actionError}
            </p>
          )}

          <div className="mt-7 grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_19rem]">
            <div className="min-w-0 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5">
              <div
                ref={canvasContainerRef}
                className="flex min-h-72 w-full items-center justify-center overflow-hidden rounded-xl bg-slate-100"
              >
                {imageElement && imageSize ? (
                  <Stage
                    width={stageWidth}
                    height={stageHeight}
                    onMouseDown={handleCanvasMouseDown}
                  >
                    <Layer>
                      <CanvasImage
                        name="house-image"
                        image={imageElement}
                        width={stageWidth}
                        height={stageHeight}
                      />
                      {regions.map((region) => (
                        <Line
                          key={region.id}
                          name="region-overlay"
                          points={toCanvasPoints(region.points)}
                          closed
                          fill={regionColor(region.type)}
                          opacity={0.3}
                          stroke={regionColor(region.type)}
                          strokeWidth={3}
                          onClick={() => setSelectedRegionId(region.id)}
                        />
                      ))}
                      {selectedRegion &&
                        selectedRegion.points.map(([x, y], pointIndex) => {
                          const point = imageToDisplayPoint(
                            { x, y },
                            displaySize,
                            imageSize,
                          );
                          return (
                            <Circle
                              key={`${selectedRegion.id}-${pointIndex}`}
                              x={point.x}
                              y={point.y}
                              radius={7}
                              fill="white"
                              stroke={regionColor(selectedRegion.type)}
                              strokeWidth={3}
                              draggable
                              pointIndex={pointIndex}
                              onDragEnd={(event) =>
                                movePoint(selectedRegion, pointIndex, event)
                              }
                            />
                          );
                        })}
                      {draftPoints.length > 0 && (
                        <Line
                          points={toCanvasPoints(
                            draftPoints.map(({ x, y }) => [x, y]),
                          )}
                          closed={draftClosed}
                          stroke={regionColor(newRegionType)}
                          strokeWidth={3}
                          dash={[8, 5]}
                        />
                      )}
                      {samDraft &&
                        draftPoints.map((point, pointIndex) => {
                          const displayPoint = imageToDisplayPoint(
                            point,
                            displaySize,
                            imageSize,
                          );
                          return (
                            <Circle
                              key={`sam-draft-${pointIndex}`}
                              x={displayPoint.x}
                              y={displayPoint.y}
                              radius={7}
                              fill="white"
                              stroke={regionColor(newRegionType)}
                              strokeWidth={3}
                              draggable
                              pointIndex={pointIndex}
                              onDragEnd={(event) =>
                                moveDraftPoint(pointIndex, event)
                              }
                            />
                          );
                        })}
                    </Layer>
                  </Stage>
                ) : (
                  <p role="status" className="px-5 text-sm text-slate-500">
                    Loading house photo…
                  </p>
                )}
              </div>

              <div className="mt-4 flex flex-wrap items-center gap-2">
                {samEnabled && (
                  <button
                    type="button"
                    onClick={() => {
                      const canceling = samSelectionMode;
                      setSamSelectionMode(!canceling);
                      setIsDrawing(canceling);
                      setActionError("");
                    }}
                    disabled={samWorking || draftPoints.length > 0}
                    className="rounded-lg border border-emerald-800 px-3.5 py-2.5 text-sm font-medium text-emerald-900 disabled:opacity-50"
                  >
                    {samWorking
                      ? "Selecting region…"
                      : samSelectionMode
                        ? "Cancel SAM selection"
                        : "Use SAM selection"}
                  </button>
                )}
                {samSelectionMode && (
                  <p role="status" className="text-sm text-slate-600">
                    Click a region in the photo to create an editable mask.
                  </p>
                )}
                {!isDrawing && (
                  <button
                    type="button"
                    onClick={() => {
                      setDraftPoints([]);
                      setDraftClosed(false);
                      setSamDraft(false);
                      setSamSelectionMode(false);
                      setIsDrawing(true);
                    }}
                    className="rounded-lg bg-emerald-950 px-3.5 py-2.5 text-sm font-semibold text-white hover:bg-emerald-900"
                  >
                    Start new region
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => {
                    setDraftClosed(false);
                    setDraftPoints((current) => current.slice(0, -1));
                  }}
                  disabled={!isDrawing || draftPoints.length === 0}
                  className="rounded-lg border border-slate-300 bg-white px-3.5 py-2.5 text-sm font-medium disabled:opacity-50"
                >
                  Undo last point
                </button>
                <button
                  type="button"
                  onClick={() => setDraftClosed(true)}
                  disabled={!isDrawing || draftClosed || draftPoints.length < 3}
                  className="rounded-lg border border-slate-300 bg-white px-3.5 py-2.5 text-sm font-medium disabled:opacity-50"
                >
                  Close polygon
                </button>
                {draftClosed && (
                  <>
                    <label className="sr-only" htmlFor="new-region-type">
                      New region type
                    </label>
                    <select
                      id="new-region-type"
                      value={newRegionType}
                      onChange={(event) => setNewRegionType(event.target.value)}
                      className="rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm"
                    >
                      {regionTypes.map((type) => (
                        <option key={type.value} value={type.value}>
                          {type.label}
                        </option>
                      ))}
                    </select>
                    <button
                      type="button"
                      onClick={saveRegion}
                      className="rounded-lg bg-emerald-950 px-3.5 py-2.5 text-sm font-semibold text-white hover:bg-emerald-900"
                    >
                      {samDraft ? "Confirm suggested region" : "Save region"}
                    </button>
                  </>
                )}
                {draftPoints.length > 0 && (
                  <span className="ml-auto text-xs text-slate-500">
                    {draftPoints.length} points
                  </span>
                )}
              </div>
            </div>

            <aside className="space-y-5">
              <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                <h2 className="text-sm font-semibold text-slate-900">
                  Region type legend
                </h2>
                <ul
                  aria-label="Region type legend"
                  className="mt-3 grid grid-cols-2 gap-x-3 gap-y-2 text-xs text-slate-700 lg:grid-cols-1"
                >
                  {regionTypes.map((type) => (
                    <li key={type.value} className="flex items-center gap-2">
                      <span
                        aria-hidden="true"
                        className="size-3 rounded-sm"
                        style={{ backgroundColor: type.color }}
                      />
                      {type.label}
                    </li>
                  ))}
                </ul>
              </section>

              <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                <h2 className="text-sm font-semibold text-slate-900">
                  Regions ({regions.length})
                </h2>
                {regions.length === 0 ? (
                  <p className="mt-3 text-sm text-slate-500">
                    No regions yet. Click the photo to add polygon points.
                  </p>
                ) : (
                  <ul aria-label="Saved regions" className="mt-3 space-y-2">
                    {regions.map((region) => (
                      <li key={region.id}>
                        <button
                          type="button"
                          aria-pressed={region.id === selectedRegionId}
                          onClick={() => setSelectedRegionId(region.id)}
                          className="flex w-full items-center justify-between gap-2 rounded-lg border border-slate-200 px-3 py-2 text-left text-sm hover:bg-slate-50 aria-pressed:border-emerald-800"
                        >
                          <span className="flex min-w-0 items-center gap-2">
                            <span
                              aria-hidden="true"
                              className="size-2.5 shrink-0 rounded-full"
                              style={{
                                backgroundColor: regionColor(region.type),
                              }}
                            />
                            <span className="truncate">
                              {regionLabel(region.type)}
                            </span>
                          </span>
                          <span className="shrink-0 text-xs text-slate-500">
                            {region.confirmed ? "Confirmed" : "Unconfirmed"}
                          </span>
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
                {selectedRegion && (
                  <div className="mt-4 space-y-2 border-t border-slate-100 pt-4">
                    <label
                      htmlFor="selected-region-type"
                      className="block text-xs font-medium text-slate-600"
                    >
                      Change type
                    </label>
                    <select
                      id="selected-region-type"
                      aria-label="Selected region type"
                      value={selectedRegion.type}
                      onChange={(event) =>
                        updateRegion(selectedRegion.id, {
                          type: event.target.value,
                        })
                      }
                      className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                    >
                      {regionTypes.map((type) => (
                        <option key={type.value} value={type.value}>
                          {type.label}
                        </option>
                      ))}
                    </select>
                    <button
                      type="button"
                      onClick={() =>
                        updateRegion(selectedRegion.id, {
                          confirmed: !selectedRegion.confirmed,
                        })
                      }
                      className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm font-medium hover:bg-slate-50"
                    >
                      {selectedRegion.confirmed
                        ? "Unconfirm region"
                        : "Confirm region"}
                    </button>
                    <button
                      type="button"
                      onClick={deleteSelectedRegion}
                      className="w-full rounded-lg border border-rose-200 px-3 py-2 text-sm font-medium text-rose-700 hover:bg-rose-50"
                    >
                      Delete selected region
                    </button>
                  </div>
                )}
              </section>
            </aside>
          </div>
        </section>
      </div>
    </main>
  );
}
