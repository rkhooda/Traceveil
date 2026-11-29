from io import BytesIO

import pytest
from PIL import Image
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.main import app

client = TestClient(app)


def test_health_endpoint() -> None:
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "traceveil-api"}


@pytest.fixture
def isolated_client(tmp_path):
    settings = Settings(
        storage_dir=tmp_path / "storage",
        database_path=tmp_path / "db" / "investigations.sqlite3",
    )
    app.dependency_overrides[get_settings] = lambda: settings
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def image_bytes(image_format: str = "PNG") -> bytes:
    image = Image.new("RGB", (17, 11), color=(40, 120, 80))
    output = BytesIO()
    image.save(output, format=image_format)
    return output.getvalue()


def png_bytes() -> bytes:
    return image_bytes("PNG")


def test_upload_creates_investigation_and_preserves_image(isolated_client) -> None:
    response = isolated_client.post(
        "/api/investigations",
        files={"file": ("evidence.png", png_bytes(), "image/png")},
    )

    assert response.status_code == 201
    data = response.json()
    assert data["id"]
    assert data["status"] == "uploaded"
    assert data["image"] == {
        "original_filename": "evidence.png",
        "mime_type": "image/png",
        "image_format": "PNG",
        "width": 17,
        "height": 11,
        "file_size": len(png_bytes()),
    }
    stored = isolated_client.get(f"/api/investigations/{data['id']}/image")
    assert stored.status_code == 200
    assert stored.headers["content-type"] == "image/png"
    assert stored.content == png_bytes()
    assert isolated_client.get(f"/api/investigations/{data['id']}").json() == data


def test_list_returns_persisted_investigations(isolated_client) -> None:
    created = isolated_client.post(
        "/api/investigations",
        files={"file": ("evidence.png", png_bytes(), "image/png")},
    ).json()

    response = isolated_client.get("/api/investigations")
    assert response.status_code == 200
    assert response.json()["investigations"][0]["id"] == created["id"]


def test_rejects_unsupported_file_type(isolated_client) -> None:
    response = isolated_client.post(
        "/api/investigations",
        files={"file": ("evidence.gif", b"GIF89a", "image/gif")},
    )
    assert response.status_code == 415


@pytest.mark.parametrize(
    ("image_format", "filename", "mime_type"),
    [("JPEG", "photo.jpg", "image/jpeg"), ("PNG", "photo.png", "image/png"), ("WEBP", "photo.webp", "image/webp")],
)
def test_accepts_supported_image_formats(isolated_client, image_format, filename, mime_type) -> None:
    response = isolated_client.post(
        "/api/investigations",
        files={"file": (filename, image_bytes(image_format), mime_type)},
    )
    assert response.status_code == 201
    assert response.json()["image"]["image_format"] == image_format


def test_rejects_mime_and_extension_mismatch(isolated_client) -> None:
    response = isolated_client.post(
        "/api/investigations",
        files={"file": ("evidence.png", png_bytes(), "image/jpeg")},
    )
    assert response.status_code == 415


def test_rejects_oversized_upload(isolated_client) -> None:
    response = isolated_client.post(
        "/api/investigations",
        files={"file": ("large.png", b"x" * (10 * 1024 * 1024 + 1), "image/png")},
    )
    assert response.status_code == 413


@pytest.mark.parametrize("content", [b"not an image", b"\x89PNG\r\n\x1a\ntruncated image data"])
def test_rejects_corrupt_or_invalid_image_bytes(isolated_client, content) -> None:
    response = isolated_client.post(
        "/api/investigations",
        files={"file": ("broken.png", content, "image/png")},
    )
    assert response.status_code == 400


def test_rejects_image_content_that_disagrees_with_extension(isolated_client) -> None:
    response = isolated_client.post(
        "/api/investigations",
        files={"file": ("image.jpg", png_bytes(), "image/jpeg")},
    )
    assert response.status_code == 400


def test_missing_investigation_returns_404(isolated_client) -> None:
    assert isolated_client.get("/api/investigations/missing").status_code == 404
    assert isolated_client.get("/api/investigations/missing/image").status_code == 404


def test_unusual_filename_is_display_only_and_path_is_generated(isolated_client) -> None:
    response = isolated_client.post(
        "/api/investigations",
        files={"file": ("../../..\\private\\portrait.png", png_bytes(), "image/png")},
    )
    assert response.status_code == 201
    data = response.json()
    assert data["image"]["original_filename"] == "portrait.png"
    files = list((isolated_client.app.dependency_overrides[get_settings]().storage_dir).iterdir())
    assert len(files) == 1
    assert files[0].name != "portrait.png"
