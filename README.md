# ElevateIQ

ElevateIQ is a zero-cost focused exterior redesign web app. A homeowner uploads a house photo, marks regions, assigns materials, previews the result, saves measurements and estimates, and downloads a PDF report.

**Live application:** https://elevateiq-nnd0.onrender.com

## Features

- User registration, login, logout, and authenticated project ownership
- Project creation, renaming, deletion, and image upload
- Manual polygon region editing with optional local SAM 2.1 Tiny assistance
- Material catalogue and design versions with saved region assignments
- OpenCV mask-based previews and optional Cloudflare FLUX.2 klein previews
- Width/height, length, reference-based, and door-assumption measurements
- Decimal area, quantity, wastage, labour, and cost estimates
- PDF reports containing the source image, redesign preview, measurements, quantities, and costs

## Stack

- Frontend: React 19, Vite, JavaScript, Tailwind CSS, react-konva
- Backend: Python 3.12, FastAPI, SQLAlchemy, SQLite
- Image/PDF: OpenCV, Pillow, ReportLab
- AI: local SAM 2.1 Tiny for segmentation; Cloudflare FLUX.2 klein for optional image generation
- Tests: pytest, Vitest, Testing Library, and Playwright

## Architecture

```mermaid
flowchart LR
    Browser[React + react-konva] -->|HTTP/JSON and cookies| API[FastAPI]
    API --> Auth[Auth and ownership]
    API --> Services[Project, region, design and estimation services]
    Services --> DB[(SQLite)]
    Services --> Files[Image, mask and preview storage]
    Services -->|Optional consent| FLUX[Cloudflare FLUX.2 klein]
    Services -->|Optional local inference| SAM[SAM 2.1 Tiny]
    Services --> PDF[ReportLab PDF]
```

## Workflow

```mermaid
sequenceDiagram
    actor User
    participant App as React app
    participant API as FastAPI
    participant Store as SQLite and storage

    User->>App: Register or log in
    App->>API: Authenticate
    API-->>App: HttpOnly session cookie
    User->>App: Create project and upload photo
    App->>API: POST project and image
    API->>Store: Save project and image
    User->>App: Mark regions and assign materials
    App->>API: Save regions and assignments
    User->>App: Generate preview
    App->>API: POST preview with optional AI consent
    API->>Store: Save generated preview
    User->>App: Enter measurements
    App->>API: POST estimate
    API-->>App: Quantities and INR costs
    User->>App: Download PDF report
    App->>API: GET report
    API-->>User: PDF attachment
```

## Windows setup

Run all repository-root commands below in PowerShell.

```powershell
python -m venv .venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r backend\requirements.txt
if (-not (Test-Path backend\.env)) { Copy-Item backend\.env.example backend\.env }
```

Set `SECRET_KEY` in `backend\.env` to a random value of at least 32 characters. Generate one with:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Start the backend and frontend in separate terminals from the repository root:

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --reload --port 8000
```

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. API documentation is at `http://localhost:8000/docs`.

Optional SAM setup:

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-sam.txt
```

Set `SAM_ENABLED=true` in `backend\.env`. SAM loads lazily on the first assisted selection and is **local only**: project photos are not sent to an external segmentation service.

Optional Cloudflare preview setup requires `CF_ACCOUNT_ID` and `CF_API_TOKEN` only for a configured, explicitly consented, free-available account. A missing configuration or failed request falls back to the OpenCV preview.

## API

All endpoints are under `/api`. Mutating requests require a trusted origin and protected resources require an authenticated owner.

| Area | Methods and paths |
| --- | --- |
| Health | `GET /api/health` |
| Authentication | `POST /api/auth/register`, `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/auth/me` |
| Materials | `GET /api/materials` |
| Projects | `GET/POST /api/projects`, `GET/PUT/DELETE /api/projects/{project_id}` |
| Project images | `POST /api/projects/{project_id}/image`, `GET /api/projects/{project_id}/image` |
| Regions | `GET/POST /api/projects/{project_id}/regions`, `PUT/DELETE /api/projects/{project_id}/regions/{region_id}` |
| SAM | `GET /api/projects/{project_id}/regions/sam-status`, `POST /api/projects/{project_id}/regions/sam-selection` |
| Design versions | `GET/POST /api/projects/{project_id}/design-versions`, `GET/PUT/DELETE /api/projects/{project_id}/design-versions/{version_id}` |
| Assignments | `GET/POST /api/projects/{project_id}/design-versions/{version_id}/assignments`, `GET/PUT/DELETE /api/projects/{project_id}/design-versions/{version_id}/assignments/{region_id}` |
| Estimates | `POST /api/projects/{project_id}/designs/{design_id}/estimate` |
| Previews | `POST/GET /api/projects/{project_id}/designs/{design_id}/preview` |
| Reports | `GET /api/projects/{project_id}/designs/{design_id}/report` |

## Estimation method

Measurements use width and height for area regions, exposed perimeter and height for pillars, or reference scaling for marked reference-based regions. Doors can use an explicit width/height or a 3 ft assumed width. A wall net area excludes overlapping window, door, balcony, pillar, parapet, and gate regions.

Quantities and costs use `Decimal` arithmetic:

- Paint: `area x coats / coverage x (1 + wastage%)`
- Tile: ceiling of `area / tile coverage x (1 + wastage%)`; the seeded 2 ft x 2 ft tile has 4 sq ft coverage, and tile material is charged per purchased square foot
- Other area categories: area x `(1 + wastage%)`
- Linear categories: length x `(1 + wastage%)`
- Material cost: quantity multiplied by the material rate, except tile quantity is multiplied by tile coverage
- Labour cost: area or length multiplied by the saved labour rate

Assignment-level coverage, material rate, labour rate, wastage, and coats can be overridden and are retained for later estimates.

## AI use

- SAM 2.1 Tiny runs locally on CPU only. It is disabled unless enabled and is not used for any cloud request.
- Cloud image generation uses Cloudflare FLUX.2 klein only when account credentials are configured and the user explicitly consents.
- Cloud requests have a 30-second timeout and a per-user limit of three per day. The generated image is cached, resized to the source dimensions, and applied only inside assigned region masks.
- The app falls back to its OpenCV material preview when AI is unavailable, and the most recently selected preview mode is reused for reports.

## Deployment and limitations

The live service is https://elevateiq-nnd0.onrender.com. It is hosted on Render's free tier:

- The service sleeps after inactivity and may take time to wake.
- Render's free-tier filesystem is ephemeral. SQLite data, uploaded images, masks, and previews can reset on restart or redeploy.
- SAM is not installed in the default Render container; enable it only in a deployment that provides the optional dependencies and CPU capacity.
- Cloud AI remains optional and depends on an account having zero-cost FLUX availability.

## Documentation

- [Architecture and technology decisions](documentation/decisions.md)
- [Security audit](documentation/security.md)
- [Known limitations](documentation/limitations.md)
- [Testing guide](documentation/testing.md)
