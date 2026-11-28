import type { JobStage, StageLabel } from "./api/types";

export const STAGE_ORDER: StageLabel[] = [
  "uploading",
  "extracting",
  "verifying_results",
  "checking_safety",
  "retrieving_evidence",
  "generating_explanations",
  "checking_citations",
  "saving",
];

export type DisplayStageStatus = "pending" | "running" | "done" | "failed" | "paused";

export interface DisplayStage {
  label: string;
  status: DisplayStageStatus;
  durationMs: number | null;
  errorCode: string | null;
}

/**
 * Several backend stages share one label (e.g. verify_extraction + normalize →
 * "verifying_results"). Collapse them into unique labels, in order, combining statuses:
 * failed > paused > running > (all done → done) > (some done → running) > pending.
 */
export function collapseStages(stages: JobStage[], jobStatus?: string, currentStage?: string): DisplayStage[] {
  const order: string[] = [];
  const groups = new Map<string, JobStage[]>();
  for (const s of stages) {
    if (!groups.has(s.label)) {
      groups.set(s.label, []);
      order.push(s.label);
    }
    groups.get(s.label)!.push(s);
  }
  const out: DisplayStage[] = order.map((label) => {
    const items = groups.get(label)!;
    const statuses = items.map((i) => i.status);
    let status: DisplayStageStatus;
    if (statuses.includes("failed")) status = "failed";
    else if (statuses.includes("running")) status = "running";
    else if (statuses.every((s) => s === "done" || s === "skipped")) status = "done";
    else if (statuses.some((s) => s === "done")) status = "running";
    else status = "pending";
    const durations = items.map((i) => i.duration_ms).filter((d): d is number => typeof d === "number");
    return {
      label,
      status,
      durationMs: durations.length ? durations.reduce((a, b) => a + b, 0) : null,
      errorCode: items.find((i) => i.error_code)?.error_code ?? null,
    };
  });
  // While paused for clarification, the stage the job will resume at (the backend's
  // current_stage, e.g. "normalize" → "verifying_results") is shown as waiting for the user.
  if (jobStatus === "requires_clarification") {
    const resumeLabel = stages.find((s) => s.key === currentStage)?.label;
    let idx = resumeLabel ? out.findIndex((s) => s.label === resumeLabel) : -1;
    if (idx < 0) idx = out.findIndex((s) => s.status !== "done");
    if (idx >= 0 && out[idx].status !== "failed") out[idx] = { ...out[idx], status: "paused" };
  }
  // While queued/processing with nothing running yet, mark the first pending stage as running
  // only if the job is actually processing (never invent progress for a queued job).
  if (jobStatus === "processing" && !out.some((s) => s.status === "running")) {
    const idx = out.findIndex((s) => s.status === "pending");
    if (idx >= 0) out[idx] = { ...out[idx], status: "running" };
  }
  return out;
}

export function isKnownStageLabel(label: string): label is StageLabel {
  return (STAGE_ORDER as string[]).includes(label);
}

export const TERMINAL_JOB_STATUSES = new Set(["completed", "failed", "cancelled"]);
export const ACTIVE_JOB_STATUSES = new Set(["queued", "processing"]);
