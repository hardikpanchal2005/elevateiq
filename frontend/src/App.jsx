import { lazy, Suspense, useEffect, useState } from "react";
import {
  BrowserRouter,
  Link,
  Navigate,
  Route,
  Routes,
} from "react-router-dom";
import api from "./api.js";
import { AuthProvider } from "./auth/AuthContext.jsx";
import ProtectedRoute from "./components/ProtectedRoute.jsx";
import AuthPage from "./pages/AuthPage.jsx";
import DashboardPage from "./pages/DashboardPage.jsx";
import LogoutPage from "./pages/LogoutPage.jsx";
import ProjectPage from "./pages/ProjectPage.jsx";

const RegionEditorPage = lazy(() => import("./pages/RegionEditorPage.jsx"));
const DesignPage = lazy(() => import("./pages/DesignPage.jsx"));
const EstimatePage = lazy(() => import("./pages/EstimatePage.jsx"));

function HomePage() {
  const [backendStatus, setBackendStatus] = useState("checking");

  useEffect(() => {
    let isMounted = true;

    api
      .get("/api/health")
      .then(({ data }) => {
        if (isMounted) {
          setBackendStatus(data?.status === "ok" ? "online" : "offline");
        }
      })
      .catch(() => {
        if (isMounted) {
          setBackendStatus("offline");
        }
      });

    return () => {
      isMounted = false;
    };
  }, []);

  const statusLabel = {
    checking: "Checking",
    online: "Online",
    offline: "Offline",
  }[backendStatus];

  return (
    <main className="min-h-screen overflow-hidden bg-[#f7f8f5] text-slate-900">
      <div className="mx-auto flex min-h-screen w-full max-w-7xl flex-col px-5 sm:px-8 lg:px-12">
        <header className="flex items-center justify-between border-b border-slate-200/80 py-5">
          <Link className="flex items-center gap-3" to="/" aria-label="ElevateIQ home">
            <span className="flex size-10 items-center justify-center rounded-xl bg-emerald-950 text-white">
              <svg
                aria-hidden="true"
                className="size-5"
                fill="none"
                viewBox="0 0 24 24"
                stroke="currentColor"
                strokeWidth="1.7"
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  d="m3.75 10.5 8.25-7 8.25 7M5.25 9.25v10.5h13.5V9.25M9 19.75v-6h6v6"
                />
              </svg>
            </span>
            <span className="text-lg font-semibold tracking-tight">ElevateIQ</span>
          </Link>

          <div className="flex flex-wrap items-center justify-end gap-2 sm:gap-3">
            <div
              role="status"
              aria-live="polite"
              className="flex items-center gap-2 rounded-full border border-slate-200 bg-white px-3.5 py-2 text-sm"
            >
              <span
                aria-hidden="true"
                className={`size-2 rounded-full ${
                  backendStatus === "online"
                    ? "bg-emerald-500"
                    : backendStatus === "offline"
                      ? "bg-rose-500"
                      : "animate-pulse bg-amber-400"
                }`}
              />
              <span className="text-slate-600">
                Backend status: <span className="font-medium text-slate-900">{statusLabel}</span>
              </span>
            </div>
            <Link
              to="/login"
              className="rounded-lg px-3 py-2 text-sm font-medium text-emerald-950 hover:bg-emerald-50"
            >
              Sign in
            </Link>
            <Link
              to="/register"
              className="rounded-lg bg-emerald-950 px-3.5 py-2 text-sm font-semibold text-white hover:bg-emerald-900"
            >
              Create account
            </Link>
          </div>
        </header>

        <section className="grid flex-1 items-center gap-12 py-16 lg:grid-cols-[1.05fr_0.95fr] lg:gap-20 lg:py-20">
          <div className="max-w-2xl">
            <p className="mb-5 inline-flex items-center gap-2 rounded-full bg-emerald-50 px-3.5 py-1.5 text-xs font-semibold uppercase tracking-[0.14em] text-emerald-900">
              <span className="size-1.5 rounded-full bg-emerald-600" />
              A fresh view of home
            </p>
            <h1 className="text-5xl font-semibold leading-[1.08] tracking-[-0.055em] text-slate-950 sm:text-6xl lg:text-7xl">
              Your exterior,
              <span className="mt-1 block font-medium text-emerald-800">reimagined.</span>
            </h1>
            <p className="mt-7 max-w-xl text-base leading-7 text-slate-600 sm:text-lg sm:leading-8">
              Explore new finishes for your home, see how they look, and plan your
              project with estimates you can take to the next step.
            </p>

            <div className="mt-10 flex flex-wrap gap-3 text-sm text-slate-700">
              <span className="rounded-full border border-slate-200 bg-white px-4 py-2.5">
                Visualize materials
              </span>
              <span className="rounded-full border border-slate-200 bg-white px-4 py-2.5">
                Plan quantities
              </span>
              <span className="rounded-full border border-slate-200 bg-white px-4 py-2.5">
                Share a clear estimate
              </span>
            </div>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link
                to="/register"
                className="rounded-xl bg-emerald-950 px-5 py-3 text-sm font-semibold text-white hover:bg-emerald-900"
              >
                Start a project
              </Link>
              <Link
                to="/login"
                className="rounded-xl border border-slate-300 bg-white px-5 py-3 text-sm font-semibold text-slate-800 hover:bg-slate-50"
              >
                Sign in
              </Link>
            </div>
          </div>

          <div className="relative mx-auto w-full max-w-lg">
            <div
              aria-hidden="true"
              className="absolute -inset-8 rounded-[2.5rem] bg-emerald-100/60 blur-3xl"
            />
            <div className="relative overflow-hidden rounded-3xl border border-white bg-white p-3 shadow-[0_24px_80px_-35px_rgba(15,45,35,0.35)]">
              <div className="overflow-hidden rounded-2xl bg-[#e7ece5]">
                <svg
                  aria-hidden="true"
                  className="block h-auto w-full"
                  fill="none"
                  viewBox="0 0 560 430"
                  xmlns="http://www.w3.org/2000/svg"
                >
                  <rect width="560" height="430" fill="#E9EFEA" />
                  <circle cx="444" cy="85" r="38" fill="#F6D78B" />
                  <path d="M0 301 141 228l120 74 115-98 184 101v125H0V301Z" fill="#C7D7C5" />
                  <path d="m72 228 182-111 211 111v158H72V228Z" fill="#F5F1E8" />
                  <path d="m54 231 200-125 230 125H54Z" fill="#536A5B" />
                  <path d="M228 387V251h81v136" fill="#9D7658" />
                  <rect x="104" y="253" width="75" height="68" rx="2" fill="#B9D2D4" />
                  <rect x="357" y="253" width="75" height="68" rx="2" fill="#B9D2D4" />
                  <path d="M141.5 253v68M104 287h75M394.5 253v68M357 287h75" stroke="#F8FAF7" strokeWidth="7" />
                  <path d="M0 386h560v44H0z" fill="#849B7E" />
                  <path d="M0 386h560" stroke="#647C64" strokeWidth="3" />
                  <path d="M37 386c9-46 19-70 35-70 15 0 28 28 36 70M435 386c8-55 20-84 39-84 20 0 33 31 43 84" stroke="#758F70" strokeWidth="16" strokeLinecap="round" />
                  <path d="M75 246v-16m0 16-11-12m11 12 12-12M470 250v-16m0 16-11-12m11 12 12-12" stroke="#758F70" strokeWidth="5" strokeLinecap="round" />
                </svg>
              </div>
              <div className="flex items-center justify-between gap-4 px-3 pb-2 pt-5">
                <div>
                  <p className="text-sm font-semibold text-slate-900">A better feel for what&apos;s possible</p>
                  <p className="mt-1 text-xs text-slate-500">One home. Your next idea.</p>
                </div>
                <span className="flex size-10 shrink-0 items-center justify-center rounded-full bg-emerald-50 text-emerald-900">
                  <svg
                    aria-hidden="true"
                    className="size-5"
                    fill="none"
                    viewBox="0 0 24 24"
                    stroke="currentColor"
                    strokeWidth="1.7"
                  >
                    <path
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      d="m9 18 6-6-6-6"
                    />
                  </svg>
                </span>
              </div>
            </div>
          </div>
        </section>

        <footer className="flex flex-col gap-2 border-t border-slate-200/80 py-5 text-xs text-slate-500 sm:flex-row sm:items-center sm:justify-between">
          <span>Thoughtful planning for the outside of home.</span>
          <span>ElevateIQ</span>
        </footer>
      </div>
    </main>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<HomePage />} />
          <Route path="/register" element={<AuthPage mode="register" />} />
          <Route path="/login" element={<AuthPage mode="login" />} />
          <Route path="/logout" element={<LogoutPage />} />
          <Route
            path="/dashboard"
            element={
              <ProtectedRoute>
                <DashboardPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/projects/:projectId/regions"
            element={
              <ProtectedRoute>
                <Suspense
                  fallback={
                    <main className="grid min-h-screen place-items-center">
                      <p role="status" className="text-sm text-slate-600">
                        Loading region editor…
                      </p>
                    </main>
                  }
                >
                  <RegionEditorPage />
                </Suspense>
              </ProtectedRoute>
            }
          />
          <Route
            path="/projects/:projectId/design"
            element={
              <ProtectedRoute>
                <Suspense
                  fallback={
                    <main className="grid min-h-screen place-items-center">
                      <p role="status" className="text-sm text-slate-600">
                        Loading materials and designs…
                      </p>
                    </main>
                  }
                >
                  <DesignPage />
                </Suspense>
              </ProtectedRoute>
            }
          />
          <Route
            path="/projects/:projectId/designs/:designId/estimate"
            element={
              <ProtectedRoute>
                <Suspense
                  fallback={
                    <main className="grid min-h-screen place-items-center">
                      <p role="status" className="text-sm text-slate-600">
                        Loading estimate…
                      </p>
                    </main>
                  }
                >
                  <EstimatePage />
                </Suspense>
              </ProtectedRoute>
            }
          />
          <Route
            path="/projects/:projectId"
            element={
              <ProtectedRoute>
                <ProjectPage />
              </ProtectedRoute>
            }
          />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}
