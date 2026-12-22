# 05 Git and Branch Report

## Baseline

- Branch: `main`
- Commit: `1b1646c` (“Add project skills, reports, and production checklist”)
- Working tree: clean except untracked `.reticle/issues.json` and local frontend tool dirs (`frontend/.claude/.codex/.gemini/.github/.windsurf`). No source changes made by audit.

## Branches observed

Local:
- `main`
- `merge-careerpilot`
- `practice-studio`

Remote:
- `origin/main`, `origin/master`, `origin/master1`
- `origin/app-theme`, `origin/hero-login`
- `origin/merge-careerpilot`, `origin/practice-studio`, `origin/practice-ui`
- `origin/welcome-clean`, `origin/welcome-page`
- `origin/copilot/fix-frontend-job-failure`

## Divergence (evidence)

- `git rev-list --left-right --count main...origin/master` => `159 20` (main ahead 159, master ahead 20)
- `git rev-list --left-right --count main...origin/master1` => `159 20`

(Other branches not fully diffed; counts indicate long-lived divergence.)

## Comparison matrix (high level)

| Branch | Exists | Relationship to main | Risk | Notes |
|---|---:|---|---|---|
| origin/main | yes | same line | low | default remote |
| origin/master | yes | diverged (159/20) | high | possible old Vite/alternate history |
| origin/master1 | yes | diverged (159/20) | high | appears similar divergence to master |
| origin/welcome-clean/page | yes | unverified | medium | may contain landing/welcome work absent from main |
| origin/practice-studio/ui | yes | unverified | medium | may contain practice UI work |
| origin/app-theme/hero-login | yes | unverified | medium | theme/login variants |
| origin/copilot/fix-frontend-job-failure | yes | unverified | low/medium | targeted fix branch |
| merge-careerpilot/practice-studio local | yes | unverified | medium | local stale branches |

## Missing/duplicate/obsolete candidates

- `master` and `master1` likely duplicate legacy lines (same divergence count) — needs owner confirmation.
- Welcome/practice/theme branches may contain features absent from main (per prior audit claim) — UNVERIFIED by full diff in this pass.

## Risks

- Feature loss if branches deleted without review.
- Merge conflicts due to long divergence.
- Confusion about canonical branch (main is active).

## Recommended safe consolidation strategy

1. Do not delete/merge branches during audit/fix windows.
2. Create a branch inventory spreadsheet with owner, last commit date, unique commits, and feature summary.
3. For each non-main branch: `git log --oneline main..branch` and `branch..main` (read-only) and capture diff summary.
4. Cherry-pick only verified needed commits into a review branch from `main`.
5. Archive stale branches after owner sign-off.
6. Protect `main` with CI (ruff/pytest/frontend build).
