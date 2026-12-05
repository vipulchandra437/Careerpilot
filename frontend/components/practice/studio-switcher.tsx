"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";

type Tab = "problems" | "dashboard" | "workspace";

const tabs: { id: Tab; label: string }[] = [
  { id: "problems", label: "Problems" },
  { id: "dashboard", label: "Dashboard" },
  { id: "workspace", label: "Workspace" },
];

export function StudioSwitcher({ active, problemHref }: { active: Tab; problemHref?: string }) {
  const router = useRouter();
  const searchParams = useSearchParams();

  // Build href for each tab
  const getHref = (tabId: Tab) => {
    if (tabId === "problems") return "/practice";
    if (tabId === "dashboard") return undefined;
    // workspace: opens with the current problem href
    return problemHref;
  };

  const handleClick = (tabId: Tab) => {
    if (tabId === "dashboard") {
      router.push("/practice");
      return;
    }
    const href = getHref(tabId);
    if (href) router.push(href);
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
            onClick={() => handleClick(tab.id)}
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
