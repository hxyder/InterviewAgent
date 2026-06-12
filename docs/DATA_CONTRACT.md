# ShadowTwin Data Contract

Date: 2026-05-23
Status: Engineering spec for staged implementation. This document defines the canonical data contract the UI and worker must converge on without breaking current local data.

## Purpose

ShadowTwin is local-first. Every visible UI state must trace back to persisted user data, derived backend output, or an explicit unavailable state.

This contract exists to:

- stop fake UI state from leaking into production surfaces,
- define the minimum persisted objects needed for Profile -> JD -> Practice -> Review,
- keep the current worker and JSON files readable during migration,
- make Python models, API payloads, and shared TypeScript types evolve together.

## Hard Rules

### No Fake Data Rule

Production UI MUST NOT render fake counts, fake scores, fake interviewers, fake profile facts, fake review summaries, or fake charts.

Allowed:

- true empty states,
- loading and disabled states,
- explicit `Unavailable` or `Needs review` states,
- test fixtures in dev/test mode only.

Not allowed:

- hardcoded practice counts,
- hardcoded review scores,
- invented interviewer names,
- fabricated completeness percentages,
- generated facts written as confirmed truth without user confirmation.

### Store Rules

- Every persisted object MUST have a stable `id`.
- Every cross-object reference MUST use ids, not display text.
- New derived stores MUST keep the legacy files readable until migration is complete.
- One store has one write owner. UI components read many stores; they do not invent merged state locally.
- `packages/shared-types` and `services/python-worker/src/shadowtwin_worker/models.py` MUST stay field-compatible for shared request/response shapes.

## Current Baseline

Current persisted files in the worker:

- `data/profiles/profile.json`: legacy `CandidateProfile`
- `data/jds/*.json`: current `JdRecord`
- `data/documents/*.json`: raw source documents
- `data/sessions/default.json`: transcript + generated answers

Current API behavior already writes to those files. This spec does not require changing behavior in the same pass; it defines the canonical target and the compatibility projections required during migration.

### Compatibility CRUD Added 2026-05-23

The current compatibility layer now supports basic edit/delete flows before the canonical stores land:

- `GET/PATCH/DELETE /documents/{document_id}` edits source evidence text/type/name and re-indexes or removes RAG chunks.
- `/documents/file` and `/profile/intake` can read PDF, DOCX, XLSX, TXT, MD, CSV, JSON, HTML/HTM, plus readable text-like fallbacks.
- Blocked `/documents/url` links are saved as `notes` evidence instead of being treated as successful resume/JD extraction.
- `PATCH /profile/items` updates a legacy confirmed Profile item without the UI needing a delete-then-add round trip.
- `GET/POST/PATCH/DELETE /practice/questions` supports local question-bank management.
- `DELETE /sessions/default/transcripts/{event_id}` and `DELETE /sessions/default` support transcript/session cleanup for Review.

These endpoints are still compatibility endpoints. They do not replace the planned `ProfileFact`, `SourceEvidence`, `AnswerAttempt`, or `ReviewReport` stores.

## Minimum Store Topology

Canonical minimum stores:

| Path | Status | Canonical Contents | Notes |
| --- | --- | --- | --- |
| `data/documents/{document_id}.json` | current | raw source text | Existing ingest store; remains source text authority. |
| `data/profiles/profile.json` | compatibility projection | grouped confirmed profile view | Keep readable/writable during migration. |
| `data/profiles/profile_facts.json` | new canonical | `ProfileFact[]` | Main profile evidence store. |
| `data/profiles/sources.json` | new canonical | `SourceEvidence[]` | Metadata index for raw documents, public research, transcript snippets, and memory inputs. |
| `data/jds/{jd_id}.json` | current + canonical raw JD aggregate | `JdRecord` | Keep as per-JD source of raw text and editable JD fields. |
| `data/jds/jd_signals.json` | new canonical | `JDSignal[]` | Extracted JD requirements, topics, and gaps. |
| `data/jds/interviewer_profiles.json` | new canonical | `InterviewerProfile[]` | Public professional interviewer research with evidence links. |
| `data/practice/questions.json` | new canonical | `Question[]` | Persist generated and manually added practice questions. |
| `data/practice/practice_plans.json` | new canonical | `PracticePlan[]` | Persist practice plan strategy + ordered question ids. |
| `data/practice/answer_attempts.json` | new canonical | `AnswerAttempt[]` | Persist answer outputs and evidence usage. |
| `data/sessions/default.json` | compatibility projection | transcript + answer summary | Keep readable during migration. |
| `data/sessions/session_turns.json` | new canonical | `SessionTurn[]` | Unified transcript/chat turn history. |
| `data/reviews/review_reports.json` | new canonical | `ReviewReport[]` | Persist review results and next steps. |

Rules:

- New collection stores SHOULD use an envelope: `{ "schema_version": 1, "updated_at": "...", "items": [] }`.
- Existing single-record files (`profile.json`, `jds/{jd_id}.json`, `sessions/default.json`, `documents/{document_id}.json`) keep their current shapes until explicitly migrated.
- If the same fact appears in both a canonical store and a legacy projection, the canonical store wins.

## Canonical Schemas

Notation below is normative. Optional fields are marked with `?`.

```ts
type Confidence = "high" | "medium" | "low";
type FactStatus = "pending" | "confirmed" | "dismissed" | "conflict";
type DocumentScope = "profile" | "target_jd" | "general";
type SourceKind = "resume" | "jd" | "project" | "notes" | "memory" | "link" | "file" | "transcript" | "public_web" | "system";
```

### ProfileFact

```ts
interface ProfileFact {
  id: string;                    // fact_{stable}
  profile_id: string;            // "default" for current app
  category: "identity" | "education" | "skill" | "research_focus" | "project" | "work_experience" | "publication" | "teaching" | "award" | "behavioral_story" | "interview_insight" | "constraint";
  content: string;               // atomic, user-readable claim
  source_ids: string[];          // SourceEvidence.id[]
  confidence: Confidence;
  status: FactStatus;
  tags: string[];
  metadata?: {
    project_id?: string;
    company?: string;
    role?: string;
    title?: string;
    start_date?: string;
    end_date?: string;
    tools?: string[];
    keywords?: string[];
    legacy_path?: string;        // e.g. "projects[0].impact"
  };
  created_at: string;
  updated_at: string;
}
```

Rules:

- `content` MUST be supportable by at least one `source_id` unless `category == "constraint"` and the user entered it directly.
- `status == "confirmed"` is the default read set for answer generation.
- Pending facts may be shown as suggestions but MUST NOT be treated as truth in generated answers.

### SourceEvidence

```ts
interface SourceEvidence {
  id: string;                    // src_{stable}; use document_id when source is a saved document
  kind: SourceKind;
  scope: DocumentScope;
  title: string;
  document_id?: string;          // data/documents/{document_id}.json
  jd_id?: string;
  session_id?: string;
  external_url?: string;
  local_path?: string;
  snippet?: string;              // short extract for UI/source drawer
  span?: string;                 // extracted source span or line reference when available
  source_hash?: string;          // optional dedupe aid
  confidence: Confidence;
  captured_at: string;
  updated_at: string;
}
```

Rules:

- `SourceEvidence` is the metadata layer; raw text stays in `documents/*.json` or the legacy source file.
- Profile source drawers and answer grounding MUST read only `scope == "profile"` evidence plus confirmed `ProfileFact` projections.
- Target JD source text MUST use `scope == "target_jd"` and feed JD analysis, matching, public research, and practice planning. It MUST NOT appear in Profile source evidence or support candidate work-history claims.
- If Profile intake detects pasted JD content, route it to Target JD and return no Profile confirmation cards.
- Public interviewer research MUST use `kind == "public_web"` and SHOULD include `external_url` when available.

### JDSignal

```ts
interface JDSignal {
  id: string;                    // signal_{stable}
  jd_id: string;
  type: "responsibility" | "must_have" | "nice_to_have" | "culture_signal" | "likely_question" | "topic" | "gap";
  text: string;
  source_ids: string[];          // SourceEvidence.id[]
  importance: 1 | 2 | 3 | 4 | 5;
  confidence: Confidence;
  matched_profile_fact_ids: string[];
  created_at: string;
  updated_at: string;
}
```

### InterviewerProfile

```ts
interface InterviewerProfile {
  id: string;                    // interviewer_{stable}
  jd_id?: string;
  name: string;
  company?: string;
  role_guess?: string;
  public_signals: string[];
  interview_angles: string[];
  source_ids: string[];          // SourceEvidence.id[]
  confidence: Confidence;
  risk_warning: string;
  status: "draft" | "ready" | "stale" | "needs_review";
  created_at: string;
  updated_at: string;
}
```

Rules:

- Only public professional information may be stored here.
- Absence of reliable evidence MUST produce `needs_review` or `stale`, not invented certainty.

### Question

```ts
interface Question {
  id: string;                    // question_{stable}
  jd_id?: string;
  plan_id?: string;
  source: "planner" | "jd" | "profile" | "behavioral_bank" | "manual" | "session";
  type: string;                  // matches QuestionType/shared-types vocabulary when possible
  difficulty: "easy" | "medium" | "hard";
  text: string;
  goal?: string;
  related_profile_fact_ids: string[];
  related_jd_signal_ids: string[];
  created_at: string;
}
```

### PracticePlan

```ts
interface PracticePlan {
  id: string;                    // plan_{stable}
  session_id?: string;
  jd_id?: string;
  strategy: string;
  focus_modes: string[];
  include_coding: boolean;
  difficulty: "easy" | "medium" | "hard";
  question_type: string;
  question_ids: string[];        // Question.id[]
  created_at: string;
  updated_at: string;
}
```

### AnswerAttempt

```ts
interface AnswerAttempt {
  id: string;                    // attempt_{stable}
  session_id: string;            // "default" for current app session
  jd_id?: string;
  question_id?: string;
  question_text: string;
  answer_text: string;
  answer_mode: "text" | "voice" | "code" | "stream";
  confidence: Confidence;
  risk_warning: string;
  used_profile_fact_ids: string[];
  used_jd_signal_ids: string[];
  used_interviewer_profile_ids: string[];
  source_ids: string[];          // retrieved source evidence used for this answer
  review_report_id?: string;
  created_at: string;
}
```

Rules:

- Every persisted answer attempt MUST keep the exact `question_text` used at generation time.
- `used_*_ids` MUST reflect actual evidence used, not intended evidence.
- Live overlay draft answers from partial speech are transient by default and SHOULD NOT be persisted as final `AnswerAttempt` records.
- Coding answers should preserve the code/explanation distinction in UI metadata even when the stored `answer_text` is a single markdown payload.

### SessionTurn

```ts
interface SessionTurn {
  id: string;                    // turn_{stable}
  session_id: string;
  transcript_event_id?: string;  // current TranscriptEvent.id when applicable
  question_id?: string;
  answer_attempt_id?: string;
  role: "interviewer" | "candidate" | "assistant" | "system";
  source: "mic_input" | "system_output" | "virtual_audio" | "chat" | "api";
  text: string;
  is_final: boolean;
  confidence?: number;           // 0..1 for ASR-derived turns
  timestamp: number;
  created_at: string;
}
```

### ReviewReport

```ts
interface ReviewReport {
  id: string;                    // review_{stable}
  session_id: string;
  jd_id?: string;
  answer_attempt_ids: string[];  // AnswerAttempt.id[]
  overall_score?: number;        // optional until rubric lands; must be real if shown
  dimension_scores: {
    relevance?: number;
    jd_alignment?: number;
    evidence_specificity?: number;
    structure?: number;
    measurable_impact?: number;
    communication_clarity?: number;
    confidence_and_concision?: number;
  };
  strengths: string[];
  gaps: string[];
  follow_up_questions: string[];
  suggested_profile_updates: string[];
  suggested_rewrite: string;
  risk_warning: string;
  created_at: string;
  updated_at: string;
}
```

## Key ID Relationships

- `ProfileFact.source_ids[] -> SourceEvidence.id`
- `JDSignal.jd_id -> JdRecord.jd_id`
- `JDSignal.source_ids[] -> SourceEvidence.id`
- `JDSignal.matched_profile_fact_ids[] -> ProfileFact.id`
- `InterviewerProfile.jd_id -> JdRecord.jd_id`
- `InterviewerProfile.source_ids[] -> SourceEvidence.id`
- `Question.plan_id -> PracticePlan.id`
- `Question.related_profile_fact_ids[] -> ProfileFact.id`
- `Question.related_jd_signal_ids[] -> JDSignal.id`
- `PracticePlan.question_ids[] -> Question.id`
- `AnswerAttempt.question_id -> Question.id`
- `AnswerAttempt.used_profile_fact_ids[] -> ProfileFact.id`
- `AnswerAttempt.used_jd_signal_ids[] -> JDSignal.id`
- `AnswerAttempt.used_interviewer_profile_ids[] -> InterviewerProfile.id`
- `AnswerAttempt.source_ids[] -> SourceEvidence.id`
- `SessionTurn.question_id -> Question.id`
- `SessionTurn.answer_attempt_id -> AnswerAttempt.id`
- `ReviewReport.answer_attempt_ids[] -> AnswerAttempt.id`
- `AnswerAttempt.review_report_id -> ReviewReport.id`

## Legacy Compatibility and Migration

Migration MUST be additive, idempotent, and reversible at the file level.

### Legacy Inputs

- `data/profiles/profile.json`
- `data/jds/*.json`
- `data/sessions/default.json`

### Compatibility Rules

1. `profile.json` remains readable and writable until `profile_facts.json` is stable.
2. `jds/{jd_id}.json` remains the editable raw JD record even after `jd_signals.json` exists.
3. `sessions/default.json` remains readable for transcript/review surfaces until `session_turns.json` and `answer_attempts.json` fully cover those reads.
4. Migration must never delete legacy files in early stages.
5. If canonical store load fails, the app should fall back to legacy reads and surface a warning instead of silently fabricating data.

### Mapping from `profile.json`

- `name` -> `ProfileFact(category="identity")` if non-empty.
- string arrays (`education`, `skills`, `research_focus`, `publications`, `work_experience`, `teaching`, `awards`, `behavioral_stories`, `interview_insights`) -> one `ProfileFact` per string.
- `projects[]` -> one or more `ProfileFact(category="project")` rows, preserving `project_id` and field origin in `metadata.legacy_path`.
- `constraints.do_not_mention[]` and related preferences -> `ProfileFact(category="constraint")` or retained projection fields until constraint UI is migrated.

### Mapping from `jds/*.json`

- existing `JdRecord` stays in place,
- `raw_text` becomes or links to `SourceEvidence`,
- `jd.responsibilities[]` -> `JDSignal(type="responsibility")`,
- `jd.required_skills[]` -> `JDSignal(type="must_have")`,
- `jd.preferred_skills[]` -> `JDSignal(type="nice_to_have")`,
- `jd.culture_signals[]` -> `JDSignal(type="culture_signal")`,
- `jd.likely_questions[]` and `interview_focus[]` -> `JDSignal(type="likely_question" | "topic")`,
- `jd.company_overview` and `jd.public_research[]` -> `SourceEvidence(kind="public_web")` plus `JDSignal(type="topic")` when the employer is confirmed,
- `jd.similar_roles[]` -> `JDSignal(type="topic")` with confidence `medium` unless backed by public evidence,
- `jd.market_interview_questions[]` -> `JDSignal(type="likely_question")`,
- `interviewer_research[]` -> `InterviewerProfile`.

### Mapping from `sessions/default.json`

- `transcripts[]` -> `SessionTurn[]`
- `answers[]` -> `AnswerAttempt[]`
- transcript-derived summaries remain computed until `review_reports.json` exists
- generated ids should be deterministic from `(session_id, legacy index, text hash)` where possible

## Endpoint and Data Ownership

One endpoint family owns each persisted object.

| Endpoint family | Write owner | Canonical objects | Compatibility/projection writes |
| --- | --- | --- | --- |
| `/documents/text`, `/documents/file`, `/documents/url` | document ingest | raw documents, `SourceEvidence` metadata when adapters land | optional structured projection files already emitted today |
| `/documents/{document_id}` | document store | raw source evidence text | current edit/delete compatibility endpoint, including RAG re-index/delete |
| `/profile`, `/profile/notes`, `/profile/items`, `/profile/intake` | profile store/intake | `ProfileFact`, profile-related `SourceEvidence` | `profile.json` grouped projection |
| `/jds/*` | JD store | `JdRecord`, `JDSignal`, `InterviewerProfile`, JD-related `SourceEvidence` | keep `jds/{jd_id}.json` updated |
| `/practice/plan`, `/practice/questions` | practice planner/question store | `PracticePlan`, `Question` | current `questions.json` supports list/save/update/delete |
| `/answers/generate`, `/chat`, `/chat/stream` | answer engine + session store | `AnswerAttempt`, `SessionTurn` as applicable | `sessions/default.json.answers` |
| `/transcripts/events`, `/audio/transcribe-file`, `/sessions/default/*` | session store | `SessionTurn` | `sessions/default.json.transcripts`; current cleanup endpoints delete transcript events or clear the session |
| `/interview/review-answer` | review engine | `ReviewReport` | transient response until persistence lands |
| `/sessions/default`, `/sessions/default/summary` | session read adapter | read model over `SessionTurn`, `AnswerAttempt`, `ReviewReport` | fallback to legacy session file |

Rules:

- UI must read from endpoint outputs, not re-derive hidden state from arbitrary local arrays.
- A page may combine objects from multiple stores, but only the owning endpoint writes them.

## Implementation Staging

1. Define adapters only.
   - Add canonical schemas and file adapters.
   - Do not break current API payloads.

2. Persist minimum evidence set.
   - `ProfileFact`
   - `SourceEvidence`
   - `JDSignal`

3. Persist practice loop.
   - `Question`
   - `PracticePlan`
   - `AnswerAttempt`
   - `SessionTurn`

4. Persist review loop.
   - `ReviewReport`
   - review-to-profile suggestion wiring

5. Replace legacy reads page by page.
   - Keep projection writes until each page fully reads canonical stores.

6. Remove legacy writes only after migration tests pass and exports remain readable.

## UI Surface Acceptance Criteria

These are product acceptance rules, not styling rules.

### Profile

- Facts list renders real `ProfileFact` records grouped by category.
- Each visible fact can open its backing `SourceEvidence`.
- Pending, confirmed, dismissed, and conflict states are visually distinct and data-backed.
- If canonical facts do not exist yet, UI may read `profile.json`; it may not invent completion metrics or counts.

### Target JD

- JD list renders actual `JdRecord` files.
- Requirement chips, match matrix rows, and interview focus all resolve from `JDSignal` or `JdRecord`, not hardcoded arrays.
- Interviewer cards render only persisted `InterviewerProfile` data and show low-confidence/stale warnings when applicable.
- If no JD is selected, show an empty state, not seeded requirement cards.

### Practice

- Practice questions come from `PracticePlan` + `Question`, or from a live planner response before persistence lands.
- A generated answer that is shown as a saved practice artifact must have an `AnswerAttempt`.
- Evidence chips, if shown, must map to real `used_profile_fact_ids`, `used_jd_signal_ids`, or `used_interviewer_profile_ids`.
- No scorecard appears unless backed by a real `ReviewReport` or explicit transient review response.

### Review

- Review surfaces read real `ReviewReport`, `AnswerAttempt`, and `SessionTurn` data.
- Dimension scores may be hidden when absent; they may not be fabricated from `overall_score`.
- Suggested profile updates must come from review output and remain suggestions until confirmed into `ProfileFact`.
- Empty review history must render as empty, not as demo transcript rows.

### System

- Diagnostics read `/health`, audio, and actual store counts only.
- Export/import/reset actions must describe the real files they touch.
- Any count shown in System must be derivable from actual persisted records.

### Shared UI State Rules

Each major surface MUST support:

- empty,
- loading,
- success,
- error,
- pending confirmation,
- low confidence or needs review,
- stale data where relevant,
- disabled/unavailable.

## Done Criteria

This contract is considered implemented for a surface only when:

1. the page reads real backend data or a documented compatibility projection,
2. every visible count/score/list comes from persisted or in-flight backend output,
3. ids link related records across Profile, JD, Practice, Session, and Review,
4. legacy `profile.json`, `jds/*.json`, and `sessions/default.json` still load successfully during migration,
5. no production UI state depends on fake seed data.
