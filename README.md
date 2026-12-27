# ElevateIQ

ElevateIQ helps homeowners preview exterior redesigns: upload a house photo, mark regions, apply materials, estimate areas, quantities and costs, save projects, and download PDF reports.

The planned stack and project rules are in [`.github/copilot-instructions.md`](.github/copilot-instructions.md); technology decisions are in [`documentation/decisions.md`](documentation/decisions.md).

Backend environment variable names are listed in [`backend/.env.example`](backend/.env.example). Do not put real credentials in that file.

Set `SECRET_KEY` in `backend/.env` to a randomly generated value of at least 32 characters before starting the API. For example, generate one with `python -c "import secrets; print(secrets.token_urlsafe(48))"`. Set `ENVIRONMENT=production` to enable secure authentication cookies, and configure `VITE_DEV_ORIGIN` to the frontend's development origin when it differs from the default.

## Run locally

Start the API from the repository root:

```powershell
.\backend\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --reload --port 8000
```

In another terminal, start the frontend:

```powershell
cd frontend
npm install
npm run dev
```

Open the URL printed by Vite (usually `http://localhost:5173`). The frontend proxies `/api` requests to `http://localhost:8000`.

Run frontend unit tests and a production build from `frontend/` with `npm test` and `npm run build`. To run the register-to-PDF browser test, install Chromium once with `npx playwright install chromium`, then run `npm run test:e2e` from `frontend/`.

## Deploy to Render for free

Create a Render **Web Service** from this repository, select **Docker** as the runtime, and choose the **Free** instance type. Render will build the root [`Dockerfile`](./Dockerfile), which builds the frontend and runs FastAPI to serve both the API and the React app. The container listens on Render's `PORT`.

Configure these environment variables in the Render service settings:

- `SECRET_KEY`: a unique, randomly generated value of at least 32 characters.
- `ENVIRONMENT`: `production` (also the container default; this enables Secure auth cookies and HSTS).
- `VITE_DEV_ORIGIN`: the service's exact public origin, such as `https://elevateiq.onrender.com`.
- `SAM_ENABLED`: `false` (the container does not install SAM dependencies).

Do not add `.env` files or credentials to the repository or Docker image. The Docker build installs only `backend/requirements.txt`; SAM packages are kept out.

Render's free web services use an ephemeral filesystem. The default SQLite database and uploaded project files are stored in the container and can be lost when the service restarts or redeploys. Durable storage requires a persistent disk or external database, which may incur a charge.

The API seeds an idempotent material catalogue available from `GET /api/materials`. Authenticated project owners manage design versions at `/api/projects/{project_id}/design-versions`; each version supports region material assignments under `/{version_id}/assignments`. Assignment responses retain the catalogue details and rates from the time the material was assigned. Generate and retrieve a mask-based PNG renovation preview at `/api/projects/{project_id}/designs/{design_id}/preview` with `POST` and `GET`, respectively.

The design workspace also offers an optional FLUX.2 klein AI preview. It is disabled by default and requires a separate, explicit consent before the project photo is sent to Cloudflare Workers AI. Configure `CF_ACCOUNT_ID` and `CF_API_TOKEN` in `backend/.env` only when Workers AI is available to your account at zero cost without a payment card; without these values, the app uses its OpenCV material preview. AI requests have a 30-second timeout and a per-user limit of three per day. Successful AI results are cached until the design or source image changes, resized to the original image dimensions, and applied only inside assigned region masks. The preview most recently generated in the selected mode is used by both the comparison view and PDF report.

Optional SAM 2.1 Tiny region assistance runs locally on the CPU; project photos are not sent to an external service. Install its isolated dependencies with `.\backend\.venv\Scripts\python.exe -m pip install -r backend\requirements-sam.txt`, then set `SAM_ENABLED=true` in `backend/.env`. The model and processor load lazily on the first assisted selection; the first use downloads the public model weights. When enabled, click **Use SAM selection**, then click the photo. Review and adjust the simplified polygon, choose its region type, and confirm it. The selection endpoint is project-owner protected and rate-limited; when disabled, its UI control is hidden and manual drawing remains available.

From the design workspace, choose **Estimate this design** to open the estimate screen. Estimate a design with `POST /api/projects/{project_id}/designs/{design_id}/estimate`. Supply per-region `width_ft` and `height_ft`, or `length_ft`; a reference-based measurement supplies `method: "reference_based"` and a matching `plane` for each selected region, alongside `reference.pixel_length` and `reference.real_feet`. Set `assume_door_width: true` to use a 3 ft width for doors without a measured width. Assignment overrides can edit `coverage`, `material_rate`, `labour_rate`, `wastage_percentage`, and `coats`; these settings and measurement methods are retained for later estimates. Areas and costs use Decimal arithmetic. Wall areas exclude overlapping openings and balcony, pillar, parapet, and gate regions once; pillar area uses exposed perimeter multiplied by height. Tile coverage is the area of one tile (4 sq ft for the seeded 2 x 2 ft tile), while its material rate is charged per purchased square foot.

After saving measurements and generating a design preview, use the estimate screen's **Download PDF report** button or request `GET /api/projects/{project_id}/designs/{design_id}/report`. The report includes the original and redesigned images, measurement methods, material quantities, and a cost breakdown recalculated with the same estimator used by the app. Reports require project ownership, a saved preview, and measurements for assigned regions; INR amounts use `Rs.` in the PDF.
