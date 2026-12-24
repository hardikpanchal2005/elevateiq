import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import api from "../api.js";
import { useAuth } from "../auth/AuthContext.jsx";

function getErrorMessage(error) {
  const detail = error.response?.data?.detail;
  return typeof detail === "string"
    ? detail
    : error.message || "Unable to load this project.";
}

export default function ProjectPage() {
  const { projectId } = useParams();
  const { user } = useAuth();
  const navigate = useNavigate();
  const [project, setProject] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    api
      .get(`/api/projects/${projectId}`)
      .then(({ data }) => {
        if (active) {
          setProject(data);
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
            <div className="mt-8 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm sm:p-9">
              <p className="text-sm font-medium text-emerald-800">Project workspace</p>
              <h1 className="mt-2 text-3xl font-semibold tracking-tight text-slate-950">
                {project.name}
              </h1>
              <p className="mt-3 text-sm text-slate-600">
                Status: <span className="font-medium capitalize">{project.status}</span>
              </p>
              <p className="mt-8 border-t border-slate-100 pt-5 text-sm text-slate-500">
                Your project is ready for the next step in your exterior redesign.
              </p>
            </div>
          )}
        </section>
      </div>
    </main>
  );
}
