# Answer Context Pack

## Purpose

ShadowTwin should **not rewrite the existing answer generator** in [`services/python-worker/src/shadowtwin_worker/answer_engine.py`](/e:/ShadowTwin/services/python-worker/src/shadowtwin_worker/answer_engine.py).  
Instead, it should build a reliable `AnswerContextPack` before answer generation, then run a post-check after generation.

This keeps the current `AnswerEngine`, `InterviewReviewEngine`, `PracticePlanner`, `RagStore`, and API shape intact while making answers more grounded in:

- confirmed Profile facts,
- the selected Target JD,
- interviewer research,
- recent practice/review signals,
- explicit missing-info warnings.

## Non-Goals

- Do not replace the current LLM prompt flow in `AnswerEngine`.
- Do not change live app behavior as part of this doc.
- Do not expose citation-heavy metadata in the floating interview overlay.

## Design Principle

Generate two things for every answer attempt:

1. A **live answer** for the floating overlay: minimal, spoken, immediately usable.
2. An **internal evidence package** for later inspection in Console Review.

The live moment needs clarity, not instrumentation. The audit trail still matters, but it belongs in Console surfaces.

## Schema

```ts
type AnswerContextPack = {
  version: "1.0";

  request: {
    question: string;
    question_type:
      | "self_intro"
      | "resume_walkthrough"
      | "behavioral"
      | "project_deep_dive"
      | "technical_concept"
      | "coding"
      | "case_question"
      | "company_fit"
      | "salary"
      | "visa"
      | "availability"
      | "clarification"
      | "follow_up"
      | "small_talk"
      | "unknown";
    answer_language: "auto" | "English" | "Chinese";
    live_context?: string;
    recent_conversation?: {
      speaker: string;
      text: string;
      timestamp?: number;
    }[];
  };

  target_jd?: {
    jd_id: string;
    document_id: string;
    source_name?: string;
    source_url?: string;
    company?: string;
    job_title?: string;
    responsibilities: string[];
    required_skills: string[];
    preferred_skills: string[];
    likely_questions: string[];
    interview_focus: string[];
    research_notes: string[];
    status: "draft" | "ready" | "needs_review" | "error";
  };

  candidate_profile: {
    profile_id: string;
    name?: string;
    confirmed_facts: ContextFact[];
    confirmed_projects: ContextStory[];
    confirmed_skills: ContextFact[];
    education: ContextFact[];
    work_experience: ContextFact[];
    behavioral_stories: ContextStory[];
    constraints: {
      do_not_mention: string[];
      preferred_style?: string;
      target_roles: string[];
    };
    excluded_pending_items: string[];
    missing_details: string[];
  };

  interviewer?: {
    selected_names: string[];
    briefs: {
      name: string;
      role_guess?: string;
      public_signals: string[];
      interview_angles: string[];
      risk_warning?: string;
    }[];
    source_confidence: "high" | "medium" | "low";
  };

  prior_practice: {
    recent_questions: string[];
    recent_follow_up_prep: string[];
    suggested_profile_updates: string[];
    prior_review_signals: string[];
  };

  retrieval: {
    query_text: string;
    selected_chunks: RetrievedEvidence[];
    selected_fact_ids: string[];
    selected_story_ids: string[];
    selected_jd_fields: string[];
    excluded_chunk_ids: string[];
    excluded_reasons: string[];
  };

  answer_plan: {
    primary_strategy: "STAR" | "PAR" | "SOAR" | "direct" | "technical_walkthrough";
    target_length: "30s" | "60s" | "90s" | "deep";
    anchor_points: string[];
    missing_metrics: string[];
    risky_claims_to_avoid: string[];
  };

  guardrails: {
    allow_unverified_user_answer_as_candidate_fact: boolean;
    require_evidence_for_metrics: boolean;
    require_evidence_for_employer_names: boolean;
    require_evidence_for_titles_dates_tools: boolean;
    do_not_claim: string[];
    risk_warnings: string[];
  };
};

type ContextFact = {
  id: string;
  text: string;
  category: string;
  source_ids: string[];
  confidence?: "high" | "medium" | "low";
};

type ContextStory = {
  id: string;
  title: string;
  summary: string;
  skills: string[];
  outcomes: string[];
  source_ids: string[];
};

type RetrievedEvidence = {
  document_id: string;
  chunk_id: string;
  text: string;
  score: number;
  source_kind: "profile" | "jd" | "interviewer" | "practice" | "session";
  reason: string;
};
```

## Retrieval And Context Selection Flow

### 1. Classify the question

Use the current `classify_question()` path first. Do not add a second competing classifier unless needed.

### 2. Collect explicit sources

Build the pack from existing stores and request context:

- Profile: `ProfileStore().get()`
- Target JD: `JdStore().get(jd_id)` when a JD is selected
- Interviewer briefs: `JdRecord.interviewer_research`
- Practice/review/session signals: `SessionStore().summary()`
- Retrieval chunks: `RagStore().retrieve(...)`

### 3. Build the retrieval query

The retrieval query should combine:

- current question,
- classified question type,
- selected JD title/company/skills when present,
- selected interviewer angles when present,
- recent conversation only when it sharpens the same topic.

Avoid dumping the full session transcript into retrieval by default.

### 4. Retrieve candidate evidence

Retrieve from indexed sources using `RagStore`. Prefer evidence in this order:

1. Confirmed Profile material
2. Selected JD material
3. Selected interviewer research
4. Recent session or practice material

### 5. Select answer anchors

Choose 1-3 anchors only:

- one strongest project/story,
- one supporting skill or work fact,
- one JD/interviewer angle if it improves relevance.

Do not pass a large undifferentiated blob to the generator if a smaller grounded pack is available.

### 6. Record exclusions

The pack must record what was excluded and why, especially:

- pending or unconfirmed Profile items,
- low-confidence interviewer research,
- stale or weak JD research,
- chunks with lexical overlap but poor semantic fit.

## Evidence Mapping And Post-Check

Every generated answer should produce an internal claim map.

```ts
type AnswerEvidenceMap = {
  answer_text: string;
  claims: {
    claim_text: string;
    claim_type:
      | "experience"
      | "project"
      | "skill"
      | "metric"
      | "employer"
      | "title"
      | "date"
      | "interviewer_inference"
      | "jd_alignment";
    support: {
      source_kind: "profile" | "jd" | "interviewer" | "practice" | "session" | "user_answer";
      document_id?: string;
      chunk_id?: string;
      fact_id?: string;
      note: string;
    }[];
    status: "supported" | "softened" | "unsupported";
  }[];
};
```

### Post-check rules

After answer generation:

1. Map each concrete claim to at least one support item.
2. If a metric, employer, title, date, tool, publication, or responsibility is unsupported, remove it or soften it.
3. If the answer relies on interviewer research, keep it framed as a preparation hint, not as guaranteed truth.
4. If support is thin, keep the answer usable but conservative and attach an internal risk warning.
5. Preserve the current fallback behavior when evidence is weak: give a safe spoken bridge answer rather than hallucinating.

## UI Metadata

```ts
type AnswerUiMetadata = {
  overlay: {
    show_answer_text: true;
    show_code_block_when_needed: true;
    show_context_strip: false;
    show_citations: false;
    show_claim_map: false;
    show_retrieval_debug: false;
  };

  review: {
    using_context: {
      profile_count: number;
      jd_count: number;
      interviewer_count: number;
      practice_count: number;
      missing_detail_count: number;
    };
    evidence_refs: {
      label: string;
      source_kind: "profile" | "jd" | "interviewer" | "practice" | "session";
      document_id?: string;
      chunk_id?: string;
    }[];
    claim_map_available: boolean;
    excluded_items_available: boolean;
    warnings: string[];
  };
};
```

### Live Overlay vs Console Review

This distinction is mandatory.

### Floating interview overlay

The floating answer UI should show **only the answer content needed in the live moment**.

Allowed in overlay:

- the spoken answer text,
- code block when the question is coding-related,
- a compact live transcript/bilingual translation strip outside the answer body,
- minimal line breaks needed for readability.

Not allowed in overlay:

- evidence references,
- Profile/JD/interviewer citations,
- retrieval counts,
- chunk scores,
- claim mapping,
- “using context” summaries,
- internal risk/debug metadata unless there is no answer and the system must fall back.

The overlay is for performance in the moment, not for source inspection.

Partial speech streams into the transcript strip and may produce a provisional live draft. The draft must be labeled as unstable in UI state, can be regenerated while the interviewer continues, and is replaced once by a final answer when the turn becomes final. After the final answer is produced, it should not keep changing until a new interviewer turn arrives.

For coding questions, the overlay uses two separate panes:

- Code solution: the current solution block. Preserve it during conceptual follow-up questions.
- Explanation: spoken reasoning, complexity, edge cases, or answers to follow-up questions.

When the interviewer asks for a code change, update only the smallest changed block or diff unless the prompt clearly requires a full rewrite.

### Console Review / Practice / Answer inspector

Console surfaces may show the metadata generated internally, including:

- `Using context` summary,
- evidence chips,
- source labels,
- claim-to-evidence mapping,
- missing-detail warnings,
- excluded pending facts,
- low-confidence interviewer/JD warnings,
- save-to-Profile suggestions.

Recommended Review strip:

```txt
Using context: Profile 4 | JD 3 | Interviewer 1 | Practice 2 | Missing details 2
```

Expanding that strip should reveal:

- which facts/stories were used,
- which JD signals were matched,
- which interviewer notes were used,
- which claims were softened,
- what was intentionally excluded.

This is the place where the user should inspect citations and references later.

## Integration Points

### Profile

- Use confirmed Profile content as default answer evidence.
- Treat new intake/review suggestions as pending until the user confirms them.
- Respect `do_not_mention` and style constraints from `CandidateConstraints`.
- Missing metrics discovered during post-check should feed back into Profile as candidate follow-ups, not assumed truths.

### Target JD

- `jd_id` should be the explicit switch for JD-specific answer grounding.
- If no JD is selected, do not imply role-specific facts.
- Use `JdRecord.jd`, `research_notes`, `interview_focus`, and `interviewer_research` as context layers.
- If JD status is `needs_review` or `error`, keep role-specific claims cautious and mark low-confidence internally.

### Practice

- `PracticePlanner` should inform likely question category and desired emphasis, but it should not become a second answer generator.
- Answer generation and answer review should share the same internal evidence package when possible.
- Review outputs such as `profile_updates`, `gaps`, and `follow_up_questions` should be traceable back to the same evidence set.

### Review

- Review is the primary place to expose citations, claim mapping, and “using context” metadata.
- Review should show which claims were grounded, softened, or unsupported.
- Review should surface what needs confirmation before being saved back to Profile.

## Anti-Hallucination Rules

- Do not invent employers, titles, dates, metrics, tools, publications, or project names.
- Do not claim hands-on tool usage, production usage, or job/project usage unless confirmed Profile evidence supports it.
- A skill keyword by itself may support familiarity, learning, or a proposed approach; it must not become a work-history claim.
- Target JD evidence can explain role requirements and fit, but it is not the candidate's personal history.
- Do not convert weak lexical retrieval into factual certainty.
- Do not use pending Profile items as confirmed truth.
- Do not present interviewer public research as guaranteed fact.
- Do not infer confidential or personal interviewer details.
- Do not turn user practice guesses into saved Profile facts without confirmation.
- If the evidence is weak, answer conservatively and ask for follow-up detail later in Console.

## Acceptance Criteria

- The existing `AnswerEngine` remains the generator; the new work wraps it with context building and post-check logic.
- `AnswerContextPack` is produced internally before answer generation for `/answers/generate`, `/chat`, and `/chat/stream`.
- The same evidence model can also support `/interview/review-answer`.
- Pack construction uses existing sources first: `ProfileStore`, `JdStore`, `SessionStore`, and `RagStore`.
- Pending/unconfirmed Profile material is excluded by default and listed as excluded metadata.
- Every concrete claim in the final answer is internally mapped to evidence or softened before display.
- Weak evidence still returns a usable spoken answer, matching current fallback intent.
- The floating interview overlay shows only live answer content, not retrieval/citation metadata.
- The floating interview overlay must not render a `Using context` strip, citation chips, or claim mapping.
- Console Review can inspect citations, evidence references, retrieval metadata, and claim mapping for the same answer attempt.
- Review can show a `Using context` summary and expandable evidence details.
- JD/interviewer context is only applied when selected and available.
- Unsupported JD or interviewer confidence is recorded as internal warning metadata.
- The design leaves room for later persistence of answer attempts and review reports without requiring app behavior changes now.
