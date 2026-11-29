# Traceveil API

FastAPI service for Traceveil. It provides `/api/health` and image investigation endpoints. The API accepts JPEG, PNG, and WebP images up to 10 MB, validates image content with Pillow, preserves originals in `backend/storage/`, and records metadata in a local SQLite database at `backend/data/investigations.sqlite3`. Both generated paths are ignored by Git. PostgreSQL is not connected yet; see [the architecture notes](../docs/architecture.md).

From the repository root, create and activate a virtual environment, then install dependencies:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.txt
```

Run the API from `backend/` with `uvicorn app.main:app --reload --port 8000`, or run tests from there with `pytest`. `POST /api/investigations` accepts multipart field `file`; `GET /api/investigations` lists records, `GET /api/investigations/{id}` reads metadata, and `GET /api/investigations/{id}/image` serves its original image. Configure `MAX_UPLOAD_SIZE_BYTES` to change the default limit.
