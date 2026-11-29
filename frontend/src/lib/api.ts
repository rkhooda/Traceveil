export type InvestigationStatus = "uploaded" | "queued" | "processing" | "completed" | "failed";

export type Investigation = {
  id: string;
  status: InvestigationStatus;
  created_at: string;
  image: {
    original_filename: string;
    mime_type: string;
    image_format: string;
    width: number;
    height: number;
    file_size: number;
  };
};

export type ForensicObservation = {
  title: string;
  explanation: string;
  category: "informational" | "requires_review" | "format_inconsistency";
};

export type AnalysisReport = {
  investigation_id: string;
  analysis_type: string;
  analyzed_at: string;
  status: "completed" | "failed";
  sha256: string | null;
  signature: {
    file_extension: string;
    declared_mime_type: string;
    signature_hex: string;
    detected_signature: string | null;
    decoded_format: string;
    extension_matches_format: boolean;
    mime_matches_format: boolean;
    signature_matches_format: boolean;
  } | null;
  metadata: {
    image: {
      image_format: string;
      width: number;
      height: number;
      aspect_ratio: number;
      color_mode: string;
      channels: number;
      has_alpha_channel: boolean;
      frame_count: number;
      has_multiple_frames: boolean;
      file_size: number;
      file_extension: string;
      decoded_format: string;
      icc_profile_present: boolean;
    };
    exif: {
      present: boolean;
      camera_make: string | null;
      camera_model: string | null;
      lens_model: string | null;
      captured_at: string | null;
      exposure_time: string | null;
      aperture: string | null;
      iso: string | null;
      focal_length: string | null;
      orientation: string | null;
      gps_present: boolean;
      gps_details: { latitude: number | null; longitude: number | null; altitude_meters: number | null } | null;
      additional_fields: Record<string, string>;
    };
    other: {
      software: string | null;
      description: string | null;
      comment: string | null;
      png_text: Record<string, string>;
      xmp_present: boolean;
      xmp_fields: Record<string, string>;
    };
  } | null;
  observations: ForensicObservation[];
  error: string | null;
};

export type AIDetectionReport = {
  investigation_id: string;
  analysis_type: string;
  model_id: string;
  model_revision: string | null;
  predicted_class: "ai_generated" | "photographic" | "inconclusive" | null;
  ai_generated_score: number | null;
  photographic_score: number | null;
  score_kind: string;
  decision_threshold: number;
  inconclusive_margin: number;
  analyzed_at: string;
  inference_duration_ms: number | null;
  status: "completed" | "unavailable" | "failed";
  error: string | null;
};

export type ManipulationReport = {
  investigation_id: string; analysis_type: string;
  assessment: "low_manipulation_indicators" | "elevated_manipulation_indicators" | "inconclusive";
  composite_indicator_score: number; score_kind: string;
  ela_metrics: Record<string, string | number>; noise_consistency_metrics: Record<string, string | number>;
  copy_move_metrics: Record<string, string | number>; format_caveats: string[]; findings: string[]; limitations: string[];
  method_version: string; analyzed_at: string; inference_duration_ms: number; status: "completed" | "failed"; error: string | null;
};

export type LocalizationReport = {
  investigation_id: string; analysis_type: string; localization_method: string; source_format: string;
  image_width: number; image_height: number; heatmap_filename: string; has_significant_localization: boolean;
  peak_anomaly_score: number; anomalous_area_ratio: number;
  detected_regions: { x: number; y: number; width: number; height: number; relative_intensity: number; signal_type: string }[];
  findings: string[]; limitations: string[]; analysis_timestamp: string; duration_ms: number; status: "completed" | "failed"; error: string | null;
};

export type SteganalysisReport = {
  investigation_id: string; analysis_type: string;
  assessment: "no_strong_stego_indicators" | "elevated_stego_indicators" | "inconclusive";
  composite_indicator_score: number; score_kind: string;
  structural_metrics: Record<string, unknown>; lsb_statistics: Record<string, unknown>; format_context: Record<string, unknown>;
  findings: string[]; limitations: string[]; method_version: string; analysis_timestamp: string; duration_ms: number;
  status: "completed" | "failed"; error: string | null;
};

export type InvestigationSummary = {
  investigation_id: string; generated_at: string;
  module_statuses: Record<string, "completed" | "pending" | "unavailable" | "failed">;
  completed_modules: string[]; pending_modules: string[]; unavailable_modules: string[]; failed_modules: string[];
  overall_risk_profile: string;
  key_findings: { source_module: string; title: string; detail: string }[];
  cross_module_notes: string[]; limitations_summary: string[];
};
export type FullInvestigationResult = {
  summary: InvestigationSummary;
  module_execution_statuses: Record<string, { status: "completed" | "unavailable" | "failed"; message: string | null }>;
};

type InvestigationList = { investigations: Investigation[] };

const API_BASE_URL = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/+$/, "");
const configuredMaxUploadSize = Number(process.env.NEXT_PUBLIC_MAX_UPLOAD_SIZE_BYTES);
export const MAX_UPLOAD_SIZE_BYTES = Number.isFinite(configuredMaxUploadSize) && configuredMaxUploadSize > 0
  ? configuredMaxUploadSize
  : 10 * 1024 * 1024;
export const MAX_UPLOAD_SIZE_LABEL = `${(MAX_UPLOAD_SIZE_BYTES / (1024 * 1024)).toLocaleString(undefined, { maximumFractionDigits: 1 })} MB`;

async function parseError(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as { detail?: string };
    return body.detail || `Request failed (${response.status}).`;
  } catch {
    return `Request failed (${response.status}). Check that the Traceveil API is running and try again.`;
  }
}

export async function createInvestigation(file: File): Promise<Investigation> {
  const formData = new FormData();
  formData.append("file", file);
  const response = await fetch(`${API_BASE_URL}/api/investigations`, { method: "POST", body: formData });
  if (!response.ok) throw new Error(await parseError(response));
  return (await response.json()) as Investigation;
}

export async function listInvestigations(): Promise<Investigation[]> {
  const response = await fetch(`${API_BASE_URL}/api/investigations`, { cache: "no-store" });
  if (!response.ok) throw new Error(await parseError(response));
  return ((await response.json()) as InvestigationList).investigations;
}

export async function getInvestigation(id: string): Promise<Investigation> {
  const response = await fetch(`${API_BASE_URL}/api/investigations/${encodeURIComponent(id)}`, { cache: "no-store" });
  if (!response.ok) throw new Error(await parseError(response));
  return (await response.json()) as Investigation;
}

export async function analyzeInvestigation(id: string): Promise<AnalysisReport> {
  const response = await fetch(`${API_BASE_URL}/api/investigations/${encodeURIComponent(id)}/analyze`, { method: "POST" });
  if (!response.ok) throw new Error(await parseError(response));
  return (await response.json()) as AnalysisReport;
}

export async function getInvestigationAnalysis(id: string): Promise<AnalysisReport | null> {
  const response = await fetch(`${API_BASE_URL}/api/investigations/${encodeURIComponent(id)}/analysis`, { cache: "no-store" });
  if (response.status === 404) return null;
  if (!response.ok) throw new Error(await parseError(response));
  return (await response.json()) as AnalysisReport;
}

export async function detectAIImage(id: string): Promise<AIDetectionReport> {
  const response = await fetch(`${API_BASE_URL}/api/investigations/${encodeURIComponent(id)}/ai-detection`, { method: "POST" });
  if (!response.ok) throw new Error(await parseError(response));
  return (await response.json()) as AIDetectionReport;
}

export async function getAIDetection(id: string): Promise<AIDetectionReport | null> {
  const response = await fetch(`${API_BASE_URL}/api/investigations/${encodeURIComponent(id)}/ai-detection`, { cache: "no-store" });
  if (response.status === 404) return null;
  if (!response.ok) throw new Error(await parseError(response));
  return (await response.json()) as AIDetectionReport;
}

export async function detectManipulation(id: string): Promise<ManipulationReport> {
  const response = await fetch(`${API_BASE_URL}/api/investigations/${encodeURIComponent(id)}/manipulation-detection`, { method: "POST" });
  if (!response.ok) throw new Error(await parseError(response));
  return (await response.json()) as ManipulationReport;
}

export async function getManipulationDetection(id: string): Promise<ManipulationReport | null> {
  const response = await fetch(`${API_BASE_URL}/api/investigations/${encodeURIComponent(id)}/manipulation-detection`, { cache: "no-store" });
  if (response.status === 404) return null;
  if (!response.ok) throw new Error(await parseError(response));
  return (await response.json()) as ManipulationReport;
}

export async function detectForgeryLocalization(id: string): Promise<LocalizationReport> {
  const response = await fetch(`${API_BASE_URL}/api/investigations/${encodeURIComponent(id)}/forgery-localization`, { method: "POST" });
  if (!response.ok) throw new Error(await parseError(response));
  return (await response.json()) as LocalizationReport;
}

export async function getForgeryLocalization(id: string): Promise<LocalizationReport | null> {
  const response = await fetch(`${API_BASE_URL}/api/investigations/${encodeURIComponent(id)}/forgery-localization`, { cache: "no-store" });
  if (response.status === 404) return null;
  if (!response.ok) throw new Error(await parseError(response));
  return (await response.json()) as LocalizationReport;
}

export function forgeryHeatmapUrl(id: string): string {
  return `${API_BASE_URL}/api/investigations/${encodeURIComponent(id)}/forgery-localization/heatmap`;
}

export async function runSteganalysis(id: string): Promise<SteganalysisReport> {
  const response = await fetch(`${API_BASE_URL}/api/investigations/${encodeURIComponent(id)}/steganalysis`, { method: "POST" });
  if (!response.ok) throw new Error(await parseError(response));
  return (await response.json()) as SteganalysisReport;
}

export async function getSteganalysis(id: string): Promise<SteganalysisReport | null> {
  const response = await fetch(`${API_BASE_URL}/api/investigations/${encodeURIComponent(id)}/steganalysis`, { cache: "no-store" });
  if (response.status === 404) return null;
  if (!response.ok) throw new Error(await parseError(response));
  return (await response.json()) as SteganalysisReport;
}

export async function analyzeAll(id: string): Promise<FullInvestigationResult> {
  const response = await fetch(`${API_BASE_URL}/api/investigations/${encodeURIComponent(id)}/analyze-all`, { method: "POST" });
  if (!response.ok) throw new Error(await parseError(response));
  return (await response.json()) as FullInvestigationResult;
}

export async function getInvestigationSummary(id: string): Promise<InvestigationSummary> {
  const response = await fetch(`${API_BASE_URL}/api/investigations/${encodeURIComponent(id)}/summary`, { cache: "no-store" });
  if (!response.ok) throw new Error(await parseError(response));
  return (await response.json()) as InvestigationSummary;
}

export function downloadInvestigationReport(id: string): void {
  const link=document.createElement("a");
  link.href=`${API_BASE_URL}/api/investigations/${encodeURIComponent(id)}/report/export`;
  link.download=`traceveil-report-${id}.json`;
  document.body.appendChild(link); link.click(); link.remove();
}

export function investigationImageUrl(id: string): string {
  return `${API_BASE_URL}/api/investigations/${encodeURIComponent(id)}/image`;
}

export function formatFileSize(bytes: number): string {
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function formatDate(value: string): string {
  return new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(new Date(value));
}
