from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field


class ImageMetadata(BaseModel):
    original_filename: str
    mime_type: str
    image_format: str
    width: int
    height: int
    file_size: int


class InvestigationResponse(BaseModel):
    id: str
    status: Literal["uploaded", "queued", "processing", "completed", "failed"]
    created_at: datetime
    image: ImageMetadata


class InvestigationListResponse(BaseModel):
    investigations: list[InvestigationResponse]


class FileSignature(BaseModel):
    file_extension: str
    declared_mime_type: str
    signature_hex: str
    detected_signature: Optional[str]
    decoded_format: str
    extension_matches_format: bool
    mime_matches_format: bool
    signature_matches_format: bool


class ImageProperties(BaseModel):
    image_format: str
    width: int
    height: int
    aspect_ratio: float
    color_mode: str
    channels: int
    has_alpha_channel: bool
    frame_count: int
    has_multiple_frames: bool
    file_size: int
    file_extension: str
    decoded_format: str
    icc_profile_present: bool


class GPSMetadata(BaseModel):
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    altitude_meters: Optional[float] = None


class ExifMetadata(BaseModel):
    present: bool
    camera_make: Optional[str] = None
    camera_model: Optional[str] = None
    lens_model: Optional[str] = None
    captured_at: Optional[str] = None
    exposure_time: Optional[str] = None
    aperture: Optional[str] = None
    iso: Optional[str] = None
    focal_length: Optional[str] = None
    orientation: Optional[str] = None
    gps_present: bool = False
    gps_details: Optional[GPSMetadata] = None
    additional_fields: dict[str, str] = Field(default_factory=dict)


class OtherMetadata(BaseModel):
    software: Optional[str] = None
    description: Optional[str] = None
    comment: Optional[str] = None
    png_text: dict[str, str] = Field(default_factory=dict)
    xmp_present: bool = False
    xmp_fields: dict[str, str] = Field(default_factory=dict)


class ExtractedMetadata(BaseModel):
    image: ImageProperties
    exif: ExifMetadata
    other: OtherMetadata


class ForensicObservation(BaseModel):
    title: str
    explanation: str
    category: Literal["informational", "requires_review", "format_inconsistency"]


class AnalysisResponse(BaseModel):
    investigation_id: str
    analysis_type: str
    analyzed_at: datetime
    status: Literal["completed", "failed"]
    sha256: Optional[str] = None
    signature: Optional[FileSignature] = None
    metadata: Optional[ExtractedMetadata] = None
    observations: list[ForensicObservation] = Field(default_factory=list)
    error: Optional[str] = None


class AIDetectionResponse(BaseModel):
    investigation_id: str
    analysis_type: str
    model_id: str
    model_revision: Optional[str] = None
    predicted_class: Optional[Literal["ai_generated", "photographic", "inconclusive"]] = None
    ai_generated_score: Optional[float] = None
    photographic_score: Optional[float] = None
    score_kind: str = "model score; not a calibrated probability of origin"
    decision_threshold: float = 0.5
    inconclusive_margin: float = 0.05
    analyzed_at: datetime
    inference_duration_ms: Optional[float] = None
    status: Literal["completed", "unavailable", "failed"]
    error: Optional[str] = None


class ManipulationDetectionResponse(BaseModel):
    investigation_id: str
    analysis_type: str
    assessment: Literal["low_manipulation_indicators", "elevated_manipulation_indicators", "inconclusive"]
    composite_indicator_score: float = Field(ge=0, le=1)
    score_kind: str = "heuristic forensic indicator; not a probability of manipulation"
    ela_metrics: dict
    noise_consistency_metrics: dict
    copy_move_metrics: dict
    format_caveats: list[str]
    findings: list[str]
    limitations: list[str]
    method_version: str
    analyzed_at: datetime
    inference_duration_ms: float
    status: Literal["completed", "failed"]
    error: Optional[str] = None


class LocalizedRegion(BaseModel):
    x: int
    y: int
    width: int
    height: int
    relative_intensity: float = Field(ge=0, le=1)
    signal_type: str


class ForgeryLocalizationResponse(BaseModel):
    investigation_id: str
    analysis_type: str
    localization_method: str
    source_format: str
    image_width: int
    image_height: int
    heatmap_filename: str
    has_significant_localization: bool
    peak_anomaly_score: float = Field(ge=0, le=1)
    anomalous_area_ratio: float = Field(ge=0, le=1)
    detected_regions: list[LocalizedRegion]
    findings: list[str]
    limitations: list[str]
    analysis_timestamp: datetime
    duration_ms: float
    status: Literal["completed", "failed"]
    error: Optional[str] = None


class SteganalysisResponse(BaseModel):
    investigation_id: str
    analysis_type: str
    assessment: Literal["no_strong_stego_indicators", "elevated_stego_indicators", "inconclusive"]
    composite_indicator_score: float = Field(ge=0, le=1)
    score_kind: str = "statistical indicator score; not a probability or payload verdict"
    structural_metrics: dict
    lsb_statistics: dict
    format_context: dict
    findings: list[str]
    limitations: list[str]
    method_version: str
    analysis_timestamp: datetime
    duration_ms: float
    status: Literal["completed", "failed"]
    error: Optional[str] = None


class SummaryFinding(BaseModel):
    source_module: str
    title: str
    detail: str


class InvestigationSummaryResponse(BaseModel):
    investigation_id: str
    generated_at: datetime
    module_statuses: dict[str, Literal["completed", "pending", "unavailable", "failed"]]
    completed_modules: list[str]
    pending_modules: list[str]
    unavailable_modules: list[str]
    failed_modules: list[str]
    overall_risk_profile: Literal["no_elevated_indicators_observed", "localized_or_statistical_anomalies_detected", "multiple_elevated_indicators", "incomplete_or_inconclusive"]
    key_findings: list[SummaryFinding]
    cross_module_notes: list[str]
    limitations_summary: list[str]


class ModuleExecutionStatus(BaseModel):
    status: Literal["completed", "unavailable", "failed"]
    message: Optional[str] = None


class FullInvestigationResponse(BaseModel):
    summary: InvestigationSummaryResponse
    module_execution_statuses: dict[str, ModuleExecutionStatus]
