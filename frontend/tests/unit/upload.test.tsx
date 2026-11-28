import { describe, expect, it, vi } from "vitest";
import { fireEvent, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { UploadForm } from "@/components/reports/upload-form";
import type { PublicConfig } from "@/lib/api/types";
import { acceptAttribute, effectiveMimeType, validateUploadFile } from "@/lib/upload-validation";
import { renderWithProviders } from "./test-utils";

const config: PublicConfig = {
  app_name: "HealthLens AI",
  demo_mode: true,
  auth_provider: "local",
  google_oauth_enabled: false,
  max_upload_bytes: 1024 * 1024,
  max_pdf_pages: 20,
  accepted_mime_types: ["application/pdf", "image/jpeg", "image/png"],
  facility_search_configured: false,
  ai_provider: "extractive",
  clinical_rules_mode: "synthetic_demonstration",
  emergency_number: "112",
  languages: ["en", "hi"],
};

function file(name: string, type: string, size: number): File {
  const f = new File(["x"], name, { type });
  Object.defineProperty(f, "size", { value: size });
  return f;
}

describe("validateUploadFile", () => {
  it("accepts PDFs, JPEGs and PNGs within the size limit", () => {
    expect(validateUploadFile(file("r.pdf", "application/pdf", 1000), config)).toBeNull();
    expect(validateUploadFile(file("r.jpg", "image/jpeg", 1000), config)).toBeNull();
    expect(validateUploadFile(file("r.png", "image/png", 1000), config)).toBeNull();
  });

  it("rejects files over max_upload_bytes from the public config", () => {
    expect(validateUploadFile(file("big.pdf", "application/pdf", 2 * 1024 * 1024), config)).toEqual({
      code: "file_too_large",
      maxBytes: 1024 * 1024,
      size: 2 * 1024 * 1024,
    });
  });

  it("rejects unsupported types and empty files", () => {
    expect(validateUploadFile(file("r.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", 10), config)).toMatchObject({
      code: "unsupported_file_type",
    });
    expect(validateUploadFile(file("r.heic", "image/heic", 10), config)).toMatchObject({ code: "unsupported_file_type" });
    expect(validateUploadFile(file("r.pdf", "application/pdf", 0), config)).toEqual({ code: "empty_file" });
  });

  it("infers the type from the extension when the browser reports none", () => {
    expect(effectiveMimeType({ name: "scan.JPG", type: "" })).toBe("image/jpeg");
    expect(effectiveMimeType({ name: "report.pdf", type: "" })).toBe("application/pdf");
    expect(validateUploadFile(file("camera.jpeg", "", 100), config)).toBeNull();
  });

  it("respects a server that only accepts PDFs", () => {
    const pdfOnly = { ...config, accepted_mime_types: ["application/pdf"] };
    expect(validateUploadFile(file("r.png", "image/png", 10), pdfOnly)).toMatchObject({ code: "unsupported_file_type" });
    expect(acceptAttribute(pdfOnly)).toBe("application/pdf,.pdf");
  });
});

describe("UploadForm", () => {
  it("shows a size error from the public config without uploading", async () => {
    const xhrOpen = vi.spyOn(XMLHttpRequest.prototype, "open");
    renderWithProviders(<UploadForm config={config} />);
    fireEvent.change(screen.getByTestId("file-input"), { target: { files: [file("big.pdf", "application/pdf", 3 * 1024 * 1024)] } });
    expect(await screen.findByText(/This file is 3 MB\. The maximum size is 1 MB\./)).toBeInTheDocument();
    expect(xhrOpen).not.toHaveBeenCalled();
  });

  it("requires a file and processing consent before uploading", async () => {
    const user = userEvent.setup();
    const xhrOpen = vi.spyOn(XMLHttpRequest.prototype, "open");
    renderWithProviders(<UploadForm config={config} />);
    await user.click(screen.getByTestId("upload-submit"));
    expect(screen.getByText("Please choose a file to upload.")).toBeInTheDocument();
    expect(screen.getByText("Please give consent to process this report.")).toBeInTheDocument();
    expect(xhrOpen).not.toHaveBeenCalled();
  });

  it("previews a selected PDF with its name and size and offers both report-owner options", async () => {
    renderWithProviders(<UploadForm config={config} />);
    fireEvent.change(screen.getByTestId("file-input"), { target: { files: [file("cbc-report.pdf", "application/pdf", 2048)] } });
    const preview = await screen.findByTestId("file-preview");
    expect(preview).toHaveTextContent("cbc-report.pdf");
    expect(preview).toHaveTextContent("2 KB");
    expect(screen.getByLabelText("This report belongs to me")).toBeInTheDocument();
    expect(screen.getByLabelText("Someone else (for example, a family member)")).toBeInTheDocument();
  });

  it("uses a camera capture input for mobile photos", () => {
    renderWithProviders(<UploadForm config={config} />);
    const camera = screen.getByTestId("camera-input");
    expect(camera).toHaveAttribute("accept", "image/*");
    expect(camera).toHaveAttribute("capture", "environment");
  });
});
