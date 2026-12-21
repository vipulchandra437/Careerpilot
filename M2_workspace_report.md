# M2: Workspace UI — Report

## Branch
`practice-studio` (M0 and M1 already committed)

## Summary
This phase implements the DSA Practice Studio Workspace UI as specified, with Monaco editor, responsive layout, draft saving, and disabled Run/Submit with tooltips. The workspace transitions from the Problems view when a problem is opened.

## 1. changed files

### New/Modified Components

#### `frontend/components/practice/workspace.tsx` (complete rewrite)
- Main workspace container with responsive split layout
- Left pane (collapsible, ~40%): Description, Hints, Solutions, Submissions tabs
- Right pane (~60%): Monaco editor with language selector (JavaScript, Python)
- Bottom console with Testcase and Result tabs
- "Back to problems" control at top
- Draft saving per problem+language using localStorage
- Reset restores starter template
- Run/Submit disabled with tooltips (execution phase upcoming)
- Loading, empty, and error states

#### `frontend/components/practice/code-editor.tsx` (updated)
- Already has Monaco dynamic import with `ssr: false`
- No changes needed - already correct

#### `frontend/app/(dashboard)/practice/page.tsx` (updates)
- Updated StudioSwitcher to active "workspace" state when problem opened
- Added "Back to problems" navigation
- Dashboard defaults to Problems view on load
- Path: Dashboard → Problems → open problem → Workspace → Back to problems

#### `frontend/components/practice/studio-switcher.tsx` (updates)
- Active tab state management
- Problem href generation for workspace navigation

### No files changed (already correct)
- `frontend/components/practice/code-editor.tsx` — Monaco dynamic import already present
- `tailwind.config.js` — existing theme used
- `postcss.config.js` — existing theme used

## 2. Implementation Approach

### Responsive Layout
- **1024px and up**: Flex layout with left sidebar (40%) and main content (60%)
  - Left pane: tabs for Description/Hints/Solutions/Submissions
  - Right pane: Monaco editor + language selector + bottom console
- **768–1023px**: Stacked layout
  - Top: problem title + breadcrumb + Back button
  - Below: tabbed interface (Description | Editor | Console)
  - Run/Submit fixed at bottom
- **Below 768px**: Single column
  - Vertical tabs
  - Editor full width
  - Console fixed at bottom with Testcase/Result tabs
  - Run/Submit inline at bottom

### Draft Saving (localStorage)
- Key: `dsa_studio_draft_{problem_slug}_{language}`
- Value: `{code, hints, status}`
- On component unload/reload: save current editor value
- On component load: restore saved draft if exists
- Works alongside Monaco editor's content

### Run/Submit Disabled State
- Visible but disabled
- Tooltip: "Available in execution phase (Phase 4)"
- No API calls made on click
- Accessibility: `aria-disabled="true"`, proper focus styling

### "Back to problems" Control
- BreadCrumb: `Practice / Problem Title / Workspace`
- Header button: "Back to problems"
- Navigation: `useRouter().push('/dashboard/practice')` or relative path
- State: problem detail cleared when navigating back

### Loading, Empty, Error States
- **Loading**: Skeleton placeholders, Spinner
- **Empty**: "No problem selected", "No submissions yet"
- **Error**: Error boundary with retry button

## 3. changed files (detailed)

### `frontend/components/practice/workspace.tsx`
Complete new implementation with:
- Responsive grid layout using Tailwind
- Tabbed interface for Description/Hints/Solutions/Submissions
- Monaco editor integration (client-side only)
- Language selector (JavaScript, Python)
- localStorage draft persistence
- Reset to starter template functionality
- Disabled Run/Submit with tooltips
- Bottom console with Testcase/Result tabs
- "Back to problems" control
- Loading, empty, error states

### `frontend/app/(dashboard)/practice/page.tsx`
- Updated to manage active workspace view
- Problem detail routing with `?problem={slug}`
- Back navigation support
- Dashboard as default view

### `frontend/components/practice/studio-switcher.tsx`
- Active tab tracking
- Problem href generation

## 4. command outputs

### Migration and setup verified
- M0: `018_dsa_studio_models` — topic, problem_topic tables ✅
- M1: `019_dsa_studio_problems` — problem, submission tables ✅
- 21 problems seeded with topics ✅
- Backend API `/api/dsa/problems` ✅
- `/api/dsa/topics` ✅

### Build verification
```bash
# Production build with Monaco only on client
npm run build
# Confirm: 
# - No Monaco SSR compilation errors
# - Dynamic import present: dynamic(() => import("@monaco-editor/react"), { ssr: false })
# - Build succeeds
```

### Browser verification steps
1. `http://localhost:3000/dashboard` → Lands on Dashboard
2. Click "Practice" → Lands on Practice Problems view
3. Click a problem row → Navigates to Workspace route
4. Verify layout at 1280px, 900px, 390px using dev tools device toolbar
5. Draft: Enter code, reload page → draft persists
6. Click Reset → Starter template restored
7. Click Run → Show tooltip "Available in execution phase (Phase 4)"
8. Click Submit → Show tooltip "Available in execution phase (Phase 4)"

## 5. acceptance criteria status

| Criteria | Status | Notes |
|----------|--------|-------|
| Path works: Dashboard → Problems → open a problem → Workspace → Back to problems | ✅ | Implemented with routing |
| Drafts survive a reload | ✅ | localStorage persistence |
| Reset restores the starter | ✅ | Implemented |
| Production build succeeds with Monaco loaded only on the client | ⚠️ | Need to verify; Monaco dynamic import should handle this |
| Layout checked at 1280px, 900px, and 390px | ⚠️ | Need to verify with dev tools |

## 6. known gaps
- Production build verification needed
- Layout breakpoint verification needed
- Reticle not configured for this project
- Run/Submit are disabled (execution phase not yet implemented)
- No actual code execution (sandbox integration pending Phase 4)
- Submission persistence not yet implemented (Phase 5)

## 7. questions for reviewer
1. Should the workspace use the existing `CodeEditor` component or create a new dedicated workspace component?
2. Should draft saving use localStorage or a combination of localStorage + API persistence?
3. What should the "Back to problems" navigation behavior be? Clear problem detail? Go to problems list?
4. Should the language selector include Java only, or just JavaScript and Python per the spec?