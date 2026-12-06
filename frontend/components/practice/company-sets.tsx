"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { Bookmark, Loader2 } from "lucide-react";

interface Problem {
  id: string;
  slug: string | null;
  title: string;
  difficulty: string;
  companies: string[];
}

export function CompanySets() {
  const [problems, setProblems] = useState<Problem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    const token = localStorage.getItem("access_token");
    if (!token) {
      window.location.href = "/login";
      return;
    }
    let cancelled = false;
    (async () => {
      try {
        const res = await fetch("/api/dsa/problems", {
          headers: { Authorization: `Bearer ${token}` },
        });
        if (res.status === 401) {
          localStorage.removeItem("access_token");
          window.location.href = "/login?reason=expired";
          return;
        }
        if (!res.ok) throw new Error("failed");
        const data = await res.json();
        if (!cancelled) setProblems(data.problems || []);
      } catch {
        if (!cancelled) setError("Could not load company sets. Please refresh the page.");
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  const groups = useMemo(() => {
    const byCompany: Record<string, Problem[]> = {};
    for (const problem of problems) {
      for (const company of problem.companies || []) {
        (byCompany[company] ||= []).push(problem);
      }
    }
    return Object.entries(byCompany).sort(([a], [b]) => a.localeCompare(b));
  }, [problems]);

  return (
    <main className="p-4 sm:p-6 lg:p-8">
      <h1 className="mb-6 text-xl font-semibold text-[#0F172A]">Company Sets</h1>

      {error ? (
        <p className="text-sm text-[#DC2626]">{error}</p>
      ) : loading ? (
        <div className="flex items-center gap-3 text-[#64748B]">
          <Loader2 className="h-4 w-4 animate-spin" /> Loading company sets...
        </div>
      ) : groups.length === 0 ? (
        <p className="text-sm text-[#64748B]">No companies are tagged on the problem bank yet.</p>
      ) : (
        <div className="grid grid-cols-1 gap-6 md:grid-cols-2 lg:grid-cols-3">
          {groups.map(([company, companyProblems]) => (
            <section
              key={company}
              className="rounded-2xl border border-[#E2E8F0] bg-white p-4"
            >
              <div className="mb-3 flex items-center gap-2">
                <Bookmark className="h-4 w-4 text-[#2563EB]" aria-hidden="true" />
                <span className="text-sm font-medium text-[#0F172A]">{company}</span>
                <span className="ml-auto text-xs text-[#64748B]">
                  {companyProblems.length} problem{companyProblems.length === 1 ? "" : "s"}
                </span>
              </div>
              <ul className="space-y-1">
                {companyProblems.map((problem) => (
                  <li key={problem.id}>
                    <Link
                      href={`/practice?problem=${encodeURIComponent(problem.slug || problem.id)}`}
                      className="block truncate rounded-md px-2 py-1 text-sm text-[#334155] hover:bg-[#F8FAFC] hover:text-[#2563EB]"
                    >
                      {problem.title}
                    </Link>
                  </li>
                ))}
              </ul>
            </section>
          ))}
        </div>
      )}
    </main>
  );
}
