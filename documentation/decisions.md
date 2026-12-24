# ElevateIQ technology decisions

All phases are in scope, including AI features and Render deployment. Keep the implementation within the zero-cost constraint: no service or package may require payment or a card. Cloud services must remain within free access and usage limits. Render free storage is temporary, so uploaded photos and generated files stored there are not durable.

| Area | Choice | Why | Alternative rejected |
| --- | --- | --- | --- |
| Frontend framework and tooling | React, Vite, JavaScript | Component-based UI with a fast, simple development and build workflow; JavaScript keeps the initial setup approachable. | Next.js: server-rendering and full-stack features are unnecessary for this client-led app and add deployment complexity. TypeScript: useful for larger codebases, but not required for this foundation. |
| Styling | Tailwind CSS | Enables consistent, responsive styling directly in components without introducing a paid design system. | A component library: adds a dependency and can constrain the custom image-editing interface. |
| Canvas editing | react-konva | Provides React-friendly interactive canvas layers for marking and editing image regions. | A hand-built Canvas API: requires more low-level event, hit-testing, and rendering code. |
| Backend | Python 3.12 and FastAPI | Python fits the image-processing and AI ecosystem; FastAPI provides typed request validation and straightforward API routes. | Django: its integrated admin and broader framework are unnecessary for a focused API. |
| Persistence | SQLAlchemy and SQLite | SQLAlchemy separates persistence logic from routes; SQLite requires no paid managed database or separate server. | A hosted database: introduces a service dependency and may require payment or a card. |
| Image processing | OpenCV and Pillow | OpenCV supports image and mask operations; Pillow handles common image loading and transformations. | A paid hosted image-processing service: violates the zero-cost requirement and sends homeowner photos off-app. |
| PDF reports | ReportLab | Generates downloadable reports in the backend without a paid document service. | A hosted PDF-generation API: adds a network dependency and may require payment. |
| AI segmentation | SAM 2.1 Tiny, local only | Keeps segmentation inference on the user's own deployment and avoids sending photos to a segmentation service. | Cloud segmentation: creates privacy, availability, and cost dependencies. |
| AI image generation | Cloudflare FLUX.2 klein | Provides the selected cloud image-generation path when accessible at no cost without a payment method or card. | Paid image-generation APIs or hosted paid inference: incompatible with the zero-cost constraint. Running a larger generator locally: exceeds the intended lightweight local segmentation setup. |
| Backend tests | pytest | Established Python test runner suited to FastAPI services and API tests. | A paid hosted testing service: not needed and conflicts with the zero-cost constraint. |
| Frontend tests | Vitest | Works naturally with Vite and supports fast component and unit tests. | Jest: adds a separate configuration path where Vite-native tooling is available. |
| Browser tests | Playwright | Exercises complete homeowner workflows in a real browser. | A paid browser-testing platform: unnecessary for local browser automation. |
| Deployment | Render free tier | Keeps deployment in scope while allowing a no-cost initial deployment. | A paid hosting tier: violates the zero-cost constraint. Render free storage is temporary; durable uploads and generated files must not be assumed to survive restarts or redeployments. |

## FLUX image trial outcome

The first invocation used the example image path literally, and Pillow raised `FileNotFoundError` before any Cloudflare request. No image was generated or saved; rerun with an existing image path to complete the model trial.
