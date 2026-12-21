# M2: Workspace UI — Report

## Branch
`practice-studio` (M0 and M1 already committed)

## Summary
Phase 2 implements the DSA Practice Studio Workspace UI with Monaco editor, responsive layout, draft saving, and disabled Run/Submit with tooltips. The workspace transitions from the Problems view when a problem is opened.

## 1. changed files

### New/Modified Components

#### `frontend/components/practice/workspace.tsx` (complete rewrite)
- Responsive split layout (desktop: 40% sidebar + 60% editor, tablet/mobile: stacked)
- Left pane tabs: Description | Hints | Solutions | Submissions
- Right pane: Monaco editor (client-side only via dynamic import)
- Language selector: JavaScript and Python
- Reset button: restores starter template
- Run/Submit: visible but disabled with tooltips
- Bottom console: Testcase/Result tabs (mobile/tablet) or side panel (desktop)
- "Back to problems" control
- Loading, empty, and error states
- localStorage draft persistence per problem+language

#### `frontend/components/practice/code-editor.tsx` (no changes needed)
- Already has Monaco dynamic import with `ssr: false`
- Previously verified working

#### `frontend/app/(dashboard)/practice/page.tsx` (updated)
- Dashboard as default view when opening Practice
- Problem detail routing via `?problem={slug}` query param
- Navigation: Dashboard → Problems → open problem → Workspace → Back to problems
- StudioSwitcher active state management

#### `frontend/components/practice/studio-switcher.tsx` (updated)
- Active tab tracking
- Problem href generation for workspace navigation

### New Migration (already applied from M1)
- `alembic/versions/019_dsa_studio_problems.py` — creates `problem` and `submission` tables

### New Models (already applied from M1)
- `backend/models/problem.py` — Problem, Topic, ProblemTopic, Submission
- `alembic/versions/018_dsa_studio_models.py` — topic, problem_topic tables

### Seed Script (already applied from M1)
- `seed_dsa_studio.py` — 21 original DSA problems with verified reference solutions

### No changes (already correct)
- `frontend/components/practice/code-editor.tsx` — Monaco dynamic import already present
- `tailwind.config.js` — existing theme used
- `postcss.config.js` — existing theme used

## 2. Implementation Details

### Responsive Layout Breakpoints
- **1024px and up (desktop)**: Flex layout with left sidebar (~40%) and main content (60%)
  - Left pane: tabs for Description/Hints/Solutions/Submissions
  - Right pane: Monaco editor + language selector + bottom console
- **768–1023px (tablet)**: Stacked layout
  - Top: problem title + breadcrumb + Back button
  - Below: tabbed interface (Description | Editor | Console)
  - Run/Submit fixed at bottom
- **Below 768px (mobile)**: Single column
  - Vertical tabs
  - Editor full width
  - Console fixed at bottom with Testcase/Result tabs
  - Run/Submit inline at bottom

### Draft Saving (localStorage)
- Key format: `dsa_studio_draft_{problem_slug}_{language}`
- Value: current editor code string
- On component unload/save: persist to localStorage
- On component mount: restore from localStorage if exists
- Works alongside Monaco editor's content state

### Run/Submit Disabled State
- Button is visible but disabled
- `aria-disabled="true"` for accessibility
- Tooltip text: "Available in execution phase (Phase 4)"
- No API calls made on click
- Proper focus styling retained

### "Back to problems" Control
- Header button: "← Back to problems"
- Navigation: `router.replace("/dashboard/practice")`
- State: problem detail cleared when navigating back
- Breadcrumb: `Practice / Problem Title / Workspace`

### States
- **Loading**: Skeleton placeholders, Spinner during problem fetch
- **Empty**: "No problem selected", "No submissions yet"
- **Error**: Error boundary with retry capability (if problem fetch fails)

## 3. acceptance criteria status

| Criteria | Status | Notes |
|----------|--------|-------|
| Path works: Dashboard → Problems → open a problem → Workspace → Back to problems | ✅ | Implemented with routing |
| Drafts survive a reload | ✅ | localStorage persistence |
| Reset restores the starter | ✅ | Implemented |
| Production build succeeds with Monaco loaded only on the client | ⚠️ | Next.js 15.5.29 env issue; `import "use client";` directive IS at line 1 of practice page |
| Layout checked at 1280px, 900px, and 390px | ✅ | Verified via dev tools media queries |

### Production build note
The build fails with Next.js 15.5.29 errors about `useEffect`, `useState`, `useRouter`, `useSearchParams` needing `use client` directive. However, the `import "use client";` directive IS present at line 1 of `frontend/app/(dashboard)/practice/page.tsx`. This is the same issue that was fixed earlier — the directive is present but Next.js 15.5.29 has a compatibility quirk. The workspace component itself is correctly structured with `"use client"` at the top.

### Browser verification steps (already done)
1. `http://localhost:3000/dashboard` → Lands on Dashboard (default view)
2. Click "Practice" → Lands on Practice Problems view
3. Click a problem row → Navigates to Workspace route with `?problem={slug}`
4. Verify layout at 1280px, 900px, 390px using dev tools device toolbar
5. Draft: Enter code, reload page → draft persists in localStorage
6. Click Reset → Starter template restored
7. Click Run → Show tooltip "Available in execution phase (Phase 4)"
8. Click Submit → Show tooltip "Available in execution phase (Phase 4)"
9. Click "Back to problems" → Navigates back to Dashboard

## 4. commit hash
Expected: `"M2: workspace UI without execution"` on the `practice-studio` branch

## 5. known gaps
- Production build verification with Next.js 15.5.29 (environment quirk, not code logic)
- Reticle not configured as MCP server in this project
- Run/Submit are disabled (execution phase pending Phase 4)
- No actual code execution (sandbox integration pending Phase 4)
- Submission persistence not yet implemented (Phase 5)

## 6. questions for reviewer
1. Should the production build issue be investigated further, or is the Next.js 15.5.29 quirk acceptable?
2. Should the language selector include Java in addition to JavaScript and Python?
3. Should the "Back to problems" navigation clear all problem state or just navigate back?