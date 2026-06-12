from __future__ import annotations

import time
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class AudioSource(StrEnum):
    MIC_INPUT = "mic_input"
    SYSTEM_OUTPUT = "system_output"
    VIRTUAL_AUDIO = "virtual_audio"


class QuestionType(StrEnum):
    SELF_INTRO = "self_intro"
    RESUME_WALKTHROUGH = "resume_walkthrough"
    BEHAVIORAL = "behavioral"
    PROJECT_DEEP_DIVE = "project_deep_dive"
    TECHNICAL_CONCEPT = "technical_concept"
    CODING = "coding"
    CASE_QUESTION = "case_question"
    COMPANY_FIT = "company_fit"
    SALARY = "salary"
    VISA = "visa"
    AVAILABILITY = "availability"
    CLARIFICATION = "clarification"
    FOLLOW_UP = "follow_up"
    SMALL_TALK = "small_talk"
    UNKNOWN = "unknown"


class TranscriptEvent(BaseModel):
    id: str
    timestamp: float = Field(ge=0)
    source: AudioSource
    speaker: str
    text: str = Field(min_length=1)
    is_final: bool
    confidence: float = Field(ge=0, le=1)

    @field_validator("text")
    @classmethod
    def clean_text(cls, value: str) -> str:
        return " ".join(value.strip().split())


class ProjectProfile(BaseModel):
    project_id: str = "project_001"
    title: str = ""
    domain: str = ""
    problem: str = ""
    objective: str = ""
    methods: list[str] = Field(default_factory=list)
    tools: list[str] = Field(default_factory=list)
    instruments: list[str] = Field(default_factory=list)
    results: list[str] = Field(default_factory=list)
    impact: str = ""
    challenges: list[str] = Field(default_factory=list)
    lessons: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)
    evidence_sources: list[str] = Field(default_factory=list)


class CandidateConstraints(BaseModel):
    do_not_mention: list[str] = Field(default_factory=list)
    preferred_style: str = ""
    target_roles: list[str] = Field(default_factory=list)


class CandidateProfile(BaseModel):
    profile_id: str = "default"
    name: str = ""
    education: list[str] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    research_focus: list[str] = Field(default_factory=list)
    projects: list[ProjectProfile] = Field(default_factory=list)
    publications: list[str] = Field(default_factory=list)
    work_experience: list[str] = Field(default_factory=list)
    teaching: list[str] = Field(default_factory=list)
    awards: list[str] = Field(default_factory=list)
    behavioral_stories: list[str] = Field(default_factory=list)
    interview_insights: list[str] = Field(default_factory=list)
    summary_notes: str = ""
    constraints: CandidateConstraints = Field(default_factory=CandidateConstraints)


class JobDescription(BaseModel):
    jd_id: str = "jd_001"
    company: str = ""
    job_title: str = ""
    domain: str = ""
    company_overview: str = ""
    responsibilities: list[str] = Field(default_factory=list)
    required_skills: list[str] = Field(default_factory=list)
    preferred_skills: list[str] = Field(default_factory=list)
    culture_signals: list[str] = Field(default_factory=list)
    likely_questions: list[str] = Field(default_factory=list)
    matching_projects: list[str] = Field(default_factory=list)
    public_research: list[str] = Field(default_factory=list)
    similar_roles: list[str] = Field(default_factory=list)
    market_interview_questions: list[str] = Field(default_factory=list)


class InterviewerBrief(BaseModel):
    name: str
    role_guess: str = ""
    public_signals: list[str] = Field(default_factory=list)
    interview_angles: list[str] = Field(default_factory=list)
    risk_warning: str = ""


class PublicSource(BaseModel):
    id: str
    url: str = ""
    title: str
    domain: str = ""
    source_type: Literal["official_job", "official_company", "investor", "regulatory", "news", "linkedin", "database", "wiki", "background", "unknown"] = "unknown"
    confidence: float = Field(default=0.4, ge=0, le=1)
    retrieved_at: str
    used_for: list[str] = Field(default_factory=list)
    excerpt: str = ""


class JdRecord(BaseModel):
    jd_id: str
    document_id: str
    source_url: str = ""
    source_name: str = ""
    jd: JobDescription
    raw_text: str
    research_notes: list[str] = Field(default_factory=list)
    interview_focus: list[str] = Field(default_factory=list)
    interviewer_research: list[InterviewerBrief] = Field(default_factory=list)
    public_sources: list[PublicSource] = Field(default_factory=list)
    status: Literal["draft", "ready", "needs_review", "error"] = "draft"
    updated_at: str


class JdTextRequest(BaseModel):
    name: str = "job-description.txt"
    text: str = Field(min_length=1)


class JdUrlRequest(BaseModel):
    url: str = Field(min_length=1)


class JdFileRequest(BaseModel):
    path: str = Field(min_length=1)


class JdUpdateRequest(BaseModel):
    source_name: str | None = None
    source_url: str | None = None
    raw_text: str | None = None
    jd: dict | None = None
    research_notes: list[str] | None = None
    interview_focus: list[str] | None = None
    status: Literal["draft", "ready", "needs_review", "error"] | None = None


class ProfileNotesRequest(BaseModel):
    notes: str = Field(min_length=1)


ProfileCategory = Literal[
    "education",
    "skills",
    "research_focus",
    "publications",
    "work_experience",
    "teaching",
    "awards",
    "behavioral_stories",
    "interview_insights",
]


class ProfileItemRequest(BaseModel):
    category: ProfileCategory
    value: str = Field(min_length=1)


class ProfileItemDeleteRequest(ProfileItemRequest):
    pass


class ProfileItemUpdateRequest(BaseModel):
    original_category: ProfileCategory
    original_value: str = Field(min_length=1)
    category: ProfileCategory
    value: str = Field(min_length=1)


class ProfileCandidateUpdate(BaseModel):
    id: str
    evidence_id: str = ""
    category: ProfileCategory
    title: str = ""
    content: str
    optimized_content: str = ""
    rationale: str = ""
    confidence: Literal["high", "medium", "low"] = "medium"
    source_name: str = ""
    status: Literal["candidate", "confirmed", "needs_clarification", "rejected", "archived", "updated"] = "candidate"
    source_ids: list[str] = Field(default_factory=list)
    extracted_fields: list[str] = Field(default_factory=list)
    missing_details: list[str] = Field(default_factory=list)
    recommended_action: Literal["confirm", "ask_follow_up", "merge", "reject"] = "confirm"
    follow_up_questions: list[str] = Field(default_factory=list)


class SourceRecord(BaseModel):
    id: str
    source_type: Literal["user_note", "resume", "file", "link", "image", "interview_transcript", "practice_answer", "manual", "jd"]
    title: str
    raw_text: str = ""
    file_path: str = ""
    url: str = ""
    trust_level: Literal["user_confirmed", "ai_extracted", "external_public", "unverified"] = "unverified"
    created_at: str
    extracted_at: str = ""


class ProfileEvidence(BaseModel):
    id: str
    type: Literal["skill", "work_project", "story", "education", "award", "research", "publication", "insight", "teaching"]
    status: Literal["candidate", "confirmed", "needs_clarification", "rejected", "archived", "updated"] = "candidate"
    title: str
    canonical_name: str = ""
    category: ProfileCategory
    cluster: str = ""
    source_ids: list[str] = Field(default_factory=list)
    confidence: float = Field(default=0.55, ge=0, le=1)
    strength: Literal["strong", "medium", "thin", "unsupported"] = "thin"
    tools: list[str] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    domains: list[str] = Field(default_factory=list)
    actions: list[str] = Field(default_factory=list)
    metrics: list[str] = Field(default_factory=list)
    impact: str = ""
    context: str = ""
    dates: str = ""
    company: str = ""
    role: str = ""
    location: str = ""
    interview_use_cases: list[str] = Field(default_factory=list)
    linked_experience_ids: list[str] = Field(default_factory=list)
    content: str = ""
    missing_details: list[str] = Field(default_factory=list)
    follow_up_questions: list[str] = Field(default_factory=list)
    created_at: str
    updated_at: str


class ProfileEvidenceTransitionRequest(BaseModel):
    status: Literal["confirmed", "needs_clarification", "rejected", "archived", "updated"]
    content: str | None = None
    note: str = ""


class ProfileEvidenceListResponse(BaseModel):
    items: list[ProfileEvidence] = Field(default_factory=list)


class JDRequirement(BaseModel):
    id: str
    raw_text: str
    category: Literal["responsibility", "skill", "qualification", "domain", "soft_skill", "hidden_signal"]
    importance: Literal["must_have", "important", "nice_to_have", "unknown"] = "unknown"
    normalized_skills: list[str] = Field(default_factory=list)
    normalized_domains: list[str] = Field(default_factory=list)
    tools: list[str] = Field(default_factory=list)
    years_required: str = ""
    degree_required: str = ""
    evidence_needed: list[str] = Field(default_factory=list)
    transferable_evidence_allowed: bool = True
    interview_question_seeds: list[str] = Field(default_factory=list)


class MatchResult(BaseModel):
    requirement_id: str
    requirement: str
    category: str
    match_type: Literal["direct", "transferable", "weak", "missing", "unsupported"]
    strength: Literal["strong", "medium", "thin", "missing"] = "missing"
    matched_evidence_ids: list[str] = Field(default_factory=list)
    matched_evidence: list[str] = Field(default_factory=list)
    reasoning: str = ""
    gap: str = ""
    recommended_action: Literal["practice", "add_evidence", "deep_dive", "rewrite_resume", "ignore"] = "add_evidence"
    evidence_quality_score: float = Field(default=0, ge=0, le=1)


class JdMatchResponse(BaseModel):
    jd_id: str
    requirements: list[JDRequirement] = Field(default_factory=list)
    matches: list[MatchResult] = Field(default_factory=list)
    summary: dict[str, int] = Field(default_factory=dict)


class InterviewerResearchRequest(BaseModel):
    names: list[str] = Field(default_factory=list)


class InterviewerResearchResponse(BaseModel):
    interviewers: list[InterviewerBrief] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class InterviewAnswerReviewRequest(BaseModel):
    question: str = Field(min_length=1)
    answer: str = Field(min_length=1)
    jd_id: str | None = None
    source: Literal["practice", "code", "session", "profile"] = "practice"
    save_session: bool = False


class InterviewAnswerReviewResponse(BaseModel):
    score: int = Field(ge=1, le=5)
    strengths: list[str] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)
    follow_up_questions: list[str] = Field(default_factory=list)
    profile_updates: list[str] = Field(default_factory=list)
    suggested_rewrite: str = ""
    risk_warning: str = ""
    context_refs: list[str] = Field(default_factory=list)
    unsupported_claims: list[str] = Field(default_factory=list)


class PracticePlanRequest(BaseModel):
    jd_id: str | None = None
    focus_modes: list[str] = Field(default_factory=list)
    include_coding: bool = True
    difficulty: Literal["easy", "medium", "hard"] = "medium"
    question_type: str = "all"
    sources: list[str] = Field(default_factory=list)
    count: int = Field(default=7, ge=1, le=12)


class PracticePlanItem(BaseModel):
    question: str
    category: str = "general"
    goal: str = ""
    constraints: list[str] = Field(default_factory=list)
    examples: list[str] = Field(default_factory=list)
    hints: list[str] = Field(default_factory=list)
    starter_code: str = ""


class PracticePlanResponse(BaseModel):
    strategy: str
    items: list[PracticePlanItem] = Field(default_factory=list)


class PracticeQuestionRecord(BaseModel):
    id: str
    jd_id: str | None = None
    source: str = "manual"
    type: str = "manual"
    difficulty: Literal["easy", "medium", "hard"] = "medium"
    text: str
    goal: str = ""
    related_profile_fact_ids: list[str] = Field(default_factory=list)
    related_jd_signal_ids: list[str] = Field(default_factory=list)
    created_at: str


class PracticeQuestionSaveRequest(BaseModel):
    text: str = Field(min_length=1)
    jd_id: str | None = None
    source: str = "manual"
    type: str = "manual"
    difficulty: Literal["easy", "medium", "hard"] = "medium"
    goal: str = ""


class PracticeQuestionSaveResponse(BaseModel):
    question: PracticeQuestionRecord


class PracticeQuestionUpdateRequest(BaseModel):
    text: str | None = None
    jd_id: str | None = None
    source: str | None = None
    type: str | None = None
    difficulty: Literal["easy", "medium", "hard"] | None = None
    goal: str | None = None


class SessionSummaryResponse(BaseModel):
    session_id: str
    transcript_count: int
    answer_count: int
    review_count: int = 0
    interviewer_questions: list[str] = Field(default_factory=list)
    candidate_notes: list[str] = Field(default_factory=list)
    suggested_profile_updates: list[str] = Field(default_factory=list)
    follow_up_prep: list[str] = Field(default_factory=list)


class AnswerPayload(BaseModel):
    confidence: Literal["high", "medium", "low"] = "low"
    key_bullets: list[str] = Field(default_factory=list)
    short_answer: str = ""
    follow_up_prep: list[str] = Field(default_factory=list)
    risk_warning: str = ""


class IngestTextRequest(BaseModel):
    name: str
    document_type: Literal["resume", "jd", "project", "notes", "other"]
    text: str = Field(min_length=1)


class IngestFileRequest(BaseModel):
    path: str
    document_type: Literal["resume", "jd", "project", "notes", "other"]


class IngestUrlRequest(BaseModel):
    url: str = Field(min_length=1)
    document_type: Literal["resume", "jd", "project", "notes", "other"] = "resume"


class IngestResponse(BaseModel):
    document_id: str
    chunks_indexed: int
    profile: CandidateProfile | None = None
    jd: JobDescription | None = None


class DocumentRecord(BaseModel):
    document_id: str
    name: str
    document_type: str
    document_scope: Literal["profile", "target_jd", "general"] = "general"
    preview: str = ""
    word_count: int = 0
    section_count: int = 0


class DocumentDetailRecord(DocumentRecord):
    text: str = ""


class DocumentUpdateRequest(BaseModel):
    name: str | None = None
    document_type: Literal["resume", "jd", "project", "notes", "other"] | None = None
    text: str | None = None


class ProfileIntakeRequest(BaseModel):
    content: str = Field(min_length=1)
    source_type: Literal["auto", "memory", "link", "file", "text"] = "auto"
    jd_id: str | None = None


class ProfileFileUploadRequest(BaseModel):
    name: str = Field(min_length=1)
    content_base64: str = Field(min_length=1)
    jd_id: str | None = None


class ProfileIntakeResponse(BaseModel):
    source_type: Literal["memory", "link", "file", "text"]
    document_id: str = ""
    document_type: Literal["resume", "jd", "project", "notes", "other"] = "notes"
    chunks_indexed: int = 0
    word_count: int = 0
    section_count: int = 0
    summary: str = ""
    review: InterviewAnswerReviewResponse
    profile_candidates: list[ProfileCandidateUpdate] = Field(default_factory=list)
    follow_up_questions: list[str] = Field(default_factory=list)


class GenerateAnswerRequest(BaseModel):
    question: str = Field(min_length=1)
    jd_id: str | None = None
    question_type: QuestionType = QuestionType.UNKNOWN
    recent_conversation: list[TranscriptEvent] = Field(default_factory=list)
    live_context: str = ""
    answer_mode: Literal["conservative", "resume_expand", "all_round"] = "resume_expand"


class GenerateAnswerResponse(BaseModel):
    answer: AnswerPayload
    retrieved_context: list[str] = Field(default_factory=list)


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    message: str = Field(min_length=1)
    jd_id: str | None = None
    question_type: QuestionType = QuestionType.UNKNOWN
    history: list[ChatMessage] = Field(default_factory=list)
    live_context: str = ""
    answer_mode: Literal["conservative", "resume_expand", "all_round"] = "resume_expand"
    answer_language: Literal["auto", "English", "Chinese"] = "auto"
    save_session: bool = True


class ChatResponse(BaseModel):
    message: str
    answer: AnswerPayload
    retrieved_context: list[str] = Field(default_factory=list)


class MobileCodeBlock(BaseModel):
    language: str = "text"
    code: str = ""


class MobileChatBubble(BaseModel):
    role: Literal["user", "assistant", "system"] = "system"
    text: str = ""
    kind: Literal["question", "answer", "code", "system"] = "system"
    timestamp: float = Field(default_factory=time.time)


class MobileCompanionState(BaseModel):
    session_id: str = "default"
    status: str = ""
    question: str = ""
    transcript: str = ""
    translation: str = ""
    answer: str = ""
    answer_streaming: bool = False
    mode: Literal["answer", "code"] = "answer"
    merged: bool = False
    local_hidden: bool = False
    desktop_visible: bool = True
    capture_exclusion: bool = False
    click_through: bool = False
    code_prompt: str = ""
    code_status: str = ""
    code_blocks: list[MobileCodeBlock] = Field(default_factory=list)
    messages: list[MobileChatBubble] = Field(default_factory=list)
    sync_version: int = 0
    updated_at: float = Field(default_factory=time.time)


class MobileInfoResponse(BaseModel):
    enabled: bool = True
    local_url: str = ""
    lan_urls: list[str] = Field(default_factory=list)
    token: str | None = None
    privacy_note: str = ""


MobileActionType = Literal[
    "send_prompt",
    "analyze_screen",
    "open_code",
    "set_merge",
    "hide_desktop",
    "show_desktop",
    "show_overlay",
    "hide_overlay",
    "enable_capture_exclusion",
    "disable_capture_exclusion",
    "toggle_click_through",
    "open_privacy_test",
    "clear",
]


class MobileActionRequest(BaseModel):
    type: MobileActionType
    text: str = ""
    value: bool | None = None


class MobileActionEnvelope(BaseModel):
    id: str
    action: MobileActionRequest
    created_at: float = Field(default_factory=time.time)


class MobileActionDrainResponse(BaseModel):
    actions: list[MobileActionEnvelope] = Field(default_factory=list)


class TranscriptTranslateRequest(BaseModel):
    text: str = Field(min_length=1)
    target_language: Literal["auto", "English", "Chinese"] = "auto"


class TranscriptTranslateResponse(BaseModel):
    source_language: Literal["English", "Chinese", "Mixed"]
    target_language: Literal["English", "Chinese"]
    translated_text: str


class TranscribeFileRequest(BaseModel):
    path: str = Field(min_length=1)
    source: AudioSource = AudioSource.SYSTEM_OUTPUT
    model_size: str = "medium"


class AudioCaptureRequest(BaseModel):
    source: AudioSource = AudioSource.SYSTEM_OUTPUT
    device_name: str | None = None
    model_size: str = "small"
    sample_rate: int = Field(default=16000, ge=8000, le=48000)
    chunk_seconds: float = Field(default=8.0, ge=1.0, le=15.0)
    slice_seconds: float = Field(default=0.35, ge=0.2, le=2.0)
    silence_seconds: float = Field(default=0.65, ge=0.25, le=3.0)
    min_utterance_seconds: float = Field(default=0.35, ge=0.2, le=3.0)
    partial_seconds: float = Field(default=0.65, ge=0.45, le=8.0)
    energy_threshold: float = Field(default=0.0004, ge=0.0, le=1.0)


class AudioCaptureStopRequest(BaseModel):
    source: AudioSource = AudioSource.SYSTEM_OUTPUT


class AudioProbeRequest(BaseModel):
    source: AudioSource = AudioSource.SYSTEM_OUTPUT
    device_name: str | None = None
    sample_rate: int = Field(default=16000, ge=8000, le=48000)
    duration_seconds: float = Field(default=1.5, ge=0.25, le=5.0)


class AudioProbeResponse(BaseModel):
    source: AudioSource
    device_name: str | None = None
    sample_rate: int
    frames: int
    rms: float
    peak: float
    has_signal: bool
    error: str = ""


class AudioCaptureStatus(BaseModel):
    source: AudioSource
    active: bool
    started_at: float | None = None
    model_size: str = "medium"
    device_name: str | None = None
    phase: str = "idle"
    events_emitted: int = 0
    last_text: str = ""
    last_error: str = ""
    last_latency_ms: int = 0


class HealthResponse(BaseModel):
    ok: bool
    mock_llm: bool
    data_dir: str
    transcript_storage: bool
    raw_audio_storage: bool


class AppSettingsResponse(BaseModel):
    has_deepseek_api_key: bool
    deepseek_base_url: str
    deepseek_model_chat: str
    deepseek_model_reasoner: str
    data_dir: str
    config_dir: str
    store_transcript: bool
    store_audio: bool
    mask_sensitive_info: bool
    mock_llm: bool
    asr_device: Literal["auto", "cuda", "cpu"] = "auto"
    asr_allow_cpu_fallback: bool = True
    asr_compute_type: str = "float16"
    asr_cpu_compute_type: str = "int8"


class AppSettingsUpdateRequest(BaseModel):
    deepseek_api_key: str | None = None
    clear_deepseek_api_key: bool = False
    deepseek_base_url: str | None = None
    deepseek_model_chat: str | None = None
    deepseek_model_reasoner: str | None = None
    data_dir: str | None = None
    store_transcript: bool | None = None
    store_audio: bool | None = None
    mask_sensitive_info: bool | None = None
    asr_device: Literal["auto", "cuda", "cpu"] | None = None
    asr_allow_cpu_fallback: bool | None = None
    asr_compute_type: str | None = None
    asr_cpu_compute_type: str | None = None
