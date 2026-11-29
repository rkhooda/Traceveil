import hashlib
from io import BytesIO
from typing import Optional

import pytest
from PIL import Image, PngImagePlugin, TiffImagePlugin
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.main import app
from app.services.metadata_analysis import ImageAnalysisError, analyze_image
from app.services.investigations import InvestigationRepository


@pytest.fixture
def analysis_client(tmp_path):
    settings = Settings(
        storage_dir=tmp_path / "storage",
        database_path=tmp_path / "db" / "investigations.sqlite3",
    )
    app.dependency_overrides[get_settings] = lambda: settings
    with TestClient(app) as test_client:
        yield test_client, settings
    app.dependency_overrides.clear()


def make_png(
    *,
    exif: Optional[Image.Exif] = None,
    text: Optional[dict[str, str]] = None,
    mode: str = "RGB",
    xmp: Optional[str] = None,
) -> bytes:
    image = Image.new(mode, (24, 12), color=(10, 80, 140, 180) if mode == "RGBA" else (10, 80, 140))
    output = BytesIO()
    png_info = PngImagePlugin.PngInfo()
    for key, value in (text or {}).items():
        png_info.add_text(key, value)
    if xmp:
        png_info.add_itxt("XML:com.adobe.xmp", xmp)
    image.save(output, format="PNG", pnginfo=png_info, exif=exif)
    return output.getvalue()


def analyze_bytes(tmp_path, data: bytes, filename: str = "sample.png", mime: str = "image/png"):
    path = tmp_path / "stored-original"
    path.write_bytes(data)
    return analyze_image(
        investigation_id="test-investigation",
        path=path,
        original_filename=filename,
        declared_mime_type=mime,
    )


def test_extracts_basic_image_properties_and_file_hash(tmp_path) -> None:
    original = make_png()
    report = analyze_bytes(tmp_path, original)

    assert report.status == "completed"
    assert report.sha256 == hashlib.sha256(original).hexdigest()
    assert report.signature.detected_signature == "PNG image"
    assert report.signature.signature_matches_format is True
    assert report.metadata.image.image_format == "PNG"
    assert report.metadata.image.width == 24
    assert report.metadata.image.height == 12
    assert report.metadata.image.aspect_ratio == 2
    assert report.metadata.image.color_mode == "RGB"
    assert report.metadata.image.channels == 3
    assert report.metadata.image.file_size == len(original)
    assert report.metadata.exif.present is False
    assert any(item.title == "No EXIF metadata found" for item in report.observations)


def test_extracts_readable_exif_and_png_text(tmp_path) -> None:
    exif = Image.Exif()
    exif[271] = "Traceveil Test Camera"
    exif[272] = "Unit Test 1"
    exif[36867] = "2026:11:29 10:42:00"
    exif[33434] = 0.008
    exif[33437] = 2.8
    exif[34855] = 200
    exif[37386] = 50
    exif[274] = 6
    report = analyze_bytes(tmp_path, make_png(exif=exif, text={"Software": "Traceveil Fixture", "Description": "Test image"}))

    assert report.metadata.exif.present is True
    assert report.metadata.exif.camera_make == "Traceveil Test Camera"
    assert report.metadata.exif.camera_model == "Unit Test 1"
    assert report.metadata.exif.captured_at == "2026:11:29 10:42:00"
    assert report.metadata.exif.aperture == "f/2.8"
    assert report.metadata.exif.iso == "ISO 200"
    assert report.metadata.exif.focal_length == "50 mm"
    assert report.metadata.exif.orientation == "Rotated 90° clockwise"
    assert report.metadata.other.software == "Traceveil Fixture"
    assert report.metadata.other.description == "Test image"


def test_gps_values_are_extracted_for_explicit_privacy_disclosure(tmp_path) -> None:
    exif = Image.Exif()
    exif[34853] = {
        1: "N",
        2: (TiffImagePlugin.IFDRational(37, 1), TiffImagePlugin.IFDRational(48, 1), TiffImagePlugin.IFDRational(30, 1)),
        3: "W",
        4: (TiffImagePlugin.IFDRational(122, 1), TiffImagePlugin.IFDRational(24, 1), TiffImagePlugin.IFDRational(15, 1)),
        5: 0,
        6: TiffImagePlugin.IFDRational(30, 1),
    }
    report = analyze_bytes(tmp_path, make_png(exif=exif))

    assert report.metadata.exif.gps_present is True
    assert report.metadata.exif.gps_details.latitude == pytest.approx(37.80833333)
    assert report.metadata.exif.gps_details.longitude == pytest.approx(-122.40416667)
    assert report.metadata.exif.gps_details.altitude_meters == 30
    location = next(item for item in report.observations if item.title == "Location metadata is present")
    assert "sensitive location" in location.explanation


@pytest.mark.parametrize(
    ("image_format", "filename", "mime", "signature"),
    [
        ("JPEG", "image.jpg", "image/jpeg", "JPEG image"),
        ("PNG", "image.png", "image/png", "PNG image"),
        ("WEBP", "image.webp", "image/webp", "WebP image"),
    ],
)
def test_detects_supported_file_signatures(tmp_path, image_format, filename, mime, signature) -> None:
    image = Image.new("RGB", (8, 4), color=(40, 100, 120))
    output = BytesIO()
    image.save(output, format=image_format)
    report = analyze_bytes(tmp_path, output.getvalue(), filename, mime)
    assert report.signature.detected_signature == signature
    assert report.signature.signature_matches_format is True
    assert report.signature.extension_matches_format is True
    assert report.signature.mime_matches_format is True


def test_reports_extension_and_mime_inconsistency_neutrally(tmp_path) -> None:
    report = analyze_bytes(tmp_path, make_png(), "renamed.jpg", "image/jpeg")

    assert report.signature.decoded_format == "PNG"
    assert report.signature.extension_matches_format is False
    assert report.signature.mime_matches_format is False
    assert any(item.category == "format_inconsistency" for item in report.observations)
    assert all("fake" not in item.title.lower() for item in report.observations)


def test_inspects_alpha_channel_icc_profile_and_multiple_frames(tmp_path) -> None:
    rgba = Image.new("RGBA", (9, 7), color=(10, 30, 60, 120))
    output = BytesIO()
    rgba.save(output, format="PNG", icc_profile=b"local test profile")
    report = analyze_bytes(tmp_path, output.getvalue())
    assert report.metadata.image.has_alpha_channel is True
    assert report.metadata.image.icc_profile_present is True

    frame_one = Image.new("RGB", (8, 8), color="red")
    frame_two = Image.new("RGB", (8, 8), color="blue")
    animated = BytesIO()
    frame_one.save(animated, format="WEBP", save_all=True, append_images=[frame_two], duration=100, loop=0)
    animated_report = analyze_bytes(tmp_path, animated.getvalue(), "animated.webp", "image/webp")
    assert animated_report.metadata.image.frame_count == 2
    assert animated_report.metadata.image.has_multiple_frames is True


def test_untrusted_metadata_is_returned_as_plain_text(tmp_path) -> None:
    value = "<script>alert('not executed')</script>"
    report = analyze_bytes(tmp_path, make_png(text={"Software": value}))
    assert report.metadata.other.software == value


def test_extracts_selected_xmp_fields_and_ignores_malformed_xmp(tmp_path) -> None:
    xmp = '<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"><rdf:Description xmlns:xmp="http://ns.adobe.com/xap/1.0/" xmp:CreatorTool="Local Fixture" xmp:CreateDate="2026-11-29T10:00:00Z" /></rdf:RDF></x:xmpmeta>'
    report = analyze_bytes(tmp_path, make_png(xmp=xmp))
    assert report.metadata.other.xmp_present is True
    assert report.metadata.other.xmp_fields["CreatorTool"] == "Local Fixture"
    assert report.metadata.other.xmp_fields["CreateDate"] == "2026-11-29T10:00:00Z"

    malformed = analyze_bytes(tmp_path, make_png(xmp="<xmp>broken"))
    assert malformed.metadata.other.xmp_present is True
    assert malformed.metadata.other.xmp_fields == {}


def test_rejects_corrupted_image_data(tmp_path) -> None:
    with pytest.raises(ImageAnalysisError, match="not a valid supported image"):
        analyze_bytes(tmp_path, b"not an image")


def test_analysis_api_persists_and_reanalysis_updates_single_result(analysis_client) -> None:
    client, settings = analysis_client
    original = make_png()
    created = client.post(
        "/api/investigations",
        files={"file": ("evidence.png", original, "image/png")},
    ).json()
    investigation_id = created["id"]

    assert client.get(f"/api/investigations/{investigation_id}/analysis").status_code == 404
    first = client.post(f"/api/investigations/{investigation_id}/analyze")
    assert first.status_code == 200
    report = first.json()
    assert report["status"] == "completed"
    assert report["sha256"] == hashlib.sha256(original).hexdigest()
    assert report["signature"]["detected_signature"] == "PNG image"
    assert client.get(f"/api/investigations/{investigation_id}/analysis").json() == report

    second = client.post(f"/api/investigations/{investigation_id}/analyze")
    assert second.status_code == 200
    assert second.json()["sha256"] == report["sha256"]
    repository = InvestigationRepository(settings.database_path)
    with repository._connect() as connection:
        count = connection.execute(
            "SELECT COUNT(*) FROM investigation_analyses WHERE investigation_id = ?",
            (investigation_id,),
        ).fetchone()[0]
    assert count == 1
    assert client.get(f"/api/investigations/{investigation_id}/image").content == original


def test_analysis_api_missing_investigation_returns_404(analysis_client) -> None:
    client, _ = analysis_client
    assert client.post("/api/investigations/missing/analyze").status_code == 404
    assert client.get("/api/investigations/missing/analysis").status_code == 404


def test_analysis_schema_initialization_preserves_existing_phase_two_records(tmp_path) -> None:
    database_path = tmp_path / "investigations.sqlite3"
    initial_repository = InvestigationRepository(database_path)
    initial_repository.create(
        investigation_id="existing-investigation",
        original_filename="existing.png",
        storage_filename="existing-investigation.png",
        mime_type="image/png",
        image_format="PNG",
        width=24,
        height=12,
        file_size=123,
    )

    upgraded_repository = InvestigationRepository(database_path)
    existing = upgraded_repository.get_response("existing-investigation")
    assert existing is not None
    assert existing.image.original_filename == "existing.png"
    assert upgraded_repository.get_analysis("existing-investigation") is None


def test_failed_analysis_is_persisted_without_internal_paths(analysis_client) -> None:
    client, settings = analysis_client
    created = client.post(
        "/api/investigations",
        files={"file": ("evidence.png", make_png(), "image/png")},
    ).json()
    record = InvestigationRepository(settings.database_path).get(created["id"])
    (settings.storage_dir / record["storage_filename"]).write_bytes(b"corrupt after upload")

    response = client.post(f"/api/investigations/{created['id']}/analyze")
    assert response.status_code == 422
    assert str(settings.storage_dir) not in response.text
    saved = client.get(f"/api/investigations/{created['id']}/analysis").json()
    assert saved["status"] == "failed"
    assert saved["sha256"] is None
