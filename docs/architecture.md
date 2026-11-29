# Traceveil architecture

Traceveil is a small monorepo with an independently runnable Next.js frontend and FastAPI backend. The dashboard submits images to the API and opens a workspace by investigation ID. PostgreSQL is provided through Docker Compose but is not connected to the application in this phase.

```text
Browser → Next.js frontend → FastAPI (/api/investigations)
                               ├── SQLite metadata (backend/data)
                               └── Original files (backend/storage)
```

Uploads are limited to JPEG, PNG, and WebP files up to 10 MB. The API streams each multipart file in bounded chunks to a temporary file, validates it with Pillow, then atomically moves it to a UUID-based storage name. The original filename is retained only as display metadata after reducing it to a basename. SQLite stores an `uploaded` record with basic format, dimensions, MIME type, size, and UTC creation time. Image bytes are served only through an investigation-ID lookup; client input is never used as a filesystem path.

`InvestigationRepository` isolates the local SQLite development store so a future PostgreSQL repository can replace it without changing the API contract. Local database and image storage are excluded from Git. The original image is preserved unchanged and EXIF metadata is not saved separately.

The workspace presents AI-generated image detection, manipulation detection, region localization, and steganalysis as planned capabilities. No models, analysis jobs, scores, heatmaps, or forensic conclusions exist in this phase.
