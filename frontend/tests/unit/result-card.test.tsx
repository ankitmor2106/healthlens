import { describe, expect, it } from "vitest";
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { CitationChips, CitationProvider, CitationsList } from "@/components/results/citations";
import { ResultCard, ResultsTable } from "@/components/results/result-views";
import { VerificationBadge } from "@/components/results/verification-badge";
import type { Citation, ViewResult } from "@/lib/api/types";
import { renderWithProviders } from "./test-utils";

function result(overrides: Partial<ViewResult> = {}): ViewResult {
  return {
    id: "r1",
    name: "Fasting Blood Glucose",
    original_name: "Fasting Blood Sugar (FBS)",
    category: "glucose",
    value: "142 H",
    unit: "mg/dL",
    reference_interval: "70 - 100",
    comparison: "above_range",
    comparison_label: "Above range",
    lab_flag: "H",
    verification_status: "verified",
    is_calculated: false,
    calculation: null,
    page_number: 1,
    explanation: "Your Fasting Blood Glucose is above the laboratory's reference interval.",
    evidence_keys: ["E7"],
    notes: ["value text and row position confirmed in the PDF"],
    issues: [],
    ...overrides,
  };
}

describe("VerificationBadge", () => {
  it.each([
    ["verified", "Verified"],
    ["user_confirmed", "Confirmed by you"],
    ["unverified", "Not verified"],
    ["conflict", "Conflicting readings"],
    ["excluded", "Excluded"],
  ])("labels %s as %s with an explanation for assistive tech", (status, label) => {
    renderWithProviders(<VerificationBadge status={status} />);
    const badge = screen.getByTestId("verification-badge");
    expect(badge).toHaveTextContent(label);
    expect(badge.querySelector(".sr-only")?.textContent?.length).toBeGreaterThan(5);
    expect(badge.querySelector("svg")).not.toBeNull();
  });

  it("treats unknown statuses conservatively as not verified", () => {
    renderWithProviders(<VerificationBadge status="something_new" />);
    expect(screen.getByTestId("verification-badge")).toHaveAttribute("data-status", "unverified");
  });
});

describe("ResultCard", () => {
  it("shows the original printed value, unit, reference interval, comparison and verification", async () => {
    const user = userEvent.setup();
    renderWithProviders(<ResultCard result={result()} />);
    const card = screen.getByTestId("result-card");
    expect(card).toHaveTextContent("Fasting Blood Glucose");
    expect(card).toHaveTextContent("Printed as “Fasting Blood Sugar (FBS)”");
    expect(card).toHaveTextContent("142 H");
    expect(card).toHaveTextContent("mg/dL");
    expect(card).toHaveTextContent("70 - 100");
    expect(card).toHaveTextContent("Above range");
    expect(within(card).getByTestId("verification-badge")).toHaveTextContent("Verified");
    // Details are progressive: hidden until expanded.
    const toggle = within(card).getByRole("button", { name: /Show details/ });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    await user.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(card).toHaveTextContent("value text and row position confirmed in the PDF");
  });

  it("labels user-confirmed and calculated values", () => {
    renderWithProviders(<ResultCard result={result({ verification_status: "user_confirmed", is_calculated: true })} />);
    expect(screen.getByText("Confirmed by you")).toBeInTheDocument();
    expect(screen.getByText("Calculated")).toBeInTheDocument();
  });
});

describe("ResultsTable", () => {
  it("renders an accessible table with a row header per test", () => {
    renderWithProviders(
      <ResultsTable results={[result(), result({ id: "r2", name: "HbA1c", original_name: "HbA1c", value: "5.2", unit: "%", comparison: "within_range", comparison_label: "Within range", verification_status: "unverified" })]} />,
    );
    const table = screen.getByRole("table");
    expect(within(table).getAllByRole("columnheader").map((h) => h.textContent)).toEqual(
      expect.arrayContaining(["Test", "Result", "Reference interval", "Compared with interval", "Verification"]),
    );
    const rows = within(table).getAllByTestId("result-row");
    expect(rows).toHaveLength(2);
    expect(within(rows[1]).getByRole("rowheader")).toHaveTextContent("HbA1c");
    expect(within(rows[1]).getByTestId("verification-badge")).toHaveTextContent("Not verified");
  });
});

describe("citation chips", () => {
  const citations: Citation[] = [
    {
      key: "E7",
      title: "Blood Glucose Test",
      section: "What is it used for?",
      organization: "U.S. National Library of Medicine (NLM)",
      url: "https://medlineplus.gov/lab-tests/blood-glucose-test/",
      excerpt: "A blood glucose test measures the glucose levels in your blood.",
      review_status: "source_verified",
      evidence_category: "patient_education",
      last_reviewed: null,
    },
  ];

  it("expands the matching source with its review-status label when a chip is activated", async () => {
    const user = userEvent.setup();
    renderWithProviders(
      <CitationProvider citations={citations}>
        <p>
          Statement
          <CitationChips keys={["E7"]} />
        </p>
        <CitationsList />
      </CitationProvider>,
    );
    const chip = screen.getByTestId("citation-chip");
    expect(chip).toHaveAccessibleName(/Source E7: Blood Glucose Test — U.S. National Library of Medicine/);
    expect(screen.queryByText("Source-verified (not clinician-reviewed)")).toBeNull();
    await user.click(chip);
    expect(await screen.findByText("Source-verified (not clinician-reviewed)")).toBeInTheDocument();
    expect(screen.getByText(/A blood glucose test measures/)).toBeInTheDocument();
  });
});
