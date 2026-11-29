# Traceveil

Traceveil is a digital image forensics platform. Phase 2 adds an image upload and investigation workspace for JPEG, PNG, and WebP images up to 10 MB. The app records the source file and basic image properties so future forensic tools have a reliable starting point. Forensic analysis and AI models are not implemented.

## Project structure

```text
Traceveil/
├── frontend/                 # Next.js, React, TypeScript, Tailwind
├── backend/                  # FastAPI application and tests
│   ├── app/api/               # Health and investigation endpoints
│   ├── app/services/          # Upload validation and SQLite repository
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

Investigation records use SQLite as a documented local-development persistence layer; PostgreSQL is configured in Docker Compose but is not yet connected to the application. The workspace currently shows uploaded status and basic image details. AI-image detection, manipulation detection, suspicious-region localization, steganalysis, scores, and forensic conclusions are intentionally not implemented.

See [docs/architecture.md](docs/architecture.md) and [backend/README.md](backend/README.md) for additional context.
