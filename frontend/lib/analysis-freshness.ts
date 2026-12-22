export type FreshnessState =
  | "fresh"
  | "stale"
  | "missing"
  | "unknown"      // metadata missing/unavailable
  | "unavailable"; // request failed

export interface FreshnessInfo {
  state: FreshnessState;
  reason: string | null;
}

export function getGapFreshness(report: { stale?: unknown; stale_reason?: unknown } | null | undefined): FreshnessInfo {
  if (!report) return { state: "missing", reason: null };
  if (typeof report.stale !== "boolean") return { state: "unknown", reason: null };
  if (report.stale) {
    return {
      state: "stale",
      reason: typeof report.stale_reason === "string" && report.stale_reason.trim() ? report.stale_reason : "Your profile changed since this analysis. Run the analysis again to update your skill gaps.",
    };
  }
  return { state: "fresh", reason: null };
}

export function shouldShowStaleNotice(info: FreshnessInfo): boolean {
  return info.state === "stale";
}

export type RoadmapFreshnessState = "current" | "outdated" | "unknown" | "missing";

export function getRoadmapFreshness(input: {
  hasRoadmap: boolean;
  gapFreshness: FreshnessInfo;
  roadmapCreatedAt?: string | null;
  gapCreatedAt?: string | null;
  roadmapGapReportId?: string | null;
  gapReportId?: string | null;
}): { state: RoadmapFreshnessState; reason: string | null } {
  if (!input.hasRoadmap) return { state: "missing", reason: null };
  if (input.gapFreshness.state === "stale") {
    return { state: "outdated", reason: "Your skill analysis is outdated. Update the gap analysis first, then regenerate the roadmap." };
  }
  if (input.gapFreshness.state === "unknown" || input.gapFreshness.state === "unavailable") {
    return { state: "unknown", reason: "Freshness could not be confirmed. If you changed your profile recently, rerun gap analysis before regenerating the roadmap." };
  }
  // Gap is fresh/missing-known: compare roadmap generation time to gap analysis time when available.
  if (input.roadmapGapReportId && input.gapReportId && input.roadmapGapReportId !== input.gapReportId) {
    return { state: "outdated", reason: "This roadmap was generated from a previous gap analysis. Regenerate it to reflect your latest skill gaps." };
  }
  const r = input.roadmapCreatedAt ? Date.parse(input.roadmapCreatedAt) : NaN;
  const g = input.gapCreatedAt ? Date.parse(input.gapCreatedAt) : NaN;
  if (Number.isFinite(r) && Number.isFinite(g)) {
    if (r < g) {
      return { state: "outdated", reason: "Your skill analysis was updated after this roadmap was generated. Regenerate the roadmap to reflect your latest skill gaps." };
    }
    return { state: "current", reason: null };
  }
  // No reliable linkage timestamps => conservative unknown.
  return { state: "unknown", reason: "Roadmap freshness could not be confirmed. If you reran gap analysis, regenerate the roadmap." };
}

export function roadmapUpdateGuidance(gapFreshness: FreshnessInfo, hasRoadmap: boolean, opts?: { roadmapCreatedAt?: string | null; gapCreatedAt?: string | null; roadmapGapReportId?: string | null; gapReportId?: string | null }): { show: boolean; message: string; action: "update_gap" | "regenerate_roadmap" | null } {
  const r = getRoadmapFreshness({
    hasRoadmap,
    gapFreshness,
    roadmapCreatedAt: opts?.roadmapCreatedAt,
    gapCreatedAt: opts?.gapCreatedAt,
    roadmapGapReportId: opts?.roadmapGapReportId,
    gapReportId: opts?.gapReportId,
  });
  if (r.state === "outdated") {
    const action = gapFreshness.state === "stale" ? "update_gap" : "regenerate_roadmap";
    return { show: true, message: r.reason || "Update your roadmap.", action };
  }
  if (r.state === "unknown") return { show: true, message: r.reason || "Freshness could not be confirmed.", action: null };
  return { show: false, message: "", action: null };
}
