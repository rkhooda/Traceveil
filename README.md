# Traceveil

Traceveil is a digital image forensics platform in its foundation phase. The product vision includes image provenance, integrity, and hidden-signal investigation. This phase provides the local application structure and a demo interface only: image analysis, AI models, and forensic results are not implemented.

## Project structure

```text
Traceveil/
├── frontend/                 # Next.js, React, TypeScript, Tailwind
├── backend/                  # FastAPI application and tests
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

See [docs/architecture.md](docs/architecture.md) and [backend/README.md](backend/README.md) for additional context.
