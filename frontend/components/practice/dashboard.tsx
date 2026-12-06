"use client";

import Link from "next/link";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

const DIFFICULTIES = [
  { key: "beginner", label: "Easy", color: "#16A34A" },
  { key: "intermediate", label: "Medium", color: "#D97706" },
  { key: "advanced", label: "Hard", color: "#DC2626" },
] as const;

const DIFFICULTY_LABEL: Record<string, string> = {
  beginner: "Easy",
  intermediate: "Medium",
  advanced: "Hard",
};

interface DailyChallenge {
  id: string;
  slug: string | null;
  number: number | null;
  title: string;
  difficulty: string;
}

function level(count: number): string {
  if (count <= 0) return "#E2E8F0";
  if (count === 1) return "#BFDBFE";
  if (count <= 3) return "#60A5FA";
  return "#2563EB";
}

export function Dashboard({
  problemCount,
  dailyStreak,
  contributionStreak,
  solveRate,
  difficultyStats,
  heatmap,
  progress,
  dailyChallenge,
}: {
  problemCount: number;
  dailyStreak: number;
  contributionStreak: number;
  solveRate: number;
  difficultyStats: Record<string, number>;
  heatmap: { date: string; count: number }[];
  progress: { date: string; solved: number }[];
  dailyChallenge: DailyChallenge | null;
}) {
  const attempts = DIFFICULTIES.reduce((sum, d) => sum + (difficultyStats[d.key] ?? 0), 0);
  const streak = contributionStreak || dailyStreak;
  const stats = [
    { label: "Problems", value: problemCount, bg: "bg-[#2563EB]/10 text-[#1D4ED8]" },
    { label: "Attempts", value: attempts, bg: "bg-[#D97706]/10 text-[#B45309]" },
    { label: "Solve rate", value: `${Math.round(solveRate * 100)}%`, bg: "bg-[#16A34A]/10 text-[#15803D]" },
    { label: "Contribution streak", value: `${streak} day${streak === 1 ? "" : "s"}`, bg: "bg-[#64748B]/10 text-[#475569]" },
  ];
  const difficultyData = DIFFICULTIES.map((d) => ({
    name: d.label,
    count: difficultyStats[d.key] ?? 0,
    color: d.color,
  }));

  const cells = heatmap.length ? heatmap : [];
  const weeks: { date: string; count: number }[][] = [];
  for (let i = 0; i < cells.length; i += 7) weeks.push(cells.slice(i, i + 7));

  const totalSolved = progress.length ? progress[progress.length - 1].solved : 0;

  return (
    <main className="p-4 sm:p-6 lg:p-8">
      <div className="mb-8 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {stats.map((s) => (
          <div
            key={s.label}
            className={`flex flex-col items-center gap-2 rounded-2xl border border-[#E2E8F0] bg-white p-4 ${s.bg}`}
          >
            <div className="text-2xl font-medium">{s.value}</div>
            <div className="text-xs font-medium uppercase tracking-wide text-[#64748B]">{s.label}</div>
          </div>
        ))}
      </div>

      {dailyChallenge && (
        <section className="mb-8 rounded-2xl border border-[#E2E8F0] bg-white p-6">
          <div className="mb-3 text-sm text-[#64748B]">Daily Challenge</div>
          <Link
            href={`/practice?problem=${encodeURIComponent(dailyChallenge.slug || dailyChallenge.id)}`}
            className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-gradient-to-r from-[#F8FAFC] to-[#E2E8F0] p-4 text-[#0F172A] hover:from-[#EFF6FF] hover:to-[#DBEAFE]"
          >
            <span className="font-medium">
              {dailyChallenge.number !== null ? `#${dailyChallenge.number} ` : ""}
              {dailyChallenge.title}
            </span>
            <span className="text-xs font-medium text-[#64748B]">
              {DIFFICULTY_LABEL[dailyChallenge.difficulty] || dailyChallenge.difficulty}
            </span>
          </Link>
        </section>
      )}

      <section className="mb-8 rounded-2xl border border-[#E2E8F0] bg-white p-6">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-medium text-[#0F172A]">Contribution activity</h2>
            <p className="text-xs text-[#64748B]">Last 18 weeks of practice</p>
          </div>
          <div className="flex items-center gap-1 text-[10px] text-[#64748B]">
            <span>Less</span>
            {[0, 1, 2, 4].map((n) => (
              <span key={n} className="h-3 w-3 rounded-[3px]" style={{ background: level(n) }} />
            ))}
            <span>More</span>
          </div>
        </div>
        {cells.length === 0 ? (
          <p className="py-6 text-center text-sm text-[#64748B]">No activity yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <div className="flex gap-1" aria-label="Contribution activity graph">
              {weeks.map((week, wi) => (
                <div key={wi} className="flex flex-col gap-1">
                  {week.map((day) => (
                    <div
                      key={day.date}
                      className="h-3 w-3 rounded-[3px]"
                      style={{ background: level(day.count) }}
                      title={`${day.date}: ${day.count} attempt${day.count === 1 ? "" : "s"}`}
                    />
                  ))}
                </div>
              ))}
            </div>
          </div>
        )}
      </section>

      <div className="mb-8 grid gap-8 lg:grid-cols-2">
        <section className="rounded-2xl border border-[#E2E8F0] bg-white p-4">
          <h2 className="mb-3 text-sm font-medium text-[#0F172A]">Progress (last 30 days)</h2>
          {totalSolved === 0 ? (
            <p className="py-6 text-center text-sm text-[#64748B]">
              No solved problems yet. Submit a passing solution to see progress.
            </p>
          ) : (
            <ResponsiveContainer width="100%" height={220}>
              <LineChart data={progress}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="date" tickFormatter={(v: string) => v.slice(5)} tick={{ fontSize: 11 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Line type="monotone" dataKey="solved" stroke="#2563EB" strokeWidth={2} dot={false} name="Solved" />
              </LineChart>
            </ResponsiveContainer>
          )}
        </section>

        <section className="rounded-2xl border border-[#E2E8F0] bg-white p-4">
          <h2 className="mb-3 text-sm font-medium text-[#0F172A]">Attempts by difficulty</h2>
          {attempts === 0 ? (
            <p className="py-6 text-center text-sm text-[#64748B]">
              No attempts yet. Run or submit a problem to see this fill in.
            </p>
          ) : (
            <ResponsiveContainer width="100%" height={220}>
              <BarChart data={difficultyData}>
                <XAxis dataKey="name" />
                <YAxis allowDecimals={false} />
                <Tooltip />
                <Bar dataKey="count" radius={[4, 4, 0, 0]}>
                  {difficultyData.map((d) => (
                    <Cell key={d.name} fill={d.color} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          )}
        </section>
      </div>
    </main>
  );
}
