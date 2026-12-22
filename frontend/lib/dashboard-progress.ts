export type ProgressSummary = {
  profile_completion: number;
  gap: { id: string; target_role_id: string; target_role_name?: string | null; created_at?: string | null; gaps_count: number; stale?: boolean; stale_reason?: string | null } | null;
  roadmap: { id: string; status: string; total_milestones: number; completed_milestones: number; progress_percent: number; created_at?: string | null; gap_report_id?: string | null } | null;
  coding: { solved_count: number; attempt_count: number; unique_solved_challenges?: number };
  interviews: { count: number; completed_count: number };
};

export type DashboardProgressState =
  | { status: "ok"; summary: ProgressSummary }
  | { status: "auth_required" }
  | { status: "unavailable" }
  | { status: "invalid" };

const backendUrl = (process.env.BACKEND_API_URL || "http://localhost:8000").replace(/\/$/, "");

function isObj(v: unknown): v is Record<string, unknown> { return !!v && typeof v === "object" && !Array.isArray(v); }
function num(v: unknown, fb = 0): number { return typeof v === "number" && Number.isFinite(v) ? v : fb; }

export function normalizeProgressSummary(raw: unknown): ProgressSummary | null {
  if (!isObj(raw)) return null;
  const codingRaw = isObj(raw.coding) ? raw.coding : {};
  const interviewsRaw = isObj(raw.interviews) ? raw.interviews : {};
  const gapRaw = isObj(raw.gap) ? raw.gap : null;
  const roadmapRaw = isObj(raw.roadmap) ? raw.roadmap : null;
  return {
    profile_completion: Math.max(0, Math.min(100, num(raw.profile_completion, 0))),
    gap: gapRaw && typeof gapRaw.id === "string" && typeof gapRaw.target_role_id === "string" ? {
      id: gapRaw.id,
      target_role_id: gapRaw.target_role_id,
      target_role_name: typeof gapRaw.target_role_name === "string" ? gapRaw.target_role_name : null,
      created_at: typeof gapRaw.created_at === "string" ? gapRaw.created_at : null,
      gaps_count: Math.max(0, num(gapRaw.gaps_count, 0)),
      stale: typeof gapRaw.stale === "boolean" ? gapRaw.stale : undefined,
      stale_reason: typeof gapRaw.stale_reason === "string" ? gapRaw.stale_reason : null,
    } : null,
    roadmap: roadmapRaw && typeof roadmapRaw.id === "string" ? {
      id: roadmapRaw.id,
      status: typeof roadmapRaw.status === "string" ? roadmapRaw.status : "ready",
      total_milestones: Math.max(0, num(roadmapRaw.total_milestones, 0)),
      completed_milestones: Math.max(0, num(roadmapRaw.completed_milestones, 0)),
      progress_percent: Math.max(0, Math.min(100, num(roadmapRaw.progress_percent, 0))),
      created_at: typeof roadmapRaw.created_at === "string" ? roadmapRaw.created_at : null,
      gap_report_id: typeof roadmapRaw.gap_report_id === "string" ? roadmapRaw.gap_report_id : null,
    } : null,
    coding: {
      solved_count: Math.max(0, num(codingRaw.solved_count, 0)),
      attempt_count: Math.max(0, num(codingRaw.attempt_count, 0)),
      unique_solved_challenges: Math.max(0, num(codingRaw.unique_solved_challenges, num(codingRaw.solved_count, 0))),
    },
    interviews: {
      count: Math.max(0, num(interviewsRaw.count, 0)),
      completed_count: Math.max(0, num(interviewsRaw.completed_count, 0)),
    },
  };
}

export async function fetchProgressSummary(token: string, targetRoleId?: string | null): Promise<DashboardProgressState> {
  if (!token) return { status: "auth_required" };
  try {
    const q = targetRoleId ? `?target_role_id=${encodeURIComponent(targetRoleId)}` : "";
    const res = await fetch(`${backendUrl}/api/profile/progress-summary${q}`, {
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store",
    });
    if (res.status === 401) return { status: "auth_required" };
    if (!res.ok) return { status: "unavailable" };
    const summary = normalizeProgressSummary(await res.json());
    if (!summary) return { status: "invalid" };
    return { status: "ok", summary };
  } catch {
    return { status: "unavailable" };
  }
}

export type FeatureLike = { key: string; score: number; status: "planned" | "in_progress" | "complete"; hint: string; [k: string]: any };

export function applyProgressSummaryToFeatures<T extends FeatureLike>(
  features: T[],
  summary: ProgressSummary | null,
  opts: { targetUnsupported: boolean; existingProgress?: Map<string, { score: number; status: string }> } = { targetUnsupported: false }
): T[] {
  const progress = opts.existingProgress ?? new Map();
  const bounded = (v: number) => Math.min(100, Math.max(0, Math.round(v)));
  const statusOf = (v: string): "planned" | "in_progress" | "complete" => (v === "complete" || v === "in_progress" ? v : "planned");
  return features.map((feature) => {
    if (!summary) return feature;
    if (feature.key === "roadmap") {
      if (opts.targetUnsupported) return { ...feature, score: 0, status: "planned", hint: "This career target is not supported for backend gap/roadmap analysis yet. Choose a supported target to see roadmap progress." };
      const rm = summary.roadmap;
      if (!rm) return { ...feature, score: 0, status: "planned", hint: "Run gap analysis for your selected target, then generate a roadmap." };
      if (rm.status === "failed") return { ...feature, score: 0, status: "in_progress", hint: "Roadmap generation failed. Open roadmap to retry." };
      if (rm.status === "generating") return { ...feature, score: Math.max(0, Math.min(100, rm.progress_percent)), status: "in_progress", hint: "Your roadmap is being generated." };
      const total = rm.total_milestones;
      const done = rm.completed_milestones;
      const pct = total > 0 ? Math.max(0, Math.min(100, Math.round((done / total) * 100))) : 0;
      return { ...feature, score: pct, status: total > 0 && done >= total ? "complete" : done > 0 ? "in_progress" : "planned", hint: total > 0 ? `${done}/${total} milestones completed.` : feature.hint };
    }
    if (feature.key === "coding-tests") {
      const c = summary.coding;
      const attempts = c.attempt_count || 0;
      const solved = c.unique_solved_challenges ?? c.solved_count ?? 0;
      // No reliable completion denominator; avoid misleading accuracy %. Show counts.
      return {
        ...feature,
        score: 0,
        status: solved > 0 || attempts > 0 ? "in_progress" : "planned",
        hint: attempts > 0 ? `${solved} unique challenge${solved === 1 ? "" : "s"} solved (${attempts} attempt${attempts === 1 ? "" : "s"} total).` : feature.hint,
      };
    }
    if (feature.key === "profile-analysis" || feature.key === "resume-analysis" || feature.key === "resume-builder") {
      const pct = Math.max(0, Math.min(100, Math.round(summary.profile_completion || 0)));
      const row = progress.get(feature.key);
      const score = feature.key === "profile-analysis" ? pct : Math.max(pct, bounded(row?.score ?? 0));
      const status = score >= 100 ? "complete" : score > 0 ? "in_progress" : (row ? statusOf(row.status) : "planned");
      return { ...feature, score, status, hint: feature.key === "profile-analysis" ? `Profile completion: ${pct}%.` : feature.hint };
    }
    return feature;
  });
}

