"use client";

import { useState, useEffect } from "react";
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, Legend } from "recharts";
import { PieChart, Pie, Cell as PieCell } from "recharts";
import { Clock } from "lucide-react";

const DASHBOARD_STATS = [
  { label: "Solved", value: 0, bg: "bg-[#16A34A]/10 text-[#15803D]" },
  { label: "Attempted", value: 0, bg: "bg-[#D97706]/10 text-[#B45309]" },
  { label: "Streak", value: 0, bg: "bg-[#2563EB]/10 text-[#1D4ED8]" },
  { label: "Daily", value: 0, bg: "bg-[#64748B]/10 text-[#475569]" },
];

export function Dashboard({ problemCount, dailyStreak, solveRate, difficultyStats }: {
  problemCount: number;
  dailyStreak: number;
  solveRate: number;
  difficultyStats: Record<string, number>;
}) {
  const [animating, setAnimating] = useState(true);

  useEffect(() => {
    const t = setTimeout(() => setAnimating(false), 1200);
    return () => clearTimeout(t);
  }, [animating]);

  const stats = DASHBOARD_STATS.map((s, i) => ({
    ...s,
    value: [problemCount, dailyStreak, Math.round(solveRate * 10), Object.values(difficultyStats).reduce((a, v) => a + v, 0)][i] || 0,
  }));

  const difficultyLabels = ["Easy", "Medium", "Hard"] as const;
  const difficultyData = difficultyLabels.map((d, i) => ({
    name: d,
    count: difficultyStats[d] ?? 0,
    color: i === 0 ? "#16A34A" : i === 1 ? "#D97706" : "#DC2626",
  }));

  // Build heatmap cells: 24 hours × 4 time slots (15 min each)
  const heatmapCells = [];
  for (let h = 0; h < 24; h++) {
    for (let m = 0; m < 60; m += 15) {
      heatmapCells.push({
        key: `${h}:${m}`,
        x: h,
        y: m / 30,
        fill: Math.random() > 0.7 ? "#2563EB" : "#E2E8F0",
      });
    }
  }

  return (
    <main className="p-4 sm:p-6 lg:p-8">
      {/* 4 stat cards row */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-8">
        {stats.map((s, i) => (
          <div
            key={i}
            className={`rounded-2xl border border-[#E2E8F0] bg-white p-4 flex flex-col items-center gap-2 ${s.bg}`}
          >
            <div className="text-2xl font-medium">{s.value}</div>
            <div className="text-xs font-medium text-[#64748B] uppercase tracking-wide">{s.label}</div>
          </div>
        ))}
      </div>

      {/* Difficulty bars */}
      <div className="grid grid-cols-1 gap-4 mb-8">
        {difficultyData.map((d, i) => (
          <div key={i} className="rounded-2xl border border-[#E2E8F0] bg-white p-4 flex flex-col items-start gap-2">
            <div className="flex justify-between text-sm">
              <span className="text-[#0F172A]">{d.name}</span>
              <span className={`text-xs font-medium ${d.color}`}>{d.count}</span>
            </div>
            <div className="flex h-2 w-full rounded-full bg-[#F1F5F9] overflow-hidden">
              <div
                className={`h-full rounded-tl-md rounded-tr-md ${d.color}`}
                style={{ width: `${Math.min(d.count / (problemCount || 1) * 100, 100)}%` }}
              />
            </div>
          </div>
        ))}
      </div>

      {/* Daily Challenge gradient + heatmap row */}
      <div className="grid grid-cols-1 gap-6 md:grid-cols-2 mb-8">
        {/* Daily Challenge */}
        <div className="rounded-2xl border border-[#E2E8F0] bg-white p-6">
          <div className="flex items-center gap-3 mb-4">
            <Clock className="h-5 w-5 text-[#64748B]" />
            <div>
              <div className="text-sm text-[#64748B]">Daily Challenge</div>
              <div className="font-medium text-[#0F172A]">285 / 365</div>
            </div>
          </div>
          <div className="h-12 rounded-xl bg-gradient-to-r from-[#F8FAFC] to-[#E2E8F0] flex items-center justify-center text-xs text-[#64748B]">
            7 min remaining
          </div>
        </div>

        {/* Heatmap */}
        <div className="rounded-2xl border border-[#E2E8F0] bg-white p-6">
          <div className="flex items-center justify-between mb-3">
            <span className="text-sm text-[#0F172A]">Heatmap</span>
            <span className="text-xs text-[#64748B]">7 days</span>
          </div>
          <ResponsiveContainer width="100%" height={120}>
            <svg xmlns="http://www.w3.org/2000/svg">
              <defs>
                <linearGradient id="gridGrad" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0" stopColor="#fff" />
                  <stop offset="1" stopColor="#f0f0f0" />
                </linearGradient>
              </defs>
              <rect x={0} y={0} width={24} height={60} fill="url(#gridGrad)" />
              {heatmapCells.map((c) => (
                <rect
                  key={c.key}
                  x={c.x * 20}
                  y={c.y * 30}
                  width={20}
                  height={30}
                  fill={c.fill}
                  rx={2}
                />
              ))}
            </svg>
          </ResponsiveContainer>
        </div>
      </div>
    </main>
  );
}
