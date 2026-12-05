"use client";

import { useEffect, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import Link from "next/link";
import {
  LayoutDashboard,
  Map,
  Code2,
  Bookmark,
  MessagesSquare,
  User,
  LogOut,
  FileText,
  FileSearch,
  Bot,
  Target,
  Menu,
  X,
} from "lucide-react";
import { clearTokens } from "@/lib/auth";

const sideItems = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { href: "/career-target", label: "Career target", icon: Target },
  { href: "/resume-builder", label: "Resume Builder", icon: FileText },
  { href: "/resume-analyzer", label: "Resume Analyzer", icon: FileSearch },
  { href: "/roadmap", label: "Roadmap", icon: Map },
  { href: "/practice", label: "DSA Studio", icon: Code2 },
  { href: "/company-sets", label: "Company Sets", icon: Bot, matches: ["/company-sets"] },
  { href: "/bookmarks", label: "Bookmarks", icon: Bookmark, matches: ["/bookmarks"] },
  { href: "/mock-interview", label: "Interviews", icon: MessagesSquare, matches: ["/mock-interview", "/interview-feedback", "/interview"] },
  { href: "/mentor", label: "Mentor", icon: Bot },
  { href: "/profile", label: "Profile", icon: User },
];

// Phone bar keeps only the primary destinations; everything else lives in "More".
const mobileHrefs = ["/dashboard", "/roadmap", "/practice", "/mock-interview"];

function isActive(pathname: string, item: (typeof sideItems)[number]) {
  if (item.matches) return item.matches.some((p) => pathname === p || pathname.startsWith(p + "/"));
  return pathname === item.href || pathname.startsWith(item.href + "/");
}

export default function DashboardLayout({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [moreOpen, setMoreOpen] = useState(false);

  useEffect(() => setMoreOpen(false), [pathname]);

  const logout = () => {
    clearTokens();
    router.push("/login");
  };

  return (
    <div className="min-h-screen bg-canvas text-ink">
      {/* Desktop: left sidebar nav (DESIGN §5) */}
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 flex-col border-r border-white/10 bg-navy md:flex">
        <div className="flex items-center gap-2.5 px-5 py-5">
          <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-brand text-sm font-black text-white shadow-glow-indigo">
            CP
          </span>
          <p className="text-sm font-bold leading-tight text-white">Career Platform</p>
        </div>
        <nav className="flex-1 space-y-1 px-3" aria-label="Student navigation">
          {sideItems.map((item) => {
            const Icon = item.icon;
            const active = isActive(pathname, item);
            const blue = item.href === "/practice";
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`focus-ring relative flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition-colors ${
                  active
                    ? blue
                      ? "bg-[#2563EB]/15 text-[#93C5FD]"
                      : "bg-brand-500/15 text-brand-100"
                    : "text-slate-400 hover:bg-white/5 hover:text-white"
                }`}
              >
                {active && (
                  <span
                    aria-hidden="true"
                    className={`absolute left-0 top-1/2 h-5 w-1 -translate-y-1/2 rounded-r-full ${blue ? "bg-[#2563EB]" : "bg-gradient-brand"}`}
                  />
                )}
                <Icon className={`h-[18px] w-[18px] ${active ? (blue ? "text-[#60A5FA]" : "text-brand-300") : ""}`} />
                {item.label}
              </Link>
            );
          })}
        </nav>
        <div className="space-y-1 border-t border-white/10 p-3">
          <button
            onClick={logout}
            className="focus-ring flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium text-slate-400 transition-colors hover:bg-red-500/10 hover:text-red-300"
          >
            <LogOut className="h-[18px] w-[18px]" />
            Log out
          </button>
        </div>
      </aside>

      {/* Mobile: primary tabs; the remaining sections live in "More" (DESIGN §5) */}
      <nav
        className="fixed inset-x-0 bottom-0 z-40 flex items-stretch border-t border-white/10 bg-surface/95 backdrop-blur-xl md:hidden"
        aria-label="Student mobile navigation"
      >
        {sideItems.filter((item) => mobileHrefs.includes(item.href)).map((item) => {
          const Icon = item.icon;
          const active = isActive(pathname, item);
          return (
            <Link
              key={item.href}
              href={item.href}
              className={`flex min-h-[4rem] flex-1 flex-col items-center justify-center gap-1 px-1 text-xs font-medium ${
                active ? "text-brand-300" : "text-slate-400 hover:text-white"
              }`}
            >
              <Icon className="h-5 w-5" />
              <span className="w-full truncate text-center">{item.label}</span>
            </Link>
          );
        })}
        <button
          type="button"
          onClick={() => setMoreOpen((open) => !open)}
          aria-expanded={moreOpen}
          aria-controls="mobile-more-menu"
          className={`flex min-h-[4rem] flex-1 flex-col items-center justify-center gap-1 px-1 text-xs font-medium ${
            moreOpen ? "text-brand-300" : "text-slate-400 hover:text-white"
          }`}
        >
          {moreOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          More
        </button>
      </nav>

      {moreOpen ? (
        <div className="fixed inset-0 z-50 md:hidden">
          <button
            type="button"
            aria-label="Close menu"
            onClick={() => setMoreOpen(false)}
            className="absolute inset-0 h-full w-full bg-slate-950/60"
          />
          <div
            id="mobile-more-menu"
            className="absolute inset-x-0 bottom-16 max-h-[70vh] overflow-y-auto rounded-t-2xl border-t border-white/10 bg-surface p-3 pb-6 shadow-2xl"
          >
            <p className="px-3 pb-2 text-xs font-semibold uppercase tracking-wide text-slate-400">More</p>
            <div className="grid grid-cols-2 gap-1">
              {sideItems.filter((item) => !mobileHrefs.includes(item.href)).map((item) => {
                const Icon = item.icon;
                const active = isActive(pathname, item);
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    onClick={() => setMoreOpen(false)}
                    className={`flex min-h-11 items-center gap-2 rounded-xl px-3 py-2.5 text-sm ${
                      active ? "bg-white/10 text-brand-300" : "text-slate-200 hover:bg-white/5"
                    }`}
                  >
                    <Icon className="h-[18px] w-[18px] shrink-0" />
                    <span className="truncate">{item.label}</span>
                  </Link>
                );
              })}
            </div>
            <button
              type="button"
              onClick={logout}
              className="mt-1 flex min-h-11 w-full items-center gap-2 rounded-xl px-3 py-2.5 text-sm text-slate-200 hover:bg-red-500/10 hover:text-red-300"
            >
              <LogOut className="h-[18px] w-[18px]" />
              Log out
            </button>
          </div>
        </div>
      ) : null}

      {/* Content: offset for fixed sidebar on desktop, pad bottom for mobile tabs */}
      <div className="pb-24 md:pb-0 md:pl-64">{children}</div>
    </div>
  );
}