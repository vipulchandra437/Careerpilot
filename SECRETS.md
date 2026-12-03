# Secrets and Environment

Production secret values live in Vercel encrypted environment variables with type **Secret**. They are not stored in this repository. Vercel is the secrets manager for this deployment; there is no separate Vault, AWS Secrets Manager, Doppler, or SOPS integration.

Local values live in `.env` and `frontend/.env.local`, both gitignored. `.env.example` and `frontend/.env.example` are the canonical lists of app-owned variables.

## Scope

| Project | Example secret names |
|---|---|
| `careerpilot-api` | `DATABASE_URL`, `JWT_SECRET_KEY`, `GITHUB_TOKEN_ENCRYPTION_KEY`, `GITHUB_CLIENT_SECRET`, `OPENROUTER_API_KEY`, `S3_SECRET_KEY`, `JUDGE0_AUTH_HEADERS` |
| `careerpilot` | `INTERVIEW_DATABASE_URL`, `JWT_SECRET_KEY`, `GROQ_API_KEY`, `GEMINI_API_KEY`, `OPENROUTER_API_KEY` |

`JWT_SECRET_KEY` must be the same in both projects. Rotate both together.

## Version registry

This table is the logical version history. Vercel's environment-variable history is the audit trail. Never put secret values here.

| Secret | Scope | Current version | Last changed | Rotate when |
|---|---|---|---|---|
| `JWT_SECRET_KEY` | both Vercel projects | v2 | 2026-11-26 | 90 days, staff change, or suspected exposure |
| `GITHUB_TOKEN_ENCRYPTION_KEY` | `careerpilot-api` | v1 | 2026-11-24 | 90 days or suspected exposure |
| `OPENROUTER_API_KEY` | both Vercel projects | v1 | 2026-11 (Vercel record) | 90 days or provider incident |
| `GROQ_API_KEY` / `GEMINI_API_KEY` | `careerpilot` | v1 | 2026-10 (Vercel record) | 90 days or provider incident |
| `DATABASE_URL` | `careerpilot-api` | v1 | Neon-managed | Neon credential rotation |
| `INTERVIEW_DATABASE_URL` | `careerpilot` | v1 | Neon-managed | Neon credential rotation |
| `S3_ACCESS_KEY` / `S3_SECRET_KEY` | `careerpilot-api` | v1 | 2026-11 (Vercel record) | 90 days or storage incident |
| `GITHUB_CLIENT_SECRET` | `careerpilot-api` | v1 | 2026-11 (Vercel record) | GitHub app rotation |
| `JUDGE0_AUTH_HEADERS` | `careerpilot-api` | v1 | 2026-11 (Vercel record) | Judge0 token rotation |

## Rotation

1. Create the replacement credential at the provider.
2. Update every affected Vercel project in one change. For `JWT_SECRET_KEY`, update both projects.
3. Redeploy the affected project and smoke-test login, `/api/health`, and one authenticated request.
4. Revoke the old credential.
5. Increment the version in this table, record the date, and add a `MEMORY.md` update-log entry.

Do not rotate only one side of `JWT_SECRET_KEY`: FastAPI signs the token and Next.js verifies it.

## Startup validation

`backend/config.py` validates core secrets whenever `VERCEL_ENV=production`: JWT secret, GitHub encryption key, non-SQLite database, and OpenRouter key. `frontend/instrumentation.ts` validates `BACKEND_API_URL`, `INTERVIEW_DATABASE_URL`, and `JWT_SECRET_KEY` when the Next.js server starts in production. The stricter S3/Judge0 checks still require `ENVIRONMENT=production`, which stays off until the HTTPS S3 endpoint and self-hosted Judge0 are ready (MEMORY.md P8-2).
