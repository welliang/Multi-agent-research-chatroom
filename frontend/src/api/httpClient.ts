import type { ApiEnvelope } from "../types";

const API_BASE = import.meta.env.VITE_API_BASE ?? "";

export function apiUrl(path: string) {
  return `${API_BASE}${path}`;
}

export async function getJson<T>(path: string): Promise<T> {
  const response = await fetch(apiUrl(path));
  return unwrap<T>(response);
}

export async function postJson<T>(path: string, payload: unknown): Promise<T> {
  const response = await fetch(apiUrl(path), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload)
  });
  return unwrap<T>(response);
}

export async function uploadForm<T>(path: string, formData: FormData): Promise<T> {
  const response = await fetch(apiUrl(path), {
    method: "POST",
    body: formData
  });
  return unwrap<T>(response);
}

async function unwrap<T>(response: Response): Promise<T> {
  let envelope: ApiEnvelope<T> | null = null;
  try {
    envelope = (await response.json()) as ApiEnvelope<T>;
  } catch {
    // Non-JSON body (proxy error page, empty 5xx, sidecar down, etc.).
    throw new Error(`请求失败 (${response.status} ${response.statusText || "无响应"})`);
  }
  if (!response.ok || !envelope.success) {
    throw new Error(envelope.message || envelope.code || `请求失败 (${response.status})`);
  }
  return envelope.data;
}
