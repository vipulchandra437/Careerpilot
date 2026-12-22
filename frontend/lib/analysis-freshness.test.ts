import { describe, it, expect } from "vitest";
import { getGapFreshness, getRoadmapFreshness, roadmapUpdateGuidance } from "./analysis-freshness";

describe("getGapFreshness", () => {
  it("missing report", () => {
    expect(getGapFreshness(null).state).toBe("missing");
  });
  it("fresh report", () => {
    expect(getGapFreshness({ stale: false }).state).toBe("fresh");
  });
  it("stale report uses reason", () => {
    const r = getGapFreshness({ stale: true, stale_reason: "Profile changed" });
    expect(r.state).toBe("stale");
    expect(r.reason).toContain("Profile changed");
  });
  it("missing stale metadata is unknown (not fresh)", () => {
    expect(getGapFreshness({}).state).toBe("unknown");
  });
  it("invalid stale metadata is unknown", () => {
    expect(getGapFreshness({ stale: "yes" as any }).state).toBe("unknown");
  });
});

describe("getRoadmapFreshness / roadmapUpdateGuidance", () => {
  it("no roadmap => no message", () => {
    expect(roadmapUpdateGuidance({ state: "stale", reason: "x" }, false).show).toBe(false);
  });

  it("stale gap + roadmap => update gap first", () => {
    const g = roadmapUpdateGuidance({ state: "stale", reason: "x" }, true, { gapCreatedAt: "2026-01-02T00:00:00Z", roadmapCreatedAt: "2026-01-01T00:00:00Z", gapReportId: "g1", roadmapGapReportId: "g1" });
    expect(g.show).toBe(true);
    expect(g.action).toBe("update_gap");
  });

  it("fresh gap but roadmap generated from previous analysis => regenerate roadmap", () => {
    const g = roadmapUpdateGuidance({ state: "fresh", reason: null }, true, {
      gapCreatedAt: "2026-01-02T00:00:00Z",
      roadmapCreatedAt: "2026-01-01T00:00:00Z",
      gapReportId: "g1",
      roadmapGapReportId: "g1",
    });
    expect(g.show).toBe(true);
    expect(g.action).toBe("regenerate_roadmap");
  });

  it("fresh gap and roadmap current => no notice", () => {
    const g = roadmapUpdateGuidance({ state: "fresh", reason: null }, true, {
      gapCreatedAt: "2026-01-01T00:00:00Z",
      roadmapCreatedAt: "2026-01-02T00:00:00Z",
      gapReportId: "g1",
      roadmapGapReportId: "g1",
    });
    expect(g.show).toBe(false);
  });

  it("roadmap points at different gap report => outdated", () => {
    const g = getRoadmapFreshness({ hasRoadmap: true, gapFreshness: { state: "fresh", reason: null }, roadmapGapReportId: "old", gapReportId: "new" });
    expect(g.state).toBe("outdated");
  });

  it("unknown freshness metadata + roadmap => conservative guidance", () => {
    expect(roadmapUpdateGuidance({ state: "unknown", reason: null }, true).show).toBe(true);
  });

  it("missing/unknown timestamps => conservative unknown (not falsely fresh)", () => {
    const g = getRoadmapFreshness({ hasRoadmap: true, gapFreshness: { state: "fresh", reason: null } });
    expect(g.state).toBe("unknown");
  });

  it("failed/unavailable gap freshness => conservative unknown", () => {
    const g = roadmapUpdateGuidance({ state: "unavailable", reason: null }, true);
    expect(g.show).toBe(true);
  });
});
