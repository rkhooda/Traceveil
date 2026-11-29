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
