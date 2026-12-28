# Testing

## Backend

Run from the repository root:

```powershell
python -m pytest backend
```

Current result: 93 tests passed.

The suite covers authentication, project ownership, image uploads, regions, SAM status/selection, materials, design versions and assignments, estimation, previews, reports, and API behavior.

## Frontend unit tests

Run from the repository root:

```powershell
cd frontend
npm install
npm test -- --run
```

Current result: 3 test files and 29 tests passed.

## Frontend build

```powershell
cd frontend
npm run build
```

The production build completed successfully. The backend serves `frontend/dist` when it is present.

## Browser test

Install Chromium once:

```powershell
cd frontend
npx playwright install chromium
```

Run the end-to-end register-to-PDF workflow:

```powershell
npm run test:e2e
```

The test starts a Vite server according to `frontend/playwright.config.js`. The backend must be running and reachable for a full run.
Current result: 1 Playwright test passed, covering registration, project creation, image upload, region drawing, material assignment, preview generation, estimation, and PDF download.

## Live verification

The deployed health endpoint was verified on 2026-12-28:

```text
GET https://elevateiq-nnd0.onrender.com/api/health
HTTP 200
{"status":"ok"}
```
