"use client";

import Link from "next/link";

type Tab = "problems" | "workspace";

const tabs: { id: Tab; label: string }[] = [
  { id: "problems", label: "Problems" },
  { id: "workspace", label: "Workspace" },
];

export function StudioSwitcher({ active, problemHref }: { active: Tab; problemHref?: string }) {
  return (
    <nav aria-label="DSA Studio views" className="flex rounded-lg border border-[#E2E8F0] bg-[#F1F5F9] p-0.5">
      {tabs.map((tab) => {
        const href = tab.id === "problems" ? "/practice" : problemHref;
        const isActive = active === tab.id;
        const className = `inline-flex min-h-9 items-center rounded-md px-3 text-xs font-medium ${
          isActive
            ? "bg-white text-[#2563EB] shadow-sm"
            : href
              ? "text-[#64748B] hover:text-[#0F172A]"
              : "cursor-not-allowed text-[#94A3B8]"
        }`;
        if (!href) {
          return (
            <span key={tab.id} className={className} aria-disabled="true" title="Open a problem first">
              {tab.label}
            </span>
          );
        }
        return (
          <Link
            key={tab.id}
            href={href}
            aria-current={isActive ? "page" : undefined}
            className={className}
          >
            {tab.label}
          </Link>
        );
      })}
    </nav>
  );
}
