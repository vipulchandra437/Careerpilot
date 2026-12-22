# Business Logic Matrix (Stage 4, local)

| Feature | User action | Expected rule | Frontend | API | Service | DB/model | Result | Evidence | Remaining |
|---|---|---|---|---|---|---|---|---|---|
| Profile manual skills | Save skills/profile | Skills persist, used by gap/merge | profile page | `PUT /api/profile/personal` | `profile_merge.compute_merge` | ProfileSnapshot.profile_data/resume_data | Pass | `test_profile_data_integrity.py` | UI skills/projects fields limited (UX-002) |
| Gap analysis | Analyze role | Uses merged profile incl. manual skills; missing not falsely present | gap page | `POST /api/gap/analyze` | `gap_engine.run_gap_analysis` | GapReport/TargetRoleProfile | Pass (mocked) | profile integrity + journey tests | live AI reasoning unverified |
| Roadmap generate | Generate from gap | Creates roadmap or deterministic fallback; failure marked terminal | roadmap page | `POST /api/roadmap/generate` | `roadmap.run_roadmap_generation` | Roadmap/RoadmapMilestone | Pass | existing roadmap tests + journey smoke | no browser E2E |
| Roadmap poll/regenerate | Regenerate/poll | Old same-version ready/failed not treated as new completion; failure shows error | roadmap page | `GET/POST /api/roadmap/*` | `mark_generation_failed` bumps version | Roadmap | Pass (logic tests) | `roadmap-polling.test.ts` | timeout path browser E2E |
| Challenge run | Run code | No submission/milestone completion | practice | `POST /api/challenges/{id}/run` | `check_solution` | none | Pass (code review) | route has no submit/milestone | live sandbox |
| Challenge submit | Submit code | Passed graded submission records attempt/progress; failed does not complete | practice | `POST /api/challenges/{id}/submit` | `submit_solution` | ChallengeAttempt/ChallengeProgress/UserProblemProgress | Pass (code review/existing tests) | coding_challenges tests | live sandbox |
| Roadmap milestone link | Pass linked challenge | Only matching owned milestone marked done | practice/roadmap | submit + milestone id | `_mark_milestone_challenge_done` | RoadmapMilestone | Pass (code review) | route validates ownership/skill | integration E2E |
| Mentor chat | Send message on provider failure | User message persisted; clear error; retry no duplicate | mentor page | `POST /api/mentor/messages` | `mentor.send_message` | MentorConversation/Message | Pass | `test_mentor.py`, `test_student_journey.py` | voice mentor N/A |
| Readiness | View readiness | Bounded score from available profile/gap/practice evidence | readiness API/page | `/api/readiness` (Next) | frontend readiness lib | Prisma/derived | Partial | `readiness.test.ts` exists | cross-surface consistency unverified |


## Stage 4.2 M3 note
- Dashboard roadmap progress now sourced from FastAPI progress-summary roadmap milestones (target-specific when resolved).
- Coding dashboard stat uses `unique_solved_challenges` / `attempt_count` (not raw passed attempts as unique solved).
- Unsupported selected target: global summary may be fetched but roadmap progress is not shown as current-target progress.
- Readiness weights unchanged (interview 60 / resume 40); progress metrics displayed independently.
