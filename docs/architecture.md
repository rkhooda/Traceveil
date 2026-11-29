# Traceveil architecture

Traceveil is a small monorepo with independently runnable Next.js frontend and FastAPI backend. The dashboard submits images to the API and opens a workspace by investigation ID. The workspace can request local metadata and basic file-integrity analysis. PostgreSQL is provided through Docker Compose but is not connected to the application in this phase.

```text
Browser → Next.js frontend → FastAPI (/api/investigations)
                               ├── SQLite records and latest analysis
                               │   (backend/data)
                               ├── Original files (backend/storage)
                               └── Local Pillow/hash analysis service
```

Uploads are limited to JPEG, PNG, and WebP files up to 10 MB. The API streams each multipart file in bounded chunks to a temporary file, validates it with Pillow, then atomically moves it to a UUID-based storage name. The original filename is retained only as display metadata after reducing it to a basename. SQLite stores an `uploaded` record with basic format, dimensions, MIME type, size, and UTC creation time. Image bytes are served only through an investigation-ID lookup; client input is never used as a filesystem path.

`InvestigationRepository` isolates the local SQLite development store so a future PostgreSQL repository can replace it without changing the API contract. Analysis uses a separate `investigation_analyses` table initialized with `CREATE TABLE IF NOT EXISTS`; one latest `basic-forensics-v1` report is upserted per investigation. Reports persist the hash, signature comparison, extracted metadata, observations, status, and timestamp. This initialization preserves existing investigation records.

The analysis service reads the original stored bytes, calculates SHA-256, checks JPEG/PNG/WebP signatures, and uses Pillow to inspect decoded properties and embedded metadata. It does not re-encode the image or contact external services. Metadata strings are bounded and returned as JSON values, never HTML. GPS coordinate values may be retained in the local report but the UI shows them only inside a collapsed disclosure.

Metadata and signature observations are descriptive. Metadata absence is not treated as suspicious, and extension/MIME inconsistencies are reported neutrally. These checks cannot establish authenticity or manipulation. AI-generated image detection, manipulation detection, region localization, and steganalysis remain planned capabilities; no models, scores, heatmaps, or forensic conclusions exist.
