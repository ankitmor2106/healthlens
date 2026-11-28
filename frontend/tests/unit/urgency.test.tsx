import { describe, expect, it } from "vitest";
import { screen, within } from "@testing-library/react";
import { EmergencyBanner } from "@/components/safety/emergency-banner";
import { UrgencyBadge } from "@/components/safety/urgency-badge";
import type { SafetyAssessment, Urgency } from "@/lib/api/types";
import { isHighUrgency, URGENCY_META } from "@/lib/urgency";
import { renderWithProviders } from "./test-utils";

const CASES: [Urgency, number, string, string][] = [
  ["lower_apparent_urgency", 1, "Lower apparent urgency", "कम स्पष्ट तात्कालिकता"],
  ["non_emergency_review", 2, "Medical review recommended", "चिकित्सकीय समीक्षा की सलाह"],
  ["urgent_review", 3, "Urgent medical review", "तुरंत चिकित्सकीय समीक्षा"],
  ["potential_emergency", 4, "Possible emergency", "संभावित आपात स्थिति"],
  ["unable_to_assess", 5, "Unable to assess", "आकलन संभव नहीं"],
];

const emergencySafety: SafetyAssessment = {
  urgency: "potential_emergency",
  state_number: 4,
  headline: "Possible emergency — seek emergency care now",
  recommended_action: "Call 112 or go to the nearest emergency department now.",
  reasons: [{ kind: "value_rule", message: "Potassium is critical.", value_display: "6.8 mmol/L" }],
  emergency_instructions: ["Call 112 now.", "Do not drive yourself."],
  offer_facility_search: true,
  facility_search_type: "emergency",
  unverified_safety_values: [],
  limitations: [],
  missing_information: [],
  symptom_check_recommended: true,
  ruleset_version: "demo-2026.11-1",
  rules_review_status: "synthetic_demonstration",
};

describe("urgency states", () => {
  it.each(CASES)("%s maps to state %i with an icon and a text label", (urgency, state, en) => {
    expect(URGENCY_META[urgency].state).toBe(state);
    const { container } = renderWithProviders(<UrgencyBadge urgency={urgency} showState />);
    const badge = screen.getByTestId("urgency-badge");
    expect(badge).toHaveTextContent(en);
    expect(badge).toHaveTextContent(`State ${state} of 5`);
    // Never colour alone: an icon (svg) accompanies the text label.
    expect(container.querySelector("svg")).not.toBeNull();
  });

  it.each(CASES)("%s has a Hindi label", (urgency, _state, _en, hi) => {
    renderWithProviders(<UrgencyBadge urgency={urgency} />, { locale: "hi" });
    expect(screen.getByTestId("urgency-badge")).toHaveTextContent(hi);
  });

  it("shows a neutral badge when no urgency is known", () => {
    renderWithProviders(<UrgencyBadge urgency={null} />);
    expect(screen.getByText("Not yet assessed")).toBeInTheDocument();
  });

  it("flags only urgent and emergency states as high urgency", () => {
    expect(CASES.filter(([u]) => isHighUrgency(u)).map(([u]) => u)).toEqual(["urgent_review", "potential_emergency"]);
  });
});

describe("EmergencyBanner", () => {
  it("renders an alert with a tel: call button, instructions and a find-care link", () => {
    renderWithProviders(<EmergencyBanner urgency="potential_emergency" safety={emergencySafety} emergencyNumber="112" reportId="r1" />);
    const alert = screen.getByRole("alert");
    expect(within(alert).getByRole("heading", { name: /Possible emergency — seek emergency care now/ })).toBeInTheDocument();
    const call = within(alert).getByRole("link", { name: /Call 112 now/ });
    expect(call).toHaveAttribute("href", "tel:112");
    expect(within(alert).getByRole("link", { name: /Find nearest emergency department/ })).toHaveAttribute(
      "href",
      "/find-care?type=emergency&report=r1",
    );
    const items = within(alert).getAllByRole("listitem");
    expect(items.map((li) => li.textContent)).toEqual(["Call 112 now.", "Do not drive yourself."]);
    expect(alert).toHaveTextContent("State 4 of 5");
  });

  it("falls back to built-in instructions when the safety text is not loaded yet", () => {
    renderWithProviders(<EmergencyBanner urgency="urgent_review" emergencyNumber="112" preliminary />);
    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent("Urgent medical review needed");
    expect(alert).toHaveTextContent("Arrange to see a doctor today");
    expect(within(alert).getByRole("link", { name: /Find urgent care nearby/ })).toHaveAttribute("href", "/find-care?type=urgent_care");
    expect(alert).toHaveTextContent("the full explanation is still being prepared");
  });

  it.each(["lower_apparent_urgency", "non_emergency_review", "unable_to_assess", null] as const)("is not shown for %s", (u) => {
    renderWithProviders(<EmergencyBanner urgency={u} />);
    expect(screen.queryByRole("alert")).toBeNull();
  });
});
