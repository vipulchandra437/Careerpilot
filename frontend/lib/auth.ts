// Shared browser-side auth helpers (kept deliberately small — the source of
// truth for authorization is the SERVER, RULES §2; these only gate UI and
// redirect, never trust the client for real security).

export function getAccessToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem("access_token");
}

export function getRefreshToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem("refresh_token");
}

export function clearTokens(): void {
  if (typeof window === "undefined") return;
  localStorage.removeItem("access_token");
  localStorage.removeItem("refresh_token");
}

const RETURN_TO_KEY = "auth_return_to";

function safeReturnTo(path: string | null | undefined): string | null {
  if (!path || !path.startsWith("/") || path.startsWith("//")) return null;
  if (path.startsWith("/login") || path.startsWith("/signup") || path.startsWith("/forgot-password")) return null;
  return path;
}

/**
 * Drop the expired access token but KEEP the refresh token: /login?reason=expired
 * exchanges it for a fresh pair, so deleting it here forced a manual re-login
 * every 30 minutes.
 */
export function redirectExpired(redirect: (path: string) => void): void {
  if (typeof window !== "undefined") {
    localStorage.removeItem("access_token");
    const current = `${window.location.pathname}${window.location.search}`;
    const safe = safeReturnTo(current);
    if (safe) sessionStorage.setItem(RETURN_TO_KEY, safe);
  }
  redirect("/login?reason=expired");
}

export function consumeReturnTo(): string | null {
  if (typeof window === "undefined") return null;
  const value = safeReturnTo(sessionStorage.getItem(RETURN_TO_KEY));
  sessionStorage.removeItem(RETURN_TO_KEY);
  return value;
}

/** Exchange the stored refresh token for a fresh token pair. */
export async function refreshTokens(): Promise<boolean> {
  const refreshToken = getRefreshToken();
  if (!refreshToken || typeof window === "undefined") return false;
  try {
    const res = await fetch("/api/auth/refresh", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: refreshToken }),
    });
    if (!res.ok) {
      // Dead refresh token: clear it so the next expired redirect doesn't retry forever.
      if (res.status === 401 || res.status === 403) clearTokens();
      return false;
    }
    const data = await res.json();
    if (!data?.access_token || !data?.refresh_token) return false;
    localStorage.setItem("access_token", data.access_token);
    localStorage.setItem("refresh_token", data.refresh_token);
    return true;
  } catch {
    return false;
  }
}

/** Decode a JWT payload without verifying (verification is server-side). */
export function decodeToken<T = Record<string, unknown>>(token: string): T | null {
  try {
    const payload = token.split(".")[1];
    if (!payload) return null;
    const normalized = payload.replace(/-/g, "+").replace(/_/g, "/");
    const json = decodeURIComponent(
      atob(normalized)
        .split("")
        .map((c) => "%" + ("00" + c.charCodeAt(0).toString(16)).slice(-2))
        .join("")
    );
    return JSON.parse(json) as T;
  } catch {
    return null;
  }
}

export function getRole(): string | null {
  const token = getAccessToken();
  if (!token) return null;
  const payload = decodeToken<{ role?: string }>(token);
  return payload?.role ?? null;
}

export function isAdmin(): boolean {
  return getRole() === "admin";
}

/** Standard auth headers for API calls. */
export function authHeaders(extra?: Record<string, string>): Record<string, string> {
  const token = getAccessToken();
  return {
    "Content-Type": "application/json",
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
    ...extra,
  };
}
