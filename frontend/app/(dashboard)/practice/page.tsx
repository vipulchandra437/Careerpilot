import "use client";

import { Suspense } from "react";
import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams, usePathname } from "next/navigation";
import { AlertTriangle, Loader2 } from "lucide-react";

import { Dashboard } from "@/components/practice/dashboard";
import { ProblemsView } from "@/components/practice/problems-view";
import { StudioSwitcher } from "@/components/practice/studio-switcher";
import { Workspace } from "@/components/practice/workspace";
import { CompanySets } from "@/components/practice/company-sets";
import { Bookmarks } from "@/components/practice/bookmarks";

interface ProblemDetail {
  id: string;
  slug: string | null;
  number: number | null;
  title: string;
  prompt: string;
  skill: string;
  difficulty: string;
  language?: string;
  starter_code?: string;
  starter_templates?: Record<string, string>;
  hints?: string[];
  companies?: string[];
  samples?: { name: string; stdin: string; expected: string }[];
  expected_time_complexity?: string | null;
}

interface PracticeState {
  view: "dashboard" | "problems" | "workspace";
  selectedProblem: { slug: string; title: string } | null;
}

interface StudioSwitcherProps {
  active: "problems" | "dashboard" | "workspace";
  problemHref?: (slug: string) => string;
}

// When opening Practice, land on Dashboard by default
// Path: /dashboard/practice → Dashboard
// Path: /dashboard/practice?problem={slug} → Problems view with that problem
// Clicking a problem → Workspace view

interface PracticeProps {
  // No props needed; all state is local
}

export function PracticePage() {
  const [view, setView] = useState<"dashboard" | "problems" | "workspace">(
    "dashboard"
  );
  const [selectedProblem, setSelectedProblem] = useState<
    { slug: string; title: string } | null
  >(null);
  const router = useRouter();
  const searchParams = useSearchParams();

  // Extract problem slug from URL query params
  useEffect(() => {
    const param = searchParams.get("problem");
    if (param) {
      setSelectedProblem({ slug: param, title: "" });
      setView("problems");
    } else {
      setView("dashboard");
      setSelectedProblem(null);
    }
  }, [searchParams]);

  // When problem changes, navigate to workspace
  useEffect(() => {
    if (selectedProblem && view === "problems") {
      // Navigate to workspace with problem slug
      router.push(`/dashboard/practice?problem=${selectedProblem.slug}`);
    } else if (!selectedProblem && view === "workspace") {
      // Navigate back to problems list
      router.replace("/dashboard/practice");
    }
  }, [selectedProblem, view, router]);

  return (
    <div className="min-h-screen bg-background">
      {/* Header/navigation */}
      <nav className="border-b border-border px-4 py-3 bg-header/auto">
        <div className="flex items-center gap-4">
          <Link
            className="hover:text-primary transition-colors"
            to="/dashboard"
          >
            Dashboard
          </Link>

          <Link
            className="relative after:content-[''] after:absolute after:left-0 after:bottom-0 after:h-0.5 after:w-0 after:transition-after:width-75 after:hover:after:w-full after:data-[state=active]:after:w-full"
            to="/dashboard/practice"
          >
            Practice
          </Link>
        </div>
      </nav>

      {/* Main content area */}
      <div className="p-4 md:p-6">
        {/* Dashboard view - default */}
        {view === "dashboard" && (
          <section className="prose max-w-none">
            <h1 className="text-2xl font-bold mb-6">Practice Studio</h1>

            <p className="text-muted-foreground mb-4">
              Welcome to your DSA Practice Studio. Use the sidebar to navigate
              between Dashboard, Problems, and Workspace views.
            </p>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <div>
                <h3 className="font-medium">Problems</h3>
                <p className="text-muted-foreground">
                  Browse and solve curated DSA problems with deterministic test
                  cases.
                </p>
              </div>
              <div>
                <h3 className="font-medium">Dashboard</h3>
                <p className="text-muted-foreground">
                  Track your progress, streaks, and skill development.
                </p>
              </div>
              <div>
                <h3 className="font-medium">Workspace</h3>
                <p className="text-muted-foreground">
                  Open problems in the interactive workspace with Monaco editor.
                </p>
              </div>
            </div>
          </section>
        )}

        {/* Problems view */}
        {view === "problems" && (
          <ProblemsView
            onOpen={(problem) => {
              setSelectedProblem({ slug: problem.slug, title: problem.title });
              setView("problems"); // Stay in problems view but highlight problem
            }}
          />
        )}

        {/* Workspace view */}
        {view === "workspace" && selectedProblem && (
          <Workspace
            problemSlug={selectedProblem.slug}
            onBack={() => {
              setSelectedProblem(null);
              setView("dashboard");
              router.replace("/dashboard/practice");
            }}
          />
        )}

        {/* Fallback when view is problems but no problem selected */}
        {view === "problems" && !selectedProblem && (
          <p className="text-muted-foreground mt-8">
            Select a problem from the list to open the workspace.
          </p>
        )}
      </div>
    </div>
  );
}