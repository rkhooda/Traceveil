# Traceveil API

FastAPI foundation for Traceveil. The `/api/health` endpoint confirms the API is running. Image analysis is not implemented in this phase.

From the repository root, create and activate a virtual environment, then install dependencies:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.txt
```

Run the API from `backend/` with `uvicorn app.main:app --reload --port 8000`, or run tests from there with `pytest`.
