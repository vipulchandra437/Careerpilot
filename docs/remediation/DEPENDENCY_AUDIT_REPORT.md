# Dependency Audit Report (local, not committed/pushed)

## Backend (`pip-audit -r backend/requirements.txt`)

### Before
- python-jose 3.5.0 — PYSEC-2026-4298 (no fix version reported)
- ecdsa 0.19.2 — PYSEC-2026-1325 (no fix version reported; duplicate report line)
- pillow 13.0.0 — CVE-2026-137940 / GHSA-rr9w-vmjp-9cg9 (no fix version reported)
- Result: 4 findings / 3 packages (exit 1)

### Pillow verification (final pass)
- Advisory: https://github.com/python-pillow/Pillow/security/advisories/GHSA-rr9w-vmjp-9cg9 (CVE-2026-137940), patched version stated as 13.1.0.
- `python -m pip index versions Pillow` (2026-12-22): latest available 13.0.0; 13.1.0 not present on PyPI index.
- No official compatible stable patched release available at verification time; no upgrade applied. No suppression/ignore.

### Changes
- Replaced `python-jose[cryptography]>=3.3.0` with `PyJWT[crypto]>=2.8.0` in `backend/requirements.txt`.
- Updated `backend/auth.py` to use `import jwt` / `jwt.PyJWTError` (same HS256 encode/decode/exp behavior, same token claims).
- Updated `backend/tests/test_auth_hardening.py` import.
- Removed transitive `python-jose`, `ecdsa`, `rsa` from venv (no longer required).

### After
- PyJWT 2.15.1 installed.
- python-jose/ecdsa/rsa removed.
- pillow 13.0.0 remains.
- Result: **1 finding / 1 package** (exit 1) — Pillow only.

### Pillow blocker (unfixed)
- CVE-2026-137940 (ImageMath INT32_MIN div/mod overflow in mode-I images; narrow trigger).
- Latest available pillow: 13.0.0 (no fix version). Transitive via `reportlab>=4.0.0` (used by `backend/services/resume_builder.py`).
- No safe upgrade available; removing reportlab would break resume export. Not suppressed.
- Audit failure retained for this finding.

## Frontend (`npm audit --omit=dev --audit-level=high`)

### Before
- deepmerge-ts <8.0.0 (7.1.5 installed) — GHSA-ggr8-5vv4-36mx high (stack exhaustion)
- effect <=3.22.0 (3.21.0 installed) — GHSA-7589-6fvf-x4pw high (ReDoS)
- semver 7.0.0-7.8.5 (7.8.5 installed) — GHSA-rfgr-cjwv-66j6 moderate (ReDoS)
- Chain: prisma@6.19.3 -> @prisma/config@6.19.3 -> deepmerge-ts/effect
- Result: 5 vulnerabilities (1 moderate, 4 high) (exit 1)

### Changes
- Added npm overrides in `frontend/package.json`: `deepmerge-ts:^8.0.3`, `effect:^3.22.1` (resolved 3.22.6), `semver:^7.8.6`.
- Regenerated `frontend/package-lock.json` via `npm install`.
- Did NOT upgrade Prisma to 7.x (breaking). Prisma stays 6.19.3.

### After
- deepmerge-ts 8.0.3, effect 3.22.6, semver 7.8.6.
- `npm audit --omit=dev --audit-level=high`: **found 0 vulnerabilities** (exit 0).
- Prisma client generate PASS (`prisma generate --schema prisma/schema.prisma`).

## Compatibility
- Auth (PyJWT): HS256 unchanged, same claims/exp/token_version behavior, access/refresh/github-oauth state tokens unchanged; auth hardening tests PASS (7). No weakening.
- Prisma: CLI/client still 6.19.3; generate/build/tests pass.
- pip check: no broken requirements.
