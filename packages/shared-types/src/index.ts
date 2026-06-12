export type AudioSource = "mic_input" | "system_output" | "virtual_audio";

export type QuestionType =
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

export interface TranscriptEvent {
  id: string;
  timestamp: number;
  source: AudioSource;
  speaker: string;
  text: string;
  is_final: boolean;
  confidence: number;
}

export interface AudioCaptureRequest {
  source: AudioSource;
  device_name?: string | null;
  model_size?: string;
  sample_rate?: number;
  chunk_seconds?: number;
  slice_seconds?: number;
  silence_seconds?: number;
  min_utterance_seconds?: number;
  partial_seconds?: number;
  energy_threshold?: number;
}

export interface AudioCaptureStopRequest {
  source: AudioSource;
}

export interface AudioProbeRequest {
  source: AudioSource;
  device_name?: string | null;
  sample_rate?: number;
  duration_seconds?: number;
}

export interface AudioProbeResponse {
  source: AudioSource;
  device_name?: string | null;
  sample_rate: number;
  frames: number;
  rms: number;
  peak: number;
  has_signal: boolean;
  error: string;
}

export interface AudioCaptureStatus {
  source: AudioSource;
  active: boolean;
  started_at?: number | null;
  model_size: string;
  device_name?: string | null;
  phase: string;
  events_emitted: number;
  last_text: string;
  last_error: string;
  last_latency_ms: number;
}

export interface AppSettingsResponse {
  has_deepseek_api_key: boolean;
  deepseek_base_url: string;
  deepseek_model_chat: string;
  deepseek_model_reasoner: string;
  data_dir: string;
  config_dir: string;
  store_transcript: boolean;
  store_audio: boolean;
  mask_sensitive_info: boolean;
  mock_llm: boolean;
  asr_device: "auto" | "cuda" | "cpu";
  asr_allow_cpu_fallback: boolean;
  asr_compute_type: string;
  asr_cpu_compute_type: string;
}

export interface AppSettingsUpdateRequest {
  deepseek_api_key?: string | null;
  clear_deepseek_api_key?: boolean;
  deepseek_base_url?: string | null;
  deepseek_model_chat?: string | null;
  deepseek_model_reasoner?: string | null;
  data_dir?: string | null;
  store_transcript?: boolean | null;
  store_audio?: boolean | null;
  mask_sensitive_info?: boolean | null;
  asr_device?: "auto" | "cuda" | "cpu" | null;
  asr_allow_cpu_fallback?: boolean | null;
  asr_compute_type?: string | null;
  asr_cpu_compute_type?: string | null;
}

export interface AnswerPayload {
  confidence: "high" | "medium" | "low";
  key_bullets: string[];
  short_answer: string;
  follow_up_prep: string[];
  risk_warning: string;
}

export interface ProjectProfile {
  project_id: string;
  title: string;
  domain: string;
  problem: string;
  objective: string;
  methods: string[];
  tools: string[];
  instruments: string[];
  results: string[];
  impact: string;
  challenges: string[];
  lessons: string[];
  keywords: string[];
  evidence_sources: string[];
}

export interface CandidateProfile {
  profile_id: string;
  name: string;
  education: string[];
  skills: string[];
  research_focus: string[];
  projects: ProjectProfile[];
  publications: string[];
  work_experience: string[];
  teaching: string[];
  awards: string[];
  behavioral_stories: string[];
  interview_insights: string[];
  summary_notes: string;
  constraints: {
    do_not_mention: string[];
    preferred_style: string;
    target_roles: string[];
  };
}

export interface JobDescription {
  jd_id: string;
  company: string;
  job_title: string;
  domain: string;
  company_overview: string;
  responsibilities: string[];
  required_skills: string[];
  preferred_skills: string[];
  culture_signals: string[];
  likely_questions: string[];
  matching_projects: string[];
  public_research: string[];
  similar_roles: string[];
  market_interview_questions: string[];
}

export interface InterviewerBrief {
  name: string;
  role_guess: string;
  public_signals: string[];
  interview_angles: string[];
  risk_warning: string;
}

export interface PublicSource {
  id: string;
  url: string;
  title: string;
  domain: string;
  source_type: "official_job" | "official_company" | "investor" | "regulatory" | "news" | "linkedin" | "database" | "wiki" | "background" | "unknown";
  confidence: number;
  retrieved_at: string;
  used_for: string[];
  excerpt: string;
}

export interface JdRecord {
  jd_id: string;
  document_id: string;
  source_url: string;
  source_name: string;
  jd: JobDescription;
  raw_text: string;
  research_notes: string[];
  interview_focus: string[];
  interviewer_research: InterviewerBrief[];
  public_sources: PublicSource[];
  status: "draft" | "ready" | "needs_review" | "error";
  updated_at: string;
}

export interface JdTextRequest {
  name: string;
  text: string;
}

export interface JdUrlRequest {
  url: string;
}

export interface JdFileRequest {
  path: string;
}

export interface JdUpdateRequest {
  source_name?: string;
  source_url?: string;
  raw_text?: string;
  jd?: Partial<JobDescription>;
  research_notes?: string[];
  interview_focus?: string[];
  status?: JdRecord["status"];
}

export interface ProfileNotesRequest {
  notes: string;
}

export type ProfileListCategory =
  | "education"
  | "skills"
  | "research_focus"
  | "publications"
  | "work_experience"
  | "teaching"
  | "awards"
  | "behavioral_stories"
  | "interview_insights";

export interface ProfileItemRequest {
  category: ProfileListCategory;
  value: string;
}

export interface ProfileItemUpdateRequest {
  original_category: ProfileListCategory;
  original_value: string;
  category: ProfileListCategory;
  value: string;
}

export interface InterviewerResearchRequest {
  names: string[];
}

export interface InterviewerResearchResponse {
  interviewers: InterviewerBrief[];
  notes: string[];
}

export interface InterviewAnswerReviewRequest {
  question: string;
  answer: string;
  jd_id?: string | null;
  source?: "practice" | "code" | "session" | "profile";
  save_session?: boolean;
}

export interface InterviewAnswerReviewResponse {
  score: number;
  strengths: string[];
  gaps: string[];
  follow_up_questions: string[];
  profile_updates: string[];
  suggested_rewrite: string;
  risk_warning: string;
  context_refs: string[];
  unsupported_claims: string[];
}

export interface SessionSummaryResponse {
  session_id: string;
  transcript_count: number;
  answer_count: number;
  review_count: number;
  interviewer_questions: string[];
  candidate_notes: string[];
  suggested_profile_updates: string[];
  follow_up_prep: string[];
}

export interface ChatMessage {
  role: "user" | "assistant";
  content: string;
}

export type AnswerExpansionMode = "conservative" | "resume_expand" | "all_round";

export interface ChatRequest {
  message: string;
  jd_id?: string;
  question_type?: QuestionType;
  history?: ChatMessage[];
  live_context?: string;
  answer_mode?: AnswerExpansionMode;
  answer_language?: "auto" | "English" | "Chinese";
  save_session?: boolean;
}

export interface ChatResponse {
  message: string;
  answer: AnswerPayload;
  retrieved_context: string[];
}

export interface MobileCodeBlock {
  language: string;
  code: string;
}

export interface MobileChatBubble {
  role: "user" | "assistant" | "system";
  text: string;
  kind: "question" | "answer" | "code" | "system";
  timestamp: number;
}

export interface MobileCompanionState {
  session_id: string;
  status: string;
  question: string;
  transcript: string;
  translation: string;
  answer: string;
  answer_streaming: boolean;
  mode: "answer" | "code";
  merged: boolean;
  local_hidden: boolean;
  desktop_visible: boolean;
  capture_exclusion: boolean;
  click_through: boolean;
  code_prompt: string;
  code_status: string;
  code_blocks: MobileCodeBlock[];
  messages: MobileChatBubble[];
  sync_version: number;
  updated_at: number;
}

export interface MobileInfoResponse {
  enabled: boolean;
  local_url: string;
  lan_urls: string[];
  token?: string | null;
  privacy_note: string;
}

export type MobileActionType =
  | "send_prompt"
  | "analyze_screen"
  | "open_code"
  | "set_merge"
  | "hide_desktop"
  | "show_desktop"
  | "show_overlay"
  | "hide_overlay"
  | "enable_capture_exclusion"
  | "disable_capture_exclusion"
  | "toggle_click_through"
  | "open_privacy_test"
  | "clear";

export interface MobileActionRequest {
  type: MobileActionType;
  text?: string;
  value?: boolean | null;
}

export interface MobileActionEnvelope {
  id: string;
  action: MobileActionRequest;
  created_at: number;
}

export interface MobileActionDrainResponse {
  actions: MobileActionEnvelope[];
}

export interface PracticePlanRequest {
  jd_id?: string | null;
  focus_modes?: string[];
  include_coding?: boolean;
  difficulty?: "easy" | "medium" | "hard";
  question_type?: string;
  sources?: string[];
  count?: number;
}

export interface PracticePlanItem {
  question: string;
  category: string;
  goal: string;
  constraints: string[];
  examples: string[];
  hints: string[];
  starter_code: string;
}

export interface PracticePlanResponse {
  strategy: string;
  items: PracticePlanItem[];
}

export interface PracticeQuestionRecord {
  id: string;
  jd_id?: string | null;
  source: string;
  type: string;
  difficulty: "easy" | "medium" | "hard";
  text: string;
  goal: string;
  related_profile_fact_ids: string[];
  related_jd_signal_ids: string[];
  created_at: string;
}

export interface PracticeQuestionUpdateRequest {
  text?: string;
  jd_id?: string | null;
  source?: string;
  type?: string;
  difficulty?: "easy" | "medium" | "hard";
  goal?: string;
}

export interface TranscriptTranslateRequest {
  text: string;
  target_language?: "auto" | "English" | "Chinese";
}

export interface TranscriptTranslateResponse {
  source_language: "English" | "Chinese" | "Mixed";
  target_language: "English" | "Chinese";
  translated_text: string;
}

export interface IngestTextRequest {
  name: string;
  document_type: "resume" | "jd" | "project" | "notes" | "other";
  text: string;
}

export interface IngestUrlRequest {
  url: string;
  document_type: "resume" | "jd" | "project" | "notes" | "other";
}

export interface IngestFileRequest {
  path: string;
  document_type: "resume" | "jd" | "project" | "notes" | "other";
}

export interface IngestTextResponse {
  document_id: string;
  chunks_indexed: number;
  profile?: CandidateProfile;
  jd?: JobDescription;
}

export interface DocumentRecord {
  document_id: string;
  name: string;
  document_type: string;
  document_scope: "profile" | "target_jd" | "general";
  preview: string;
  word_count: number;
  section_count: number;
}

export interface DocumentDetailRecord extends DocumentRecord {
  text: string;
}

export interface DocumentUpdateRequest {
  name?: string;
  document_type?: "resume" | "jd" | "project" | "notes" | "other";
  text?: string;
}

export interface ProfileIntakeRequest {
  content: string;
  source_type?: "auto" | "memory" | "link" | "file" | "text";
  jd_id?: string | null;
}

export interface ProfileFileUploadRequest {
  name: string;
  content_base64: string;
  jd_id?: string | null;
}

export interface ProfileCandidateUpdate {
  id: string;
  evidence_id: string;
  category: ProfileListCategory;
  title: string;
  content: string;
  optimized_content: string;
  rationale: string;
  confidence: "high" | "medium" | "low";
  source_name: string;
  status: "candidate" | "confirmed" | "needs_clarification" | "rejected" | "archived" | "updated";
  source_ids: string[];
  extracted_fields: string[];
  missing_details: string[];
  recommended_action: "confirm" | "ask_follow_up" | "merge" | "reject";
  follow_up_questions: string[];
}

export interface ProfileEvidence {
  id: string;
  type: "skill" | "work_project" | "story" | "education" | "award" | "research" | "publication" | "insight" | "teaching";
  status: "candidate" | "confirmed" | "needs_clarification" | "rejected" | "archived" | "updated";
  title: string;
  canonical_name: string;
  category: ProfileListCategory;
  cluster: string;
  source_ids: string[];
  confidence: number;
  strength: "strong" | "medium" | "thin" | "unsupported";
  tools: string[];
  skills: string[];
  domains: string[];
  actions: string[];
  metrics: string[];
  impact: string;
  context: string;
  dates: string;
  company: string;
  role: string;
  location: string;
  interview_use_cases: string[];
  linked_experience_ids: string[];
  content: string;
  missing_details: string[];
  follow_up_questions: string[];
  created_at: string;
  updated_at: string;
}

export interface JDRequirement {
  id: string;
  raw_text: string;
  category: "responsibility" | "skill" | "qualification" | "domain" | "soft_skill" | "hidden_signal";
  importance: "must_have" | "important" | "nice_to_have" | "unknown";
  normalized_skills: string[];
  normalized_domains: string[];
  tools: string[];
  years_required: string;
  degree_required: string;
  evidence_needed: string[];
  transferable_evidence_allowed: boolean;
  interview_question_seeds: string[];
}

export interface MatchResult {
  requirement_id: string;
  requirement: string;
  category: string;
  match_type: "direct" | "transferable" | "weak" | "missing" | "unsupported";
  strength: "strong" | "medium" | "thin" | "missing";
  matched_evidence_ids: string[];
  matched_evidence: string[];
  reasoning: string;
  gap: string;
  recommended_action: "practice" | "add_evidence" | "deep_dive" | "rewrite_resume" | "ignore";
  evidence_quality_score: number;
}

export interface JdMatchResponse {
  jd_id: string;
  requirements: JDRequirement[];
  matches: MatchResult[];
  summary: Record<string, number>;
}

export interface ProfileIntakeResponse {
  source_type: "memory" | "link" | "file" | "text";
  document_id: string;
  document_type: "resume" | "jd" | "project" | "notes" | "other";
  chunks_indexed: number;
  word_count: number;
  section_count: number;
  summary: string;
  review: InterviewAnswerReviewResponse;
  profile_candidates: ProfileCandidateUpdate[];
  follow_up_questions: string[];
}

export interface GenerateAnswerRequest {
  question: string;
  jd_id?: string | null;
  question_type?: QuestionType;
  recent_conversation?: TranscriptEvent[];
  live_context?: string;
  answer_mode?: AnswerExpansionMode;
}

export interface GenerateAnswerResponse {
  answer: AnswerPayload;
  retrieved_context: string[];
}
