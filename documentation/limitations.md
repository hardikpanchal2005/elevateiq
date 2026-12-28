# Limitations

## Deployment

- The live deployment is https://elevateiq-nnd0.onrender.com.
- Render's free web service sleeps after inactivity. The first request after sleep can be slow.
- Render's free-tier filesystem is ephemeral. SQLite records, uploads, masks, previews, and PDF inputs can be lost when the container restarts or redeploys.
- Durable production storage would require a persistent disk or external database and is not guaranteed to remain free.

## AI

- SAM 2.1 Tiny is local-only segmentation assistance. It is disabled by default and is not present in the normal Render container.
- SAM CPU inference can be slow, model weights must be downloaded when first used, and inference quality varies with the image.
- Cloud image generation uses Cloudflare FLUX.2 klein only with configured credentials and explicit user consent.
- Cloud AI is limited to three requests per user per day and has a 30-second timeout. Missing credentials, provider failures, or quota limits fall back to the local OpenCV preview.
- AI output is generative and not suitable as a precise construction specification.

## Estimation

- Measurements depend on user-entered dimensions or a marked reference scale.
- Wall deductions use geometry and can fall back to rasterized overlap calculation.
- Cost estimates are planning estimates, not contractor quotes, and do not model tax, transport, wastage beyond the configured percentage, or site-specific labour conditions.
- Tile purchase quantities use ceiling rounding, but real supplier packaging and cut-offs may differ.

## Security and dependencies

- SlowAPI rate limits use process memory and reset on restart; they are not shared across multiple workers.
- `pip-audit` reports **CVE-2026-137940 in Pillow 13.0.0**, with no fixed version available in the advisory data at audit time. Pillow processes untrusted uploaded images, so this is an outstanding risk. Rerun the audit and upgrade when a fixed release is available.
- The app uses SQLite and local filesystem storage rather than durable managed services.
