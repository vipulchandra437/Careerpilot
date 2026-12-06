"use client";

import Link from "next/link";
import { BarChart, Bar, Cell, XAxis, YAxis, Tooltip, ResponsiveContainer } from "recharts";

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

export function Dashboard({
  problemCount,
  dailyStreak,
  solveRate,
  difficultyStats,
  heatmap,
  dailyChallenge,
}: {
  problemCount: number;
  dailyStreak: number;
  solveRate: number;
  difficultyStats: Record<string, number>;
  heatmap: { date: string; count: number }[];
  dailyChallenge: DailyChallenge | null;
}) {
  const attempts = DIFFICULTIES.reduce((sum, d) => sum + (difficultyStats[d.key] ?? 0), 0);
  const stats = [
    { label: "Problems", value: problemCount, bg: "bg-[#2563EB]/10 text-[#1D4ED8]" },
    { label: "Attempts", value: attempts, bg: "bg-[#D97706]/10 text-[#B45309]" },
    { label: "Solve rate", value: `${Math.round(solveRate * 100)}%`, bg: "bg-[#16A34A]/10 text-[#15803D]" },
    { label: "Streak", value: dailyStreak, bg: "bg-[#64748B]/10 text-[#475569]" },
  ];
  const difficultyData = DIFFICULTIES.map((d) => ({
    name: d.label,
    count: difficultyStats[d.key] ?? 0,
    color: d.color,
  }));
  const maxDay = Math.max(1, ...heatmap.map((day) => day.count));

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

      <section className="mb-8 rounded-2xl border border-[#E2E8F0] bg-white p-4">
        <h2 className="mb-3 text-sm font-medium text-[#0F172A]">Attempts by difficulty</h2>
        {attempts === 0 ? (
          <p className="py-6 text-center text-sm text-[#64748B]">
            No attempts yet. Run or submit a problem to see this fill in.
          </p>
        ) : (
          <ResponsiveContainer width="100%" height={200}>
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

      <section className="rounded-2xl border border-[#E2E8F0] bg-white p-6">
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-sm font-medium text-[#0F172A]">Activity</h2>
          <span className="text-xs text-[#64748B]">Last 7 days</span>
        </div>
        <div className="flex items-end gap-2">
          {heatmap.map((day) => (
            <div key={day.date} className="flex flex-1 flex-col items-center gap-1">
              <div
                className="w-full rounded-t bg-[#2563EB]"
                style={{ height: `${8 + (day.count / maxDay) * 56}px`, opacity: day.count ? 1 : 0.15 }}
                title={`${day.date}: ${day.count} attempt${day.count === 1 ? "" : "s"}`}
              />
              <span className="text-[10px] text-[#94A3B8]">{day.date.slice(5)}</span>
            </div>
          ))}
        </div>
      </section>
    </main>
  );
}
