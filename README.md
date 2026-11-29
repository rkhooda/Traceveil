# Traceveil

Traceveil is a local-first digital image forensics platform for investigating image authenticity, manipulation indicators, and hidden-data signals. It presents independent observations and their limitations instead of issuing a binary real/fake verdict. The project supports academic work aligned with **UN Sustainable Development Goal 16: Peace, Justice and Strong Institutions**, especially responsible assessment of digital evidence.

## Architecture

```mermaid
flowchart LR
  Browser[Next.js investigation workspace] -->|JSON and image API| API[FastAPI]
  API --> Services[Five independent forensic services]
  Services --> DB[(SQLite reports and metadata)]
  Services --> Files[Preserved originals and derived heatmaps]
  AI[Optional local Smaug weights] -. local inference .-> Services
```

The frontend uses Next.js, React, TypeScript, and Tailwind. FastAPI dispatches CPU analysis to worker threads. SQLite stores investigation metadata and one latest structured report per module; the exact uploaded original is stored separately under generated names. Phase 6 heatmaps are derived PNG files under `backend/derived/forgery-localization/`. No image is sent to an external inference service. PostgreSQL in Docker Compose is a development service and is not connected to the application repository layer.

## Forensic modules

| Module | Methods and output | Main limitations |
| --- | --- | --- |
| Basic forensics | SHA-256 of original bytes, signature/format checks, image properties, EXIF, PNG text, ICC/XMP metadata | Metadata can be edited or removed; hash equality identifies byte-identical files but does not prove origin. GPS values may be sensitive. |
| AI-generated image detection | Optional pinned Abacus.AI Smaug model, local inference, three-view score with an inconclusive band | Optional weights are about 878 MB. Model outputs are not calibrated probabilities; generators and distribution shifts can cause false results. |
| Manipulation detection | Q90 JPEG recompression residual statistics, median-filter residual variance consistency, repeated normalized block descriptors | Heuristic image-level indicators; recompression, resizing, retouching, and natural repeated texture affect scores. No pixel localization. |
| Forgery localization | 32px grid of ELA residual means and high-pass noise variance; robust deviations, connected region summaries, transparent RGBA heatmap | Colors show residual anomalies, not proof of tampering. Edges, text, saturated regions, denoising, and recompression may highlight. Coarse grid; no copy-move geometric localization. |
| Steganalysis | JPEG EOI, PNG IEND/CRC/chunk and WebP RIFF inspection; LSB bit balance, entropy, transitions/correlation, PoV chi-square and p-value | Spatial LSB metrics are limited for JPEG/lossy WebP. Natural content can look random-like; adaptive, encrypted, or low-rate payloads may evade checks. No payload is decoded. |

All scores are review indicators, not calibrated probabilities. “No strong indicators observed” is not a clean-image guarantee. Phase 8 combines the independent results but does not replace their methods or limitations.

## Local setup

Requirements: Python 3.9+ for the base backend, Node.js/npm for the frontend. Python 3.10+ is needed for the optional AI runtime.

### Backend

From the repository root:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.txt
cp backend/.env.example backend/.env
cd backend
uvicorn app.main:app --reload --port 8000
```

Backend settings default to `storage/` and `data/investigations.sqlite3` relative to `backend/`. `backend/.env.example` documents `APP_ENV`, `API_CORS_ORIGINS`, `MAX_UPLOAD_SIZE_BYTES`, `STORAGE_DIR`, `DATABASE_PATH`, and optional AI model/cache/device settings. Generated databases, originals, derived heatmaps, model caches, and environment files are ignored by Git.

### Frontend

In another terminal, from the repository root:

```sh
cd frontend
npm install
cp .env.example .env.local
npm run dev
```

The app runs at `http://localhost:3000` and the API at `http://localhost:8000`. `NEXT_PUBLIC_API_URL` configures the API origin; `NEXT_PUBLIC_MAX_UPLOAD_SIZE_BYTES` should match the backend upload limit.

### Optional AI model

The base application and full-investigation workflow work without model weights. To enable local Smaug inference, use a Python 3.10+ environment:

```sh
python3.11 -m venv .venv-ai
source .venv-ai/bin/activate
python -m pip install -r backend/requirements.txt -r backend/requirements-ai.txt
cd backend
python scripts/download_ai_detector.py
uvicorn app.main:app --reload --port 8000
```

Weights are downloaded explicitly into the ignored model cache; API startup does not access the network. Configure `AI_DETECTION_MODEL_ID`, pinned `AI_DETECTION_MODEL_REVISION`, optional `AI_DETECTION_MODEL_PATH`, `AI_DETECTION_CACHE_DIR`, `AI_DETECTION_DEVICE` (`auto`, `cpu`, `mps`, `cuda`), and `AI_DETECTION_INCONCLUSIVE_MARGIN` in `backend/.env`. If weights are unavailable, AI detection is marked unavailable and other analysis modules continue.

## API reference

All routes use the `/api` prefix. `{id}` is the investigation identifier. Analysis reports are latest-only and replaced on rerun.

| Method | Endpoint | Purpose |
| --- | --- | --- |
| GET | `/api/health` | API health |
| POST | `/api/investigations` | Upload a JPEG, PNG, or WebP (`multipart/form-data`, field `file`) |
| GET | `/api/investigations` | List investigations |
| GET | `/api/investigations/{id}` | Investigation metadata |
| GET | `/api/investigations/{id}/image` | Preserved original image |
| POST / GET | `/api/investigations/{id}/analyze` and `/analysis` | Run / retrieve Basic Forensics |
| POST / GET | `/api/investigations/{id}/ai-detection` | Run / retrieve AI detection |
| POST / GET | `/api/investigations/{id}/manipulation-detection` | Run / retrieve manipulation indicators |
| POST / GET | `/api/investigations/{id}/forgery-localization` | Run / retrieve localization metrics |
| GET | `/api/investigations/{id}/forgery-localization/heatmap` | Serve derived heatmap PNG |
| POST / GET | `/api/investigations/{id}/steganalysis` | Run / retrieve steganalysis |
| POST | `/api/investigations/{id}/analyze-all` | Run the five modules and return their execution states plus summary |
| GET | `/api/investigations/{id}/summary` | Assemble latest available module reports into a summary |
| GET | `/api/investigations/{id}/report/export` | Download sanitized JSON report with SHA-256 integrity field |

An analysis GET returns 404 when that module has not run. Summary GET reports pending, failed, or unavailable engines while using any persisted results. The export hash covers canonical JSON for the report payload excluding the integrity object itself.

## Unified investigation and export

Use **Run Full Investigation** in a workspace or call `POST /api/investigations/{id}/analyze-all`. Each analyzer runs independently in a worker thread and saves its own result. Optional AI unavailability or an individual module failure does not stop remaining modules. `GET /summary` synthesizes completed, pending, unavailable, and failed modules; contextual cross-module notes; source-attributed findings; and limitations. The posture is never a verified-authentic or real/fake verdict. **Export JSON Report** downloads investigation metadata, module reports, summary, disclaimer, and integrity hash. **Print / Save PDF Report** uses the browser print dialog and print styles; it does not create a separate server-side PDF artifact.

## Evaluation and verification

No evaluation datasets are included. Use properly licensed, representative, held-out images.

```sh
# Backend tests (offline; optional live model test skips without cached weights)
cd backend
python -m pytest

# Manipulation indicator evaluation layout: authentic/ and manipulated/
python scripts/evaluate_manipulation_detector.py /path/to/evaluation_dataset --threshold 0.45

# AI detector evaluation layout: real/ and ai-generated/ (requires optional model weights)
python scripts/evaluate_ai_detector.py /path/to/ai_dataset --threshold 0.5

# Frontend checks
cd ../frontend
npm run lint
npm run build
```

The evaluation scripts report metrics only for the supplied dataset; they do not establish general detector accuracy.

## Responsible interpretation and privacy

Traceveil is an investigative aid. A score, metadata field, model class, trailing byte sequence, or heatmap is not proof of authenticity, manipulation, AI generation, or covert communication. False positives and false negatives are possible. Review original context, provenance, and independent evidence; do not use one indicator as the basis for consequential claims about a person or image. Keep the original unchanged and handle images, reports, and GPS metadata as potentially sensitive evidence. The optional model and all other forensic analysis run locally; no inference call uploads image content to an external service.

See [docs/architecture.md](docs/architecture.md) and [backend/README.md](backend/README.md) for additional implementation notes.
