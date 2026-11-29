import hashlib
from io import BytesIO

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.core.config import Settings, get_settings
from app.main import app
from app.services.forgery_localization import localize_forgery


def make_png(splice=False):
    rng = np.random.default_rng(91)
    pixels = np.full((128, 128, 3), 110, dtype=np.uint8)
    if splice:
        pixels[32:96, 32:96] = rng.integers(0, 256, (64, 64, 3), dtype=np.uint8)
    output = BytesIO(); Image.fromarray(pixels).save(output, "PNG")
    return output.getvalue()


def test_spatial_map_is_real_bounded_and_flat_input_is_low_signal(tmp_path):
    flat = tmp_path / "flat.png"; flat.write_bytes(make_png())
    spliced = tmp_path / "spliced.png"; spliced.write_bytes(make_png(True))
    out = tmp_path / "artifacts"
    flat_result = localize_forgery(investigation_id="flat", path=flat, artifact_dir=out)
    splice_result = localize_forgery(investigation_id="splice", path=spliced, artifact_dir=out)
    assert flat_result.has_significant_localization is False
    assert flat_result.peak_anomaly_score == 0
    assert splice_result.peak_anomaly_score > flat_result.peak_anomaly_score
    assert splice_result.detected_regions
    region = splice_result.detected_regions[0]
    assert region.x >= 0 and region.y >= 0 and region.width > 0 and region.height > 0
    with Image.open(out / "splice.png") as heatmap:
        assert heatmap.format == "PNG" and heatmap.mode == "RGBA" and heatmap.size == (128, 128)


@pytest.fixture
def client(tmp_path):
    settings = Settings(storage_dir=tmp_path / "storage", database_path=tmp_path / "db.sqlite3")
    app.dependency_overrides[get_settings] = lambda: settings
    with TestClient(app) as test_client:
        yield test_client, settings
    app.dependency_overrides.clear()


def test_localization_api_artifact_persistence_cleanup_and_original_immutability(client):
    c, settings = client
    assert c.post("/api/investigations/missing/forgery-localization").status_code == 404
    assert c.get("/api/investigations/missing/forgery-localization/heatmap").status_code == 404
    upload = c.post("/api/investigations", files={"file": ("sample.png", make_png(True), "image/png")}).json()
    ident = upload["id"]; original = settings.storage_dir / f"{ident}.png"
    digest = hashlib.sha256(original.read_bytes()).hexdigest()
    assert c.get(f"/api/investigations/{ident}/forgery-localization").status_code == 404
    assert c.get(f"/api/investigations/{ident}/forgery-localization/heatmap").status_code == 404
    first = c.post(f"/api/investigations/{ident}/forgery-localization")
    assert first.status_code == 200
    assert c.get(f"/api/investigations/{ident}/forgery-localization").json() == first.json()
    artifact = c.get(f"/api/investigations/{ident}/forgery-localization/heatmap")
    assert artifact.status_code == 200 and artifact.headers["content-type"] == "image/png"
    assert artifact.content[:8] == b"\x89PNG\r\n\x1a\n"
    second = c.post(f"/api/investigations/{ident}/forgery-localization")
    assert second.status_code == 200
    assert len(list((settings.storage_dir.parent / "derived" / "forgery-localization").glob("*.png"))) == 1
    assert hashlib.sha256(original.read_bytes()).hexdigest() == digest
    assert c.get(f"/api/investigations/{ident}/forgery-localization").json() == second.json()
    assert c.get(f"/api/investigations/{ident}/forgery-localization/heatmap").status_code == 200
