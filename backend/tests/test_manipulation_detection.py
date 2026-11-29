from io import BytesIO

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.core.config import Settings, get_settings
from app.main import app
from app.services.manipulation_detection import analyze_manipulation, interpret_indicator_score


def image_bytes(fmt="PNG", patch=False):
    rng = np.random.default_rng(17)
    base = np.tile(np.arange(128, dtype=np.uint8), (128, 1))
    rgb = np.stack([base, base, base], axis=2)
    if patch:
        rgb[32:64, 32:64] = rng.integers(0, 256, (32, 32, 3), dtype=np.uint8)
    output = BytesIO(); Image.fromarray(rgb).save(output, format=fmt)
    return output.getvalue()


def test_metrics_are_deterministic_and_png_has_caveat(tmp_path):
    source = tmp_path / "sample.png"; source.write_bytes(image_bytes())
    before = source.read_bytes()
    first = analyze_manipulation(investigation_id="x", path=source)
    second = analyze_manipulation(investigation_id="x", path=source)
    assert first.ela_metrics == second.ela_metrics
    assert first.noise_consistency_metrics == second.noise_consistency_metrics
    assert first.copy_move_metrics == second.copy_move_metrics
    assert any("Source is PNG" in caveat for caveat in first.format_caveats)
    assert source.read_bytes() == before


def test_spliced_noise_patch_changes_residual_statistics(tmp_path):
    clean = tmp_path / "clean.png"; altered = tmp_path / "altered.png"
    clean.write_bytes(image_bytes()); altered.write_bytes(image_bytes(patch=True))
    a = analyze_manipulation(investigation_id="x", path=clean)
    b = analyze_manipulation(investigation_id="x", path=altered)
    assert b.noise_consistency_metrics["variance_coefficient_of_variation"] != a.noise_consistency_metrics["variance_coefficient_of_variation"]


def test_indicator_threshold_boundary_and_invalid_value():
    assert interpret_indicator_score(0.449999) == "low_manipulation_indicators"
    assert interpret_indicator_score(0.45) == "elevated_manipulation_indicators"
    with pytest.raises(ValueError): interpret_indicator_score(float("nan"))


@pytest.fixture
def client(tmp_path):
    settings = Settings(storage_dir=tmp_path / "storage", database_path=tmp_path / "db.sqlite3")
    app.dependency_overrides[get_settings] = lambda: settings
    with TestClient(app) as test_client:
        yield test_client, settings
    app.dependency_overrides.clear()


def test_api_persists_latest_and_handles_missing_or_corrupt(client):
    test_client, settings = client
    assert test_client.post("/api/investigations/missing/manipulation-detection").status_code == 404
    created = test_client.post("/api/investigations", files={"file": ("s.png", image_bytes(), "image/png")}).json()
    ident = created["id"]
    assert test_client.get(f"/api/investigations/{ident}/manipulation-detection").status_code == 404
    first = test_client.post(f"/api/investigations/{ident}/manipulation-detection")
    assert first.status_code == 200
    assert test_client.get(f"/api/investigations/{ident}/manipulation-detection").json() == first.json()
    from app.services.investigations import InvestigationRepository
    reloaded = InvestigationRepository(settings.database_path)
    assert reloaded.get_manipulation_detection(ident).assessment == first.json()["assessment"]
    second = test_client.post(f"/api/investigations/{ident}/manipulation-detection")
    assert second.status_code == 200
    assert test_client.get(f"/api/investigations/{ident}/manipulation-detection").json() == second.json()
    stored = settings.storage_dir / f"{ident}.png"; stored.write_bytes(b"corrupt")
    assert test_client.post(f"/api/investigations/{ident}/manipulation-detection").status_code == 422
