# Traceveil API

FastAPI service for Traceveil. It provides `/api/health`, image investigation endpoints, and local basic metadata analysis. The API accepts JPEG, PNG, and WebP images up to 10 MB, validates image content with Pillow, preserves originals in `backend/storage/`, and records investigations and latest reports in a local SQLite database at `backend/data/investigations.sqlite3`. Both generated paths are ignored by Git. PostgreSQL is not connected yet; see [the architecture notes](../docs/architecture.md).

From the repository root, create and activate a virtual environment, then install dependencies:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.txt
```

Run the API from `backend/` with `uvicorn app.main:app --reload --port 8000`, or run tests from there with `pytest`. `POST /api/investigations` accepts multipart field `file`; `GET /api/investigations` lists records, `GET /api/investigations/{id}` reads a record, and `GET /api/investigations/{id}/image` serves its original image. `POST /api/investigations/{id}/analyze` creates or replaces the latest `basic-forensics-v1` report; `GET /api/investigations/{id}/analysis` retrieves it. Analysis runs locally and hashes the exact stored original. Configure `MAX_UPLOAD_SIZE_BYTES` to change the default upload limit.
