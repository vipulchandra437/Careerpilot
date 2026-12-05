"use client";

import { useEffect, useState } from "react";
import { Bookmark, LogOut, Menu, X, User } from "lucide-react";

interface BookmarkItem {
  id: string;
  slug: string | null;
  title: string;
  difficulty: string;
  skill: string;
  number: number | null;
}

export function BookmarksPage() {
  const [bookmarks, setBookmarks] = useState<BookmarkItem[]>([]);
  const [moreOpen, setMoreOpen] = useState(false);

  useEffect(() => {
    // Load bookmarks from localStorage on mount
    const saved = localStorage.getItem("dsa_bookmarks");
    if (saved) {
      setBookmarks(JSON.parse(saved));
    }
  }, []);

  useEffect(() => {
    // Persist bookmarks to localStorage on change
    localStorage.setItem("dsa_bookmarks", JSON.stringify(bookmarks));
  }, [bookmarks]);

  const toggleBookmark = (item: BookmarkItem) => {
    setBookmarks((prev) => {
      const idx = prev.findIndex((b) => b.id === item.id);
      if (idx >= 0) {
        // Remove bookmark
        const newList = [...prev];
        newList.splice(idx, 1);
        return newList;
      } else {
        // Add bookmark
        return [...prev, item];
      }
    });
  };

  const handleLogout = () => {
    localStorage.removeItem("access_token");
    localStorage.removeItem("dsa_bookmarks");
    window.location.href = "/login";
  };

  return (
    <main className="p-4 sm:p-6 lg:p-8">
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-xl font-semibold text-[#0F172A]">Bookmarks</h1>
        <button
          onClick={() => setMoreOpen(true)}
          className="text-sm text-[#64748B] hover:text-[#0F172A] transition-colors"
          aria-label="More options"
        >
          {moreOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
        </button>
      </div>

      {bookmarks.length === 0 ? (
        <p className="text-[#64748B] text-sm">
          No bookmarked problems yet. Open a problem and click the
          <span className="text-[#2563EB] font-medium">bookmark star</span>
          to save it.
        </p>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {bookmarks.map((item) => (
            <div
              key={item.id}
              className={`rounded-2xl border border-[#E2E8F0] bg-white p-4 flex flex-col items-start gap-2 hover:bg-[#F8FAFC] transition-colors`}
            >
              <div className="flex items-center gap-2">
                <Bookmark
                  className="h-4 w-4 text-[#2563EB]"
                  aria-hidden="true"
                />
                <span className="font-medium text-[#0F172A]">{item.title}</span>
              </div>
              <p className="text-xs text-[#64748B]">{item.difficulty} · {item.skill}</p>
              <p className="text-xs text-[#94A3B8]">#{item.number}</p>
            </div>
          ))}
        </div>
      )}

      {/* Logout button in the footer area */}
      {bookmarks.length > 0 && (
        <div className="mt-6 p-4 bg-[#F8FAFC] rounded-xl border border-[#E2E8F0]">
          <button
            onClick={handleLogout}
            className="w-full rounded-lg border border-[#EF4444] px-4 py-2 text-sm font-medium text-[#EF4444] hover:bg-[#F87171] transition-colors"
          >
            Log out
          </button>
          <p className="text-xs text-[#64748B] mt-1">
            Your bookmarks are saved locally. They will be cleared on logout.
          </p>
        </div>
      )}
    </main>
  );
}

// Re-export as Bookmarks for convenient importing
export { BookmarksPage as Bookmarks };
