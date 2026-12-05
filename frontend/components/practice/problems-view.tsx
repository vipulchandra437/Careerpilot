"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  Bookmark,
  CheckCircle2,
  Circle,
  CircleDot,
  Loader2,
  Search,
} from "lucide-react";

interface Problem {
  id: string;
  slug: string | null;
  number: number | null;
  title: string;
  topics: string[];
  difficulty: string;
  status: "solved" | "attempted" | "unsolved";
  bookmarked: boolean;
}

const DIFFICULTY_LABEL: Record<string, string> = {
  beginner: "Easy",
  intermediate: "Medium",
  advanced: "Hard",
};

const DIFFICULTY_CLASS: Record<string, string> = {
  beginner: "text-[#16A34A]",
  intermediate: "text-[#D97706]",
  advanced: "text-[#DC2626]",
};

function StatusIcon({ status }: { status: Problem["status"] }) {
  if (status === "solved") return <CheckCircle2 className="h-4 w-4 text-[#16A34A]" aria-label="Solved" />;
  if (status === "attempted") return <CircleDot className="h-4 w-4 text-[#D97706]" aria-label="Attempted" />;
  return <Circle className="h-4 w-4 text-[#CBD5E1]" aria-label="Not started" />;
}

export function ProblemsView({ onOpen }: { onOpen: (slug: string) => void }) {
  const [problems, setProblems] = useState<Problem[]>([]);
  const [topics, setTopics] = useState<string[]>([]);
  const [search, setSearch] = useState("");
  const [appliedSearch, setAppliedSearch] = useState("");
  const [difficulty, setDifficulty] = useState("all");
  const [topic, setTopic] = useState("all");
  const [status, setStatus] = useState("all");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const abortRef = useRef<AbortController | null>(null);

  const load = useCallback(async () => {
    const token = localStorage.getItem("access_token");
    if (!token) return;
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    setLoading(true);
    setError("");
    const qs = new URLSearchParams();
    if (appliedSearch.trim()) qs.set("q", appliedSearch.trim());
    if (difficulty !== "all") qs.set("difficulty", difficulty);
    if (topic !== "all") qs.set("topic", topic);
    if (status !== "all") qs.set("status", status);
    try {
      const [problemsRes, topicsRes] = await Promise.all([
        fetch(`/api/dsa/problems${qs.toString() ? `?${qs}` : ""}`, {
          headers: { Authorization: `Bearer ${token}` },
          signal: controller.signal,
        }),
        fetch("/api/dsa/topics", { headers: { Authorization: `Bearer ${token}` }, signal: controller.signal }),
      ]);
      if (problemsRes.status === 401) {
        localStorage.removeItem("access_token");
        window.location.href = "/login?reason=expired";
        return;
      }
      if (!problemsRes.ok) throw new Error("Could not load problems");
      const data = await problemsRes.json();
      setProblems(data.problems || []);
      if (topicsRes.ok) setTopics((await topicsRes.json()).topics || []);
    } catch (err) {
      if ((err as Error).name === "AbortError") return;
      setError("Could not load problems. Please refresh the page.");
    } finally {
      if (!controller.signal.aborted) setLoading(false);
    }
  }, [appliedSearch, difficulty, topic, status]);

  useEffect(() => {
    void load();
    return () => abortRef.current?.abort();
  }, [load]);

  const toggleBookmark = async (problem: Problem) => {
    const token = localStorage.getItem("access_token");
    if (!token) return;
    // Optimistic toggle: the star reacts immediately, then syncs with the server.
    setProblems((current) =>
      current.map((item) => (item.id === problem.id ? { ...item, bookmarked: !item.bookmarked } : item)),
    );
    try {
      const res = await fetch(`/api/dsa/problems/${problem.slug || problem.id}/bookmark`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!res.ok) throw new Error("bookmark failed");
      const data = await res.json();
      setProblems((current) =>
        current.map((item) => (item.id === problem.id ? { ...item, bookmarked: data.bookmarked } : item)),
      );
    } catch {
      setProblems((current) =>
        current.map((item) => (item.id === problem.id ? { ...item, bookmarked: problem.bookmarked } : item)),
      );
    }
  };

  return (
    <section className="rounded-2xl border border-[#E2E8F0] bg-white shadow-sm">
      <div className="flex flex-wrap items-center gap-2 border-b border-[#E2E8F0] p-4">
        <div className="flex rounded-lg bg-[#F1F5F9] p-0.5" role="group" aria-label="Difficulty filter">
          {([["all", "All"], ["beginner", "Easy"], ["intermediate", "Medium"], ["advanced", "Hard"]] as const).map(
            ([key, label]) => (
              <button
                key={key}
                type="button"
                onClick={() => setDifficulty(key)}
                aria-pressed={difficulty === key}
                className={`rounded-md px-3 py-1.5 text-xs font-medium ${
                  difficulty === key ? "bg-white text-[#0F172A] shadow-sm" : "text-[#64748B] hover:text-[#0F172A]"
                } ${key !== "all" ? DIFFICULTY_CLASS[key] : ""}`}
              >
                {label}
              </button>
            ),
          )}
        </div>
        <select
          aria-label="Filter by topic"
          value={topic}
          onChange={(event) => setTopic(event.target.value)}
          className="rounded-lg border border-[#E2E8F0] bg-white px-3 py-1.5 text-sm text-[#334155] focus:outline-none focus:ring-2 focus:ring-[#2563EB]/20"
        >
          <option value="all">All Topics</option>
          {topics.map((name) => (
            <option key={name} value={name}>{name}</option>
          ))}
        </select>
        <select
          aria-label="Filter by status"
          value={status}
          onChange={(event) => setStatus(event.target.value)}
          className="rounded-lg border border-[#E2E8F0] bg-white px-3 py-1.5 text-sm text-[#334155] focus:outline-none focus:ring-2 focus:ring-[#2563EB]/20"
        >
          <option value="all">All Status</option>
          <option value="solved">Solved</option>
          <option value="attempted">Attempted</option>
          <option value="unsolved">Unsolved</option>
        </select>
        <form
          className="ml-auto flex gap-2 sm:min-w-[16rem]"
          onSubmit={(event) => {
            event.preventDefault();
            setAppliedSearch(search);
          }}
        >
          <label className="relative w-full">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#94A3B8]" />
            <input
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Search problems..."
              className="w-full rounded-lg border border-[#E2E8F0] bg-white py-1.5 pl-9 pr-3 text-sm text-[#0F172A] placeholder:text-[#94A3B8] focus:outline-none focus:ring-2 focus:ring-[#2563EB]/20"
            />
          </label>
          <button
            type="submit"
            className="rounded-lg bg-[#2563EB] px-3 py-1.5 text-sm font-medium text-white hover:bg-[#1D4ED8] focus:outline-none focus:ring-2 focus:ring-[#2563EB]/40"
          >
            Search
          </button>
        </form>
      </div>

      <div className="grid grid-cols-[2.5rem_minmax(0,1fr)_4.5rem_2.5rem] gap-2 border-b border-[#E2E8F0] px-4 py-3 text-xs font-medium text-[#64748B] sm:grid-cols-[2.5rem_3.5rem_minmax(0,1fr)_10rem_6rem_2.5rem]">
        <span>Status</span>
        <span className="hidden sm:block">#</span>
        <span>Title</span>
        <span className="hidden sm:block">Topics</span>
        <span className="hidden text-right sm:block">Difficulty</span>
        <span className="text-right">Save</span>
      </div>

      {error ? (
        <p className="p-6 text-sm text-[#DC2626]">{error}</p>
      ) : loading ? (
        <div className="flex items-center gap-3 p-6 text-[#64748B]">
          <Loader2 className="h-4 w-4 animate-spin" /> Loading problems...
        </div>
      ) : problems.length === 0 ? (
        <p className="p-8 text-center text-sm text-[#64748B]">No problems match these filters.</p>
      ) : (
        problems.map((problem, index) => (
          <div
            key={problem.id}
            role="button"
            tabIndex={0}
            onClick={() => onOpen(problem.slug || problem.id)}
            onKeyDown={(event) => {
              if (event.key === "Enter" || event.key === " ") {
                event.preventDefault();
                onOpen(problem.slug || problem.id);
              }
            }}
            className={`grid cursor-pointer grid-cols-[2.5rem_minmax(0,1fr)_4.5rem_2.5rem] items-center gap-2 border-b border-[#E2E8F0] px-4 py-3 text-left last:border-b-0 hover:bg-[#F8FAFC] focus:outline-none focus:ring-2 focus:ring-inset focus:ring-[#2563EB]/30 sm:grid-cols-[2.5rem_3.5rem_minmax(0,1fr)_10rem_6rem_2.5rem] ${
              index % 2 === 1 ? "bg-[#F8FAFC]/60" : "bg-white"
            }`}
            aria-label={`Open ${problem.title}`}
          >
            <span className="flex items-center"><StatusIcon status={problem.status} /></span>
            <span className="hidden text-sm text-[#94A3B8] sm:block">{problem.number ?? ""}</span>
            <span className="min-w-0 truncate text-sm font-medium text-[#0F172A]">{problem.title}</span>
            <span className="hidden truncate text-xs text-[#64748B] sm:block">{problem.topics.join(", ")}</span>
            <span className={`hidden text-right text-xs font-medium sm:block ${DIFFICULTY_CLASS[problem.difficulty] || "text-[#64748B]"}`}>
              {DIFFICULTY_LABEL[problem.difficulty] || problem.difficulty}
            </span>
            <button
              type="button"
              onClick={(event) => {
                event.stopPropagation();
                void toggleBookmark(problem);
              }}
              aria-label={problem.bookmarked ? `Remove bookmark from ${problem.title}` : `Bookmark ${problem.title}`}
              aria-pressed={problem.bookmarked}
              className="flex min-h-9 items-center justify-end rounded-md text-[#94A3B8] hover:text-[#2563EB] focus:outline-none focus:ring-2 focus:ring-[#2563EB]/30"
            >
              {problem.bookmarked ? (
                <Bookmark className="h-[18px] w-[18px] fill-[#2563EB] text-[#2563EB]" />
              ) : (
                <Bookmark className="h-[18px] w-[18px]" />
              )}
            </button>
          </div>
        ))
      )}
    </section>
  );
}
