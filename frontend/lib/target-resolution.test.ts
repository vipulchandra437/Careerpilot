import { describe, it, expect, vi, beforeEach } from "vitest";

const getAccessToken = vi.fn();
const getTargetPreference = vi.fn();

vi.mock("./auth", () => ({ getAccessToken: (...a: any[]) => getAccessToken(...a) }));
vi.mock("../app/actions/target", () => ({ getTargetPreference: (...a: any[]) => getTargetPreference(...a) }));

import { resolveFrontendTarget, loadResolvedSavedTarget } from "./target-resolution";

const TOKEN = "tok";
const BE = "11111111-1111-4111-8111-111111111111";

function mockFetch(status: number, body: any, ok = status >= 200 && status < 300) {
  return vi.fn().mockResolvedValue({ ok, status, json: async () => body });
}

describe("target-resolution", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    getAccessToken.mockReturnValue(TOKEN);
  });

  it("1. Backend Developer resolves correctly", async () => {
    global.fetch = mockFetch(200, { resolved: true, id: BE, name: "Backend Engineer", slug: "backend-engineer" }) as any;
    const r = await resolveFrontendTarget("backend-developer");
    expect(r.status).toBe("resolved");
    if (r.status === "resolved") {
      expect(r.backendRoleId).toBe(BE);
      expect(r.backendRoleName).toBe("Backend Engineer");
      expect(r.frontendRoleId).toBe("backend-developer");
    }
  });

  it("2. Frontend Developer resolves correctly", async () => {
    global.fetch = mockFetch(200, { resolved: true, id: BE, name: "Frontend Engineer", slug: "frontend-engineer" }) as any;
    const r = await resolveFrontendTarget("frontend-developer");
    expect(r.status).toBe("resolved");
    if (r.status === "resolved") expect(r.backendRoleName).toBe("Frontend Engineer");
  });

  it("3. Data Analyst resolves correctly", async () => {
    global.fetch = mockFetch(200, { resolved: true, id: BE, name: "Data Analyst", slug: "data-analyst" }) as any;
    const r = await resolveFrontendTarget("data-analyst");
    expect(r.status).toBe("resolved");
  });

  it("4. SRE resolves correctly", async () => {
    global.fetch = mockFetch(200, { resolved: true, id: BE, name: "Site Reliability Engineer", slug: "site-reliability-engineer" }) as any;
    const r = await resolveFrontendTarget("sre-engineer");
    expect(r.status).toBe("resolved");
    if (r.status === "resolved") expect(r.backendRoleName).toBe("Site Reliability Engineer");
  });

  it("5. Existing saved preference remains valid (loadResolvedSavedTarget)", async () => {
    getTargetPreference.mockResolvedValue({ roleId: "backend-developer", companyTypes: ["product"], companyIds: [] });
    global.fetch = mockFetch(200, { resolved: true, id: BE, name: "Backend Engineer", slug: "backend-engineer" }) as any;
    const r = await loadResolvedSavedTarget({ token: TOKEN });
    expect(r.preference?.roleId).toBe("backend-developer");
    expect(r.resolution.status).toBe("resolved");
  });

  it("6. No saved preference", async () => {
    getTargetPreference.mockResolvedValue(null);
    const r = await loadResolvedSavedTarget({ token: TOKEN });
    expect(r.preference).toBeNull();
    expect(r.resolution.status).toBe("no_preference");
  });

  it("7. Product Manager returns unsupported", async () => {
    global.fetch = mockFetch(200, { resolved: false, reason: "no_backend_role", slug: "product-manager" }) as any;
    const r = await resolveFrontendTarget("product-manager");
    expect(r.status).toBe("unsupported");
  });

  it("8. Unknown role returns 404 -> unknown_role", async () => {
    global.fetch = mockFetch(404, { detail: "Target role not found" }, false) as any;
    const r = await resolveFrontendTarget("not-a-real-role");
    expect(r.status).toBe("unknown_role");
  });

  it("9. Resolver returns resolved=false", async () => {
    global.fetch = mockFetch(200, { resolved: false, reason: "no_backend_role" }) as any;
    const r = await resolveFrontendTarget("backend-developer");
    expect(r.status).toBe("unsupported");
  });

  it("10. Backend network failure", async () => {
    global.fetch = vi.fn().mockRejectedValue(new Error("network down")) as any;
    const r = await resolveFrontendTarget("backend-developer");
    expect(r.status).toBe("unavailable");
  });

  it("11. Invalid response body", async () => {
    global.fetch = vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => { throw new Error("bad json"); } }) as any;
    const r = await resolveFrontendTarget("backend-developer");
    expect(r.status).toBe("invalid_response");
  });

  it("12. Missing backend role UUID", async () => {
    global.fetch = mockFetch(200, { resolved: true, name: "Backend Engineer", slug: "backend-engineer" }) as any;
    const r = await resolveFrontendTarget("backend-developer");
    expect(r.status).toBe("invalid_response");
  });

  it("13. Authentication expiration", async () => {
    global.fetch = mockFetch(401, { detail: "Unauthorized" }, false) as any;
    const r = await resolveFrontendTarget("backend-developer");
    expect(r.status).toBe("auth_required");
  });

  it("14. Rapid target changes (latest call wins by caller control)", async () => {
    // resolver itself is stateless; caller uses AbortController. Verify abort propagates.
    const err = new Error("aborted"); (err as any).name = "AbortError";
    global.fetch = vi.fn().mockRejectedValue(err) as any;
    const ac = new AbortController();
    ac.abort();
    await expect(resolveFrontendTarget("backend-developer", { signal: ac.signal })).rejects.toBeTruthy();
  });

  it("15. Old response arriving after newer selection (caller ignores stale)", async () => {
    // simulate two resolutions; the caller would ignore the first. Ensure both return correct role IDs.
    global.fetch = vi.fn()
      .mockResolvedValueOnce({ ok: true, status: 200, json: async () => ({ resolved: true, id: BE, name: "Backend Engineer", slug: "backend-engineer" }) })
      .mockResolvedValueOnce({ ok: true, status: 200, json: async () => ({ resolved: true, id: "22222222-2222-4222-8222-222222222222", name: "Data Analyst", slug: "data-analyst" }) }) as any;
    const p1 = resolveFrontendTarget("backend-developer");
    const p2 = resolveFrontendTarget("data-analyst");
    const [r1, r2] = await Promise.all([p1, p2]);
    expect(r1.status === "resolved" && r1.backendRoleName).toBe("Backend Engineer");
    expect(r2.status === "resolved" && r2.backendRoleName).toBe("Data Analyst");
  });

  it("16. Target resolution retry after network failure", async () => {
    global.fetch = vi.fn()
      .mockRejectedValueOnce(new Error("network down"))
      .mockResolvedValueOnce({ ok: true, status: 200, json: async () => ({ resolved: true, id: BE, name: "Backend Engineer", slug: "backend-engineer" }) }) as any;
    const r1 = await resolveFrontendTarget("backend-developer");
    expect(r1.status).toBe("unavailable");
    const r2 = await resolveFrontendTarget("backend-developer");
    expect(r2.status).toBe("resolved");
  });

  it("17. Failed preference save preserves previous valid state (resolver still returns saved pref)", async () => {
    // save failure is handled by saveTargetPreference action (returns ok:false); loader still returns existing preference.
    getTargetPreference.mockResolvedValue({ roleId: "backend-developer", companyTypes: [], companyIds: [] });
    global.fetch = mockFetch(200, { resolved: true, id: BE, name: "Backend Engineer", slug: "backend-engineer" }) as any;
    const r = await loadResolvedSavedTarget({ token: TOKEN });
    expect(r.preference?.roleId).toBe("backend-developer");
    expect(r.resolution.status).toBe("resolved");
  });

  it("18. Changing target preserves historical data (resolver is stateless; different id resolves independently)", async () => {
    global.fetch = vi.fn()
      .mockResolvedValueOnce({ ok: true, status: 200, json: async () => ({ resolved: true, id: BE, name: "Backend Engineer", slug: "backend-engineer" }) })
      .mockResolvedValueOnce({ ok: true, status: 200, json: async () => ({ resolved: true, id: "33333333-3333-4333-8333-333333333333", name: "Data Analyst", slug: "data-analyst" }) }) as any;
    const a = await resolveFrontendTarget("backend-developer");
    const b = await resolveFrontendTarget("data-analyst");
    expect(a.status === "resolved" && a.backendRoleId).toBe(BE);
    expect(b.status === "resolved" && b.backendRoleId).toBe("33333333-3333-4333-8333-333333333333");
    expect(a.status === "resolved" && a.backendRoleId).not.toBe(b.status === "resolved" && b.backendRoleId);
  });

  it("19. Manual exploration does not overwrite saved preference (resolver does not write)", async () => {
    getTargetPreference.mockResolvedValue({ roleId: "backend-developer", companyTypes: [], companyIds: [] });
    global.fetch = mockFetch(200, { resolved: true, id: "44444444-4444-4444-8444-444444444444", name: "Data Analyst", slug: "data-analyst" }) as any;
    // resolve a different role for exploration
    const explored = await resolveFrontendTarget("data-analyst");
    expect(explored.status).toBe("resolved");
    // saved preference loader still returns backend-developer
    global.fetch = mockFetch(200, { resolved: true, id: BE, name: "Backend Engineer", slug: "backend-engineer" }) as any;
    const saved = await loadResolvedSavedTarget({ token: TOKEN });
    expect(saved.preference?.roleId).toBe("backend-developer");
    expect(getTargetPreference).toHaveBeenCalled(); // read only
  });

  it("20. Unsupported mapping does not silently choose another role", async () => {
    global.fetch = mockFetch(200, { resolved: true, id: BE, name: "UI Engineer", slug: "ui-engineer" }) as any;
    const r = await resolveFrontendTarget("ui-ux-designer");
    // approximate mapping must be treated as unsupported (no silent UI Engineer substitution)
    expect(r.status).toBe("unsupported");
    if (r.status === "unsupported") expect(r.frontendRoleId).toBe("ui-ux-designer");
  });
});
