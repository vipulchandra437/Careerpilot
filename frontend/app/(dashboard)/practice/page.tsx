"use client";

import { Suspense } from "react";
import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { AlertTriangle, Loader2 } from "lucide-react";
import { Dashboard } from "@/components/practice/dashboard";
import { ProblemsView } from "@/components/practice/problems-view";
import { StudioSwitcher } from "@/components/practice/studio-switcher";
import { Workspace, type WorkspaceProblem } from "@/components/practice/workspace";

interface ProblemDetail {
  id: string;
  slug: string | null;
  number: number | null;
  title: string;
  prompt: string;
  skill: string;
  difficulty: string;
  language?: string;
  starter_code: string;
  starter_templates?: Record<string, string>;
  hints?: string[];
  companies?: string[];
  samples?: { name: string; stdin: string; expected: string }[];
  expected_time_complexity?: string | null;
  bookmarked?: boolean;
}

function toWorkspaceProblem(detail: ProblemDetail, milestoneId?: string | null): WorkspaceProblem {
  const starters = detail.starter_templates && Object.keys(detail.starter_templates).length
    ? detail.starter_templates
    : { [detail.language || "python"]: detail.starter_code };
  return {
    id: detail.id,
    slug: detail.slug ?? null,
    number: detail.number ?? null,
    title: detail.title,
    prompt: detail.prompt,
    skill: detail.skill,
    difficulty: detail.difficulty,
    starterCode: detail.starter_code,
    starters,
    language: detail.language || "python",
    hints: detail.hints ?? [],
    companies: detail.companies ?? [],
    samples: detail.samples ?? [],
    expectedTimeComplexity: detail.expected_time_complexity ?? null,
    bookmarked: detail.bookmarked ?? false,
    milestoneId: milestoneId ?? null,
  };
}

function PracticeContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const problemParam = searchParams.get("problem") || "";
  const challengeIdParam = searchParams.get("challengeId") || "";
  const milestoneId = searchParams.get("milestoneId") || "";
  const initRef = useRef(false);

  const [problem, setProblem] = useState<WorkspaceProblem | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [view, setView] = useState<"problems" | "workspace" | "dashboard">("dashboard");
  const viewParam = searchParams.get("view") || "";

  const authExpired = useCallback(() => {
    localStorage.removeItem("access_token");
    router.push("/login?reason=expired");
  }, [router]);

  // Dashboard/Workspace are views of this page, so a `?view=` link must win
  // over the problem state; otherwise fall back to the open problem.
  useEffect(() => {
    if (viewParam === "dashboard") setView("dashboard");
    else if (viewParam === "problems") setView("problems");
    else if (viewParam === "workspace") setView("workspace");
    else setView(problem ? "workspace" : "dashboard");
  }, [viewParam, problem]);

  const [practiceStats, setPracticeStats] = useState<{
    problemCount: number;
    dailyStreak: number;
    solveRate: number;
    difficultyStats: Record<string, number>;
    heatmap: { date: string; count: number }[];
    dailyChallenge: {
      id: string;
      slug: string | null;
      number: number | null;
      title: string;
      difficulty: string;
    } | null;
  } | null>(null);

  const fetchPracticeStats = useCallback(async () => {
    const token = localStorage.getItem("access_token");
    if (!token) return;
    try {
      const res = await fetch(`/api/challenges/practice/stats`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (res.status === 401) {
        authExpired();
        return;
      }
      if (!res.ok) throw new Error("Failed to fetch practice stats");
      const data = await res.json();
      setPracticeStats(data);
    } catch (err) {
      console.error("Failed to fetch practice stats:", err);
    }
  }, [authExpired]);

  const openCurated = useCallback(async (slug: string) => {
    setLoading(true);
    setError("");
    const token = localStorage.getItem("access_token");
    try {
      const res = await fetch(`/api/dsa/problems/${encodeURIComponent(slug)}`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (res.status === 401) {
        authExpired();
        return;
      }
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        setError(data.detail || "Could not open this problem.");
        setProblem(null);
        return;
      }
      setProblem(toWorkspaceProblem(data));
      setView("workspace");
    } catch {
      setError("Network error. Please refresh the page.");
    } finally {
      setLoading(false);
    }
  }, [authExpired]);

  const openRoadmapChallenge = useCallback(async (id: string) => {
    setLoading(true);
    setError("");
    const token = localStorage.getItem("access_token");
    try {
      const res = await fetch(`/api/challenges/${encodeURIComponent(id)}`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (res.status === 401) {
        authExpired();
        return;
      }
      if (res.ok) {
        setProblem(toWorkspaceProblem(await res.json(), milestoneId));
        setView("workspace");
        return;
      }
      const skill = searchParams.get("skill") || "";
      if (res.status !== 404 || !skill || !milestoneId) {
        const data = await res.json().catch(() => ({}));
        setError(data.detail || "Could not open this practice challenge.");
        return;
      }
      const genRes = await fetch("/api/challenges/generate", {
        method: "POST",
        headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
        body: JSON.stringify({
          skill,
          difficulty: "adaptive",
          language: "python",
          target_role_id: searchParams.get("targetRoleId") || null,
          roadmap_milestone_id: milestoneId,
        }),
      });
      const data = await genRes.json().catch(() => ({}));
      if (!genRes.ok) {
        setError(data.detail || "Could not generate a practice challenge.");
        return;
      }
      setProblem(toWorkspaceProblem(data, milestoneId));
      setView("workspace");
    } catch {
      setError("Network error. Please refresh the page.");
    } finally {
      setLoading(false);
    }
  }, [authExpired, milestoneId, searchParams]);

  useEffect(() => {
    const token = localStorage.getItem("access_token");
    if (!token) {
      router.push("/login");
      return;
    }
    if (problemParam) {
      void openCurated(problemParam);
      return;
    }
    setProblem(null);
    setError("");
    if (challengeIdParam && !initRef.current) {
      initRef.current = true;
      void openRoadmapChallenge(challengeIdParam);
    }
    void fetchPracticeStats();
  }, [problemParam, challengeIdParam, openCurated, openRoadmapChallenge, router, fetchPracticeStats]);

  const openProblem = (slug: string) => {
    router.push(`/practice?problem=${encodeURIComponent(slug)}`);
    setView("problems");
  };

  return (
    <main className="min-h-screen bg-[#F8FAFC] text-[#0F172A]">
      <div className="mx-auto w-full max-w-[90rem] px-4 pb-28 pt-4 sm:px-6 lg:pb-6">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <nav aria-label="Breadcrumb" className="flex min-w-0 items-center gap-1.5 text-sm text-[#64748B]">
            <Link href="/practice" className="hover:text-[#0F172A]">Practice</Link>
            <span aria-hidden="true">/</span>
            <span className="truncate font-medium text-[#0F172A]">
              {problem ? problem.title : "DSA Studio"}
            </span>
          </nav>
          <StudioSwitcher
            active={view as any}
            problemHref={problem ? `/practice?problem=${encodeURIComponent(problem.slug || problem.id)}` : undefined}
          />
        </div>

        {error && (
          <div role="alert" className="mb-4 rounded-lg border border-[#FECACA] bg-[#FEF2F2] px-3 py-2 text-sm text-[#B91C1C]">
            <AlertTriangle className="mr-2 inline h-4 w-4" />
            {error}
          </div>
        )}

        {loading ? (
          <div className="flex items-center gap-3 p-6 text-[#64748B]">
            <Loader2 className="h-4 w-4 animate-spin" /> Opening problem...
          </div>
        ) : view === "dashboard" ? (
          <Dashboard
            problemCount={practiceStats?.problemCount ?? 0}
            dailyStreak={practiceStats?.dailyStreak ?? 0}
            solveRate={practiceStats?.solveRate ?? 0}
            difficultyStats={practiceStats?.difficultyStats ?? {}}
            heatmap={practiceStats?.heatmap ?? []}
            dailyChallenge={practiceStats?.dailyChallenge ?? null}
          />
        ) : problem ? (
          <Workspace problem={problem} onAuthExpired={authExpired} />
        ) : (
          <ProblemsView onOpen={openProblem} />
        )}
      </div>
    </main>
  );
}

export default function PracticePage() {
  return (
    <Suspense
      fallback={
        <main className="flex min-h-screen items-center justify-center bg-[#F8FAFC] p-8">
          <div className="flex items-center gap-3 text-[#64748B]">
            <Loader2 className="h-5 w-5 animate-spin" />
            <p>Loading practice...</p>
          </div>
        </main>
      }
    >
      <PracticeContent />
    </Suspense>
  );
}
