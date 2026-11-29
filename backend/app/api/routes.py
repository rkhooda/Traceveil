import asyncio
import hashlib
import json
import os
import tempfile
import unicodedata
import uuid
import warnings
from pathlib import Path, PurePosixPath
from typing import Optional
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from PIL import Image, UnidentifiedImageError

from app.core.config import Settings, get_settings
from app.schemas.investigation import AIDetectionResponse, AnalysisResponse, ForgeryLocalizationResponse, FullInvestigationResponse, InvestigationListResponse, InvestigationResponse, InvestigationSummaryResponse, ManipulationDetectionResponse, SteganalysisResponse
from app.services.investigations import InvestigationRepository
from app.services.metadata_analysis import ANALYSIS_TYPE, ImageAnalysisError, analyze_image
from app.services.ai_detection import (
    ANALYSIS_TYPE as AI_DETECTION_TYPE,
    DetectionInferenceError,
    ModelUnavailableError,
    SmaugDetector,
)
from app.services.manipulation_detection import ManipulationAnalysisError, analyze_manipulation
from app.services.forgery_localization import ForgeryLocalizationError, localize_forgery
from app.services.steganalysis import SteganalysisError, analyze_steganography
from app.services.investigation_summary import run_full_investigation, synthesize_summary

router = APIRouter()
_ai_detectors: dict[tuple[str, str, str, str, str, str], SmaugDetector] = {}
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


def save_module_status(data: InvestigationRepository, investigation_id: str, module_name: str, status: str, message: Optional[str] = None) -> None:
    data.save_module_execution_statuses(investigation_id,{module_name:{"status":status,"message":message}})


def ai_detector(settings: Settings) -> SmaugDetector:
    key = (
        settings.ai_detection_model_id,
        settings.ai_detection_model_revision,
        str(settings.ai_detection_model_path or ""),
        str(settings.ai_detection_cache_dir),
        settings.ai_detection_device,
        str(settings.ai_detection_inconclusive_margin),
    )
    if key not in _ai_detectors:
        _ai_detectors[key] = SmaugDetector(settings)
    return _ai_detectors[key]


def stored_image_path(settings: Settings, investigation_id: str, storage_filename: str) -> Path:
    storage_root = settings.storage_dir.resolve()
    candidate = Path(storage_filename)
    if candidate.name != storage_filename or candidate.suffix.lower() not in ALLOWED_TYPES:
        raise HTTPException(status_code=404, detail="Stored image is unavailable.")
    if candidate.name != f"{investigation_id}{candidate.suffix.lower()}":
        raise HTTPException(status_code=404, detail="Stored image is unavailable.")
    image_path = (storage_root / candidate).resolve()
    if not image_path.is_relative_to(storage_root) or not image_path.is_file():
        raise HTTPException(status_code=404, detail="Stored image is unavailable.")
    return image_path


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
    image_path = stored_image_path(settings, investigation_id, row["storage_filename"])
    return FileResponse(
        image_path,
        media_type=row["mime_type"],
        filename=row["original_filename"],
        content_disposition_type="inline",
    )


@router.post(
    "/investigations/{investigation_id}/analyze",
    response_model=AnalysisResponse,
    tags=["analysis"],
)
async def analyze_investigation(
    investigation_id: str,
    settings: Settings = Depends(get_settings),
) -> AnalysisResponse:
    data = repository(settings)
    record = data.get(investigation_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Investigation not found.")
    image_path = stored_image_path(settings, investigation_id, record["storage_filename"])
    try:
        report = await asyncio.to_thread(
            analyze_image,
            investigation_id=investigation_id,
            path=image_path,
            original_filename=record["original_filename"],
            declared_mime_type=record["mime_type"],
        )
    except ImageAnalysisError as error:
        failed_report = AnalysisResponse(
            investigation_id=investigation_id,
            analysis_type=ANALYSIS_TYPE,
            analyzed_at=datetime.now(timezone.utc),
            status="failed",
            error=str(error),
        )
        data.save_analysis(failed_report)
        save_module_status(data,investigation_id,"basic_forensics","failed",str(error))
        raise HTTPException(status_code=422, detail=str(error)) from error
    data.save_analysis(report)
    save_module_status(data,investigation_id,"basic_forensics",report.status)
    return report


@router.get(
    "/investigations/{investigation_id}/analysis",
    response_model=AnalysisResponse,
    tags=["analysis"],
)
def get_investigation_analysis(
    investigation_id: str,
    settings: Settings = Depends(get_settings),
) -> AnalysisResponse:
    data = repository(settings)
    if data.get(investigation_id) is None:
        raise HTTPException(status_code=404, detail="Investigation not found.")
    report = data.get_analysis(investigation_id)
    if report is None:
        raise HTTPException(status_code=404, detail="Analysis has not been run.")
    return report


@router.post(
    "/investigations/{investigation_id}/ai-detection",
    response_model=AIDetectionResponse,
    tags=["ai-detection"],
)
async def run_ai_detection(
    investigation_id: str,
    settings: Settings = Depends(get_settings),
) -> AIDetectionResponse:
    data = repository(settings)
    record = data.get(investigation_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Investigation not found.")
    image_path = stored_image_path(settings, investigation_id, record["storage_filename"])
    detector = ai_detector(settings)
    try:
        report = await asyncio.to_thread(detector.detect, investigation_id=investigation_id, path=image_path)
    except ModelUnavailableError as error:
        data.save_ai_detection(AIDetectionResponse(
            investigation_id=investigation_id,
            analysis_type=AI_DETECTION_TYPE,
            model_id=settings.ai_detection_model_id,
            model_revision=settings.ai_detection_model_revision,
            analyzed_at=datetime.now(timezone.utc),
            status="unavailable",
            error=str(error),
        ))
        save_module_status(data,investigation_id,"ai_detection","unavailable",str(error))
        raise HTTPException(status_code=503, detail=str(error)) from error
    except DetectionInferenceError as error:
        data.save_ai_detection(AIDetectionResponse(
            investigation_id=investigation_id,
            analysis_type=AI_DETECTION_TYPE,
            model_id=settings.ai_detection_model_id,
            model_revision=settings.ai_detection_model_revision,
            analyzed_at=datetime.now(timezone.utc),
            status="failed",
            error=str(error),
        ))
        save_module_status(data,investigation_id,"ai_detection","failed",str(error))
        code = 422 if "unsupported format" in str(error).lower() or "could not be decoded" in str(error).lower() else 500
        raise HTTPException(status_code=code, detail=str(error)) from error
    data.save_ai_detection(report)
    save_module_status(data,investigation_id,"ai_detection","completed")
    return report


@router.get(
    "/investigations/{investigation_id}/ai-detection",
    response_model=AIDetectionResponse,
    tags=["ai-detection"],
)
def get_ai_detection(
    investigation_id: str,
    settings: Settings = Depends(get_settings),
) -> AIDetectionResponse:
    data = repository(settings)
    if data.get(investigation_id) is None:
        raise HTTPException(status_code=404, detail="Investigation not found.")
    report = data.get_ai_detection(investigation_id)
    if report is None:
        raise HTTPException(status_code=404, detail="AI detection has not been run.")
    return report


@router.post("/investigations/{investigation_id}/manipulation-detection", response_model=ManipulationDetectionResponse, tags=["manipulation-detection"])
async def run_manipulation_detection(investigation_id: str, settings: Settings = Depends(get_settings)) -> ManipulationDetectionResponse:
    data = repository(settings)
    record = data.get(investigation_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Investigation not found.")
    image_path = stored_image_path(settings, investigation_id, record["storage_filename"])
    try:
        report = await asyncio.to_thread(analyze_manipulation, investigation_id=investigation_id, path=image_path)
    except ManipulationAnalysisError as error:
        save_module_status(data,investigation_id,"manipulation_detection","failed",str(error))
        raise HTTPException(status_code=422, detail=str(error)) from error
    data.save_manipulation_detection(report)
    save_module_status(data,investigation_id,"manipulation_detection","completed")
    return report


@router.get("/investigations/{investigation_id}/manipulation-detection", response_model=ManipulationDetectionResponse, tags=["manipulation-detection"])
def get_manipulation_detection(investigation_id: str, settings: Settings = Depends(get_settings)) -> ManipulationDetectionResponse:
    data = repository(settings)
    if data.get(investigation_id) is None:
        raise HTTPException(status_code=404, detail="Investigation not found.")
    report = data.get_manipulation_detection(investigation_id)
    if report is None:
        raise HTTPException(status_code=404, detail="Manipulation detection has not been run.")
    return report


def localization_artifact_dir(settings: Settings) -> Path:
    return settings.storage_dir.resolve().parent / "derived" / "forgery-localization"


@router.post("/investigations/{investigation_id}/forgery-localization", response_model=ForgeryLocalizationResponse, tags=["forgery-localization"])
async def run_forgery_localization(investigation_id: str, settings: Settings = Depends(get_settings)) -> ForgeryLocalizationResponse:
    data = repository(settings); record = data.get(investigation_id)
    if record is None: raise HTTPException(status_code=404, detail="Investigation not found.")
    image_path = stored_image_path(settings, investigation_id, record["storage_filename"])
    try:
        report = await asyncio.to_thread(localize_forgery, investigation_id=investigation_id, path=image_path, artifact_dir=localization_artifact_dir(settings))
    except ForgeryLocalizationError as error:
        save_module_status(data,investigation_id,"forgery_localization","failed",str(error))
        raise HTTPException(status_code=422, detail=str(error)) from error
    data.save_forgery_localization(report)
    save_module_status(data,investigation_id,"forgery_localization","completed")
    return report


@router.get("/investigations/{investigation_id}/forgery-localization", response_model=ForgeryLocalizationResponse, tags=["forgery-localization"])
def get_forgery_localization(investigation_id: str, settings: Settings = Depends(get_settings)) -> ForgeryLocalizationResponse:
    data=repository(settings)
    if data.get(investigation_id) is None: raise HTTPException(status_code=404, detail="Investigation not found.")
    report=data.get_forgery_localization(investigation_id)
    if report is None: raise HTTPException(status_code=404, detail="Forgery localization has not been run.")
    return report


@router.get("/investigations/{investigation_id}/forgery-localization/heatmap", tags=["forgery-localization"])
def get_forgery_localization_heatmap(investigation_id: str, settings: Settings = Depends(get_settings)) -> FileResponse:
    data=repository(settings)
    if data.get(investigation_id) is None: raise HTTPException(status_code=404, detail="Investigation not found.")
    report=data.get_forgery_localization(investigation_id)
    if report is None: raise HTTPException(status_code=404, detail="Forgery localization has not been run.")
    filename=report.heatmap_filename
    if filename != f"{investigation_id}.png": raise HTTPException(status_code=404, detail="Heatmap is unavailable.")
    root=localization_artifact_dir(settings).resolve(); target=(root/filename).resolve()
    if not target.is_relative_to(root) or not target.is_file(): raise HTTPException(status_code=404, detail="Heatmap is unavailable.")
    return FileResponse(target,media_type="image/png")


@router.post("/investigations/{investigation_id}/steganalysis", response_model=SteganalysisResponse, tags=["steganalysis"])
async def run_steganalysis(investigation_id: str, settings: Settings = Depends(get_settings)) -> SteganalysisResponse:
    data=repository(settings); record=data.get(investigation_id)
    if record is None: raise HTTPException(status_code=404,detail="Investigation not found.")
    image_path=stored_image_path(settings,investigation_id,record["storage_filename"])
    try:
        report=await asyncio.to_thread(analyze_steganography,investigation_id=investigation_id,path=image_path)
    except SteganalysisError as error:
        save_module_status(data,investigation_id,"steganalysis","failed",str(error))
        raise HTTPException(status_code=422,detail=str(error)) from error
    data.save_steganalysis(report)
    save_module_status(data,investigation_id,"steganalysis","completed")
    return report


@router.get("/investigations/{investigation_id}/steganalysis", response_model=SteganalysisResponse, tags=["steganalysis"])
def get_steganalysis(investigation_id: str, settings: Settings = Depends(get_settings)) -> SteganalysisResponse:
    data=repository(settings)
    if data.get(investigation_id) is None: raise HTTPException(status_code=404,detail="Investigation not found.")
    report=data.get_steganalysis(investigation_id)
    if report is None: raise HTTPException(status_code=404,detail="Steganalysis has not been run.")
    return report


@router.post("/investigations/{investigation_id}/analyze-all", response_model=FullInvestigationResponse, tags=["investigation-report"])
async def analyze_all(investigation_id: str, settings: Settings = Depends(get_settings)) -> FullInvestigationResponse:
    data=repository(settings); record=data.get(investigation_id)
    if record is None: raise HTTPException(status_code=404,detail="Investigation not found.")
    image_path=stored_image_path(settings,investigation_id,record["storage_filename"])
    return await asyncio.to_thread(run_full_investigation,investigation_id=investigation_id,path=image_path,record=record,
        settings=settings,repository=data,detector=ai_detector(settings))


@router.get("/investigations/{investigation_id}/summary", response_model=InvestigationSummaryResponse, tags=["investigation-report"])
def get_investigation_summary(investigation_id: str, settings: Settings = Depends(get_settings)) -> InvestigationSummaryResponse:
    data=repository(settings)
    if data.get(investigation_id) is None: raise HTTPException(status_code=404,detail="Investigation not found.")
    return synthesize_summary(investigation_id,data.get_response(investigation_id),data.report_for_export(investigation_id),data.get_module_execution_statuses(investigation_id))


@router.get("/investigations/{investigation_id}/report/export", tags=["investigation-report"])
def export_investigation_report(investigation_id: str, settings: Settings = Depends(get_settings)) -> Response:
    data=repository(settings)
    if data.get(investigation_id) is None: raise HTTPException(status_code=404,detail="Investigation not found.")
    report_payload={
        "report_version":"1.0",
        "investigation":data.get_response(investigation_id).model_dump(mode="json"),
        "summary":synthesize_summary(investigation_id,data.get_response(investigation_id),data.report_for_export(investigation_id),data.get_module_execution_statuses(investigation_id)).model_dump(mode="json"),
        "analyses":{name:(value.model_dump(mode="json") if value is not None else None) for name,value in data.report_for_export(investigation_id).items()},
        "disclaimer":"This report contains forensic indicators and model outputs, not a verdict. Results can be inconclusive or incomplete and require human interpretation.",
    }
    canonical=json.dumps(report_payload,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode("utf-8")
    export={**report_payload,"integrity":{"algorithm":"SHA-256","sha256":hashlib.sha256(canonical).hexdigest(),"hashes":"canonical report JSON excluding the integrity object"}}
    content=json.dumps(export,ensure_ascii=False,indent=2).encode("utf-8")
    return Response(content=content,media_type="application/json",headers={"Content-Disposition":f'attachment; filename="traceveil-report-{investigation_id}.json"'})
