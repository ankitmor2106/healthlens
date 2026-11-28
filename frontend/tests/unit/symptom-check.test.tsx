import { describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { SymptomCheck } from "@/components/safety/symptom-check";
import { api } from "@/lib/api/endpoints";
import type { ContextUpdateResponse, SafetyAssessment } from "@/lib/api/types";
import { EMERGENCY_SYMPTOMS } from "@/lib/symptoms";
import { renderWithProviders } from "./test-utils";

function safety(urgency: SafetyAssessment["urgency"]): SafetyAssessment {
  return {
    urgency,
    state_number: urgency === "potential_emergency" ? 4 : 2,
    headline: "h",
    recommended_action: "a",
    reasons: [],
    emergency_instructions: [],
    offer_facility_search: false,
    facility_search_type: null,
    unverified_safety_values: [],
    limitations: [],
    missing_information: [],
    symptom_check_recommended: false,
    ruleset_version: "demo",
    rules_review_status: "synthetic_demonstration",
  };
}

describe("SymptomCheck", () => {
  it("lists the nine emergency symptoms from the rule set as labelled checkboxes", () => {
    renderWithProviders(<SymptomCheck reportId="r1" completed={false} onUpdated={vi.fn()} />);
    expect(EMERGENCY_SYMPTOMS).toHaveLength(9);
    expect(screen.getAllByRole("checkbox")).toHaveLength(9);
    expect(screen.getByRole("checkbox", { name: "Chest pain, pressure or tightness" })).toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: "Seizure (fit)" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "None of these" })).toBeInTheDocument();
  });

  it("posts selected codes and reports the deterministic reassessment immediately", async () => {
    const user = userEvent.setup();
    const response: ContextUpdateResponse = { safety: safety("potential_emergency"), job_id: "job-2" };
    const spy = vi.spyOn(api, "updateContext").mockResolvedValue(response);
    const onUpdated = vi.fn();
    renderWithProviders(<SymptomCheck reportId="r1" completed={false} onUpdated={onUpdated} />);
    await user.click(screen.getByRole("checkbox", { name: "Chest pain, pressure or tightness" }));
    await user.click(screen.getByRole("checkbox", { name: "Fainting or loss of consciousness" }));
    expect(screen.getByText(/call 112 now/i)).toBeInTheDocument();
    await user.click(screen.getByTestId("symptom-submit"));
    expect(spy).toHaveBeenCalledWith("r1", ["chest_pain", "fainting"]);
    await waitFor(() => expect(onUpdated).toHaveBeenCalledWith(response));
    expect(await screen.findByTestId("symptom-check-done")).toBeInTheDocument();
    expect(screen.getByTestId("symptom-announcement")).toHaveTextContent("Urgency updated: Possible emergency");
  });

  it("'None of these' submits an empty list", async () => {
    const user = userEvent.setup();
    const spy = vi.spyOn(api, "updateContext").mockResolvedValue({ safety: safety("non_emergency_review"), job_id: null });
    renderWithProviders(<SymptomCheck reportId="r9" completed={false} onUpdated={vi.fn()} />);
    await user.click(screen.getByTestId("symptom-none"));
    expect(spy).toHaveBeenCalledWith("r9", []);
  });

  it("asks for a selection instead of submitting nothing", async () => {
    const user = userEvent.setup();
    const spy = vi.spyOn(api, "updateContext");
    renderWithProviders(<SymptomCheck reportId="r1" completed={false} onUpdated={vi.fn()} />);
    await user.click(screen.getByTestId("symptom-submit"));
    expect(screen.getByRole("alert")).toHaveTextContent("Select at least one symptom");
    expect(spy).not.toHaveBeenCalled();
  });

  it("shows a compact completed state that can be reopened", async () => {
    const user = userEvent.setup();
    renderWithProviders(<SymptomCheck reportId="r1" completed onUpdated={vi.fn()} />);
    expect(screen.getByText("Symptom check completed")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Update my symptoms" }));
    expect(screen.getAllByRole("checkbox")).toHaveLength(9);
  });

  it("renders Hindi symptom labels", () => {
    renderWithProviders(<SymptomCheck reportId="r1" completed={false} onUpdated={vi.fn()} />, { locale: "hi" });
    expect(screen.getByRole("checkbox", { name: "सीने में दर्द, दबाव या जकड़न" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "इनमें से कोई नहीं" })).toBeInTheDocument();
  });
});
