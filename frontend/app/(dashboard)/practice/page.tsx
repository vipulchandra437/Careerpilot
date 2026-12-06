"use client";

import { Suspense } from "react";
import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { AlertTriangle, ArrowDown, Loader2 } from "lucide-react";
import { Dashboard } from "@/components/practice/dashboard";
import { ProblemsView } from "@/components/practice/problems-view";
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

  const authExpired = useCallback(() => {
    localStorage.removeItem("access_token");
    router.push("/login?reason=expired");
  }, [router]);

  const [practiceStats, setPracticeStats] = useState<{
    problemCount: number;
    dailyStreak: number;
    contributionStreak?: number;
    solveRate: number;
    difficultyStats: Record<string, number>;
    heatmap: { date: string; count: number }[];
    progress?: { date: string; solved: number }[];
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
          {!problem && !loading && (
            <a
              href="#practice-questions"
              className="inline-flex items-center gap-2 rounded-lg bg-[#2563EB] px-3 py-2 text-sm font-medium text-white hover:bg-[#1D4ED8]"
            >
              Practice questions
              <ArrowDown className="h-4 w-4" />
            </a>
          )}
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
        ) : problem ? (
          <Workspace problem={problem} onAuthExpired={authExpired} />
        ) : (
          <>
            <Dashboard
              problemCount={practiceStats?.problemCount ?? 0}
              dailyStreak={practiceStats?.dailyStreak ?? 0}
              contributionStreak={practiceStats?.contributionStreak ?? 0}
              solveRate={practiceStats?.solveRate ?? 0}
              difficultyStats={practiceStats?.difficultyStats ?? {}}
              heatmap={practiceStats?.heatmap ?? []}
              progress={practiceStats?.progress ?? []}
              dailyChallenge={practiceStats?.dailyChallenge ?? null}
            />
            <div id="practice-questions" className="scroll-mt-24">
              <div className="mb-3 flex items-center justify-between gap-3">
                <h2 className="text-lg font-semibold text-[#0F172A]">Practice questions</h2>
                <p className="text-sm text-[#64748B]">Pick a problem to open the workspace.</p>
              </div>
              <ProblemsView onOpen={openProblem} />
            </div>
          </>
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
