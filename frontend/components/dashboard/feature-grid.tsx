import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import { Pill } from "@/components/ui";
import { STATUS_LABELS, type FeatureStatus, type FeatureView } from "@/lib/dashboard";

const barColor: Record<FeatureStatus, string> = {
  complete: "bg-emerald-400",
  in_progress: "bg-amber-400",
  planned: "bg-slate-400",
};

const pillTone: Record<FeatureStatus, "green" | "amber" | "slate"> = {
  complete: "green",
  in_progress: "amber",
  planned: "slate",
};

export function FeatureGrid({ features, careerTarget }: { features: readonly FeatureView[]; careerTarget?: { roleId: string; title: string } | null }) {
  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
      {features.map((feature) => (
        <Link
          key={feature.key}
          href={feature.href}
          className="card focus-ring motion-reduce:animate-none flex flex-col p-5 transition-colors hover:border-brand-300"
          aria-label={`${feature.name}: ${STATUS_LABELS[feature.status]}, ${feature.score} out of 100`}
        >
          <div className="flex items-start justify-between gap-3">
            <h3 className="text-sm font-semibold text-ink">{feature.name}</h3>
            <ArrowUpRight className="h-4 w-4 shrink-0 text-muted" aria-hidden="true" />
          </div>
          <p className="mt-2 flex-1 text-sm leading-relaxed text-muted">{feature.description}</p>
          {feature.key === "target-company" && careerTarget ? (
            <p className="mt-2 text-xs font-medium text-brand-700">Selected: {careerTarget.title}</p>
          ) : null}
          <div className="mt-5 flex items-center justify-between text-xs text-muted">
            <span>
              Score <span className="font-semibold text-ink">{feature.score}/100</span>
            </span>
            <Pill tone={pillTone[feature.status]}>{STATUS_LABELS[feature.status]}</Pill>
          </div>
          <div
            className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-soft"
            role="progressbar"
            aria-label={`${feature.name} score`}
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={feature.score}
          >
            <div
              className={`h-full rounded-full ${barColor[feature.status]}`}
              style={{ width: `${feature.score}%` }}
            />
          </div>
        </Link>
      ))}
    </div>
  );
}
