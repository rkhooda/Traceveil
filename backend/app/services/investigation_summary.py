"""Orchestrate independent local analyzers and synthesize a non-verdict summary."""
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from app.core.config import Settings
from app.schemas.investigation import (
    AIDetectionResponse, AnalysisResponse, ForgeryLocalizationResponse,
    FullInvestigationResponse, InvestigationSummaryResponse, ManipulationDetectionResponse,
    ModuleExecutionStatus, SteganalysisResponse, SummaryFinding,
)
from app.services.ai_detection import DetectionInferenceError, ModelUnavailableError, SmaugDetector
from app.services.forgery_localization import ForgeryLocalizationError, localize_forgery
from app.services.manipulation_detection import ManipulationAnalysisError, analyze_manipulation
from app.services.metadata_analysis import ImageAnalysisError, analyze_image
from app.services.steganalysis import SteganalysisError, analyze_steganography

MODULES = ["basic_forensics", "ai_detection", "manipulation_detection", "forgery_localization", "steganalysis"]
LIMITATIONS = [
    "Forensic indicators and model outputs are not proof of authenticity, manipulation, AI origin, or covert communication.",
    "Each method has format, content, and distribution limitations; interpret findings with source context and human review.",
    "Unavailable, failed, pending, or inconclusive module results do not establish that no relevant signal exists.",
]


def _report_status(report: Any) -> str:
    status = getattr(report, "status", None)
    if status == "unavailable": return "unavailable"
    if status == "failed": return "failed"
    if status == "completed": return "completed"
    return "pending"


def synthesize_summary(investigation_id: str, metadata: Any, reports: dict[str, Any], status_overrides: Optional[dict] = None) -> InvestigationSummaryResponse:
    statuses={name: _report_status(reports.get(name)) for name in MODULES}
    for name, value in (status_overrides or {}).items():
        if name in statuses and value.get("status") in {"failed", "unavailable"}:
            statuses[name]=value["status"]
    completed=[n for n,s in statuses.items() if s=="completed"]
    pending=[n for n,s in statuses.items() if s=="pending"]
    unavailable=[n for n,s in statuses.items() if s=="unavailable"]
    failed=[n for n,s in statuses.items() if s=="failed"]
    findings=[]; elevated=set(); inconclusive=False
    basic=reports.get("basic_forensics")
    if basic and basic.status=="completed" and statuses["basic_forensics"]=="completed":
        if basic.sha256: findings.append(SummaryFinding(source_module="basic_forensics",title="Original file fingerprint recorded",detail=f"SHA-256: {basic.sha256}. This identifies the analyzed bytes; it does not prove origin."))
        if basic.observations:
            for item in basic.observations:
                findings.append(SummaryFinding(source_module="basic_forensics",title=item.title,detail=item.explanation))
        if basic.metadata and basic.metadata.other.software:
            findings.append(SummaryFinding(source_module="basic_forensics",title="Software metadata present",detail=f"Embedded software field: {basic.metadata.other.software}. Metadata fields can be edited or preserved by ordinary workflows."))
    ai=reports.get("ai_detection")
    if ai and ai.status=="completed" and statuses["ai_detection"]=="completed":
        findings.append(SummaryFinding(source_module="ai_detection",title="AI-image model result",detail=f"Model class: {ai.predicted_class}; model score: {ai.ai_generated_score}. This is a model output, not an origin verdict."))
        if ai.predicted_class=="ai_generated": elevated.add("ai_detection")
        if ai.predicted_class=="inconclusive": inconclusive=True
    manip=reports.get("manipulation_detection")
    if manip and manip.status=="completed" and statuses["manipulation_detection"]=="completed":
        findings.append(SummaryFinding(source_module="manipulation_detection",title="Manipulation indicators",detail=f"Assessment: {manip.assessment}; heuristic indicator score: {manip.composite_indicator_score:.3f}."))
        for item in manip.findings[:3]: findings.append(SummaryFinding(source_module="manipulation_detection",title="Measured manipulation signal",detail=item))
        if manip.assessment=="elevated_manipulation_indicators": elevated.add("manipulation_detection")
        if manip.assessment=="inconclusive": inconclusive=True
    localization=reports.get("forgery_localization")
    if localization and localization.status=="completed" and statuses["forgery_localization"]=="completed":
        findings.append(SummaryFinding(source_module="forgery_localization",title="Spatial localization",detail=f"Concentrated residual regions: {localization.has_significant_localization}; peak score: {localization.peak_anomaly_score:.3f}; reported regions: {len(localization.detected_regions)}."))
        if localization.has_significant_localization: elevated.add("forgery_localization")
        else: inconclusive=True
    stego=reports.get("steganalysis")
    if stego and stego.status=="completed" and statuses["steganalysis"]=="completed":
        findings.append(SummaryFinding(source_module="steganalysis",title="Structural and LSB indicators",detail=f"Assessment: {stego.assessment}; indicator score: {stego.composite_indicator_score:.3f}; trailing bytes: {stego.structural_metrics.get('trailing_bytes', 0)}."))
        if stego.assessment=="elevated_stego_indicators": elevated.add("steganalysis")
        if stego.assessment=="inconclusive": inconclusive=True
    notes=[]
    software=bool(basic and basic.metadata and basic.metadata.other.software)
    if software and ("manipulation_detection" in elevated or "forgery_localization" in elevated):
        notes.append("Software metadata and elevated manipulation/localization indicators coexist; metadata may be benign or edited, so this is contextual correlation rather than proof.")
    if stego and statuses["steganalysis"]=="completed" and stego.format_context.get("lossy_compression"):
        notes.append("Lossy image compression limits the spatial LSB interpretation; structural container checks remain separately useful.")
    if localization and statuses["forgery_localization"]=="completed" and not localization.has_significant_localization:
        notes.append("Localization found no concentrated high-signal region; diffuse or low-signal results are inconclusive.")
    if len(elevated)>=2: profile="multiple_elevated_indicators"
    elif elevated: profile="localized_or_statistical_anomalies_detected"
    elif pending or unavailable or failed or inconclusive: profile="incomplete_or_inconclusive"
    else: profile="no_elevated_indicators_observed"
    unique_findings=[]; seen_findings=set()
    for finding in findings:
        key=(finding.source_module,finding.title,finding.detail)
        if key not in seen_findings:
            seen_findings.add(key); unique_findings.append(finding)
    notes=list(dict.fromkeys(notes))
    return InvestigationSummaryResponse(investigation_id=investigation_id,generated_at=datetime.now(timezone.utc),module_statuses=statuses,
        completed_modules=completed,pending_modules=pending,unavailable_modules=unavailable,failed_modules=failed,
        overall_risk_profile=profile,key_findings=unique_findings,cross_module_notes=notes,limitations_summary=LIMITATIONS)


def run_full_investigation(*, investigation_id: str, path: Path, record: Any, settings: Settings, repository: Any, detector: SmaugDetector) -> FullInvestigationResponse:
    """Run each analyzer independently in this worker thread; a failure never stops the remaining modules."""
    statuses: dict[str, ModuleExecutionStatus]={}
    try:
        report=analyze_image(investigation_id=investigation_id,path=path,original_filename=record["original_filename"],declared_mime_type=record["mime_type"])
        repository.save_analysis(report); statuses["basic_forensics"]=ModuleExecutionStatus(status="completed")
    except Exception:
        statuses["basic_forensics"]=ModuleExecutionStatus(status="failed",message="Basic forensics could not complete; other modules will continue.")
    try:
        report=detector.detect(investigation_id=investigation_id,path=path); repository.save_ai_detection(report)
        statuses["ai_detection"]=ModuleExecutionStatus(status="completed")
    except ModelUnavailableError:
        report=AIDetectionResponse(investigation_id=investigation_id,analysis_type="smaug-ai-image-detection-v1",model_id=settings.ai_detection_model_id,
            model_revision=settings.ai_detection_model_revision,analyzed_at=datetime.now(timezone.utc),status="unavailable",
            error="AI detection model is unavailable. Install optional dependencies and cache the pinned weights.")
        repository.save_ai_detection(report); statuses["ai_detection"]=ModuleExecutionStatus(status="unavailable",message=report.error)
    except DetectionInferenceError:
        report=AIDetectionResponse(investigation_id=investigation_id,analysis_type="smaug-ai-image-detection-v1",model_id=settings.ai_detection_model_id,
            model_revision=settings.ai_detection_model_revision,analyzed_at=datetime.now(timezone.utc),status="failed",
            error="AI detection could not analyze the stored original.")
        repository.save_ai_detection(report); statuses["ai_detection"]=ModuleExecutionStatus(status="failed",message=report.error)
    except Exception:
        statuses["ai_detection"]=ModuleExecutionStatus(status="failed",message="AI detection failed; other modules will continue.")
    try:
        report=analyze_manipulation(investigation_id=investigation_id,path=path); repository.save_manipulation_detection(report)
        statuses["manipulation_detection"]=ModuleExecutionStatus(status="completed")
    except Exception:
        statuses["manipulation_detection"]=ModuleExecutionStatus(status="failed",message="Manipulation detection failed; other modules will continue.")
    try:
        artifact_dir=settings.storage_dir.resolve().parent/"derived"/"forgery-localization"
        report=localize_forgery(investigation_id=investigation_id,path=path,artifact_dir=artifact_dir); repository.save_forgery_localization(report)
        statuses["forgery_localization"]=ModuleExecutionStatus(status="completed")
    except Exception:
        statuses["forgery_localization"]=ModuleExecutionStatus(status="failed",message="Forgery localization failed; other modules will continue.")
    try:
        report=analyze_steganography(investigation_id=investigation_id,path=path); repository.save_steganalysis(report)
        statuses["steganalysis"]=ModuleExecutionStatus(status="completed")
    except Exception:
        statuses["steganalysis"]=ModuleExecutionStatus(status="failed",message="Steganalysis failed; other modules will continue.")
    repository.save_module_execution_statuses(investigation_id,statuses)
    reports=repository.report_for_export(investigation_id)
    summary=synthesize_summary(investigation_id,record,reports,repository.get_module_execution_statuses(investigation_id))
    summary.completed_modules=[n for n,s in summary.module_statuses.items() if s=="completed"]
    summary.pending_modules=[n for n,s in summary.module_statuses.items() if s=="pending"]
    summary.unavailable_modules=[n for n,s in summary.module_statuses.items() if s=="unavailable"]
    summary.failed_modules=[n for n,s in summary.module_statuses.items() if s=="failed"]
    if summary.failed_modules and summary.overall_risk_profile=="no_elevated_indicators_observed":
        summary.overall_risk_profile="incomplete_or_inconclusive"
    return FullInvestigationResponse(summary=summary,module_execution_statuses=statuses)
