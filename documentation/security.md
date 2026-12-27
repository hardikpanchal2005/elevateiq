# Security audit

Audit date: 2026-12-27

## Scope and findings

The review covered API ownership and file access, uploads, CSRF origin validation,
authentication cookies, rate limits, storage paths, error responses and logs, response
headers, and Git history.

| Severity | Finding | Status |
|---|---|---|
| Medium | Project creation accepted a client-supplied storage path. A user who knew another stored image path could attach it to a new project and access or delete the shared file. | Fixed: project creation no longer accepts paths; file paths are server-generated, shared legacy paths are not served, and deleting an alias does not unlink a shared file. |
| Medium | Unsafe requests with no `Origin` header bypassed origin validation. | Fixed: POST, PUT, PATCH, and DELETE requests without a trusted origin receive 403. |
| Low | Project API responses exposed absolute storage paths. | Fixed: `original_path` is no longer part of the create or response schema. |
| Low | A stored symlink could be returned without resolving it under the storage root. | Fixed: symlink targets are rejected. |
| Low | Validation responses could echo submitted values, including password fields and paths. | Fixed: validation error responses omit the submitted `input`. |

No other missing project-ownership checks were found in the reviewed routes. Health and
material catalog endpoints are intentionally public. Authenticated project, region, design,
preview, estimate, and report operations validate the project owner before accessing
project data or files.

## Controls

- **Uploads:** JPEG and PNG only; file size is capped at 10 MiB, dimensions at 50 megapixels,
  minimum dimensions at 640 × 480, and stored images are resized to at most 2048 pixels on
  either side. Uploads, project creation, SAM selection, preview generation, estimates,
  reports, and region mutations have per-IP limits. Registration and login remain limited
  to five requests per minute.
- **CSRF:** Mutating requests must include an `Origin` matching the configured frontend
  origin or the request origin. Configure `VITE_DEV_ORIGIN` to the deployed frontend origin
  when frontend and API use different origins.
- **Cookies:** The access token is HttpOnly, SameSite=Lax, path `/`, and Secure in
  production. It expires after 15 minutes.
- **Storage:** New paths are assigned during upload. Paths are constrained to
  `backend/storage`, symlinks are rejected, and legacy paths referenced by multiple
  projects cannot be read. Deleting one of multiple aliases leaves the shared file intact.
- **Headers:** API responses include CSP, `X-Content-Type-Options`, `X-Frame-Options`,
  `Referrer-Policy`, and `Permissions-Policy`; HSTS is sent in production. The built
  frontend contains a restrictive CSP meta policy. Vite dev/preview responses also set
  security headers; the dev-only WebSocket allowance is omitted from the built policy.
- **Errors and logs:** Validation errors omit submitted values. Route errors use
  application-level messages rather than returning filesystem paths or exception text.
  SAM diagnostics use the application logger; production log destinations should be
  access-controlled.
- **Git history:** A targeted scan of 21 commits reachable from local Git refs checked
  common AWS, GitHub, Slack, private-key, and credential-assignment patterns. It found no
  high-confidence candidates. This is not a substitute for provider-side secret scanning.

## Dependency audit

Audits were run against `backend/requirements.txt`, `backend/requirements-sam.txt`, and the
frontend npm lockfile. Patched Python dependencies were updated, including FastAPI,
PyJWT, Pillow, python-dotenv, python-multipart, pytest, Torch, and Transformers. The SAM
dependency audit and `npm audit` report no known vulnerabilities.

`pip-audit` still reports **CVE-2026-137940 in Pillow 13.0.0**, with no fixed version in the
advisory data available at audit time. Pillow processes untrusted uploads, so this remains
an outstanding risk; rerun `pip-audit` and upgrade as soon as a fixed release is available.

## Remaining risks and deployment notes

- Per-IP limits use SlowAPI's in-memory storage. They reset on restart and are not shared
  across workers; deploy a shared rate-limit store and configure trusted proxy handling
  before running multiple instances behind a proxy.
- The built frontend's CSP meta tag cannot set `frame-ancestors`. Production static hosting
  should also send the `Content-Security-Policy` and `X-Frame-Options` response headers.
  Serve the app and API over HTTPS in production to make the Secure cookie and HSTS
  effective.
- Dependency scans do not replace a runtime test of the locally loaded SAM 2.1 model.
  Exercise model loading and inference on the target Python/CPU environment before
  enabling SAM in production.
- The Git-history check used targeted patterns rather than a dedicated secret scanner.
  If a credential is suspected, revoke and rotate it even when the scan found no match.
