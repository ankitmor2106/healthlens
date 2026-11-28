import { beforeEach, describe, expect, it, vi } from "vitest";
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ClarificationForm } from "@/components/reports/clarification-form";
import { StageList } from "@/components/reports/stage-list";
import { api } from "@/lib/api/endpoints";
import type { Job, JobStage } from "@/lib/api/types";
import { collapseStages } from "@/lib/stages";
import { renderWithProviders } from "./test-utils";

const KEYS: [string, string][] = [
  ["validate", "uploading"],
  ["extract", "extracting"],
  ["verify_extraction", "verifying_results"],
  ["normalize", "verifying_results"],
  ["safety", "checking_safety"],
  ["retrieve", "retrieving_evidence"],
  ["interpret", "generating_explanations"],
  ["verify_claims", "checking_citations"],
  ["finalize", "saving"],
];

function stages(statuses: string[]): JobStage[] {
  return KEYS.map(([key, label], i) => ({ key, label, status: statuses[i] ?? "pending", duration_ms: statuses[i] === "done" ? 120 : null, error_code: null }));
}

function job(overrides: Partial<Job> = {}): Job {
  return {
    id: "job-1",
    report_id: "rep-1",
    status: "processing",
    current_stage: "normalize",
    stages: stages(["done", "done", "done", "running"]),
    preliminary_urgency: null,
    clarification_items: [],
    error_code: null,
    error_message: null,
    orchestrator: "worker",
    created_at: "2026-11-28T00:00:00Z",
    updated_at: "2026-11-28T00:00:00Z",
    completed_at: null,
    ...overrides,
  };
}

describe("collapseStages", () => {
  it("renders unique labels in backend order", () => {
    const out = collapseStages(stages([]));
    expect(out.map((s) => s.label)).toEqual([
      "uploading",
      "extracting",
      "verifying_results",
      "checking_safety",
      "retrieving_evidence",
      "generating_explanations",
      "checking_citations",
      "saving",
    ]);
  });

  it("treats a partially finished shared label as running and sums durations", () => {
    const out = collapseStages(stages(["done", "done", "done", "pending"]), "processing");
    const verifying = out.find((s) => s.label === "verifying_results")!;
    expect(verifying.status).toBe("running");
    const done = collapseStages(stages(["done", "done", "done", "done"]), "processing").find((s) => s.label === "verifying_results")!;
    expect(done.status).toBe("done");
    expect(done.durationMs).toBe(240);
  });

  it("marks the first unfinished stage as paused while waiting for clarification", () => {
    const out = collapseStages(stages(["done", "done", "done", "pending", "done"]), "requires_clarification");
    expect(out.find((s) => s.label === "verifying_results")!.status).toBe("paused");
  });

  it("marks the stage the job resumes at (current_stage) as paused, even after safety ran", () => {
    const out = collapseStages(stages(["done", "done", "done", "done", "done"]), "requires_clarification", "normalize");
    expect(out.find((s) => s.label === "verifying_results")!.status).toBe("paused");
    expect(out.find((s) => s.label === "retrieving_evidence")!.status).toBe("pending");
  });

  it("never invents progress for a queued job", () => {
    const out = collapseStages(stages([]), "queued");
    expect(out.every((s) => s.status === "pending")).toBe(true);
  });

  it("surfaces failed stages", () => {
    const s = stages(["done", "failed"]);
    s[1].error_code = "extraction_failed";
    const out = collapseStages(s, "failed");
    expect(out[1]).toMatchObject({ label: "extracting", status: "failed", errorCode: "extraction_failed" });
  });
});

describe("StageList", () => {
  it("shows each stage with a text status (no percentages)", () => {
    const { container } = renderWithProviders(<StageList stages={stages(["done", "done", "done", "running"])} jobStatus="processing" />);
    const items = within(screen.getByTestId("stage-list")).getAllByRole("listitem");
    expect(items).toHaveLength(8);
    expect(items[0]).toHaveTextContent("Checking the upload");
    expect(items[0]).toHaveTextContent("Done");
    expect(items[2]).toHaveTextContent("Verifying results");
    expect(items[2]).toHaveTextContent("In progress");
    expect(items[2]).toHaveAttribute("aria-current", "step");
    expect(items[7]).toHaveTextContent("Not started");
    expect(container.textContent).not.toMatch(/\d+\s*%/);
  });

  it("renders Hindi stage labels", () => {
    renderWithProviders(<StageList stages={stages(["running"])} jobStatus="processing" />, { locale: "hi" });
    expect(screen.getByText("अपलोड की जाँच")).toBeInTheDocument();
  });
});

describe("ClarificationForm", () => {
  const clarificationJob = job({
    status: "requires_clarification",
    clarification_items: [
      {
        id: "c1",
        kind: "confirm_value",
        result_id: "res-potassium",
        analyte_code: "potassium",
        test_name: "Potassium (K+)",
        read_value: "68",
        candidate_value: "6.8",
        unit: "mmol/L",
        page_number: 1,
        reason: "The decimal point may have been missed.",
        safety_relevant: true,
      },
      {
        id: "c2",
        kind: "confirm_value",
        result_id: "res-sodium",
        analyte_code: "sodium",
        test_name: "Sodium",
        read_value: "14O",
        candidate_value: null,
        unit: "mmol/L",
        page_number: 1,
        reason: "A character could not be read.",
        safety_relevant: false,
      },
    ],
  });

  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("lists each uncertain value with what was read and why", () => {
    renderWithProviders(<ClarificationForm job={clarificationJob} onSubmitted={vi.fn()} />);
    const items = screen.getAllByTestId("clarification-item");
    expect(items).toHaveLength(2);
    expect(items[0]).toHaveTextContent("Potassium (K+)");
    expect(items[0]).toHaveTextContent("Important for safety");
    expect(items[0]).toHaveTextContent("68 mmol/L");
    expect(items[0]).toHaveTextContent("6.8 mmol/L");
    expect(items[0]).toHaveTextContent("The decimal point may have been missed.");
  });

  it("requires a choice for each value and validates corrected numbers", async () => {
    const user = userEvent.setup();
    const spy = vi.spyOn(api, "clarifyJob").mockResolvedValue(job({ status: "queued" }));
    renderWithProviders(<ClarificationForm job={clarificationJob} onSubmitted={vi.fn()} />);
    await user.click(screen.getByTestId("clarify-submit"));
    expect(spy).not.toHaveBeenCalled();
    expect(screen.getAllByText("Choose an option for each value, or skip.").length).toBeGreaterThan(0);

    const [first, second] = screen.getAllByTestId("clarification-item");
    await user.click(within(first).getByTestId("clarify-confirm"));
    await user.click(within(second).getByTestId("clarify-correct"));
    const input = within(second).getByLabelText("Value exactly as printed");
    await user.clear(input);
    await user.type(input, "abc");
    await user.click(screen.getByTestId("clarify-submit"));
    expect(spy).not.toHaveBeenCalled();
    expect(within(second).getByText("Enter a number exactly as printed on the report.")).toBeInTheDocument();

    await user.clear(input);
    await user.type(input, "140");
    await user.click(screen.getByTestId("clarify-submit"));
    expect(spy).toHaveBeenCalledWith(
      "job-1",
      [
        { result_id: "res-potassium", action: "confirm" },
        { result_id: "res-sodium", action: "correct", value: "140" },
      ],
      false,
    );
  });

  it("can skip remaining values", async () => {
    const user = userEvent.setup();
    const onSubmitted = vi.fn();
    const updated = job({ status: "queued" });
    const spy = vi.spyOn(api, "clarifyJob").mockResolvedValue(updated);
    renderWithProviders(<ClarificationForm job={clarificationJob} onSubmitted={onSubmitted} />);
    await user.click(within(screen.getAllByTestId("clarification-item")[0]).getByTestId("clarify-exclude"));
    await user.click(screen.getByTestId("clarify-skip"));
    expect(spy).toHaveBeenCalledWith("job-1", [{ result_id: "res-potassium", action: "exclude" }], true);
    await vi.waitFor(() => expect(onSubmitted).toHaveBeenCalledWith(updated));
  });
});
