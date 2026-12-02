import { API_BASE, ApiError, CSRF_COOKIE, CSRF_HEADER, readCookie, REFRESHABLE_CODES, refreshSession } from "./client";
import type { ApiErrorBody, UploadResponse } from "./types";

export interface UploadOptions {
  file: File;
  uploadSource: "file" | "camera";
  subjectIsAccountHolder: boolean;
  familyMemberId?: string | null;
  consentMedicalProcessing: boolean;
  onProgress?: (fraction: number) => void;
  signal?: AbortSignal;
}

export interface UploadResult extends UploadResponse {
  status: number;
}

function toApiError(xhr: XMLHttpRequest): ApiError {
  try {
    const body = JSON.parse(xhr.responseText) as Partial<ApiErrorBody>;
    if (body.error?.code) {
      return new ApiError(xhr.status, body.error.code, body.error.message, body.error.details, body.error.correlation_id);
    }
  } catch {
    // fall through
  }
  if (xhr.status === 413) return new ApiError(413, "file_too_large", "The file is too large.");
  if (xhr.status === 0) return new ApiError(0, "network_error", "Could not reach the server. Check your connection and try again.");
  return new ApiError(xhr.status, "upload_failed", "The upload failed. Please try again.");
}

function sendOnce(opts: UploadOptions): Promise<UploadResult> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${API_BASE}/reports`);
    xhr.withCredentials = true;
    xhr.setRequestHeader("Accept", "application/json");
    const csrf = readCookie(CSRF_COOKIE);
    if (csrf) xhr.setRequestHeader(CSRF_HEADER, csrf);

    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable && opts.onProgress) opts.onProgress(Math.min(1, e.loaded / e.total));
    };
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        try {
          const data = JSON.parse(xhr.responseText) as UploadResponse;
          opts.onProgress?.(1);
          resolve({ ...data, status: xhr.status });
        } catch {
          reject(new ApiError(xhr.status, "invalid_response", "The server returned an unexpected response."));
        }
      } else {
        reject(toApiError(xhr));
      }
    };
    xhr.onerror = () => reject(toApiError(xhr));
    xhr.onabort = () => reject(new DOMException("Upload cancelled", "AbortError"));
    if (opts.signal) {
      if (opts.signal.aborted) {
        xhr.abort();
        return;
      }
      opts.signal.addEventListener("abort", () => xhr.abort(), { once: true });
    }

    const form = new FormData();
    form.append("file", opts.file, opts.file.name);
    form.append("upload_source", opts.uploadSource);
    form.append("consent_medical_processing", String(opts.consentMedicalProcessing));
    form.append("subject_is_account_holder", String(opts.subjectIsAccountHolder));
    if (opts.familyMemberId) form.append("family_member_id", opts.familyMemberId);
    xhr.send(form);
  });
}

/**
 * Uploads a report with real byte-level progress (XHR, since fetch has no upload progress).
 * Follows the same CSRF + single refresh-and-retry contract as the JSON client.
 */
export async function uploadReport(opts: UploadOptions): Promise<UploadResult> {
  try {
    try {
      return await sendOnce(opts);
    } catch (e) {
      // Proxy-level failure (non-JSON 5xx from the Next.js rewrite): the API never saw the
      // request, so retry once. Duplicate uploads are also de-duplicated server-side by hash.
      if (e instanceof ApiError && e.code === "upload_failed" && e.status >= 500) {
        opts.onProgress?.(0);
        return await sendOnce(opts);
      }
      throw e;
    }
  } catch (e) {
    if (e instanceof ApiError && e.status === 401 && REFRESHABLE_CODES.has(e.code)) {
      if (await refreshSession()) {
        opts.onProgress?.(0);
        return sendOnce(opts);
      }
    }
    throw e;
  }
}
