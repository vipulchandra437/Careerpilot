"use client";

import { useEffect, useState, useCallback, Suspense, useRef } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { ChevronLeft, Loader2, Play, Send, CheckCircle2, XCircle, Clock, AlertTriangle } from "lucide-react";
import { recordFeatureProgress } from "@/app/actions/dashboard";
import { ProblemsView } from "@/components/practice/problems-view";

interface TestResult {
  name: string;
  passed: boolean;
  timed_out: boolean;
  exit_code: number | null;
  stdout: string;
  expected?: string;
  stderr: string;
  elapsed_ms: number;
}

const cardClass = "card";

const primaryBtn =
  "btn-primary focus-ring !px-4 !py-2 !text-sm disabled:opacity-50";

const runBtn =
  "btn-secondary focus-ring !px-4 !py-2 !text-sm disabled:pointer-events-none disabled:opacity-50";

const codeEditorClass =
  "w-full min-h-[26rem] flex-1 resize-y rounded-xl border border-line bg-panel p-4 font-mono text-sm text-emerald-700 focus:outline-none focus:ring-2 focus:ring-brand-500/20 placeholder:text-muted";

function PracticeContent() {
  const router = useRouter();
  const searchParams = useSearchParams();

  const [challenge, setChallenge] = useState<{
    id: string; title: string; prompt: string; function_signature: string; starter_code: string;
    difficulty: string; skill: string; language: string; expected_time_complexity: string | null;
  } | null>(null);
  const [code, setCode] = useState("");
  const [loading, setLoading] = useState(false);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState("");
  const [results, setResults] = useState<TestResult[] | null>(null);
  const [lastPassed, setLastPassed] = useState<boolean | null>(null);
  const [milestoneMarked, setMilestoneMarked] = useState(false);

  const milestoneId = searchParams.get("milestoneId") || "";
  const challengeIdParam = searchParams.get("challengeId") || "";
  const initRef = useRef(false);

  const openChallenge = useCallback(async (id: string) => {
    setLoading(true); setError(""); setResults(null); setLastPassed(null); setMilestoneMarked(false);
    const token = localStorage.getItem("access_token");
    try {
      const res = await fetch(`/api/challenges/${encodeURIComponent(id)}`, { headers: { Authorization: `Bearer ${token}` } });
      if (res.status === 401) { localStorage.removeItem("access_token"); router.push("/login?reason=expired"); return; }
      const data = await res.json();
      if (res.ok) { setChallenge(data); setCode(data.starter_code || ""); }
      else setError(data.detail || "Failed to load challenge");
    } catch { setError("Network error"); }
    finally { setLoading(false); }
  }, [router]);

  const openRoadmapChallenge = useCallback(async (id: string) => {
    setLoading(true); setError(""); setResults(null); setLastPassed(null); setMilestoneMarked(false);
    const token = localStorage.getItem("access_token");
    try {
      const res = await fetch(`/api/challenges/${encodeURIComponent(id)}`, { headers: { Authorization: `Bearer ${token}` } });
      if (res.status === 401) { localStorage.removeItem("access_token"); router.push("/login?reason=expired"); return; }
      if (res.ok) {
        const data = await res.json();
        setChallenge(data); setCode(data.starter_code || "");
        return;
      }
      // Roadmap fallback milestones carry slugs, not persisted challenge IDs.
      const skill = searchParams.get("skill") || "";
      const milestone = searchParams.get("milestoneId") || "";
      if (res.status !== 404 || !skill || !milestone) {
        const data = await res.json().catch(() => ({}));
        setError(data.detail || "Could not open this practice challenge");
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
          roadmap_milestone_id: milestone,
        }),
      });
      const data = await genRes.json().catch(() => ({}));
      if (!genRes.ok) { setError(data.detail || "Could not generate a practice challenge"); return; }
      setChallenge(data); setCode(data.starter_code || "");
    } catch { setError("Network error"); }
    finally { setLoading(false); }
  }, [router, searchParams]);

  useEffect(() => {
    const token = localStorage.getItem("access_token");
    if (!token) { router.push("/login"); return; }
    if (initRef.current) return;
    initRef.current = true;
    if (challengeIdParam) void openRoadmapChallenge(challengeIdParam);
  }, [challengeIdParam, openRoadmapChallenge, router]);

  const runCode = useCallback(async (submit: boolean) => {
    if (!challenge) return;
    setRunning(true);
    setError("");
    try {
      const token = localStorage.getItem("access_token");
      const endpoint = submit
        ? `/api/challenges/${challenge.id}/submit`
        : `/api/challenges/${challenge.id}/run`;
      const res = await fetch(endpoint, {
        method: "POST",
        headers: {
          Authorization: `Bearer ${token}`,
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          code,
          roadmap_milestone_id: milestoneId || null,
        }),
      });
      if (res.status === 401) {
        localStorage.removeItem("access_token");
        router.push("/login?reason=expired");
        return;
      }
      const data = await res.json();
      if (res.ok) {
        setResults(data.tests || []);
        setLastPassed(!!data.passed);
        if (submit) {
          const tests: TestResult[] = data.tests || [];
          const score = data.passed
            ? 100
            : Math.round((tests.filter((test) => test.passed).length / (tests.length || 1)) * 100);
          void recordFeatureProgress(token || "", {
            featureKey: "coding-tests",
            score,
            status: data.passed ? "complete" : "in_progress",
          });
        }
        if (submit && data.milestone_marked_done) {
          setMilestoneMarked(true);
        }
      } else {
        // e.g. 503 sandbox unavailable — surface cleanly, never execute here.
        setError(data.detail || "Sandbox error");
      }
    } catch {
      setError("Network error");
    } finally {
      setRunning(false);
    }
  }, [challenge, code, milestoneId, router]);

  const passedCount = results?.filter((t) => t.passed).length || 0;
  const diffLabel = (d: string) => d === "beginner" ? "Easy" : d === "intermediate" ? "Medium" : "Hard";
  const diffTone = (d: string) => d === "beginner" ? "text-emerald-700" : d === "intermediate" ? "text-amber-700" : "text-red-700";

  if (!challenge) {
    return (
      <main className="min-h-screen bg-canvas text-ink">
        <div className="mx-auto w-full max-w-[90rem] p-4 sm:p-6">
          <div className="mb-5">
            <p className="text-xs font-semibold uppercase tracking-wide text-muted">Practice</p>
            <h1 className="text-2xl font-semibold tracking-tight">DSA Studio</h1>
            <p className="text-sm text-muted">Pick a problem and start coding.</p>
          </div>

          {error && <div className="mb-4 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700"><AlertTriangle className="mr-2 inline h-4 w-4" />{error}</div>}

          {loading ? (
            <div className="flex items-center gap-3 p-6 text-muted"><Loader2 className="h-4 w-4 animate-spin" />Opening problem...</div>
          ) : (
            <ProblemsView onOpen={(id) => void openChallenge(id)} />
          )}
        </div>
      </main>
    );
  }

  return (
    <main className="relative min-h-screen overflow-hidden bg-canvas text-ink">
      <div aria-hidden="true" className="pointer-events-none fixed inset-0 -z-10">
        <div className="absolute -top-24 -left-24 h-[24rem] w-[24rem] rounded-full bg-brand-100/60 blur-[100px]" />
        <div className="absolute -bottom-24 -right-24 h-[24rem] w-[24rem] rounded-full bg-indigo-100/60 blur-[100px]" />
      </div>
      <div className="mx-auto w-full max-w-[90rem] p-4 sm:p-6">
        {error && <div className="mb-4 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700"><AlertTriangle className="mr-2 inline h-4 w-4" />{error}</div>}

        <div className={`${cardClass} !p-0 overflow-hidden`}>
          <div className="border-b border-line px-4 py-3 flex items-center justify-between gap-3">
            <div className="flex items-center gap-3 min-w-0">
              <button onClick={() => { setChallenge(null); setResults(null); setError(""); router.replace("/practice"); }} aria-label="Back to problems" className="inline-flex min-h-11 min-w-11 items-center justify-center rounded-md text-slate-600 hover:bg-slate-100 hover:text-ink"><ChevronLeft className="h-4 w-4" /></button>
              <div className="min-w-0"><h2 className="font-medium text-muted truncate">{challenge.title}</h2><div className="text-xs text-muted">{challenge.skill} • <span className={diffTone(challenge.difficulty)}>{diffLabel(challenge.difficulty)}</span></div></div>
            </div>
            <div className="flex items-center gap-2 shrink-0">
              <button onClick={() => runCode(false)} disabled={running} className={runBtn}>{running ? <Loader2 className="h-4 w-4 animate-spin" /> : <Play className="h-4 w-4" />}Run</button>
              <button onClick={() => runCode(true)} disabled={running} className={primaryBtn}>{running ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}Submit</button>
            </div>
          </div>
          <div className="grid grid-cols-1 lg:grid-cols-2 min-h-[32rem]">
            <div className="border-b lg:border-b-0 lg:border-r border-line p-4 overflow-auto space-y-4">
              <pre className="whitespace-pre-wrap font-sans text-sm leading-relaxed text-muted">{challenge.prompt}</pre>
              {challenge.expected_time_complexity && <p className="text-xs text-muted">Target: {challenge.expected_time_complexity}</p>}
              <div><div className="text-xs font-medium text-muted mb-2">Signature</div><pre className="whitespace-pre-wrap rounded-md bg-soft p-3 font-mono text-xs text-muted">{challenge.function_signature}</pre></div>
              {results && <div><div className="text-xs font-medium text-muted mb-2">Results {lastPassed !== null && <span className={lastPassed ? "text-emerald-700" : "text-red-700"}>{passedCount}/{results.length}</span>}</div><div className="space-y-2">{results.map((t, i) => (
                <div key={i} className="rounded-md bg-soft p-3 text-sm"><div className="flex items-center gap-2">{t.timed_out ? <Clock className="h-4 w-4 text-amber-600" /> : t.passed ? <CheckCircle2 className="h-4 w-4 text-emerald-700" /> : <XCircle className="h-4 w-4 text-red-700" />}<span className="text-muted">{t.name || `Case ${i + 1}`}</span><span className="text-xs text-muted ml-auto">{t.timed_out ? "Timed out" : t.passed ? "Accepted" : "Wrong Answer"}</span></div>
                {!t.passed && !t.timed_out && <div className="mt-2 space-y-1 text-xs font-mono">{t.stdout !== undefined && t.stdout !== "" && <div><div className="text-muted">Output</div><pre className="bg-soft p-2 rounded text-muted overflow-auto">{t.stdout.slice(0,500)}</pre></div>}{t.expected && <div><div className="text-muted">Expected</div><pre className="bg-soft p-2 rounded text-muted overflow-auto">{t.expected.slice(0,500)}</pre></div>}</div>}
                {t.stderr && <pre className="mt-2 text-xs font-mono bg-soft p-2 rounded text-red-700 overflow-auto">{t.stderr.slice(0,500)}</pre>}</div>
              ))}</div></div>}
              {milestoneMarked && <div className="rounded-md border border-emerald-500/30 bg-emerald-500/10 px-3 py-2 text-sm text-emerald-700"><CheckCircle2 className="inline h-4 w-4 mr-2" />Passed — roadmap milestone marked complete.</div>}
            </div>
            <div className="p-4 flex flex-col">
              <div className="text-xs font-medium text-muted mb-2">Code <span className="text-muted">({({python:"Python 3",javascript:"JavaScript",java:"Java",cpp:"C++"} as Record<string,string>)[challenge.language] || challenge.language})</span></div>
              <textarea value={code} onChange={(e) => setCode(e.target.value)} spellCheck={false} className={codeEditorClass} aria-label="Code editor" />
            </div>
          </div>
        </div>
      </div>
    </main>
  );
}

export default function PracticePage() {
  return (
    <Suspense
      fallback={
        <main className="relative flex min-h-screen items-center justify-center bg-canvas p-8">
          <div className="flex items-center gap-3 text-muted">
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
