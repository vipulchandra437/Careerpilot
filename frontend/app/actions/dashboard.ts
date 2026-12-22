"use server";

import { jwtVerify } from "jose";
import { z } from "zod";
import { prisma } from "@/lib/interview/db";
import {
  finishedInterviewSessions,
  interviewAssessment,
  readinessFromSources,
  resumeAssessment,
} from "@/lib/readiness-sources";
import {
  FEATURE_KEYS,
  FEATURES,
  lastSevenDays,
  type DashboardData,
  type FeatureStatus,
  type FeatureView,
} from "@/lib/dashboard";
import { ROLES } from "@/lib/targets";
import { fetchProgressSummary, applyProgressSummaryToFeatures } from "@/lib/dashboard-progress";

const backendUrl = (process.env.BACKEND_API_URL || "http://localhost:8000").replace(/\/$/, "");

type RoleResolve =
  | { status: "resolved"; id: string }
  | { status: "unsupported" }
  | { status: "unknown" }
  | { status: "unavailable" };

async function resolveBackendRoleId(frontendRoleId: string, token: string): Promise<RoleResolve> {
  try {
    const res = await fetch(`${backendUrl}/api/gap/roles/resolve?slug=${encodeURIComponent(frontendRoleId)}`, {
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store",
    });
    if (res.status === 404) return { status: "unknown" };
    if (!res.ok) return { status: "unavailable" };
    const body = await res.json() as any;
    if (body?.resolved === true && typeof body.id === "string") return { status: "resolved", id: body.id };
    if (body?.resolved === false && body?.reason === "no_backend_role") return { status: "unsupported" };
    return { status: "unknown" };
  } catch {
    return { status: "unavailable" };
  }
}

// The FastAPI JWT lives in localStorage, so the client passes it to this
// server action and the signature is checked again before any query runs.
async function userIdFromToken(token: string): Promise<string | null> {
  const secret = process.env.JWT_SECRET_KEY;
  if (!token || !secret) return null;
  try {
    const { payload } = await jwtVerify(token, new TextEncoder().encode(secret), {
      algorithms: ["HS256"],
    });
    return payload.type === "access" && typeof payload.sub === "string" ? payload.sub : null;
  } catch {
    return null;
  }
}

const dashboardSchema = z.object({
  timezone: z.string().min(1).max(64).refine((value) => {
    try {
      new Intl.DateTimeFormat("en-US", { timeZone: value });
      return true;
    } catch {
      return false;
    }
  }, "Unknown timezone"),
});

const progressSchema = z.object({
  featureKey: z.enum(FEATURE_KEYS),
  score: z.number().int().min(0).max(100),
  status: z.enum(["planned", "in_progress", "complete"]),
});

const bounded = (value: number) => Math.min(100, Math.max(0, Math.round(value)));
const statusOf = (value: string): FeatureStatus =>
  value === "complete" || value === "in_progress" ? value : "planned";

export type DashboardResult =
  | { ok: true; data: DashboardData }
  | { ok: false; reason: "auth" | "data" };

export async function getDashboardData(token: string, timezone: string): Promise<DashboardResult> {
  const userId = await userIdFromToken(token);
  if (!userId) return { ok: false, reason: "auth" };
  const parsed = dashboardSchema.safeParse({ timezone });
  const timeZone = parsed.success ? parsed.data.timezone : "UTC";

  try {
    // Each source is read separately so one failure does not erase the others.
    // null means "could not be read" (unavailable), [] means "nothing stored" (missing).
    let rows: Awaited<ReturnType<typeof prisma.featureProgress.findMany>> | null = null;
    let sessions:
      | { id: string; startedAt: Date; endedAt: Date | null; overallScore: number | null }[]
      | null = null;
    let target: { roleId: string } | null = null;
    let progressSummary: Awaited<ReturnType<typeof fetchProgressSummary>> = { status: "unavailable" };
    try {
      rows = await prisma.featureProgress.findMany({ where: { userId } });
    } catch {
      rows = null;
    }
    try {
      sessions = await prisma.interviewSession.findMany({
        where: { userId },
        select: { id: true, startedAt: true, endedAt: true, overallScore: true },
      });
    } catch {
      sessions = null;
    }
    try {
      target = await prisma.targetPreference.findUnique({
        where: { userId },
        select: { roleId: true },
      });
    } catch {
      target = null;
    }
    // Best-effort: authoritative FastAPI progress (role-specific when resolvable).
    let roleResolve: RoleResolve | null = null;
    try {
      roleResolve = target?.roleId ? await resolveBackendRoleId(target.roleId, token) : null;
      const backendRoleId = roleResolve?.status === "resolved" ? roleResolve.id : null;
      // For unsupported/unknown target, do not fetch unrelated role progress as current target.
      if (roleResolve?.status === "unsupported" || roleResolve?.status === "unknown") {
        progressSummary = await fetchProgressSummary(token, null);
      } else {
        progressSummary = await fetchProgressSummary(token, backendRoleId);
      }
    } catch {
      progressSummary = { status: "unavailable" };
    }
    const ps = progressSummary.status === "ok" ? progressSummary.summary : null;
    const targetUnsupported = roleResolve?.status === "unsupported" || roleResolve?.status === "unknown";

    const progress = new Map((rows ?? []).map((row) => [row.featureKey, row]));
    const sessionsList = sessions ?? [];
    const finished = finishedInterviewSessions(sessionsList);
    const readinessSummary = readinessFromSources(
      interviewAssessment(sessions),
      resumeAssessment(rows)
    );
    const readiness = readinessSummary.readiness;
    // Display units are explicit: interview is shown 0-100, resume is 0-100.
    const interviewScore =
      readinessSummary.sources.interview.state === "available"
        ? Math.round((readinessSummary.sources.interview.score ?? 0) * 10)
        : null;
    const resumeScore = readinessSummary.sources.resume.score;

    const baseFeatures: FeatureView[] = FEATURES.map((feature) => {
      if (feature.key === "mock-interviewer") {
        return {
          ...feature,
          score: interviewScore ?? 0,
          status: finished.length ? "complete" : sessionsList.length ? "in_progress" : "planned",
        };
      }
      if (feature.key === "target-company" && target) {
        return { ...feature, score: 100, status: "complete" };
      }
      const row = progress.get(feature.key);
      return {
        ...feature,
        score: bounded(row?.score ?? 0),
        status: row ? statusOf(row.status) : "planned",
      };
    });
    const features: FeatureView[] = applyProgressSummaryToFeatures(baseFeatures, ps, { targetUnsupported, existingProgress: progress });

    const days = lastSevenDays(timeZone);
    const keyFormatter = new Intl.DateTimeFormat("en-CA", {
      timeZone,
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
    });
    const counts = new Map(days.map((day) => [day, 0]));
    for (const session of sessionsList) {
      const key = keyFormatter.format(session.startedAt);
      if (counts.has(key)) counts.set(key, (counts.get(key) ?? 0) + 1);
    }
    const weekday = new Intl.DateTimeFormat("en-US", { weekday: "short", timeZone: "UTC" });
    const weeklyPractice = days.map((date) => ({
      date,
      label: weekday.format(new Date(`${date}T12:00:00Z`)),
      count: counts.get(date) ?? 0,
    }));

    return {
      ok: true,
      data: {
        readiness: readinessSummary.readiness.score,
        resumeScore,
        interviewScore,
        readinessCoverage: readinessSummary.readiness.coverage,
        readinessAssessment: readinessSummary.readiness.assessment,
        readinessSources: {
          interview: readinessSummary.sources.interview,
          resume: readinessSummary.sources.resume,
        },
        features,
        weeklyPractice,
        careerTarget: target?.roleId
          ? {
              roleId: target.roleId,
              title: (() => {
                const base = ROLES.find((r) => r.id === target.roleId)?.title ?? target.roleId;
                if (targetUnsupported) return `${base} (not supported for backend analysis)`;
                return base;
              })(),
            }
          : null,
        gapFreshness: ps?.gap ? { stale: ps.gap.stale === true, reason: ps.gap.stale_reason ?? null, targetRoleId: ps.gap.target_role_id ?? null } : null,
      },
    };
  } catch {
    return { ok: false, reason: "data" };
  }
}

export async function recordFeatureProgress(
  token: string,
  input: { featureKey: string; score: number; status: string }
): Promise<{ ok: boolean }> {
  const userId = await userIdFromToken(token);
  if (!userId) return { ok: false };
  const parsed = progressSchema.safeParse(input);
  if (!parsed.success) return { ok: false };
  const { featureKey, score, status } = parsed.data;
  try {
    await prisma.featureProgress.upsert({
      where: { userId_featureKey: { userId, featureKey } },
      create: { userId, featureKey, score, status },
      update: { score, status },
    });
    return { ok: true };
  } catch {
    return { ok: false };
  }
}
