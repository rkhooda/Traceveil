import asyncio
import os
import tempfile
import unicodedata
import uuid
import warnings
from pathlib import Path, PurePosixPath
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from PIL import Image, UnidentifiedImageError

from app.core.config import Settings, get_settings
from app.schemas.investigation import InvestigationListResponse, InvestigationResponse
from app.services.investigations import InvestigationRepository

router = APIRouter()
MAX_CHUNK_SIZE = 64 * 1024
ALLOWED_TYPES = {
    ".jpg": ("image/jpeg", "JPEG"),
    ".jpeg": ("image/jpeg", "JPEG"),
    ".png": ("image/png", "PNG"),
    ".webp": ("image/webp", "WEBP"),
}


@router.get("/health", tags=["health"])
def health_check() -> dict[str, str]:
    """Report that the API process is available."""
    return {"status": "ok", "service": "traceveil-api"}


def repository(settings: Settings) -> InvestigationRepository:
    return InvestigationRepository(settings.database_path)


def upload_limit_label(maximum_bytes: int) -> str:
    return f"{maximum_bytes / (1024 * 1024):g} MB"


def safe_display_filename(filename: Optional[str]) -> str:
    candidate = PurePosixPath((filename or "image").replace("\\", "/")).name
    cleaned = "".join(character for character in candidate if unicodedata.category(character) != "Cc")
    return (cleaned or "image")[:255]


async def save_bounded_upload(upload: UploadFile, destination: Path, maximum: int) -> int:
    size = 0
    try:
        with destination.open("wb") as output:
            while chunk := await upload.read(MAX_CHUNK_SIZE):
                size += len(chunk)
                if size > maximum:
                    raise HTTPException(
                        status_code=413,
                        detail=f"Image exceeds the {upload_limit_label(maximum)} upload limit.",
                    )
                output.write(chunk)
    except HTTPException:
        destination.unlink(missing_ok=True)
        raise
    except OSError as error:
        destination.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail="The image could not be saved.") from error
    if size == 0:
        destination.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="The uploaded file is empty.")
    return size


def inspect_image(path: Path, expected_format: str) -> tuple[int, int, str]:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(path) as image:
                actual_format = image.format
                image.verify()
            with Image.open(path) as image:
                width, height = image.size
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError, Image.DecompressionBombWarning) as error:
        raise HTTPException(status_code=400, detail="The file is not a valid, supported image.") from error
    if actual_format != expected_format:
        raise HTTPException(status_code=400, detail="The image content does not match its file type.")
    return width, height, actual_format


@router.post("/investigations", response_model=InvestigationResponse, status_code=201, tags=["investigations"])
async def create_investigation(
    file: UploadFile = File(...),
    settings: Settings = Depends(get_settings),
) -> InvestigationResponse:
    original_filename = safe_display_filename(file.filename)
    extension = Path(original_filename).suffix.lower()
    expected = ALLOWED_TYPES.get(extension)
    mime_type = (file.content_type or "").split(";", 1)[0].strip().lower()
    if expected is None or mime_type != expected[0]:
        raise HTTPException(
            status_code=415,
            detail="Unsupported image type. Upload a JPEG, PNG, or WebP file with a matching MIME type.",
        )

    settings.storage_dir.mkdir(parents=True, exist_ok=True)
    file_descriptor, temporary_name = tempfile.mkstemp(prefix="upload-", suffix=".part", dir=settings.storage_dir)
    os.close(file_descriptor)
    temporary_path = Path(temporary_name)
    try:
        file_size = await save_bounded_upload(file, temporary_path, settings.max_upload_size_bytes)
        width, height, image_format = await asyncio.to_thread(inspect_image, temporary_path, expected[1])
        investigation_id = uuid.uuid4().hex
        storage_filename = f"{investigation_id}{extension}"
        stored_path = settings.storage_dir / storage_filename
        temporary_path.replace(stored_path)
        try:
            return repository(settings).create(
                investigation_id=investigation_id,
                original_filename=original_filename,
                storage_filename=storage_filename,
                mime_type=mime_type,
                image_format=image_format,
                width=width,
                height=height,
                file_size=file_size,
            )
        except Exception as error:
            stored_path.unlink(missing_ok=True)
            raise HTTPException(status_code=500, detail="The investigation could not be recorded.") from error
    finally:
        temporary_path.unlink(missing_ok=True)
        await file.close()


@router.get("/investigations", response_model=InvestigationListResponse, tags=["investigations"])
def list_investigations(settings: Settings = Depends(get_settings)) -> InvestigationListResponse:
    return InvestigationListResponse(investigations=repository(settings).list())


@router.get("/investigations/{investigation_id}", response_model=InvestigationResponse, tags=["investigations"])
def get_investigation(
    investigation_id: str,
    settings: Settings = Depends(get_settings),
) -> InvestigationResponse:
    investigation = repository(settings).get_response(investigation_id)
    if investigation is None:
        raise HTTPException(status_code=404, detail="Investigation not found.")
    return investigation


@router.get("/investigations/{investigation_id}/image", tags=["investigations"])
def get_investigation_image(
    investigation_id: str,
    settings: Settings = Depends(get_settings),
) -> FileResponse:
    row = repository(settings).get(investigation_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Investigation not found.")
    image_path = settings.storage_dir / row["storage_filename"]
    if not image_path.is_file():
        raise HTTPException(status_code=404, detail="Stored image is unavailable.")
    return FileResponse(
        image_path,
        media_type=row["mime_type"],
        filename=row["original_filename"],
        content_disposition_type="inline",
    )
