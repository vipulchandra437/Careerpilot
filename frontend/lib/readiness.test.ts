import { describe, expect, it } from "vitest";
import { computeDashboardReadiness, computeReadiness } from "./readiness";

describe("computeReadiness (authoritative)", () => {
  it("Case 1: interview 8/10 resume 70 => 76 both", () => {
    const r = computeReadiness({ interviewScore: 8, resumeScore: 70 });
    expect(r.score).toBe(76);
    expect(r.interviewComponent).toBe(48);
    expect(r.resumeComponent).toBe(28);
    expect(r.coverage).toBe("both");
    expect(r.assessment).toBe("complete");
  });

  it("Case 2: interview 9 resume 80 => 86", () => {
    const r = computeReadiness({ interviewScore: 9, resumeScore: 80 });
    expect(r.score).toBe(86);
    expect(r.coverage).toBe("both");
  });

  it("Case 3: interview 10 resume 100 => 100", () => {
    expect(computeReadiness({ interviewScore: 10, resumeScore: 100 }).score).toBe(100);
  });

  it("Case 4: genuine zeros both => 0 both (not missing)", () => {
    const r = computeReadiness({ interviewScore: 0, resumeScore: 0 });
    expect(r.score).toBe(0);
    expect(r.coverage).toBe("both");
    expect(r.assessment).toBe("complete");
  });

  it("Case 5: interview 0 resume 80 => 32", () => {
    const r = computeReadiness({ interviewScore: 0, resumeScore: 80 });
    expect(r.score).toBe(32);
    expect(r.coverage).toBe("both");
  });

  it("Case 6: interview 8 resume 0 => 48", () => {
    const r = computeReadiness({ interviewScore: 8, resumeScore: 0 });
    expect(r.score).toBe(48);
    expect(r.coverage).toBe("both");
  });

  it("Case 7: resume only 80 => 80 partial", () => {
    const r = computeReadiness({ interviewScore: null, resumeScore: 80 });
    expect(r.score).toBe(80);
    expect(r.coverage).toBe("resume");
    expect(r.assessment).toBe("partial");
  });

  it("Case 8: interview only 6 => 60 partial", () => {
    const r = computeReadiness({ interviewScore: 6, resumeScore: null });
    expect(r.score).toBe(60);
    expect(r.coverage).toBe("interview");
    expect(r.assessment).toBe("partial");
  });

  it("Case 9: neither assessed => not assessed", () => {
    const r = computeReadiness({});
    expect(r.score).toBe(0);
    expect(r.coverage).toBe("none");
    expect(r.assessment).toBe("not_assessed");
  });

  it("Case 10: interview genuine 0, resume missing => 0 interview partial", () => {
    const r = computeReadiness({ interviewScore: 0, resumeScore: null });
    expect(r.score).toBe(0);
    expect(r.coverage).toBe("interview");
    expect(r.assessment).toBe("partial");
  });

  it("Case 11: resume genuine 0, interview missing => 0 resume partial", () => {
    const r = computeReadiness({ interviewScore: null, resumeScore: 0 });
    expect(r.score).toBe(0);
    expect(r.coverage).toBe("resume");
    expect(r.assessment).toBe("partial");
  });

  it("handles decimals and rounding boundaries", () => {
    // 0.6*7.5 + 0.4*75 = 4.5 + 30 = 34.5 => 35? compute in 10-scale: 0.6*7.5 + 0.4*7.5 = 7.5 => 75
    expect(computeReadiness({ interviewScore: 7.5, resumeScore: 75 }).score).toBe(75);
    // rounding: 0.6*8.3 + 0.4*7.1 = 4.98 + 2.84 = 7.82 => 78
    expect(computeReadiness({ interviewScore: 8.3, resumeScore: 71 }).score).toBe(78);
  });

  it("clamps out-of-range values", () => {
    expect(computeReadiness({ interviewScore: 12, resumeScore: 200 }).score).toBe(100);
    expect(computeReadiness({ interviewScore: -1, resumeScore: -5 }).score).toBe(0);
  });

  it("treats NaN/Infinity/undefined/malformed as missing", () => {
    expect(computeReadiness({ interviewScore: NaN, resumeScore: Infinity }).coverage).toBe("none");
    expect(computeReadiness({ interviewScore: undefined, resumeScore: undefined }).assessment).toBe("not_assessed");
    // malformed via runtime cast
    expect(computeReadiness({ interviewScore: "8" as any, resumeScore: {} as any }).coverage).toBe("none");
  });
});

describe("computeDashboardReadiness (compat wrapper)", () => {
  it("same 60/40 result for both present (0-100 inputs)", () => {
    expect(computeDashboardReadiness({ resumeScore: 70, interviewScore: 80 })).toBe(76);
    expect(computeDashboardReadiness({ resumeScore: 35, interviewScore: 90 })).toBe(68);
  });

  it("missing group is NOT penalized (policy change)", () => {
    // Updated from old behavior (28/48) to M4 policy (available-only).
    expect(computeDashboardReadiness({ resumeScore: 70 })).toBe(70);
    expect(computeDashboardReadiness({ interviewScore: 80 })).toBe(80);
  });

  it("genuine zeros remain zeros (not missing)", () => {
    expect(computeDashboardReadiness({ resumeScore: 0, interviewScore: 0 })).toBe(0);
  });

  it("missing both returns 0 with not-assessed semantics (numeric fallback)", () => {
    expect(computeDashboardReadiness({})).toBe(0);
  });

  it("clamps out-of-range", () => {
    expect(computeDashboardReadiness({ resumeScore: 200, interviewScore: -5 })).toBe(40);
  });
});
