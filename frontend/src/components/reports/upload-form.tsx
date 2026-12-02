"use client";

import { useEffect, useId, useRef, useState } from "react";
import Image from "next/image";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { useQuery } from "@tanstack/react-query";
import { Camera, CheckCircle2, FileText, FileUp, Info, Lock, UploadCloud, X } from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";
import { Progress } from "@/components/ui/progress";
import { NativeSelect } from "@/components/ui/native-select";
import { FieldMessage } from "@/components/common/form-error";
import { ApiError, isApiError } from "@/lib/api/client";
import { api } from "@/lib/api/endpoints";
import type { PublicConfig } from "@/lib/api/types";
import { uploadReport } from "@/lib/api/upload";
import { formatBytes } from "@/lib/format";
import { acceptAttribute, effectiveMimeType, validateUploadFile, type UploadValidationError } from "@/lib/upload-validation";
import { cn } from "@/lib/utils";

type Source = "file" | "camera";

const KNOWN_UPLOAD_ERRORS = [
  "empty_file",
  "file_too_large",
  "unsupported_file_type",
  "password_protected",
  "corrupted_file",
  "too_many_pages",
  "image_too_small",
  "image_too_large",
  "consent_required",
] as const;
type KnownUploadError = (typeof KNOWN_UPLOAD_ERRORS)[number];

function isKnownUploadError(code: string): code is KnownUploadError {
  return (KNOWN_UPLOAD_ERRORS as readonly string[]).includes(code);
}

export function UploadForm({ config }: { config: PublicConfig | undefined }) {
  const t = useTranslations("upload");
  const tf = useTranslations("profile.family");
  const locale = useLocale();
  const router = useRouter();
  const ids = useId();
  const fileInput = useRef<HTMLInputElement>(null);
  const cameraInput = useRef<HTMLInputElement>(null);
  const abortRef = useRef<AbortController | null>(null);

  const [file, setFile] = useState<File | null>(null);
  const [source, setSource] = useState<Source>("file");
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [subject, setSubject] = useState("me");
  const [consent, setConsent] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [fileError, setFileError] = useState<string | null>(null);
  const [consentError, setConsentError] = useState<string | null>(null);
  const [submitError, setSubmitError] = useState<unknown>(null);
  const [progress, setProgress] = useState<number | null>(null);
  const [duplicate, setDuplicate] = useState(false);
  const familyMembers = useQuery({
    queryKey: ["familyMembers"],
    queryFn: () => api.familyMembers(),
  });

  const maxBytes = config?.max_upload_bytes ?? 10 * 1024 * 1024;
  const maxPages = config?.max_pdf_pages ?? 20;

  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    };
  }, [previewUrl]);

  function describeValidation(err: UploadValidationError): string {
    switch (err.code) {
      case "file_too_large":
        return t("errors.file_too_large", { size: formatBytes(err.size, locale), max: formatBytes(err.maxBytes, locale) });
      case "unsupported_file_type":
        return t("errors.unsupported_file_type");
      case "empty_file":
        return t("errors.empty_file");
    }
  }

  function selectFile(f: File | null | undefined, from: Source) {
    setSubmitError(null);
    setDuplicate(false);
    if (!f) return;
    const err = validateUploadFile(f, config);
    if (err) {
      setFileError(describeValidation(err));
      setFile(null);
      setPreviewUrl(null);
      return;
    }
    setFileError(null);
    setFile(f);
    setSource(from);
    setPreviewUrl(effectiveMimeType(f).startsWith("image/") ? URL.createObjectURL(f) : null);
  }

  function clearFile() {
    setFile(null);
    setPreviewUrl(null);
    setFileError(null);
    if (fileInput.current) fileInput.current.value = "";
    if (cameraInput.current) cameraInput.current.value = "";
  }

  function messageFor(err: unknown): string | null {
    if (!err) return null;
    if (isApiError(err)) {
      if (isKnownUploadError(err.code)) {
        if (err.code === "file_too_large")
          return t("errors.file_too_large", { size: formatBytes(file?.size ?? 0, locale), max: formatBytes(maxBytes, locale) });
        if (err.code === "too_many_pages") return t("errors.too_many_pages", { pages: maxPages });
        return t(`errors.${err.code}`);
      }
      return err.message;
    }
    return null;
  }

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    let ok = true;
    if (!file) {
      setFileError(t("fileRequired"));
      ok = false;
    }
    if (!consent) {
      setConsentError(t("consentRequired"));
      ok = false;
    }
    if (!ok || !file) return;
    setSubmitError(null);
    setProgress(0);
    const controller = new AbortController();
    abortRef.current = controller;
    try {
      const res = await uploadReport({
        file,
        uploadSource: source,
        subjectIsAccountHolder: subject === "me",
        familyMemberId: subject !== "me" && subject !== "other" ? subject : null,
        consentMedicalProcessing: true,
        onProgress: (f) => setProgress(Math.round(f * 100)),
        signal: controller.signal,
      });
      const id = res.report.id;
      if (res.duplicate) {
        setDuplicate(true);
        await new Promise((r) => setTimeout(r, 1200));
        router.push(res.report.status === "analyzed" ? `/reports/${id}` : `/reports/${id}/processing`);
        return;
      }
      router.push(`/reports/${id}/processing`);
    } catch (err) {
      setProgress(null);
      if (err instanceof DOMException && err.name === "AbortError") {
        setSubmitError(new ApiError(0, "cancelled", t("cancelled")));
        return;
      }
      setSubmitError(err);
    } finally {
      abortRef.current = null;
    }
  }

  const uploading = progress !== null && !duplicate;
  const isImage = file ? effectiveMimeType(file).startsWith("image/") : false;
  const errorMessage = messageFor(submitError);
  const fileErrorId = `${ids}-file-error`;
  const consentErrorId = `${ids}-consent-error`;

  return (
    <form onSubmit={onSubmit} noValidate className="space-y-6" data-testid="upload-form">
      {/* Hidden native inputs; triggered by the visible buttons */}
      <input
        ref={fileInput}
        type="file"
        accept={acceptAttribute(config)}
        className="sr-only"
        tabIndex={-1}
        aria-hidden
        data-testid="file-input"
        onChange={(e) => selectFile(e.target.files?.[0], "file")}
      />
      <input
        ref={cameraInput}
        type="file"
        accept="image/*"
        capture="environment"
        className="sr-only"
        tabIndex={-1}
        aria-hidden
        data-testid="camera-input"
        onChange={(e) => selectFile(e.target.files?.[0], "camera")}
      />

      <Card className="p-5 sm:p-6">
        {!file ? (
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragging(false);
              selectFile(e.dataTransfer.files?.[0], "file");
            }}
            className={cn(
              "flex flex-col items-center justify-center rounded-2xl border-2 border-dashed px-4 py-10 text-center transition-colors sm:py-14",
              dragging ? "border-brand bg-primary-soft" : "border-border bg-background",
              fileError && "border-emergency/60",
            )}
            data-testid="dropzone"
          >
            <span className="flex size-14 items-center justify-center rounded-2xl bg-primary-soft text-primary">
              <UploadCloud className="size-7" aria-hidden />
            </span>
            <p className="mt-4 text-base font-semibold">{dragging ? t("dropActive") : t("dropTitle")}</p>
            <p className="mt-1 text-sm text-muted-foreground">
              {t("subtitle", { size: Math.round(maxBytes / (1024 * 1024)), pages: maxPages })}
            </p>
            <p className="my-4 text-xs uppercase tracking-wide text-muted-foreground">{t("dropOr")}</p>
            <div className="flex w-full flex-col gap-2 sm:w-auto sm:flex-row">
              <Button
                type="button"
                onClick={() => fileInput.current?.click()}
                aria-describedby={fileError ? fileErrorId : undefined}
                data-testid="choose-file"
              >
                <FileUp aria-hidden />
                {t("chooseFile")}
              </Button>
              <Button type="button" variant="outline" onClick={() => cameraInput.current?.click()}>
                <Camera aria-hidden />
                {t("takePhoto")}
              </Button>
            </div>
            <p className="mt-4 max-w-sm text-xs text-muted-foreground">{t("photoTips")}</p>
          </div>
        ) : (
          <div className="flex flex-col gap-4 sm:flex-row sm:items-center" data-testid="file-preview">
            <div className="relative flex h-40 w-full shrink-0 items-center justify-center overflow-hidden rounded-xl border border-border bg-muted sm:h-28 sm:w-28">
              {isImage && previewUrl ? (
                <Image src={previewUrl} alt={t("imagePreviewAlt")} fill unoptimized sizes="160px" className="object-contain" />
              ) : (
                <span className="flex flex-col items-center gap-1 text-primary">
                  <FileText className="size-10" aria-hidden />
                  <span className="text-xs font-medium text-muted-foreground">{t("pdfPreview")}</span>
                </span>
              )}
            </div>
            <div className="min-w-0 flex-1">
              <p className="text-xs font-medium text-muted-foreground">{t("selected")}</p>
              <p className="truncate font-semibold" title={file.name}>
                {file.name}
              </p>
              <p className="text-sm text-muted-foreground">{formatBytes(file.size, locale)}</p>
              <div className="mt-2 flex flex-wrap gap-2">
                <Button type="button" variant="outline" size="sm" onClick={() => fileInput.current?.click()} disabled={uploading}>
                  {t("replace")}
                </Button>
                <Button type="button" variant="ghost" size="sm" onClick={clearFile} disabled={uploading}>
                  <X aria-hidden />
                  {t("remove")}
                </Button>
              </div>
            </div>
          </div>
        )}
        <FieldMessage id={fileErrorId} className="mt-3">
          {fileError}
        </FieldMessage>
      </Card>

      <Card className="space-y-6 p-5 sm:p-6">
        <div className="space-y-2">
          <Label htmlFor={`${ids}-subject`}>{t("subjectLegend")}</Label>
          <NativeSelect id={`${ids}-subject`} value={subject} onChange={(e) => setSubject(e.target.value)} data-testid="report-subject">
            <option value="me">{t("subjectMe")}</option>
            {(familyMembers.data ?? []).map((member) => (
              <option key={member.id} value={member.id}>
                {member.display_name} · {tf(`relationships.${member.relationship}`)}
              </option>
            ))}
            <option value="other">{t("subjectOther")}</option>
          </NativeSelect>
          {familyMembers.data?.length === 0 ? (
            <p className="text-sm text-muted-foreground">
              {t("noFamilyProfiles")} <Link href="/profile" className="font-medium text-primary underline-offset-4 hover:underline">{t("addFamilyProfile")}</Link>
            </p>
          ) : null}
          {subject === "other" ? (
            <p className="flex items-start gap-2 text-sm text-muted-foreground">
              <Info className="mt-0.5 size-4 shrink-0 text-info" aria-hidden />
              {t("subjectOtherNote")}
            </p>
          ) : subject !== "me" ? (
            <p className="flex items-start gap-2 text-sm text-muted-foreground">
              <Info className="mt-0.5 size-4 shrink-0 text-info" aria-hidden />
              {t("subjectFamilyNote")}
            </p>
          ) : null}
        </div>

        <div className="space-y-1.5">
          <div className="flex items-start gap-3">
            <Checkbox
              id={`${ids}-consent`}
              checked={consent}
              onCheckedChange={(v) => {
                setConsent(v === true);
                if (v === true) setConsentError(null);
              }}
              aria-invalid={Boolean(consentError)}
              aria-describedby={`${ids}-consent-help${consentError ? ` ${consentErrorId}` : ""}`}
              className="mt-0.5"
              data-testid="consent-checkbox"
            />
            <div className="space-y-1">
              <Label htmlFor={`${ids}-consent`} className="cursor-pointer leading-snug">
                {t("consentLabel")}
              </Label>
              <p id={`${ids}-consent-help`} className="text-xs text-muted-foreground">
                {t("consentHelp")}
              </p>
            </div>
          </div>
          <FieldMessage id={consentErrorId} className="pl-8">
            {consentError}
          </FieldMessage>
        </div>
      </Card>

      {duplicate ? (
        <Alert variant="info" role="status">
          <CheckCircle2 aria-hidden />
          <AlertTitle>{t("duplicateTitle")}</AlertTitle>
          <AlertDescription>{t("duplicateBody")}</AlertDescription>
        </Alert>
      ) : null}

      {errorMessage ? (
        <Alert variant="destructive" role="alert" data-testid="upload-error">
          <Info aria-hidden />
          <AlertDescription className="text-foreground">{errorMessage}</AlertDescription>
        </Alert>
      ) : null}

      {uploading ? (
        <div className="space-y-2" data-testid="upload-progress">
          <div className="flex items-center justify-between text-sm">
            <span className="font-medium">{t("uploading")}</span>
            <span className="tabular-nums text-muted-foreground" aria-hidden>
              {progress}%
            </span>
          </div>
          <Progress value={progress ?? 0} aria-label={t("progressLabel")} />
          <p className="sr-only" aria-live="polite">
            {t("progress", { percent: progress ?? 0 })}
          </p>
        </div>
      ) : null}

      <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
        <Button type="submit" size="lg" disabled={uploading || duplicate} data-testid="upload-submit">
          <UploadCloud aria-hidden />
          {uploading ? t("uploading") : t("submit")}
        </Button>
        {uploading ? (
          <Button type="button" variant="ghost" onClick={() => abortRef.current?.abort()}>
            {t("cancelUpload")}
          </Button>
        ) : null}
      </div>

      <p className="flex items-start gap-2 text-xs text-muted-foreground">
        <Lock className="mt-0.5 size-3.5 shrink-0" aria-hidden />
        {t("privacyNote")}
      </p>
    </form>
  );
}
