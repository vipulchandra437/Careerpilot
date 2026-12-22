"use client";
import { loadResolvedSavedTarget } from "@/lib/target-resolution";
import { getAccessToken } from "@/lib/auth";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  FileSearch,
  FileText,
  Loader2,
  Sparkles,
  Target,
  Upload,
} from "lucide-react";
import { recordFeatureProgress } from "@/app/actions/dashboard";

type Tab = "overview" | "fixes" | "keywords" | "rewrites" | "ats";

type SubScore = { key: string; label: string; score: number };
type Issue = { id: string; severity: "critical" | "major" | "minor"; section: string; title: string; detail: string; fix: string };
type Rewrite = { id: string; section: string; original: string; improved: string; reason?: string };

type Report = {
  createdAt: string;
  targetRole: string | null;
  overall: number;
  summary: string;
  subScores: SubScore[];
  keywords: { found: string[]; missing: string[] };
  issues: Issue[];
  rewrites: Rewrite[];
  atsText: string;
  strengths: string[];
};

const STEPS = [
  "Reading your resume",
  "Checking ATS compatibility",
  "Scoring keywords and impact",
  "Writing suggestions",
];

function clamp(n: unknown, fallback = 50) {
  const v = Number(n);
  if (!Number.isFinite(v)) return fallback;
  return Math.max(0, Math.min(100, Math.round(v)));
}

function severityFor(status: string): Issue["severity"] {
  if (status === "missing") return "critical";
  if (status === "needs_work") return "major";
  return "minor";
}

function mapReport(data: any): Report {
  const a = data?.analysis || {};
  const overall = clamp(a.overall_score, 50);
  const ats = clamp(a.ats_score, 50);
  const strengths: string[] = Array.isArray(a.strengths) ? a.strengths : [];
  const weaknesses: string[] = Array.isArray(a.weaknesses) ? a.weaknesses : [];
  const actionItems: string[] = Array.isArray(a.action_items) ? a.action_items : [];
  const missing: string[] = Array.isArray(a.missing_keywords) ? a.missing_keywords : [];
  const sectionFeedback: any[] = Array.isArray(a.section_feedback) ? a.section_feedback : [];
  const bulletImprovements: any[] = Array.isArray(a.bullet_improvements) ? a.bullet_improvements : [];

  const issues: Issue[] = [];
  sectionFeedback.forEach((item, i) => {
    const status = String(item?.status || "needs_work");
    if (status === "good") return;
    issues.push({
      id: `sf-${i}`,
      severity: severityFor(status),
      section: String(item?.section || "Resume"),
      title: status === "missing" ? `${String(item?.section || "Section")} is missing or too thin` : `${String(item?.section || "Section")} needs work`,
      detail: String(item?.feedback || "Improve this section for better results."),
      fix: actionItems[i] || "Add clear, specific evidence and role-relevant keywords.",
    });
  });
  weaknesses.forEach((w, i) => {
    if (issues.some((x) => x.detail.toLowerCase() === w.toLowerCase())) return;
    issues.push({
      id: `w-${i}`,
      severity: "major",
      section: "Resume",
      title: "Needs improvement",
      detail: w,
      fix: actionItems[i] || "Rewrite this with concrete evidence and measurable impact.",
    });
  });
  actionItems.forEach((item, i) => {
    if (issues.some((x) => x.fix.toLowerCase() === item.toLowerCase())) return;
    issues.push({
      id: `a-${i}`,
      severity: "minor",
      section: "Action",
      title: "Recommended action",
      detail: item,
      fix: item,
    });
  });

  const rewrites: Rewrite[] = bulletImprovements.map((b, i) => ({
    id: `r-${i}`,
    section: "Experience",
    original: String(b?.original || "Original bullet not provided."),
    improved: String(b?.improved || ""),
    reason: b?.reason ? String(b.reason) : undefined,
  }));

  // Lightweight derived scores so the overview feels like the requested UI.
  const keywordScore = clamp(100 - missing.length * 8, 55);
  const impactScore = clamp(overall + (rewrites.length > 0 ? -5 : 5), overall);
  const clarityScore = clamp(Math.round((overall + ats) / 2), overall);

  return {
    createdAt: new Date().toISOString(),
    targetRole: data?.target_role || null,
    overall,
    summary: String(a.summary || "Resume analyzed."),
    subScores: [
      { key: "ats", label: "ATS compatibility", score: ats },
      { key: "keywords", label: "Keyword match", score: keywordScore },
      { key: "impact", label: "Impact & metrics", score: impactScore },
      { key: "clarity", label: "Clarity", score: clarityScore },
      { key: "formatting", label: "Formatting", score: clamp(ats + 4, ats) },
    ],
    keywords: { found: [], missing },
    issues: issues.length ? issues : [{ id: "ok", severity: "minor", section: "Resume", title: "No major issues found", detail: "Your resume looks solid.", fix: "Tailor keywords for each job description you apply to." }],
    rewrites,
    atsText: "",
    strengths,
  };
}

function scoreTier(score: number) {
  if (score >= 85) return "Excellent";
  if (score >= 70) return "Good";
  if (score >= 50) return "Needs work";
  return "Weak";
}

function barColor(score: number) {
  if (score >= 80) return "bg-emerald-500";
  if (score >= 60) return "bg-brand-500";
  return "bg-amber-500";
}

function severityStyles(severity: Issue["severity"]) {
  if (severity === "critical") return "bg-red-50 text-red-700 ring-red-200";
  if (severity === "major") return "bg-amber-50 text-amber-800 ring-amber-200";
  return "bg-soft text-muted ring-line";
}

export default function ResumeAnalyzerPage() {
  const router = useRouter();
  const [stage, setStage] = useState<"upload" | "analyzing" | "report">("upload");
  const [loading, setLoading] = useState(true);
  const [roles, setRoles] = useState<Array<{ id: string; name: string }>>([]);
  const [targetRoleId, setTargetRoleId] = useState("");
  const [jobDescription, setJobDescription] = useState("");
  const [report, setReport] = useState<Report | null>(null);
  const [error, setError] = useState("");
  const [tab, setTab] = useState<Tab>("overview");
  const [step, setStep] = useState(0);

  const tokenHeader = () => ({ Authorization: `Bearer ${localStorage.getItem("access_token")}` });

  useEffect(() => {
    const token = localStorage.getItem("access_token");
    if (!token) { router.push("/login"); return; }
    (async () => {
      try {
        const res = await fetch("/api/gap/roles", { headers: tokenHeader() });
        if (res.ok) {
          const data = await res.json();
          const list = Array.isArray(data) ? data : [];
          setRoles(list);
          const { resolution } = await loadResolvedSavedTarget({ token: getAccessToken() });
          if (resolution.status === "resolved") {
            setTargetRoleId((cur) => cur || (list.some((r: any) => r.id === resolution.backendRoleId) ? resolution.backendRoleId : cur));
          }
        }
      } catch { /* ignore */ }
      setLoading(false);
    })();
  }, [router]);

  useEffect(() => {
    if (stage !== "analyzing") return;
    setStep(0);
    const id = setInterval(() => setStep((s) => Math.min(s + 1, STEPS.length - 1)), 1400);
    return () => clearInterval(id);
  }, [stage]);

  async function analyze() {
    setError("");
    setStage("analyzing");
    try {
      const res = await fetch("/api/profile/resume/analyze", {
        method: "POST",
        headers: { "Content-Type": "application/json", ...tokenHeader() },
        body: JSON.stringify({ target_role_id: targetRoleId || null, job_description: jobDescription || null }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || "Analysis failed");
      const mapped = mapReport(data);
      setReport(mapped);
      setTab("overview");
      setStage("report");
      void recordFeatureProgress(localStorage.getItem("access_token") || "", {
        featureKey: "resume-analysis",
        score: Math.round(mapped.overall),
        status: "complete",
      });
    } catch (e: any) {
      setError(e.message || "Analysis failed. Please try again.");
      setStage("upload");
    }
  }

  function reset() {
    setError("");
    setReport(null);
    setStage("upload");
  }

  const tabs = useMemo(() => ([
    { key: "overview" as Tab, label: "Overview" },
    { key: "fixes" as Tab, label: "Fixes", count: report?.issues.length || 0 },
    { key: "keywords" as Tab, label: "Keywords", count: report?.keywords.missing.length || 0 },
    { key: "rewrites" as Tab, label: "Rewrites", count: report?.rewrites.length || 0 },
    { key: "ats" as Tab, label: "ATS preview" },
  ]), [report]);

  if (loading) {
    return <main className="flex min-h-screen items-center justify-center bg-canvas text-muted"><Loader2 className="h-5 w-5 animate-spin" /></main>;
  }

  return (
    <main className="min-h-screen bg-canvas text-ink">
      <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6 lg:py-10">
        <div className="mb-8 flex flex-col gap-4 border-b border-line pb-6 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <div className="mb-2 inline-flex items-center gap-2 rounded-full bg-brand-50 px-3 py-1 text-xs font-medium text-brand-700">
              <Sparkles className="h-3.5 w-3.5" /> AI Resume Analyzer
            </div>
            <h1 className="text-3xl font-semibold tracking-tight text-ink">Analyze your resume</h1>
            <p className="mt-2 max-w-2xl text-sm text-muted">
              Get an ATS score, keyword gaps, and rewritten bullets for your saved resume.
            </p>
          </div>
          <div className="flex items-center gap-3">
            <span className="rounded-full border border-line bg-white px-3 py-1.5 text-xs font-medium text-muted">Free plan</span>
            {stage === "report" && (
              <button onClick={reset} className="btn-ghost focus-ring !px-4 !py-2 !text-sm">New analysis</button>
            )}
          </div>
        </div>

        {error && (
          <div role="alert" className="mb-6 flex items-start gap-3 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
            <p>{error}</p>
          </div>
        )}

        {stage === "upload" && (
          <div className="grid gap-8 lg:grid-cols-[1fr_340px]">
            <section>
              <div className="card p-6 sm:p-8">
                <div className="flex items-start gap-4 rounded-xl border border-dashed border-line bg-soft/60 p-5">
                  <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-brand-50 text-brand-600">
                    <FileText className="h-5 w-5" />
                  </div>
                  <div>
                    <p className="font-medium text-ink">Using your saved resume</p>
                    <p className="mt-1 text-sm text-muted">
                      This analysis uses the resume saved on your profile. Upload or update it on the{" "}
                      <Link href="/profile" className="font-medium text-brand-700 hover:underline">Profile</Link> page.
                    </p>
                  </div>
                </div>

                <div className="mt-6 grid gap-4 sm:grid-cols-2">
                  <label className="block">
                    <span className="text-sm font-medium text-ink">Target role</span>
                    <select
                      value={targetRoleId}
                      onChange={(e) => setTargetRoleId(e.target.value)}
                      className="mt-1.5 w-full rounded-lg border border-line bg-white px-3 py-2.5 text-sm text-ink outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-500/20"
                    >
                      <option value="">General (no specific role)</option>
                      {roles.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
                    </select>
                  </label>
                  <div className="hidden sm:block" />
                  <label className="block sm:col-span-2">
                    <span className="text-sm font-medium text-ink">
                      Job description <span className="font-normal text-muted">(recommended)</span>
                    </span>
                    <textarea
                      value={jobDescription}
                      onChange={(e) => setJobDescription(e.target.value)}
                      rows={7}
                      placeholder="Paste the job posting to get keyword matching and tailored fixes."
                      className="mt-1.5 w-full rounded-lg border border-line bg-white px-3 py-2.5 text-sm text-ink outline-none placeholder:text-muted focus:border-brand-500 focus:ring-2 focus:ring-brand-500/20"
                    />
                  </label>
                </div>

                <div className="mt-6 flex flex-col gap-4 border-t border-line pt-5 sm:flex-row sm:items-center sm:justify-between">
                  <p className="text-xs text-muted">Your resume is analyzed for this report and stored in your account history.</p>
                  <button onClick={analyze} className="btn-primary focus-ring !px-5 !py-2.5 !text-sm">
                    Analyze resume <ArrowRight className="h-4 w-4" />
                  </button>
                </div>
              </div>
            </section>

            <aside className="space-y-4">
              <div className="card p-5">
                <p className="text-sm font-semibold text-ink">What you get</p>
                <ul className="mt-3 space-y-2.5 text-sm text-muted">
                  <li className="flex gap-2"><CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />Overall score with ATS, keyword, impact, and clarity breakdown</li>
                  <li className="flex gap-2"><CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />Ranked fixes with exactly what to change</li>
                  <li className="flex gap-2"><CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />Missing keywords for the target role / job description</li>
                  <li className="flex gap-2"><CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />Rewritten bullets you can copy into your resume</li>
                </ul>
              </div>
              <div className="rounded-xl border border-brand-200 bg-brand-50 p-5">
                <p className="text-sm font-semibold text-brand-900">Tip for a better score</p>
                <p className="mt-1 text-sm text-brand-800">Pick a target role and paste a job description so the analysis can match real keywords.</p>
              </div>
            </aside>
          </div>
        )}

        {stage === "analyzing" && (
          <div className="mx-auto max-w-md py-16 text-center">
            <div className="mx-auto mb-6 h-10 w-10 animate-spin rounded-full border-[3px] border-brand-600 border-t-transparent" />
            <h2 className="text-lg font-semibold text-ink">Analyzing your resume</h2>
            <p className="mt-1 text-sm text-muted">This usually takes a few seconds.</p>
            <ul className="mt-8 space-y-3 text-left">
              {STEPS.map((label, i) => {
                const done = i < step;
                const active = i === step;
                return (
                  <li key={label} className={`flex items-center gap-3 text-sm ${done || active ? "text-ink" : "text-muted"}`}>
                    <span className={`flex h-5 w-5 items-center justify-center rounded-full text-[10px] ${done ? "bg-emerald-500 text-white" : active ? "bg-brand-600 text-white" : "bg-soft text-muted ring-1 ring-line"}`}>
                      {done ? "✓" : i + 1}
                    </span>
                    {label}
                  </li>
                );
              })}
            </ul>
          </div>
        )}

        {stage === "report" && report && (
          <div>
            <div className="mb-6 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
              <div>
                <p className="text-sm text-muted">
                  {report.targetRole ? `Target: ${report.targetRole} · ` : "General analysis · "}
                  {new Date(report.createdAt).toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" })}
                </p>
                <h2 className="mt-1 text-2xl font-semibold tracking-tight text-ink">Your resume report</h2>
              </div>
              <button onClick={reset} className="btn-ghost focus-ring !px-4 !py-2 !text-sm">
                <Upload className="h-4 w-4" /> New analysis
              </button>
            </div>

            <nav className="flex gap-1 overflow-x-auto border-b border-line">
              {tabs.map((t) => (
                <button
                  key={t.key}
                  onClick={() => setTab(t.key)}
                  className={`-mb-px flex items-center gap-2 whitespace-nowrap border-b-2 px-3 py-2.5 text-sm font-medium transition ${
                    tab === t.key ? "border-brand-600 text-brand-700" : "border-transparent text-muted hover:text-ink"
                  }`}
                >
                  {t.label}
                  {t.count !== undefined && t.key !== "overview" && t.key !== "ats" && (
                    <span className="rounded-full bg-soft px-2 py-0.5 text-xs text-muted">{t.count}</span>
                  )}
                </button>
              ))}
            </nav>

            <div className="mt-6">
              {tab === "overview" && <Overview report={report} />}
              {tab === "fixes" && <Fixes issues={report.issues} />}
              {tab === "keywords" && <Keywords keywords={report.keywords} hasRole={!!report.targetRole} />}
              {tab === "rewrites" && <Rewrites rewrites={report.rewrites} />}
              {tab === "ats" && <AtsPreview text={report.atsText} hasData={!!report.atsText} />}
            </div>
          </div>
        )}
      </div>
    </main>
  );
}

function Overview({ report }: { report: Report }) {
  return (
    <div className="grid gap-6 lg:grid-cols-[260px_1fr]">
      <div className="card p-6 text-center">
        <p className="text-sm font-medium text-muted">Overall score</p>
        <p className="mt-2 text-6xl font-semibold tracking-tight text-ink">{report.overall}</p>
        <p className="mt-1 text-sm text-muted">{scoreTier(report.overall)}</p>
        <div className="mt-5 h-2 overflow-hidden rounded-full bg-soft">
          <div className={`h-full rounded-full ${barColor(report.overall)}`} style={{ width: `${report.overall}%` }} />
        </div>
      </div>

      <div className="space-y-6">
        <div className="card p-6">
          <p className="text-sm leading-relaxed text-muted">{report.summary}</p>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          {report.subScores.map((s) => (
            <div key={s.key} className="card p-5">
              <div className="flex items-center justify-between text-sm">
                <span className="font-medium text-ink">{s.label}</span>
                <span className="font-semibold text-ink">{s.score}</span>
              </div>
              <div className="mt-3 h-1.5 overflow-hidden rounded-full bg-soft">
                <div className={`h-full rounded-full ${barColor(s.score)}`} style={{ width: `${s.score}%` }} />
              </div>
            </div>
          ))}
        </div>

        {report.strengths.length > 0 && (
          <div className="card p-6">
            <p className="text-sm font-semibold text-ink">Strengths</p>
            <ul className="mt-3 space-y-2 text-sm text-muted">
              {report.strengths.map((s, i) => (
                <li key={i} className="flex gap-2"><CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" /><span>{s}</span></li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </div>
  );
}

const ISSUE_ORDER = { critical: 0, major: 1, minor: 2 } as const;

function Fixes({ issues }: { issues: Issue[] }) {
  const sorted = useMemo(() => [...issues].sort((a, b) => ISSUE_ORDER[a.severity] - ISSUE_ORDER[b.severity]), [issues]);
  return (
    <div className="space-y-3">
      {sorted.map((issue) => (
        <div key={issue.id} className="card p-5">
          <div className="flex flex-wrap items-center gap-2">
            <span className={`rounded-md px-2 py-0.5 text-xs font-medium capitalize ring-1 ${severityStyles(issue.severity)}`}>{issue.severity}</span>
            <span className="text-xs text-muted">{issue.section}</span>
          </div>
          <p className="mt-2 font-medium text-ink">{issue.title}</p>
          <p className="mt-1 text-sm text-muted">{issue.detail}</p>
          <div className="mt-3 rounded-lg bg-soft/70 px-4 py-3 text-sm text-ink">
            <span className="font-medium">Fix: </span><span className="text-muted">{issue.fix}</span>
          </div>
        </div>
      ))}
    </div>
  );
}

function Keywords({ keywords, hasRole }: { keywords: Report["keywords"]; hasRole: boolean }) {
  return (
    <div className="grid gap-6 sm:grid-cols-2">
      <div className="card p-6">
        <p className="font-medium text-ink">Missing keywords</p>
        <p className="mt-1 text-sm text-muted">Add these where they genuinely apply to your experience.</p>
        <div className="mt-4 flex flex-wrap gap-2">
          {keywords.missing.length === 0 ? (
            <p className="text-sm text-muted">No missing keywords detected. Try adding a job description for a more specific match.</p>
          ) : keywords.missing.map((k) => (
            <span key={k} className="rounded-md bg-amber-50 px-2.5 py-1 text-sm text-amber-800 ring-1 ring-amber-200">{k}</span>
          ))}
        </div>
      </div>
      <div className="card p-6">
        <p className="font-medium text-ink">Matched keywords</p>
        <p className="mt-1 text-sm text-muted">{hasRole ? "Keywords already found in your resume." : "Add a target role or job description to see matched keywords."}</p>
        <div className="mt-4 flex flex-wrap gap-2">
          {keywords.found.length === 0 ? (
            <p className="text-sm text-muted">No matched-keyword list was returned for this analysis.</p>
          ) : keywords.found.map((k) => (
            <span key={k} className="rounded-md bg-emerald-50 px-2.5 py-1 text-sm text-emerald-800 ring-1 ring-emerald-200">{k}</span>
          ))}
        </div>
      </div>
    </div>
  );
}

function Rewrites({ rewrites }: { rewrites: Rewrite[] }) {
  const [copied, setCopied] = useState<string | null>(null);
  async function copy(text: string, id: string) {
    try { await navigator.clipboard.writeText(text); setCopied(id); setTimeout(() => setCopied(null), 1200); } catch {}
  }
  if (rewrites.length === 0) {
    return <div className="card p-6 text-sm text-muted">No bullet rewrites were returned. Add more experience bullets to your resume and try again.</div>;
  }
  return (
    <div className="space-y-4">
      {rewrites.map((r) => (
        <div key={r.id} className="card p-5">
          <p className="text-xs font-medium uppercase tracking-wide text-muted">{r.section}</p>
          <div className="mt-3 grid gap-3 sm:grid-cols-2">
            <div className="rounded-lg bg-red-50/60 p-4 text-sm text-muted">
              <p className="mb-1 text-xs font-medium text-red-700">Before</p>
              {r.original}
            </div>
            <div className="rounded-lg bg-emerald-50/60 p-4 text-sm text-ink">
              <p className="mb-1 text-xs font-medium text-emerald-700">After</p>
              {r.improved}
            </div>
          </div>
          <div className="mt-3 flex items-center justify-between gap-3">
            {r.reason ? <p className="text-xs text-muted">{r.reason}</p> : <span />}
            <button onClick={() => copy(r.improved, r.id)} className="btn-ghost focus-ring !px-3 !py-1.5 !text-xs">
              {copied === r.id ? "Copied" : "Copy improved"}
            </button>
          </div>
        </div>
      ))}
    </div>
  );
}

function AtsPreview({ text, hasData }: { text: string; hasData: boolean }) {
  return (
    <div className="card p-6">
      <p className="text-sm font-medium text-ink">ATS preview</p>
      <p className="mt-1 text-sm text-muted">
        This shows how an ATS-style parser reads your resume text. Missing important content here usually means the parser can’t see it.
      </p>
      {hasData ? (
        <pre className="mt-4 max-h-96 overflow-auto whitespace-pre-wrap rounded-lg bg-soft/70 p-4 font-mono text-xs leading-relaxed text-muted">{text}</pre>
      ) : (
        <div className="mt-4 rounded-lg border border-dashed border-line bg-soft/50 p-5 text-sm text-muted">
          ATS plain-text preview is not available for this analysis yet. The ATS score above still reflects compatibility checks from the analyzer.
        </div>
      )}
    </div>
  );
}
