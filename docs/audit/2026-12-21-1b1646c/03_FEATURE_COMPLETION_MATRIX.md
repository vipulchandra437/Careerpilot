# 03 Feature Completion Matrix

Legend: VERIFIED WORKING / PARTIALLY WORKING / IMPLEMENTED BUT UNVERIFIED / BROKEN / MISSING / INTENTIONALLY DEFERRED. Evidence from local tests/build + isolated sandbox smoke (2026-12-21) unless noted.

| Feature | Frontend | Backend | Database | Integration | Test status | Overall | Remaining work |
|---|---|---|---|---|---|---|---|
| Landing page | Present (Next page) | N/A | N/A | Built | Build pass | IMPLEMENTED BUT UNVERIFIED | Visual/copy audit vs scope |
| Signup | Present | Present | User table | Works in sandbox | pytest + API smoke | VERIFIED WORKING | Full browser E2E |
| Login | Present | Present | User/token | Works in sandbox | pytest + API smoke | VERIFIED WORKING | Expired/refresh E2E |
| Password recovery | Route exists | Partial/unknown | unknown | Not E2E | UNVERIFIED | IMPLEMENTED BUT UNVERIFIED | End-to-end test |
| Onboarding/profile setup | Profile page exists | Profile endpoints | ProfileSnapshot | Save/snapshot works | API smoke | PARTIALLY WORKING | UI sends skills/projects; full UX |
| Student dashboard | Present | readiness/actions use Prisma+API | Prisma + SQL | Degrades when Prisma misconfigured | partial | PARTIALLY WORKING | Env alignment, real-data E2E |
| Profile management | Present | PUT/GET snapshot | ProfileSnapshot | Works in sandbox | API smoke | VERIFIED WORKING | avatar/upload E2E |
| Resume upload/parse | Present | endpoint/services exist | resume_data JSON | Not live E2E | unit/service tests exist | IMPLEMENTED BUT UNVERIFIED | real file parsing smoke |
| Resume analysis | Present | endpoint exists | snapshot | Not live E2E | partial | IMPLEMENTED BUT UNVERIFIED | LLM/file E2E |
| Resume builder | Present | builder endpoints exist | snapshot | Not live E2E | UNVERIFIED | IMPLEMENTED BUT UNVERIFIED | export/preview E2E |
| GitHub integration | Present | OAuth/connect endpoints | github_data | Not live E2E | UNVERIFIED | IMPLEMENTED BUT UNVERIFIED | real OAuth smoke |
| LinkedIn integration | Present | paste/import endpoints | linkedin_data | Not live E2E | UNVERIFIED | IMPLEMENTED BUT UNVERIFIED | real import smoke |
| Career target selection | Present | roles/target data | target roles/prefs | roles list works | API smoke | PARTIALLY WORKING | full UI E2E |
| Skill gap analysis | Present | analyze/report endpoints | GapReport | Works in sandbox | API smoke | VERIFIED WORKING | UI stale-report prompt, richer match display |
| Personalized roadmap | Present | generate/get/regenerate | Roadmap/Milestones | Works in sandbox (5 milestones) | API smoke | VERIFIED WORKING | real LLM quality, regen UI poll E2E |
| Coding practice | Present | challenges endpoints | Challenge/Submission | list works | partial | PARTIALLY WORKING | run/submit full E2E |
| DSA Studio | Present | DSA endpoints | Problem/Topic/Submission | list works (4166 problems) | partial | PARTIALLY WORKING | run/submit/editor E2E |
| Code editor | Present | sandbox/Judge0 | n/a | not E2E | UNVERIFIED | IMPLEMENTED BUT UNVERIFIED | sandbox integration smoke |
| Code execution/submission | Present | sandbox routes | submissions | not E2E | UNVERIFIED | IMPLEMENTED BUT UNVERIFIED | Judge0/sandbox staging test |
| AI mentor | Present | mentor endpoints | mentor messages/conversations | Works in sandbox | API smoke | VERIFIED WORKING | long-context/LLM quality |
| Mock interviews (text) | Present | interview endpoints | interview tables | start/list/end work; follow-up LLM-dependent | API smoke | PARTIALLY WORKING | follow-up fallback/degraded mode |
| Voice interviews | Present | Next route + LLM chain | Prisma interview | not live E2E | UNVERIFIED | IMPLEMENTED BUT UNVERIFIED | provider/staging smoke |
| Interview reports/feedback | Present | feedback endpoints | feedback tables | not fully E2E | UNVERIFIED | IMPLEMENTED BUT UNVERIFIED | generate/view E2E |
| Communication feedback | API/UI elements | feedback service | feedback tables | not E2E | UNVERIFIED | IMPLEMENTED BUT UNVERIFIED | transcript-based E2E |
| Progress tracking | Dashboard/practice | endpoints/actions | SQL+Prisma | partial | partial | PARTIALLY WORKING | source-of-truth clarity |
| Readiness scoring | Dashboard | readiness endpoint/action | Prisma/derived | partial/env-dependent | partial | PARTIALLY WORKING | env alignment + E2E |
| Admin dashboard | Present | admin endpoints | users/roles/usage | not E2E as admin | UNVERIFIED | IMPLEMENTED BUT UNVERIFIED | admin/non-admin smoke |
| Settings | limited/profile | profile endpoints | profile | partial | UNVERIFIED | PARTIALLY WORKING | account settings scope |
| Privacy/terms | Present | static pages | n/a | build pass | build pass | VERIFIED WORKING (render) | legal copy review |
| Auth guard/IDOR | UI redirects | deps checks | users/resources | invalid token/unauth/IDOR blocked | API smoke | PARTIALLY WORKING | full role matrix tests |