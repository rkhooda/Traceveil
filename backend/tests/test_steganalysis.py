import hashlib
from io import BytesIO

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.core.config import Settings, get_settings
from app.main import app
from app.services.steganalysis import analyze_steganography


def png_bytes(payload=False):
    h=w=128
    # Smooth, deterministic gradient with strongly correlated upper bit planes.
    y,x=np.indices((h,w)); values=((x+y)*2).astype(np.uint8)
    rgb=np.stack([values, np.clip(values+20,0,255), np.clip(values+40,0,255)],axis=2).astype(np.uint8)
    if payload:
        rng=np.random.default_rng(37)
        random_bits=rng.integers(0,2,rgb.shape,dtype=np.uint8)
        rgb=(rgb & 0xfe) | random_bits
    out=BytesIO(); Image.fromarray(rgb).save(out,"PNG")
    return out.getvalue()


def test_gradient_and_sequential_random_lsb_payload_indicators(tmp_path):
    clean=tmp_path/"clean.png"; clean.write_bytes(png_bytes())
    payload=tmp_path/"payload.png"; payload.write_bytes(png_bytes(True))
    clean_report=analyze_steganography(investigation_id="clean",path=clean)
    payload_report=analyze_steganography(investigation_id="payload",path=payload)
    assert clean_report.assessment == "no_strong_stego_indicators"
    assert payload_report.lsb_statistics["lsb_plane_shannon_entropy_bits"] > 0.99
    assert payload_report.lsb_statistics["pair_of_values_p_value"] > clean_report.lsb_statistics["pair_of_values_p_value"]
    assert payload_report.lsb_statistics["pair_equalization_indicator_score"] > clean_report.lsb_statistics["pair_equalization_indicator_score"]
    assert payload_report.assessment == "elevated_stego_indicators"


def test_png_trailing_bytes_and_entropy_are_reported(tmp_path):
    path=tmp_path/"appended.png"; path.write_bytes(png_bytes()+bytes(range(64)))
    report=analyze_steganography(investigation_id="append",path=path)
    assert report.structural_metrics["trailing_bytes"] == 64
    assert report.structural_metrics["trailing_entropy_bits_per_byte"] > 5
    assert "trailing_data_after_format_end" in report.structural_metrics["structural_flags"]
    assert report.assessment == "elevated_stego_indicators"


def test_jpeg_lsb_is_excluded_and_caveat_is_explicit(tmp_path):
    image=Image.fromarray(np.indices((128,128))[1].astype(np.uint8)).convert("RGB")
    path=tmp_path/"lossy.jpg"; image.save(path,"JPEG",quality=85)
    report=analyze_steganography(investigation_id="jpeg",path=path)
    assert report.assessment == "inconclusive"
    assert report.format_context["lossy_compression"] is True
    assert report.format_context["spatial_lsb_status"] == "limited_by_lossy_compression"
    assert report.format_context["spatial_lsb_score_included"] is False


def test_jpeg_eoi_trailing_payload_is_detected(tmp_path):
    image=Image.fromarray(np.indices((80,80))[1].astype(np.uint8)).convert("RGB")
    path=tmp_path/"appended.jpg"; image.save(path,"JPEG",quality=85)
    with path.open("ab") as stream: stream.write(b"private appended segment")
    report=analyze_steganography(investigation_id="jpeg-tail",path=path)
    assert report.structural_metrics["trailing_bytes"] == len(b"private appended segment")
    assert report.assessment == "elevated_stego_indicators"


@pytest.fixture
def client(tmp_path):
    settings=Settings(storage_dir=tmp_path/"storage",database_path=tmp_path/"db.sqlite3")
    app.dependency_overrides[get_settings]=lambda:settings
    with TestClient(app) as c: yield c,settings
    app.dependency_overrides.clear()


def test_api_persistence_reanalysis_and_original_hash_immutability(client):
    c,settings=client
    assert c.post("/api/investigations/missing/steganalysis").status_code == 404
    assert c.get("/api/investigations/missing/steganalysis").status_code == 404
    upload=c.post("/api/investigations",files={"file":("sample.png",png_bytes(True),"image/png")}).json()
    ident=upload["id"]
    assert c.get(f"/api/investigations/{ident}/steganalysis").status_code == 404
    original=settings.storage_dir/f"{ident}.png"
    before=hashlib.sha256(original.read_bytes()).hexdigest()
    first=c.post(f"/api/investigations/{ident}/steganalysis")
    assert first.status_code == 200
    assert c.get(f"/api/investigations/{ident}/steganalysis").json() == first.json()
    second=c.post(f"/api/investigations/{ident}/steganalysis")
    assert second.status_code == 200
    assert c.get(f"/api/investigations/{ident}/steganalysis").json() == second.json()
    assert hashlib.sha256(original.read_bytes()).hexdigest() == before
    from app.services.investigations import InvestigationRepository
    assert InvestigationRepository(settings.database_path).get_steganalysis(ident).assessment == second.json()["assessment"]
