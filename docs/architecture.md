# Traceveil architecture

Traceveil is a small monorepo with independently runnable Next.js frontend and FastAPI backend. The dashboard submits images to the API and opens a workspace by investigation ID. The workspace can request local metadata and basic file-integrity analysis. PostgreSQL is provided through Docker Compose but is not connected to the application in this phase.

```text
Browser → Next.js frontend → FastAPI (/api/investigations)
                               ├── SQLite investigation, metadata, and AI report records
                               │   (backend/data)
                               ├── Original files (backend/storage)
                               ├── Local Pillow/hash analysis service
                               └── Optional local Smaug model adapter (cached weights)
```

Uploads are limited to JPEG, PNG, and WebP files up to 10 MB. The API streams each multipart file in bounded chunks to a temporary file, validates it with Pillow, then atomically moves it to a UUID-based storage name. The original filename is retained only as display metadata after reducing it to a basename. SQLite stores an `uploaded` record with basic format, dimensions, MIME type, size, and UTC creation time. Image bytes are served only through an investigation-ID lookup; client input is never used as a filesystem path.

`InvestigationRepository` isolates the local SQLite development store so a future PostgreSQL repository can replace it without changing the API contract. Analysis uses a separate `investigation_analyses` table initialized with `CREATE TABLE IF NOT EXISTS`; one latest `basic-forensics-v1` report is upserted per investigation. Reports persist the hash, signature comparison, extracted metadata, observations, status, and timestamp. This initialization preserves existing investigation records.

The analysis service reads the original stored bytes, calculates SHA-256, checks JPEG/PNG/WebP signatures, and uses Pillow to inspect decoded properties and embedded metadata. It does not re-encode the image or contact external services. Metadata strings are bounded and returned as JSON values, never HTML. GPS coordinate values may be retained in the local report but the UI shows them only inside a collapsed disclosure.

Metadata and signature observations are descriptive. Metadata absence is not treated as suspicious, and extension/MIME inconsistencies are reported neutrally. These checks cannot establish authenticity or manipulation.

AI-image detection is isolated behind `app/services/ai_detection.py`; route code does not load model code or own preprocessing. The selected model is `abacusai/Smaug-AI-Image-Detector` at pinned revision `c7c95951e04a87b884a4ad479401b1128c3903bd`. The adapter follows the model card's EXIF orientation handling and three 528-pixel crop views, averages crop logits, then applies sigmoid. The author's documented 0.5 threshold is used; a configurable ±0.05 default uncertainty band is shown as inconclusive. Scores are model outputs and are not claimed to be calibrated probabilities of origin. The model is lazy-loaded once per process and CPU-heavy inference runs in a worker thread; API startup and health checks do not require weights. The operator downloads weights explicitly. `investigation_ai_detections` stores the latest result per investigation, separate from the Phase 3 report.

The model card reports its own evaluation on OpenFake Reddit, OpenFake Core, and CommunityForensics test sets; those figures are author-reported, not reproduced by Traceveil. The local evaluation script accepts a user-provided dataset with `real/` and `ai-generated/` subdirectories and computes a confusion matrix, accuracy, precision, recall, and F1. Model weights and datasets are never committed. Inference runs inside the backend; images are not sent to an external service. The roughly 0.9 GB model requires more memory than the base API and the model runtime currently requires Python 3.10 or newer. The model may fail on recent or evasive generators, partially AI-edited photos, or distribution-shifted images. This is an imperfect signal and not a verdict. Manipulation detection, region localization, and steganalysis remain future capabilities.
