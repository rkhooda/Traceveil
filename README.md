# Traceveil

Traceveil is a digital image forensics platform. The current phases provide image upload, an investigation workspace, local basic metadata and file-integrity analysis, and optional local AI-generated image detection for JPEG, PNG, and WebP images up to 10 MB. Classical image-level manipulation indicators are available; localization and steganalysis are not implemented.

## Project structure

```text
Traceveil/
├── frontend/                 # Next.js, React, TypeScript, Tailwind
├── backend/                  # FastAPI application and tests
│   ├── app/api/               # Health and investigation endpoints
│   ├── app/services/          # Analysis, model adapter, and SQLite repository
│   ├── data/                  # Local SQLite database (generated, ignored)
│   └── storage/               # Original uploaded images (generated, ignored)
├── docs/                     # Architecture notes
├── .env.example              # Local configuration template
├── docker-compose.yml        # Development PostgreSQL service
└── README.md
```

## Prerequisites

- Node.js and npm
- Python 3.9 or newer
- Python 3.10 or newer to install the optional AI detection runtime
- Docker with the Docker Compose plugin (for PostgreSQL)

## Configure local environment

Copy `.env.example` to `.env` and replace `POSTGRES_PASSWORD` with a local password. The root `.env` is ignored by Git. The frontend and backend also run independently using their defaults; set `NEXT_PUBLIC_API_URL` in `frontend/.env.local` only when you need to point the UI at a different API URL.

## Install dependencies

Frontend:

```sh
cd frontend
npm install
```

Backend (from the repository root):

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.txt
```

## Run locally

Start the frontend in one terminal:

```sh
cd frontend
npm run dev
```

Start the backend in another terminal:

```sh
source .venv/bin/activate
cd backend
uvicorn app.main:app --reload --port 8000
```

The frontend is at `http://localhost:3000`; the API health endpoint is `http://localhost:8000/api/health`.

Open **Start an investigation** in the dashboard to upload an image. The browser checks the extension, MIME type, and 10 MB default size limit and shows a local preview; the FastAPI backend repeats validation against the actual image content before storing it. Supported formats are JPEG, PNG, and WebP. Originals are saved unchanged under `backend/storage/` with generated filenames. The SQLite development database at `backend/data/investigations.sqlite3` stores each investigation's metadata and status. Both paths are ignored by Git. Configure `MAX_UPLOAD_SIZE_BYTES` for the backend and `NEXT_PUBLIC_MAX_UPLOAD_SIZE_BYTES` in `frontend/.env.local` together if you change the default.

The backend provides `POST /api/investigations` as a multipart form request with field `file`. A successful response has status `201 Created`, for example:

```json
{
  "id": "a7f8b1c0d2e34f56a1b2c3d4e5f67890",
  "status": "uploaded",
  "created_at": "2026-11-29T12:00:00+00:00",
  "image": {
    "original_filename": "sample.png",
    "mime_type": "image/png",
    "image_format": "PNG",
    "width": 1280,
    "height": 720,
    "file_size": 43812
  }
}
```

Related endpoints: `GET /api/investigations` lists stored records, `GET /api/investigations/{id}` returns one record, and `GET /api/investigations/{id}/image` serves that record's original image for its workspace preview. Set `NEXT_PUBLIC_API_URL` in `frontend/.env.local` if the API is not at `http://localhost:8000`.

### Basic metadata analysis

From an investigation workspace, select **Run Basic Analysis**. `POST /api/investigations/{id}/analyze` inspects the stored original locally and saves the latest report; `GET /api/investigations/{id}/analysis` retrieves it (returns `404` before the first run). Reanalysis recalculates from the original and replaces that investigation's single latest report. The reports are stored in the `investigation_analyses` SQLite table; `CREATE TABLE IF NOT EXISTS` initializes it without replacing existing investigation records.

The report contains a SHA-256 hash of the exact original file bytes, initial file signature and format comparisons, image dimensions/aspect ratio/color mode/channels/alpha/frame count/ICC-profile presence, and available EXIF, PNG text, comments, and selected XMP fields. Missing optional metadata is reported as absent, not as evidence of manipulation. A hash helps compare exact file contents; it does not prove authenticity. Metadata can be edited or removed during normal image workflows, so metadata checks cannot reliably determine whether an image is authentic or manipulated.

GPS coordinates, when available, are stored in the local report and are hidden behind an explicit disclosure in the workspace because they can expose sensitive location information. Images and metadata are not sent to external services. The analysis does not change or recompress the original file.

### AI-generated image detection

Traceveil uses [Abacus.AI's Smaug AI Image Detector](https://huggingface.co/abacusai/Smaug-AI-Image-Detector), pinned to revision `c7c95951e04a87b884a4ad479401b1128c3903bd`. Its model card identifies the Apache 2.0 license, an EmbeddingGemma-2 image encoder with a binary AI-vs-photographic classifier, local CPU/Apple Silicon/CUDA inference, and a model score in `[0,1]`. The published model weights are about 878 MB, with tokenizer and configuration files in addition. The model card reports evaluation on OpenFake Reddit, OpenFake Core, and CommunityForensics, including an average AUC of 0.9816 over its selected 26,070-image test set; these are model-author results and have not been independently reproduced for Traceveil. The card warns that new or evasive generators can bypass detection and partially AI-edited real images may score as photographic. See the [model card](https://huggingface.co/abacusai/Smaug-AI-Image-Detector) and [license](https://huggingface.co/abacusai/Smaug-AI-Image-Detector/blob/main/LICENSE).

The base backend remains usable without model dependencies. For local inference, create a Python 3.10+ environment and install the optional runtime (the core project still supports Python 3.9):

```sh
python3.11 -m venv .venv-ai
source .venv-ai/bin/activate
python -m pip install -r backend/requirements.txt -r backend/requirements-ai.txt
cd backend
python scripts/download_ai_detector.py
uvicorn app.main:app --reload --port 8000
```

The download command fetches the pinned model into ignored `backend/model_cache/`. The API does not download weights at startup and loads the model lazily on the first detection request. Configure `AI_DETECTION_MODEL_ID`, `AI_DETECTION_MODEL_REVISION`, `AI_DETECTION_MODEL_PATH` (optional local repository path), `AI_DETECTION_CACHE_DIR`, and `AI_DETECTION_DEVICE` (`auto`, `cpu`, `mps`, or `cuda`) in `backend/.env` if needed. Images stay in local backend storage and are not sent to external inference services. CPU inference is supported but can be slow and memory-intensive; the model has about 0.4 billion parameters.

From an investigation workspace, **Run AI Image Detection** calls `POST /api/investigations/{id}/ai-detection`; the latest saved result is at `GET /api/investigations/{id}/ai-detection` (404 before a run). Results store the model/revision, model scores, prediction, threshold, timestamp, duration, and status in `investigation_ai_detections`. Reruns replace the latest result and always use the unchanged original. Smaug averages its three crop logits and applies sigmoid, per its model card. Its author-recommended threshold is 0.5; Traceveil uses a configurable ±0.05 tie band to display `inconclusive`. The scores are model outputs and not calibrated probabilities that establish image origin. The detector can produce false positives and false negatives; its prediction is not an authenticity verdict.

To evaluate on a separately obtained, properly licensed dataset, arrange images under `dataset/real/` and `dataset/ai-generated/`, then run from `backend/` with model weights cached:

```sh
python scripts/evaluate_ai_detector.py /path/to/dataset --threshold 0.5
```

The script reports a confusion matrix, accuracy, precision, recall, and F1. No dataset is bundled, and Traceveil publishes no local evaluation scores until this workflow has been run on a suitable held-out dataset. Results from small or nonrepresentative samples do not establish general reliability.

### Image manipulation detection (Phase 5)

Run **Run Manipulation Detection** in an investigation or call `POST /api/investigations/{id}/manipulation-detection`; retrieve its latest saved report with `GET` at the same path (404 before the first successful run). CPU analysis uses the unchanged original, saves one latest JSON report per investigation in `investigation_manipulation_detections`, and returns `assessment`, heuristic `composite_indicator_score`, component measurements, caveats, findings, limitations, method version, UTC timestamp, and elapsed time.

The current deterministic pipeline uses: (1) absolute RGB residuals between the decoded image and an in-memory JPEG quality 90 re-save, summarized by mean, standard deviation, maximum, proportion of 32px blocks whose mean exceeds `max(global mean × 2, global mean + 3)`, and CV of block means; (2) grayscale minus 3×3 median-filter residuals, with 32px block variance CV and robust outlier ratio using `|v - median(v)| > max(3 × 1.4826 × MAD, 1e-6)`; (3) non-overlapping 16px patches represented by normalized 4×4 means quantized at 3 levels, counted as repeated when descriptor keys match and patch origins are at least 32px apart. The component indicator values normalize ELA regional disparity by 1.5, noise variance CV by 2, and repeated-pair ratio ×8, each capped at 1; the composite is their unweighted mean. Scores ≥0.45 are labeled elevated; lower values are low. These thresholds are transparent heuristics, not calibrated probabilities.

Lossless PNG/WebP inputs still produce a controlled JPEG residual, but it describes response to that conversion rather than a history of JPEG encoding; reports say so. Prior JPEG quality, resizing, social-media recompression, denoising, sharpening, and natural repeated textures can affect all indicators. This is image-level evidence only: it cannot prove authenticity, identify a specific editor, or localize suspected pixels. No heatmap is generated.

Evaluate against an independently assembled `authentic/` and `manipulated/` dataset (not included):

```sh
cd backend
python scripts/evaluate_manipulation_detector.py /path/to/evaluation_dataset --threshold 0.45
```

The command reports thresholded accuracy, precision, recall, F1, confusion matrix, and image-format counts. Dataset quality and representativeness determine the usefulness of those metrics.

Start PostgreSQL after configuring `.env`:

```sh
docker compose up -d postgres
```

The service uses a persistent named volume. Stop it with `docker compose down` (the data volume is retained). To remove the local database data as well, use `docker compose down -v`.

## Development commands

| Location | Command | Purpose |
| --- | --- | --- |
| `frontend/` | `npm run dev` | Next.js development server |
| `frontend/` | `npm run lint` | ESLint |
| `frontend/` | `npm run build` | Production build |
| `backend/` | `uvicorn app.main:app --reload --port 8000` | FastAPI development server |
| `backend/` | `pytest` | Backend tests |

Investigation, metadata, and latest AI detection records use SQLite as a documented local-development persistence layer; PostgreSQL is configured in Docker Compose but is not yet connected to the application. Current analysis includes metadata, basic decoded image structure, file signatures, file hashing, and a model-based AI-vs-photographic prediction. Suspicious-region localization, steganalysis, and automated authenticity conclusions are intentionally not implemented.

See [docs/architecture.md](docs/architecture.md) and [backend/README.md](backend/README.md) for additional context.

### Forgery localization and heatmaps (Phase 6)

From an investigation, **Run Forgery Localization** calculates a deterministic spatial map from the unchanged original. `POST /api/investigations/{id}/forgery-localization` creates/replaces the latest localization report and derived PNG; `GET` on the same path retrieves metadata, and `GET /api/investigations/{id}/forgery-localization/heatmap` serves the PNG. Artifacts live under the ignored local derived-artifact directory beside storage; SQLite stores only the artifact filename and structured report.

The method divides the image into 32×32px cells. It computes the mean absolute RGB residual against an in-memory JPEG quality 90 conversion and the variance of grayscale minus a 3×3 median-filter residual. Each map is normalized as positive robust z deviation `(value - median) / (1.4826 × MAD)`, falling back to standard deviation when MAD is zero; the nonnegative deviations are capped at six and averaged into a normalized grid, then bilinearly enlarged for display. Regions are connected 4-neighbor components whose maximum signal is at least three robust deviations, with at least two cells. A concentrated-localization status additionally requires peak normalized score ≥0.25 and at least 1% of grid cells above the outlier threshold. The overlay uses transparent low-signal pixels and a green-to-yellow-to-red scale.

Colors show localized recompression and high-pass residual deviations. Highlighted areas can result from high-contrast edges, text, saturated highlights, natural texture, denoising, sharpening, resizing, or social-media recompression; they are not proof of tampering. A low or diffuse map is reported as no concentrated signal, not as evidence of authenticity. PNG/WebP ELA reflects response to a controlled JPEG conversion, not a history of JPEG recompression. The current method does not localize copy-move matches with geometric verification and does not establish the editing operation or authenticity. Localization does not implement steganalysis or unified reporting.

### Steganalysis (Phase 7)

Run **Run Steganalysis** in an investigation or call `POST /api/investigations/{id}/steganalysis`; `GET` at the same path retrieves the latest saved report (404 before a successful run). The service is local and read-only, runs off the event loop, and updates one JSON report row in `investigation_steganalyses` on rerun. It does not extract or display hidden message contents.

Structural checks inspect raw bytes for content after JPEG EOI, PNG IEND (after parsing each chunk length and CRC), and the declared WebP RIFF boundary. They report exact trailing byte count and Shannon entropy, malformed boundaries, unknown critical PNG chunks, CRC mismatches, and metadata chunks larger than 256 KiB. These are review flags: trailing data and uncommon chunks can have legitimate uses.

For decoded RGB samples, spatial LSB analysis reports the fraction of one bits, binary Shannon entropy, horizontal/vertical transition rate, upper-bit-plane transition rate, and a pair-of-values (PoV) chi-square statistic over frequencies `2k` and `2k+1`. Its p-value is the chi-square survival probability with the observed populated pairs as degrees of freedom. A non-small p-value means equal pair frequencies are not rejected, which is compatible with LSB replacement but not evidence of a payload by itself. An equally weighted indicator combines clipped random-like contributions from bit balance, entropy, transition rate, and PoV compatibility; the report score is a heuristic indicator, never a probability. Structural flags independently raise a bounded review indicator. Results at or above 0.55 are labeled elevated; a lossy file without structural flags is `inconclusive` because decoded spatial LSB statistics are not reliable after JPEG/lossy WebP compression.

LSB distribution tests can be affected by natural image content and may miss low-rate, adaptive, encrypted, or otherwise resistant payloads. Statistical anomalies alone do not prove covert communication; no payload is decoded and no image is guaranteed free of hidden data. Spatial LSB tests are most meaningful for lossless PNG and lossless WebP. JPEG EOI inspection, PNG structure parsing, and WebP RIFF length checks remain available independently of LSB interpretation.

The four spatial indicator components are each clipped to `[0,1]`: bit balance `max(0, 1 - |ratio - 0.5|/0.10)`, LSB entropy `clip((H - 0.80)/0.20)`, spatial transitions `clip((T - 0.25)/0.25)`, and PoV compatibility `clip((p - 0.05)/0.45)`. Their arithmetic mean is the spatial score. Structural score is `0.75` when bytes follow a recognized end boundary, otherwise `min(1, 0.2 × number of structural flags)`. The report composite is the maximum of spatial and structural scores; `0.55` is the elevated indicator boundary. The PoV statistic is `Σ((n₂ₖ - n₂ₖ₊₁)² / ((n₂ₖ+n₂ₖ₊₁)/2))` over populated pairs, with a chi-square survival p-value. These cutoffs are review heuristics and are not calibrated against a representative corpus.
