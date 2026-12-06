"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { Bookmark, Loader2 } from "lucide-react";

interface BookmarkItem {
  id: string;
  slug: string | null;
  title: string;
  difficulty: string;
  topics: string[];
  number: number | null;
}

export function Bookmarks() {
  const [bookmarks, setBookmarks] = useState<BookmarkItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    const token = localStorage.getItem("access_token");
    if (!token) {
      window.location.href = "/login";
      return;
    }
    let cancelled = false;
    (async () => {
      try {
        const res = await fetch("/api/dsa/problems?bookmarked=true", {
          headers: { Authorization: `Bearer ${token}` },
        });
        if (res.status === 401) {
          localStorage.removeItem("access_token");
          window.location.href = "/login?reason=expired";
          return;
        }
        if (!res.ok) throw new Error("failed");
        const data = await res.json();
        if (!cancelled) setBookmarks(data.problems || []);
      } catch {
        if (!cancelled) setError("Could not load bookmarks. Please refresh the page.");
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <main className="p-4 sm:p-6 lg:p-8">
      <h1 className="mb-6 text-xl font-semibold text-[#0F172A]">Bookmarks</h1>

      {error ? (
        <p className="text-sm text-[#DC2626]">{error}</p>
      ) : loading ? (
        <div className="flex items-center gap-3 text-[#64748B]">
          <Loader2 className="h-4 w-4 animate-spin" /> Loading bookmarks...
        </div>
      ) : bookmarks.length === 0 ? (
        <p className="text-sm text-[#64748B]">
          No bookmarked problems yet. Open a problem and click the bookmark star to save it.
        </p>
      ) : (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {bookmarks.map((item) => (
            <Link
              key={item.id}
              href={`/practice?problem=${encodeURIComponent(item.slug || item.id)}`}
              className="flex flex-col items-start gap-2 rounded-2xl border border-[#E2E8F0] bg-white p-4 transition-colors hover:bg-[#F8FAFC]"
            >
              <div className="flex items-center gap-2">
                <Bookmark className="h-4 w-4 fill-[#2563EB] text-[#2563EB]" aria-hidden="true" />
                <span className="font-medium text-[#0F172A]">{item.title}</span>
              </div>
              <p className="text-xs text-[#64748B]">
                {item.difficulty}
                {item.topics.length ? ` · ${item.topics.join(", ")}` : ""}
              </p>
              {item.number !== null && <p className="text-xs text-[#94A3B8]">#{item.number}</p>}
            </Link>
          ))}
        </div>
      )}
    </main>
  );
}
