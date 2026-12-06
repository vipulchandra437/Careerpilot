"use client";

import Link from "next/link";

type Tab = "problems" | "dashboard" | "workspace";

const tabs: { id: Tab; label: string }[] = [
  { id: "problems", label: "Problems" },
  { id: "dashboard", label: "Dashboard" },
  { id: "workspace", label: "Workspace" },
];

export function StudioSwitcher({ active, problemHref }: { active: Tab; problemHref?: string }) {
  // Build href for each tab
  const getHref = (tabId: Tab) => {
    if (tabId === "problems") return "/practice?view=problems";
    if (tabId === "dashboard") return "/practice?view=dashboard";
    // workspace: opens with the current problem href
    return problemHref;
  };

  return (
    <nav aria-label="DSA Studio views" className="flex rounded-lg border border-[#E2E8F0] bg-[#F1F5F9] p-0.5">
      {tabs.map((tab) => {
        const isActive = active === tab.id;
        const tabHref = getHref(tab.id);
        // Build className: active state, then dashboard vs others vs disabled
        const cls = isActive
          ? "bg-white text-[#2563EB] shadow-sm"
          : tabHref === undefined
            ? "text-[#64748B] hover:text-[#0F172A]"
            : tabHref
              ? "text-[#64748B] hover:text-[#0F172A]"
              : "cursor-not-allowed text-[#94A3B8]";
        if (!tabHref && tab.id !== "dashboard") {
          return (
            <span key={tab.id} className={cls} aria-disabled="true" title="Open a problem first">
              {tab.label}
            </span>
          );
        }
        // Use Link with href when available, otherwise use onClick only
        const linkHref = tabHref ?? "/";
        return (
          <Link
            key={tab.id}
            href={linkHref}
            aria-current={isActive ? "page" : undefined}
            className={cls}
          >
            {tab.label}
          </Link>
        );
      })}
    </nav>
  );
}
