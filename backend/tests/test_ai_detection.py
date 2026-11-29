from datetime import datetime, timezone
from io import BytesIO
from contextlib import nullcontext

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.core.config import Settings, get_settings
from app.main import app
from app.schemas.investigation import AIDetectionResponse
from app.services.ai_detection import (
    DetectionInferenceError,
    ModelUnavailableError,
    SmaugDetector,
    interpret_ai_score,
)


def make_png() -> bytes:
    image = Image.new("RGB", (40, 30), color=(22, 110, 88))
    output = BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


@pytest.fixture
def detection_client(tmp_path):
    settings = Settings(
        storage_dir=tmp_path / "storage",
        database_path=tmp_path / "db" / "investigations.sqlite3",
    )
    app.dependency_overrides[get_settings] = lambda: settings
    with TestClient(app) as client:
        yield client, settings
    app.dependency_overrides.clear()


@pytest.mark.parametrize(
    ("score", "expected"),
    [(0.9, "ai_generated"), (0.1, "photographic"), (0.45, "inconclusive"), (0.5, "inconclusive"), (0.55, "inconclusive")],
)
def test_interprets_score_with_documented_threshold_and_uncertainty_band(score, expected):
    assert interpret_ai_score(score) == expected


def test_interpret_rejects_invalid_scores():
    with pytest.raises(ValueError):
        interpret_ai_score(float("nan"))


def test_mocked_model_inference_converts_mean_crop_logit_to_sigmoid_score(tmp_path, monkeypatch):
    settings = Settings(database_path=tmp_path / "db.sqlite3", storage_dir=tmp_path / "storage")
    detector = SmaugDetector(settings)
    image_path = tmp_path / "sample.png"
    image_path.write_bytes(make_png())

    class Scores:
        def __init__(self, values):
            self.values = values

        def float(self):
            return self

        def reshape(self, _shape):
            return self

        def mean(self):
            return sum(self.values) / len(self.values)

    class FakeTorch:
        @staticmethod
        def inference_mode():
            return nullcontext()

        @staticmethod
        def sigmoid(value):
            import math

            class Scalar:
                def item(self):
                    return 1 / (1 + math.exp(-value))

            return Scalar()

    class FakeModel:
        def encode(self, inputs, **kwargs):
            assert len(inputs) == 3
            assert all(input_item["image"].mode == "RGB" for input_item in inputs)
            assert kwargs["convert_to_tensor"] is True
            return Scores([1.0, 1.0, 1.0])

    monkeypatch.setattr(detector, "_load_model", lambda: (FakeModel(), FakeTorch()))
    result = detector.detect(investigation_id="mocked", path=image_path)
    assert result.status == "completed"
    assert result.ai_generated_score == pytest.approx(0.731059, abs=1e-6)
    assert result.photographic_score == pytest.approx(1 - result.ai_generated_score)
    assert result.predicted_class == "ai_generated"


def test_upload_and_detection_api_persist_retrieve_and_replace_latest(detection_client, monkeypatch):
    client, settings = detection_client
    uploaded = client.post("/api/investigations", files={"file": ("sample.png", make_png(), "image/png")}).json()
    original = (settings.storage_dir / f"{uploaded['id']}.png").read_bytes()

    class FakeDetector:
        calls = 0

        def detect(self, *, investigation_id, path):
            self.calls += 1
            assert path.read_bytes() == original
            return AIDetectionResponse(
                investigation_id=investigation_id,
                analysis_type="smaug-ai-image-detection-v1",
                model_id="abacusai/Smaug-AI-Image-Detector",
                model_revision="test-revision",
                predicted_class="ai_generated" if self.calls == 1 else "photographic",
                ai_generated_score=0.91 if self.calls == 1 else 0.12,
                photographic_score=0.09 if self.calls == 1 else 0.88,
                analyzed_at=datetime.now(timezone.utc),
                inference_duration_ms=10.0,
                status="completed",
            )

    detector = FakeDetector()
    monkeypatch.setattr("app.api.routes.ai_detector", lambda settings: detector)
    first = client.post(f"/api/investigations/{uploaded['id']}/ai-detection")
    assert first.status_code == 200
    assert first.json()["predicted_class"] == "ai_generated"
    assert client.get(f"/api/investigations/{uploaded['id']}/ai-detection").json() == first.json()

    second = client.post(f"/api/investigations/{uploaded['id']}/ai-detection")
    assert second.status_code == 200
    assert second.json()["predicted_class"] == "photographic"
    assert client.get(f"/api/investigations/{uploaded['id']}/ai-detection").json() == second.json()
    assert (settings.storage_dir / f"{uploaded['id']}.png").read_bytes() == original


def test_detection_missing_investigation_and_unsaved_result_return_404(detection_client):
    client, _ = detection_client
    assert client.get("/api/investigations/missing/ai-detection").status_code == 404
    assert client.post("/api/investigations/missing/ai-detection").status_code == 404
    created = client.post("/api/investigations", files={"file": ("sample.png", make_png(), "image/png")}).json()
    assert client.get(f"/api/investigations/{created['id']}/ai-detection").status_code == 404


def test_model_unavailable_is_safe_and_health_stays_healthy(detection_client, monkeypatch):
    client, _ = detection_client
    created = client.post("/api/investigations", files={"file": ("sample.png", make_png(), "image/png")}).json()

    class MissingDetector:
        def detect(self, **kwargs):
            raise ModelUnavailableError("AI detection model is unavailable. Install the optional AI dependencies and download the pinned weights.")

    monkeypatch.setattr("app.api.routes.ai_detector", lambda settings: MissingDetector())
    response = client.post(f"/api/investigations/{created['id']}/ai-detection")
    assert response.status_code == 503
    assert client.get("/api/health").status_code == 200
    saved = client.get(f"/api/investigations/{created['id']}/ai-detection")
    assert saved.status_code == 200
    assert saved.json()["status"] == "unavailable"
    assert saved.json()["ai_generated_score"] is None


def test_inference_failure_stores_safe_status(detection_client, monkeypatch):
    client, _ = detection_client
    created = client.post("/api/investigations", files={"file": ("sample.png", make_png(), "image/png")}).json()

    class BrokenDetector:
        def detect(self, **kwargs):
            raise DetectionInferenceError("AI detection inference failed. The original image is unchanged; you can retry.")

    monkeypatch.setattr("app.api.routes.ai_detector", lambda settings: BrokenDetector())
    response = client.post(f"/api/investigations/{created['id']}/ai-detection")
    assert response.status_code == 500
    assert client.get(f"/api/investigations/{created['id']}/ai-detection").json()["status"] == "failed"


def test_missing_model_dependencies_are_reported_as_unavailable(tmp_path, monkeypatch):
    settings = Settings(database_path=tmp_path / "db.sqlite3", storage_dir=tmp_path / "storage")
    detector = SmaugDetector(settings)
    # Simulate a base-only installation even when this test environment has the optional runtime.
    import sys
    monkeypatch.setitem(sys.modules, "torch", None)
    with pytest.raises(ModelUnavailableError):
        detector._load_model()


@pytest.mark.integration
def test_actual_model_inference_when_local_model_is_configured(tmp_path):
    settings = Settings(database_path=tmp_path / "db.sqlite3", storage_dir=tmp_path / "storage")
    detector = SmaugDetector(settings)
    if not detector.model_available():
        pytest.skip("Pinned Smaug weights are not cached locally; run backend/scripts/download_ai_detector.py")
    path = tmp_path / "sample.png"
    path.write_bytes(make_png())
    report = detector.detect(investigation_id="integration-test", path=path)
    assert report.status == "completed"
    assert 0 <= report.ai_generated_score <= 1
    assert report.photographic_score == pytest.approx(1 - report.ai_generated_score)
