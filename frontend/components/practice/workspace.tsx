"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import {
  CheckCircle2,
  Clock,
  Eye,
  Lightbulb,
  Loader2,
  Play,
  RotateCcw,
  Send,
  XCircle,
} from "lucide-react";
import { CodeEditor } from "@/components/practice/code-editor";

export interface WorkspaceSample {
  name: string;
  stdin: string;
  expected: string;
}

export interface WorkspaceProblem {
  id: string;
  slug: string | null;
  number: number | null;
  title: string;
  prompt: string;
  skill: string;
  difficulty: string;
  starterCode: string;
  starters: Record<string, string>;
  language: string;
  hints: string[];
  companies: string[];
  samples: WorkspaceSample[];
  expectedTimeComplexity: string | null;
  milestoneId?: string | null;
  source?: string;
  runnable?: boolean;
  leetcodeUrl?: string | null;
}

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

const LANGUAGE_LABEL: Record<string, string> = {
  python: "Python 3",
  javascript: "JavaScript",
  java: "Java",
  cpp: "C++",
};

const DIFFICULTY_LABEL: Record<string, string> = {
  beginner: "Easy",
  intermediate: "Medium",
  advanced: "Hard",
};

const DIFFICULTY_CLASS: Record<string, string> = {
  beginner: "bg-[#16A34A]/10 text-[#15803D]",
  intermediate: "bg-[#D97706]/10 text-[#B45309]",
  advanced: "bg-[#DC2626]/10 text-[#B91C1C]",
};

const draftKey = (id: string, language: string) => `dsa:draft:${id}:${language}`;

export function Workspace({
  problem,
  onAuthExpired,
  onSolved,
}: {
  problem: WorkspaceProblem;
  onAuthExpired: () => void;
  onSolved?: () => void;
}) {
  const languages = useMemo(
    () => (Object.keys(problem.starters).length ? Object.keys(problem.starters) : [problem.language]),
    [problem.starters, problem.language],
  );
  const initialLanguage = languages.includes(problem.language) ? problem.language : languages[0];

  const [language, setLanguage] = useState(initialLanguage);
  const [code, setCode] = useState(() => {
    const starter = problem.starters[initialLanguage] ?? problem.starterCode;
    // "use client" components are still server-rendered once: guard the read.
    return typeof window === "undefined"
      ? starter
      : localStorage.getItem(draftKey(problem.id, initialLanguage)) ?? starter;
  });
  const [running, setRunning] = useState<"run" | "submit" | null>(null);
  const [results, setResults] = useState<TestResult[] | null>(null);
  const [lastPassed, setLastPassed] = useState<boolean | null>(null);
  const [error, setError] = useState("");
  const [milestoneMarked, setMilestoneMarked] = useState(false);
  const [solutionLoading, setSolutionLoading] = useState(false);
  const resultsRef = useRef<HTMLDivElement | null>(null);

  // Results render at the bottom of the scrolling description pane; bring them
  // into view so a tap on Run visibly does something on a phone.
  useEffect(() => {
    if (results) resultsRef.current?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [results]);

  // Persist the draft per language so changing language never loses work.
  useEffect(() => {
    localStorage.setItem(draftKey(problem.id, language), code);
  }, [code, language, problem.id]);

  const switchLanguage = (next: string) => {
    if (next === language) return;
    setLanguage(next);
    setCode(localStorage.getItem(draftKey(problem.id, next)) ?? problem.starters[next] ?? problem.starterCode);
    setResults(null);
    setLastPassed(null);
  };

  const resetToStarter = () => {
    setCode(problem.starters[language] ?? problem.starterCode);
    setResults(null);
    setLastPassed(null);
  };

  const execute = async (mode: "run" | "submit") => {
    setRunning(mode);
    setError("");
    try {
      const token = localStorage.getItem("access_token");
      const res = await fetch(`/api/challenges/${encodeURIComponent(problem.id)}/${mode}`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
        body: JSON.stringify({
          code,
          language,
          roadmap_milestone_id: problem.milestoneId || null,
        }),
      });
      if (res.status === 401) {
        onAuthExpired();
        return;
      }
      if (res.status === 429) {
        setError("Too many runs. Wait a minute and try again.");
        return;
      }
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        setError(data.detail || "Sandbox error");
        return;
      }
      setResults(data.tests || []);
      setLastPassed(!!data.passed);
      if (mode === "submit" && data.milestone_marked_done) setMilestoneMarked(true);
      if (mode === "submit" && data.passed) onSolved?.();
    } catch {
      setError("Network error. Your code was not sent.");
    } finally {
      setRunning(null);
    }
  };

  const revealSolution = async () => {
    if (!problem.slug) return;
    if (!window.confirm("Show the reference solution? Try the hints first.")) return;
    setSolutionLoading(true);
    setError("");
    try {
      const token = localStorage.getItem("access_token");
      const res = await fetch(
        `/api/dsa/problems/${encodeURIComponent(problem.slug)}/solution?language=${language}`,
        { headers: { Authorization: `Bearer ${token}` } },
      );
      const data = await res.json().catch(() => ({}));
      if (res.status === 401) {
        onAuthExpired();
        return;
      }
      if (!res.ok) {
        setError(data.detail || "No reference solution for this language yet.");
        return;
      }
      setCode(data.code);
    } catch {
      setError("Network error. Could not load the solution.");
    } finally {
      setSolutionLoading(false);
    }
  };

  const passedCount = results?.filter((test) => test.passed).length || 0;

  if (problem.runnable === false) {
    return (
      <div className="overflow-hidden rounded-2xl border border-[#E2E8F0] bg-white shadow-sm">
        <section className="p-4 sm:p-6">
          <div className="flex flex-wrap items-center gap-2">
            {problem.number !== null && <span className="text-sm font-medium text-[#94A3B8]">#{problem.number}</span>}
            <h1 className="min-w-0 text-lg font-semibold text-[#0F172A]">{problem.title}</h1>
            <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${DIFFICULTY_CLASS[problem.difficulty] || "bg-[#F1F5F9] text-[#475569]"}`}>
              {DIFFICULTY_LABEL[problem.difficulty] || problem.difficulty}
            </span>
            <span className="rounded-full bg-[#F1F5F9] px-2 py-0.5 text-xs text-[#475569]">{problem.skill}</span>
          </div>
          <p className="mt-4 text-sm leading-relaxed text-[#334155]">
            This is a LeetCode catalog problem. View the full statement and solve it on LeetCode.
          </p>
          {problem.leetcodeUrl && (
            <a
              href={problem.leetcodeUrl}
              target="_blank"
              rel="noreferrer"
              className="mt-5 inline-flex items-center rounded-lg bg-[#2563EB] px-4 py-2 text-sm font-medium text-white hover:bg-[#1D4ED8]"
            >
              Open on LeetCode
            </a>
          )}
        </section>
      </div>
    );
  }

  return (
    <div className="overflow-hidden rounded-2xl border border-[#E2E8F0] bg-white shadow-sm lg:grid lg:h-[calc(100dvh-10.5rem)] lg:grid-cols-2">
      {/* Description: scrolls on top on phones, its own column on desktop. */}
      <section
        aria-label="Problem description"
        className="max-h-[45dvh] overflow-y-auto border-b border-[#E2E8F0] p-4 sm:p-5 lg:max-h-none lg:border-b-0 lg:border-r"
      >
        <div className="flex flex-wrap items-center gap-2">
          {problem.number !== null && (
            <span className="text-sm font-medium text-[#94A3B8]">#{problem.number}</span>
          )}
          <h1 className="min-w-0 text-lg font-semibold text-[#0F172A]">{problem.title}</h1>
          <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${DIFFICULTY_CLASS[problem.difficulty] || "bg-[#F1F5F9] text-[#475569]"}`}>
            {DIFFICULTY_LABEL[problem.difficulty] || problem.difficulty}
          </span>
          <span className="rounded-full bg-[#F1F5F9] px-2 py-0.5 text-xs text-[#475569]">{problem.skill}</span>
        </div>

        <pre className="mt-4 whitespace-pre-wrap font-sans text-sm leading-relaxed text-[#334155]">{problem.prompt}</pre>

        {problem.expectedTimeComplexity && (
          <p className="mt-3 text-xs text-[#64748B]">Target: {problem.expectedTimeComplexity}</p>
        )}

        {problem.samples.length > 0 && (
          <div className="mt-5">
            <h2 className="text-xs font-semibold uppercase tracking-wide text-[#64748B]">Examples</h2>
            <div className="mt-2 space-y-2">
              {problem.samples.map((sample) => (
                <div key={sample.name} className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3">
                  <div className="text-xs font-medium text-[#475569]">{sample.name}</div>
                  <div className="mt-1 grid gap-2 text-xs sm:grid-cols-2">
                    <div>
                      <div className="text-[#94A3B8]">Input</div>
                      <pre className="mt-1 whitespace-pre-wrap font-mono text-[#0F172A]">{sample.stdin || "(empty)"}</pre>
                    </div>
                    <div>
                      <div className="text-[#94A3B8]">Output</div>
                      <pre className="mt-1 whitespace-pre-wrap font-mono text-[#0F172A]">{sample.expected}</pre>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {problem.hints.length > 0 && (
          <div className="mt-5">
            <h2 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-[#64748B]">
              <Lightbulb className="h-3.5 w-3.5" /> Hints
            </h2>
            <div className="mt-2 space-y-1.5">
              {problem.hints.map((hint, index) => (
                <details key={index} className="rounded-lg border border-[#E2E8F0] px-3 py-2">
                  <summary className="cursor-pointer text-sm text-[#334155]">Hint {index + 1}</summary>
                  <p className="mt-1 text-sm text-[#334155]">{hint}</p>
                </details>
              ))}
            </div>
          </div>
        )}

        {problem.companies.length > 0 && (
          <div className="mt-5">
            <h2 className="text-xs font-semibold uppercase tracking-wide text-[#64748B]">Asked at</h2>
            <div className="mt-2 flex flex-wrap gap-1.5">
              {problem.companies.map((company) => (
                <span key={company} className="rounded-full border border-[#E2E8F0] px-2 py-0.5 text-xs text-[#475569]">
                  {company}
                </span>
              ))}
            </div>
          </div>
        )}

        {error && (
          <div role="alert" className="mt-4 rounded-lg border border-[#FECACA] bg-[#FEF2F2] px-3 py-2 text-sm text-[#B91C1C]">
            {error}
          </div>
        )}

        {milestoneMarked && (
          <div className="mt-4 rounded-lg border border-[#16A34A]/30 bg-[#16A34A]/10 px-3 py-2 text-sm text-[#15803D]">
            <CheckCircle2 className="mr-2 inline h-4 w-4" />Passed — roadmap milestone marked complete.
          </div>
        )}

        {results && (
          <div ref={resultsRef} className="mt-5">
            <h2 className="text-xs font-semibold uppercase tracking-wide text-[#64748B]">
              Results{" "}
              {lastPassed !== null && (
                <span className={lastPassed ? "text-[#15803D]" : "text-[#B91C1C]"}>
                  {passedCount}/{results.length}
                </span>
              )}
            </h2>
            <div className="mt-2 space-y-2">
              {results.map((test, index) => (
                <div key={index} className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3 text-sm">
                  <div className="flex items-center gap-2">
                    {test.timed_out ? (
                      <Clock className="h-4 w-4 text-[#B45309]" />
                    ) : test.passed ? (
                      <CheckCircle2 className="h-4 w-4 text-[#15803D]" />
                    ) : (
                      <XCircle className="h-4 w-4 text-[#B91C1C]" />
                    )}
                    <span className="text-[#334155]">{test.name || `Case ${index + 1}`}</span>
                    <span className="ml-auto text-xs text-[#64748B]">
                      {test.timed_out ? "Timed out" : test.passed ? "Accepted" : test.expected ? "Wrong answer" : "Not passed"}
                    </span>
                  </div>
                  {!test.passed && !test.timed_out && test.stdout !== undefined && test.stdout !== "" && (
                    <div className="mt-2 text-xs">
                      <div className="text-[#94A3B8]">Your output</div>
                      <pre className="mt-1 overflow-auto rounded bg-white p-2 font-mono text-[#0F172A]">{test.stdout.slice(0, 500)}</pre>
                    </div>
                  )}
                  {test.expected && !test.passed && (
                    <div className="mt-2 text-xs">
                      <div className="text-[#94A3B8]">Expected</div>
                      <pre className="mt-1 overflow-auto rounded bg-white p-2 font-mono text-[#0F172A]">{test.expected.slice(0, 500)}</pre>
                    </div>
                  )}
                  {test.stderr && (
                    <pre className="mt-2 overflow-auto rounded bg-white p-2 text-xs font-mono text-[#B91C1C]">{test.stderr.slice(0, 500)}</pre>
                  )}
                </div>
              ))}
            </div>
          </div>
        )}
      </section>

      {/* Editor column. */}
      <section aria-label="Code editor" className="flex min-w-0 flex-col">
        <div className="flex flex-wrap items-center gap-2 border-b border-[#E2E8F0] px-3 py-2">
          <label className="flex items-center gap-2 text-xs text-[#64748B]">
            Language
            {languages.length > 1 ? (
              <select
                value={language}
                onChange={(event) => switchLanguage(event.target.value)}
                className="min-h-9 rounded-md border border-[#E2E8F0] bg-white px-2 text-sm text-[#0F172A] focus:outline-none focus:ring-2 focus:ring-[#2563EB]/20"
              >
                {languages.map((name) => (
                  <option key={name} value={name}>{LANGUAGE_LABEL[name] || name}</option>
                ))}
              </select>
            ) : (
              <span className="text-sm font-medium text-[#0F172A]">{LANGUAGE_LABEL[language] || language}</span>
            )}
          </label>
          <button
            type="button"
            onClick={resetToStarter}
            className="ml-auto inline-flex min-h-9 items-center gap-1.5 rounded-md px-2 text-xs text-[#64748B] hover:bg-[#F1F5F9] hover:text-[#0F172A] focus:outline-none focus:ring-2 focus:ring-[#2563EB]/30"
          >
            <RotateCcw className="h-3.5 w-3.5" /> Reset
          </button>
          {problem.slug && (
            <button
              type="button"
              onClick={revealSolution}
              disabled={solutionLoading}
              className="inline-flex min-h-9 items-center gap-1.5 rounded-md px-2 text-xs text-[#64748B] hover:bg-[#F1F5F9] hover:text-[#0F172A] focus:outline-none focus:ring-2 focus:ring-[#2563EB]/30 disabled:opacity-50"
            >
              {solutionLoading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Eye className="h-3.5 w-3.5" />}
              Solution
            </button>
          )}
        </div>

        <div className="h-[46dvh] min-h-[18rem] lg:h-auto lg:min-h-0 lg:flex-1">
          <CodeEditor language={language} value={code} onChange={setCode} />
        </div>

        {/* Sits above the dashboard's fixed mobile tab bar (4rem tall). */}
        <div className="fixed inset-x-0 bottom-16 z-30 flex gap-2 border-t border-[#E2E8F0] bg-white p-3 lg:bottom-auto lg:static lg:z-auto">
          <button
            type="button"
            onClick={() => void execute("run")}
            disabled={running !== null}
            className="inline-flex min-h-11 flex-1 items-center justify-center gap-2 rounded-lg border border-[#E2E8F0] bg-white px-4 text-sm font-medium text-[#334155] hover:bg-[#F8FAFC] focus:outline-none focus:ring-2 focus:ring-[#2563EB]/30 disabled:opacity-50 lg:flex-none"
          >
            {running === "run" ? <Loader2 className="h-4 w-4 animate-spin" /> : <Play className="h-4 w-4" />}
            Run
          </button>
          <button
            type="button"
            onClick={() => void execute("submit")}
            disabled={running !== null}
            className="inline-flex min-h-11 flex-1 items-center justify-center gap-2 rounded-lg bg-[#2563EB] px-4 text-sm font-medium text-white hover:bg-[#1D4ED8] focus:outline-none focus:ring-2 focus:ring-[#2563EB]/40 disabled:opacity-50 lg:flex-none"
          >
            {running === "submit" ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
            Submit
          </button>
          <span className="hidden items-center px-1 text-xs text-[#94A3B8] lg:flex">
            {results ? `${passedCount}/${results.length} passed` : "Run tests, then submit"}
          </span>
        </div>
      </section>
    </div>
  );
}
