# ElevateIQ

ElevateIQ is a web app where a homeowner uploads a house exterior photo, marks regions, applies materials, previews the redesign, gets area, quantity and cost estimates, saves projects, and downloads a PDF report.

## Project rules

- **Stack:** React + Vite + JavaScript + Tailwind CSS + react-konva; Python 3.12 + FastAPI + SQLAlchemy + SQLite; OpenCV, Pillow, and ReportLab; pytest, Vitest, and Playwright.
- **AI:** SAM 2.1 Tiny runs locally only. Use Cloudflare FLUX.2 klein for cloud image generation only when available at zero cost without a payment method or card.
- **Zero cost:** Do not add or use any service or package that requires payment or a payment card. Stay within free usage limits.
- **TDD:** Write a failing test first, then implement the smallest change that makes it pass.
- **Backend structure:** Keep routes thin; put business logic in `backend/app/services`.
- **Backend commands:** Run backend commands from the repository root, for example `python -m pytest backend`.
- **Backend imports:** Import application modules from `backend.app`.
- **Data correctness:** Use `Decimal` for quantities and money. Validate input with Pydantic. Check project ownership on every protected request.
- **Secrets:** Never hardcode, print, or commit secrets. Use environment variables and keep real `.env` files out of version control.
- **Git:** Make one commit per task using Conventional Commits, only after tests pass. Never rewrite history. Do not push.
