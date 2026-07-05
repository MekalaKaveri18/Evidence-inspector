import type { AnalyzeResponse, DebugResponse, ReportResponse, UploadResponse } from "@/types";

export const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      ...(init?.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
      ...(init?.headers ?? {})
    },
    cache: "no-store"
  });

  if (!response.ok) {
    let detail = "Request failed.";
    try {
      const payload = (await response.json()) as { detail?: string };
      detail = payload.detail ?? detail;
    } catch {}
    throw new Error(detail);
  }

  return (await response.json()) as T;
}

export function assetUrl(path?: string | null) {
  if (!path) return null;
  if (path.startsWith("http")) return path;
  return `${API_BASE}${path}`;
}

export function reportEventsUrl(reportId: string) {
  return `${API_BASE}/report/${reportId}/events`;
}

export async function uploadDocuments(patentFile: File, productFile: File) {
  const body = new FormData();
  body.append("patent_file", patentFile);
  body.append("product_file", productFile);
  return request<UploadResponse>("/upload", { method: "POST", body });
}

export async function startAnalysis(bundleId: string, useMock = true) {
  return request<AnalyzeResponse>("/analyze", {
    method: "POST",
    body: JSON.stringify({
      bundle_id: bundleId,
      use_mock: useMock
    })
  });
}

export async function getReport(reportId: string) {
  return request<ReportResponse>(`/report/${reportId}`);
}

export async function getDebug(reportId: string) {
  return request<DebugResponse>(`/debug/${reportId}`);
}
