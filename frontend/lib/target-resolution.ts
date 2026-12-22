import { getAccessToken } from "./auth";
import { getTargetPreference } from "../app/actions/target";
import { ROLES } from "./targets";

export type TargetResolution =
  | { status: "resolved"; frontendRoleId: string; frontendRoleTitle: string; backendRoleId: string; backendRoleName: string; backendSlug: string }
  | { status: "no_preference" }
  | { status: "unsupported"; frontendRoleId: string; frontendRoleTitle: string; reason: "no_backend_role" }
  | { status: "unknown_role"; frontendRoleId: string }
  | { status: "auth_required" }
  | { status: "unavailable"; frontendRoleId?: string; message: string }
  | { status: "invalid_response"; frontendRoleId: string; message: string };

type ResolveApi =
  | { resolved: true; id: string; name: string; slug: string; requested_slug?: string }
  | { resolved: false; reason?: string; slug?: string };

function roleTitle(id: string): string {
  return ROLES.find((r) => r.id === id)?.title ?? id;
}

function isUuid(v: unknown): v is string {
  return typeof v === "string" && /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(v);
}

// Frontend targets that must not silently map to a semantically different backend role.
const APPROXIMATE_UNSUPPORTED = new Set(["ui-ux-designer"]);

/** Resolve a frontend static role ID to a backend TargetRoleProfile UUID. */
export async function resolveFrontendTarget(
  frontendRoleId: string,
  opts?: { token?: string | null; signal?: AbortSignal }
): Promise<TargetResolution> {
  const token = opts?.token ?? getAccessToken();
  if (!token) return { status: "auth_required" };
  if (!frontendRoleId || typeof frontendRoleId !== "string") return { status: "unknown_role", frontendRoleId: String(frontendRoleId ?? "") };

  let res: Response;
  try {
    res = await fetch(`/api/gap/roles/resolve?slug=${encodeURIComponent(frontendRoleId)}`, {
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store",
      signal: opts?.signal,
    });
  } catch (e: any) {
    if (e?.name === "AbortError") throw e;
    return { status: "unavailable", frontendRoleId, message: "Could not reach the server. Please try again." };
  }

  if (res.status === 401) return { status: "auth_required" };
  if (res.status === 404) return { status: "unknown_role", frontendRoleId };
  if (!res.ok) return { status: "unavailable", frontendRoleId, message: "Could not resolve the selected career target right now." };

  let body: ResolveApi;
  try {
    body = (await res.json()) as ResolveApi;
  } catch {
    return { status: "invalid_response", frontendRoleId, message: "Unexpected response while resolving career target." };
  }

  if (!body || body.resolved !== true) {
    return { status: "unsupported", frontendRoleId, frontendRoleTitle: roleTitle(frontendRoleId), reason: "no_backend_role" };
  }
  if (APPROXIMATE_UNSUPPORTED.has(frontendRoleId)) {
    return { status: "unsupported", frontendRoleId, frontendRoleTitle: roleTitle(frontendRoleId), reason: "no_backend_role" };
  }
  if (!isUuid(body.id) || typeof body.name !== "string" || !body.name) {
    return { status: "invalid_response", frontendRoleId, message: "Career target resolution response was incomplete." };
  }
  return {
    status: "resolved",
    frontendRoleId,
    frontendRoleTitle: roleTitle(frontendRoleId),
    backendRoleId: body.id,
    backendRoleName: body.name,
    backendSlug: typeof body.slug === "string" ? body.slug : frontendRoleId,
  };
}

/** Load saved Prisma preference and resolve it to backend role UUID. */
export async function loadResolvedSavedTarget(opts?: { token?: string | null; signal?: AbortSignal }): Promise<
  | { preference: { roleId: string; companyTypes: string[]; companyIds: string[] }; resolution: TargetResolution }
  | { preference: null; resolution: TargetResolution }
> {
  const token = opts?.token ?? getAccessToken();
  if (!token) return { preference: null, resolution: { status: "auth_required" } };
  let pref;
  try {
    pref = await getTargetPreference(token);
  } catch {
    return { preference: null, resolution: { status: "unavailable", message: "Could not load saved career target." } };
  }
  if (!pref) return { preference: null, resolution: { status: "no_preference" } };
  const resolution = await resolveFrontendTarget(pref.roleId, { token, signal: opts?.signal });
  return { preference: pref, resolution };
}
