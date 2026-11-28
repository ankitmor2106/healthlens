import type { PublicConfig } from "./api/types";

export const DEFAULT_ACCEPTED_TYPES = ["application/pdf", "image/jpeg", "image/png"];
export const DEFAULT_MAX_BYTES = 10 * 1024 * 1024;

const EXTENSION_TYPES: Record<string, string> = {
  pdf: "application/pdf",
  jpg: "image/jpeg",
  jpeg: "image/jpeg",
  png: "image/png",
};

export type UploadValidationError =
  | { code: "empty_file" }
  | { code: "file_too_large"; maxBytes: number; size: number }
  | { code: "unsupported_file_type"; type: string };

/** Best-effort MIME type: browsers sometimes report "" for camera captures or PDFs. */
export function effectiveMimeType(file: Pick<File, "name" | "type">): string {
  if (file.type) return file.type === "image/jpg" ? "image/jpeg" : file.type;
  const ext = file.name.split(".").pop()?.toLowerCase() ?? "";
  return EXTENSION_TYPES[ext] ?? "";
}

/**
 * Client-side pre-check using the server's public config. The backend re-validates
 * everything (content sniffing, page count, password protection); this only gives fast feedback.
 */
export function validateUploadFile(
  file: Pick<File, "name" | "type" | "size">,
  config?: Pick<PublicConfig, "accepted_mime_types" | "max_upload_bytes"> | null,
): UploadValidationError | null {
  const accepted = config?.accepted_mime_types?.length ? config.accepted_mime_types : DEFAULT_ACCEPTED_TYPES;
  const maxBytes = config?.max_upload_bytes ?? DEFAULT_MAX_BYTES;
  if (file.size === 0) return { code: "empty_file" };
  const type = effectiveMimeType(file);
  if (!type || !accepted.includes(type)) return { code: "unsupported_file_type", type: type || "unknown" };
  if (file.size > maxBytes) return { code: "file_too_large", maxBytes, size: file.size };
  return null;
}

export function acceptAttribute(config?: Pick<PublicConfig, "accepted_mime_types"> | null): string {
  const types = config?.accepted_mime_types?.length ? config.accepted_mime_types : DEFAULT_ACCEPTED_TYPES;
  const exts = Object.entries(EXTENSION_TYPES)
    .filter(([, t]) => types.includes(t))
    .map(([e]) => `.${e}`);
  return [...types, ...exts].join(",");
}
