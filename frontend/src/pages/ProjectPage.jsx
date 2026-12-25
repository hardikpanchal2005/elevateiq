import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import api from "../api.js";
import { useAuth } from "../auth/AuthContext.jsx";

function getErrorMessage(error, fallback = "Unable to load this project.") {
  const detail = error.response?.data?.detail;
  return typeof detail === "string"
    ? detail
    : error.message || fallback;
}

function isSupportedImage(file) {
  const extension = file.name.split(".").pop()?.toLowerCase();
  return (
    ["jpg", "jpeg", "png"].includes(extension) ||
    ["image/jpeg", "image/png"].includes(file.type.toLowerCase())
  );
}

export default function ProjectPage() {
  const { projectId } = useParams();
  const { user } = useAuth();
  const navigate = useNavigate();
  const [project, setProject] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [uploadError, setUploadError] = useState("");
  const [previewUrl, setPreviewUrl] = useState("");
  const [hasImage, setHasImage] = useState(false);
  const [imageDetails, setImageDetails] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [dragging, setDragging] = useState(false);
  const [continued, setContinued] = useState(false);
  const fileInputRef = useRef(null);
  const previewUrlRef = useRef("");

  useEffect(
    () => () => {
      if (previewUrlRef.current) {
        URL.revokeObjectURL(previewUrlRef.current);
      }
    },
    [],
  );

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    setProject(null);
    setUploadError("");
    setHasImage(false);
    setImageDetails(null);
    setContinued(false);
    if (previewUrlRef.current) {
      URL.revokeObjectURL(previewUrlRef.current);
      previewUrlRef.current = "";
    }
    setPreviewUrl("");
    api
      .get(`/api/projects/${projectId}`)
      .then(async ({ data }) => {
        if (!active) {
          return;
        }
        setProject(data);
        try {
          const imageResponse = await api.get(
            `/api/projects/${projectId}/image`,
            { responseType: "blob" },
          );
          if (active) {
            displayPreview(imageResponse.data);
            setHasImage(true);
          }
        } catch (imageError) {
          if (active && imageError.response?.status !== 404) {
            setError(
              getErrorMessage(imageError, "Unable to load this project image."),
            );
          }
        }
      })
      .catch((requestError) => {
        if (active) {
          setError(getErrorMessage(requestError));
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
  }, [projectId]);

  function displayPreview(file) {
    const nextPreviewUrl = URL.createObjectURL(file);
    if (previewUrlRef.current) {
      URL.revokeObjectURL(previewUrlRef.current);
    }
    previewUrlRef.current = nextPreviewUrl;
    setPreviewUrl(nextPreviewUrl);
  }

  async function uploadImage(file) {
    if (!file || uploading) {
      return;
    }
    setUploadError("");
    setContinued(false);
    if (!isSupportedImage(file)) {
      setUploadError("Choose a JPG or PNG image.");
      return;
    }

    displayPreview(file);
    setImageDetails(null);
    setProgress(0);
    setUploading(true);

    const formData = new FormData();
    formData.append("file", file);
    try {
      const { data } = await api.post(
        `/api/projects/${projectId}/image`,
        formData,
        {
          onUploadProgress: (event) => {
            if (event.total) {
              setProgress(Math.round((event.loaded / event.total) * 100));
            }
          },
        },
      );
      setProgress(100);
      setImageDetails(data);
      setHasImage(true);
    } catch (requestError) {
      setUploadError(
        getErrorMessage(requestError, "Unable to upload this image."),
      );
    } finally {
      setUploading(false);
    }
  }

  function handleFileChange(event) {
    const file = event.target.files?.[0];
    event.target.value = "";
    uploadImage(file);
  }

  function handleDrop(event) {
    event.preventDefault();
    setDragging(false);
    uploadImage(event.dataTransfer.files?.[0]);
  }

  function replaceImage() {
    const confirmed = window.confirm(
      "Replacing this photo means all saved regions will be lost. Do you want to continue?",
    );
    if (!confirmed) {
      return;
    }
    setUploadError("");
    if (fileInputRef.current) {
      fileInputRef.current.value = "";
      fileInputRef.current.click();
    }
  }

  return (
    <main className="min-h-screen bg-[#f7f8f5] text-slate-900">
      <div className="mx-auto min-h-screen w-full max-w-6xl px-5 py-6 sm:px-8 sm:py-8">
        <header className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-200 pb-5">
          <Link to="/dashboard" className="text-lg font-semibold tracking-tight text-emerald-950">
            ElevateIQ
          </Link>
          <div className="flex items-center gap-3">
            <span className="hidden text-sm text-slate-600 sm:inline">{user.email}</span>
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
          <Link
            to="/dashboard"
            className="text-sm font-medium text-emerald-900 hover:underline"
          >
            ← Back to projects
          </Link>
          {loading ? (
            <p role="status" className="mt-8 text-sm text-slate-600">
              Loading project…
            </p>
          ) : error ? (
            <p role="alert" className="mt-8 rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-800">
              {error}
            </p>
          ) : (
            <div className="mt-8 grid gap-8 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm sm:p-9 lg:grid-cols-[0.9fr_1.1fr] lg:gap-12">
              <div>
                <p className="text-sm font-medium text-emerald-800">
                  Project workspace
                </p>
                <h1 className="mt-2 text-3xl font-semibold tracking-tight text-slate-950">
                  {project.name}
                </h1>
                <p className="mt-3 text-sm text-slate-600">
                  Status:{" "}
                  <span className="font-medium capitalize">{project.status}</span>
                </p>
                <h2 className="mt-8 text-xl font-semibold tracking-tight text-slate-950">
                  Upload a photo of your home
                </h2>
                <p className="mt-2 text-sm leading-6 text-slate-600">
                  Choose a clear, front-facing exterior photo in daylight for
                  the best redesign preview.
                </p>
                <p className="mt-3 text-xs leading-5 text-slate-500">
                  JPG or PNG · Up to 10 MB · Minimum 640 × 480 pixels
                </p>

                <div
                  role="region"
                  aria-label="House photo upload area"
                  onDragEnter={(event) => {
                    event.preventDefault();
                    setDragging(true);
                  }}
                  onDragOver={(event) => {
                    event.preventDefault();
                    setDragging(true);
                  }}
                  onDragLeave={() => setDragging(false)}
                  onDrop={handleDrop}
                  className={`mt-6 rounded-2xl border-2 border-dashed px-5 py-8 text-center transition ${
                    dragging
                      ? "border-emerald-800 bg-emerald-50"
                      : "border-slate-300 bg-slate-50"
                  }`}
                >
                  <p className="text-sm font-medium text-slate-800">
                    Drag and drop your photo here
                  </p>
                  <p className="my-2 text-xs text-slate-500">or</p>
                  <label
                    htmlFor="house-photo"
                    className="inline-flex cursor-pointer rounded-lg bg-emerald-950 px-4 py-2.5 text-sm font-semibold text-white hover:bg-emerald-900"
                  >
                    Choose a house photo
                  </label>
                  <input
                    ref={fileInputRef}
                    id="house-photo"
                    type="file"
                    accept=".jpg,.jpeg,.png,image/jpeg,image/png"
                    onChange={handleFileChange}
                    disabled={uploading}
                    className="sr-only"
                  />
                </div>
                {uploadError && (
                  <p
                    role="alert"
                    className="mt-4 rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-800"
                  >
                    {uploadError}
                  </p>
                )}
                {uploading && (
                  <div className="mt-5">
                    <p role="status" className="mb-2 text-sm text-slate-600">
                      Uploading image…
                    </p>
                    <progress
                      aria-label="Upload progress"
                      className="h-2 w-full accent-emerald-800"
                      max="100"
                      value={progress}
                    />
                  </div>
                )}
                {imageDetails && (
                  <>
                    <p className="mt-4 text-sm text-slate-600">
                      {imageDetails.width} × {imageDetails.height} pixels
                    </p>
                    {imageDetails.warnings.length > 0 && (
                      <div className="mt-4 rounded-xl bg-amber-50 px-4 py-3 text-sm text-amber-950">
                        <p className="font-medium">
                          Photo quality suggestions
                        </p>
                        <ul
                          aria-label="Image quality warnings"
                          className="mt-1 list-inside list-disc"
                        >
                          {imageDetails.warnings.map((warning) => (
                            <li key={warning}>
                              {warning === "dark"
                                ? "The photo appears dark."
                                : warning === "overexposed"
                                  ? "The photo appears overexposed."
                                  : warning === "blurry"
                                    ? "The photo appears blurry."
                                    : warning}
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}
                    {imageDetails.warnings.length === 0 && (
                      <p className="mt-4 text-sm text-emerald-800">
                        Photo quality looks good.
                      </p>
                    )}
                  </>
                )}
                {hasImage && !uploading && !uploadError && (
                  <div className="mt-6 flex flex-wrap gap-3">
                    <button
                      type="button"
                      onClick={replaceImage}
                      className="rounded-xl border border-slate-300 bg-white px-4 py-3 text-sm font-semibold text-slate-800 hover:bg-slate-50"
                    >
                      Replace image
                    </button>
                    <button
                      type="button"
                      onClick={() => setContinued(true)}
                      className="rounded-xl bg-emerald-950 px-5 py-3 text-sm font-semibold text-white hover:bg-emerald-900"
                    >
                      Continue
                    </button>
                  </div>
                )}
                {continued && (
                  <p role="status" className="mt-4 text-sm text-emerald-800">
                    Your photo is ready for the next phase.
                  </p>
                )}
              </div>
              <div className="flex min-h-72 items-center justify-center overflow-hidden rounded-2xl bg-slate-100 p-3">
                {previewUrl ? (
                  <img
                    src={previewUrl}
                    alt="House exterior preview"
                    className="max-h-[32rem] w-full rounded-xl object-contain"
                  />
                ) : (
                  <p className="px-6 text-center text-sm text-slate-500">
                    Your photo preview will appear here.
                  </p>
                )}
              </div>
            </div>
          )}
        </section>
      </div>
    </main>
  );
}
