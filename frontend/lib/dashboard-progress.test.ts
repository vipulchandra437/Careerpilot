import { describe, it, expect, vi, beforeEach } from "vitest";
import { normalizeProgressSummary, fetchProgressSummary, applyProgressSummaryToFeatures, type ProgressSummary } from "./dashboard-progress";

const baseFeatures = () => ([
  { key: "resume-analysis", name: "Resume", description: "", href: "/r", hint: "resume hint", score: 0, status: "planned" as const },
  { key: "mock-interviewer", name: "Mock", description: "", href: "/m", hint: "mock hint", score: 0, status: "planned" as const },
  { key: "coding-tests", name: "Coding", description: "", href: "/c", hint: "coding hint", score: 0, status: "planned" as const },
  { key: "roadmap", name: "Roadmap", description: "", href: "/rm", hint: "roadmap hint", score: 0, status: "planned" as const },
  { key: "profile-analysis", name: "Profile", description: "", href: "/p", hint: "profile hint", score: 0, status: "planned" as const },
]);

const summary = (over: Partial<ProgressSummary> = {}): ProgressSummary => ({
  profile_completion: 0,
  gap: null,
  roadmap: null,
  coding: { solved_count: 0, attempt_count: 0, unique_solved_challenges: 0 },
  interviews: { count: 0, completed_count: 0 },
  ...over,
});

describe("normalizeProgressSummary", () => {
  it("returns null for invalid payload", () => {
    expect(normalizeProgressSummary(null)).toBeNull();
    expect(normalizeProgressSummary("x")).toBeNull();
  });

  it("normalizes missing/partial fields safely", () => {
    const s = normalizeProgressSummary({ profile_completion: 120, coding: {}, interviews: {} });
    expect(s).not.toBeNull();
    expect(s!.profile_completion).toBe(100);
    expect(s!.coding.attempt_count).toBe(0);
    expect(s!.roadmap).toBeNull();
  });

  it("preserves stale gap metadata fields", () => {
    const s = normalizeProgressSummary({ profile_completion: 50, gap: { id: "g1", target_role_id: "r1", gaps_count: 2, created_at: "2026-01-01T00:00:00Z" }, coding: {}, interviews: {} });
    expect(s!.gap?.id).toBe("g1");
    expect(s!.gap?.target_role_id).toBe("r1");
  });
});

describe("applyProgressSummaryToFeatures", () => {
  it("1. new student no data => planned/zero", () => {
    const out = applyProgressSummaryToFeatures(baseFeatures(), summary());
    const roadmap = out.find(f=>f.key==="roadmap")!;
    const coding = out.find(f=>f.key==="coding-tests")!;
    expect(roadmap.status).toBe("planned");
    expect(roadmap.score).toBe(0);
    expect(coding.status).toBe("planned");
    expect(coding.score).toBe(0);
  });

  it("2. completed manual profile shows 100%", () => {
    const out = applyProgressSummaryToFeatures(baseFeatures(), summary({ profile_completion: 100 }));
    const p = out.find(f=>f.key==="profile-analysis")!;
    expect(p.score).toBe(100);
    expect(p.status).toBe("complete");
  });

  it("6. missing/failed progress summary (null) leaves features unchanged", () => {
    const features = baseFeatures().map(f => ({ ...f, status: f.status as "planned" | "in_progress" | "complete" }));
    features[2].score = 33; features[2].status = "in_progress";
    const out = applyProgressSummaryToFeatures(features, null);
    expect(out.find(f=>f.key==="coding-tests")!.score).toBe(33);
  });

  it("8. valid zero-gap report with no roadmap => planned roadmap (no fake completion)", () => {
    const out = applyProgressSummaryToFeatures(baseFeatures(), summary({ gap: { id:"g", target_role_id:"t", gaps_count:0 } , roadmap: null }));
    expect(out.find(f=>f.key==="roadmap")!.status).toBe("planned");
  });

  it("9. four milestones two complete => 50%", () => {
    const out = applyProgressSummaryToFeatures(baseFeatures(), summary({ roadmap: { id:"r", status:"ready", total_milestones:4, completed_milestones:2, progress_percent:50 } }));
    const rm = out.find(f=>f.key==="roadmap")!;
    expect(rm.score).toBe(50);
    expect(rm.status).toBe("in_progress");
  });

  it("10. fully completed roadmap", () => {
    const out = applyProgressSummaryToFeatures(baseFeatures(), summary({ roadmap: { id:"r", status:"ready", total_milestones:4, completed_milestones:4, progress_percent:100 } }));
    const rm = out.find(f=>f.key==="roadmap")!;
    expect(rm.score).toBe(100);
    expect(rm.status).toBe("complete");
  });

  it("11. failed roadmap generation", () => {
    const out = applyProgressSummaryToFeatures(baseFeatures(), summary({ roadmap: { id:"r", status:"failed", total_milestones:0, completed_milestones:0, progress_percent:0 } }));
    const rm = out.find(f=>f.key==="roadmap")!;
    expect(rm.status).toBe("in_progress");
    expect(rm.score).toBe(0);
    expect(rm.hint.toLowerCase()).toContain("failed");
  });

  it("12. roadmap generating", () => {
    const out = applyProgressSummaryToFeatures(baseFeatures(), summary({ roadmap: { id:"r", status:"generating", total_milestones:0, completed_milestones:0, progress_percent:0 } }));
    const rm = out.find(f=>f.key==="roadmap")!;
    expect(rm.status).toBe("in_progress");
  });

  it("13. five attempts and two unique solved challenges", () => {
    const out = applyProgressSummaryToFeatures(baseFeatures(), summary({ coding: { solved_count:2, attempt_count:5, unique_solved_challenges:2 } }));
    const c = out.find(f=>f.key==="coding-tests")!;
    expect(c.hint).toContain("2 unique challenges solved");
    expect(c.hint).toContain("5 attempts total");
    expect(c.score).toBe(0); // no misleading accuracy percentage
    expect(c.status).toBe("in_progress");
  });

  it("14. repeated successful submissions do not inflate unique solved (uses unique_solved_challenges)", () => {
    const out = applyProgressSummaryToFeatures(baseFeatures(), summary({ coding: { solved_count:1, attempt_count:3, unique_solved_challenges:1 } }));
    const c = out.find(f=>f.key==="coding-tests")!;
    expect(c.hint).toContain("1 unique challenge solved");
    expect(c.hint).toContain("3 attempts total");
  });

  it("15. no coding attempts", () => {
    const out = applyProgressSummaryToFeatures(baseFeatures(), summary({ coding: { solved_count:0, attempt_count:0, unique_solved_challenges:0 } }));
    const c = out.find(f=>f.key==="coding-tests")!;
    expect(c.status).toBe("planned");
    expect(c.score).toBe(0);
  });

  it("23. zero denominators do not produce NaN/Infinity", () => {
    const out = applyProgressSummaryToFeatures(baseFeatures(), summary({ roadmap: { id:"r", status:"ready", total_milestones:0, completed_milestones:0, progress_percent:0 }, coding: { solved_count:0, attempt_count:0, unique_solved_challenges:0 } }));
    const rm = out.find(f=>f.key==="roadmap")!;
    const c = out.find(f=>f.key==="coding-tests")!;
    expect(Number.isFinite(rm.score)).toBe(true);
    expect(Number.isFinite(c.score)).toBe(true);
  });

  it("5/26. unsupported target does not show other-role roadmap progress", () => {
    const out = applyProgressSummaryToFeatures(baseFeatures(), summary({ roadmap: { id:"r", status:"ready", total_milestones:4, completed_milestones:2, progress_percent:50 } }), { targetUnsupported: true });
    const rm = out.find(f=>f.key==="roadmap")!;
    expect(rm.score).toBe(0);
    expect(rm.status).toBe("planned");
    expect(rm.hint.toLowerCase()).toContain("not supported");
  });

  it("27. dashboard reload after updated progress reflects new values", () => {
    const before = applyProgressSummaryToFeatures(baseFeatures(), summary({ roadmap: { id:"r", status:"ready", total_milestones:4, completed_milestones:2, progress_percent:50 } }));
    const after = applyProgressSummaryToFeatures(baseFeatures(), summary({ roadmap: { id:"r", status:"ready", total_milestones:4, completed_milestones:3, progress_percent:75 } }));
    expect(before.find(f=>f.key==="roadmap")!.score).toBe(50);
    expect(after.find(f=>f.key==="roadmap")!.score).toBe(75);
  });
});

describe("fetchProgressSummary", () => {
  beforeEach(() => { vi.resetAllMocks(); });
  it("returns unavailable on network failure", async () => {
    global.fetch = vi.fn().mockRejectedValue(new Error("down")) as any;
    const r = await fetchProgressSummary("tok");
    expect(r.status).toBe("unavailable");
  });
  it("returns auth_required on 401", async () => {
    global.fetch = vi.fn().mockResolvedValue({ ok:false, status:401, json: async()=>({}) }) as any;
    const r = await fetchProgressSummary("tok");
    expect(r.status).toBe("auth_required");
  });
  it("returns invalid on bad body", async () => {
    global.fetch = vi.fn().mockResolvedValue({ ok:true, status:200, json: async()=>("bad") }) as any;
    const r = await fetchProgressSummary("tok");
    expect(r.status).toBe("invalid");
  });
});
