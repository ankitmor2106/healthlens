import type { Report } from "@/lib/api/types";

/** Where "Open" should take the user for a report in a given state. */
export function reportHref(report: Pick<Report, "id" | "status">): string {
  return report.status === "analyzed" ? `/reports/${report.id}` : `/reports/${report.id}/processing`;
}
