import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../auth/AuthContext.jsx";

function getErrorMessage(error) {
  const detail = error.response?.data?.detail;
  return typeof detail === "string"
    ? detail
    : error.message || "Unable to sign out. Please try again.";
}

export default function LogoutPage() {
  const { logout } = useAuth();
  const navigate = useNavigate();
  const [attempt, setAttempt] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    logout()
      .then(() => {
        if (active) {
          navigate("/login", { replace: true });
        }
      })
      .catch((requestError) => {
        if (active) {
          setError(getErrorMessage(requestError));
          setLoading(false);
        }
      });
    return () => {
      active = false;
    };
  }, [attempt, logout, navigate]);

  return (
    <main className="grid min-h-screen place-items-center bg-[#f7f8f5] px-5">
      <section className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-7 text-center shadow-sm">
        <Link to="/" className="text-sm font-semibold tracking-tight text-emerald-950">
          ElevateIQ
        </Link>
        {loading ? (
          <p role="status" className="mt-7 text-sm text-slate-600">
            Signing you out…
          </p>
        ) : (
          <>
            <h1 className="mt-7 text-xl font-semibold text-slate-950">
              Sign out failed
            </h1>
            <p role="alert" className="mt-3 text-sm text-rose-700">
              {error}
            </p>
            <button
              type="button"
              onClick={() => setAttempt((value) => value + 1)}
              className="mt-5 rounded-lg bg-emerald-950 px-4 py-2.5 text-sm font-semibold text-white hover:bg-emerald-900"
            >
              Try again
            </button>
          </>
        )}
      </section>
    </main>
  );
}
