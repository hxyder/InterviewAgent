# ShadowTwin Console Design Spec

## Product North Star

ShadowTwin is not being reskinned. Every Console page must support the same product loop:

User input -> AI extraction -> user confirmation -> database -> JD/Profile matching -> answer context -> practice -> review -> Profile enrichment.

The UI should feel like a polished light AI SaaS desktop app: calm, dense, trustworthy, and evidence-aware. It should not look like a default form, a marketing landing page, or a set of disconnected demo cards.

## Navigation Decision Lock

- The Console uses one global navigation system only.
- Global navigation = top navigation tabs.
- Do not reintroduce a global left rail.
- Page-level side panels are allowed only for page-specific content:
  - Profile facts, sources, pending confirmations.
  - Saved JD list and JD signals.
  - Practice setup, question bank, and feedback.
  - Review session filters and evidence.
  - System diagnostics.
- If a left panel exists, it must live inside the page workspace, not inside the global app shell.

## Required Design Deliverables

Create or update these files before major page work:

- `docs/DESIGN_SPEC.md`
- `docs/DATA_CONTRACT.md`
- `docs/ANSWER_CONTEXT_PACK.md`
- `AGENTS.md`
- `apps/desktop/src/styles/tokens.css`
- `apps/desktop/src/styles/components.css`

All shared visual decisions must use CSS variables from `tokens.css`. Page-specific hardcoded color, radius, shadow, or spacing is allowed only when documented and justified.

## Design Tokens

Use these tokens as the canonical visual system:

```css
:root {
  --st-canvas: #f8fafc;
  --st-canvas-wash: #fcf8ff;
  --st-surface: #ffffff;
  --st-surface-soft: #fbfcff;
  --st-surface-muted: #f5f7fb;
  --st-border: rgba(15, 23, 42, 0.10);
  --st-border-strong: #dfe4ee;

  --st-primary: #4f46e5;
  --st-primary-strong: #3730a3;
  --st-primary-soft: #eef2ff;
  --st-blue: #2563eb;
  --st-blue-soft: #eff6ff;
  --st-teal: #0f9f8f;
  --st-teal-soft: #ecfeff;
  --st-success: #16a34a;
  --st-success-soft: #ecfdf3;
  --st-warning: #d97706;
  --st-warning-soft: #fff7ed;
  --st-danger: #dc2626;
  --st-danger-soft: #fef2f2;

  --st-ink: #111827;
  --st-muted: #667085;
  --st-subtle: #98a2b3;

  --st-radius-sm: 8px;
  --st-radius-md: 12px;
  --st-radius-lg: 14px;
  --st-shadow-card: 0 1px 2px rgba(16, 24, 40, 0.035), 0 4px 12px rgba(16, 24, 40, 0.035);
  --st-shadow-float: 0 18px 48px rgba(15, 23, 42, 0.10);

  --st-space-1: 4px;
  --st-space-2: 8px;
  --st-space-3: 12px;
  --st-space-4: 16px;
  --st-space-5: 20px;
  --st-space-6: 24px;
  --st-space-8: 32px;
}
```

### Desktop SaaS Direction

ShadowTwin should borrow principles from modern macOS productivity apps and high-end SaaS dashboards without copying any brand:

- Top toolbar first, split-view workbench second, right inspector third.
- Use color as an accent for selection, state, and attention; do not wash entire surfaces in purple/blue gradients.
- Prefer white and system-gray surfaces, thin borders, low shadows, compact typography, and strong alignment.
- Sidebars and inspectors show data hierarchy; cards show records or task surfaces only.
- Scores are hidden unless backed by persisted review/profile/JD data. Use `Unavailable`, `Needs review`, or raw counts instead of heuristic percentages.
- Question-bank and source counts must say what they are: saved questions, planner items, source signals, or unavailable.

### Reference Zip Refinement Lock

The latest visual pass must follow the provided stitch/reference direction after translating it into Svelte/Tauri components:

- Canvas is quiet light gray or very pale lavender; cards stay white.
- Standard cards use `12px` radius, `1px` border, and `0 4px 12px` ambient shadow.
- Buttons default to restrained secondary surfaces; only the main action in a task surface is solid indigo.
- Top nav is the only global navigation. Page side panels are workbench panels, not app navigation.
- Desktop page rhythm uses `14px` body, `11px-12px` metadata, `15px-16px` card titles, and `18px` page title.
- Avoid full-card gradients, large decorative hero blocks, large fake score charts, and nested card-on-card layouts.
- Practice, Profile, Target JD, and Review should read as split-view workbenches: setup/list rail, main task surface, right inspector.

## Layout Presets

- `two-column-workbench`: `minmax(0, 2fr) minmax(320px, 1fr)`.
- `three-panel-workbench`: `260px minmax(560px, 1fr) 360px`.
- `single-focus`: centered panel, max-width `960px`.
- At `<= 1280px`, inspectors may collapse into drawers.
- At `<= 1024px`, page rails and inspectors collapse into drawers.
- Desktop implementation target is `1440px` wide first.
- The page body must not horizontally overflow at `1440x960`, `1280x760`, or `1024x768`.

## Component Reuse Rule

Before rewriting pages, implement shared primitives and use them across all pages:

- `AppTopbar`
- `PageShell`
- `WorkbenchGrid`
- `PageRail`
- `InspectorPanel`
- `Card`
- `SectionHeader`
- `StatusChip`
- `Badge`
- `SegmentedControl`
- `Tabs`
- `Accordion`
- `ActionButton`
- `IconButton`
- `EmptyState`
- `LoadingState`
- `ErrorState`
- `ConfirmDialog`
- `DetailDrawer`

Acceptance rule: if a page creates a custom card, button, tab, badge, or drawer without using the shared primitive, the implementation must justify why in code review.

## Visual Rules

### Cards

- Radius: `12px` to `16px`.
- Border: `var(--st-border)`.
- Background: `var(--st-surface)`.
- Shadow: `var(--st-shadow-card)`.
- Do not nest full cards inside cards. Use compact rows, sections, or panels inside a card.
- Cards should create hierarchy, not decoration.

### Typography

- Font stack: system UI.
- Page title: `22px`, `800`.
- Section title: `16px`, `800`.
- Card title: `14px` to `15px`, `800`.
- Body: `13px` to `14px`, line-height `1.5`.
- Metadata: `11px` to `12px`, weight `700`.
- Do not use viewport-scaled font sizes.
- Do not use negative letter spacing.

### Buttons And Icons

- One primary button per task surface.
- Secondary actions use ghost or text buttons.
- Icon buttons: `28px` to `32px` square.
- Top nav icons: `16px`.
- Content badges: `28px` to `34px`.
- Icon-only buttons need `aria-label` and a visible tooltip/title.
- Do not use a text pill when a familiar icon is clearer.

### Dialogs And Drawers

- Detail dialogs should use about `66vw` by `72vh`, capped near `960px` by `720px`.
- Use split dialog layout: main content left, evidence/actions right.
- If content grows, the dialog body scrolls, not the whole Console.
- Drawers are for secondary inspection and advanced controls, not primary page navigation.

## Console And Floating Overlay Contract

- The Tauri window label is the source of truth:
  - `main` renders only the compact floating interview overlay.
  - `console` renders only the full Console.
  - Browser preview may use `?view=console`.
- Opening Console must not replace the floating interview overlay.
- Closing Console must not leave Console content inside the overlay.
- The floating overlay answer area is live-assist only:
  - Show the generated answer content.
  - A compact transcript strip may show the latest interviewer audio and bilingual translation, but it must stay visually separate from the answer area.
  - Do not show context strips, citations, fact chips, JD signal chips, interviewer metadata, or retrieval/debug details.
  - Keep controls minimal and non-distracting.
- Overlay transcript behavior is real-time first: partial speech streams into the transcript strip as it is recognized, and the answer area may show a clearly provisional live draft while the interviewer is still speaking.
- When the interviewer turn becomes final, regenerate once from the final transcript and then stop changing the answer until a new turn arrives.
- Answer grounding is strict:
  - concrete employers, projects, dates, metrics, production usage, responsibilities, and hands-on tool usage require confirmed Profile evidence,
  - skill and understanding can be stretched modestly as familiarity, learning, or approach,
  - a skill keyword alone must not become a claimed work experience.
- Data boundaries are strict: Profile sources are the user's resume, LinkedIn/profile exports, projects, notes, memory, and confirmed facts. Target JD sources are external role/company materials. JD content must never appear in Profile Source Evidence or support candidate history claims.
- Coding interviews use a separate overlay presentation: code solution pane plus explanation pane. Follow-up explanation questions keep the existing code stable; requested changes should show the smallest changed block/diff unless a full rewrite is necessary.
- Evidence metadata must still be produced internally.
- Console Review is where the user can inspect answer citations, Profile/JD/interviewer references, retrieval reasons, and claim evidence.

## Interaction Rules

- If a component looks like a tab, it must implement tab behavior.
- If a component looks like a filter, it must filter real rows.
- If a component looks like a button, it must trigger a real action or be visibly disabled with an explanation.
- Right-side category tags, summary tiles, and type chips are inspector controls, not decoration:
  - clicking one selects it,
  - the adjacent detail area explains what data feeds that category,
  - real matching rows or a clear empty state are shown,
  - at least one next action is available when the action is safe and data-backed.
- Do not create visual-only controls.
- Do not create fake counts, fake scores, fake interviewers, fake profile facts, fake questions, fake charts, or fake AI summaries in production UI.
- Empty states, loading states, disabled states, and dev-only fixtures are allowed when clearly labeled.

## Required UI States

Every major page panel must support:

- empty
- loading
- success
- error
- pending user confirmation
- low confidence
- stale data
- unsaved changes
- disabled/unavailable

## Accessibility Requirements

- All buttons must be real `<button>` elements unless impossible.
- All form fields need labels or accessible names.
- Keyboard users must be able to navigate tabs, drawers, dialogs, menus, filters, and primary actions.
- Focus indicators must be visible.
- Minimum click target should be at least `24px`, preferably `32px+` for toolbar controls.
- Dialogs must trap focus and return focus to the opener when closed.
- Tabs must use real selected state and switch panels.
- Do not use clickable `div` elements for primary interactions.

## Implementation Order

0. Planning docs.
1. Design system foundation.
2. App shell.
3. Data adapters.
4. Profile page.
5. Target JD page.
6. Answer Context Pack integration.
7. Practice page.
8. Review page.
9. System page.
10. Final QA.

Answer Context Pack comes before Practice because Practice must use Profile/JD/history context rather than becoming a generic question form.

## Page Specifications

### 0. Design System Foundation

- Create `tokens.css` and `components.css`.
- Import the shared styles once in the desktop app.
- Build shared Svelte UI primitives before page rewrites.
- Preserve existing business logic and handlers.

Verification:

- `pnpm run check`
- `pnpm run build`
- Manual scan for hardcoded colors and duplicate component CSS.

### 1. App Shell

Goal: a clean desktop app shell with one global navigation system.

- Remove global `console-rail`.
- Keep top tabs as the only global navigation.
- Topbar structure:
  - Left: ShadowTwin brand, current page title, short status.
  - Center: Profile, Target JD, Practice, Review, System.
  - Right: Interview button, worker/capture status.
- Move readiness/JD fit summaries into compact page status chips or page panels.
- Update workspace sizing after rail removal.
- Verify overlay/console window isolation.

### 2. Profile

Target model: AI evidence inbox plus user confirmation.

- Main chat/intake workbench takes about `2/3` width.
- Right context panel takes about `1/3` width.
- Remove permanent Profile Copilot hero and marketing capability cards.
- Single composer accepts pasted text, links, file paths, and drag/drop files.
- AI classifies source type automatically.
- AI response should show:
  - detected source type,
  - extracted candidate facts,
  - missing details,
  - suggested rewrite or clarification,
  - Save / Edit / Dismiss actions.
- Nothing enters Profile until the user confirms.
- Right panel sections:
  - readiness,
  - confirmed facts by category,
  - pending confirmations,
  - source evidence,
  - conflicts and needs-detail items.
- Profile category clicks update the selected category, reset local search, and show:
  - category purpose,
  - confirmed count,
  - matching records,
  - an action to ask AI what is missing or draft a new candidate.
- Add conflict detection UI for duplicated projects, conflicting dates, inconsistent titles, or unsupported metrics.
- Detail drawer/dialog shows fact text, category, evidence, confidence, source, and actions.

Backend/data:

- Keep current `/profile/intake`, `/profile/items`, `/profile/items/delete`, and `/documents`.
- Persist confirmed facts through the data contract when adapters exist.
- Pending candidates remain pending until Save/Edit/Dismiss.

### 3. Target JD

Target model: JD intake, AI analysis workspace, and interviewer/context inspector.

- Use page-level saved JD rail only, not global nav.
- Center workspace:
  - Link/File/Paste intake.
  - JD analysis.
  - Responsibility focus card in the upper center, before metric strips.
  - Company overview card with public-search confidence and a clear missing/third-party state.
  - JD/Profile match matrix.
  - Raw JD editor collapsed under Advanced edit.
- Right inspector:
  - interviewer list,
  - selected interviewer detail,
  - public source evidence,
  - similar role patterns,
  - company/market research signals,
  - interview prep prompts.
- Right summary tiles are clickable inspector controls:
  - Key Skills selects the Skills analysis tab and lists extracted skills.
  - Responsibilities selects the Responsibilities tab and lists extracted responsibilities.
  - Questions selects the Questions tab and lists likely interview questions.
  - Fit shows JD/Profile match rows and missing evidence.
- `/jds/url`, `/jds/file`, `/jds/text`, `/jds/{id}`, `/jds/{id}/research`, and `/jds/{id}/interviewers` are the source of truth unless the API changes.
- Low-quality URL fetches must show `needs review`; do not treat browser-block text as a good JD.
- Company overview and public market research belong to `/jds/{id}/research`. If the posting is third-party or the direct employer is missing, show the gap instead of inventing a company.
- JD/Profile fit rows must ignore placeholder, `N/A`, low-confidence, or needs-confirmation Profile fragments.
- Interviewer research may use only public professional information and must show source confidence.
- No private personal details or unsupported certainty.

Required matrix columns:

- JD requirement
- matched Profile fact/story
- strength: strong | medium | weak | missing
- evidence source
- suggested interview answer topic

### 4. Practice

Target model: practice session first, settings and analysis second.

- Main answer/practice workbench takes about `2/3`.
- Right context panel handles setup, question bank, feedback, and Profile updates.
- Question Bank categories are selectable inspector controls:
  - selection alone changes the detail panel,
  - Generate creates a plan for the selected type,
  - preview rows can become the current question,
  - empty states explain which Profile/JD/review data is missing.
- Mode/filter controls collapse into setup after a session starts.
- Flow:
  - choose mode, difficulty, question source,
  - generate/select question,
  - answer by text, voice, or code,
  - review,
  - save useful facts to Profile,
  - continue or end session.
- Voice mode uses mic capture and transcript.
- Video must not appear as a working mode until backend video capture exists.
- Code mode uses a dedicated code editor area and code-review prompt.
- After every answer, produce:
  - answer review,
  - Profile enrichment candidates,
  - next practice step.
- Question bank counts come from real plan/Profile/JD/session data.

Practice session states:

- setup
- question_ready
- answering
- reviewing
- feedback_ready
- saving_profile_facts
- completed

### 5. Review

Target model: session debrief and evidence-linked coaching.

- Left panel: session selector and filters.
- Center: selected question/session analysis.
- Right panel: coaching actions, themes, Profile/JD links.
- Skills & Themes tags are selectable inspector controls:
  - selection shows reviewed question coverage for that skill,
  - rows are real session/practice questions only,
  - no match produces an empty state and a Practice action,
  - citations and evidence remain in the Evidence tab.
- Tabs must switch full body content:
  - Overview
  - Transcript
  - AI Analysis
  - Your Answer
  - Reference
  - Evidence
- Review should answer:
  - What went well?
  - What was weak?
  - Which JD requirements were covered?
  - Which JD requirements were not covered?
  - Which Profile facts were used?
  - Which claims lacked evidence?
  - What should the user practice next?
  - What should be added back to Profile?
- Evidence/citation view belongs here, not in the floating overlay.
- Remove large disabled video cards; unsupported video is a small status row.

Review dimensions:

- relevance to question
- JD alignment
- evidence specificity
- structure
- measurable impact
- communication clarity
- confidence and concision

Dimension scores must come from review data, not simple offsets from one overall score.

### 6. System

Target model: calm diagnostics, not a debug dump.

- Cards:
  - Worker
  - Audio
  - ASR
  - Storage
  - Data integrity
- Advanced diagnostics are collapsible.
- Primary actions:
  - reconnect worker,
  - test interviewer audio,
  - test mic,
  - export diagnostics.

## Data And Backend Alignment

- `docs/DATA_CONTRACT.md` is the source of truth for data ownership, IDs, schemas, migration, and no-fake-data rules.
- Keep current endpoints working while adding adapters.
- Do not delete legacy `profile.json`, `jds/*.json`, or `sessions/default.json` during early passes.
- Make `jd_id` meaningful in answer generation and review retrieval.
- Treat dynamic fetch failures as data quality problems, not successful extraction.
- Keep all AI-generated Profile facts pending until user confirmation.

## Answer Context Alignment

- `docs/ANSWER_CONTEXT_PACK.md` is the source of truth for answer context.
- Do not rewrite the existing answer generator.
- Build an Answer Context Pack before calling answer/review generation.
- Use confirmed Profile facts by default.
- JD-specific answers must know their `jd_id`.
- Generated answers must internally track Profile facts, JD signals, interviewer context, prior attempts, and missing evidence.
- Floating overlay shows only final answer content.
- Review shows citations and evidence references.

## Current Issue Backlog

Discovered during the 2026-05-23 implementation/review pass:

- P0: Remove or hide heuristic UI scores until canonical stores exist:
  - Profile readiness percentage,
  - JD fit percentage,
  - Review confidence-to-score mapping,
  - JD skill fake progress bars.
- P0: Profile main intake must use `/profile/intake`; `/documents/file` resume import is a bypass because it writes legacy Profile immediately.
- P0: `/profile/intake` must return structured pending facts with category, source id, span, confidence, and conflict state. Current implementation returns categorized strings only.
- P0: DOCX extraction must include tables and diagnostics. PDF/DOCX smoke tests must cover real user files.
- P0: Practice question persistence must use `/practice/questions`, not Profile `interview_insights`.
- P1: Build canonical `ProfileFact` and `SourceEvidence` stores before treating pending confirmations as durable.
- P1: RAG needs source metadata and filters: source kind, status, document id, profile fact id, JD id, span.
- P1: Review needs persisted `ReviewReport` and AnswerContextPack evidence mapping before showing dimension scores or citations.
- P1: Replace page-level duplicated CSS with shared split-view primitives and tokenized colors.

## Verification

Run after relevant implementation passes:

- `pnpm run check`
- `pnpm run build`
- `pnpm run test:worker`
- `cargo check --manifest-path apps\desktop\src-tauri\Cargo.toml`

For each page verify:

- empty state
- seeded/real-data state
- loading state
- error state
- keyboard navigation
- no horizontal overflow at `1440x960`, `1280x760`, and `1024x768`
- all tabs switch real content
- all filters affect real rows
- all primary actions call real handlers
- no console errors
- no uncaught promise rejections
- Tauri overlay/console isolation
