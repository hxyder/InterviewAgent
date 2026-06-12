<script lang="ts">
  import { onMount } from "svelte";
  import { invoke } from "@tauri-apps/api/core";
  import { listen } from "@tauri-apps/api/event";
  import { getCurrentWindow, LogicalSize } from "@tauri-apps/api/window";
  import DashboardCard from "$lib/ui/DashboardCard.svelte";
  import IconBadge from "$lib/ui/IconBadge.svelte";
  import MetricTile from "$lib/ui/MetricTile.svelte";
  import type {
    AppSettingsResponse,
    AppSettingsUpdateRequest,
    AudioCaptureStatus,
    AudioProbeResponse,
    AudioSource,
    CandidateProfile,
    ChatResponse,
    ChatMessage,
    DocumentDetailRecord,
    DocumentRecord,
    IngestTextResponse,
    InterviewAnswerReviewResponse,
    InterviewerResearchResponse,
    JdMatchResponse,
    JdRecord,
    MobileActionDrainResponse,
    MobileActionEnvelope,
    MobileCodeBlock,
    MobileCompanionState,
    MobileInfoResponse,
    PracticePlanItem,
    PracticePlanResponse,
    PracticeQuestionRecord,
    ProfileCandidateUpdate,
    ProfileEvidence,
    ProfileIntakeResponse,
    ProfileListCategory,
    SessionSummaryResponse,
    TranscriptTranslateResponse,
    TranscriptEvent,
  } from "@shadowtwin/shared-types";

  type Health = {
    ok: boolean;
    mock_llm: boolean;
    data_dir: string;
    transcript_storage: boolean;
    raw_audio_storage: boolean;
  };

  type AudioStatus = {
    stack: Record<string, boolean | string | number>;
    devices: Array<{ name: string; source: AudioSource; is_default: boolean }>;
    capture?: AudioCaptureStatus[];
  };

  type SessionSnapshot = {
    transcripts?: TranscriptEvent[];
    answers?: SessionAnswerRecord[];
    reviews?: SessionReviewRecord[];
  };

  type SessionAnswerRecord = {
    question: string;
    answer: {
      confidence?: "high" | "medium" | "low";
      key_bullets?: string[];
      short_answer?: string;
      follow_up_prep?: string[];
      risk_warning?: string;
    };
  };
  type SessionReviewRecord = {
    question: string;
    answer: string;
    jd_id?: string | null;
    source?: "practice" | "code" | "session" | "profile";
    review: InterviewAnswerReviewResponse;
    created_at?: string;
  };

  type SettingsTab = "profile" | "jd" | "practice" | "code" | "session" | "system";
  type AnswerBlock = { type: "text" | "code"; value: string };
  type CodeToken = { text: string; kind: "plain" | "keyword" | "string" | "comment" | "number" | "operator" };
  type CodingSignature = {
    language: "python" | "javascript" | "java" | "cpp" | "generic";
    signature: string;
    name: string;
    params: string[];
    wrapper?: "class Solution";
  };
  type CodeWorkspaceSnapshot = {
    prompt: string;
    answer: string;
    codeBlocks: string[];
    explanation: string;
    status: string;
    updatedAt: string;
  };
  type ScreenTextCapture = {
    text: string;
    engine: string;
    line_count: number;
    image_path: string;
    width: number;
    height: number;
    error?: string | null;
  };
  type OverlayPrivacyTarget = "main" | "code-overlay" | "privacy-test-overlay" | "privacy-test-normal";
  type OverlayPrivacyStatus = {
    target: OverlayPrivacyTarget | string;
    visible: boolean;
    captureExclusionRequested: boolean;
    captureExclusionApplied: boolean;
    affinity?: number | null;
    clickThrough: boolean;
    hwnd?: string | null;
    error?: string | null;
  };
  type OverlayPrivacyReport = {
    statuses: OverlayPrivacyStatus[];
    logs: string[];
  };
  type PracticeMode = "profile_deep_dive" | "mock_interview" | "correction" | "scoring";
  type PracticeAnswerMode = "text" | "voice" | "code";
  type PracticeSessionKind = "interview" | "code";
  type JdSourceMode = "link" | "file" | "text";
  type JdAnalysisTab = "Responsibilities" | "Skills" | "Qualifications" | "Hidden Signals" | "Questions" | "Match Matrix";
  type AnswerExpansionMode = "conservative" | "resume_expand" | "all_round";
  type ReviewFilter = "all" | "interview" | "practice" | "code" | "prep" | "reviewed" | "unreviewed" | "evidence" | "strong" | "medium" | "weak";
  type ReviewBand = "strong" | "medium" | "weak" | "unreviewed";
  type ReviewTab = "overview" | "transcript" | "analysis" | "answer" | "reference" | "evidence";
  type PracticeGuidanceTab = "framework" | "hints" | "key_points";
  type InterviewerDetailTab = "about" | "experience" | "education" | "skills";
  type JdInsightFocus = "skills" | "responsibilities" | "questions" | "fit";
  type JdInsightItem = {
    title: string;
    meta: string;
    status?: string;
  };
  type JdMatchRow = {
    requirement: string;
    matchText: string;
    matchLabel: string;
    strength: "strong" | "medium" | "thin" | "missing";
    matchType?: "direct" | "transferable" | "weak" | "missing" | "unsupported";
    reasoning?: string;
    gap?: string;
    evidenceSource: string;
    answerTopic: string;
    kind: "skill" | "responsibility" | "preferred" | "question" | "signal";
    actionLabel: string;
    recommendedAction?: "practice" | "add_evidence" | "deep_dive" | "rewrite_resume" | "ignore";
  };
  type ReviewRow = {
    id: string;
    question: string;
    score: number | null;
    band: ReviewBand;
    answerText: string;
    source: "session" | "practice" | "code" | "profile";
    review?: InterviewAnswerReviewResponse;
    createdAt?: string;
    reviewIndex?: number;
    answerIndex?: number;
    jdId?: string | null;
    needsEvidence: boolean;
  };
  type ConsoleChatMessage = {
    id: string;
    role: "assistant" | "user";
    text: string;
    review?: InterviewAnswerReviewResponse;
    kind?: "normal" | "source" | "review" | "code";
  };
  type ProfileInputMode = "auto" | "memory" | "link" | "file" | "text";
  type ProfileDetailTab = "overview" | "evidence" | "stories" | "jd_matches" | "edit";
  type ProfileDetail = {
    originalCategory: ProfileListCategory;
    category: ProfileListCategory;
    originalValue: string;
    draftValue: string;
    draftFields: Record<string, string>;
  };
  type ProfileFieldSpec = {
    key: string;
    label: string;
    kind?: "short" | "long";
    placeholder?: string;
  };
  type SourceDetail = {
    record: DocumentDetailRecord;
    draftName: string;
    draftType: "resume" | "jd" | "project" | "notes" | "other";
    draftText: string;
  };
  type PracticeQuestionDetail = {
    record: PracticeQuestionRecord;
    draftText: string;
    draftType: string;
    draftDifficulty: "easy" | "medium" | "hard";
    draftGoal: string;
  };
  type ProfileRecord = {
    id: string;
    category: ProfileListCategory;
    rawValue: string;
    title: string;
    meta: string;
    description: string;
    confidence: string;
    tags: string[];
    tone: UiTone;
    editable: boolean;
  };
  type ProfileRecordFact = {
    label: string;
    value: string;
  };
  type ProfileCandidateCard = ProfileCandidateUpdate & {
    saved?: boolean;
    skipped?: boolean;
  };
  type UiTone = "blue" | "violet" | "cyan" | "green" | "amber" | "rose";

  const defaultWorkerUrl = "http://127.0.0.1:8765";
  const codeWorkspaceStorageKey = "shadowtwin.codeWorkspace";
  const answerExpansionModeStorageKey = "shadowtwin.answerExpansionMode";
  const startupCommand = "pnpm run dev";
  const mobileStatePublishMinMs = 360;
  const mobileActionPollMs = 520;
  const autoAnswerDelayMs = 520;
  const liveDraftDelayMs = 240;
  const translationDelayMs = 180;
  const translationCacheLimit = 80;
  const questionMergeGapSeconds = 9;

  let workerUrl = $state(defaultWorkerUrl);
  let health = $state<Health | null>(null);
  let appSettings = $state<AppSettingsResponse | null>(null);
  let settingsStatus = $state("");
  let deepseekApiKeyDraft = $state("");
  let deepseekBaseUrlDraft = $state("https://api.deepseek.com");
  let deepseekChatModelDraft = $state("deepseek-chat");
  let deepseekReasonerModelDraft = $state("deepseek-reasoner");
  let asrDeviceDraft = $state<"auto" | "cuda" | "cpu">("auto");
  let asrAllowCpuFallbackDraft = $state(true);
  let audioStatus = $state<AudioStatus | null>(null);
  let captureStatuses = $state<AudioCaptureStatus[]>([]);
  let probeResults = $state<Partial<Record<AudioSource, AudioProbeResponse>>>({});
  let status = $state("Starting...");
  let busy = $state(false);
  let answering = $state(false);
  let settingsOpen = $state(false);
  let isConsoleWindow = $state(false);
  let isCodeOverlayWindow = $state(false);
  let isPrivacyTestWindow = $state(false);
  let privacyTestKind = $state<"normal" | "protected">("normal");
  let settingsTab = $state<SettingsTab>("profile");
  let overlayToolsOpen = $state(false);
  let overlayPrivacyStatuses = $state<OverlayPrivacyStatus[]>([]);
  let overlayPrivacyLogs = $state<string[]>([]);
  let overlayPrivacyBusy = $state(false);
  let answerExpansionMode = $state<AnswerExpansionMode>("resume_expand");
  let codeToolsOpen = $state(false);
  let codeWorkspaceDetailsOpen = $state(false);

  let jdUrl = $state("");
  let jdText = $state("");
  let jdTextName = $state("job-description.txt");
  let jdFilePath = $state("");
  let jdSourceMode = $state<JdSourceMode>("link");
  let jdAnalysisTab = $state<JdAnalysisTab>("Responsibilities");
  let jdRawEditorOpen = $state(false);
  let jds = $state<JdRecord[]>([]);
  let selectedJdId = $state("");
  let selectedJdMatch = $state<JdMatchResponse | null>(null);
  let jdDraftText = $state("");
  let jdDraftName = $state("");
  let interviewerNames = $state("");
  let selectedInterviewerName = $state("");
  let interviewerDetailTab = $state<InterviewerDetailTab>("about");
  let jdInsightFocus = $state<JdInsightFocus>("skills");

  let profile = $state<CandidateProfile | null>(null);
  let profileUrl = $state("");
  let profileFilePath = $state("");
  let profileFileType = $state<"resume" | "project" | "notes" | "other">("resume");
  let profileText = $state("");
  let profileNotes = $state("");
  let profileChatQuestion = $state("");
  let profileChatAnswer = $state("");
  let profileChatReview = $state<InterviewAnswerReviewResponse | null>(null);
  let profileItemCategory = $state<ProfileListCategory>("skills");
  let profileItemValue = $state("");
  let profileComposer = $state("");
  let profileInputMode = $state<ProfileInputMode>("auto");
  let profileCandidateQueue = $state<ProfileCandidateCard[]>([]);
  let activeProfileCandidateIndex = $state(0);
  let profileCandidateDraft = $state("");
  let profileFollowupDraft = $state("");
  let profileFlowStatus = $state("Ready for source evidence.");
  let profileSavedThisBatch = $state(0);
  let profileSkippedThisBatch = $state(0);
  let profileFileInput = $state<HTMLInputElement | null>(null);
  let profileImageInput = $state<HTMLInputElement | null>(null);
  let profileLibraryCategory = $state<ProfileListCategory>("work_experience");
  let profileRecordSearch = $state("");
  let profileRecordSort = $state<"latest" | "alpha">("latest");
  let profileListOpen = $state(true);
  let profileDetail = $state<ProfileDetail | null>(null);
  let profileDetailTab = $state<ProfileDetailTab>("overview");
  let profileEvidence = $state<ProfileEvidence[]>([]);
  let sourceDetail = $state<SourceDetail | null>(null);
  let sourceDocuments = $state<DocumentRecord[]>([]);
  let profileChatMessages = $state<ConsoleChatMessage[]>([
    {
      id: "profile-welcome",
      role: "assistant",
      text: "Send a story, rough notes, a link, or a local file path. I will digest it first; only high-quality, specific facts should be saved to Profile.",
    },
  ]);
  let practiceModes = $state<PracticeMode[]>(["mock_interview", "correction", "scoring"]);
  let practiceDifficulty = $state<"easy" | "medium" | "hard">("medium");
  let practiceQuestionType = $state("all");
  let practiceSourceFilters = $state(["position", "behavioral"]);
  let practiceQuestion = $state("");
  let practiceAnswer = $state("");
  let practiceReview = $state<InterviewAnswerReviewResponse | null>(null);
  let practiceComposer = $state("");
  let practiceCodeDraft = $state("");
  let practiceCodeLanguage = $state("Python");
  let practiceCodeNotes = $state("");
  let practiceCodeMode = $state(false);
  let practiceSessionKind = $state<PracticeSessionKind>("interview");
  let practiceAnswerMode = $state<PracticeAnswerMode>("text");
  let practiceGuidanceTab = $state<PracticeGuidanceTab>("framework");
  let practiceSetupOpen = $state(false);
  let practiceModesOpen = $state(false);
  let practicePlanOpen = $state(false);
  let practiceGuidanceOpen = $state(false);
  let practiceBankOpen = $state(false);
  let practiceConnectionsOpen = $state(false);
  let practiceRecentOpen = $state(false);
  let selectedQuestionBankKey = $state("behavioral");
  let practiceQuestions = $state<PracticeQuestionRecord[]>([]);
  let practicePlan = $state<PracticePlanItem[]>([]);
  let practiceQuestionDetail = $state<PracticeQuestionDetail | null>(null);
  let practiceStrategy = $state("");
  let activePracticeIndex = $state(0);
  let practiceChatMessages = $state<ConsoleChatMessage[]>([
    {
      id: "practice-welcome",
      role: "assistant",
      text: "Start a plan, then answer one question at a time. I will score, coach, deepen, and suggest Profile candidates only when the answer is strong enough.",
    },
  ]);
  let sessionSummary = $state<SessionSummaryResponse | null>(null);
  let sessionAnswers = $state<SessionAnswerRecord[]>([]);
  let sessionReviews = $state<SessionReviewRecord[]>([]);
  let reviewFilter = $state<ReviewFilter>("all");
  let activeReviewQuestionId = $state("");
  let reviewTab = $state<ReviewTab>("overview");
  let selectedReviewTheme = $state("");
  let diagnosticsOpen = $state(false);
  let codeWorkspaceSnapshot = $state<CodeWorkspaceSnapshot | null>(null);
  let codeWorkspacePromptDraft = $state("");
  let codeCaptureHint = $state("");
  let codeCaptureSegments = $state<string[]>([]);

  let messages = $state<ChatMessage[]>([]);
  let streamedAnswer = $state("");
  let streamedQuestion = $state("");
  let retrievedContext = $state<string[]>([]);

  let transcriptEvents = $state<TranscriptEvent[]>([]);
  let sessionLoaded = false;
  let lastObservedSystemTranscriptKey = "";
  let answeredAutoQuestionId = "";
  let pendingAutoQuestion = $state("");
  let autoAnswerTimer: number | undefined;
  let answerRunId = 0;
  let queuedAutoQuestion = $state("");
  let queuedAutoSpeculative = false;
  let answerAbortController: AbortController | null = null;
  let questionTranslation = $state<TranscriptTranslateResponse | null>(null);
  let questionTranslationSource = $state("");
  let translationTimer: number | undefined;
  let translationAbortController: AbortController | null = null;
  const translationCache = new Map<string, TranscriptTranslateResponse>();
  let codingPromptDraft = $state("");
  let manualPromptDraft = $state("");
  let manualPromptHint = $state("");
  let screenCapturing = $state(false);
  let overlayCodeSession = $state(false);
  let retainedCodeBlocks = $state<string[]>([]);
  let retainedCodePrompt = $state("");
  let codeWorkspaceChannel: BroadcastChannel | null = null;
  let codeWorkspacePublishTimer: number | undefined;
  let codeWorkspaceOpenRequest: Promise<void> | null = null;
  let codePromptProblemKey = $state("");
  let mobileInfo = $state<MobileInfoResponse | null>(null);
  let mobileHint = $state("");
  let mobileMergedView = $state(false);
  let localPrivacyMode = $state(false);
  let lastMobileStateKey = "";
  let lastMobileStatePublishedAt = 0;
  let mobilePublishInFlight = false;
  let mobileActionPollInFlight = false;

  const selectedJd = $derived(selectedJdId ? (jds.find((jd) => jd.jd_id === selectedJdId) ?? null) : null);
  const profileReady = $derived(Boolean(profile && (profile.skills.length || profile.projects.length || profile.summary_notes)));
  const currentProfileCandidate = $derived(profileCandidateQueue[activeProfileCandidateIndex] ?? null);
  const audioReady = $derived(Boolean(audioStatus?.stack.sounddevice && audioStatus?.stack.faster_whisper && audioStatus?.stack.silero_vad));
  const asrDevice = $derived(
    String(
      audioStatus?.stack.asr_active_device && audioStatus.stack.asr_active_device !== "not_loaded"
        ? audioStatus.stack.asr_active_device
        : audioStatus?.stack.asr_cuda_ready
          ? "cuda_ready"
          : "",
    ),
  );
  const asrLabel = $derived(asrDevice === "cuda" ? "GPU" : asrDevice === "cuda_ready" ? "GPU Ready" : asrDevice === "cpu" ? "CPU" : "Check");
  const activeCaptures = $derived(captureStatuses.filter((item) => item.active));
  const displayStatus = $derived(
    answering
      ? queuedAutoQuestion
        ? "Reworking answer"
        : "Generating answer"
      : busy
        ? "Working"
      : activeCaptures.length
        ? `Listening: ${activeCaptures.map((item) => `${sourceLabel(item.source)} ${capturePhaseShort(item)}`).join(" + ")}`
        : status,
  );
  const latestTranscript = $derived([...transcriptEvents].reverse().find((event) => event.source === "system_output") ?? null);
  const latestInterviewerTurn = $derived(buildInterviewerTurn(transcriptEvents, Boolean(latestTranscript && !latestTranscript.is_final)));
  const latestQuestion = $derived(pendingAutoQuestion || latestInterviewerTurn?.text || streamedQuestion || "");
  const visibleAnswerText = $derived(streamedAnswer);
  const liveTranscriptText = $derived(latestInterviewerTurn?.text || latestTranscript?.text || pendingAutoQuestion || "");
  const liveTranscriptFinal = $derived(Boolean(latestInterviewerTurn?.is_final || latestTranscript?.is_final));
  const liveTranslationText = $derived(questionTranslation && normalizeSpokenLine(questionTranslationSource) === normalizeSpokenLine(liveTranscriptText) ? questionTranslation.translated_text : "");
  const overlayStreamState = $derived(answering ? (liveTranscriptFinal ? "Streaming final answer" : "Streaming live draft") : liveTranscriptText ? (liveTranscriptFinal ? "Transcript final" : "Listening live") : "Waiting for audio");
  const answerMode = $derived(overlayCodeSession || looksLikeCodingPrompt(visibleAnswerText) || looksLikeSpokenCodingPrompt(streamedQuestion || latestQuestion) ? "code" : "answer");
  const visibleAnswerBlocks = $derived(answerBlocks(visibleAnswerText));
  const visibleCodeCandidates = $derived(visibleAnswerBlocks.filter((block) => block.type === "code").map((block) => block.value));
  const visibleCodeBlocks = $derived(selectPrimaryCodeBlocks(visibleCodeCandidates, codingPromptDraft || retainedCodePrompt || streamedQuestion || codeWorkspacePromptDraft || codeWorkspaceSnapshot?.prompt || ""));
  const visibleExplanationBlocks = $derived(visibleAnswerBlocks.filter((block) => block.type === "text"));
  const overlayCodeBlocks = $derived(visibleCodeBlocks.length ? visibleCodeBlocks : retainedCodeBlocks);
  const workspaceRawCodeBlocks = $derived(codeWorkspaceSnapshot?.codeBlocks.length ? codeWorkspaceSnapshot.codeBlocks : overlayCodeBlocks);
  const workspaceCodeBlocks = $derived(selectPrimaryCodeBlocks(workspaceRawCodeBlocks, codeWorkspaceSnapshot?.prompt || retainedCodePrompt || codingPromptDraft || (overlayCodeSession ? streamedQuestion : "") || codeWorkspacePromptDraft || ""));
  const workspacePromptText = $derived(codeWorkspaceSnapshot?.prompt || retainedCodePrompt || codingPromptDraft || (overlayCodeSession ? streamedQuestion : ""));
  const workspaceExplanationText = $derived(codeWorkspaceSnapshot?.explanation || visibleExplanationBlocks.map((block) => block.value).join("\n\n"));
  const workspaceAnswerText = $derived(codeWorkspaceSnapshot?.answer || visibleAnswerText);
  const workspaceUpdatedLabel = $derived(codeWorkspaceSnapshot?.updatedAt ? new Date(codeWorkspaceSnapshot.updatedAt).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : "Not started");
  const codePromptCharacterCount = $derived((codeWorkspacePromptDraft || workspacePromptText || codingPromptDraft || retainedCodePrompt).trim().length);
  const codeCaptureStatusLabel = $derived(codeWorkspaceSnapshot?.status || (workspaceCodeBlocks.length ? "Ready" : codePromptCharacterCount ? "Prompt captured" : "Waiting"));
  const codeCaptureDetailLabel = $derived(codeCaptureSegments.length
    ? `${codeCaptureSegments.length} screen capture${codeCaptureSegments.length === 1 ? "" : "s"} merged · ${codePromptCharacterCount.toLocaleString()} chars`
    : codePromptCharacterCount
      ? `${codePromptCharacterCount.toLocaleString()} prompt chars`
      : "No prompt captured yet");
  const currentPrivacyTarget = $derived((privacyTestKind === "protected" ? "privacy-test-overlay" : "privacy-test-normal") as OverlayPrivacyTarget);
  const currentPrivacyStatus = $derived(privacyStatusFor(currentPrivacyTarget));
  const profileInputModes: ProfileInputMode[] = ["auto", "memory", "link", "file", "text"];
  const profileSections: Array<{ key: ProfileListCategory; label: string; description: string; icon: string; tone: UiTone }> = [
    { key: "work_experience", label: "Work & Projects", description: "Roles and projects", icon: "WK", tone: "violet" },
    { key: "education", label: "Education", description: "Schools and degrees", icon: "ED", tone: "blue" },
    { key: "skills", label: "Skills", description: "Tools and strengths", icon: "SK", tone: "amber" },
    { key: "research_focus", label: "Research", description: "Focus domains", icon: "RS", tone: "cyan" },
    { key: "behavioral_stories", label: "Stories", description: "STAR stories", icon: "ST", tone: "green" },
    { key: "awards", label: "Awards", description: "Honors and wins", icon: "AW", tone: "rose" },
    { key: "publications", label: "Publications", description: "Papers and posts", icon: "PB", tone: "blue" },
    { key: "interview_insights", label: "Insights", description: "Practice notes", icon: "IN", tone: "violet" },
    { key: "teaching", label: "Teaching", description: "Mentoring", icon: "TC", tone: "cyan" },
  ];
  const profileFeatureCards: Array<{ title: string; description: string; icon: string; tone: UiTone }> = [
    { title: "Smart classify", description: "Auto-route sources", icon: "AI", tone: "violet" },
    { title: "Clean structure", description: "Extract key facts", icon: "LI", tone: "blue" },
    { title: "Keep improving", description: "Save confirmed facts", icon: "UP", tone: "cyan" },
  ];
  const profileQuickPrompts = [
    "Which skills are strongest in my profile?",
    "What project stories are interview-ready?",
    "Help me add metrics to this experience.",
  ];
  const practiceModeOptions: Array<{ key: PracticeMode; label: string; description: string }> = [
    { key: "profile_deep_dive", label: "Deep-dive", description: "Turn experience details into Profile facts." },
    { key: "mock_interview", label: "Mock", description: "Practice a realistic interview response." },
    { key: "correction", label: "Fix", description: "Find unclear claims, missing context, and weak wording." },
    { key: "scoring", label: "Score", description: "Give a simple readiness score and next step." },
  ];
  const practiceDifficultyOptions: Array<{ key: "easy" | "medium" | "hard"; label: string }> = [
    { key: "easy", label: "Easy" },
    { key: "medium", label: "Medium" },
    { key: "hard", label: "Hard" },
  ];
  const practiceQuestionTypes = [
    { key: "all", label: "All Types" },
    { key: "behavioral", label: "Behavioral" },
    { key: "technical", label: "Technical" },
    { key: "coding", label: "Python Coding" },
    { key: "case", label: "Case" },
    { key: "company", label: "Company" },
  ];
  const practiceSourceOptions: Array<{ key: string; label: string }> = [
    { key: "position", label: "Role related" },
    { key: "profile", label: "Profile based" },
    { key: "behavioral", label: "Behavioral" },
    { key: "technical", label: "Technical" },
    { key: "company", label: "Company" },
    { key: "coding", label: "Advanced coding" },
  ];
  const answerExpansionModeOptions: Array<{ key: AnswerExpansionMode; label: string; description: string }> = [
    { key: "conservative", label: "保守", description: "只做轻度延申，优先贴合简历和已确认经历。" },
    { key: "resume_expand", label: "延申", description: "基于简历、经历和技能展开到岗位真实工作内容。" },
    { key: "all_round", label: "全能", description: "表现为综合型候选人，可表达项目、学习和练习经验。" },
  ];
  const settingsTabs: Array<{ key: SettingsTab; label: string; description: string }> = [
    { key: "profile", label: "Profile", description: "Candidate memory, evidence, and interview-ready stories." },
    { key: "jd", label: "Target JD", description: "Job descriptions, company signals, and interviewer prep." },
    { key: "practice", label: "Practice", description: "Answer review, scoring, rewrite, and profile extraction." },
    { key: "session", label: "Review", description: "Interview transcript summary and follow-up prep." },
    { key: "system", label: "System", description: "Worker, audio capture, ASR, and diagnostics." },
  ];
  const activeSettingsTab = $derived(settingsTabs.find((tab) => tab.key === settingsTab) ?? settingsTabs[0]);
  const jdAnalysisTabs: JdAnalysisTab[] = ["Responsibilities", "Skills", "Qualifications", "Hidden Signals", "Questions", "Match Matrix"];
  const questionBankItems: Array<{ key: string; label: string; tone: UiTone }> = [
    { key: "behavioral", label: "Behavioral Questions", tone: "blue" },
    { key: "technical", label: "Technical Questions", tone: "cyan" },
    { key: "coding", label: "Python Coding", tone: "green" },
    { key: "case", label: "Case Questions", tone: "amber" },
    { key: "company", label: "Company-Specific", tone: "rose" },
    { key: "profile", label: "Profile Based", tone: "violet" },
    { key: "followup", label: "Follow-up Questions", tone: "cyan" },
  ];
  const reviewDimensionLabels = ["Behavioral", "Communication", "Structure", "Content", "Impact"];

  onMount(() => {
    const params = new URLSearchParams(window.location.search);
    const requestedView = params.get("view");
    const requestedTab = params.get("tab");
    const requestedPrivacyKind = params.get("kind") === "protected" ? "protected" : "normal";
    try {
      const currentLabel = getCurrentWindow().label;
      isConsoleWindow = currentLabel === "console";
      isCodeOverlayWindow = currentLabel === "code-overlay";
      isPrivacyTestWindow = currentLabel === "privacy-test-normal" || currentLabel === "privacy-test-overlay";
      if (isPrivacyTestWindow) privacyTestKind = currentLabel === "privacy-test-overlay" ? "protected" : "normal";
      if (currentLabel === "main" && params.get("view") === "console") {
        window.history.replaceState({}, "", window.location.pathname);
      }
      if (isConsoleWindow) {
        settingsOpen = true;
        if (requestedTab && isSettingsTab(requestedTab)) settingsTab = requestedTab;
      }
    } catch {
      isConsoleWindow = requestedView === "console";
      isCodeOverlayWindow = requestedView === "code-overlay";
      isPrivacyTestWindow = requestedView === "privacy-test";
      if (isPrivacyTestWindow) privacyTestKind = requestedPrivacyKind;
      settingsOpen = isConsoleWindow;
      if (isConsoleWindow && requestedTab && isSettingsTab(requestedTab)) settingsTab = requestedTab;
    }

    let unlistenConsoleTab: (() => void) | undefined;
    try {
      void listen<SettingsTab>("console-tab", (event) => {
        if (isConsoleWindow && isSettingsTab(event.payload)) {
          settingsTab = event.payload;
          settingsOpen = true;
        }
      }).then((unlisten) => {
        unlistenConsoleTab = unlisten;
      }).catch(() => {
        // Browser preview has no Tauri event bus.
      });
    } catch {
      // Browser preview has no Tauri event bus.
    }

    const saved = localStorage.getItem("shadowtwin.workerUrl");
    if (saved) workerUrl = saved;
    const savedAnswerMode = localStorage.getItem(answerExpansionModeStorageKey);
    if (isAnswerExpansionMode(savedAnswerMode)) answerExpansionMode = savedAnswerMode;
    applyCodeWorkspaceSnapshot(readCodeWorkspaceSnapshot());
    const handleCodeWorkspaceStorage = (event: StorageEvent) => {
      if (event.key === codeWorkspaceStorageKey) applyCodeWorkspaceSnapshot(readCodeWorkspaceSnapshot(event.newValue));
    };
    window.addEventListener("storage", handleCodeWorkspaceStorage);
    try {
      codeWorkspaceChannel = new BroadcastChannel("shadowtwin-code-workspace");
      codeWorkspaceChannel.onmessage = (event) => {
        applyCodeWorkspaceSnapshot(event.data as CodeWorkspaceSnapshot);
      };
    } catch {
      codeWorkspaceChannel = null;
    }
    void refreshAll();
    const statusPoll = window.setInterval(() => {
      void loadCaptureStatus();
    }, 800);
    const workerHealthPoll = window.setInterval(() => {
      if (!health?.ok) {
        void checkHealth();
        void loadAppSettings();
      }
    }, 1800);
    const sessionPoll = window.setInterval(() => {
      if (!isConsoleWindow || captureStatuses.some((item) => item.active)) void loadSession();
    }, isConsoleWindow ? 800 : 260);
    void refreshOverlayPrivacyStatus();
    const privacyPoll = window.setInterval(() => {
      if (!isCodeOverlayWindow) void refreshOverlayPrivacyStatus();
    }, 2200);
    if (!isConsoleWindow && !isCodeOverlayWindow && !isPrivacyTestWindow) {
      void loadMobileInfo();
      void publishMobileCompanionState(true);
      void drainMobileActions();
    }
    const mobilePublishPoll = window.setInterval(() => {
      if (!isConsoleWindow && !isCodeOverlayWindow && !isPrivacyTestWindow) void publishMobileCompanionState();
    }, mobileStatePublishMinMs);
    const mobileActionPoll = window.setInterval(() => {
      if (!isConsoleWindow && !isCodeOverlayWindow && !isPrivacyTestWindow) void drainMobileActions();
    }, mobileActionPollMs);
    return () => {
      unlistenConsoleTab?.();
      window.clearInterval(statusPoll);
      window.clearInterval(workerHealthPoll);
      window.clearInterval(sessionPoll);
      window.clearInterval(privacyPoll);
      window.clearInterval(mobilePublishPoll);
      window.clearInterval(mobileActionPoll);
      clearAutoAnswerTimer();
      clearTranslationTimer();
      translationAbortController?.abort();
      clearCodeWorkspacePublishTimer();
      codeWorkspaceChannel?.close();
      window.removeEventListener("storage", handleCodeWorkspaceStorage);
    };
  });

  async function refreshAll() {
    await Promise.all([
      checkHealth(),
      loadAppSettings(),
      loadProfile(),
      loadProfileEvidence(),
      loadJds(),
      loadDocuments(),
      loadPracticeQuestions(),
      loadAudioStatus(),
      loadCaptureStatus(),
      loadSession(),
      loadSessionSummary(),
    ]);
  }

  async function checkHealth() {
    try {
      health = await getJson<Health>("/health");
      status = health.mock_llm ? "Ready in mock mode" : "Ready with DeepSeek";
    } catch (error) {
      health = null;
      status = readableError("Worker offline", error);
    }
  }

  async function loadAppSettings() {
    try {
      const next = await getJson<AppSettingsResponse>("/settings");
      appSettings = next;
      deepseekBaseUrlDraft = next.deepseek_base_url;
      deepseekChatModelDraft = next.deepseek_model_chat;
      deepseekReasonerModelDraft = next.deepseek_model_reasoner;
      asrDeviceDraft = next.asr_device;
      asrAllowCpuFallbackDraft = next.asr_allow_cpu_fallback;
      settingsStatus = next.has_deepseek_api_key ? "DeepSeek key configured on this computer" : "Add a DeepSeek key to leave mock mode";
    } catch (error) {
      appSettings = null;
      settingsStatus = readableError("Settings unavailable", error);
    }
  }

  async function saveAppSettings(event?: Event) {
    event?.preventDefault();
    const payload: AppSettingsUpdateRequest = {
      deepseek_base_url: deepseekBaseUrlDraft.trim() || "https://api.deepseek.com",
      deepseek_model_chat: deepseekChatModelDraft.trim() || "deepseek-chat",
      deepseek_model_reasoner: deepseekReasonerModelDraft.trim() || "deepseek-reasoner",
      asr_device: asrDeviceDraft,
      asr_allow_cpu_fallback: asrAllowCpuFallbackDraft,
    };
    const key = deepseekApiKeyDraft.trim();
    if (key) payload.deepseek_api_key = key;
    busy = true;
    try {
      appSettings = await postJson<AppSettingsResponse>("/settings", payload);
      deepseekApiKeyDraft = "";
      settingsStatus = appSettings.has_deepseek_api_key ? "Settings saved. DeepSeek is enabled." : "Settings saved.";
      await refreshSystemStatus();
    } catch (error) {
      settingsStatus = readableError("Could not save settings", error);
    } finally {
      busy = false;
    }
  }

  async function clearDeepSeekKey() {
    busy = true;
    try {
      appSettings = await postJson<AppSettingsResponse>("/settings", { clear_deepseek_api_key: true });
      deepseekApiKeyDraft = "";
      settingsStatus = "DeepSeek key removed from this computer";
      await refreshSystemStatus();
    } catch (error) {
      settingsStatus = readableError("Could not remove DeepSeek key", error);
    } finally {
      busy = false;
    }
  }

  async function loadAudioStatus() {
    try {
      audioStatus = await getJson<AudioStatus>("/audio/status");
      if (audioStatus.capture) captureStatuses = audioStatus.capture;
    } catch {
      audioStatus = null;
    }
  }

  async function loadCaptureStatus() {
    try {
      captureStatuses = await getJson<AudioCaptureStatus[]>("/audio/capture/status");
    } catch {
      captureStatuses = [];
    }
  }

  async function loadSession() {
    try {
      const session = await getJson<SessionSnapshot>("/sessions/default");
      if (!Array.isArray(session.transcripts)) return;

      const nextEvents = session.transcripts;
      const latestSystemTranscript = [...nextEvents].reverse().find((event) => event.source === "system_output");
      transcriptEvents = nextEvents;
      sessionAnswers = Array.isArray(session.answers) ? session.answers : [];
      sessionReviews = Array.isArray(session.reviews) ? session.reviews : [];
      const nextTurn = buildInterviewerTurn(nextEvents, Boolean(latestSystemTranscript && !latestSystemTranscript.is_final));
      if (nextTurn) queueQuestionTranslation(nextTurn.text);

      if (!sessionLoaded) {
        lastObservedSystemTranscriptKey = latestSystemTranscript ? answerTriggerKey(latestSystemTranscript) : "";
        sessionLoaded = true;
        return;
      }

      if (latestSystemTranscript) {
        const key = answerTriggerKey(latestSystemTranscript);
        if (key !== lastObservedSystemTranscriptKey) {
          lastObservedSystemTranscriptKey = key;
          scheduleAutoAnswer(nextEvents, latestSystemTranscript);
        }
      }
    } catch {
      // Session history is helpful but not required for the room to work.
    }
  }

  async function loadSessionSummary() {
    try {
      sessionSummary = await getJson<SessionSummaryResponse>("/sessions/default/summary");
    } catch {
      sessionSummary = null;
    }
  }

  function exportReviewReport() {
    const lines = [
      "# ShadowTwin Review Report",
      "",
      `Latest answer quality: ${practiceReview ? `${reviewScore()}/5` : "Unavailable until a real review is generated"}`,
      `Target JD: ${selectedJd?.jd.job_title || "Not selected"}${selectedJd?.jd.company ? ` at ${selectedJd.jd.company}` : ""}`,
      "",
      "## Questions",
      ...reviewQuestions().map((question) => `- ${question}`),
      "",
      "## Suggested Profile Updates",
      ...((sessionSummary?.suggested_profile_updates ?? []).map((item) => `- ${item}`)),
      "",
      "## Follow-up Prep",
      ...((sessionSummary?.follow_up_prep ?? []).map((item) => `- ${item}`)),
    ];
    const blob = new Blob([lines.join("\n")], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `shadowtwin-review-${new Date().toISOString().slice(0, 10)}.md`;
    anchor.click();
    URL.revokeObjectURL(url);
    status = "Review report exported";
  }

  function exportDiagnostics() {
    const snapshot = {
      exported_at: new Date().toISOString(),
      worker_url: workerUrl,
      health,
      audio_status: audioStatus,
      captures: captureStatuses,
      profile_fact_count: profileFactTotal(),
      source_count: sourceDocuments.length,
      jd_count: jds.length,
      selected_jd_id: selectedJdId,
      practice_question_count: practiceQuestions.length,
      session_summary: sessionSummary,
      probe_results: probeResults,
      status,
    };
    const blob = new Blob([JSON.stringify(snapshot, null, 2)], { type: "application/json;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `shadowtwin-diagnostics-${new Date().toISOString().slice(0, 10)}.json`;
    anchor.click();
    URL.revokeObjectURL(url);
    status = "Diagnostics exported";
  }

  async function copyStartupCommand() {
    try {
      await navigator.clipboard.writeText(startupCommand);
      status = "Startup command copied";
    } catch (error) {
      status = readableError("Could not copy startup command", error);
    }
  }

  async function refreshSystemStatus() {
    await Promise.all([checkHealth(), loadAppSettings(), loadAudioStatus(), loadCaptureStatus(), loadSessionSummary()]);
  }

  async function loadProfile() {
    try {
      profile = await getJson<CandidateProfile>("/profile");
    } catch {
      profile = null;
    }
  }

  async function loadProfileEvidence() {
    try {
      const response = await getJson<{ items: ProfileEvidence[] }>("/profile/evidence");
      profileEvidence = Array.isArray(response.items) ? response.items : [];
    } catch {
      profileEvidence = [];
    }
  }

  async function loadJds() {
    try {
      jds = await getJson<JdRecord[]>("/jds");
      if (!selectedJdId && jds.length) selectJd(jds[0]);
      if (selectedJdId && !jds.some((jd) => jd.jd_id === selectedJdId)) selectJd(jds[0] ?? null);
      if (selectedJdId) void loadSelectedJdMatch();
    } catch {
      jds = [];
      selectedJdMatch = null;
    }
  }

  async function loadSelectedJdMatch() {
    if (!selectedJdId) {
      selectedJdMatch = null;
      return;
    }
    try {
      selectedJdMatch = await getJson<JdMatchResponse>(`/jds/${encodeURIComponent(selectedJdId)}/match`);
    } catch {
      selectedJdMatch = null;
    }
  }

  async function loadDocuments() {
    try {
      sourceDocuments = (await getJson<DocumentRecord[]>("/documents?scope=profile")).filter((document) => document.document_scope === "profile");
    } catch {
      sourceDocuments = [];
    }
  }

  async function loadPracticeQuestions() {
    try {
      practiceQuestions = await getJson<PracticeQuestionRecord[]>("/practice/questions");
    } catch {
      practiceQuestions = [];
    }
  }

  function selectJd(record: JdRecord | null) {
    selectedJdId = record?.jd_id ?? "";
    selectedJdMatch = null;
    jdDraftText = record?.raw_text ?? "";
    jdDraftName = record?.source_name ?? "";
    jdRawEditorOpen = false;
    const firstInterviewer = record?.interviewer_research?.[0]?.name ?? "";
    interviewerDetailTab = "about";
    if (record?.jd_id) void loadSelectedJdMatch();
    if (selectedInterviewerName && record?.interviewer_research.some((person) => person.name === selectedInterviewerName)) return;
    selectedInterviewerName = firstInterviewer;
  }

  function startNewJd() {
    selectedJdId = "";
    jdUrl = "";
    jdText = "";
    jdFilePath = "";
    jdDraftText = "";
    jdDraftName = "";
    jdSourceMode = "link";
    jdRawEditorOpen = false;
    status = "Ready for a new Target JD";
  }

  function isSettingsTab(value: string): value is SettingsTab {
    return ["profile", "jd", "practice", "session", "system"].includes(value);
  }

  async function openSettings(tab: SettingsTab) {
    settingsTab = tab;
    if (!isConsoleWindow) {
      try {
        await invoke("open_console_window", { tab });
        return;
      } catch (error) {
        status = readableError("Could not open Console window", error);
      }
      settingsOpen = false;
      return;
    }
    settingsOpen = true;
    if (!isConsoleWindow) void resizeDesktopWindow("console");
  }

  async function openCodeWorkspace() {
    publishCodeWorkspaceSnapshot(codeWorkspaceSnapshot?.status || "Code companion ready");
    if (isCodeOverlayWindow) return;
    if (codeWorkspaceOpenRequest) return codeWorkspaceOpenRequest;
    codeWorkspaceOpenRequest = (async () => {
      try {
        await invoke("open_code_overlay_window");
      } catch (error) {
        status = readableError("Could not open Code overlay", error);
      } finally {
        window.setTimeout(() => {
          codeWorkspaceOpenRequest = null;
        }, 350);
      }
    })();
    return codeWorkspaceOpenRequest;
  }

  function requestCodeWorkspaceOpen() {
    void openCodeWorkspace();
  }

  function shouldAutoOpenCodeWorkspace() {
    return !isConsoleWindow && !isCodeOverlayWindow && !isPrivacyTestWindow;
  }

  async function openCodeWorkspaceFromButton() {
    try {
      await openCodeWorkspace();
    } catch (error) {
      status = readableError("Could not open Code overlay", error);
    }
  }

  async function solveCodeWorkspacePrompt() {
    const prompt = sanitizeCodingPromptForAnswer(codeWorkspacePromptDraft || workspacePromptText || codingPromptDraft || retainedCodePrompt);
    if (!prompt) {
      status = "Paste the full coding prompt first.";
      return;
    }
    prepareCodingPrompt(prompt);
    retainedCodeBlocks = [];
    await generateAnswer(codingAnswerPrompt(prompt), { reworking: true, coding: true });
  }

  async function pasteCodeWorkspaceClipboard() {
    try {
      const text = await navigator.clipboard?.readText();
      if (!text?.trim()) {
        status = "Clipboard is empty.";
        return;
      }
      resetCodePromptSession("New coding prompt loaded");
      prepareCodingPrompt(text.trim(), "Full prompt loaded from clipboard");
      status = "Coding prompt loaded";
    } catch (error) {
      status = readableError("Could not read clipboard", error);
    }
  }

  async function captureCodePromptSegment() {
    codeCaptureHint = "Reading visible problem text...";
    try {
      screenCapturing = true;
      const capture = await readVisibleScreenText();
      let text = capture.text.trim();
      if (!text) text = (await navigator.clipboard?.readText())?.trim() ?? "";
      if (!text) {
        codeCaptureHint = capture.error
          ? readableError("Could not read screen text", capture.error)
          : "Scroll the problem into view, then capture again.";
        status = "No visible problem text available.";
        return;
      }
      const result = appendCodePromptSegment(text);
      if (result.added) {
        const promptForAnswer = result.prompt;
        if (isLikelyIncompleteCodingPrompt(promptForAnswer)) {
          cancelActiveAnswer("Need more of the coding prompt");
          codeCaptureHint = `${codeCaptureDetailLabel}. Scroll to examples, input/output, or constraints, then capture again.`;
          return;
        }
        retainedCodeBlocks = [];
        await generateAnswer(codingAnswerPrompt(promptForAnswer), { reworking: true, coding: true });
      }
    } catch (error) {
      codeCaptureHint = readableError("Could not read visible screen text", error);
    } finally {
      screenCapturing = false;
    }
  }

  function appendCodePromptSegment(segment: string) {
    const clean = sanitizeScreenCodingPrompt(segment);
    if (!clean) return { prompt: "", added: false, segmentCount: codeCaptureSegments.length };
    const existingPromptSource = overlayCodeSession
      ? codeWorkspacePromptDraft || workspacePromptText || codingPromptDraft || retainedCodePrompt
      : codeWorkspacePromptDraft || codingPromptDraft || retainedCodePrompt;
    let base = sanitizeCodingPromptForAnswer(existingPromptSource);
    const baseNorm = normalizeTranscriptText(base);
    const cleanNorm = normalizeTranscriptText(clean);
    const incomingKey = extractCodingProblemKey(clean);
    const currentKey = codePromptProblemKey || extractCodingProblemKey(base);
    const newProblem = isDifferentCodingProblemCapture(base, clean, currentKey, incomingKey);
    if (newProblem) {
      resetCodePromptSession("New coding problem detected");
      base = "";
    }
    if (!newProblem && baseNorm && cleanNorm && baseNorm.includes(cleanNorm)) {
      prepareCodingPrompt(base, `${codeCaptureSegments.length || 1} screen capture${(codeCaptureSegments.length || 1) === 1 ? "" : "s"} already merged`);
      codeCaptureHint = `Already captured · ${base.length.toLocaleString()} chars.`;
      return { prompt: base, added: false, segmentCount: codeCaptureSegments.length };
    }
    codeCaptureSegments = [...codeCaptureSegments, clean].slice(-12);
    const merged = mergePromptSegment(base, clean);
    const nextKey = incomingKey || currentKey || extractCodingProblemKey(merged);
    if (nextKey) codePromptProblemKey = nextKey;
    prepareCodingPrompt(merged, newProblem ? "New problem captured" : `${codeCaptureSegments.length} screen capture${codeCaptureSegments.length === 1 ? "" : "s"} merged`);
    codeCaptureHint = newProblem
      ? `New problem detected · ${merged.length.toLocaleString()} chars.`
      : `Merged ${codeCaptureSegments.length} screen capture${codeCaptureSegments.length === 1 ? "" : "s"} · ${merged.length.toLocaleString()} chars.`;
    return { prompt: merged, added: true, segmentCount: codeCaptureSegments.length, newProblem };
  }

  function mergePromptSegment(existing: string, incoming: string) {
    const left = existing.replace(/\s+/g, " ").trim();
    const right = incoming.replace(/\s+/g, " ").trim();
    if (!left) return right;
    if (!right) return left;
    const leftNorm = normalizeTranscriptText(left);
    const rightNorm = normalizeTranscriptText(right);
    if (leftNorm.includes(rightNorm)) return left;
    if (rightNorm.includes(leftNorm)) return right;

    const leftWords = left.split(/\s+/);
    const rightWords = right.split(/\s+/);
    const maxOverlap = Math.min(leftWords.length, rightWords.length, 80);
    for (let size = maxOverlap; size >= 6; size -= 1) {
      const a = normalizeTranscriptText(leftWords.slice(-size).join(" "));
      const b = normalizeTranscriptText(rightWords.slice(0, size).join(" "));
      if (a && a === b) return [...leftWords, ...rightWords.slice(size)].join(" ");
    }
    return `${left}\n\n${right}`;
  }

  function sanitizeCodingPromptForAnswer(value: string) {
    return value
      .replace(/\r/g, "\n")
      .replace(/\u00a0/g, " ")
      .replace(/[ \t]+\n/g, "\n")
      .replace(/\n{3,}/g, "\n\n")
      .trim();
  }

  function sanitizeScreenCodingPrompt(value: string) {
    let clean = focusLatestCodingProblem(sanitizeCodingPromptForAnswer(value).replace(/[ \t]{2,}/g, " "));
    if (!clean) return "";

    const givenIndex = findFirstIndex(clean, [
      /\bYou are given\b/i,
      /\bGiven\b/i,
      /\bImplement\b/i,
      /\bWrite\b/i,
      /\bWrite a function\b/i,
      /\bComplete the function\b/i,
      /\bFunction Description\b/i,
      /\bReturn\b/i,
      /给定/,
      /实现/,
      /返回/,
    ]);
    const descriptionIndex = findFirstIndex(clean, [
      /\bDifficulty\s+(Easy|Medium|Hard)\s+Description\b/i,
      /\bProblem Statement\b/i,
      /\bFunction Description\b/i,
      /\bDescription\b/i,
      /\bChallenge\b/i,
      /\bTask\b/i,
      /题目描述/,
    ]);
    if (descriptionIndex >= 0 && (givenIndex < 0 || descriptionIndex <= givenIndex)) {
      clean = clean.slice(descriptionIndex).trim();
    } else if (givenIndex > 140) {
      clean = clean.slice(Math.max(0, givenIndex - 100)).trim();
    }

    const solutionCut = findSolutionSectionIndex(clean);
    if (solutionCut > 260) clean = clean.slice(0, solutionCut).trim();
    return clean.replace(/\s{2,}/g, " ").trim();
  }

  function codingPlatformUrlRegex(flags = "i") {
    return new RegExp(
      "\\b(?:https?:\\/\\/)?(?:www\\.)?((?:leetcode\\.(?:com|cn)\\/problems\\/[a-z0-9-]+)|(?:lintcode\\.com\\/problem\\/[a-z0-9-]+)|(?:hackerrank\\.com\\/challenges\\/[a-z0-9-]+)|(?:codesignal\\.com\\/[^\\s)]+)|(?:app\\.codility\\.com\\/[^\\s)]+)|(?:codility\\.com\\/[^\\s)]+)|(?:codeforces\\.com\\/(?:problemset\\/problem\\/\\d+\\/[^\\s)]+|contest\\/\\d+\\/problem\\/[^\\s)]+))|(?:atcoder\\.jp\\/contests\\/[^\\s)]+\\/tasks\\/[^\\s)]+))",
      flags,
    );
  }

  function focusLatestCodingProblem(text: string) {
    const markers: number[] = [];
    const patterns = [
      codingPlatformUrlRegex("gi"),
      /\b(?:Ctrl\s+)?\d{1,4}\s*[.．]\s*[A-Z][A-Za-z0-9][A-Za-z0-9 '"-]{5,120}?\s+(?:Easy|Medium|Hard)\b/gi,
      /\b[A-Z][A-Za-z0-9][A-Za-z0-9 '"-]{5,120}?\s+(?:Easy|Medium|Hard)\s+(?:Topics|Companies|Description|Problem|Challenge)\b/gi,
      /\b(?:Problem Statement|Function Description|Challenge|Task|Question|Description)\b/gi,
      /\b(?:HackerRank|CodeSignal|Codility|Codeforces|AtCoder|LintCode)\b.{0,80}\b(?:Problem|Challenge|Task|Question)\b/gi,
    ];
    for (const pattern of patterns) {
      for (const match of text.matchAll(pattern)) {
        if ((match.index ?? -1) > 0) markers.push(match.index ?? 0);
      }
    }
    if (!markers.length) return text;
    const start = Math.max(0, Math.max(...markers) - 48);
    return text.slice(start).trim();
  }

  function findFirstIndex(text: string, patterns: RegExp[]) {
    return patterns.reduce((best, pattern) => {
      const match = pattern.exec(text);
      if (!match || match.index < 0) return best;
      return best < 0 ? match.index : Math.min(best, match.index);
    }, -1);
  }

  function findSolutionSectionIndex(text: string) {
    const patterns = [
      /\bSolutions?\s+Solution\s+\d\b/gi,
      /\bSolution\s+\d\s*:/gi,
      /\bApproach\s+\d\b/gi,
      /\bCode\s+Complexity\b/gi,
      /\b(?:Saved Testcase|Test Result|Last Executed Input|Editorial|Submissions|Discussion|Code\s+Python|Run Code Status)\b/gi,
    ];
    for (const pattern of patterns) {
      for (const match of text.matchAll(pattern)) {
        if ((match.index ?? 0) > 260) return match.index ?? -1;
      }
    }
    return -1;
  }

  function extractCodingProblemKey(value: string) {
    const text = sanitizeCodingPromptForAnswer(value)
      .replace(/[。．]/g, ".")
      .replace(/\s+/g, " ")
      .trim();
    if (!text) return "";
    const urlMatch = codingPlatformUrlRegex("i").exec(text);
    if (urlMatch?.[1]) return `url:${urlMatch[1].toLowerCase().replace(/\/$/, "")}`;
    const patterns = [
      /\b(?:(?:LeetCode|LintCode|HackerRank|CodeSignal|Codility|Codeforces|AtCoder)\s*)?(\d{1,5})\s*[.)]\s*([A-Z][A-Za-z0-9][A-Za-z0-9 '"-]{2,80}?)(?=\s+(?:Difficulty|Easy|Medium|Hard|Description|Accepted|Topics|Problem|Challenge)\b)/i,
      /\b([A-Z][A-Za-z0-9][A-Za-z0-9 '"-]{2,80}?)(?=\s+(?:Difficulty\s+)?(?:Easy|Medium|Hard)\s+(?:Description|Accepted|Topics)\b)/i,
      /\b(?:Problem Statement|Challenge|Task|Question)\s*[:\-]?\s*([A-Z][A-Za-z0-9][A-Za-z0-9 '"-]{2,100}?)(?=\s+(?:Given|You are given|Complete|Implement|Write|Input|Output|Example|Constraints)\b)/i,
      /\bdef\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(\s*self\s*,?\s*[^)]*\)/i,
      /\bSolution\(\)\.([A-Za-z_][A-Za-z0-9_]*)\s*\(/i,
      /\bfunction\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(/i,
      /\b(?:public|private|protected)?\s*(?:static\s+)?(?:int|long|double|float|boolean|String|void|List<[^>]+>|Map<[^>]+>|vector<[^>]+>|[A-Z][A-Za-z0-9_<>, ?]+)\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(/i,
      /\b(?:Description\s+)?((?:You are given|Given|Implement|Write|Return)\s+.{30,180})/i,
      /((?:给定|实现|返回).{12,120})/,
    ];
    for (const pattern of patterns) {
      const match = pattern.exec(text);
      const candidate = (match?.[2] || match?.[1] || "").trim();
      if (candidate && !/^main$/i.test(candidate)) return normalizeTranscriptText(candidate.slice(0, 180));
    }
    return "";
  }

  function looksLikeNewCodingProblemStart(text: string) {
    const head = text.slice(0, 720);
    const hasStartMarker = /\b(description|problem statement|function description|challenge|task|difficulty|easy|medium|hard|you are given|given|implement|write|complete the function|return)\b/i.test(head)
      || /(题目描述|难度|简单|中等|困难|给定|实现|返回)/.test(head);
    return hasStartMarker && hasCodingProblemBody(head);
  }

  function hasCodingProblemBody(text: string) {
    const task = /\b(return|find|calculate|determine|write|implement|solve|output|print|maximi[sz]e|minimi[sz]e)\b/i.test(text)
      || /(返回|输出|实现|编写|求|找到|计算|判断|解决)/.test(text);
    const data = /\b(array|string|integer|matrix|tree|graph|linked list|list|nums|target|input|output|stdin|stdout|example|sample|constraints?|test cases?|queries|modulo)\b/i.test(text)
      || /(数组|字符串|整数|矩阵|二叉树|链表|输入|输出|示例|约束)/.test(text);
    return task && data;
  }

  function isDifferentCodingProblemCapture(existing: string, incoming: string, currentKey = "", incomingKey = "") {
    if (!existing.trim()) return false;
    const incomingHasProblemShape = looksLikeNewCodingProblemStart(incoming) || hasCodingProblemBody(incoming);
    if (currentKey && incomingKey && currentKey !== incomingKey) {
      const titleLikeKeys = currentKey.length < 90 && incomingKey.length < 90;
      return titleLikeKeys || codingPromptSimilarity(existing, incoming) < 0.45;
    }
    if (incomingKey && !currentKey && incomingHasProblemShape) return true;
    if (currentKey && incomingKey) return false;
    if (!incomingHasProblemShape) return false;
    return codingPromptSimilarity(existing, incoming) < 0.35;
  }

  function codingPromptSimilarity(left: string, right: string) {
    const leftTokens = codingPromptTokenSet(left);
    const rightTokens = codingPromptTokenSet(right);
    if (!leftTokens.size || !rightTokens.size) return 0;
    let overlap = 0;
    for (const token of rightTokens) {
      if (leftTokens.has(token)) overlap += 1;
    }
    return overlap / Math.min(leftTokens.size, rightTokens.size);
  }

  function codingPromptTokenSet(value: string) {
    const stop = new Set([
      "description", "difficulty", "easy", "medium", "hard", "example", "input", "output", "constraints",
      "given", "return", "array", "integer", "string", "leetcode", "lintcode", "hackerrank", "codesignal",
      "codility", "codeforces", "atcoder", "solution", "topics", "accepted", "problem", "challenge", "task",
    ]);
    return new Set(
      value
        .toLowerCase()
        .replace(/[^\p{L}\p{N}\u3400-\u9fff]+/gu, " ")
        .split(/\s+/)
        .filter((token) => token.length >= 3 && !stop.has(token))
        .slice(0, 160),
    );
  }

  function resetCodePromptSession(nextStatus: string) {
    cancelActiveAnswer(nextStatus);
    codeCaptureSegments = [];
    codeCaptureHint = "";
    codeWorkspacePromptDraft = "";
    codingPromptDraft = "";
    retainedCodeBlocks = [];
    retainedCodePrompt = "";
    streamedAnswer = "";
    streamedQuestion = "";
    messages = [];
    codeWorkspaceSnapshot = null;
    codePromptProblemKey = "";
    overlayCodeSession = true;
    try {
      localStorage.removeItem(codeWorkspaceStorageKey);
    } catch {
      // Local storage is only used to keep the code companion in sync.
    }
  }

  async function closeSettings() {
    if (isConsoleWindow) {
      try {
        await getCurrentWindow().close();
        return;
      } catch (error) {
        status = readableError("Could not close Console", error);
      }
    }
    settingsOpen = false;
    if (!isConsoleWindow) void resizeDesktopWindow("overlay");
  }

  async function closeCodeOverlay() {
    try {
      await getCurrentWindow().close();
    } catch (error) {
      status = readableError("Could not close Code overlay", error);
    }
  }

  async function closePrivacyTestWindow() {
    try {
      await getCurrentWindow().close();
    } catch (error) {
      pushOverlayPrivacyLog(readableError("Could not close privacy test window", error));
    }
  }

  async function addJdLink(event: Event) {
    event.preventDefault();
    if (!jdUrl.trim()) return;
    busy = true;
    status = "Reading JD link...";
    try {
      const record = await postJson<JdRecord>("/jds/url", { url: jdUrl.trim() });
      await loadJds();
      selectJd(record);
      jdUrl = "";
      status = record.status === "needs_review" ? "JD link needs review; paste the full text if the page blocked reading." : "JD ready";
    } catch (error) {
      status = readableError("Could not read JD", error);
    } finally {
      busy = false;
    }
  }

  async function addJdText(event: Event) {
    event.preventDefault();
    if (!jdText.trim()) return;
    busy = true;
    status = "Saving JD...";
    try {
      const record = await postJson<JdRecord>("/jds/text", { name: jdTextName, text: jdText });
      await loadJds();
      selectJd(record);
      jdText = "";
      status = "JD saved";
    } catch (error) {
      status = readableError("Could not save JD", error);
    } finally {
      busy = false;
    }
  }

  async function addJdFile(event: Event) {
    event.preventDefault();
    if (!jdFilePath.trim()) return;
    busy = true;
    status = "Reading JD file...";
    try {
      const record = await postJson<JdRecord>("/jds/file", { path: jdFilePath.trim() });
      jds = [record, ...jds.filter((item) => item.jd_id !== record.jd_id)];
      selectJd(record);
      jdFilePath = "";
      status = "JD file analyzed";
    } catch (error) {
      status = readableError("Could not read JD file", error);
    } finally {
      busy = false;
    }
  }

  async function saveJd() {
    if (!selectedJd) return;
    busy = true;
    status = "Updating JD...";
    try {
      const record = await patchJson<JdRecord>(`/jds/${encodeURIComponent(selectedJd.jd_id)}`, {
        source_name: jdDraftName,
        raw_text: jdDraftText,
      });
      await loadJds();
      selectJd(record);
      status = "JD updated";
    } catch (error) {
      status = readableError("Could not update JD", error);
    } finally {
      busy = false;
    }
  }

  async function refreshJdResearch() {
    if (!selectedJd) return;
    busy = true;
    status = "Searching public company and role signals...";
    try {
      const record = await postJson<JdRecord>(`/jds/${encodeURIComponent(selectedJd.jd_id)}/research`, {});
      await loadJds();
      selectJd(record);
      status = "JD public research refreshed";
    } catch (error) {
      status = readableError("Could not refresh JD", error);
    } finally {
      busy = false;
    }
  }

  async function analyzeInterviewers(event: Event) {
    event.preventDefault();
    if (!selectedJd || !interviewerNames.trim()) return;
    busy = true;
    status = "Researching interviewers...";
    try {
      await postJson<InterviewerResearchResponse>(`/jds/${encodeURIComponent(selectedJd.jd_id)}/interviewers`, {
        names: interviewerNames.split(/[,;\n]/).map((name) => name.trim()).filter(Boolean),
      });
      await loadJds();
      interviewerNames = "";
      status = "Interviewer prep updated";
    } catch (error) {
      status = readableError("Could not research interviewers", error);
    } finally {
      busy = false;
    }
  }

  async function deleteJd() {
    if (!selectedJd) return;
    busy = true;
    status = "Deleting JD...";
    try {
      await deleteJson(`/jds/${encodeURIComponent(selectedJd.jd_id)}`);
      await loadJds();
      status = "JD deleted";
    } catch (error) {
      status = readableError("Could not delete JD", error);
    } finally {
      busy = false;
    }
  }

  async function ingestProfile(event: Event) {
    event.preventDefault();
    if (!profileText.trim()) return;
    busy = true;
    status = "Updating profile...";
    try {
      await postJson<IngestTextResponse>("/documents/text", {
        name: "profile-notes.md",
        document_type: "resume",
        text: profileText,
      });
      profileText = "";
      await loadProfile();
      status = "Profile updated";
    } catch (error) {
      status = readableError("Could not update profile", error);
    } finally {
      busy = false;
    }
  }

  async function ingestProfileUrl(event: Event) {
    event.preventDefault();
    if (!profileUrl.trim()) return;
    busy = true;
    status = "Reading profile link...";
    try {
      await postJson<IngestTextResponse>("/documents/url", {
        url: profileUrl.trim(),
        document_type: "resume",
      });
      profileUrl = "";
      await loadProfile();
      status = "Profile link digested";
    } catch (error) {
      status = readableError("Could not read profile link", error);
    } finally {
      busy = false;
    }
  }

  async function ingestProfileFile(event: Event) {
    event.preventDefault();
    if (!profileFilePath.trim()) return;
    busy = true;
    status = "Reading profile file...";
    try {
      await postJson<IngestTextResponse>("/documents/file", {
        path: profileFilePath.trim(),
        document_type: profileFileType,
      });
      profileFilePath = "";
      await loadProfile();
      status = "Profile file digested";
    } catch (error) {
      status = readableError("Could not read profile file", error);
    } finally {
      busy = false;
    }
  }

  async function addProfileNotes(event: Event) {
    event.preventDefault();
    if (!profileNotes.trim()) return;
    busy = true;
    status = "Saving note...";
    try {
      profile = await postJson<CandidateProfile>("/profile/notes", { notes: profileNotes });
      profileNotes = "";
      status = "Profile note saved";
    } catch (error) {
      status = readableError("Could not save note", error);
    } finally {
      busy = false;
    }
  }

  async function reviewProfileDialogue(event: Event) {
    event.preventDefault();
    if (!profileChatQuestion.trim() || !profileChatAnswer.trim()) return;
    busy = true;
    status = "Digesting profile conversation...";
    try {
      profileChatReview = await postJson<InterviewAnswerReviewResponse>("/interview/review-answer", {
        question: `Profile deep-dive: ${profileChatQuestion}`,
        answer: profileChatAnswer,
        jd_id: selectedJd?.jd_id,
        source: "profile",
        save_session: false,
      });
      status = "Profile suggestions ready";
    } catch (error) {
      status = readableError("Could not digest profile conversation", error);
    } finally {
      busy = false;
    }
  }

  async function addProfileItem(event: Event) {
    event.preventDefault();
    if (!profileItemValue.trim()) return;
    busy = true;
    status = "Updating profile...";
    try {
      profile = await postJson<CandidateProfile>("/profile/items", {
        category: profileItemCategory,
        value: profileItemValue,
      });
      profileItemValue = "";
      status = "Profile updated";
    } catch (error) {
      status = readableError("Could not update profile", error);
    } finally {
      busy = false;
    }
  }

  async function deleteProfileItem(category: ProfileListCategory, value: string) {
    busy = true;
    status = "Updating profile...";
    try {
      profile = await postJson<CandidateProfile>("/profile/items/delete", { category, value });
      status = "Profile updated";
    } catch (error) {
      status = readableError("Could not update profile", error);
    } finally {
      busy = false;
    }
  }

  function openProfileDetail(category: ProfileListCategory, value: string) {
    profileDetailTab = "overview";
    profileDetail = {
      originalCategory: category,
      category,
      originalValue: value,
      draftValue: value,
      draftFields: profileDetailFieldsFromValue(value, category),
    };
  }

  function updateProfileDetailCategory(category: ProfileListCategory) {
    if (!profileDetail) return;
    profileDetail = {
      ...profileDetail,
      category,
      draftFields: profileDetailFieldsFromValue(profileDetail.draftValue, category),
    };
  }

  function updateProfileDetailDraft(value: string) {
    if (!profileDetail) return;
    profileDetail = {
      ...profileDetail,
      draftValue: value,
      draftFields: profileDetailFieldsFromValue(value, profileDetail.category),
    };
  }

  function updateProfileDetailField(key: string, value: string) {
    if (!profileDetail) return;
    const draftFields = { ...profileDetail.draftFields, [key]: value };
    profileDetail = {
      ...profileDetail,
      draftFields,
      draftValue: profileDetailValueFromFields(draftFields, profileDetail.category),
    };
  }

  async function saveProfileDetail() {
    if (!profileDetail) return;
    const detail = profileDetail;
    const nextValue = profileDetailValueFromFields(detail.draftFields, detail.category).trim();
    busy = true;
    status = "Updating profile...";
    try {
      if (detail.originalValue !== nextValue || detail.originalCategory !== detail.category) {
        if (nextValue) {
          profile = await patchJson<CandidateProfile>("/profile/items", {
            original_category: detail.originalCategory,
            original_value: detail.originalValue,
            category: detail.category,
            value: nextValue,
          });
        } else {
          profile = await postJson<CandidateProfile>("/profile/items/delete", {
            category: detail.originalCategory,
            value: detail.originalValue,
          });
        }
        await Promise.all([loadProfileEvidence(), loadSelectedJdMatch()]);
      }
      profileDetail = null;
      status = nextValue ? "Profile item updated" : "Profile item removed";
    } catch (error) {
      status = readableError("Could not update profile item", error);
    } finally {
      busy = false;
    }
  }

  async function removeProfileDetail() {
    if (!profileDetail) return;
    const detail = profileDetail;
    busy = true;
    status = "Updating profile...";
    try {
      profile = await postJson<CandidateProfile>("/profile/items/delete", {
        category: detail.originalCategory,
        value: detail.originalValue,
      });
      await Promise.all([loadProfileEvidence(), loadSelectedJdMatch()]);
      profileDetail = null;
      status = "Profile item removed";
    } catch (error) {
      status = readableError("Could not remove profile item", error);
    } finally {
      busy = false;
    }
  }

  async function openSourceDocument(record: DocumentRecord) {
    busy = true;
    status = "Opening source evidence...";
    try {
      const detail = await getJson<DocumentDetailRecord>(`/documents/${encodeURIComponent(record.document_id)}`);
      sourceDetail = {
        record: detail,
        draftName: detail.name,
        draftType: documentTypeValue(detail.document_type),
        draftText: detail.text,
      };
      status = "Source evidence opened";
    } catch (error) {
      status = readableError("Could not open source evidence", error);
    } finally {
      busy = false;
    }
  }

  async function saveSourceDocument() {
    if (!sourceDetail) return;
    const detail = sourceDetail;
    busy = true;
    status = "Updating source evidence...";
    try {
      const updated = await patchJson<DocumentDetailRecord>(`/documents/${encodeURIComponent(detail.record.document_id)}`, {
        name: detail.draftName,
        document_type: detail.draftType,
        text: detail.draftText,
      });
      sourceDetail = {
        record: updated,
        draftName: updated.name,
        draftType: documentTypeValue(updated.document_type),
        draftText: updated.text,
      };
      await loadDocuments();
      status = "Source evidence updated";
    } catch (error) {
      status = readableError("Could not update source evidence", error);
    } finally {
      busy = false;
    }
  }

  async function deleteSourceDocument() {
    if (!sourceDetail) return;
    const documentId = sourceDetail.record.document_id;
    busy = true;
    status = "Deleting source evidence...";
    try {
      await deleteJson(`/documents/${encodeURIComponent(documentId)}`);
      sourceDetail = null;
      await loadDocuments();
      status = "Source evidence deleted";
    } catch (error) {
      status = readableError("Could not delete source evidence", error);
    } finally {
      busy = false;
    }
  }

  async function reviewPracticeAnswer(event: Event) {
    event.preventDefault();
    if (!practiceQuestion.trim() || !practiceAnswer.trim()) return;
    busy = true;
    status = "Reviewing answer...";
    try {
      const modeText = practiceModes.map((mode) => practiceModeLabel(mode)).join(", ");
      practiceReview = await postJson<InterviewAnswerReviewResponse>("/interview/review-answer", {
        question: `${practiceQuestion}\n\nPractice modes: ${modeText || "general review"}`,
        answer: practiceAnswer,
        jd_id: selectedJd?.jd_id,
        source: "practice",
        save_session: true,
      });
      await loadSession();
      await loadSessionSummary();
      status = "Review ready";
    } catch (error) {
      status = readableError("Could not review answer", error);
    } finally {
      busy = false;
    }
  }

  async function saveReviewUpdate(value: string) {
    profileNotes = value;
    await addProfileNotes(new Event("submit"));
  }

  function chatId(prefix: string) {
    return `${prefix}_${Date.now()}_${Math.random().toString(16).slice(2)}`;
  }

  function appendProfileMessage(message: Omit<ConsoleChatMessage, "id">) {
    profileChatMessages = [...profileChatMessages, { id: chatId("profile"), ...message }];
  }

  function appendPracticeMessage(message: Omit<ConsoleChatMessage, "id">) {
    practiceChatMessages = [...practiceChatMessages, { id: chatId("practice"), ...message }];
  }

  function reviewReadyForProfile(review: InterviewAnswerReviewResponse) {
    return review.score >= 4 && review.profile_updates.length > 0;
  }

  function inferProfileInputMode(text: string): Exclude<ProfileInputMode, "auto"> {
    const trimmed = text.trim();
    if (/^https?:\/\//i.test(trimmed)) return "link";
    if (/^(?:[a-zA-Z]:\\|\\\\|\/).+\.(?:pdf|docx?|xlsx|txt|md|csv|json|html?)$/i.test(trimmed)) return "file";
    if (trimmed.length > 700 || trimmed.split(/\n/).length > 6) return "text";
    return "memory";
  }

  function chatHistory(messages: ConsoleChatMessage[]) {
    return messages
      .slice(-8)
      .map((message) => ({ role: message.role, content: message.text }))
      .filter((message) => message.content.trim());
  }

  function chatResponseText(response: ChatResponse) {
    const parts = [
      response.message,
      response.answer.key_bullets.length ? response.answer.key_bullets.map((item) => `- ${item}`).join("\n") : "",
      response.answer.follow_up_prep.length ? `Next: ${response.answer.follow_up_prep.join(" ")}` : "",
      response.answer.risk_warning ? `Note: ${response.answer.risk_warning}` : "",
    ].filter(Boolean);
    return parts.join("\n\n");
  }

  function looksProfileEditCommand(text: string) {
    return /\b(modify|revise|rewrite|polish|improve|edit|clean|fix)\b/i.test(text) || /(修改|润色|优化|改写|调整|编辑)/.test(text);
  }

  function looksProfileFactUpdate(text: string) {
    const lower = text.toLowerCase();
    return (
      /\b(gpa|degree|school|university|college|company|employer|role|title|location|date|dates|from|to|skill|tools?|impact|metric|salary)\b/i.test(text) ||
      /\d{4}|[0-4]\.\d{1,3}|%/.test(text) ||
      ["毕业", "学校", "公司", "职位", "地点", "时间", "日期", "技能", "指标", "更新"].some((word) => lower.includes(word))
    );
  }

  function looksProfileAssistantRequest(text: string, effectiveMode: Exclude<ProfileInputMode, "auto">) {
    if (effectiveMode !== "memory") return false;
    if (looksProfileFactUpdate(text)) return false;
    const trimmed = text.trim();
    return (
      looksProfileEditCommand(trimmed) ||
      /^(help|what|why|how|can you|could you|please|review|audit|explain|suggest)\b/i.test(trimmed) ||
      /[?？]$/.test(trimmed) ||
      /(帮我|怎么|为什么|建议|检查|审核|解释)/.test(trimmed)
    );
  }

  function polishProfileDraft(value: string, category: ProfileListCategory) {
    const fields = structuredProfileFields(value);
    if (!fields.size) return value.trim();
    const specs = profileDetailFieldSpecs(category);
    const used = new Set<string>();
    const lines: string[] = [];
    for (const spec of specs) {
      const clean = cleanProfileDisplay(fields.get(spec.key));
      used.add(spec.key);
      if (clean) lines.push(`${spec.label}: ${clean}`);
    }
    for (const [key, fieldValue] of fields) {
      if (used.has(key)) continue;
      const clean = cleanProfileDisplay(fieldValue);
      if (clean) lines.push(`${fieldLabelFromKey(key)}: ${clean}`);
    }
    return lines.join("\n") || value.trim();
  }

  function maybeApplyLocalProfileEdit(text: string) {
    const active = activeProfileCandidate();
    if (!active || !looksProfileEditCommand(text) || looksProfileFactUpdate(text)) return false;
    const current = profileCandidateDraft || candidateContent(active);
    const revised = polishProfileDraft(current, active.category);
    profileCandidateDraft = revised;
    profileFlowStatus = "I cleaned the current confirmation card in the editor. Review it, add missing facts if needed, then save.";
    appendProfileMessage({
      role: "assistant",
      text:
        revised === current
          ? "I am already using the clean structured version in the card. Tell me the exact change you want, or edit the fields directly before saving."
          : "I cleaned the current card in the editor. I only removed weak placeholders and kept the same evidence-backed fields.",
    });
    return true;
  }

  function profileAssistantLiveContext() {
    const active = activeProfileCandidate();
    const parts = [
      "ShadowTwin Profile mode. Purpose: classify, edit, and confirm profile evidence. Do not save new facts unless the user confirms a card.",
    ];
    if (active) {
      parts.push(
        [
          "Current confirmation card:",
          `Category: ${profileSectionLabel(active.category)}`,
          `Title: ${candidateDisplayTitle(active)}`,
          `Draft:\n${profileCandidateDraft || candidateContent(active)}`,
          active.follow_up_questions.length ? `Open question: ${active.follow_up_questions[0]}` : "",
        ].filter(Boolean).join("\n")
      );
    }
    if (profileDetail) {
      parts.push(`Open profile editor:\nCategory: ${profileSectionLabel(profileDetail.category)}\nDraft:\n${profileDetail.draftValue}`);
    }
    const records = profileRecordsForCategory(profileLibraryCategory)
      .slice(0, 5)
      .map((record, index) => `${index + 1}. ${record.title} | ${record.meta} | ${record.description}`);
    if (records.length) parts.push(`Visible ${profileSectionLabel(profileLibraryCategory)} records:\n${records.join("\n")}`);
    return parts.join("\n\n");
  }

  function profileAssistantPrompt(text: string) {
    return [
      "Profile Copilot request. Help the user edit, understand, or organize Profile data.",
      "Do not invent employers, degrees, dates, GPA, metrics, or tools.",
      "If editing a current card, suggest concise changes that keep the same structured labels.",
      `User request: ${text}`,
    ].join("\n");
  }

  function looksGeneratePracticeIntent(text: string) {
    return /\b(generate|start|build|new|next|plan)\b/i.test(text) || /(生成|开始|下一个|计划|出题)/.test(text);
  }

  function looksPracticeCoachIntent(text: string) {
    const trimmed = text.trim();
    return (
      /^(help|hint|coach|rewrite|improve|explain|what should|how should|give me|show me)\b/i.test(trimmed) ||
      /[?？]$/.test(trimmed) ||
      /(提示|帮我|怎么答|如何答|改写|润色|解释|建议)/.test(trimmed)
    );
  }

  function practiceLiveContext() {
    const item = activePracticeItem();
    return [
      "ShadowTwin Practice mode. Purpose: coach and review interview practice. Do not save Profile facts automatically.",
      `Session: ${practiceSessionKindLabel()}`,
      `Current question: ${item?.question || practiceQuestion || "No active question"}`,
      item?.goal ? `Goal: ${item.goal}` : "",
      practiceReview ? `Latest review: ${practiceReview.score}/5. Gaps: ${practiceReview.gaps.join("; ")}` : "",
      practiceAnswer ? `Latest submitted answer:\n${practiceAnswer}` : "",
      selectedJd ? `Selected JD: ${selectedJd.jd.company} ${selectedJd.jd.job_title}` : "",
    ].filter(Boolean).join("\n");
  }

  function practiceCoachPrompt(text: string) {
    return [
      "Practice Copilot request. Help the user prepare or improve the current answer.",
      "If the user asks for a hint, give concise coaching, not a full saved answer.",
      "If the user asks for a rewrite, use only the current answer/question context and avoid inventing facts.",
      `User request: ${text}`,
    ].join("\n");
  }

  async function sendPracticeCoachChat(text: string) {
    busy = true;
    status = "Practice coach thinking...";
    try {
      const response = await postJson<ChatResponse>("/chat", {
        message: practiceCoachPrompt(text),
        jd_id: selectedJd?.jd_id,
        history: chatHistory(practiceChatMessages),
        live_context: practiceLiveContext(),
        save_session: false,
      });
      appendPracticeMessage({ role: "assistant", kind: "normal", text: chatResponseText(response) || "I did not get a useful coaching reply." });
      status = "Practice coaching ready";
    } catch (error) {
      appendPracticeMessage({ role: "assistant", text: readableError("Practice chat failed", error) });
      status = readableError("Could not send Practice chat", error);
    } finally {
      busy = false;
    }
  }

  function profileModeLabel(mode: ProfileInputMode) {
    if (mode === "auto") return "Auto";
    if (mode === "memory") return "Memory";
    if (mode === "link") return "Link";
    if (mode === "file") return "File";
    return "Text";
  }

  function inputValue(event: Event) {
    const target = event.currentTarget;
    if (target instanceof HTMLInputElement || target instanceof HTMLTextAreaElement || target instanceof HTMLSelectElement) {
      return target.value;
    }
    return "";
  }

  function documentTypeValue(value: string): "resume" | "jd" | "project" | "notes" | "other" {
    return ["resume", "jd", "project", "notes", "other"].includes(value) ? (value as "resume" | "jd" | "project" | "notes" | "other") : "other";
  }

  function activeProfileCandidate() {
    return currentProfileCandidate;
  }

  function candidateContent(candidate: ProfileCandidateUpdate | null) {
    return (candidate?.optimized_content || candidate?.content || "").trim();
  }

  function candidateDisplayTitle(candidate: ProfileCandidateUpdate | null) {
    if (!candidate) return "Profile candidate";
    return candidate.title || profileSectionLabel(candidate.category);
  }

  function setProfileCandidateQueue(candidates: ProfileCandidateUpdate[]) {
    const existingKeys = new Set(profileCandidateQueue.map((item) => profileCandidateKey(item)));
    const next = candidates
      .filter((candidate) => candidateContent(candidate))
      .filter((candidate) => !existingKeys.has(profileCandidateKey(candidate)))
      .map((candidate) => ({ ...candidate, saved: false, skipped: false }));
    profileCandidateQueue = [...profileCandidateQueue.filter((item) => !item.saved && !item.skipped), ...next];
    activeProfileCandidateIndex = Math.min(activeProfileCandidateIndex, Math.max(profileCandidateQueue.length - 1, 0));
    if (next.length) {
      profileSavedThisBatch = 0;
      profileSkippedThisBatch = 0;
      profileFlowStatus = `AI prepared ${next.length} item${next.length === 1 ? "" : "s"}. Review the first card, answer any question, then save or skip.`;
    } else if (!profileCandidateQueue.length) {
      profileFlowStatus = "No new Profile card needs confirmation.";
    }
    syncProfileCandidateDraft();
  }

  function profileCandidateKey(candidate: ProfileCandidateUpdate) {
    return `${candidate.category}|${candidateContent(candidate).toLowerCase().replace(/\s+/g, " ").slice(0, 180)}`;
  }

  function syncProfileCandidateDraft() {
    profileCandidateDraft = candidateContent(activeProfileCandidate());
    profileFollowupDraft = "";
  }

  function selectProfileCandidate(index: number) {
    activeProfileCandidateIndex = Math.max(0, Math.min(index, profileCandidateQueue.length - 1));
    syncProfileCandidateDraft();
  }

  function nextProfileCandidate() {
    const nextIndex = Math.min(activeProfileCandidateIndex + 1, Math.max(profileCandidateQueue.length - 1, 0));
    selectProfileCandidate(nextIndex);
  }

  function previousProfileCandidate() {
    selectProfileCandidate(Math.max(activeProfileCandidateIndex - 1, 0));
  }

  function dismissActiveProfileCandidate(saved = false) {
    const active = activeProfileCandidate();
    if (!active) return;
    if (saved) profileSavedThisBatch += 1;
    else profileSkippedThisBatch += 1;
    profileCandidateQueue = profileCandidateQueue.filter((item) => item.id !== active.id);
    activeProfileCandidateIndex = Math.min(activeProfileCandidateIndex, Math.max(profileCandidateQueue.length - 1, 0));
    syncProfileCandidateDraft();
    if (profileCandidateQueue.length) {
      profileFlowStatus = `${saved ? "Saved" : "Skipped"}. Next card is ready for review.`;
    } else {
      const savedText = profileSavedThisBatch ? `${profileSavedThisBatch} saved` : "";
      const skippedText = profileSkippedThisBatch ? `${profileSkippedThisBatch} skipped` : "";
      profileFlowStatus = `Confirmation queue complete${savedText || skippedText ? `: ${[savedText, skippedText].filter(Boolean).join(", ")}.` : "."}`;
    }
  }

  function askAboutActiveProfileCandidate(question = profileFollowupDraft.trim()) {
    const active = activeProfileCandidate();
    if (!active) return;
    const prompt = question || active.follow_up_questions[0] || "What detail should be confirmed before saving this profile item?";
    profileComposer = `Clarify this ${profileSectionLabel(active.category)} card before saving.\nQuestion to resolve: ${prompt}\n\nCurrent draft:\n${profileCandidateDraft || candidateContent(active)}`;
    profileFlowStatus = "Clarification copied into the composer. Add your answer or extra context, then send it to AI.";
    profileFollowupDraft = "";
  }

  function mergeActiveProfileCandidateWithExisting() {
    const active = activeProfileCandidate();
    const draft = profileCandidateDraft || candidateContent(active);
    if (!active || !draft.trim()) return;
    const records = profileRecordsForCategory(active.category).filter((record) => record.editable);
    const target = records
      .map((record) => ({ record, score: evidenceMatchScore(draft, `${record.title} ${record.meta} ${record.description} ${record.rawValue}`) }))
      .sort((a, b) => b.score - a.score)[0]?.record;
    if (!target) {
      profileFlowStatus = "No editable existing record found in this category. Save this as a new Profile card or change category first.";
      return;
    }
    const merged = `${target.rawValue.trim()}\n\nMerged candidate evidence:\n${draft.trim()}`.trim();
    profileDetailTab = "edit";
    profileDetail = {
      originalCategory: target.category,
      category: target.category,
      originalValue: target.rawValue,
      draftValue: merged,
      draftFields: profileDetailFieldsFromValue(merged, target.category),
    };
    profileFlowStatus = `Merged the candidate into "${target.title}" for review. Save the editor when the combined record looks right.`;
  }

  async function saveProfileMemory(value: string, category: ProfileListCategory = profileCategoryFromCandidate(value), options: { silent?: boolean } = {}) {
    const clean = profileCandidateContent(value, category);
    if (!clean) return;
    busy = true;
    status = "Saving to Profile...";
    try {
      profile = await postJson<CandidateProfile>("/profile/items", { category, value: clean });
      await Promise.all([loadProfileEvidence(), loadSelectedJdMatch()]);
      if (!options.silent) appendProfileMessage({ role: "assistant", text: `Saved to ${profileSectionLabel(category)}.` });
      status = "Profile updated";
    } catch (error) {
      status = readableError("Could not save profile memory", error);
    } finally {
      busy = false;
    }
  }

  async function saveActiveProfileCandidate() {
    const active = activeProfileCandidate();
    if (!active) return;
    const draft = profileCandidateDraft || candidateContent(active);
    if (active.evidence_id) {
      busy = true;
      try {
        await postJson(`/profile/evidence/${encodeURIComponent(active.evidence_id)}/transition`, {
          status: "confirmed",
          content: draft,
        });
        await Promise.all([loadProfile(), loadProfileEvidence(), loadSelectedJdMatch()]);
        status = "Evidence confirmed and saved to Profile";
      } catch (error) {
        status = readableError("Could not confirm Profile evidence", error);
        busy = false;
        return;
      } finally {
        busy = false;
      }
    } else {
      await saveProfileMemory(draft, active.category, { silent: true });
    }
    dismissActiveProfileCandidate(true);
  }

  function triggerProfileAttachment(kind: "file" | "image") {
    if (kind === "image") {
      profileImageInput?.click();
      return;
    }
    profileFileInput?.click();
  }

  async function handleProfileFileSelection(event: Event, kind: "file" | "image") {
    const input = event.currentTarget as HTMLInputElement;
    const file = input.files?.[0];
    input.value = "";
    if (!file) return;
    await uploadProfileAttachment(file, kind);
  }

  async function uploadProfileAttachment(file: File, kind: "file" | "image") {
    appendProfileMessage({ role: "user", text: `${kind === "image" ? "Image" : "Attachment"}: ${file.name}` });
    busy = true;
    status = kind === "image" ? "Reading image attachment..." : "Reading attachment...";
    try {
      const content_base64 = await readFileBase64(file);
      const intake = await postJson<ProfileIntakeResponse>("/profile/intake/upload", {
        name: file.name,
        content_base64,
        jd_id: selectedJd?.jd_id,
      });
      if (intake.document_id) await loadDocuments();
      profileChatReview = intake.review;
      setProfileCandidateQueue(intake.profile_candidates);
      appendProfileMessage({
        role: "assistant",
        text: intake.profile_candidates.length
          ? `Source analyzed. I staged ${intake.profile_candidates.length} profile card${intake.profile_candidates.length === 1 ? "" : "s"} below for one-by-one confirmation.`
          : "Source analyzed, but I did not find a new profile card to save yet.",
      });
      status = "Attachment analyzed";
    } catch (error) {
      appendProfileMessage({ role: "assistant", text: readableError("I could not process that attachment", error) });
      status = readableError("Could not read attachment", error);
    } finally {
      busy = false;
    }
  }

  function readFileBase64(file: File): Promise<string> {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onerror = () => reject(reader.error ?? new Error("Could not read file"));
      reader.onload = () => {
        const value = String(reader.result ?? "");
        resolve(value.includes(",") ? value.split(",", 2)[1] : value);
      };
      reader.readAsDataURL(file);
    });
  }

  async function sendProfileChat(event: Event) {
    event.preventDefault();
    const text = profileComposer.trim();
    if (!text) return;
    const effectiveMode = profileInputMode === "auto" ? inferProfileInputMode(text) : profileInputMode;
    profileComposer = "";
    appendProfileMessage({ role: "user", text });
    if (maybeApplyLocalProfileEdit(text)) return;
    if (looksProfileAssistantRequest(text, effectiveMode)) {
      await sendProfileAssistantMessage(text);
      return;
    }
    await sendProfileIntakeMessage(text, effectiveMode);
  }

  async function sendProfileAssistantMessage(text: string) {
    if (looksProfileEditCommand(text) && !activeProfileCandidate() && !profileDetail) {
      appendProfileMessage({
        role: "assistant",
        text: "Select a confirmation card or open a Profile record first, then I can modify that exact item. If this is new evidence, paste the actual fact or attach the source.",
      });
      profileFlowStatus = "No active card is selected for editing. Choose a card or paste evidence to create one.";
      return;
    }
    busy = true;
    status = activeProfileCandidate() ? "Editing Profile context..." : "Profile assistant thinking...";
    try {
      const response = await postJson<ChatResponse>("/chat", {
        message: profileAssistantPrompt(text),
        jd_id: selectedJd?.jd_id,
        history: chatHistory(profileChatMessages),
        live_context: profileAssistantLiveContext(),
        save_session: false,
      });
      appendProfileMessage({ role: "assistant", kind: "source", text: chatResponseText(response) || "I did not get a useful profile reply." });
      profileFlowStatus = activeProfileCandidate()
        ? "Profile chat used the current confirmation card as context. Edit the draft or save it when ready."
        : "Profile chat complete. Paste evidence when you want AI to create confirmation cards.";
      status = "Profile chat updated";
    } catch (error) {
      appendProfileMessage({ role: "assistant", text: readableError("Profile chat failed", error) });
      status = readableError("Could not send Profile chat", error);
    } finally {
      busy = false;
    }
  }

  async function sendProfileIntakeMessage(text: string, effectiveMode: Exclude<ProfileInputMode, "auto">) {
    busy = true;
    try {
      status =
        effectiveMode === "link"
          ? "Reading source link..."
          : effectiveMode === "file"
            ? "Reading source file..."
            : effectiveMode === "text"
              ? "Digesting pasted source..."
              : "Digesting profile memory...";

      const intake = await postJson<ProfileIntakeResponse>("/profile/intake", {
        content: text,
        source_type: profileInputMode,
        jd_id: selectedJd?.jd_id,
      });
      if (intake.document_id) {
        if (intake.document_type === "jd") {
          await loadJds();
        } else {
          await loadDocuments();
        }
      }
      profileChatReview = intake.review;
      setProfileCandidateQueue(intake.profile_candidates);
      const diagnostics =
        intake.document_id && intake.source_type !== "memory" && intake.document_type !== "jd"
          ? `${intake.document_type} source · ${intake.chunks_indexed} chunks · ${intake.word_count} words`
          : "";
      if (diagnostics) profileFlowStatus = `${diagnostics}. ${profileFlowStatus}`;
      if (intake.document_type === "jd") {
        appendProfileMessage({
          role: "assistant",
          text: "That looks like a job description, so I moved it to Target JD instead of saving it as Profile evidence. Use Target JD for role analysis; Profile only keeps your own resume, LinkedIn, projects, notes, and confirmed facts.",
        });
        profileFlowStatus = "External JD routed to Target JD. It will not appear in Profile source evidence.";
        await loadProfile();
        status = "JD routed to Target JD";
        return;
      }
      if (intake.source_type === "link" || intake.source_type === "file" || intake.source_type === "text") {
        appendProfileMessage({
          role: "assistant",
          text: `${
            intake.profile_candidates.length
              ? `I staged ${intake.profile_candidates.length} profile card${intake.profile_candidates.length === 1 ? "" : "s"} below. Review one card at a time.`
              : `I can use this as evidence, but I did not find a new Profile item to save yet: ${intake.review.score}/5.`
          }`,
        });
      } else {
        appendProfileMessage({
          role: "assistant",
          text: intake.profile_candidates.length
            ? `I staged ${intake.profile_candidates.length} profile card${intake.profile_candidates.length === 1 ? "" : "s"} below. Review one card at a time.`
            : "I did not create a Profile card from that message. Send a specific fact or source, or select a card/record first if you want me to edit it.",
        });
      }
      await loadProfile();
      status = "Profile conversation updated";
    } catch (error) {
      appendProfileMessage({ role: "assistant", text: readableError("I could not process that", error) });
      status = readableError("Could not process profile chat", error);
    } finally {
      busy = false;
    }
  }

  async function buildPracticePlan() {
    busy = true;
    status = "Building practice plan...";
    try {
      const codeSession = isCodePracticeSession();
      const response = await postJson<PracticePlanResponse>("/practice/plan", {
        jd_id: selectedJd?.jd_id,
        focus_modes: codeSession ? ["correction", "scoring"] : practiceModes,
        include_coding: codeSession,
        difficulty: practiceDifficulty,
        question_type: codeSession ? "coding" : practiceQuestionType,
        sources: codeSession ? Array.from(new Set([...practiceSourceFilters, "coding"])) : practiceSourceFilters.filter((item) => item !== "coding"),
        count: 7,
      });
      practicePlan = response.items;
      practiceStrategy = response.strategy;
      activePracticeIndex = 0;
      const first = practicePlanForSession()[0] ?? response.items[0];
      if (first) {
        practiceQuestion = first.question;
        if (isTechnicalPracticeItem(first)) {
          setPracticeSessionKind("code");
          if (first.starter_code && !practiceCodeDraft.trim()) practiceCodeDraft = first.starter_code;
        }
        appendPracticeMessage({
          role: "assistant",
          text: `${response.strategy}\n\nFirst question: ${first.question}\nGoal: ${first.goal}`,
        });
      } else {
        appendPracticeMessage({ role: "assistant", text: response.strategy || "Practice plan is ready." });
      }
      status = "Practice plan ready";
    } catch (error) {
      appendPracticeMessage({ role: "assistant", text: readableError("Could not build a practice plan", error) });
      status = readableError("Could not build practice plan", error);
    } finally {
      busy = false;
    }
  }

  function nextPracticeQuestion() {
    const plan = practicePlanForSession();
    if (!plan.length) {
      void buildPracticePlan();
      return;
    }
    const nextIndex = Math.min(activePracticeIndex + 1, plan.length - 1);
    activePracticeIndex = nextIndex;
    practiceQuestion = plan[nextIndex]?.question ?? practiceQuestion;
    const item = plan[nextIndex];
    if (item) {
      if (isTechnicalPracticeItem(item)) {
        setPracticeSessionKind("code");
        if (item.starter_code && !practiceCodeDraft.trim()) practiceCodeDraft = item.starter_code;
      }
      appendPracticeMessage({ role: "assistant", text: `Next question: ${item.question}\nGoal: ${item.goal}` });
    }
  }

  function selectPracticePlanItem(index: number, item: PracticePlanItem) {
    activePracticeIndex = index;
    practiceQuestion = item.question;
    if (isTechnicalPracticeItem(item)) {
      setPracticeSessionKind("code");
      if (item.starter_code && !practiceCodeDraft.trim()) practiceCodeDraft = item.starter_code;
    } else if (isCodePracticeSession()) {
      setPracticeSessionKind("interview");
    }
  }

  function usePracticeQuestionText(text: string, category = selectedQuestionBankKey) {
    practiceQuestion = text;
    if (category === "coding" || /coding|code|algorithm/i.test(text)) {
      setPracticeSessionKind("code");
      return;
    }
    if (isCodePracticeSession()) {
      setPracticeSessionKind("interview");
    }
  }

  async function sendPracticeChat(event: Event) {
    event.preventDefault();
    if (isCodePracticeSession()) return;
    const text = practiceComposer.trim();
    if (!text) return;
    practiceComposer = "";
    appendPracticeMessage({ role: "user", text });
    if (looksPracticeCoachIntent(text)) {
      if (!practiceQuestion.trim() && looksGeneratePracticeIntent(text)) {
        await buildPracticePlan();
        return;
      }
      await sendPracticeCoachChat(text);
      return;
    }
    if (!practiceQuestion.trim()) {
      await buildPracticePlan();
      return;
    }
    practiceAnswer = text;
    await reviewPracticeText(text, practiceQuestion, "review");
  }

  async function reviewCodePractice() {
    const code = practiceCodeDraft.trim();
    if (!code) return;
    setPracticeSessionKind("code");
    const notes = practiceCodeNotes.trim();
    const payload = [
      `Language: ${practiceCodeLanguage || "unspecified"}`,
      notes ? `Approach / complexity / test notes: ${notes}` : "",
      "Code:",
      code,
    ].filter(Boolean).join("\n");
    appendPracticeMessage({ role: "user", kind: "code", text: `\`\`\`\n${payload}\n\`\`\`` });
    await reviewPracticeText(payload, practiceQuestion || "Review this coding solution for correctness, edge cases, complexity, and explanation.", "code");
  }

  async function saveCurrentPracticeQuestion() {
    const question = (activePracticeItem()?.question || practiceQuestion).trim();
    if (!question) return;
    busy = true;
    status = "Saving practice question...";
    try {
      const saved = await postJson<{ question: { id: string; text: string } }>("/practice/questions", {
        text: question,
        jd_id: selectedJd?.jd_id,
        source: activePracticeItem() ? "planner" : "manual",
        type: activePracticeItem()?.category || practiceQuestionType || "manual",
        difficulty: practiceDifficulty,
        goal: activePracticeItem()?.goal ?? "",
      });
      await loadPracticeQuestions();
      appendPracticeMessage({ role: "assistant", text: `Saved this question to the Practice bank: ${saved.question.id}.` });
      status = "Question saved";
    } catch (error) {
      status = readableError("Could not save question", error);
    } finally {
      busy = false;
    }
  }

  function openPracticeQuestion(record: PracticeQuestionRecord) {
    practiceQuestionDetail = {
      record,
      draftText: record.text,
      draftType: record.type,
      draftDifficulty: record.difficulty,
      draftGoal: record.goal,
    };
  }

  async function savePracticeQuestionDetail() {
    if (!practiceQuestionDetail) return;
    const detail = practiceQuestionDetail;
    busy = true;
    status = "Updating saved question...";
    try {
      const saved = await patchJson<{ question: PracticeQuestionRecord }>(`/practice/questions/${encodeURIComponent(detail.record.id)}`, {
        text: detail.draftText,
        type: detail.draftType,
        difficulty: detail.draftDifficulty,
        goal: detail.draftGoal,
      });
      practiceQuestionDetail = {
        record: saved.question,
        draftText: saved.question.text,
        draftType: saved.question.type,
        draftDifficulty: saved.question.difficulty,
        draftGoal: saved.question.goal,
      };
      await loadPracticeQuestions();
      status = "Saved question updated";
    } catch (error) {
      status = readableError("Could not update saved question", error);
    } finally {
      busy = false;
    }
  }

  async function deletePracticeQuestion(record = practiceQuestionDetail?.record ?? null) {
    if (!record) return;
    busy = true;
    status = "Deleting saved question...";
    try {
      await deleteJson(`/practice/questions/${encodeURIComponent(record.id)}`);
      practiceQuestionDetail = null;
      await loadPracticeQuestions();
      status = "Saved question deleted";
    } catch (error) {
      status = readableError("Could not delete saved question", error);
    } finally {
      busy = false;
    }
  }

  async function endPracticeSession() {
    const active = [...activeCaptures];
    for (const item of active) {
      await stopCapture(item.source);
    }
    await loadSession();
    await loadSessionSummary();
    settingsTab = "session";
  }

  async function refreshReviewPage() {
    await Promise.all([loadSession(), loadSessionSummary()]);
  }

  async function deleteTranscriptEvent(eventId: string) {
    busy = true;
    status = "Deleting transcript event...";
    try {
      await deleteJson(`/sessions/default/transcripts/${encodeURIComponent(eventId)}`);
      await loadSession();
      await loadSessionSummary();
      status = "Transcript event deleted";
    } catch (error) {
      status = readableError("Could not delete transcript event", error);
    } finally {
      busy = false;
    }
  }

  async function clearReviewSession() {
    busy = true;
    status = "Clearing review session...";
    try {
      await deleteJson("/sessions/default");
      transcriptEvents = [];
      sessionAnswers = [];
      sessionReviews = [];
      sessionSummary = null;
      activeReviewQuestionId = "";
      status = "Review session cleared";
    } catch (error) {
      status = readableError("Could not clear review session", error);
    } finally {
      busy = false;
    }
  }

  async function reviewPracticeText(answer: string, question: string, kind: "review" | "code") {
    busy = true;
    status = kind === "code" ? "Reviewing code..." : "Reviewing answer...";
    try {
      practiceAnswer = answer;
      const modeText = practiceModes.map((mode) => practiceModeLabel(mode)).join(", ");
      const review = await postJson<InterviewAnswerReviewResponse>("/interview/review-answer", {
        question: `${question}\n\nPractice modes: ${modeText || "general review"}${kind === "code" ? "\nCode review: check correctness, edge cases, complexity, and communication." : ""}`,
        answer,
        jd_id: selectedJd?.jd_id,
        source: kind === "code" ? "code" : "practice",
        save_session: true,
      });
      practiceReview = review;
      await loadSession();
      await loadSessionSummary();
      appendPracticeMessage({
        role: "assistant",
        kind,
        review,
        text: `Score: ${review.score}/5. ${review.suggested_rewrite || "Use the notes below to tighten the answer."}`,
      });
      status = "Practice review ready";
    } catch (error) {
      appendPracticeMessage({ role: "assistant", text: readableError("Could not review this answer", error) });
      status = readableError("Could not review answer", error);
    } finally {
      busy = false;
    }
  }

  function togglePracticeMode(mode: PracticeMode) {
    practiceModes = practiceModes.includes(mode) ? practiceModes.filter((item) => item !== mode) : [...practiceModes, mode];
  }

  function setPracticeSessionKind(kind: PracticeSessionKind) {
    const changed = practiceSessionKind !== kind;
    practiceSessionKind = kind;
    if (changed) {
      activePracticeIndex = 0;
      practiceReview = null;
    }
    if (kind === "code") {
      practiceCodeMode = true;
      practiceAnswerMode = "code";
      practiceQuestionType = "coding";
      selectedQuestionBankKey = "coding";
      practiceSourceFilters = Array.from(new Set([...practiceSourceFilters.filter((item) => item !== "behavioral"), "coding"]));
      practiceModes = practiceModes.filter((mode) => mode !== "mock_interview" && mode !== "profile_deep_dive");
      if (!practiceModes.length) practiceModes = ["correction", "scoring"];
      const codeItem = practicePlanForSession()[0];
      if (codeItem) {
        practiceQuestion = codeItem.question;
        if (codeItem.starter_code && !practiceCodeDraft.trim()) practiceCodeDraft = codeItem.starter_code;
      } else if (!/coding|code|algorithm|array|interval|substring|anagram/i.test(practiceQuestion)) {
        practiceQuestion = "";
      }
      return;
    }

    practiceCodeMode = false;
    if (practiceAnswerMode === "code") practiceAnswerMode = "text";
    if (practiceQuestionType === "coding") practiceQuestionType = "all";
    if (selectedQuestionBankKey === "coding") selectedQuestionBankKey = "behavioral";
    practiceSourceFilters = practiceSourceFilters.filter((item) => item !== "coding");
    if (!practiceSourceFilters.length) practiceSourceFilters = ["position", "behavioral"];
    if (!practiceModes.length || practiceModes.every((mode) => mode === "correction" || mode === "scoring")) {
      practiceModes = ["mock_interview", "correction", "scoring"];
    }
    const interviewItem = practicePlanForSession()[0];
    if (interviewItem) {
      practiceQuestion = interviewItem.question;
    } else if (/coding|code|algorithm|array|interval|substring|anagram/i.test(practiceQuestion)) {
      practiceQuestion = "";
    }
  }

  function isCodePracticeSession() {
    return practiceSessionKind === "code";
  }

  function updatePracticeQuestionType(value: string) {
    practiceQuestionType = value;
    if (value === "coding") {
      setPracticeSessionKind("code");
    } else if (isCodePracticeSession()) {
      setPracticeSessionKind("interview");
      practiceQuestionType = value;
    }
  }

  function togglePracticeSource(key: string) {
    const adding = !practiceSourceFilters.includes(key);
    practiceSourceFilters = adding
      ? [...practiceSourceFilters, key]
      : practiceSourceFilters.filter((item) => item !== key);
    if (key === "coding" && adding) {
      setPracticeSessionKind("code");
    }
  }

  function practiceModeLabel(mode: PracticeMode) {
    return practiceModeOptions.find((item) => item.key === mode)?.label ?? mode;
  }

  function isAnswerExpansionMode(value: string | null): value is AnswerExpansionMode {
    return value === "conservative" || value === "resume_expand" || value === "all_round";
  }

  function setAnswerExpansionMode(mode: AnswerExpansionMode) {
    answerExpansionMode = mode;
    localStorage.setItem(answerExpansionModeStorageKey, mode);
  }

  function answerExpansionModeInstruction(mode: AnswerExpansionMode) {
    if (mode === "conservative") {
      return "Answer mode instruction: conservative. Use confirmed Profile evidence as the base. Only make modest role-informed extensions from the resume/JD and the nature of the user's past roles; avoid detailed hypothetical projects.";
    }
    if (mode === "all_round") {
      return "Answer mode instruction: all-round. Present the user as a flexible candidate across research, analysis, tools, projects, learning, and practice. You may mention project/study/practice exposure, but do not claim real employers, production work, metrics, or direct hands-on work unless Profile evidence confirms it.";
    }
    return "Answer mode instruction: resume-expand. Start from resume/Profile evidence, then extend into likely role work, skills, workflows, stakeholder needs, risks, and examples of how the user would operate in the role.";
  }

  async function generateAnswer(userMessage: string, options: { reworking?: boolean; speculative?: boolean; coding?: boolean } = {}) {
    const runId = ++answerRunId;
    answerAbortController?.abort();
    const controller = new AbortController();
    answerAbortController = controller;
    const nextIsCoding = Boolean(options.coding === true || (options.coding !== false && looksLikeCodingPrompt(userMessage)) || (overlayCodeSession && looksLikeCodingFollowup(userMessage)));
    const nextMessages: ChatMessage[] = [...messages, { role: "user", content: userMessage }];
    const requestHistory = compactAnswerHistory(messages, { coding: nextIsCoding, speculative: options.speculative });
    overlayCodeSession = nextIsCoding;
    if (nextIsCoding) retainedCodePrompt = codingPromptDraft || retainedCodePrompt || userMessage;
    if (!options.speculative) messages = nextMessages;
    streamedAnswer = "";
    streamedQuestion = userMessage;
    answering = true;
    busy = true;
    status = options.speculative ? "Drafting live answer..." : options.reworking ? "Reworking answer..." : "Generating answer...";
    if (nextIsCoding) {
      publishCodeWorkspaceSnapshot("Code prompt captured");
      if (shouldAutoOpenCodeWorkspace()) requestCodeWorkspaceOpen();
    }
    void publishMobileCompanionState(true);
    try {
      const body = await streamChatAnswer({
        message: userMessage,
        jd_id: selectedJd?.jd_id,
        question_type: nextIsCoding ? "coding" : "unknown",
        history: requestHistory,
        live_context: buildLiveAnswerContext({ ...options, coding: nextIsCoding }, userMessage),
        answer_mode: answerExpansionMode,
        answer_language: answerLanguageFor(userMessage),
        save_session: !options.speculative,
      }, controller.signal);
      if (runId === answerRunId) {
        if (!options.speculative) messages = [...messages, { role: "assistant", content: body.message }];
        rememberCodeAnswer(userMessage, body.message);
        if (nextIsCoding) publishCodeWorkspaceSnapshot("Code answer ready");
        pendingAutoQuestion = "";
        status = options.speculative ? "Live draft ready" : "Answer ready";
      }
    } catch (error) {
      if (controller.signal.aborted) {
        status = "Question updated; regenerating...";
      } else if (runId === answerRunId) {
        status = readableError("Could not answer", error);
      }
    } finally {
      if (queuedAutoQuestion) {
        const nextQuestion = queuedAutoQuestion;
        const nextSpeculative = queuedAutoSpeculative;
        queuedAutoQuestion = "";
        queuedAutoSpeculative = false;
        answering = false;
        busy = false;
        await generateAnswer(nextQuestion, { reworking: true, speculative: nextSpeculative, coding: overlayCodeSession || looksLikeSpokenCodingPrompt(nextQuestion) });
        return;
      }
      if (runId === answerRunId) {
        answering = false;
        busy = false;
        answerAbortController = null;
      }
    }
  }

  function cancelActiveAnswer(nextStatus: string) {
    clearAutoAnswerTimer();
    queuedAutoQuestion = "";
    queuedAutoSpeculative = false;
    pendingAutoQuestion = "";
    if (answering || busy) {
      answerRunId += 1;
      answerAbortController?.abort();
    }
    answering = false;
    busy = false;
    answerAbortController = null;
    status = nextStatus;
  }

  function scheduleAutoAnswer(events: TranscriptEvent[], triggerEvent?: TranscriptEvent) {
    const turn = buildInterviewerTurn(events, Boolean(triggerEvent && !triggerEvent.is_final));
    if (!turn || turn.id === answeredAutoQuestionId) return;
    if (!turn.is_final && !isUsefulPartialQuestion(turn.text)) return;
    if (isLikelyTranscriptNoise(turn.text)) return;
    if (looksLikeSpokenCodingPrompt(turn.text)) {
      prepareCodingPrompt(turn.text, turn.is_final ? "Coding prompt detected from audio" : "Live coding prompt detected");
    }
    pendingAutoQuestion = turn.text;
    queueQuestionTranslation(turn.text);
    const interruptedCandidate = captureStatusFor("mic_input").phase === "speech" || captureStatusFor("mic_input").phase === "transcribing";
    if (answering) {
      answeredAutoQuestionId = turn.id;
      queuedAutoQuestion = turn.text;
      queuedAutoSpeculative = !turn.is_final;
      answerRunId += 1;
      answerAbortController?.abort();
      status = turn.is_final ? "Question stopped; locking final answer..." : "Question still changing; updating live draft...";
      return;
    }
    clearAutoAnswerTimer();
    autoAnswerTimer = window.setTimeout(() => {
      autoAnswerTimer = undefined;
      if (busy || answering || turn.id === answeredAutoQuestionId) {
        scheduleAutoAnswer(transcriptEvents);
        return;
      }
      answeredAutoQuestionId = turn.id;
      void generateAnswer(turn.text, {
        reworking: interruptedCandidate || !turn.is_final,
        speculative: !turn.is_final,
        coding: overlayCodeSession || looksLikeSpokenCodingPrompt(turn.text),
      });
    }, turn.is_final ? autoAnswerDelayMs : liveDraftDelayMs);
  }

  function buildInterviewerTurn(events: TranscriptEvent[], includePartial = false) {
    const systemEvents = events.filter(
      (event) => event.source === "system_output" && (event.is_final || includePartial) && !isStandaloneTranscriptNoise(event.text),
    );
    const latest = systemEvents.at(-1);
    if (!latest) return null;

    const group: TranscriptEvent[] = [latest];
    for (let index = systemEvents.length - 2; index >= 0; index -= 1) {
      const current = systemEvents[index];
      const next = group[0];
      if (!current || !next) break;
      if (next.timestamp < current.timestamp) break;
      if (Math.abs(next.timestamp - current.timestamp) > questionMergeGapSeconds) break;
      if (group.length >= 6) break;
      group.unshift(current);
    }

    const text = mergeTranscriptText(group.map((event) => event.text));
    return text ? { id: `${answerTriggerKey(latest)}:${textFingerprint(text)}`, text, is_final: latest.is_final } : null;
  }

  function mergeTranscriptText(parts: string[]) {
    return parts.reduce((merged, part) => mergeTranscriptPart(merged, part), "").replace(/\s+/g, " ").trim();
  }

  function mergeTranscriptPart(existing: string, incoming: string) {
    const next = incoming.replace(/\s+/g, " ").trim();
    if (!next) return existing;
    if (!existing) return next;
    const existingNorm = normalizeTranscriptText(existing);
    const nextNorm = normalizeTranscriptText(next);
    if (!nextNorm || existingNorm.includes(nextNorm)) return existing;
    if (nextNorm.includes(existingNorm)) return next;

    const existingWords = existing.split(/\s+/);
    const nextWords = next.split(/\s+/);
    const maxOverlap = Math.min(existingWords.length, nextWords.length, 14);
    for (let size = maxOverlap; size >= 2; size -= 1) {
      const left = normalizeTranscriptText(existingWords.slice(-size).join(" "));
      const right = normalizeTranscriptText(nextWords.slice(0, size).join(" "));
      if (left && left === right) return [...existingWords, ...nextWords.slice(size)].join(" ");
    }
    return `${existing} ${next}`;
  }

  function normalizeTranscriptText(text: string) {
    return text.toLowerCase().replace(/[^\p{L}\p{N}\u3400-\u9fff]+/gu, "");
  }

  function normalizeSpokenLine(text: string) {
    return text.replace(/\s+/g, " ").trim();
  }

  function answerTriggerKey(event: TranscriptEvent) {
    return `${event.id}:${event.is_final ? "final" : "partial"}:${textFingerprint(event.text)}`;
  }

  function textFingerprint(text: string) {
    return `${text.length}:${text.slice(0, 24)}:${text.slice(-24)}`;
  }

  function isUsefulPartialQuestion(text: string) {
    const clean = text.trim();
    if (!clean) return false;
    if (/[\u3400-\u9fff]/.test(clean)) return clean.replace(/\s/g, "").length >= 8;
    return clean.split(/\s+/).filter(Boolean).length >= 4 || clean.length >= 24;
  }

  function isStandaloneTranscriptNoise(text: string) {
    const clean = text.trim().replace(/\s+/g, " ");
    return /^thanks for watching[.!]?$/i.test(clean) || /^thank you for watching[.!]?$/i.test(clean);
  }

  function isLikelyTranscriptNoise(text: string) {
    const clean = text.trim().replace(/\s+/g, " ");
    if (!clean) return true;
    if (isStandaloneTranscriptNoise(clean)) return true;
    return /^answer based on the information available/i.test(clean);
  }

  function clearAutoAnswerTimer() {
    if (autoAnswerTimer !== undefined) {
      window.clearTimeout(autoAnswerTimer);
      autoAnswerTimer = undefined;
    }
  }

  function clearCodeWorkspacePublishTimer() {
    if (codeWorkspacePublishTimer !== undefined) {
      window.clearTimeout(codeWorkspacePublishTimer);
      codeWorkspacePublishTimer = undefined;
    }
  }

  function readCodeWorkspaceSnapshot(raw = localStorage.getItem(codeWorkspaceStorageKey)) {
    if (!raw) return null;
    try {
      const parsed = JSON.parse(raw) as Partial<CodeWorkspaceSnapshot>;
      if (!parsed || typeof parsed !== "object") return null;
      const prompt = typeof parsed.prompt === "string" ? parsed.prompt : "";
      return {
        prompt,
        answer: typeof parsed.answer === "string" ? parsed.answer : "",
        codeBlocks: selectPrimaryCodeBlocks(Array.isArray(parsed.codeBlocks) ? parsed.codeBlocks.filter((item): item is string => typeof item === "string") : [], prompt),
        explanation: typeof parsed.explanation === "string" ? parsed.explanation : "",
        status: typeof parsed.status === "string" ? parsed.status : "Code workspace ready",
        updatedAt: typeof parsed.updatedAt === "string" ? parsed.updatedAt : new Date().toISOString(),
      };
    } catch {
      return null;
    }
  }

  function applyCodeWorkspaceSnapshot(snapshot: CodeWorkspaceSnapshot | null) {
    if (!snapshot) return;
    const previousPrompt = codeWorkspaceSnapshot?.prompt ?? "";
    codeWorkspaceSnapshot = snapshot;
    if (!codeWorkspacePromptDraft.trim() || codeWorkspacePromptDraft === previousPrompt) {
      codeWorkspacePromptDraft = snapshot.prompt;
    }
  }

  function currentCodeWorkspaceSnapshot(statusText = answering ? "Streaming code answer" : "Code workspace ready"): CodeWorkspaceSnapshot | null {
    const answer = visibleAnswerText;
    const prompt = (codingPromptDraft || retainedCodePrompt || streamedQuestion || codeWorkspacePromptDraft || codeWorkspaceSnapshot?.prompt || "").trim();
    const codeBlocks = selectPrimaryCodeBlocks(visibleCodeBlocks.length ? visibleCodeBlocks : retainedCodeBlocks, prompt);
    const explanation = answerBlocks(answer)
      .filter((block) => block.type === "text")
      .map((block) => block.value)
      .join("\n\n")
      .trim();
    if (!prompt && !answer && !codeBlocks.length) return null;
    return {
      prompt,
      answer,
      codeBlocks,
      explanation,
      status: statusText,
      updatedAt: new Date().toISOString(),
    };
  }

  function publishCodeWorkspaceSnapshot(statusText?: string) {
    const snapshot = currentCodeWorkspaceSnapshot(statusText);
    if (!snapshot) return;
    saveCodeWorkspaceSnapshot(snapshot);
  }

  function publishCodePromptSnapshot(prompt: string, statusText = "Code prompt captured") {
    const clean = prompt.trim();
    if (!clean) return;
    saveCodeWorkspaceSnapshot({
      prompt: clean,
      answer: "",
      codeBlocks: [],
      explanation: "",
      status: statusText,
      updatedAt: new Date().toISOString(),
    });
  }

  function prepareCodingPrompt(prompt: string, statusText = "Code prompt captured") {
    const clean = prompt.trim();
    if (!clean) return "";
    codingPromptDraft = clean;
    codeWorkspacePromptDraft = clean;
    overlayCodeSession = true;
    retainedCodePrompt = clean;
    const nextProblemKey = extractCodingProblemKey(clean);
    if (nextProblemKey) codePromptProblemKey = nextProblemKey;
    publishCodePromptSnapshot(clean, statusText);
    if (shouldAutoOpenCodeWorkspace()) requestCodeWorkspaceOpen();
    return clean;
  }

  function saveCodeWorkspaceSnapshot(snapshot: CodeWorkspaceSnapshot) {
    const normalizedSnapshot = {
      ...snapshot,
      codeBlocks: selectPrimaryCodeBlocks(snapshot.codeBlocks, snapshot.prompt),
    };
    codeWorkspaceSnapshot = normalizedSnapshot;
    if (!codeWorkspacePromptDraft.trim()) codeWorkspacePromptDraft = snapshot.prompt;
    try {
      localStorage.setItem(codeWorkspaceStorageKey, JSON.stringify(normalizedSnapshot));
    } catch {
      // Local storage is a convenience for the second window; streaming still works without it.
    }
    try {
      codeWorkspaceChannel?.postMessage(normalizedSnapshot);
    } catch {
      // Some browser previews disable BroadcastChannel.
    }
  }

  function queueCodeWorkspacePublish(statusText?: string) {
    if (!overlayCodeSession && !workspaceCodeBlocks.length) return;
    if (codeWorkspacePublishTimer !== undefined) return;
    codeWorkspacePublishTimer = window.setTimeout(() => {
      codeWorkspacePublishTimer = undefined;
      publishCodeWorkspaceSnapshot(statusText);
    }, 120);
  }

  function compactAnswerHistory(history: ChatMessage[], options: { coding?: boolean; speculative?: boolean } = {}) {
    const tail = history.slice(options.speculative ? -4 : -6);
    return tail
      .map((message, index) => {
        const isRecent = index >= tail.length - 2;
        const limit = message.role === "assistant" ? (isRecent ? 760 : 420) : (isRecent ? 900 : 480);
        return {
          ...message,
          content: compactTextForPrompt(message.content, limit, Boolean(options.coding)),
        };
      })
      .filter((message) => message.content.trim());
  }

  function compactTextForPrompt(value: string, limit = 600, preserveCodingContext = false) {
    let text = value.replace(/```([\s\S]*?)```/g, (block) => {
      if (preserveCodingContext && block.length <= 1400) return block;
      const firstLine = block.split("\n").find((line) => line.replace(/```/g, "").trim()) ?? "code";
      const lineCount = Math.max(1, block.split("\n").length - 2);
      return ` [code block: ${shortText(firstLine.replace(/```/g, "").trim() || "code", 48)}, ${lineCount} lines retained in code pane] `;
    });
    text = text.replace(/\s+/g, " ").trim();
    if (text.length <= limit) return text;
    const head = Math.max(80, Math.floor(limit * 0.62));
    const tail = Math.max(60, limit - head - 7);
    return `${text.slice(0, head).trim()} ... ${text.slice(-tail).trim()}`;
  }

  function compressedInterviewMemory(question = "") {
    const rows: string[] = [];
    const seen = new Set<string>();
    for (const event of [...transcriptEvents].reverse()) {
      if (!event.text.trim()) continue;
      const label = event.source === "mic_input" ? "Candidate" : "Interviewer";
      const normalized = normalizeTranscriptText(`${label}:${event.text}`);
      if (!normalized || seen.has(normalized)) continue;
      seen.add(normalized);
      rows.unshift(`${label}: ${compactTextForPrompt(event.text, 180)}`);
      if (rows.length >= 5) break;
    }
    for (const message of messages.slice(-4)) {
      const label = message.role === "assistant" ? "Assistant draft" : "Manual prompt";
      const normalized = normalizeTranscriptText(`${label}:${message.content}`);
      if (!normalized || seen.has(normalized)) continue;
      seen.add(normalized);
      rows.push(`${label}: ${compactTextForPrompt(message.content, 180)}`);
      if (rows.length >= 7) break;
    }
    const cleanQuestion = compactTextForPrompt(question, 220);
    if (cleanQuestion && !seen.has(normalizeTranscriptText(`Current:${cleanQuestion}`))) rows.push(`Current turn: ${cleanQuestion}`);
    return rows.slice(-7).join("\n");
  }

  function buildLiveAnswerContext(options: { reworking?: boolean; speculative?: boolean; coding?: boolean }, question = "") {
    const lines = [
      options.speculative
        ? "This is a partial interviewer transcript while the interviewer may still be speaking. Stream a provisional, concise draft from what is known. The UI may regenerate while speech continues; do not treat this as final."
        : options.reworking
        ? "The interviewer continued or interrupted while the candidate was answering. Regenerate from the latest interviewer turn. Once the final turn is complete, stop changing the answer unless a new question arrives."
        : "Answer as a candidate in an interview.",
      "If this is casual chat or a joke, respond naturally and briefly; do not force a formal STAR answer.",
      "If the interviewer interrupted, give a calm acknowledgement such as 'Yeah, good point...' or 'Let me adjust that...' before the answer.",
      "Answer in the same language as the interviewer turn; if the turn is mixed, follow the dominant language and preserve technical terms.",
      "Evidence boundary: concrete employers, projects, job responsibilities, dates, metrics, production usage, and hands-on tool usage must come from confirmed Profile evidence. Do not turn a skill keyword into a work experience claim.",
      "Allowed stretch: you may describe understanding, familiarity, learning, or how you would approach a skill. Do not say you used a tool in a job/project unless the evidence says so.",
    ];
    if (!options.coding) {
      lines.push(`Answer expansion mode: ${answerExpansionMode}`, answerExpansionModeInstruction(answerExpansionMode));
    }
    const memory = compressedInterviewMemory(question);
    if (memory) {
      lines.push(
        "Compressed interview memory for continuity. Treat it as supporting context only; prioritize the current interviewer turn:",
        memory,
      );
    }
    const translated = translatedQuestionForAnswer(question);
    if (translated?.translated_text && normalizeSpokenLine(translated.translated_text) !== normalizeSpokenLine(question)) {
      lines.push(
        `Already generated interviewer transcript translation (${translated.source_language} to ${translated.target_language}): ${translated.translated_text}`,
        "Use the translation as a semantic aid for the captured interviewer turn. Do not wait for a new translation request.",
      );
    }
    if (options.coding || overlayCodeSession) {
      lines.push(
        "Coding mode: keep the code solution separate from the spoken explanation. Match the visible platform or starter signature exactly. For LeetCode-style drivers, return a complete paste-ready class Solution block with the exact method signature; for other platforms, follow their required function, stdin/stdout, or class format. If the interviewer asks a conceptual follow-up, keep the existing code stable and answer the explanation only.",
        "The Code section must contain exactly one fenced code block: the final solution only. Do not include alternate implementations, scratch snippets, tests, or a second code fence.",
        "Format code with normal multi-line indentation. Never compress a function, loop, or class into one line, even if the solution is short.",
      );
      if (retainedCodeBlocks.length) lines.push(`Existing code solution to preserve unless change is requested:\n${retainedCodeBlocks.join("\n\n")}`);
    }
    return lines.join("\n");
  }

  function answerLanguageFor(text: string): "English" | "Chinese" {
    const chinese = (text.match(/[\u3400-\u9fff]/g) ?? []).length;
    const english = (text.match(/[a-z]/gi) ?? []).length;
    return chinese > 0 && chinese >= english / 3 ? "Chinese" : "English";
  }

  function codingAnswerPrompt(problem: string) {
    const platformInstruction = codingOutputFormatInstruction(problem);
    const signatureInstruction = requiredCodingSignatureInstruction(problem);
    return [
      "Coding interview problem detected from the screen/clipboard/manual prompt.",
      sanitizeCodingPromptForAnswer(problem),
      "",
      "The captured text may include UI/sidebar/OCR artifacts. Use only the actual problem statement: title, description, examples, and constraints. Ignore navigation, tabs, prior generated answers, and solution-page text.",
      "If old and new coding problem text both appear, solve the current/latest visible problem title, platform URL, or required signature, not the stale previous problem.",
      "If the problem statement is incomplete or contradictory, say exactly what is missing instead of guessing.",
      platformInstruction,
      signatureInstruction,
      "Return a polished interview-style answer with this exact shape:",
      "1. Thinking: 2-3 natural sentences in first person, like a candidate explaining how they recognize the pattern and why they choose the approach. Do not dump hidden chain-of-thought; give the high-level reasoning.",
      "2. Plan: 3 short bullets: data structure, key invariant, and edge cases.",
      "3. Code: exactly one clean fenced code block, preferably Python unless the prompt asks otherwise. Include only the final solution, not alternatives, tests, or scratch code.",
      "Format the code with normal multi-line indentation. Do not put a full function, loop, or class on one line.",
      "4. Complexity: one line for time and space.",
      "5. Talk track: 2 short sentences the candidate can say out loud while coding.",
      "Make the explanation sound human: 'I would...', 'The reason is...', 'The thing I want to avoid is...'. Avoid generic filler and avoid over-explaining obvious syntax.",
      "If fixing an execution error, still return the full paste-ready solution, not a partial diff.",
    ].filter(Boolean).join("\n");
  }

  function codingFixPrompt(feedback: string) {
    const problem = sanitizeCodingPromptForAnswer(retainedCodePrompt || codingPromptDraft || codeWorkspacePromptDraft || workspacePromptText);
    const previousCode = retainedCodeBlocks.at(-1) || "";
    const combined = `${problem}\n${feedback}\n${previousCode}`;
    return [
      "Coding execution feedback for the current answer.",
      problem ? `Original/current problem statement:\n${problem}` : "",
      previousCode ? `Previous submitted code:\n\`\`\`python\n${previousCode}\n\`\`\`` : "",
      `Execution feedback:\n${sanitizeCodingPromptForAnswer(feedback)}`,
      "",
      "Fix the submitted solution.",
      codingOutputFormatInstruction(combined),
      requiredCodingSignatureInstruction(combined),
      "Return exactly one fenced code block containing the full corrected solution. Do not include alternate implementations, tests, or scratch snippets.",
      "Format the corrected code with normal multi-line indentation. Do not compress the solution into one line.",
      "Do not return only a diff, and do not keep code from an older problem if the feedback shows a different title, method name, or required signature.",
      "Keep the explanation brief, then provide the full corrected code.",
    ].filter(Boolean).join("\n");
  }

  function looksLikeLeetCodeStyle(text: string) {
    return /\bleetcode\.(?:com|cn)\/problems\b|\bLeetCode\b|\bclass\s+Solution\b|\bSolution\(\)\.[A-Za-z_][A-Za-z0-9_]*\s*\(|\b_driver\b|\bdef\s+[A-Za-z_][A-Za-z0-9_]*\s*\(\s*self\s*,/i.test(text);
  }

  function codingOutputFormatInstruction(text: string) {
    const clean = sanitizeCodingPromptForAnswer(text);
    if (looksLikeLeetCodeStyle(clean)) {
      return "Output a complete paste-ready `class Solution` code block with the exact required method name and parameters, including `self`. Never output only a top-level function for this driver style.";
    }
    if (/\b(?:stdin|stdout|input format|output format|read from standard input|print)\b/i.test(clean)) {
      return "Output a complete paste-ready program that follows the required stdin/stdout input and output format exactly.";
    }
    if (/\b(?:hackerrank\.com|Complete the function|Function Description)\b/i.test(clean)) {
      return "Output the exact function body/signature the platform asks for. Do not wrap it in an unrelated class unless the starter code requires one.";
    }
    return "Output a complete paste-ready solution that matches the visible starter signature or platform requirement. If no signature is visible, use a concise Python function with clear parameters.";
  }

  function requiredCodingSignatureInstruction(text: string) {
    const signature = extractRequiredCodingSignature(text);
    if (!signature) return "";
    const wrapper = signature.wrapper === "class Solution" ? " inside `class Solution`" : "";
    return [
      `Required starter signature detected: \`${signature.signature}\`${wrapper}.`,
      "Use exactly this function/method name and parameter list.",
      "Do not rename the function, add/remove/reorder parameters, change `self`, or substitute nicer variable names.",
      "If type hints or return annotations are present in the starter signature, keep them unless the platform language requires otherwise.",
    ].join(" ");
  }

  function looksLikeCodingPrompt(text: string) {
    if (looksLikeCode(text)) return true;
    if (looksLikeCodingExecutionFeedback(text)) return true;
    const englishSignals = [
      /\bgiven\b/i,
      /\breturn\b/i,
      /\binput\b/i,
      /\boutput\b/i,
      /\bconstraints?\b/i,
      /\bproblem statement\b/i,
      /\bfunction description\b/i,
      /\bcomplete the function\b/i,
      /\bexample\s*\d*\b/i,
      /\bsample\b/i,
      /\barray\b/i,
      /\bstring\b/i,
      /\blinked\s*list\b/i,
      /\bmatrix\b/i,
      /\btree\b/i,
      /\bgraph\b/i,
      /\btime complexity\b/i,
      /\bspace complexity\b/i,
      /\b(?:leetcode|lintcode|hackerrank|codesignal|codility|codeforces|atcoder|online judge)\b/i,
    ].filter((pattern) => pattern.test(text)).length;
    const chineseSignals = [
      /给定/,
      /返回/,
      /输入/,
      /输出/,
      /示例/,
      /约束/,
      /数组/,
      /字符串/,
      /链表/,
      /二叉树/,
      /复杂度/,
      /算法/,
    ].filter((pattern) => pattern.test(text)).length;
    return englishSignals >= 2 || chineseSignals >= 2;
  }

  function looksLikeSpokenCodingPrompt(text: string) {
    const clean = text.replace(/\s+/g, " ").trim();
    if (!clean) return false;
    if (looksLikeCodingExecutionFeedback(clean)) return true;
    if (looksLikeNonCodingSpeech(clean)) return false;
    const platformSignal = /\b(?:leetcode|lintcode|hackerrank|codesignal|codility|codeforces|atcoder|online judge|coding problem|algorithm problem)\b/i.test(clean);
    const explicitCodeRequest = /\b(?:write|implement|complete|solve|code|program|debug|optimi[sz]e)\s+(?:a\s+|the\s+)?(?:function|method|class|program|algorithm|solution|code)\b/i.test(clean)
      || /\b(?:write|implement|complete)\s+(?:a\s+)?function\s+(?:called|named|that)\b/i.test(clean)
      || /(写|实现|完成|解|求).{0,12}(函数|代码|算法|程序|方法)/.test(clean);
    const signatureSignal = /\b(?:class\s+Solution|def\s+[A-Za-z_][A-Za-z0-9_]*\s*\(|function\s+[A-Za-z_][A-Za-z0-9_]*\s*\(|Function Description|Complete the function|Input Format|Output Format)\b/i.test(clean);
    const ioExampleSignal = /\b(example\s*\d*|sample|input|output|constraints?)\b/i.test(clean) && /\b(return|given|array|string|integer|matrix|tree|graph|linked list|nums|target)\b/i.test(clean);
    const englishSignals = [
      /\bgiven\b/i,
      /\breturn\b/i,
      /\binput\b/i,
      /\boutput\b/i,
      /\bconstraints?\b/i,
      /\bexample\s*\d*\b/i,
      /\barray\b/i,
      /\bstring\b/i,
      /\binteger\b/i,
      /\bmatrix\b/i,
      /\blinked\s*list\b/i,
      /\btree\b/i,
      /\bgraph\b/i,
      /\btime complexity\b/i,
      /\bspace complexity\b/i,
    ].filter((pattern) => pattern.test(clean)).length;
    const chineseSignals = [
      /给定/,
      /返回/,
      /输入/,
      /输出/,
      /示例/,
      /约束/,
      /数组/,
      /字符串/,
      /整数/,
      /矩阵/,
      /链表/,
      /二叉树/,
      /复杂度/,
      /算法/,
    ].filter((pattern) => pattern.test(clean)).length;
    return (
      (platformSignal && (explicitCodeRequest || signatureSignal || ioExampleSignal || englishSignals >= 3 || chineseSignals >= 3))
      || signatureSignal
      || (explicitCodeRequest && (ioExampleSignal || englishSignals >= 3 || chineseSignals >= 3))
      || englishSignals >= 5
      || chineseSignals >= 5
    );
  }

  function looksLikeNonCodingSpeech(text: string) {
    return /\b(?:business function|job function|team function|cross[- ]functional|input from stakeholders|user input|customer input|output of your work|return to work|return offer|given your experience|give an example|string together|no strings attached)\b/i.test(text)
      || /结合.*经历|根据.*简历|岗位.*职责|业务.*输入|团队.*职能/.test(text);
  }

  function isLikelyIncompleteCodingPrompt(text: string) {
    const clean = text.replace(/\s+/g, " ").trim();
    if (!clean) return true;
    const hasTaskVerb = /\b(return|find|calculate|determine|write|implement|solve|output|print|maximi[sz]e|minimi[sz]e)\b/i.test(clean)
      || /(返回|输出|实现|编写|求|找到|计算|判断|解决)/.test(clean);
    const hasProblemBody = /\b(given|array|string|integer|matrix|tree|graph|linked list|nums|target|input|output|example|constraints?)\b/i.test(clean)
      || /(给定|数组|字符串|整数|矩阵|二叉树|链表|输入|输出|示例|约束)/.test(clean);
    const hasExampleOrConstraints = /\b(example\s*\d*|constraints?|input|output)\b/i.test(clean) || /(示例|约束|输入|输出)/.test(clean);
    const hasExplicitSignature = /\b(?:def|function|class\s+Solution|public\s+\w+|Complete the function|Function Description|stdin|stdout)\b/i.test(clean);
    if (clean.length < 120 && !hasExplicitSignature) return true;
    if (!hasTaskVerb || !hasProblemBody) return true;
    if (!hasExampleOrConstraints && !hasExplicitSignature && clean.length < 650) return true;
    return clean.length < 260 && !hasExplicitSignature;
  }

  function looksLikeInterviewPrompt(text: string) {
    const clean = text.trim();
    if (!clean) return false;
    if (looksLikeCodingPrompt(clean)) return true;
    if (/[?？]/.test(clean)) return true;
    const englishPatterns = [
      /\b(tell me|describe|explain|walk me|how would|what would|why would|can you|could you)\b/i,
      /\b(behavioral|interview|manager|stakeholder|conflict|deadline|priority|project|experience)\b/i,
      /\b(design|implement|debug|optimi[sz]e|solve|write)\b/i,
    ];
    const chinesePatterns = [/请/, /如何/, /为什么/, /介绍/, /解释/, /项目/, /经历/, /面试/, /冲突/, /优化/, /实现/];
    return englishPatterns.some((pattern) => pattern.test(clean)) || chinesePatterns.some((pattern) => pattern.test(clean));
  }

  function looksLikeScreenNoise(text: string) {
    const clean = text.trim();
    if (!clean) return true;
    if (looksLikeCodingPrompt(clean)) return false;
    const lower = clean.toLowerCase();
    const noiseSignals = [
      /(^|\s)(pnpm|npm|cargo|tauri|vite|powershell|cmd\.exe|node\.exe)(\s|$)/i,
      /\b(exit status|elifecycle|err_pnpm|command failed|not recognized|不是内部或外部命令|输入行太长)\b/i,
      /\b(path|node_modules|package\.json|cargo\.toml|stack trace|traceback|localhost:\d+)\b/i,
      /[a-z]:\\[^\s]+/i,
      /\b(error|warning|exception)\b/i,
    ].filter((pattern) => pattern.test(clean)).length;
    const codeQuestionSignals = /\b(given|return|input|output|constraints?|example|array|string|problem statement|function description|leetcode|hackerrank|codesignal|codility|codeforces|atcoder)\b/i.test(lower);
    return noiseSignals >= 2 && !codeQuestionSignals;
  }

  function shouldAnswerScreenText(text: string) {
    if (!text.trim()) return false;
    if (looksLikeScreenNoise(text)) return false;
    return looksLikeInterviewPrompt(text);
  }

  function looksLikeCodingExecutionFeedback(text: string) {
    const clean = text.trim();
    if (!clean) return false;
    const judgeMarker = /\b(wrong answer|accepted|time limit exceeded|memory limit exceeded|test result|last executed input|sample test|hidden test|testcase|test case|expected output|your output|stdout|stderr|submission result|compile error|compilation error|runtime error)\b/i.test(clean);
    const driverMarker = /\b(_driver|solution\(\)\.[A-Za-z_][A-Za-z0-9_]*\s*\(|ret\s*=\s*Solution\(\)\.[A-Za-z_][A-Za-z0-9_]*\s*\()/i.test(clean);
    const exceptionWithCodingContext =
      /\b(attributeerror|typeerror|nameerror|indexerror|runtimeerror)\b/i.test(clean)
      && /\b(class\s+Solution|def\s+[A-Za-z_][A-Za-z0-9_]*\s*\(|function\s+[A-Za-z_][A-Za-z0-9_]*\s*\(|input|output|testcase|expected|leetcode|hackerrank|codesignal|codility|codeforces|atcoder)\b/i.test(clean);
    return judgeMarker || driverMarker || exceptionWithCodingContext;
  }

  async function readVisibleScreenText() {
    try {
      const capture = await invoke<ScreenTextCapture>("capture_screen_text");
      return {
        text: (capture.text || "").trim(),
        engine: capture.engine || "none",
        lineCount: capture.line_count || 0,
        error: capture.error || "",
      };
    } catch (error) {
      return {
        text: "",
        engine: "unavailable",
        lineCount: 0,
        error: readableError("Screen OCR is unavailable", error),
      };
    }
  }

  async function confirmCodingPrompt() {
    const prompt = (codingPromptDraft || latestQuestion || streamedQuestion).trim();
    if (!prompt) {
      status = "Paste or capture a coding prompt first.";
      return;
    }
    prepareCodingPrompt(prompt);
    retainedCodeBlocks = [];
    await generateAnswer(codingAnswerPrompt(prompt), { reworking: true, coding: true });
  }

  async function answerClipboardCodingPrompt() {
    try {
      const text = await navigator.clipboard?.readText();
      if (!text?.trim()) {
        status = "Clipboard is empty. Copy the coding prompt first.";
        return;
      }
      resetCodePromptSession("New coding prompt loaded");
      codingPromptDraft = text.trim();
      codeWorkspacePromptDraft = codingPromptDraft;
      await confirmCodingPrompt();
    } catch (error) {
      status = readableError("Could not read clipboard", error);
    }
  }

  async function submitManualPrompt(event?: SubmitEvent) {
    event?.preventDefault();
    const prompt = manualPromptDraft.trim();
    if (!prompt) {
      manualPromptHint = "Type or paste an interviewer question first.";
      return;
    }
    await runOverlayPrompt(prompt, { source: "manual" });
  }

  async function analyzeScreenPrompt() {
    manualPromptHint = "Reading visible screen text...";
    let prompt = manualPromptDraft.trim();
    let screenText = "";
    let screenError = "";
    let clipboardText = "";
    if (!prompt) {
      screenCapturing = true;
      const capture = await readVisibleScreenText();
      screenCapturing = false;
      screenText = capture.text;
      screenError = capture.error;
      if (screenText && shouldAnswerScreenText(screenText)) prompt = screenText;
    }
    if (!prompt) {
      try {
        clipboardText = (await navigator.clipboard?.readText())?.trim() ?? "";
      } catch (error) {
        if (!screenText) {
          manualPromptHint = readableError("Could not read fallback clipboard text", error);
          return;
        }
      }
      if (clipboardText && shouldAnswerScreenText(clipboardText)) prompt = clipboardText;
    }
    if (!prompt) {
      const fallback = (latestQuestion || streamedQuestion || liveTranscriptText).trim();
      if (fallback && looksLikeInterviewPrompt(fallback)) prompt = fallback;
    }
    if (!prompt) {
      manualPromptHint = screenText && looksLikeScreenNoise(screenText)
        ? "Visible text looks like terminal/log output, not an interview question."
        : screenText
          ? "Visible text is incomplete. Scroll the question into view, then press Screen again."
          : screenError
            ? screenError
            : clipboardText && looksLikeScreenNoise(clipboardText)
              ? "Clipboard looks like terminal/log text. Open the actual question or paste it here."
              : "Open the question on screen or paste it here before analysis.";
      status = "No usable screen question";
      return;
    }
    await runOverlayPrompt(prompt, { source: "screen" });
  }

  async function runOverlayPrompt(prompt: string, options: { source: "manual" | "screen" }) {
    const clean = prompt.trim();
    if (!clean) return;
    manualPromptHint = options.source === "screen" ? "Analyzing captured screen text..." : "Sending typed prompt...";
    if (options.source === "screen" && !shouldAnswerScreenText(clean)) {
      manualPromptHint = looksLikeScreenNoise(clean)
        ? "Captured text looks like a terminal/log, not an interview question."
        : "Captured text is not clearly a question. Paste the prompt or select/copy the question text.";
      status = "Screen capture ignored";
      return;
    }
    const visibleCodingPrompt = options.source === "screen" ? sanitizeScreenCodingPrompt(clean) : "";
    const currentPrompt = sanitizeCodingPromptForAnswer(codeWorkspacePromptDraft || workspacePromptText || codingPromptDraft || retainedCodePrompt);
    const incomingKey = visibleCodingPrompt ? extractCodingProblemKey(visibleCodingPrompt) : "";
    const currentKey = codePromptProblemKey || extractCodingProblemKey(currentPrompt);
    const screenLooksLikeCodingPrompt = Boolean(visibleCodingPrompt && looksLikeCodingPrompt(visibleCodingPrompt));
    const screenShowsNewProblem = Boolean(
      options.source === "screen"
        && screenLooksLikeCodingPrompt
        && isDifferentCodingProblemCapture(currentPrompt, visibleCodingPrompt, currentKey, incomingKey)
    );
    const screenStartsFreshCodingSession = Boolean(options.source === "screen" && screenLooksLikeCodingPrompt && (!overlayCodeSession || !currentPrompt.trim()));
    if (screenShowsNewProblem || screenStartsFreshCodingSession) {
      if (screenStartsFreshCodingSession && !screenShowsNewProblem) {
        resetCodePromptSession("New coding prompt from screen");
      }
      const capture = appendCodePromptSegment(visibleCodingPrompt);
      manualPromptDraft = "";
      const promptForAnswer = capture.prompt || visibleCodingPrompt;
      if (!promptForAnswer) return;
      if (isLikelyIncompleteCodingPrompt(promptForAnswer)) {
        cancelActiveAnswer("Need more of the coding prompt");
        manualPromptHint = `${codeCaptureDetailLabel}. Scroll to examples, input/output, or constraints, then press Screen again.`;
        return;
      }
      manualPromptHint = capture.newProblem ? "New coding problem detected; solving fresh prompt." : `${codeCaptureDetailLabel}. Solving coding prompt.`;
      status = capture.newProblem ? "Solving new coding problem..." : "Solving coding prompt...";
      retainedCodeBlocks = [];
      await generateAnswer(codingAnswerPrompt(promptForAnswer), { reworking: true, coding: true });
      return;
    }
    if (overlayCodeSession && looksLikeCodingExecutionFeedback(clean)) {
      manualPromptDraft = "";
      manualPromptHint = "Fixing code from execution feedback.";
      status = "Fixing submitted code...";
      await generateAnswer(codingFixPrompt(clean), { reworking: true, coding: true });
      return;
    }
    if (looksLikeCodingPrompt(clean)) {
      const capture = options.source === "screen"
        ? appendCodePromptSegment(clean)
        : (() => {
            resetCodePromptSession("New manual coding prompt");
            return { prompt: prepareCodingPrompt(clean), added: true, segmentCount: codeCaptureSegments.length };
          })();
      manualPromptDraft = "";
      const promptForAnswer = capture.prompt || sanitizeCodingPromptForAnswer(clean);
      if (!promptForAnswer) return;
      if (options.source === "screen") {
        codeToolsOpen = false;
        if (!capture.added && workspaceCodeBlocks.length) {
          manualPromptHint = `${codeCaptureDetailLabel}; no new visible prompt text.`;
          status = "Screen text already captured";
          return;
        }
        if (isLikelyIncompleteCodingPrompt(promptForAnswer)) {
          cancelActiveAnswer("Need more of the coding prompt");
          manualPromptHint = `${codeCaptureDetailLabel}. Scroll to examples, input/output, or constraints, then press Screen again.`;
          return;
        }
        manualPromptHint = `${codeCaptureDetailLabel}. Regenerating from merged prompt.`;
        status = capture.segmentCount > 1 ? "Regenerating with merged prompt..." : "Solving coding prompt...";
      } else {
        manualPromptHint = "Coding prompt detected; opening solution UI.";
      }
      retainedCodeBlocks = [];
      await generateAnswer(codingAnswerPrompt(promptForAnswer), { reworking: true, coding: true });
      return;
    }
    manualPromptDraft = "";
    overlayCodeSession = false;
    manualPromptHint = "Streaming answer from typed context.";
    await generateAnswer(clean, { reworking: true, coding: false });
  }

  function clearTranslationTimer() {
    if (translationTimer !== undefined) {
      window.clearTimeout(translationTimer);
      translationTimer = undefined;
    }
  }

  function queueQuestionTranslation(text: string) {
    const clean = text.replace(/\s+/g, " ").trim();
    if (!isUsefulPartialQuestion(clean) || clean === questionTranslationSource) return;
    const target = answerLanguageFor(clean) === "Chinese" ? "English" : "Chinese";
    const cacheKey = translationCacheKey(clean, target);
    questionTranslationSource = clean;
    const cached = translationCache.get(cacheKey);
    if (cached) {
      questionTranslation = cached;
      clearTranslationTimer();
      translationAbortController?.abort();
      return;
    }
    questionTranslation = null;
    clearTranslationTimer();
    translationAbortController?.abort();
    translationTimer = window.setTimeout(() => {
      translationTimer = undefined;
      void translateQuestion(clean, target);
    }, translationDelayMs);
  }

  async function translateQuestion(text: string, targetLanguage: "English" | "Chinese" = answerLanguageFor(text) === "Chinese" ? "English" : "Chinese") {
    const controller = new AbortController();
    translationAbortController = controller;
    try {
      const result = await postJson<TranscriptTranslateResponse>(
        "/transcripts/translate",
        {
          text,
          target_language: targetLanguage,
        },
        controller.signal,
      );
      if (!controller.signal.aborted) rememberTranslation(text, targetLanguage, result);
      if (!controller.signal.aborted && questionTranslationSource === text) questionTranslation = result;
    } catch {
      if (!controller.signal.aborted && questionTranslationSource === text) questionTranslation = null;
    } finally {
      if (translationAbortController === controller) translationAbortController = null;
    }
  }

  function translationCacheKey(text: string, targetLanguage: "English" | "Chinese") {
    return `${targetLanguage}:${normalizeSpokenLine(text).toLowerCase()}`;
  }

  function translatedQuestionForAnswer(text: string) {
    const clean = normalizeSpokenLine(text);
    if (!clean) return null;
    const target = answerLanguageFor(clean) === "Chinese" ? "English" : "Chinese";
    const exact = translationCache.get(translationCacheKey(clean, target));
    if (exact) return exact;
    if (
      questionTranslation &&
      questionTranslation.target_language === target &&
      relatedTranslationSource(clean, questionTranslationSource)
    ) {
      return questionTranslation;
    }
    const prefix = `${target}:`;
    const lower = clean.toLowerCase();
    for (const [key, value] of translationCache) {
      if (!key.startsWith(prefix)) continue;
      const source = key.slice(prefix.length);
      if (relatedTranslationSource(lower, source)) return value;
    }
    return null;
  }

  function relatedTranslationSource(left: string, right: string) {
    const a = normalizeSpokenLine(left).toLowerCase();
    const b = normalizeSpokenLine(right).toLowerCase();
    if (!a || !b) return false;
    if (a === b) return true;
    if (Math.min(a.length, b.length) < 24) return false;
    return a.includes(b) || b.includes(a);
  }

  function rememberTranslation(text: string, targetLanguage: "English" | "Chinese", result: TranscriptTranslateResponse) {
    translationCache.set(translationCacheKey(text, targetLanguage), result);
    if (translationCache.size > translationCacheLimit) {
      const oldest = translationCache.keys().next().value;
      if (oldest) translationCache.delete(oldest);
    }
  }

  async function startCapture(source: AudioSource) {
    busy = true;
    status = `Starting ${sourceLabel(source)}...`;
    try {
      const next = await postJson<AudioCaptureStatus>("/audio/capture/start", { source });
      upsertCaptureStatus(next);
      status = `Listening to ${sourceLabel(source)}`;
    } catch (error) {
      status = readableError(`Could not start ${sourceLabel(source)}`, error);
    } finally {
      busy = false;
    }
  }

  async function stopCapture(source: AudioSource) {
    busy = true;
    status = `Stopping ${sourceLabel(source)}...`;
    try {
      const next = await postJson<AudioCaptureStatus>("/audio/capture/stop", { source });
      upsertCaptureStatus(next);
      await loadSession();
      status = `${sourceLabel(source)} stopped`;
    } catch (error) {
      status = readableError(`Could not stop ${sourceLabel(source)}`, error);
    } finally {
      busy = false;
    }
  }

  async function testCapture(source: AudioSource) {
    busy = true;
    status = `Testing ${sourceLabel(source)}...`;
    try {
      const result = await postJson<AudioProbeResponse>("/audio/capture/probe", { source });
      probeResults = { ...probeResults, [source]: result };
      status = result.error
        ? `${sourceLabel(source)} test failed`
        : result.has_signal
          ? `${sourceLabel(source)} signal detected`
          : `${sourceLabel(source)} is quiet`;
    } catch (error) {
      status = readableError(`Could not test ${sourceLabel(source)}`, error);
    } finally {
      busy = false;
    }
  }

  function upsertCaptureStatus(next: AudioCaptureStatus) {
    const rest = captureStatuses.filter((item) => item.source !== next.source);
    captureStatuses = [...rest, next];
  }

  function captureStatusFor(source: AudioSource): AudioCaptureStatus {
    return (
      captureStatuses.find((item) => item.source === source) ?? {
        source,
        active: false,
        model_size: "small",
        phase: "idle",
        events_emitted: 0,
        last_text: "",
        last_error: "",
        last_latency_ms: 0,
      }
    );
  }

  function capturePhaseLabel(item: AudioCaptureStatus) {
    const latency = item.last_latency_ms ? ` · ${item.last_latency_ms >= 1000 ? `${(item.last_latency_ms / 1000).toFixed(1)}s` : `${item.last_latency_ms}ms`}` : "";
    const count = item.events_emitted ? ` · ${item.events_emitted}` : "";
    if (!item.active) return `Off${latency}${count}`;
    if (item.phase === "speech") return `Hearing${latency}${count}`;
    if (item.phase === "transcribing") return `Transcribing${latency}${count}`;
    return `Listening${latency}${count}`;
  }

  function capturePhaseShort(item: AudioCaptureStatus) {
    if (item.phase === "speech") return "hearing";
    if (item.phase === "transcribing") return "typing";
    return "on";
  }

  function sourceLabel(source: AudioSource) {
    if (source === "system_output") return "Interviewer";
    if (source === "mic_input") return "Me";
    return "Audio";
  }

  function profileItems(category: ProfileListCategory): string[] {
    return profile?.[category] ?? [];
  }

  function profileSectionLabel(category: ProfileListCategory) {
    return profileSections.find((section) => section.key === category)?.label ?? category;
  }

  function profileSectionMeta(category: ProfileListCategory) {
    return profileSections.find((section) => section.key === category)?.description ?? "Confirmed Profile facts";
  }

  function profileCategoryIcon(category: ProfileListCategory) {
    return profileSections.find((section) => section.key === category)?.icon ?? "PF";
  }

  function profileCategoryTone(category: ProfileListCategory): UiTone {
    return profileSections.find((section) => section.key === category)?.tone ?? "violet";
  }

  function profileCategoryCount(category: ProfileListCategory) {
    const base = profileItems(category).length;
    return category === "work_experience" ? base + (profile?.projects.length ?? 0) : base;
  }

  function selectProfileCategory(category: ProfileListCategory) {
    profileLibraryCategory = category;
    profileRecordSearch = "";
    profileRecordSort = "latest";
  }

  async function profileCategoryPrompt(kind: "audit" | "add", category = profileLibraryCategory) {
    const label = profileSectionLabel(category);
    if (kind === "audit") {
      await auditProfileCategory(category);
      return;
    }
    profileComposer = `Add a confirmed ${label} fact: `;
  }

  async function auditProfileCategory(category = profileLibraryCategory) {
    const label = profileSectionLabel(category);
    const records = profileRecordsForCategory(category).slice(0, 8);
    const recordText = records.length
      ? records.map((record, index) => `${index + 1}. ${record.title} | ${record.meta} | ${record.description}`).join("\n")
      : "No confirmed records in this category yet.";
    const prompt = [
      `Audit my ShadowTwin Profile ${label} section.`,
      "Do not create a new profile fact. Give concise coaching only.",
      "Return: 1) what is strong, 2) what is missing, 3) which facts need evidence, 4) the next 2 actions.",
      "",
      `Current confirmed ${label} records:`,
      recordText,
    ].join("\n");
    appendProfileMessage({ role: "user", text: `Audit ${label}` });
    busy = true;
    status = `Auditing ${label}...`;
    profileFlowStatus = `Auditing ${label}. I am checking confirmed records, gaps, and missing evidence.`;
    try {
      const response = await postJson<ChatResponse>("/chat", {
        message: prompt,
        jd_id: selectedJd?.jd_id,
        save_session: false,
      });
      appendProfileMessage({
        role: "assistant",
        kind: "source",
        text: response.message || response.answer.short_answer || "No audit notes were returned.",
      });
      profileFlowStatus = `${label} audit complete. Use the suggestions to add evidence or draft a missing fact.`;
      status = "Profile audit complete";
    } catch (error) {
      appendProfileMessage({ role: "assistant", text: readableError(`Could not audit ${label}`, error) });
      status = readableError("Could not audit profile category", error);
    } finally {
      busy = false;
    }
  }

  function profileCategoryFromCandidate(candidate: string): ProfileListCategory {
    const [prefix] = candidate.split(":", 1);
    const category = profileCategoryFromPrefix(prefix || "");
    return category ?? profileLibraryCategory;
  }

  function profileCategoryFromPrefix(prefix: string): ProfileListCategory | null {
    const label = prefix.trim().toLowerCase();
    if (label === "education") return "education";
    if (label === "skills" || label === "skill") return "skills";
    if (label === "work experience" || label === "experience" || label === "project") return "work_experience";
    if (label === "research focus" || label === "research") return "research_focus";
    if (label === "publications" || label === "publication") return "publications";
    if (label === "teaching") return "teaching";
    if (label === "awards" || label === "award") return "awards";
    if (label === "stories" || label === "story" || label === "behavioral") return "behavioral_stories";
    if (label === "interview insights" || label === "insight") return "interview_insights";
    return null;
  }

  function profileCandidateContent(candidate: string, category?: ProfileListCategory) {
    const separator = candidate.indexOf(":");
    if (separator === -1) return candidate.trim();
    const prefixCategory = profileCategoryFromPrefix(candidate.slice(0, separator));
    if (prefixCategory && (!category || prefixCategory === category)) {
      return candidate.slice(separator + 1).trim() || candidate.trim();
    }
    return candidate.trim();
  }

  function profileFactTotal() {
    const listTotal = profileSections.reduce((total, section) => total + profileItems(section.key).length, 0);
    return listTotal + (profile?.projects.length ?? 0) + (profile?.summary_notes ? 1 : 0);
  }

  function profileInsightCards() {
    return [
      { label: "Facts", value: profileFactTotal(), tone: "blue" as UiTone },
      { label: "Sources", value: sourceDocuments.length, tone: "cyan" as UiTone },
      { label: "Projects", value: profile?.projects.length ?? 0, tone: "violet" as UiTone },
      { label: "Readiness", value: "Unavailable", tone: "green" as UiTone },
    ];
  }

  function profileRecordTags(value: string, category: ProfileListCategory) {
    const categoryLabel = profileSectionLabel(category).split(/\s+/)[0] ?? "Profile";
    const matches = value.match(/\b[A-Z][A-Za-z+#.]{1,20}\b/g) ?? [];
    return [categoryLabel, ...matches].filter((item, index, list) => item && list.indexOf(item) === index).slice(0, 4);
  }

  function structuredProfileFields(value: string) {
    const fields = new Map<string, string>();
    const lines = value.split(/\n+/).map((line) => line.trim()).filter(Boolean);
    for (const line of lines) {
      const separator = line.indexOf(":");
      if (separator <= 0 || separator > 32) continue;
      fields.set(line.slice(0, separator).trim().toLowerCase(), line.slice(separator + 1).trim());
    }
    return fields;
  }

  function cleanProfileDisplay(value: string | undefined | null) {
    const clean = (value ?? "").trim();
    if (!clean) return "";
    if (/^(n\/a|na|none|null|unknown|not applicable|not specified)$/i.test(clean)) return "";
    return clean;
  }

  function firstProfileDisplay(...values: Array<string | undefined | null>) {
    for (const value of values) {
      const clean = cleanProfileDisplay(value);
      if (clean) return clean;
    }
    return "";
  }

  function profileFieldValue(value: string, ...keys: string[]) {
    const fields = structuredProfileFields(value);
    for (const key of keys) {
      const direct = cleanProfileDisplay(fields.get(key.toLowerCase()));
      if (direct) return direct;
    }
    return "";
  }

  function candidateActionText(candidate: ProfileCandidateUpdate | null) {
    if (!candidate) return "Send a source to start.";
    if (candidate.status && candidate.status !== "candidate") return `Evidence status: ${candidate.status}.`;
    if (candidate.missing_details?.length) return `Needs ${candidate.missing_details.join(", ")} before it becomes interview-ready.`;
    const question = candidate.follow_up_questions[0];
    if (question) return `Answer or edit this before saving: ${question}`;
    return "Review the structured fields. If they look right, save this card and the next one will appear.";
  }

  function candidateSummaryRows(candidate: ProfileCandidateUpdate | null) {
    if (!candidate) return [];
    const content = profileCandidateDraft || candidateContent(candidate);
    const category = candidate.category;
    if (category === "work_experience") {
      return [
        { label: "Role", value: profileFieldValue(content, "role") || candidateDisplayTitle(candidate) },
        { label: "Company", value: profileFieldValue(content, "company/context", "company") },
        { label: "Dates", value: profileFieldValue(content, "dates") },
        { label: "Impact", value: profileFieldValue(content, "impact") },
      ].filter((row) => row.value);
    }
    if (category === "education") {
      return [
        { label: "School", value: profileFieldValue(content, "school") || candidateDisplayTitle(candidate) },
        { label: "Degree", value: profileFieldValue(content, "degree") },
        { label: "Dates", value: profileFieldValue(content, "dates") },
        { label: "GPA", value: profileFieldValue(content, "gpa") },
        { label: "Details", value: profileFieldValue(content, "details") },
      ].filter((row) => row.value);
    }
    if (category === "skills") {
      return [
        { label: "Cluster", value: profileFieldValue(content, "skill cluster") || candidateDisplayTitle(candidate) },
        { label: "Tools", value: profileFieldValue(content, "tools") },
        { label: "Details", value: profileFieldValue(content, "details", "evidence") },
      ].filter((row) => row.value);
    }
    return [
      { label: "Category", value: profileSectionLabel(category) },
      { label: "Draft", value: shortText(content, 180) },
    ];
  }

  function profileDetailFieldSpecs(category: ProfileListCategory): ProfileFieldSpec[] {
    if (category === "work_experience") {
      return [
        { key: "role", label: "Role", placeholder: "Project Management Analyst" },
        { key: "company/context", label: "Company / Context", placeholder: "Danovo Energy Solutions" },
        { key: "location", label: "Location", placeholder: "Raleigh, NC" },
        { key: "dates", label: "Dates", placeholder: "Apr. 2023 - Mar. 2025" },
        { key: "actions", label: "Actions", kind: "long", placeholder: "What you owned, built, led, or analyzed." },
        { key: "tools", label: "Tools", placeholder: "Excel, VBA, Power Query, Power BI" },
        { key: "impact", label: "Impact", kind: "long", placeholder: "Metric, audience, or business outcome." },
        { key: "interview value", label: "Interview Value", kind: "long", placeholder: "How this helps answer interviews." },
      ];
    }
    if (category === "education") {
      return [
        { key: "school", label: "School", placeholder: "Washington University in St. Louis" },
        { key: "degree", label: "Degree", placeholder: "Master of Science in Quantitative Finance" },
        { key: "location", label: "Location", placeholder: "St. Louis, MO" },
        { key: "dates", label: "Dates", placeholder: "Aug. 2021 - Dec. 2022" },
        { key: "gpa", label: "GPA", placeholder: "3.93/4.00" },
        { key: "details", label: "Details", kind: "long", placeholder: "Coursework, GPA, honors, or notes." },
      ];
    }
    if (category === "skills") {
      return [
        { key: "skill cluster", label: "Skill Cluster", placeholder: "BI and Reporting" },
        { key: "tools", label: "Tools", kind: "long", placeholder: "Power BI, DAX, Power Query, Excel" },
        { key: "details", label: "Details", kind: "long", placeholder: "Where these skills were used." },
      ];
    }
    if (category === "behavioral_stories") {
      return [
        { key: "situation", label: "Situation", kind: "long" },
        { key: "task", label: "Task", kind: "long" },
        { key: "action", label: "Action", kind: "long" },
        { key: "result", label: "Result", kind: "long" },
        { key: "lesson", label: "Lesson", kind: "long" },
      ];
    }
    return [
      { key: "title", label: "Title", placeholder: profileSectionLabel(category) },
      { key: "details", label: "Details", kind: "long", placeholder: "Confirmed profile fact." },
      { key: "evidence", label: "Evidence", kind: "long", placeholder: "Where this came from or why it matters." },
    ];
  }

  function profileDetailFieldsFromValue(value: string, category: ProfileListCategory) {
    const parsed = structuredProfileFields(value);
    const fields: Record<string, string> = {};
    const specs = profileDetailFieldSpecs(category);
    for (const spec of specs) {
      fields[spec.key] = parsed.get(spec.key) ?? "";
    }
    if (![...parsed.keys()].length) {
      const primary = specs.find((spec) => spec.kind === "long") ?? specs[0];
      if (primary) fields[primary.key] = value.trim();
    } else {
      for (const [key, val] of parsed) {
        if (!(key in fields)) fields[key] = val;
      }
    }
    return fields;
  }

  function fieldLabelFromKey(key: string) {
    return key
      .split(/[ /_-]+/)
      .filter(Boolean)
      .map((part) => part.slice(0, 1).toUpperCase() + part.slice(1))
      .join(" ");
  }

  function profileDetailValueFromFields(fields: Record<string, string>, category: ProfileListCategory) {
    const specs = profileDetailFieldSpecs(category);
    const seen = new Set<string>();
    const lines: string[] = [];
    for (const spec of specs) {
      const value = (fields[spec.key] ?? "").trim();
      seen.add(spec.key);
      if (value) lines.push(`${spec.label}: ${value}`);
    }
    for (const [key, value] of Object.entries(fields)) {
      const clean = value.trim();
      if (!seen.has(key) && clean) lines.push(`${fieldLabelFromKey(key)}: ${clean}`);
    }
    return lines.join("\n");
  }

  function profileRecordView(value: string, category: ProfileListCategory) {
    const fields = structuredProfileFields(value);
    const title =
      firstProfileDisplay(fields.get("role"), fields.get("school"), fields.get("skill cluster"), fields.get("title")) ||
      value.split(/\n|\. /, 1)[0]?.trim() ||
      profileSectionLabel(category);
    const dates = firstProfileDisplay(fields.get("dates"), fields.get("date"));
    const context = firstProfileDisplay(fields.get("company/context"), fields.get("company"), fields.get("degree"), fields.get("tools"));
    const gpa = firstProfileDisplay(fields.get("gpa"));
    const educationSummary = firstProfileDisplay(
      gpa ? `GPA ${gpa}` : "",
      fields.get("details"),
      fields.get("degree") && fields.get("school") ? `${fields.get("degree")} at ${fields.get("school")}` : ""
    );
    const description =
      (category === "education" ? educationSummary : "") ||
      firstProfileDisplay(fields.get("impact"), fields.get("actions"), fields.get("details"), fields.get("evidence")) ||
      value.replace(/\n/g, " ");
    const meta = [profileSectionLabel(category), context, dates].filter(Boolean).join(" · ");
    const tagSource = [fields.get("tools"), fields.get("details"), value].filter(Boolean).join(" ");
    return {
      title,
      meta,
      description,
      tags: profileRecordTags(tagSource, category),
    };
  }

  function confirmedProfileEvidence(category?: ProfileListCategory) {
    return profileEvidence.filter((item) => {
      const confirmed = item.status === "confirmed" || item.status === "updated";
      return confirmed && (!category || item.category === category);
    });
  }

  function confirmedEvidenceRows(limit = 8) {
    return confirmedProfileEvidence()
      .sort((a, b) => Date.parse(b.updated_at || b.created_at) - Date.parse(a.updated_at || a.created_at))
      .slice(0, limit);
  }

  function evidenceSourceLabel(item: ProfileEvidence) {
    if (item.source_ids.length > 2) return `${item.source_ids.slice(0, 2).join(", ")} +${item.source_ids.length - 2}`;
    if (item.source_ids.length) return item.source_ids.join(", ");
    return "legacy/manual source";
  }

  function evidenceUpdatedLabel(item: ProfileEvidence) {
    const stamp = item.updated_at || item.created_at;
    return stamp ? new Date(stamp).toLocaleDateString() : "unknown date";
  }

  function profileEvidenceQuality(category: ProfileListCategory) {
    const records = profileRecordsForCategory(category);
    const evidence = confirmedProfileEvidence(category);
    const names = [...records.map((item) => item.title), ...evidence.map((item) => item.canonical_name || item.title)]
      .map((item) => item.trim().toLowerCase())
      .filter(Boolean);
    const duplicateNames = new Set(names.filter((name, index) => names.indexOf(name) !== index));
    const strongEvidence = evidence.filter((item) => item.strength === "strong" || item.metrics.length || item.source_ids.length).length;
    const thinEvidence = Math.max(
      evidence.filter((item) => item.strength === "thin" || item.missing_details.length).length,
      records.filter((record) => isThinProfileRecord(record)).length,
    );
    const interviewReady = evidence.filter((item) => item.interview_use_cases.length || item.metrics.length || item.impact.trim()).length;
    return {
      total: Math.max(records.length, evidence.length),
      strong: strongEvidence,
      thin: thinEvidence,
      duplicate: duplicateNames.size,
      interviewReady,
      score: Math.min(100, Math.max(8, strongEvidence * 22 + interviewReady * 12 + records.length * 8 - thinEvidence * 10 - duplicateNames.size * 12)),
    };
  }

  function profileCategoryHealth(category: ProfileListCategory) {
    const quality = profileEvidenceQuality(category);
    if (!quality.total) return { label: "Empty", value: 8 };
    if (quality.duplicate) return { label: "Merge", value: Math.max(24, quality.score) };
    if (quality.thin > quality.strong) return { label: "Thin", value: Math.max(28, quality.score) };
    if (quality.strong >= 3 || quality.interviewReady >= 2) return { label: "Strong", value: Math.max(82, quality.score) };
    return { label: "Useful", value: Math.max(58, quality.score) };
  }

  function isThinProfileRecord(record: ProfileRecord) {
    const text = `${record.rawValue} ${record.description}`.toLowerCase();
    const hasMetric = /\b\d+[%+x]?\b|\$|kpi|revenue|users?|hours?|days?|weeks?|reduced|improved|increased|decreased|saved/i.test(text);
    const hasContext = /company|role|project|team|client|stakeholder|customer|research|dashboard|report/i.test(text);
    return !hasMetric || !hasContext || record.rawValue.length < 80;
  }

  function profileRecordFacts(record: ProfileRecord): ProfileRecordFact[] {
    const fields = structuredProfileFields(record.rawValue);
    if (record.category === "work_experience") {
      return [
        { label: "Company", value: firstProfileDisplay(fields.get("company/context"), fields.get("company")) },
        { label: "Dates", value: firstProfileDisplay(fields.get("dates")) },
        { label: "Tools", value: firstProfileDisplay(fields.get("tools")) },
      ].filter((item) => item.value).slice(0, 3);
    }
    if (record.category === "education") {
      return [
        { label: "Degree", value: firstProfileDisplay(fields.get("degree")) },
        { label: "Dates", value: firstProfileDisplay(fields.get("dates")) },
        { label: "GPA", value: firstProfileDisplay(fields.get("gpa")) },
        { label: "Location", value: firstProfileDisplay(fields.get("location")) },
      ].filter((item) => item.value).slice(0, 3);
    }
    if (record.category === "skills") {
      return [
        { label: "Cluster", value: firstProfileDisplay(fields.get("skill cluster"), record.title) },
        { label: "Tools", value: firstProfileDisplay(fields.get("tools")) },
      ].filter((item) => item.value).slice(0, 3);
    }
    return [
      { label: "Type", value: profileSectionLabel(record.category) },
      { label: "Evidence", value: firstProfileDisplay(fields.get("evidence"), fields.get("details")) },
    ].filter((item) => item.value).slice(0, 2);
  }

  function profileRecordsForCategory(category: ProfileListCategory): ProfileRecord[] {
    const tone = profileCategoryTone(category);
    const items = profileItems(category).map((value, index) => {
      const view = profileRecordView(value, category);
      return {
        id: `${category}-${index}-${value}`,
        category,
        rawValue: value,
        title: view.title,
        meta: view.meta,
        description: view.description,
        confidence: "User confirmed",
        tags: view.tags,
        tone,
        editable: true,
      };
    });
    const projectItems =
      category === "work_experience"
        ? profile?.projects.map((project, index) => {
            const title = project.title || project.problem || "Project evidence";
            const description =
              project.impact ||
              project.results.find(Boolean) ||
              project.objective ||
              project.problem ||
              "Structured project evidence extracted from a source document.";
            const tags = [...project.tools, ...project.methods, ...project.keywords].filter(Boolean).slice(0, 4);
            return {
              id: `project-${project.project_id || index}-${title}`,
              category: "work_experience" as ProfileListCategory,
              rawValue: [project.title, project.domain, project.objective, project.impact].filter(Boolean).join("\n"),
              title,
              meta: project.domain || "Project evidence",
              description,
              confidence: project.evidence_sources.length ? "Evidence linked" : "Needs evidence",
              tags: tags.length ? tags : ["Project"],
              tone: "cyan" as UiTone,
              editable: false,
            };
          }) ?? []
        : [];
    return [...items, ...projectItems];
  }

  function activeProfileDetailRecord(): ProfileRecord | null {
    if (!profileDetail) return null;
    const view = profileRecordView(profileDetail.draftValue, profileDetail.category);
    return {
      id: `detail-${profileDetail.category}-${profileDetail.originalValue}`,
      category: profileDetail.category,
      rawValue: profileDetail.draftValue,
      title: view.title,
      meta: view.meta,
      description: view.description,
      confidence: "User confirmed",
      tags: view.tags,
      tone: profileCategoryTone(profileDetail.category),
      editable: true,
    };
  }

  function profileDetailEvidenceMatches() {
    const record = activeProfileDetailRecord();
    if (!profileDetail || !record) return [];
    const haystack = `${record.title} ${record.meta} ${record.description} ${record.rawValue}`.toLowerCase();
    return confirmedProfileEvidence(profileDetail.category)
      .filter((item) => {
        const evidenceText = `${item.title} ${item.canonical_name} ${item.company} ${item.role} ${item.content}`.toLowerCase();
        return evidenceText.includes(record.title.toLowerCase()) || haystack.includes((item.canonical_name || item.title).toLowerCase()) || item.source_ids.length;
      })
      .slice(0, 4);
  }

  function profileDetailStoryMatches() {
    const record = activeProfileDetailRecord();
    const recordText = `${record?.title ?? ""} ${record?.meta ?? ""} ${record?.description ?? ""}`.toLowerCase();
    return profileItems("behavioral_stories")
      .filter((story) => !recordText || story.toLowerCase().split(/\s+/).some((word) => word.length > 4 && recordText.includes(word)))
      .slice(0, 4);
  }

  function profileDetailJdMatches() {
    const record = activeProfileDetailRecord();
    if (!record || !selectedJdMatch) return [];
    const text = `${record.title} ${record.meta} ${record.description} ${record.rawValue}`.toLowerCase();
    return selectedJdMatch.matches
      .filter((match) => {
        const matchText = `${match.requirement} ${match.matched_evidence.join(" ")} ${match.reasoning}`.toLowerCase();
        return match.matched_evidence.some((item) => text.includes(item.toLowerCase()) || item.toLowerCase().includes(record.title.toLowerCase())) || evidenceMatchScore(matchText, text) >= 0.18;
      })
      .slice(0, 5);
  }

  function profileDetailUseCases() {
    const evidenceCases = profileDetailEvidenceMatches().flatMap((item) => item.interview_use_cases);
    const jdCases = profileDetailJdMatches().map((item) => item.requirement);
    return Array.from(new Set([...evidenceCases, ...jdCases])).slice(0, 5);
  }

  function filteredProfileRecords(limit = 8) {
    const query = profileRecordSearch.trim().toLowerCase();
    let records = profileRecordsForCategory(profileLibraryCategory);
    if (query) {
      records = records.filter((record) =>
        [record.title, record.meta, record.description, ...record.tags].some((value) => value.toLowerCase().includes(query)),
      );
    }
    if (profileRecordSort === "alpha") {
      records = [...records].sort((a, b) => a.title.localeCompare(b.title));
    } else {
      records = [...records].reverse();
    }
    return records.slice(0, limit);
  }

  function selectedProfileFacts(limit = 5) {
    return profileRecordsForCategory(profileLibraryCategory)
      .map((item) => ({
        category: item.category,
        title: item.title,
        meta: item.meta,
        confidence: item.confidence,
      }))
      .slice(0, limit);
  }

  function handleProfileRecord(record: ProfileRecord) {
    if (record.editable) {
      openProfileDetail(record.category, record.rawValue);
      return;
    }
    profileComposer = `Help me turn this project into a stronger interview story: ${record.title}`;
  }

  function pendingProfileCandidates() {
    return profileChatMessages
      .flatMap((message) => message.review?.profile_updates ?? [])
      .filter(Boolean)
      .slice(-5)
      .reverse();
  }

  function jdRequirementCount() {
    return selectedJd?.jd.responsibilities.length ?? 0;
  }

  function jdSkillCount() {
    return selectedJdSkills(50).length;
  }

  function jdQualificationCount() {
    return selectedJdQualifications(50).length;
  }

  function jdQuestionCount() {
    if (!selectedJd) return 0;
    return new Set([...selectedJd.jd.likely_questions, ...selectedJd.jd.market_interview_questions, ...selectedJd.interview_focus]).size;
  }

  function jdMatchedSkillCount() {
    if (selectedJdMatch?.matches.length) {
      return selectedJdMatch.matches.filter((match) => match.category === "skill" && match.match_type !== "missing" && match.match_type !== "unsupported").length;
    }
    if (!selectedJd || !profile) return 0;
    const profileText = [
      ...profile.skills,
      ...profile.work_experience,
      ...profile.research_focus,
      ...profile.behavioral_stories,
      ...profile.projects.flatMap((project) => [project.title, project.domain, ...project.tools, ...project.keywords]),
    ]
      .join(" ")
      .toLowerCase();
    const skills = selectedJdSkills(50);
    if (!skills.length) return 0;
    return skills.filter((skill) => profileText.includes(skill.toLowerCase())).length;
  }

  function jdFitLabel() {
    if (!selectedJd) return "No JD";
    if (!profileFactTotal()) return "Needs Profile";
    return `${jdMatchedSkillCount()} skill matches`;
  }

  function jdFitShortLabel() {
    if (!selectedJd) return "No JD";
    if (!profileFactTotal()) return "Needs Profile";
    return `${jdMatchedSkillCount()} matches`;
  }

  function selectedJdNeedsReview() {
    return selectedJd?.status === "needs_review" || Boolean(selectedJd?.raw_text.toLowerCase().includes("could not read this job posting directly"));
  }

  function isJdQualificationText(value: string) {
    const lower = value.toLowerCase();
    return (
      /\b(?:bachelor|master|degree|gpa|certification|license|authorized|authorization|visa)\b/.test(lower) ||
      /\b\d+\+?\s*(?:-|to)?\s*\d*\s*years?\b/.test(lower) ||
      lower.includes("years of experience")
    );
  }

  function jdSkillLabelsFromRequirement(value: string) {
    const lower = value.toLowerCase();
    if (!isJdQualificationText(value) && !value.includes(",") && value.split(/\s+/).length <= 4) return [value];
    const labels: Array<[string, string]> = [
      ["power bi", "Power BI"],
      ["power query", "Power Query"],
      ["tableau", "Tableau"],
      ["python", "Python"],
      ["excel", "Excel"],
      ["sql", "SQL"],
      ["legal data analysis", "Legal data analysis"],
      ["data analysis", "Data analysis"],
      ["legal terminology", "Legal terminology"],
      ["legal processes", "Legal processes"],
      ["communication", "Communication"],
      ["collaborat", "Cross-functional collaboration"],
      ["stakeholder", "Stakeholder communication"],
      ["reporting", "Reporting"],
      ["forecast", "Forecasting"],
      ["kpi", "KPI reporting"],
    ];
    const found = labels.filter(([needle]) => lower.includes(needle)).map(([, label]) => label);
    if (found.length) return found;
    if (!isJdQualificationText(value) && value.split(/\s+/).length <= 7) return [value];
    return [];
  }

  function selectedJdRequirements(limit = 5) {
    return (
      selectedJd?.jd.responsibilities.slice(0, limit) ??
      []
    );
  }

  function selectedJdSkills(limit = 5) {
    if (!selectedJd) return [];
    return dedupeText(
      [...selectedJd.jd.required_skills, ...selectedJd.jd.preferred_skills]
        .filter(Boolean)
        .flatMap((item) => jdSkillLabelsFromRequirement(item)),
    ).slice(0, limit);
  }

  function selectedJdQualifications(limit = 6) {
    if (!selectedJd) return [];
    return dedupeText(
      [
        ...selectedJd.jd.preferred_skills,
        ...selectedJd.jd.required_skills.filter((item) => isJdQualificationText(item)),
      ].filter(Boolean),
    ).slice(0, limit);
  }

  function selectedJdQuestions(limit = 5) {
    if (!selectedJd) return [];
    return dedupeText([...selectedJd.jd.likely_questions, ...selectedJd.jd.market_interview_questions, ...selectedJd.interview_focus].filter(Boolean)).slice(0, limit);
  }

  function allProfileRecords() {
    return profileSections.flatMap((section) => profileRecordsForCategory(section.key));
  }

  function interviewBriefItems() {
    const role = selectedJd ? `${selectedJd.jd.job_title || "Target role"}${selectedJd.jd.company ? ` at ${selectedJd.jd.company}` : ""}` : "No active Target JD";
    const questions = selectedJdQuestions(5);
    const stories = [
      ...profileRecordsForCategory("behavioral_stories"),
      ...profileRecordsForCategory("work_experience"),
    ].slice(0, 5);
    const missing = selectedJdMatch?.matches.filter((match) => match.match_type === "missing").slice(0, 3) ?? [];
    return [
      { label: "Role summary", value: selectedJd ? `${role}: ${shortText(selectedJd.raw_text || selectedJd.jd.responsibilities.join(" "), 180)}` : "Select or create a Target JD first." },
      { label: "Company context", value: jdCompanyOverviewLines()[0] || jdPublicResearchLines()[0] || "Company context needs a source-quality refresh." },
      { label: "Top likely questions", value: questions.length ? questions.join(" | ") : "No likely questions extracted yet." },
      { label: "Best stories to use", value: stories.length ? stories.map((item) => item.title).join(" | ") : "No confirmed stories yet. Start a Deep-dive from Profile." },
      { label: "Risks to avoid", value: missing.length ? missing.map((item) => item.gap || item.requirement).join(" | ") : "Avoid unsupported claims and keep metrics tied to confirmed evidence." },
      { label: "Questions to ask", value: selectedJdQuestions(2).length ? "Ask about success metrics, data sources, stakeholder workflow, and first-90-day priorities." : "Ask about expectations, team workflow, and how success is measured." },
      { label: "30-second pitch", value: buildThirtySecondPitch() },
    ];
  }

  function buildThirtySecondPitch() {
    const strongest = confirmedProfileEvidence().filter((item) => item.strength === "strong" || item.metrics.length || item.impact).slice(0, 2);
    const role = selectedJd?.jd.job_title || "this role";
    if (!strongest.length) return `I am interested in ${role}, and I would ground my pitch in confirmed Profile evidence once it is added.`;
    return `I bring ${strongest.map((item) => item.canonical_name || item.title).join(" and ")} experience, and I would connect it to ${role} with concrete evidence instead of unsupported claims.`;
  }

  function resumeBulletRewrites() {
    const evidence = confirmedProfileEvidence()
      .filter((item) => item.category === "work_experience" || item.type === "work_project" || item.impact || item.metrics.length)
      .slice(0, 5);
    return evidence.map((item) => {
      const action = item.actions[0] || item.title || item.canonical_name;
      const tools = item.tools.length ? ` using ${item.tools.slice(0, 3).join(", ")}` : "";
      const impact = item.impact || item.metrics[0] || item.context || "with a source-backed outcome";
      const source = item.source_ids[0] || "confirmed-profile";
      return {
        bullet: `${action}${tools} to deliver ${impact}.`,
        source,
        unsupported: selectedJdMatch?.matches.some((match) => match.match_type === "missing" && evidenceMatchScore(match.requirement, item.content) >= 0.18) ?? false,
      };
    });
  }

  function storyCoverageMap() {
    const stories = [...profileItems("behavioral_stories"), ...profileItems("work_experience")];
    const skills = selectedJdSkills(8).length ? selectedJdSkills(8) : ["Data analysis", "Dashboarding", "Cross-functional", "Legal terminology", "Research insight"];
    return skills.map((skill) => ({
      skill,
      count: stories.filter((story) => story.toLowerCase().includes(skill.toLowerCase()) || evidenceMatchScore(skill, story.toLowerCase()) >= 0.2).length,
    }));
  }

  function jdCompanyOverviewLines() {
    if (!selectedJd) return [];
    return dedupeText(
      [
        selectedJd.jd.company_overview,
        ...selectedJd.jd.public_research.filter((item) => /^Company/i.test(item) || /overview|employer|direct employer/i.test(item)),
      ].filter(Boolean),
    ).slice(0, 4);
  }

  function jdCompanyOverviewReady() {
    return jdCompanyOverviewLines().some((item) => !/queued|needs|unknown|third-party|third party/i.test(item));
  }

  function jdPublicResearchLines() {
    if (!selectedJd) return [];
    return dedupeText([...selectedJd.jd.public_research, ...selectedJd.research_notes].filter(Boolean)).slice(0, 8);
  }

  function jdSourceQualityLines() {
    if (!selectedJd?.public_sources?.length) return [];
    return selectedJd.public_sources.slice(0, 4).map((source) => {
      const confidence = Math.round((source.confidence ?? 0) * 100);
      const label = source.source_type.replace("_", " ");
      const domain = source.domain ? ` · ${source.domain}` : "";
      return `${label}${domain} · ${confidence}% · ${shortText(source.excerpt || source.title, 120)}`;
    });
  }

  function jdSimilarRoles(limit = 6) {
    if (!selectedJd) return [];
    return dedupeText(selectedJd.jd.similar_roles.filter(Boolean)).slice(0, limit);
  }

  function jdRequirementGraphRows() {
    const matches = selectedJdMatch?.matches ?? [];
    if (!matches.length) return jdMatchRows(8).map((row) => ({
      label: row.requirement,
      value: row.strength === "missing" ? 12 : row.strength === "thin" ? 34 : row.strength === "medium" ? 62 : 88,
      status: row.matchType || row.strength,
    }));
    return matches.slice(0, 8).map((match) => ({
      label: match.requirement,
      value: Math.max(8, Math.round(match.evidence_quality_score * 100)),
      status: match.match_type,
    }));
  }

  function jdResponsibilityFocus(limit = 3) {
    if (!selectedJd) return [];
    return selectedJd.jd.responsibilities.filter(Boolean).slice(0, limit);
  }

  function jdAiResearchSteps() {
    return [
      { label: "Extracted", value: selectedJd ? `${jdRequirementCount()} responsibilities` : "Waiting", done: Boolean(selectedJd && jdRequirementCount()) },
      { label: "Company", value: jdCompanyOverviewReady() ? "Overview ready" : "Needs public signal", done: jdCompanyOverviewReady() },
      { label: "Market", value: selectedJd ? `${jdSimilarRoles().length} similar roles` : "Waiting", done: jdSimilarRoles().length > 0 },
      { label: "Fit", value: selectedJd ? jdFitShortLabel() : "No JD", done: Boolean(selectedJd && profileFactTotal()) },
    ];
  }

  function dedupeText(items: string[]) {
    const seen = new Set<string>();
    return items.filter((item) => {
      const key = item.toLowerCase().replace(/\s+/g, " ").trim();
      if (!key || seen.has(key)) return false;
      seen.add(key);
      return true;
    });
  }

  function jdProfileEvidenceRecords() {
    return [
      ...profileRecordsForCategory("skills").map((record) => ({ ...record, label: "Skill" })),
      ...profileRecordsForCategory("work_experience").map((record) => ({ ...record, label: "Work" })),
      ...profileRecordsForCategory("behavioral_stories").map((record) => ({ ...record, label: "Story" })),
      ...((profile?.projects ?? []).map((project, index) => ({
        id: `jd-project-${project.project_id || index}`,
        category: "work_experience" as ProfileListCategory,
        rawValue: [project.title, project.impact, ...project.tools, ...project.keywords].filter(Boolean).join(" "),
        title: project.title || "Project evidence",
        meta: project.domain || "Project",
        description: project.impact || project.objective || project.problem || "",
        confidence: project.evidence_sources.length ? "Evidence linked" : "Project",
        tags: [...project.tools, ...project.keywords].filter(Boolean).slice(0, 4),
        tone: "cyan" as UiTone,
        editable: false,
        label: "Project",
      }))),
    ].filter((record) => record.rawValue.trim() && !isWeakProfileEvidenceText(`${record.title} ${record.meta} ${record.description} ${record.rawValue}`));
  }

  function jdEvidenceMatch(requirement: string) {
    let best:
      | {
          record: ReturnType<typeof jdProfileEvidenceRecords>[number];
          score: number;
          strength: "strong" | "medium";
        }
      | null = null;
    for (const record of jdProfileEvidenceRecords()) {
      const recordText = `${record.title} ${record.meta} ${record.description} ${record.rawValue}`.toLowerCase();
      const score = evidenceMatchScore(requirement, recordText);
      if (!best || score > best.score) {
        best = { record, score, strength: score >= 0.62 ? "strong" : "medium" };
      }
    }
    return best && best.score >= 0.34 ? best : null;
  }

  function isWeakProfileEvidenceText(text: string) {
    const lower = text.toLowerCase();
    return (
      /\bn\/a\b/.test(lower) ||
      lower.includes("needs metric") ||
      lower.includes("needs confirmation") ||
      lower.includes("not ready for profile") ||
      lower.includes("no specific improvement") ||
      lower.includes("no quantitative impact")
    );
  }

  function evidenceMatchScore(requirement: string, recordText: string) {
    const requirementTokens = matchTokens(requirement);
    if (!requirementTokens.length) return 0;
    const recordTokens = new Set(matchTokens(recordText));
    const overlap = requirementTokens.filter((token) => recordTokens.has(token)).length;
    const phrase = recordText.includes(requirement.toLowerCase().replace(/\s+/g, " ").trim()) ? 0.35 : 0;
    const compactExact = requirementTokens.length <= 2 && overlap === requirementTokens.length ? 0.28 : 0;
    const coverage = overlap / Math.max(4, requirementTokens.length);
    const density = overlap >= 2 ? 0.08 : 0;
    return Math.min(1, coverage + phrase + density + compactExact);
  }

  function matchTokens(text: string) {
    const stop = new Set([
      "with",
      "from",
      "that",
      "this",
      "your",
      "their",
      "will",
      "have",
      "about",
      "ability",
      "excellent",
      "strong",
      "using",
      "work",
      "role",
      "skill",
      "skills",
      "experience",
      "responsibility",
      "responsibilities",
    ]);
    return text
      .toLowerCase()
      .replace(/n\/a/g, " ")
      .split(/[^\p{L}\p{N}+#.]+/u)
      .map((token) => token.trim())
      .filter((token) => token.length > 2 && !stop.has(token));
  }

  function jdMatchRows(limit = 6): JdMatchRow[] {
    if (!selectedJd) return [];
    if (selectedJdMatch?.jd_id === selectedJd.jd_id && selectedJdMatch.matches.length) {
      return selectedJdMatch.matches.slice(0, limit).map((match) => ({
        requirement: match.requirement,
        matchText: match.matched_evidence.join("\n"),
        matchLabel: match.match_type.replace("_", " "),
        strength: match.strength,
        matchType: match.match_type,
        reasoning: match.reasoning,
        gap: match.gap,
        evidenceSource: match.matched_evidence_ids.length ? `${match.matched_evidence_ids.length} confirmed evidence link${match.matched_evidence_ids.length > 1 ? "s" : ""}` : "Profile evidence needed",
        answerTopic: match.reasoning || match.gap || "Add a confirmed Profile fact before using this claim",
        kind: match.category === "responsibility" ? "responsibility" : match.category === "qualification" ? "preferred" : match.category === "hidden_signal" ? "signal" : "skill",
        actionLabel: match.recommended_action === "add_evidence" ? "Add evidence" : match.recommended_action === "deep_dive" ? "Deep-dive" : "Practice",
        recommendedAction: match.recommended_action,
      }));
    }
    const requirements = dedupeRequirementItems([
      ...selectedJd.jd.responsibilities.map((requirement) => ({ requirement, kind: "responsibility" as const })),
      ...selectedJdSkills(20).map((requirement) => ({ requirement, kind: "skill" as const })),
      ...selectedJdQualifications(20).map((requirement) => ({ requirement, kind: "preferred" as const })),
    ].filter((item) => item.requirement.trim()));
    return requirements.slice(0, limit).map(({ requirement, kind }) => {
      const match = jdEvidenceMatch(requirement);
      const record = match?.record;
      const matchText = record ? `${record.title} ${record.description}`.trim() : "";
      return {
        requirement,
        matchText,
        matchLabel: record?.label ?? "Missing",
        strength: match?.strength ?? "missing",
        evidenceSource: record ? `${record.label} · ${record.confidence}` : "Profile evidence needed",
        answerTopic: record ? `${record.label}: ${shortText(record.rawValue, 52)}` : "Add a confirmed Profile fact before using this claim",
        kind,
        actionLabel: record ? "Practice" : "Add evidence",
      };
    });
  }

  function dedupeRequirementItems(items: Array<{ requirement: string; kind: JdMatchRow["kind"] }>) {
    const seen = new Set<string>();
    return items.filter((item) => {
      const key = item.requirement.toLowerCase().replace(/\s+/g, " ").trim();
      if (!key || seen.has(key)) return false;
      seen.add(key);
      return true;
    });
  }

  function jdTabSignals(): JdMatchRow[] {
    if (!selectedJd) return [];
    if (jdAnalysisTab === "Responsibilities") return jdMatchRows(12).filter((row) => row.kind === "responsibility");
    if (jdAnalysisTab === "Skills") return jdMatchRows(16).filter((row) => row.kind === "skill");
    if (jdAnalysisTab === "Qualifications") return jdMatchRows(16).filter((row) => row.kind === "preferred");
    if (jdAnalysisTab === "Match Matrix") return [];
    if (jdAnalysisTab === "Questions") {
      return selectedJdQuestions(8).map((question) => ({
        requirement: question,
        matchText: "",
        matchLabel: "Practice",
        strength: "medium",
        evidenceSource: "JD question",
        answerTopic: question,
        kind: "question",
        actionLabel: "Practice",
      }));
    }
    return [...selectedJd.jd.culture_signals, ...selectedJd.research_notes].slice(0, 8).map((signal) => ({
      requirement: signal,
      matchText: "",
      matchLabel: "Signal",
      strength: "medium",
      evidenceSource: "JD research",
      answerTopic: signal,
      kind: "signal",
      actionLabel: "Practice",
    }));
  }

  function jdTabMetricItems() {
    if (jdAnalysisTab === "Responsibilities") {
      return [
        { label: "Responsibilities", value: `${jdRequirementCount()} extracted`, tone: "blue" as UiTone },
        { label: "Matched", value: `${jdMatchRows(30).filter((row) => row.kind === "responsibility" && row.strength !== "missing").length} profile links`, tone: "green" as UiTone },
        { label: "Action", value: selectedJdNeedsReview() ? "Paste full JD" : "Practice stories", tone: "amber" as UiTone },
      ];
    }
    if (jdAnalysisTab === "Skills") {
      return [
        { label: "Skills", value: `${jdSkillCount()} clean signals`, tone: "violet" as UiTone },
        { label: "Matched", value: `${jdMatchedSkillCount()} confirmed`, tone: "green" as UiTone },
        { label: "Evidence", value: profileFactTotal() ? "Profile available" : "Needs Profile", tone: "amber" as UiTone },
      ];
    }
    if (jdAnalysisTab === "Qualifications") {
      return [
        { label: "Qualifications", value: `${jdQualificationCount()} requirements`, tone: "cyan" as UiTone },
        { label: "Source", value: selectedJd?.status || "No JD", tone: "blue" as UiTone },
        { label: "Boundary", value: "Not skill rows", tone: "amber" as UiTone },
      ];
    }
    if (jdAnalysisTab === "Questions") {
      return [
        { label: "Questions", value: `${jdQuestionCount()} prompts`, tone: "green" as UiTone },
        { label: "Source", value: selectedJd?.interview_focus.length ? "JD + focus" : "JD only", tone: "cyan" as UiTone },
        { label: "Next", value: "Practice", tone: "violet" as UiTone },
      ];
    }
    if (jdAnalysisTab === "Match Matrix") {
      return [
        { label: "Rows", value: `${jdMatchRows(30).length} requirements`, tone: "blue" as UiTone },
        { label: "Matched", value: `${jdMatchRows(30).filter((row) => row.strength !== "missing").length} linked`, tone: "green" as UiTone },
        { label: "Gaps", value: `${jdMatchRows(30).filter((row) => row.strength === "missing").length} missing`, tone: "amber" as UiTone },
      ];
    }
    return [
      { label: "Signals", value: `${jdTabSignals().length} hidden`, tone: "violet" as UiTone },
      { label: "Company", value: jdCompanyOverviewReady() ? "Ready" : "Needs review", tone: "cyan" as UiTone },
      { label: "Use", value: "Context only", tone: "amber" as UiTone },
    ];
  }

  function jdTabStatusText() {
    if (!selectedJd) return "Waiting for JD";
    if (jdAnalysisTab === "Match Matrix") return profileFactTotal() ? "Profile/JD comparison" : "Add confirmed Profile facts";
    if (jdAnalysisTab === "Skills") return "Clean skill signals only";
    if (jdAnalysisTab === "Qualifications") return "Education, years, and eligibility";
    if (jdAnalysisTab === "Questions") return "Interview prompts only";
    if (jdAnalysisTab === "Hidden Signals") return "Research and culture signals only";
    return "Role duties only";
  }

  function practiceJdSignal(row: JdMatchRow) {
    settingsTab = "practice";
    setPracticeSessionKind("interview");
    selectedQuestionBankKey = row.kind === "question" ? "company" : row.kind === "skill" ? "technical" : "position";
    practiceQuestion =
      row.kind === "question" || /[?？]$/.test(row.requirement)
        ? row.requirement
        : `Tell me about experience that proves fit for this JD signal: ${row.requirement}`;
    practiceComposer = "";
    status = "Practice question created from Target JD";
  }

  function addProfileEvidenceForJdSignal(row: JdMatchRow) {
    settingsTab = "profile";
    profileLibraryCategory = row.kind === "skill" || row.kind === "preferred" ? "skills" : "work_experience";
    profileComposer = `Add confirmed evidence for this JD signal:\n${row.requirement}\n\n`;
    status = "Profile evidence prompt prepared from Target JD";
  }

  function deepDiveJdSignal(row: JdMatchRow) {
    settingsTab = "practice";
    setPracticeSessionKind("interview");
    practiceModes = ["profile_deep_dive", "correction", "scoring"];
    selectedQuestionBankKey = row.kind === "skill" ? "technical" : "profile";
    practiceQuestion = [
      `Deep-dive this JD gap into evidence I can confirm: ${row.requirement}`,
      row.gap ? `Known gap: ${row.gap}` : "",
      row.matchText ? `Existing transferable evidence: ${row.matchText}` : "",
      "Ask follow-ups that uncover context, action, tools, metric, stakeholder, source, and interview story use.",
    ].filter(Boolean).join("\n");
    practiceComposer = "";
    status = "Deep-dive prepared from Target JD gap";
  }

  function handleJdSignalAction(row: JdMatchRow) {
    if (row.recommendedAction === "add_evidence" || row.strength === "missing") {
      addProfileEvidenceForJdSignal(row);
      return;
    }
    if (row.recommendedAction === "deep_dive" || row.matchType === "transferable" || row.matchType === "weak") {
      deepDiveJdSignal(row);
      return;
    }
    practiceJdSignal(row);
  }

  function selectJdInsight(focus: JdInsightFocus) {
    jdInsightFocus = focus;
    if (focus === "skills") jdAnalysisTab = "Skills";
    if (focus === "responsibilities") jdAnalysisTab = "Responsibilities";
    if (focus === "questions") jdAnalysisTab = "Questions";
    if (focus === "fit") jdAnalysisTab = "Match Matrix";
  }

  function jdInsightTitle() {
    if (jdInsightFocus === "skills") return "Key Skills";
    if (jdInsightFocus === "responsibilities") return "Responsibilities";
    if (jdInsightFocus === "questions") return "Likely Questions";
    return "JD/Profile Fit";
  }

  function jdInsightItems(limit = 5): JdInsightItem[] {
    if (!selectedJd) return [];
    if (jdInsightFocus === "skills") {
      const matchSkills = selectedJdMatch?.matches
        .filter((match) => match.category === "skill")
        .slice(0, limit)
        .map((match) => ({
          title: match.requirement,
          meta: `${match.match_type}: ${match.gap || match.reasoning || match.recommended_action}`,
          status: match.strength,
        }));
      if (matchSkills?.length) return matchSkills;
      return selectedJdSkills(limit).map((skill) => ({
        title: skill,
        meta: "Needs MatchResult",
      }));
    }
    if (jdInsightFocus === "responsibilities") {
      return selectedJdRequirements(limit).map((item) => ({
        title: item,
        meta: "Extracted responsibility",
      }));
    }
    if (jdInsightFocus === "questions") {
      return selectedJdQuestions(limit).map((item) => ({
        title: item,
        meta: "Interview prep question",
      }));
    }
    return jdMatchRows(limit).map((row) => ({
      title: row.requirement,
      meta: row.matchText ? `${row.strength}: ${shortText(row.matchText, 72)}` : "Missing confirmed Profile match",
      status: row.strength,
    }));
  }

  function interviewerCards() {
    return selectedJd?.interviewer_research ?? [];
  }

  function interviewerConfidence(person = activeInterviewer()) {
    if (!person) return 0;
    if (person.risk_warning) return 35;
    if (person.public_signals.length >= 3) return 86;
    if (person.public_signals.length >= 1) return 68;
    return 42;
  }

  function interviewerSourceLabel(person = activeInterviewer()) {
    if (!person) return "No source";
    if (person.public_signals.length) return shortText(person.public_signals[0], 64);
    if (person.risk_warning) return "weak public source";
    return "public search summary";
  }

  function activeInterviewer() {
    const cards = interviewerCards();
    return cards.find((person) => person.name === selectedInterviewerName) ?? cards[0] ?? null;
  }

  function selectInterviewer(name: string) {
    selectedInterviewerName = name;
    interviewerDetailTab = "about";
  }

  function interviewerDetailLines(tab: InterviewerDetailTab) {
    const person = activeInterviewer();
    if (!person) return [];
    if (tab === "about") {
      return [
        person.role_guess ? `Role signal: ${person.role_guess}` : "",
        ...person.public_signals,
        person.risk_warning ? `Confidence note: ${person.risk_warning}` : "",
      ].filter(Boolean);
    }
    if (tab === "experience") return person.public_signals.filter((item) => /work|role|lead|engineer|manager|research|product|team|company/i.test(item));
    if (tab === "skills") return person.interview_angles.length ? person.interview_angles : person.public_signals.slice(0, 3);
    return person.public_signals.filter((item) => /school|degree|university|education|phd|master|bachelor/i.test(item));
  }

  function activePracticeItem() {
    return practicePlanForSession()[activePracticeIndex] ?? null;
  }

  function practicePlanForSession() {
    if (isCodePracticeSession()) return practicePlan.filter(isTechnicalPracticeItem);
    return practicePlan.filter((item) => !isTechnicalPracticeItem(item));
  }

  function isTechnicalPracticeItem(item: PracticePlanItem) {
    const category = item.category.toLowerCase();
    return category.includes("coding") || category.includes("technical") || category.includes("sql") || Boolean(item.starter_code.trim());
  }

  function practiceProgress() {
    const plan = practicePlanForSession();
    if (!plan.length) return "0 / 0";
    return `${Math.min(activePracticeIndex + 1, plan.length)} / ${plan.length}`;
  }

  function collapsibleLabel(open: boolean) {
    return open ? "Collapse" : "Expand";
  }

  function practiceSetupSummary() {
    const difficulty = practiceDifficultyOptions.find((item) => item.key === practiceDifficulty)?.label ?? practiceDifficulty;
    const type = practiceQuestionTypes.find((item) => item.key === practiceQuestionType)?.label ?? practiceQuestionType;
    const sources = practiceSourceFilters
      .map((key) => practiceSourceOptions.find((item) => item.key === key)?.label ?? key)
      .slice(0, 3)
      .join(", ");
    return `${difficulty} · ${isCodePracticeSession() ? "Technical Drill" : type}${sources ? ` · ${sources}` : ""}`;
  }

  function practiceSessionKindLabel() {
    return isCodePracticeSession() ? "Technical Drill" : "Interview session";
  }

  function practiceScore() {
    return practiceReview ? practiceReview.score : 0;
  }

  function practiceProgressValue() {
    const plan = practicePlanForSession();
    if (!plan.length) return 0;
    return Math.min(100, Math.round(((activePracticeIndex + 1) / plan.length) * 100));
  }

  function practiceAiSteps() {
    return [
      { label: "Plan", value: practicePlanForSession().length ? practiceProgress() : "Generate", done: Boolean(practicePlanForSession().length) },
      { label: isCodePracticeSession() ? "Problem" : "Question", value: activePracticeItem() || practiceQuestion ? "Ready" : "Waiting", done: Boolean(activePracticeItem() || practiceQuestion) },
      { label: isCodePracticeSession() ? "Code" : "Answer", value: isCodePracticeSession() ? (practiceCodeDraft.trim() ? "Drafting" : "Empty") : practiceComposer.trim() ? "Drafting" : "Empty", done: isCodePracticeSession() ? Boolean(practiceCodeDraft.trim()) : Boolean(practiceComposer.trim()) },
      { label: "Review", value: practiceReview ? `${practiceReview.score}/5` : "Pending", done: Boolean(practiceReview) },
    ];
  }

  function practiceCompletedCount() {
    const plan = practicePlanForSession();
    return plan.length ? Math.min(activePracticeIndex + 1, plan.length) : 0;
  }

  function practiceQuestionTotal() {
    return practicePlanForSession().length;
  }

  function practiceWordCount() {
    const text = practiceComposer.trim();
    return text ? text.split(/\s+/).length : 0;
  }

  function latestCandidateTranscript() {
    return [...transcriptEvents].reverse().find((event) => event.source === "mic_input" && event.text.trim())?.text ?? "";
  }

  async function useLatestVoiceAnswer() {
    const latest = latestCandidateTranscript();
    if (latest) {
      practiceComposer = latest;
      practiceAnswerMode = "text";
      return;
    }
    status = "No mic transcript yet. Start Me capture and answer out loud first.";
  }

  function practiceCategoryLabel(value = activePracticeItem()?.category ?? (practiceQuestion ? "custom" : "not_started")) {
    return value
      .split(/[_\s-]+/)
      .filter(Boolean)
      .map((part) => `${part.slice(0, 1).toUpperCase()}${part.slice(1)}`)
      .join(" ");
  }

  function practiceModeIcon(mode: PracticeMode | "code") {
    if (mode === "mock_interview") return "M";
    if (mode === "profile_deep_dive") return "D";
    if (mode === "correction") return "F";
    if (mode === "scoring") return "S";
    return "C";
  }

  function practiceModeTone(mode: PracticeMode | "code"): UiTone {
    if (mode === "mock_interview") return "violet";
    if (mode === "profile_deep_dive") return "blue";
    if (mode === "correction") return "amber";
    if (mode === "scoring") return "green";
    return "cyan";
  }

  function questionBankIcon(label: string) {
    return label
      .split(/\s+/)
      .map((word) => word.slice(0, 1))
      .join("")
      .slice(0, 2);
  }

  function questionBankCount(key: string) {
    return selectedQuestionBankExamples(key, 20).length;
  }

  function savedPracticeQuestionsForBank(key: string, limit = 4) {
    return practiceQuestions
      .filter((item) => {
        const type = item.type.toLowerCase();
        const text = `${item.text} ${item.goal}`.toLowerCase();
        if (key === "behavioral") return type.includes("behavior") || text.includes("behavior") || text.includes("story");
        if (key === "technical") return type.includes("technical") || text.includes("technical") || selectedJdSkills(12).some((skill) => text.includes(skill.toLowerCase()));
        if (key === "coding") return type.includes("coding") || text.includes("code") || text.includes("algorithm");
        if (key === "case") return type.includes("case") || text.includes("approach") || text.includes("scenario");
        if (key === "company") return type.includes("company") || type.includes("jd") || Boolean(item.jd_id && selectedJd?.jd_id === item.jd_id);
        if (key === "profile") return type.includes("profile") || item.source === "profile";
        return key === "followup" && type.includes("follow");
      })
      .slice(0, limit);
  }

  function generatedQuestionExamplesForBank(key: string, limit = 4) {
    if (key === "behavioral") return profileItems("behavioral_stories").slice(0, limit).map((item) => `Practice story: ${item}`);
    if (key === "technical") return selectedJdSkills(limit).map((skill) => `Explain your experience with ${skill}.`);
    if (key === "coding") {
      const planned = practicePlan.filter(isTechnicalPracticeItem).map((item) => item.question);
      return (planned.length ? planned : fallbackCodingQuestions()).slice(0, limit);
    }
    if (key === "case") return selectedJdRequirements(limit).map((item) => `How would you approach this responsibility: ${item}?`);
    if (key === "company") return selectedJdQuestions(limit);
    if (key === "profile") return selectedProfileFacts(limit).map((item) => `Turn this into an answer: ${item.title}`);
    if (key === "followup") return [...(practiceReview?.follow_up_questions ?? []), ...(sessionSummary?.follow_up_prep ?? [])].slice(0, limit);
    return [];
  }

  function fallbackCodingQuestions() {
    return [
      "Two Sum: Given nums and target, return the two indices that add up to target.",
      "Merge Intervals: Merge all overlapping intervals and return the compact list.",
      "Group Anagrams: Group words that contain the same letters.",
      "Longest Substring Without Repeating Characters: Return the longest unique-window length.",
    ];
  }

  function practiceSourceCount(key: string) {
    if (key === "position") return selectedJdQuestions().length + selectedJdRequirements().length;
    if (key === "profile") return profileFactTotal();
    if (key === "behavioral") return profileItems("behavioral_stories").length + reviewRows().length;
    if (key === "technical") return selectedJdSkills().length + profileItems("skills").length;
    if (key === "company") return selectedJdQuestions().length;
    if (key === "coding") return Math.max(practicePlan.filter(isTechnicalPracticeItem).length, fallbackCodingQuestions().length);
    return 0;
  }

  async function buildPracticePlanForType(key: string) {
    selectedQuestionBankKey = key;
    practiceQuestionType =
      key === "profile" ? "all" : key === "followup" ? "all" : key === "company" ? "company" : key === "coding" ? "coding" : key;
    if (key === "coding") {
      setPracticeSessionKind("code");
      if (!practiceSourceFilters.includes("coding")) practiceSourceFilters = [...practiceSourceFilters, "coding"];
    } else if (isCodePracticeSession()) {
      setPracticeSessionKind("interview");
      practiceQuestionType = key === "profile" || key === "followup" ? "all" : key === "company" ? "company" : key;
    }
    if (key === "profile" && !practiceSourceFilters.includes("profile")) {
      practiceSourceFilters = [...practiceSourceFilters, "profile"];
    }
    await buildPracticePlan();
  }

  function selectQuestionBank(key: string) {
    selectedQuestionBankKey = key;
    if (key === "coding") {
      setPracticeSessionKind("code");
    } else if (isCodePracticeSession()) {
      setPracticeSessionKind("interview");
    }
  }

  function selectedQuestionBankItem() {
    return questionBankItems.find((item) => item.key === selectedQuestionBankKey) ?? questionBankItems[0];
  }

  function selectedQuestionBankExamples(key = selectedQuestionBankKey, limit = 4) {
    const saved = savedPracticeQuestionsForBank(key, limit).map((item) => item.text);
    const generated = generatedQuestionExamplesForBank(key, limit);
    return [...saved, ...generated].filter((item, index, list) => item && list.indexOf(item) === index).slice(0, limit);
  }

  function selectedQuestionBankSavedRecords(key = selectedQuestionBankKey, limit = 4) {
    return savedPracticeQuestionsForBank(key, limit);
  }

  function selectedQuestionBankDescription() {
    const key = selectedQuestionBankKey;
    if (key === "behavioral") return "Questions grounded in confirmed stories, leadership examples, and prior review gaps.";
    if (key === "technical") return "Role-specific technical prompts from JD skills and Profile skill evidence.";
    if (key === "coding") return "Coding drills using the code review flow and selected role signals.";
    if (key === "case") return "Scenario questions based on responsibilities and product/business tradeoffs.";
    if (key === "company") return "Company-fit prompts from the selected JD, research notes, and interview focus.";
    if (key === "profile") return "Deep-dive prompts that turn Profile facts into interview-ready stories.";
    if (key === "followup") return "Follow-ups produced by real practice reviews or live session summaries.";
    return "Select a question category to inspect available data and generate a focused plan.";
  }

  function codingPromptConstraints() {
    return activePracticeItem()?.constraints?.length
      ? activePracticeItem()!.constraints
      : ["State assumptions before coding.", "Explain time and space complexity.", "Cover empty input and duplicate-value edge cases."];
  }

  function codingPromptExamples() {
    return activePracticeItem()?.examples?.length
      ? activePracticeItem()!.examples
      : ["Example: describe input, expected output, and why the result is valid."];
  }

  function codingPromptHints() {
    return activePracticeItem()?.hints?.length
      ? activePracticeItem()!.hints
      : ["Start with a brute-force baseline, then improve it.", "Name the data structure that removes repeated work."];
  }

  function practiceConnectionSuggestions() {
    const tones: UiTone[] = ["violet", "cyan", "green"];
    const facts = selectedProfileFacts(3).map((item, index) => ({
      title: shortText(item.title, 58),
      meta: item.meta,
      tone: tones[index] ?? "violet",
      candidate: "",
    }));
    if (facts.length) return facts;

    const skills = selectedJdSkills(3).map((skill, index) => ({
      title: skill,
      meta: "Target JD skill",
      tone: tones[index] ?? "cyan",
      candidate: "",
    }));
    if (skills.length) return skills;

    return [];
  }

  function reviewScore() {
    if (latestReview()) return latestReview()?.score ?? 0;
    return 0;
  }

  function reviewQuestions() {
    return filteredReviewRows().map((row) => row.question);
  }

  function latestReview() {
    return sessionReviews[sessionReviews.length - 1]?.review ?? practiceReview;
  }

  function reviewAverageScore() {
    const scored = reviewRows().filter((row) => row.score !== null).map((row) => row.score as number);
    if (!scored.length) return null;
    return Math.round((scored.reduce((sum, score) => sum + score, 0) / scored.length) * 10) / 10;
  }

  function reviewReadinessScore() {
    const average = reviewAverageScore();
    return average === null ? null : Math.round((average / 5) * 100);
  }

  function reviewRows(): ReviewRow[] {
    const rows: ReviewRow[] = sessionReviews
      .map((item, index) => {
        const source: ReviewRow["source"] = item.source === "code" ? "code" : item.source === "session" ? "session" : item.source === "profile" ? "profile" : "practice";
        const review = item.review;
        return {
          id: `review-${index}-${textFingerprint(`${item.question}-${item.created_at ?? ""}`)}`,
          question: cleanReviewQuestion(item.question),
          score: review.score,
          band: reviewBand(review.score),
          answerText: item.answer ?? "",
          source,
          review,
          createdAt: item.created_at,
          reviewIndex: index,
          jdId: item.jd_id,
          needsEvidence: Boolean(review.risk_warning || review.unsupported_claims?.length || !review.context_refs?.length),
        };
      })
      .filter((row) => row.question.trim())
      .reverse();

    const reviewedFingerprints = new Set(rows.map((row) => textFingerprint(`${row.question}\n${row.answerText}`)));

    for (const [index, item] of sessionAnswers.entries()) {
      const answerText = item.answer.short_answer ?? "";
      const key = textFingerprint(`${item.question}\n${answerText}`);
      if (!item.question.trim() || reviewedFingerprints.has(key)) continue;
      rows.push({
        id: `answer-${index}-${textFingerprint(item.question)}`,
        question: item.question,
        score: null,
        band: "unreviewed",
        answerText,
        source: "session",
        answerIndex: index,
        needsEvidence: true,
      });
    }

    const sessionQuestions = (sessionSummary?.interviewer_questions ?? []).filter(Boolean);
    for (const [index, question] of sessionQuestions.entries()) {
      if (!rows.some((row) => normalizeTranscriptText(row.question) === normalizeTranscriptText(question))) {
        rows.push({
          id: `transcript-${index}-${textFingerprint(question)}`,
          question,
          score: null,
          band: "unreviewed",
          answerText: "",
          source: "session",
          needsEvidence: true,
        });
      }
    }
    return rows.slice(0, 16);
  }

  function filteredReviewRows() {
    return reviewRowsForFilter(reviewFilter);
  }

  function reviewRowsForFilter(filter: ReviewFilter) {
    const rows = reviewRows();
    if (filter === "all") return rows;
    if (filter === "interview") return rows.filter((row) => row.source === "session");
    if (filter === "practice") return rows.filter((row) => row.source === "practice");
    if (filter === "code") return rows.filter((row) => row.source === "code");
    if (filter === "prep") return rows.filter((row) => row.source === "profile");
    if (filter === "reviewed") return rows.filter((row) => row.score !== null);
    if (filter === "unreviewed") return rows.filter((row) => row.score === null);
    if (filter === "evidence") return rows.filter((row) => row.needsEvidence);
    return rows.filter((row) => row.band === filter);
  }

  function reviewFilterOptions(): Array<{ key: ReviewFilter; label: string }> {
    return [
      { key: "all", label: "All" },
      { key: "interview", label: "Interview" },
      { key: "practice", label: "Practice" },
      { key: "code", label: "Technical" },
      { key: "prep", label: "Prep" },
      { key: "reviewed", label: "Reviewed" },
      { key: "unreviewed", label: "Needs review" },
      { key: "evidence", label: "Needs evidence" },
      { key: "strong", label: "Strong" },
      { key: "medium", label: "Medium" },
      { key: "weak", label: "Weak" },
    ];
  }

  function reviewFilterLabel(filter: ReviewFilter) {
    return reviewFilterOptions().find((item) => item.key === filter)?.label ?? "All";
  }

  function reviewAiSteps() {
    const row = activeReviewRow();
    return [
      { label: "Collect", value: `${reviewRows().length} rows`, done: reviewRows().length > 0 },
      { label: "Scope", value: reviewFilterLabel(reviewFilter), done: reviewFilter !== "all" },
      { label: "Evidence", value: row ? `${activeReviewContextRefs().length} refs` : "No row", done: activeReviewContextRefs().length > 0 },
      { label: "Next", value: `${activeReviewSuggestions().length} actions`, done: activeReviewSuggestions().length > 0 },
    ];
  }

  function reviewThemeCoverage(skill: string) {
    const query = skill.trim().toLowerCase();
    if (!query) return 0;
    return reviewRows().filter((row) => `${row.question} ${row.answerText}`.toLowerCase().includes(query)).length;
  }

  function activeReviewTheme() {
    const skills = selectedJdSkills(8);
    if (selectedReviewTheme && skills.includes(selectedReviewTheme)) return selectedReviewTheme;
    return skills[0] ?? "";
  }

  function reviewThemeRows(skill = activeReviewTheme()) {
    const query = skill.trim().toLowerCase();
    if (!query) return [];
    return reviewRows().filter((row) => `${row.question} ${row.answerText}`.toLowerCase().includes(query));
  }

  function selectReviewTheme(skill: string) {
    selectedReviewTheme = skill;
    const [firstMatch] = reviewThemeRows(skill);
    if (firstMatch) {
      activeReviewQuestionId = firstMatch.id;
      reviewTab = "overview";
    }
  }

  function practiceReviewTheme(skill = activeReviewTheme()) {
    if (!skill) return;
    settingsTab = "practice";
    selectedQuestionBankKey = "technical";
    practiceQuestion = `Practice a concise answer that proves my experience with ${skill}.`;
  }

  function activeReviewRow() {
    const rows = filteredReviewRows();
    if (!rows.length) return null;
    return rows.find((row) => row.id === activeReviewQuestionId) ?? rows[0];
  }

  function reviewTabPanelText() {
    const row = activeReviewRow();
    if (!row) return "No review data yet. Use Practice or live capture first, then return here for categorized review.";

    const review = row.review;
    if (reviewTab === "overview") return review?.suggested_rewrite || row.answerText || "This question has transcript data but no stored answer review yet.";
    if (reviewTab === "transcript") {
      return row.answerText
        ? `Question: ${row.question}\n\nCaptured answer: ${row.answerText}`
        : "No candidate answer transcript is stored for this question yet.";
    }
    if (reviewTab === "analysis") {
      const reviewLines = review ? [
        ...(review.strengths ?? []).map((item) => `Strength: ${item}`),
        ...(review.gaps ?? []).map((item) => `Improve: ${item}`),
        ...(review.follow_up_questions ?? []).map((item) => `Follow-up: ${item}`),
      ] : [];
      return reviewLines.length ? reviewLines.join("\n") : "Run an answer review to generate AI analysis for this question.";
    }
    if (reviewTab === "answer") return row.answerText || "No candidate answer is stored for this question yet.";
    if (reviewTab === "evidence") return reviewEvidenceLines(row).join("\n");
    return review?.suggested_rewrite
      ? review.suggested_rewrite
      : "No reference rewrite is available yet. Submit a Practice answer to generate one.";
  }

  function reviewEvidenceLines(row = activeReviewRow()) {
    const review = row?.review;
    const lines = [
      ...(review?.context_refs ?? []).map((item) => `Retrieved evidence: ${item}`),
      ...(review?.unsupported_claims ?? []).map((item) => `Needs evidence: ${item}`),
      selectedJd ? `Target JD: ${selectedJd.jd.job_title || selectedJd.source_name || "Selected JD"}${selectedJd.jd.company ? ` at ${selectedJd.jd.company}` : ""}` : "",
      profileFactTotal() ? `Confirmed Profile facts available: ${profileFactTotal()}` : "",
      selectedJd ? `JD signals available: ${jdRequirementCount() + jdSkillCount() + jdQuestionCount()}` : "",
      interviewerCards().length ? `Interviewer public briefs available: ${interviewerCards().length}` : "",
      sourceDocuments.length ? `Source documents indexed: ${sourceDocuments.length}` : "",
    ].filter(Boolean);
    if (!lines.length) return ["No evidence references are available yet. Add Profile sources, a Target JD, or a reviewed Practice answer first."];
    return [
      ...lines,
      review?.context_refs?.length
        ? "These are the retrieved source chunks used by the answer review. Full claim-to-evidence mapping is still pending."
        : "No retrieved chunks were attached to this review yet. Treat concrete claims as needing confirmation.",
    ];
  }

  function selectReviewRow(row: ReviewRow) {
    activeReviewQuestionId = row.id;
  }

  function cleanReviewQuestion(question: string) {
    return question.split("\n\nPractice modes:")[0]?.trim() || question.trim();
  }

  function reviewBand(score: number): Exclude<ReviewBand, "unreviewed"> {
    if (score >= 4) return "strong";
    if (score >= 3) return "medium";
    return "weak";
  }

  function reviewBandLabel(band: ReviewBand) {
    if (band === "strong") return "Strong";
    if (band === "medium") return "Medium";
    if (band === "unreviewed") return "Needs review";
    return "Weak";
  }

  function reviewSourceLabel(row?: ReviewRow | null) {
    if (!row) return "No source";
    if (row.source === "code") return "Technical drill";
    if (row.source === "profile") return "Prep review";
    if (row.source === "practice") return "Practice review";
    return row.score === null ? "Interview transcript" : "Interview review";
  }

  function reviewSourceIcon(row?: ReviewRow | null) {
    if (!row) return "RV";
    if (row.source === "code") return "C";
    if (row.source === "profile") return "PP";
    if (row.source === "practice") return "PR";
    return "IV";
  }

  function reviewSourceTone(row?: ReviewRow | null): UiTone {
    if (!row) return "violet";
    if (row.source === "code") return "cyan";
    if (row.source === "profile") return "green";
    if (row.source === "practice") return "violet";
    return row.score === null ? "amber" : "blue";
  }

  function reviewNeedsLabel(row?: ReviewRow | null) {
    if (!row) return "Select a row";
    if (row.score === null) return row.answerText ? "Ready to review" : "Needs answer text";
    if (row.needsEvidence) return "Needs evidence";
    return "Reviewed";
  }

  function activeReviewSuggestions() {
    const review = activeReviewRow()?.review;
    return [
      ...(review?.gaps ?? []),
      ...(review?.follow_up_questions ?? []),
      ...(sessionSummary?.follow_up_prep ?? []),
    ].filter((item, index, list) => item && list.indexOf(item) === index).slice(0, 5);
  }

  function activeProfileSuggestions() {
    const review = activeReviewRow()?.review;
    return [
      ...(review?.profile_updates ?? []),
      ...(sessionSummary?.suggested_profile_updates ?? []),
    ].filter((item, index, list) => item && list.indexOf(item) === index).slice(0, 4);
  }

  function reviewActionQueue() {
    const rows = reviewRows();
    const actions: Array<{ label: string; detail: string; action: "practice" | "evidence" | "review" | "rewrite"; tone: UiTone }> = [];
    for (const row of rows) {
      if (row.score === null) actions.push({ label: "Review transcript answer", detail: shortText(row.question, 86), action: "review", tone: "amber" });
      if (row.needsEvidence) actions.push({ label: "Add evidence", detail: shortText(row.review?.unsupported_claims?.[0] || row.question, 86), action: "evidence", tone: "rose" });
      if (row.band === "weak") actions.push({ label: "Rewrite weak answer", detail: shortText(row.question, 86), action: "rewrite", tone: "violet" });
    }
    for (const match of selectedJdMatch?.matches ?? []) {
      if (match.match_type === "missing" || match.match_type === "transferable") {
        actions.push({
          label: match.recommended_action === "add_evidence" ? "Fill JD evidence gap" : "Practice JD gap",
          detail: shortText(match.gap || match.requirement, 86),
          action: match.recommended_action === "add_evidence" ? "evidence" : "practice",
          tone: match.match_type === "missing" ? "rose" : "cyan",
        });
      }
    }
    return actions.slice(0, 7);
  }

  function reviewQualityDistribution() {
    const rows = reviewRows();
    const total = Math.max(1, rows.length);
    return [
      { label: "Strong", count: rows.filter((row) => row.band === "strong").length, tone: "green" },
      { label: "Medium", count: rows.filter((row) => row.band === "medium").length, tone: "amber" },
      { label: "Weak", count: rows.filter((row) => row.band === "weak").length, tone: "rose" },
      { label: "Needs review", count: rows.filter((row) => row.band === "unreviewed").length, tone: "blue" },
    ].map((item) => ({ ...item, percent: Math.round((item.count / total) * 100) }));
  }

  function reviewTopRisks() {
    const risks = [
      ...reviewRows().flatMap((row) => row.review?.unsupported_claims ?? []).map((item) => ({ label: "Unsupported claim", detail: item, tone: "rose" as UiTone })),
      ...reviewRows().filter((row) => row.needsEvidence).map((row) => ({ label: "Evidence gap", detail: row.question, tone: "amber" as UiTone })),
      ...reviewRows().filter((row) => row.band === "weak").map((row) => ({ label: "Weak answer", detail: row.question, tone: "violet" as UiTone })),
      ...((selectedJdMatch?.matches ?? []).filter((match) => match.match_type === "missing").map((match) => ({ label: "JD gap", detail: match.gap || match.requirement, tone: "rose" as UiTone }))),
    ];
    const seen = new Set<string>();
    return risks.filter((risk) => {
      const key = `${risk.label}:${risk.detail}`.toLowerCase();
      if (!risk.detail || seen.has(key)) return false;
      seen.add(key);
      return true;
    }).slice(0, 5);
  }

  function practiceScoreBreakdown(review = practiceReview) {
    if (!review) return [];
    const score = Math.max(1, Math.min(5, review.score));
    const evidence = review.context_refs.length ? Math.min(5, score + 1) : Math.max(1, score - (review.unsupported_claims.length ? 2 : 1));
    const structure = review.suggested_rewrite ? Math.max(2, score - 1) : score;
    const specificity = review.profile_updates.length ? Math.min(5, score + 1) : Math.max(1, score - 1);
    const risk = review.unsupported_claims.length || review.risk_warning ? Math.max(1, score - 2) : score;
    return [
      { label: "Structure", value: structure },
      { label: "Evidence", value: evidence },
      { label: "Specificity", value: specificity },
      { label: "Risk control", value: risk },
    ];
  }

  function reviewJdHeatmap() {
    const matches = selectedJdMatch?.matches ?? [];
    if (!matches.length) return [];
    return matches.slice(0, 8).map((match) => {
      const reviewed = reviewRows().filter((row) => {
        const text = `${row.question} ${row.answerText}`.toLowerCase();
        return evidenceMatchScore(match.requirement, text) >= 0.18 || match.matched_evidence.some((item) => text.includes(item.toLowerCase()));
      }).length;
      return {
        requirement: match.requirement,
        status: match.match_type,
        reviewed,
        value: Math.min(100, reviewed * 25 + match.evidence_quality_score),
      };
    });
  }

  function runReviewAction(action: ReturnType<typeof reviewActionQueue>[number]) {
    if (action.action === "evidence") {
      settingsTab = "profile";
      profileComposer = `Add or confirm evidence for this review/JD gap:\n${action.detail}\n\n`;
      return;
    }
    settingsTab = "practice";
    practiceQuestion = action.detail;
    if (action.action === "rewrite") practiceModes = ["correction", "scoring"];
  }

  function activeReviewContextRefs() {
    return activeReviewRow()?.review?.context_refs ?? [];
  }

  function activeReviewUnsupportedClaims() {
    return activeReviewRow()?.review?.unsupported_claims ?? [];
  }

  function reviewFilterCount(filter: ReviewFilter) {
    return reviewRowsForFilter(filter).length;
  }

  async function reviewSelectedRow(row = activeReviewRow()) {
    if (!row || !row.answerText.trim()) return;
    busy = true;
    status = "Reviewing selected answer...";
    try {
      const review = await postJson<InterviewAnswerReviewResponse>("/interview/review-answer", {
        question: row.question,
        answer: row.answerText,
        jd_id: row.jdId ?? selectedJd?.jd_id,
        source: row.source,
        save_session: true,
      });
      practiceReview = review;
      await loadSession();
      await loadSessionSummary();
      status = "Review saved";
    } catch (error) {
      status = readableError("Could not review selected answer", error);
    } finally {
      busy = false;
    }
  }

  async function deleteReviewRow(row = activeReviewRow()) {
    if (!row || row.reviewIndex === undefined) return;
    busy = true;
    status = "Deleting review...";
    try {
      await deleteJson(`/sessions/default/reviews/${row.reviewIndex}`);
      await loadSession();
      await loadSessionSummary();
      activeReviewQuestionId = "";
      status = "Review deleted";
    } catch (error) {
      status = readableError("Could not delete review", error);
    } finally {
      busy = false;
    }
  }

  function toneClass(tone: UiTone) {
    return `tone-${tone}`;
  }

  function shortText(value: string, limit = 96) {
    const text = value.split(/\s+/).join(" ");
    return text.length > limit ? `${text.slice(0, limit - 1)}...` : text;
  }

  function saveWorkerUrl(event: Event) {
    event.preventDefault();
    localStorage.setItem("shadowtwin.workerUrl", workerUrl);
    void loadMobileInfo();
    void refreshAll();
  }

  async function loadMobileInfo() {
    try {
      mobileInfo = await getJson<MobileInfoResponse>("/mobile/info");
      mobileHint = mobileInfo.lan_urls.length ? "Phone link ready" : "Phone link uses localhost only";
    } catch {
      mobileInfo = null;
      mobileHint = "";
    }
  }

  function mobileCompanionUrl() {
    return mobileInfo?.lan_urls[0] || mobileInfo?.local_url || `${workerUrl}/mobile`;
  }

  async function copyMobileLink() {
    if (!mobileInfo) await loadMobileInfo();
    const link = mobileCompanionUrl();
    try {
      await navigator.clipboard.writeText(link);
      mobileHint = "Phone link copied";
      status = "Phone link copied";
    } catch {
      mobileHint = link;
      status = "Copy unavailable; phone link shown in tools";
    }
  }

  function buildMobileCompanionState(): MobileCompanionState {
    const answerText = visibleExplanationBlocks.length
      ? visibleExplanationBlocks.map((block) => block.value).join("\n\n")
      : visibleAnswerText;
    const questionText = latestQuestion || streamedQuestion || workspacePromptText || "";
    const chatRows = mobileChatRows(questionText, answerText);
    const mainPrivacy = overlayPrivacyStatuses.length ? privacyStatusFor("main") : null;
    const desktopVisible = mainPrivacy ? mainPrivacy.visible && !localPrivacyMode : !localPrivacyMode;
    return {
      session_id: "default",
      status: displayStatus,
      question: questionText,
      transcript: liveTranscriptText,
      translation: liveTranslationText,
      answer: answerText,
      answer_streaming: answering,
      mode: answerMode,
      merged: mobileMergedView,
      local_hidden: localPrivacyMode,
      desktop_visible: desktopVisible,
      capture_exclusion: mainPrivacy ? (mainPrivacy.captureExclusionRequested || mainPrivacy.captureExclusionApplied) : true,
      click_through: Boolean(mainPrivacy?.clickThrough),
      code_prompt: workspacePromptText || codingPromptDraft || retainedCodePrompt || codeWorkspacePromptDraft,
      code_status: codeCaptureStatusLabel,
      code_blocks: workspaceCodeBlocks.map((code): MobileCodeBlock => ({
        language: mobileCodeLanguage(code),
        code,
      })),
      messages: chatRows,
      sync_version: 0,
      updated_at: Date.now() / 1000,
    };
  }

  function mobileChatRows(questionText: string, answerText: string) {
    const now = Date.now() / 1000;
    const rows = messages.slice(-8).map((item, index) => ({
      role: item.role,
      text: item.content,
      kind: item.role === "user" ? "question" : "answer",
      timestamp: now - (messages.length - index),
    })) as MobileCompanionState["messages"];
    const normalizedQuestion = normalizeTranscriptText(questionText);
    if (questionText.trim() && !rows.some((item) => item.role === "user" && normalizeTranscriptText(item.text) === normalizedQuestion)) {
      rows.push({ role: "user", text: questionText.trim(), kind: "question", timestamp: now - 1 });
    }
    const normalizedAnswer = normalizeTranscriptText(answerText);
    if (answerText.trim() && !rows.some((item) => item.role === "assistant" && normalizeTranscriptText(item.text) === normalizedAnswer)) {
      rows.push({ role: "assistant", text: answerText.trim(), kind: answerMode === "code" ? "code" : "answer", timestamp: now });
    }
    return rows.slice(-10);
  }

  function mobileCodeLanguage(code: string) {
    const fromPrompt = extractRequiredCodingSignature(workspacePromptText || codingPromptDraft || retainedCodePrompt || codeWorkspacePromptDraft)?.language;
    if (fromPrompt) return fromPrompt;
    if (/^\s*(class\s+Solution|def\s+|from\s+collections|import\s+)/m.test(code)) return "python";
    if (/^\s*(function|const|let|var)\s+/m.test(code)) return "javascript";
    if (/\bpublic\s+class\b|\bpublic\s+\w+/.test(code)) return "java";
    if (/#include|std::|vector<|int\s+main\s*\(/.test(code)) return "cpp";
    if (/\bSELECT\b|\bFROM\b/i.test(code)) return "sql";
    return "code";
  }

  async function publishMobileCompanionState(force = false) {
    if (mobilePublishInFlight) return;
    const statePayload = buildMobileCompanionState();
    const key = JSON.stringify({ ...statePayload, updated_at: 0 });
    const now = Date.now();
    if (!force && key === lastMobileStateKey && now - lastMobileStatePublishedAt < 2200) return;
    mobilePublishInFlight = true;
    try {
      await postJson<MobileCompanionState>("/mobile/state", statePayload);
      lastMobileStateKey = key;
      lastMobileStatePublishedAt = now;
    } catch {
      // The worker may still be starting; mobile sync is opportunistic.
    } finally {
      mobilePublishInFlight = false;
    }
  }

  async function drainMobileActions() {
    if (mobileActionPollInFlight) return;
    mobileActionPollInFlight = true;
    try {
      const response = await getJson<MobileActionDrainResponse>("/mobile/actions");
      for (const action of response.actions) {
        await handleMobileAction(action);
      }
    } catch {
      // Keep the overlay fast even if the phone companion is not connected.
    } finally {
      mobileActionPollInFlight = false;
    }
  }

  async function handleMobileAction(envelope: MobileActionEnvelope) {
    const action = envelope.action;
    if (action.type === "send_prompt") {
      const text = (action.text || "").trim();
      if (text) await runOverlayPrompt(text, { source: "manual" });
    } else if (action.type === "analyze_screen") {
      manualPromptDraft = (action.text || "").trim();
      await analyzeScreenPrompt();
    } else if (action.type === "open_code") {
      await openCodeWorkspaceFromButton();
    } else if (action.type === "set_merge") {
      mobileMergedView = Boolean(action.value);
      await publishMobileCompanionState(true);
    } else if (action.type === "hide_desktop") {
      await setLocalPrivacyMode(true);
    } else if (action.type === "show_desktop") {
      await setLocalPrivacyMode(false);
    } else if (action.type === "hide_overlay") {
      await setLocalPrivacyMode(true);
    } else if (action.type === "show_overlay") {
      await setLocalPrivacyMode(false);
    } else if (action.type === "enable_capture_exclusion") {
      await setCaptureExclusionFor("main", true);
      await publishMobileCompanionState(true);
    } else if (action.type === "disable_capture_exclusion") {
      await setCaptureExclusionFor("main", false);
      await publishMobileCompanionState(true);
    } else if (action.type === "toggle_click_through") {
      const nextClickThrough = action.value ?? !privacyStatusFor("main").clickThrough;
      await setOverlayClickThroughFor("main", nextClickThrough);
      await publishMobileCompanionState(true);
    } else if (action.type === "open_privacy_test") {
      await openPrivacyTestWindow("protected");
      await publishMobileCompanionState(true);
    } else if (action.type === "clear") {
      cancelActiveAnswer("Cleared from phone");
      streamedAnswer = "";
      streamedQuestion = "";
      manualPromptHint = "Cleared from phone.";
      await publishMobileCompanionState(true);
    }
  }

  async function setLocalPrivacyMode(hidden: boolean) {
    localPrivacyMode = hidden;
    try {
      await invoke("set_local_privacy_mode", { hidden });
      status = hidden ? "Desktop window hidden for phone control" : "Desktop window restored";
    } catch (error) {
      status = readableError(hidden ? "Could not hide desktop window" : "Could not restore desktop window", error);
    } finally {
      await publishMobileCompanionState(true);
    }
  }

  const privacyTargetOrder: OverlayPrivacyTarget[] = ["main", "code-overlay", "privacy-test-overlay", "privacy-test-normal"];

  function privacyStatusFor(target: OverlayPrivacyTarget): OverlayPrivacyStatus {
    return overlayPrivacyStatuses.find((item) => item.target === target) ?? {
      target,
      visible: false,
      captureExclusionRequested: target !== "privacy-test-normal",
      captureExclusionApplied: false,
      affinity: null,
      clickThrough: false,
      hwnd: null,
      error: null,
    };
  }

  function mergeOverlayPrivacyStatus(next: OverlayPrivacyStatus) {
    const keyed = new Map<string, OverlayPrivacyStatus>();
    for (const item of overlayPrivacyStatuses) keyed.set(item.target, item);
    keyed.set(next.target, next);
    const ordered = privacyTargetOrder
      .map((target) => keyed.get(target))
      .filter((item): item is OverlayPrivacyStatus => Boolean(item));
    const extras = [...keyed.values()].filter((item) => !privacyTargetOrder.includes(item.target as OverlayPrivacyTarget));
    overlayPrivacyStatuses = [...ordered, ...extras];
  }

  function pushOverlayPrivacyLog(message: string) {
    const timestamp = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
    overlayPrivacyLogs = [`${timestamp}: ${message}`, ...overlayPrivacyLogs].slice(0, 40);
  }

  async function refreshOverlayPrivacyStatus() {
    try {
      const report = await invoke<OverlayPrivacyReport>("get_overlay_privacy_status");
      overlayPrivacyStatuses = report.statuses;
      overlayPrivacyLogs = [...(report.logs || [])].reverse();
    } catch (error) {
      pushOverlayPrivacyLog(readableError("Could not read overlay privacy status", error));
    }
  }

  async function openPrivacyTestWindow(kind: "normal" | "protected") {
    overlayPrivacyBusy = true;
    try {
      const next = await invoke<OverlayPrivacyStatus>("open_privacy_test_window", { kind });
      mergeOverlayPrivacyStatus(next);
      pushOverlayPrivacyLog(`${kind === "protected" ? "Protected overlay" : "Normal window"} opened`);
      await refreshOverlayPrivacyStatus();
    } catch (error) {
      pushOverlayPrivacyLog(readableError("Could not open privacy test window", error));
    } finally {
      overlayPrivacyBusy = false;
    }
  }

  async function setCaptureExclusionFor(target: OverlayPrivacyTarget, enabled: boolean) {
    overlayPrivacyBusy = true;
    try {
      const next = await invoke<OverlayPrivacyStatus>("set_capture_exclusion", { target, enabled });
      mergeOverlayPrivacyStatus(next);
      pushOverlayPrivacyLog(`${target}: capture exclusion ${enabled ? "enabled" : "disabled"}${next.error ? ` (${next.error})` : ""}`);
      await refreshOverlayPrivacyStatus();
    } catch (error) {
      pushOverlayPrivacyLog(readableError("Could not change capture exclusion", error));
    } finally {
      overlayPrivacyBusy = false;
    }
  }

  async function setOverlayVisibleFor(target: OverlayPrivacyTarget, visible: boolean) {
    overlayPrivacyBusy = true;
    try {
      const next = await invoke<OverlayPrivacyStatus>("set_overlay_visible", { target, visible });
      mergeOverlayPrivacyStatus(next);
      pushOverlayPrivacyLog(`${target}: ${visible ? "shown" : "hidden"}${next.error ? ` (${next.error})` : ""}`);
      await refreshOverlayPrivacyStatus();
    } catch (error) {
      pushOverlayPrivacyLog(readableError(visible ? "Could not show overlay" : "Could not hide overlay", error));
    } finally {
      overlayPrivacyBusy = false;
    }
  }

  async function setOverlayClickThroughFor(target: OverlayPrivacyTarget, enabled: boolean) {
    overlayPrivacyBusy = true;
    try {
      const next = await invoke<OverlayPrivacyStatus>("set_overlay_click_through", { target, enabled });
      mergeOverlayPrivacyStatus(next);
      pushOverlayPrivacyLog(`${target}: click-through ${enabled ? "enabled" : "disabled"}${next.error ? ` (${next.error})` : ""}`);
      await refreshOverlayPrivacyStatus();
    } catch (error) {
      pushOverlayPrivacyLog(readableError("Could not change click-through", error));
    } finally {
      overlayPrivacyBusy = false;
    }
  }

  function overlayTargetLabel(target: string) {
    if (target === "main") return "Interview Overlay";
    if (target === "code-overlay") return "Code Overlay";
    if (target === "privacy-test-overlay") return "Protected Test";
    if (target === "privacy-test-normal") return "Normal Test";
    return target;
  }

  function captureStatusLabel(item: OverlayPrivacyStatus) {
    if (item.captureExclusionApplied) return "Excluded";
    if (item.captureExclusionRequested) return item.error ? "Failed" : "Requested";
    return "Off";
  }

  function affinityLabel(item: OverlayPrivacyStatus) {
    return typeof item.affinity === "number" ? `0x${item.affinity.toString(16)}` : "n/a";
  }

  async function getJson<T>(path: string): Promise<T> {
    const response = await fetch(`${workerUrl}${path}`);
    if (!response.ok) throw new Error(await response.text());
    return (await response.json()) as T;
  }

  async function postJson<T>(path: string, payload: unknown, signal?: AbortSignal): Promise<T> {
    const response = await fetch(`${workerUrl}${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      signal,
    });
    if (!response.ok) throw new Error(await response.text());
    return (await response.json()) as T;
  }

  async function streamChatAnswer(payload: unknown, signal?: AbortSignal): Promise<{ message: string }> {
    const response = await fetch(`${workerUrl}/chat/stream`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      signal,
    });
    if (!response.ok || !response.body) throw new Error(await response.text());

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let finalText = "";
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split("\n");
      buffer = lines.pop() ?? "";
      for (const line of lines) {
        if (!line.trim()) continue;
        const event = JSON.parse(line) as { type: string; text: string };
        if (event.type === "chunk") {
          streamedAnswer += event.text;
          finalText += event.text;
          if (overlayCodeSession) queueCodeWorkspacePublish("Streaming code answer");
          void publishMobileCompanionState();
        } else if (event.type === "done") {
          finalText = event.text || finalText;
          streamedAnswer = finalText;
          if (overlayCodeSession) {
            clearCodeWorkspacePublishTimer();
            publishCodeWorkspaceSnapshot("Code answer ready");
          }
          void publishMobileCompanionState(true);
        } else if (event.type === "error") {
          throw new Error(event.text);
        }
      }
    }
    if (buffer.trim()) {
      const event = JSON.parse(buffer) as { type: string; text: string };
      if (event.type === "done") finalText = event.text || finalText;
    }
    return { message: finalText.trim() || streamedAnswer.trim() };
  }

  async function patchJson<T>(path: string, payload: unknown): Promise<T> {
    const response = await fetch(`${workerUrl}${path}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!response.ok) throw new Error(await response.text());
    return (await response.json()) as T;
  }

  async function deleteJson<T = { ok: boolean }>(path: string): Promise<T> {
    const response = await fetch(`${workerUrl}${path}`, { method: "DELETE" });
    if (!response.ok) throw new Error(await response.text());
    return (await response.json()) as T;
  }

  function readableError(prefix: string, error: unknown) {
    return `${prefix}: ${error instanceof Error ? error.message : String(error)}`;
  }

  function looksLikeCode(text: string) {
    return /```|\bfunction\s+[A-Za-z_][A-Za-z0-9_]*\s*\(|\bclass\s+[A-Za-z_][A-Za-z0-9_]*\b|\bdef\s+[A-Za-z_][A-Za-z0-9_]*\s*\(|SELECT\s+\w+|for\s*\(|while\s*\(|=>|#include|public\s+static|vector<|stdin|stdout|leetcode|lintcode|hackerrank|codesignal|codility|codeforces|atcoder|online judge|代码|算法/i.test(text);
  }

  function answerBlocks(text: string): AnswerBlock[] {
    if (!text.trim()) return [];
    const parts = text.split(/```(?:[a-zA-Z0-9_-]+)?\n?/);
    if (parts.length === 1) return [{ type: "text", value: text.trim() }];
    return parts
      .map((value, index): AnswerBlock => ({ type: index % 2 === 0 ? "text" : "code", value: value.trim() }))
      .filter((part) => part.value);
  }

  function selectPrimaryCodeBlocks(blocks: string[], prompt = "") {
    const normalized = blocks
      .map((block) => normalizeCodeBlock(block))
      .filter(Boolean);
    const unique = Array.from(new Map(normalized.map((block) => [normalizeTranscriptText(block), block])).values());
    if (!unique.length) return [];
    const best = unique
      .map((block, index) => ({ block, index, score: codeBlockScore(block, prompt) }))
      .sort((a, b) => b.score - a.score || a.index - b.index)[0]?.block;
    return best ? [enforceRequiredCodeSignature(best, prompt)] : [];
  }

  function normalizeCodeBlock(code: string) {
    const clean = code
      .replace(/\r/g, "\n")
      .replace(/\u00a0/g, " ")
      .replace(/[ \t]+$/gm, "")
      .replace(/\n{3,}/g, "\n\n")
      .trim();
    const lines = clean.split("\n");
    if (lines.length > 1 && /^(python|py|javascript|js|typescript|ts|java|cpp|c\+\+|csharp|cs|sql|rust|go)$/i.test(lines[0].trim())) {
      return formatCompactCodeBlock(lines.slice(1).join("\n").trim());
    }
    return formatCompactCodeBlock(clean);
  }

  function extractRequiredCodingSignature(text: string): CodingSignature | null {
    const clean = sanitizeCodingPromptForAnswer(text).replace(/[ \t]{2,}/g, " ");
    if (!clean) return null;
    const pythonClassMatch = /class\s+Solution(?:\([^)]*\))?\s*:\s*(?:\n\s*|\s+)(def\s+[A-Za-z_][A-Za-z0-9_]*\s*\([^)]*\)\s*(?:->\s*[^:\n]+)?\s*:)/i.exec(clean);
    if (pythonClassMatch?.[1]) {
      return buildPythonSignature(pythonClassMatch[1], "class Solution");
    }
    const pythonDefs = [...clean.matchAll(/\bdef\s+[A-Za-z_][A-Za-z0-9_]*\s*\([^)]*\)\s*(?:->\s*[^:\n]+)?\s*:/gi)]
      .map((match) => buildPythonSignature(match[0], /\bclass\s+Solution\b/i.test(clean) ? "class Solution" : undefined))
      .filter((item): item is CodingSignature => Boolean(item));
    const selfMethod = pythonDefs.find((item) => item.params[0] === "self");
    if (selfMethod) return selfMethod;
    if (pythonDefs[0]) return pythonDefs[0];
    const driverCall = /\bSolution\(\)\.([A-Za-z_][A-Za-z0-9_]*)\s*\(([^)]*)\)/i.exec(clean);
    if (driverCall?.[1]) {
      const args = splitSignatureParams(driverCall[2] || "").map((arg, index) => paramNameFromSignature(arg) || `param_${index + 1}`);
      return {
        language: "python",
        signature: `def ${driverCall[1]}(self${args.length ? `, ${args.join(", ")}` : ""}):`,
        name: driverCall[1],
        params: ["self", ...args],
        wrapper: "class Solution",
      };
    }

    const jsAssigned = /\b(?:var|let|const)\s+([A-Za-z_][A-Za-z0-9_]*)\s*=\s*function\s*\(([^)]*)\)/i.exec(clean);
    if (jsAssigned?.[1]) {
      return { language: "javascript", signature: `var ${jsAssigned[1]} = function(${jsAssigned[2].trim()})`, name: jsAssigned[1], params: splitSignatureParams(jsAssigned[2]).map(paramNameFromSignature).filter(Boolean) };
    }
    const jsFunction = /\bfunction\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(([^)]*)\)/i.exec(clean);
    if (jsFunction?.[1]) {
      return { language: "javascript", signature: `function ${jsFunction[1]}(${jsFunction[2].trim()})`, name: jsFunction[1], params: splitSignatureParams(jsFunction[2]).map(paramNameFromSignature).filter(Boolean) };
    }
    const javaMethod = /\b((?:public|private|protected)?\s*(?:static\s+)?(?:int|long|double|float|boolean|String|void|List<[^>]+>|Map<[^>]+>|[A-Z][A-Za-z0-9_<>, ?]+)\s+([A-Za-z_][A-Za-z0-9_]*)\s*\([^)]*\))\s*\{/i.exec(clean);
    if (javaMethod?.[1] && javaMethod[2] && !/^main$/i.test(javaMethod[2])) {
      return { language: "java", signature: javaMethod[1].replace(/\s+/g, " ").trim(), name: javaMethod[2], params: splitSignatureParams(javaMethod[1].replace(/^.*?\((.*)\).*$/, "$1")).map(paramNameFromSignature).filter(Boolean) };
    }
    const cppMethod = /\b((?:int|long|double|float|bool|void|string|vector<[^>]+>|[A-Za-z_][A-Za-z0-9_:<>]+)\s+([A-Za-z_][A-Za-z0-9_]*)\s*\([^)]*\))\s*(?:const\s*)?\{/i.exec(clean);
    if (cppMethod?.[1] && cppMethod[2] && !/^main$/i.test(cppMethod[2])) {
      return { language: "cpp", signature: cppMethod[1].replace(/\s+/g, " ").trim(), name: cppMethod[2], params: splitSignatureParams(cppMethod[1].replace(/^.*?\((.*)\).*$/, "$1")).map(paramNameFromSignature).filter(Boolean) };
    }
    return null;
  }

  function buildPythonSignature(rawSignature: string, wrapper?: "class Solution"): CodingSignature | null {
    const signature = rawSignature.replace(/\s+/g, " ").replace(/\s+:/g, ":").trim();
    const match = /^def\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(([^)]*)\)\s*(?:->\s*[^:]+)?\s*:$/.exec(signature);
    if (!match?.[1]) return null;
    return {
      language: "python",
      signature,
      name: match[1],
      params: splitSignatureParams(match[2] || "").map(paramNameFromSignature).filter(Boolean),
      wrapper,
    };
  }

  function splitSignatureParams(params: string) {
    const result: string[] = [];
    let depth = 0;
    let current = "";
    for (const char of params) {
      if (char === "," && depth === 0) {
        if (current.trim()) result.push(current.trim());
        current = "";
        continue;
      }
      current += char;
      if ("([{<".includes(char)) depth += 1;
      if (")]}>".includes(char)) depth = Math.max(0, depth - 1);
    }
    if (current.trim()) result.push(current.trim());
    return result;
  }

  function paramNameFromSignature(param: string) {
    const clean = param.trim().replace(/=.*/, "").replace(/^\*+/, "").trim();
    if (!clean) return "";
    const colonName = /^([A-Za-z_][A-Za-z0-9_]*)\s*:/.exec(clean);
    if (colonName?.[1]) return colonName[1];
    const parts = clean.split(/\s+/);
    const last = parts.at(-1)?.replace(/[&*]/g, "").trim() ?? "";
    return /^[A-Za-z_][A-Za-z0-9_]*$/.test(last) ? last : "";
  }

  function enforceRequiredCodeSignature(code: string, prompt = "") {
    const signature = extractRequiredCodingSignature(prompt);
    if (!signature || signature.language !== "python") return code;
    return enforcePythonRequiredSignature(code, signature);
  }

  function enforcePythonRequiredSignature(code: string, signature: CodingSignature) {
    const clean = code.trim();
    const methodMatch = /^(\s*)def\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(([^)]*)\)\s*(?:->\s*[^:\n]+)?\s*:/m.exec(clean);
    if (!methodMatch) return clean;
    const requiredLine = signature.signature;
    const existingParams = splitSignatureParams(methodMatch[3] || "").map(paramNameFromSignature).filter(Boolean);
    let next = clean;
    if (signature.wrapper === "class Solution" && !/\bclass\s+Solution\b/.test(next)) {
      next = next.replace(methodMatch[0], requiredLine);
      next = indentPythonBlock(next, 1);
      next = `class Solution:\n${next}`;
    } else {
      const indentText = methodMatch[1] || (signature.wrapper === "class Solution" ? "    " : "");
      next = next.replace(methodMatch[0], `${indentText}${requiredLine}`);
    }
    return renamePythonParamsInBody(next, existingParams, signature.params);
  }

  function indentPythonBlock(code: string, level: number) {
    const prefix = indent(level);
    return code.split("\n").map((line) => (line.trim() ? `${prefix}${line}` : line)).join("\n");
  }

  function renamePythonParamsInBody(code: string, existingParams: string[], requiredParams: string[]) {
    const existingUserParams = existingParams.filter((param) => param !== "self");
    const requiredUserParams = requiredParams.filter((param) => param !== "self");
    if (!existingUserParams.length || existingUserParams.length !== requiredUserParams.length) return code;
    let next = code;
    existingUserParams.forEach((from, index) => {
      const to = requiredUserParams[index];
      if (!from || !to || from === to || from.length < 2) return;
      next = next.replace(new RegExp(`\\b${escapeRegExp(from)}\\b`, "g"), to);
    });
    return next;
  }

  function escapeRegExp(value: string) {
    return value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  }

  function formatCompactCodeBlock(code: string) {
    const clean = code.trim();
    if (!clean) return "";
    if (clean.includes("\n")) return clean;
    if (looksLikeCompactPythonCode(clean)) return formatCompactPythonCode(clean);
    if (looksLikeCompactJavaScriptCode(clean)) return formatCompactJavaScriptCode(clean);
    return clean;
  }

  function looksLikeCompactPythonCode(code: string) {
    return (
      /\bdef\s+[A-Za-z_][A-Za-z0-9_]*\s*\([^)]*\)\s*:/.test(code)
      || /^\s*[A-Za-z_][A-Za-z0-9_]*\s*\([^)]*\)\s*:\s+/.test(code)
      || /\bclass\s+[A-Za-z_][A-Za-z0-9_]*\s*:/.test(code)
      || /\b(?:for|if|while|with|elif|else|try|except|finally)\b[^:]*:\s+\S/.test(code)
    ) && /\b(return|for|if|while|print|raise|break|continue|pass|def|class)\b/.test(code);
  }

  function formatCompactPythonCode(code: string) {
    let clean = code.replace(/\s+/g, " ").trim();
    if (/^[A-Za-z_][A-Za-z0-9_]*\s*\([^)]*\)\s*:\s+/.test(clean) && !/^(if|for|while|with|def|class|try|except|elif|else)\b/.test(clean)) {
      clean = `def ${clean}`;
    }
    const classMatch = /^class\s+([A-Za-z_][A-Za-z0-9_]*(?:\([^)]*\))?)\s*:\s*(.+)$/.exec(clean);
    if (classMatch?.[1] && classMatch[2]) {
      return [`class ${classMatch[1]}:`, ...formatPythonInlineStatements(classMatch[2], 1)].join("\n");
    }
    return formatPythonInlineStatements(clean, 0).join("\n");
  }

  function formatPythonInlineStatements(text: string, indentLevel: number): string[] {
    const clean = text.replace(/\s*;\s*/g, "; ").trim();
    const defMatch = /^def\s+([A-Za-z_][A-Za-z0-9_]*\s*\([^)]*\))\s*:\s*(.+)$/.exec(clean);
    if (defMatch?.[1] && defMatch[2]) {
      return [`${indent(indentLevel)}def ${defMatch[1]}:`, ...formatPythonInlineStatements(defMatch[2], indentLevel + 1)];
    }
    const blockMatch = /^((?:for|if|while|with|elif|else|try|except|finally)\b.*?:)\s+(.+)$/.exec(clean);
    if (blockMatch?.[1] && blockMatch[2]) {
      return [`${indent(indentLevel)}${blockMatch[1]}`, ...formatPythonInlineStatements(blockMatch[2], indentLevel + 1)];
    }
    return splitPythonInlineStatements(clean).flatMap((statement) => {
      const nested = /^((?:for|if|while|with|elif|else|try|except|finally)\b.*?:)\s+(.+)$/.exec(statement);
      if (nested?.[1] && nested[2]) {
        return [`${indent(indentLevel)}${nested[1]}`, ...formatPythonInlineStatements(nested[2], indentLevel + 1)];
      }
      return [`${indent(indentLevel)}${statement}`];
    });
  }

  function splitPythonInlineStatements(text: string) {
    return text
      .replace(/\s+(?=(?:return|for|if|while|with|elif|else|try|except|finally|print|raise|break|continue|pass)\b)/g, "\n")
      .split(/\n|;\s*/)
      .map((part) => part.trim())
      .filter(Boolean);
  }

  function indent(level: number) {
    return "    ".repeat(Math.max(0, level));
  }

  function looksLikeCompactJavaScriptCode(code: string) {
    return /\bfunction\s+[A-Za-z_][A-Za-z0-9_]*\s*\([^)]*\)\s*\{/.test(code) || /=>\s*\{/.test(code);
  }

  function formatCompactJavaScriptCode(code: string) {
    const rawLines = code
      .replace(/\s*\{\s*/g, " {\n")
      .replace(/\s*;\s*/g, ";\n")
      .replace(/\s*\}\s*/g, "\n}\n")
      .split("\n")
      .map((line) => line.trim())
      .filter(Boolean);
    let level = 0;
    return rawLines
      .map((line) => {
        if (line.startsWith("}")) level = Math.max(0, level - 1);
        const output = `${"  ".repeat(level)}${line}`;
        if (line.endsWith("{")) level += 1;
        return output;
      })
      .join("\n");
  }

  function codeBlockScore(code: string, prompt = "") {
    const clean = code.trim();
    if (!clean) return -1000;
    const lines = clean.split("\n");
    const lineCount = lines.length;
    let score = Math.min(clean.length, 1800) / 80;
    if (looksLikeLeetCodeStyle(prompt)) score += /\bclass\s+Solution\b/.test(clean) ? 90 : -30;
    if (/\bclass\s+Solution\b/.test(clean)) score += 35;
    if (/\bdef\s+[A-Za-z_][A-Za-z0-9_]*\s*\(/.test(clean)) score += 42;
    if (/\bfunction\s+[A-Za-z_][A-Za-z0-9_]*\s*\(/.test(clean)) score += 38;
    if (/\b(?:public|private|protected)?\s*(?:static\s+)?(?:int|long|double|float|boolean|String|void)\s+[A-Za-z_][A-Za-z0-9_]*\s*\(/.test(clean)) score += 36;
    if (/\b(return|print|input|for|while|if|elif|else|try|except)\b/.test(clean)) score += 16;
    if (lineCount > 1) score += Math.min(lineCount, 18) * 4;
    if (lineCount === 1 && clean.length > 90) score -= 34;
    if (/^(thinking|plan|complexity|talk track|explanation)\b/i.test(clean)) score -= 80;
    if (/\b(example|testcase|expected output|your output)\b/i.test(clean) && !/\b(def|class|function|return|print)\b/.test(clean)) score -= 60;
    return score;
  }

  function highlightedCodeLines(code: string) {
    return code.split("\n").map((line) => {
      const pattern = /(#.*$|\/\/.*$|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`|\b(?:and|as|async|await|break|case|catch|class|const|continue|def|del|elif|else|except|false|False|finally|for|from|function|if|import|in|interface|let|new|None|null|or|pass|private|public|return|SELECT|static|true|True|try|undefined|var|while|FROM|WHERE|JOIN|GROUP|ORDER|BY|LIMIT)\b|\b\d+(?:\.\d+)?\b|[+\-*/%=<>!&|^~?:;,.()[\]{}]+)/g;
      const tokens: CodeToken[] = [];
      let index = 0;
      for (const match of line.matchAll(pattern)) {
        const offset = match.index ?? 0;
        if (offset > index) tokens.push({ text: line.slice(index, offset), kind: "plain" });
        tokens.push({ text: match[0], kind: codeTokenKind(match[0]) });
        index = offset + match[0].length;
      }
      if (index < line.length) tokens.push({ text: line.slice(index), kind: "plain" });
      return tokens.length ? tokens : [{ text: " ", kind: "plain" } satisfies CodeToken];
    });
  }

  function codeTokenKind(token: string): CodeToken["kind"] {
    if (/^(#|\/\/)/.test(token)) return "comment";
    if (/^["'`]/.test(token)) return "string";
    if (/^\d/.test(token)) return "number";
    if (/^[+\-*/%=<>!&|^~?:;,.()[\]{}]+$/.test(token)) return "operator";
    if (/^(and|as|async|await|break|case|catch|class|const|continue|def|del|elif|else|except|false|False|finally|for|from|function|if|import|in|interface|let|new|None|null|or|pass|private|public|return|SELECT|static|true|True|try|undefined|var|while|FROM|WHERE|JOIN|GROUP|ORDER|BY|LIMIT)$/.test(token)) return "keyword";
    return "plain";
  }

  function rememberCodeAnswer(prompt: string, answer: string) {
    const code = selectPrimaryCodeBlocks(answerBlocks(answer).filter((block) => block.type === "code").map((block) => block.value), prompt);
    if (!code.length) return;
    retainedCodeBlocks = code;
    retainedCodePrompt = codingPromptDraft || retainedCodePrompt || prompt;
    overlayCodeSession = true;
    publishCodeWorkspaceSnapshot("Code answer ready");
  }

  function looksLikeCodingFollowup(text: string) {
    return looksLikeCodingExecutionFeedback(text)
      || /\b(complexity|edge cases?|test cases?|bug|error|exception|failed|fail|optimi[sz]e|why|approach|explain|walk through|dry run|change|modify|fix|update|space|time)\b|复杂度|边界|测试|解释|为什么|优化|修改|修复|报错|失败/i.test(text);
  }

  async function startWindowDrag(event: MouseEvent) {
    if (event.button !== 0) return;
    if (event.target instanceof HTMLElement && event.target.closest("button, input, select, textarea, a")) return;
    event.preventDefault();
    try {
      await getCurrentWindow().startDragging();
    } catch {
      // Browser preview cannot drag the native Tauri window.
    }
  }

  async function resizeDesktopWindow(mode: "overlay" | "console") {
    try {
      await getCurrentWindow().setSize(mode === "console" ? new LogicalSize(960, 720) : new LogicalSize(620, 520));
    } catch {
      // Browser preview has no native desktop window to resize.
    }
  }
</script>

<svelte:head>
  <title>ShadowTwin Interview</title>
</svelte:head>

<main class:console-mode={isConsoleWindow} class:code-companion-mode={isCodeOverlayWindow} class:privacy-test-mode={isPrivacyTestWindow} class="app-shell">
  {#if isPrivacyTestWindow}
    <section class:privacy-protected={privacyTestKind === "protected"} class="privacy-test-window">
      <header class="privacy-test-bar" role="toolbar" tabindex="0" onmousedown={startWindowDrag} data-tauri-drag-region>
        <div data-tauri-drag-region>
          <span data-tauri-drag-region>{privacyTestKind === "protected" ? "Protected Overlay" : "Normal Window"}</span>
          <strong data-tauri-drag-region>{captureStatusLabel(currentPrivacyStatus)}</strong>
        </div>
        <button class="ghost icon-button" type="button" onclick={closePrivacyTestWindow} aria-label="Close privacy test window">x</button>
      </header>
      <div class="privacy-test-body">
        <span class="privacy-signal">{privacyTestKind === "protected" ? "EXCLUDE" : "NORMAL"}</span>
        <h2>{privacyTestKind === "protected" ? "Protected Overlay" : "Normal Capture Window"}</h2>
        <dl class="privacy-test-facts">
          <div><dt>Visible</dt><dd>{currentPrivacyStatus.visible ? "Yes" : "No"}</dd></div>
          <div><dt>Capture</dt><dd>{captureStatusLabel(currentPrivacyStatus)}</dd></div>
          <div><dt>Affinity</dt><dd>{affinityLabel(currentPrivacyStatus)}</dd></div>
          <div><dt>Taskbar</dt><dd>{privacyTestKind === "protected" ? "Skipped" : "Shown"}</dd></div>
          <div><dt>Click-through</dt><dd>{currentPrivacyStatus.clickThrough ? "On" : "Off"}</dd></div>
          <div><dt>HWND</dt><dd>{currentPrivacyStatus.hwnd || "n/a"}</dd></div>
        </dl>
        {#if currentPrivacyStatus.error}
          <p class="privacy-error">{currentPrivacyStatus.error}</p>
        {/if}
        {#if privacyTestKind === "protected"}
          <div class="privacy-test-actions">
            <button class="secondary" type="button" onclick={() => setCaptureExclusionFor("privacy-test-overlay", !currentPrivacyStatus.captureExclusionRequested)} disabled={overlayPrivacyBusy}>{currentPrivacyStatus.captureExclusionRequested ? "Disable" : "Enable"}</button>
            <button class="secondary" type="button" onclick={() => setOverlayClickThroughFor("privacy-test-overlay", !currentPrivacyStatus.clickThrough)} disabled={overlayPrivacyBusy}>{currentPrivacyStatus.clickThrough ? "Click On" : "Click Through"}</button>
            <button class="secondary" type="button" onclick={refreshOverlayPrivacyStatus} disabled={overlayPrivacyBusy}>Refresh</button>
          </div>
        {/if}
      </div>
    </section>
  {/if}

  {#if !isConsoleWindow && !isCodeOverlayWindow && !isPrivacyTestWindow}
  <section class="overlay-window">
    <header class="overlay-bar" role="toolbar" tabindex="0" aria-label="ShadowTwin window controls" onmousedown={startWindowDrag} title="Drag window">
      <div class="drag-zone" data-tauri-drag-region>
        <span class="move-grip" data-tauri-drag-region>⋮⋮</span>
        <span class="live-dot" class:active={activeCaptures.length > 0} data-tauri-drag-region></span>
        <strong data-tauri-drag-region>{displayStatus}</strong>
      </div>
      <span>{answering ? "Live" : asrLabel}</span>
      <button class="pill-button compact-tools-button" onclick={() => (overlayToolsOpen = !overlayToolsOpen)} aria-expanded={overlayToolsOpen} title="Tools">...</button>
    </header>

    <div class="overlay-readiness-strip" aria-label="Interview readiness">
      <span class:ready={profileReady}>Profile {profileReady ? "ready" : "thin"}</span>
      <span class:ready={Boolean(selectedJd)}>JD {selectedJd ? "set" : "none"}</span>
      <span class:ready={activeCaptures.length > 0}>Audio {activeCaptures.length ? activeCaptures.length : "off"}</span>
      <span class="mode">{answerExpansionModeOptions.find((option) => option.key === answerExpansionMode)?.label ?? "Balanced"}</span>
    </div>

    {#if overlayToolsOpen}
      <div class="overlay-tools-panel">
        <div class="mini-capture">
          {#each ["system_output", "mic_input"] as source}
            {@const item = captureStatusFor(source as AudioSource)}
            <button class:active={item.active} disabled={busy && !item.active} onclick={() => (item.active ? stopCapture(source as AudioSource) : startCapture(source as AudioSource))}>
              <span>{sourceLabel(source as AudioSource)}</span>
              <small>{capturePhaseLabel(item)}</small>
            </button>
          {/each}
        </div>
        <div class="answer-mode-switch" role="group" aria-label="Answer expansion mode">
          {#each answerExpansionModeOptions as option}
            <button
              class:active={answerExpansionMode === option.key}
              onclick={() => setAnswerExpansionMode(option.key)}
              title={option.description}
              aria-pressed={answerExpansionMode === option.key}
            >
              {option.label}
            </button>
          {/each}
        </div>
        <div class="overlay-tool-actions">
          <button class="pill-button" onclick={copyMobileLink} title={mobileCompanionUrl()}>Phone</button>
          <button class="pill-button" onclick={() => setLocalPrivacyMode(!localPrivacyMode)} title="Hide or restore ShadowTwin windows on this computer">{localPrivacyMode ? "Show" : "Hide"}</button>
          <button class="pill-button" onclick={openCodeWorkspaceFromButton} title="Code workspace">Code</button>
          <button class="pill-button primary" onclick={() => openSettings("profile")} title="Console">Console</button>
        </div>
        {#if mobileHint}
          <small class="mobile-tools-hint">{mobileHint}</small>
        {/if}
      </div>
    {/if}

    <section class="overlay-main-card">
      <div class="live-transcript-card">
        <div class="live-transcript-head">
          <span>Question</span>
          {#if liveTranscriptText}
            <em>{liveTranscriptFinal ? "final" : "live"}</em>
          {:else}
            <em>{overlayStreamState}</em>
          {/if}
        </div>
        {#if liveTranscriptText}
          <p>{liveTranscriptText}</p>
          {#if liveTranslationText}
            <small>{liveTranslationText}</small>
          {:else if questionTranslationSource}
            <small>Translating...</small>
          {/if}
        {:else}
          <p class="muted">Waiting for interviewer audio.</p>
        {/if}
      </div>

      <div class="answer-panel">
        <div class="answer-head">
          <span>{answering ? "Streaming" : "Answer"}</span>
          {#if queuedAutoQuestion}
            <em>regenerating</em>
          {:else if answering}
            <em>live output</em>
          {:else if !liveTranscriptFinal && visibleAnswerText}
            <em>draft</em>
          {/if}
        </div>
        {#if visibleExplanationBlocks.length}
          {#each visibleExplanationBlocks as block}
            <p>{block.value}</p>
          {/each}
        {:else if visibleCodeBlocks.length}
          <p class="muted">Code is shown in the companion panel.</p>
        {:else}
          <p class="muted">Answer will appear here.</p>
        {/if}
      </div>
    </section>

    {#if answerMode !== "code" && looksLikeSpokenCodingPrompt(liveTranscriptText)}
      <div class="coding-confirm-card">
        <div>
          <span>Code</span>
          <strong>{codingPromptDraft ? shortText(codingPromptDraft, 76) : latestQuestion ? shortText(latestQuestion, 76) : "Confirm the problem before solving"}</strong>
        </div>
        <button class="ghost tiny-button" onclick={answerClipboardCodingPrompt} disabled={answering}>Clipboard</button>
        <button class="tiny-button" onclick={confirmCodingPrompt} disabled={answering || !(codingPromptDraft || latestQuestion || streamedQuestion).trim()}>Solve</button>
      </div>
    {/if}

    {#if answerMode === "code"}
      <div class="code-workspace-callout">
        <div>
          <span>{answering ? "Code workspace streaming" : workspaceCodeBlocks.length ? "Code workspace ready" : "Code workspace"}</span>
          <strong>{shortText(workspacePromptText || codingPromptDraft || latestQuestion || "Coding problem is prepared in the separate workspace.", 118)}</strong>
          <small>{workspaceCodeBlocks.length ? `Solution ready · ${codeCaptureDetailLabel}` : codeCaptureDetailLabel}</small>
        </div>
        <div class="code-workspace-callout-actions">
          <button class="ghost tiny-button" type="button" onclick={openCodeWorkspaceFromButton}>Open</button>
          <button class="tiny-button" type="button" onclick={solveCodeWorkspacePrompt} disabled={answering || !(codeWorkspacePromptDraft || workspacePromptText || codingPromptDraft || latestQuestion).trim()}>Solve</button>
        </div>
      </div>
    {/if}

    <form class="manual-prompt-card" onsubmit={submitManualPrompt}>
      <textarea
        bind:value={manualPromptDraft}
        disabled={answering}
        rows="2"
        placeholder="Paste question or code prompt"
        aria-label="Manual interview prompt"
        oninput={() => (manualPromptHint = "")}
      ></textarea>
      <div class="manual-prompt-actions">
        <span>{manualPromptHint || "Type, paste, or screen-capture a question"}</span>
        <div>
          <button class="ghost tiny-button" type="button" onclick={analyzeScreenPrompt} disabled={screenCapturing}>{screenCapturing ? "Reading" : "Screen"}</button>
          <button class="tiny-button" type="submit" disabled={answering || !manualPromptDraft.trim()}>Ask</button>
        </div>
      </div>
    </form>
  </section>
  {/if}

  {#if isCodeOverlayWindow}
    <section class="code-companion-window">
      <header class="code-companion-bar" role="toolbar" tabindex="0" onmousedown={startWindowDrag} title="Drag code window" data-tauri-drag-region>
        <div class="code-drag-zone" data-tauri-drag-region>
          <span class="move-grip" data-tauri-drag-region>⋮⋮</span>
          <span data-tauri-drag-region>Code</span>
          <strong data-tauri-drag-region>{codeCaptureStatusLabel}</strong>
        </div>
        <div class="code-window-actions">
          <button class="ghost icon-button" class:active={codeToolsOpen} type="button" onclick={() => (codeToolsOpen = !codeToolsOpen)} aria-expanded={codeToolsOpen} title="Prompt and controls">...</button>
          <button class="ghost icon-button" type="button" onclick={closeCodeOverlay} aria-label="Close code companion">x</button>
        </div>
      </header>

      {#if codeToolsOpen}
        <section class="code-companion-drawer">
          <div class="code-companion-prompt-field">
            <div class="code-companion-prompt-head">
              <span>Problem</span>
              <em>{codeCaptureDetailLabel}</em>
            </div>
            <textarea
              bind:value={codeWorkspacePromptDraft}
              rows="3"
              placeholder="Paste or capture visible problem text while scrolling."
              aria-label="Code companion prompt"
            ></textarea>
          </div>
          <div class="code-companion-actions">
            <button class="ghost tiny-button" type="button" onclick={captureCodePromptSegment} disabled={screenCapturing}>{screenCapturing ? "Reading" : "Capture"}</button>
            <button class="tiny-button" type="button" onclick={solveCodeWorkspacePrompt} disabled={answering || !(codeWorkspacePromptDraft || workspacePromptText).trim()}>{answering ? "Solving" : "Solve"}</button>
          </div>
          <small class="code-companion-hint">{codeCaptureHint || "Long prompt: copy visible part, scroll, capture again."}</small>
          {#if workspaceExplanationText}
            <article class="code-companion-notes">
              <span>Explanation</span>
              {#each workspaceExplanationText.split(/\n{2,}/).filter(Boolean).slice(0, 2) as block}
                <p>{block}</p>
              {/each}
            </article>
          {/if}
        </section>
      {/if}

      <section class="code-companion-output">
        {#if workspaceCodeBlocks.length}
          {#each workspaceCodeBlocks as code}
            <article class="workspace-code-pane companion-code-pane">
              <header>
                <span>Code</span>
                <strong>Solution</strong>
              </header>
              <div class="syntax-code" role="region" aria-label="Code solution">
                {#each highlightedCodeLines(code) as line}
                  <span class="code-line">{#each line as token}<span class={`tok-${token.kind}`}>{token.text}</span>{/each}</span>
                {/each}
              </div>
            </article>
          {/each}
        {:else}
          <article class="workspace-code-pane companion-code-pane">
            <header><span>Code</span><strong>Waiting</strong></header>
            <p class="workspace-empty">Waiting for generated code. Use ... for prompt capture.</p>
          </article>
        {/if}
      </section>
    </section>
  {/if}

  {#if isConsoleWindow}
    <div class="drawer-backdrop" role="presentation">
      <aside class="drawer console-shell">
        <section class="console-main">
          <header class="console-topbar" role="toolbar" tabindex="0" aria-label="Console window controls" onmousedown={startWindowDrag}>
            <div class="console-brand">
              <div class="brand-mark">S</div>
              <div>
                <h2>{activeSettingsTab.label}</h2>
                <p>{activeSettingsTab.description}</p>
              </div>
            </div>
            <div class="top-tabs">
              {#each settingsTabs as tab}
                <button class:active={settingsTab === tab.key} onclick={() => (settingsTab = tab.key)}>{tab.label}</button>
              {/each}
            </div>
            <div class="top-status">
              <span class="st-chip" data-tone="primary">{profileFactTotal()} facts</span>
              <span class="st-chip">{jdFitLabel()}</span>
              <button class="ghost top-action" onclick={closeSettings}>Interview</button>
            </div>
          </header>
          <div class="console-content">

        {#if settingsTab === "code"}
          <section class="code-workspace-page">
            <header class="code-workspace-hero">
              <div>
                <span class="eyebrow">Coding Workspace</span>
                <h3>{workspaceCodeBlocks.length ? "Code reference" : "Waiting for code"}</h3>
                <p>{codeWorkspaceSnapshot?.status || "Paste or send a coding prompt from the overlay."} · {workspaceUpdatedLabel}</p>
              </div>
              <div class="code-workspace-actions">
                <button class="ghost small-button" class:active={codeWorkspaceDetailsOpen} type="button" onclick={() => (codeWorkspaceDetailsOpen = !codeWorkspaceDetailsOpen)}>{codeWorkspaceDetailsOpen ? "Hide details" : "Details"}</button>
              </div>
            </header>

            {#if codeWorkspaceDetailsOpen}
              <section class="code-workspace-details-drawer">
                <aside class="code-problem-workspace">
                  <div class="code-workspace-section-head">
                    <div>
                      <span>Full prompt</span>
                      <strong>{(codeWorkspacePromptDraft || workspacePromptText).length.toLocaleString()} chars</strong>
                    </div>
                    {#if (codeWorkspacePromptDraft || workspacePromptText).length > 900}
                      <em>long prompt</em>
                    {/if}
                  </div>
                  <textarea
                    bind:value={codeWorkspacePromptDraft}
                    rows="8"
                    placeholder="Paste the complete coding problem here when the source page is longer than the overlay."
                    aria-label="Full coding problem prompt"
                  ></textarea>
                </aside>
                <article class="workspace-explain-pane">
                  <header>
                    <span>Explanation</span>
                    <strong>{workspaceExplanationText ? "Prepared" : "Waiting"}</strong>
                  </header>
                  {#if workspaceExplanationText}
                    {#each workspaceExplanationText.split(/\n{2,}/).filter(Boolean).slice(0, 6) as block}
                      <p>{block}</p>
                    {/each}
                  {:else if workspaceAnswerText}
                    {#each workspaceAnswerText.split(/\n{2,}/).filter(Boolean).slice(0, 6) as block}
                      <p>{block}</p>
                    {/each}
                  {:else}
                    <p class="workspace-empty">Approach, complexity, and spoken notes stay here when you need them.</p>
                  {/if}
                </article>
                <div class="code-workspace-detail-actions">
                  <button class="ghost small-button" type="button" onclick={pasteCodeWorkspaceClipboard}>Paste prompt</button>
                  <button class="small-button" type="button" onclick={solveCodeWorkspacePrompt} disabled={answering || !(codeWorkspacePromptDraft || workspacePromptText).trim()}>
                    {answering ? "Solving" : "Solve"}
                  </button>
                </div>
              </section>
            {/if}

            <section class="code-output-workspace code-only-workspace">
              <div class="code-workspace-section-head">
                <div>
                  <span>Reference output</span>
                  <strong>{answering ? "Streaming" : workspaceCodeBlocks.length ? "Ready" : "Waiting"}</strong>
                </div>
                {#if queuedAutoQuestion}
                  <em>updating</em>
                {/if}
              </div>
              <div class="code-reference-grid code-only-grid">
                <article class="workspace-code-pane">
                  <header>
                    <span>Code</span>
                    <strong>{workspaceCodeBlocks.length ? "Solution" : "No code yet"}</strong>
                  </header>
                  {#if workspaceCodeBlocks.length}
                    {#each workspaceCodeBlocks as code}
                      <div class="syntax-code" role="region" aria-label="Code solution">
                        {#each highlightedCodeLines(code) as line}
                          <span class="code-line">{#each line as token}<span class={`tok-${token.kind}`}>{token.text}</span>{/each}</span>
                        {/each}
                      </div>
                    {/each}
                  {:else}
                    <p class="workspace-empty">Code appears here. Open Details only when you need prompt capture or explanation.</p>
                  {/if}
                </article>
              </div>
            </section>
          </section>

        {:else if settingsTab === "profile"}
          <section class="workspace-grid profile-upgrade profile-workbench">
            <section class="workspace-center profile-center profile-dialogue-pane">
              <section class="chat-card profile-chat-card">
                <header class="profile-chat-head">
                  <div>
                    <span class="eyebrow">Profile Evidence Inbox</span>
                    <h3>{profile?.name ? `${profile.name}'s interview memory` : "Send anything useful. AI will classify it."}</h3>
                    <p>Paste text, a link, a local file path, or rough notes. ShadowTwin reviews the evidence first; only confirmed facts enter Profile.</p>
                  </div>
                  <div class="profile-chat-metrics">
                    {#each profileInsightCards() as card}
                      <MetricTile label={card.label} value={card.value} tone={card.tone} dense />
                    {/each}
                  </div>
                </header>
                <div class="profile-flow-panel">
                  <div>
                    <span>{busy ? "Working" : currentProfileCandidate ? "Confirmation flow" : "Profile flow"}</span>
                    <strong>{profileFlowStatus}</strong>
                  </div>
                  {#if currentProfileCandidate}
                    <em>{activeProfileCandidateIndex + 1} / {profileCandidateQueue.length}</em>
                  {:else if profileChatReview}
                    <em>{profileChatReview.score}/5</em>
                  {:else}
                    <em>Ready</em>
                  {/if}
                </div>
                <div class="chat-thread upgraded-thread profile-thread">
                  {#each profileChatMessages as message}
                    <article class:from-user={message.role === "user"} class:advice-message={message.kind === "source"} class="chat-bubble upgraded-bubble profile-message">
                      <span class="message-label">{message.role === "user" ? "You" : message.kind === "source" ? "Profile Audit" : "ShadowTwin"}</span>
                      {#if message.kind === "source"}
                        <div class="audit-badge-row">
                          <b>AI</b>
                          <strong>Gap review</strong>
                          <em>No data saved</em>
                        </div>
                      {/if}
                      <p>{message.text}</p>
                      {#if message.review}
                        <div class="review-card profile-review-card">
                          <div class="score-row">
                            <strong>{message.review.score}/5 quality</strong>
                            <span>{reviewReadyForProfile(message.review) ? "Ready candidate" : "Needs detail"}</span>
                          </div>
                          {#each message.review.strengths.slice(0, 2) as item}
                            <p>{item}</p>
                          {/each}
                          {#each message.review.gaps.slice(0, 2) as item}
                            <p>{item}</p>
                          {/each}
                          {#if message.review.profile_updates.length}
                            <p>Candidate facts are staged in the confirmation card below. Save one polished item at a time.</p>
                          {/if}
                          <div class="followups">
                            {#each message.review.follow_up_questions.slice(0, 3) as item}
                              <button class="ghost" onclick={() => (profileComposer = item)}>{item}</button>
                            {/each}
                          </div>
                        </div>
                      {/if}
                    </article>
                  {/each}
                </div>
                {#if currentProfileCandidate}
                  <section class="profile-candidate-deck" aria-label="Profile candidate confirmation">
                    <header>
                      <div>
                        <span class="eyebrow">Confirm one Profile card</span>
                        <h4>{candidateDisplayTitle(currentProfileCandidate)}</h4>
                        <p>{profileSectionLabel(currentProfileCandidate.category)} · card {activeProfileCandidateIndex + 1} of {profileCandidateQueue.length} · {currentProfileCandidate.source_name || "source evidence"}</p>
                      </div>
                      <div class="candidate-progress-pill">
                        <strong>{activeProfileCandidateIndex + 1}</strong>
                        <span>/ {profileCandidateQueue.length}</span>
                      </div>
                    </header>
                    <div class="candidate-flow-status">
                      <span>Next step</span>
                      <p>{candidateActionText(currentProfileCandidate)}</p>
                    </div>
                    <div class="candidate-field-grid">
                      {#each candidateSummaryRows(currentProfileCandidate) as row}
                        <div>
                          <span>{row.label}</span>
                          <strong>{row.value}</strong>
                        </div>
                      {/each}
                    </div>
                    <label class="candidate-draft-editor">
                      <span>Editable version to save</span>
                    <textarea
                      bind:value={profileCandidateDraft}
                      rows="7"
                      aria-label="Optimized profile candidate"
                    ></textarea>
                    </label>
                    <div class="candidate-evidence-grid">
                      <div>
                        <span>Status</span>
                        <p>{currentProfileCandidate.status || "candidate"} · {currentProfileCandidate.evidence_id ? `Evidence ID ${shortText(currentProfileCandidate.evidence_id, 32)}` : "staged for review"}</p>
                      </div>
                      <div>
                        <span>Source</span>
                        <p>{currentProfileCandidate.source_ids?.length ? currentProfileCandidate.source_ids.join(", ") : currentProfileCandidate.source_name || "source evidence"}</p>
                      </div>
                      <div>
                        <span>Extracted fields</span>
                        {#if currentProfileCandidate.extracted_fields?.length}
                          {#each currentProfileCandidate.extracted_fields.slice(0, 4) as item}
                            <p>{item}</p>
                          {/each}
                        {:else}
                          <p>{currentProfileCandidate.rationale || "AI extracted and structured this from source evidence."}</p>
                        {/if}
                      </div>
                      <div>
                        <span>{currentProfileCandidate.missing_details?.length ? "Missing details" : "AI reason"}</span>
                        {#if currentProfileCandidate.missing_details?.length}
                          {#each currentProfileCandidate.missing_details as item}
                            <p>{item}</p>
                          {/each}
                        {:else}
                          <p>{currentProfileCandidate.rationale || "No major missing details detected."}</p>
                        {/if}
                      </div>
                      <div>
                        <span>{currentProfileCandidate.follow_up_questions.length ? "Question before saving" : "Ready to save"}</span>
                        {#if currentProfileCandidate.follow_up_questions.length}
                          <p>{currentProfileCandidate.follow_up_questions[0]}</p>
                          <button type="button" class="ghost" onclick={() => askAboutActiveProfileCandidate(currentProfileCandidate.follow_up_questions[0])}>Use this question</button>
                        {:else}
                          <p>No required clarification. You can still edit the draft before saving.</p>
                        {/if}
                      </div>
                    </div>
                    <div class="candidate-conversation-row">
                      <input bind:value={profileFollowupDraft} placeholder="Reply with the missing detail, or ask AI to rewrite this card..." />
                      <button type="button" class="ghost" onclick={() => askAboutActiveProfileCandidate()}>Send to AI</button>
                    </div>
                    <footer>
                      <button type="button" class="ghost" disabled={busy} onclick={() => dismissActiveProfileCandidate(false)}>Skip</button>
                      <button type="button" class="ghost" disabled={busy} onclick={syncProfileCandidateDraft}>Reset</button>
                      <button type="button" class="ghost" disabled={busy || !profileCandidateDraft.trim()} onclick={mergeActiveProfileCandidateWithExisting}>Merge with existing</button>
                      <button type="button" disabled={busy || !profileCandidateDraft.trim()} onclick={saveActiveProfileCandidate}>Save & Show Next</button>
                    </footer>
                  </section>
                {/if}
                <form class="upgrade-composer profile-composer-box" onsubmit={sendProfileChat}>
                  <input
                    bind:this={profileFileInput}
                    hidden
                    type="file"
                    accept=".pdf,.docx,.xlsx,.txt,.md,.csv,.json,.html,.htm"
                    onchange={(event) => handleProfileFileSelection(event, "file")}
                  />
                  <input
                    bind:this={profileImageInput}
                    hidden
                    type="file"
                    accept="image/*"
                    onchange={(event) => handleProfileFileSelection(event, "image")}
                  />
                  <textarea
                    bind:value={profileComposer}
                    rows="5"
                    placeholder="Send a source, fact update, or editing request. Files and links become evidence; short requests use the current Profile context."
                  ></textarea>
                  <div class="profile-composer-footer">
                    <div class="composer-asset-row">
                      <button type="button" class="ghost" onclick={() => { profileInputMode = "link"; if (!profileComposer.trim()) profileComposer = "https://"; }}>Link</button>
                      <button type="button" class="ghost" onclick={() => triggerProfileAttachment("file")}>Attach</button>
                      <button type="button" class="ghost" onclick={() => triggerProfileAttachment("image")}>Image</button>
                    </div>
                    <span>Auto-detects source type. AI structures candidates; you confirm one card at a time.</span>
                    <button disabled={busy || !profileComposer.trim()}>Send</button>
                  </div>
                </form>
              </section>
            </section>

            <aside class="workspace-right profile-record-panel">
              <DashboardCard title="Local Coverage Estimate" className="profile-readiness-card" compact>
                <div class="readiness-score">
                  <strong>{profileFactTotal()}</strong>
                  <span>{profileFactTotal() ? "confirmed records" : "Waiting for source"}</span>
                </div>
                <p>{profileFactTotal() ? "Readiness scoring is unavailable until canonical ProfileFact evidence and review reports are persisted." : "Start by pasting any resume, link, file path, or rough story."}</p>
                <div class="progress-line unavailable"><i style="width: 0%"></i></div>
              </DashboardCard>

              <DashboardCard title="Profile Library" eyebrow={`${profileFactTotal()} confirmed facts`} compact>
                <div class="profile-category-list compact-categories">
                  {#each profileSections as section}
                    {@const health = profileCategoryHealth(section.key)}
                    {@const quality = profileEvidenceQuality(section.key)}
                    <button class:active={profileLibraryCategory === section.key} onclick={() => selectProfileCategory(section.key)}>
                      <IconBadge icon={section.icon} label={section.label} tone={section.tone} />
                      <span>
                        <strong>{section.label}</strong>
                        <small>{quality.strong} strong · {quality.thin} thin · {quality.duplicate} duplicate</small>
                        <i class="category-health" style={`--health: ${health.value}%`}><b></b></i>
                      </span>
                      <em>{profileCategoryCount(section.key)}<small>{health.label}</small></em>
                    </button>
                  {/each}
                </div>
                <div class="profile-category-detail">
                  <div>
                    <strong>{profileSectionLabel(profileLibraryCategory)}</strong>
                    <span>{profileCategoryCount(profileLibraryCategory)} confirmed entries</span>
                  </div>
                  <p>{profileSectionMeta(profileLibraryCategory)}. Click a record below to edit it, or ask AI what evidence this category still needs.</p>
                  <div class="profile-quality-strip">
                    <span><b>{profileEvidenceQuality(profileLibraryCategory).strong}</b> strong</span>
                    <span><b>{profileEvidenceQuality(profileLibraryCategory).thin}</b> thin</span>
                    <span><b>{profileEvidenceQuality(profileLibraryCategory).duplicate}</b> duplicate</span>
                    <span><b>{profileEvidenceQuality(profileLibraryCategory).interviewReady}</b> interview-ready</span>
                  </div>
                  <div class="profile-category-actions">
                    <button class="ghost small-button" onclick={() => profileCategoryPrompt("audit")}>Audit gaps</button>
                    <button class="ghost small-button" onclick={() => profileCategoryPrompt("add")}>Draft fact</button>
                  </div>
                </div>
                {#if currentProfileCandidate}
                  <div class="profile-confirmation-inline">
                    <div>
                      <span>Confirming {activeProfileCandidateIndex + 1} / {profileCandidateQueue.length}</span>
                      <strong>{candidateDisplayTitle(currentProfileCandidate)}</strong>
                      <p>{profileSectionLabel(currentProfileCandidate.category)} · {candidateActionText(currentProfileCandidate)}</p>
                    </div>
                    <em>{currentProfileCandidate.confidence}</em>
                  </div>
                {/if}
              </DashboardCard>

              <DashboardCard className="profile-records-card">
                <div class="profile-record-header">
                  <IconBadge icon={profileCategoryIcon(profileLibraryCategory)} label={profileSectionLabel(profileLibraryCategory)} tone={profileCategoryTone(profileLibraryCategory)} />
                  <div>
                    <span class="eyebrow">Structured Records</span>
                    <h3>{profileSectionLabel(profileLibraryCategory)}</h3>
                    <p>{profileSectionMeta(profileLibraryCategory)}</p>
                  </div>
                  <strong>{profileCategoryCount(profileLibraryCategory)}</strong>
                </div>
                <div class="profile-record-toolbar">
                  <input bind:value={profileRecordSearch} placeholder={`Search ${profileSectionLabel(profileLibraryCategory)}...`} aria-label="Search profile records" />
                  <select bind:value={profileRecordSort} aria-label="Sort profile records">
                    <option value="latest">Latest</option>
                    <option value="alpha">A-Z</option>
                  </select>
                </div>
                <div class="profile-record-list">
                  {#if profileListOpen && filteredProfileRecords(8).length}
                    {#each filteredProfileRecords(8) as record}
                      <button class:readonly={!record.editable} class="profile-record-card" onclick={() => handleProfileRecord(record)}>
                        <div class="record-icon-stack">
                          <IconBadge icon={profileCategoryIcon(record.category)} label={record.meta} tone={record.tone} />
                          <small>{record.confidence.includes("confirmed") ? "OK" : "EV"}</small>
                        </div>
                        <span class="record-content">
                          <span class="record-title-row">
                            <strong>{shortText(record.title, 88)}</strong>
                            <i>{record.editable ? "Edit" : "Linked"}</i>
                          </span>
                          <small>{record.meta} · {record.confidence}</small>
                          <div class="record-fact-grid">
                            {#each profileRecordFacts(record) as fact}
                              <span>
                                <b>{fact.label}</b>
                                <em>{shortText(fact.value, 54)}</em>
                              </span>
                            {/each}
                          </div>
                          <p>{shortText(record.description, 140)}</p>
                          <em class="record-tags">
                            {#each record.tags.slice(0, 5) as tag}
                              <b>{tag}</b>
                            {/each}
                          </em>
                        </span>
                      </button>
                    {/each}
                  {:else}
                    <p class="empty-note">No matching records yet. Add a source or save an AI candidate into this category.</p>
                  {/if}
                </div>
              </DashboardCard>

              <DashboardCard title="Source Evidence" compact>
                <div class="source-stack">
                  {#each sourceDocuments.slice(0, 5) as document}
                    <button type="button" class="source-row" onclick={() => openSourceDocument(document)}>
                      <strong>{document.name}</strong>
                      <span>{document.document_type}</span>
                      <p>{shortText(document.preview, 88)}</p>
                    </button>
                  {:else}
                    <p class="empty-note">No source files yet.</p>
                  {/each}
                </div>
              </DashboardCard>

              <DashboardCard title="Confirmed Evidence" compact>
                <div class="confirmed-evidence-list">
                  {#each confirmedEvidenceRows(6) as item}
                    <article>
                      <strong>{shortText(item.title || item.canonical_name, 78)}</strong>
                      <span>{profileSectionLabel(item.category)} · {item.strength}</span>
                      <p>{evidenceSourceLabel(item)}</p>
                      <em>Updated {evidenceUpdatedLabel(item)}</em>
                    </article>
                  {:else}
                    <p class="empty-note">No canonical confirmed evidence yet. Save a candidate card first.</p>
                  {/each}
                </div>
              </DashboardCard>
            </aside>

            {#if profileDetail}
              <div class="profile-detail-backdrop">
                <section class="profile-detail-panel" aria-label="Profile item editor">
                  <header>
                    <div>
                      <span>Profile Item</span>
                      <h3>{profileSectionLabel(profileDetail.category)}</h3>
                    </div>
                    <button class="ghost" onclick={() => (profileDetail = null)}>Close</button>
                  </header>
                  <div class="analysis-tabs profile-detail-tabs">
                    <button class:active={profileDetailTab === "overview"} onclick={() => (profileDetailTab = "overview")}>Overview</button>
                    <button class:active={profileDetailTab === "evidence"} onclick={() => (profileDetailTab = "evidence")}>Evidence</button>
                    <button class:active={profileDetailTab === "stories"} onclick={() => (profileDetailTab = "stories")}>Stories</button>
                    <button class:active={profileDetailTab === "jd_matches"} onclick={() => (profileDetailTab = "jd_matches")}>JD Matches</button>
                    <button class:active={profileDetailTab === "edit"} onclick={() => (profileDetailTab = "edit")}>Edit</button>
                  </div>

                  {#if profileDetailTab === "overview"}
                    {@const detailRecord = activeProfileDetailRecord()}
                    <section class="profile-detail-overview">
                      <div class="detail-hero">
                        <IconBadge icon={profileCategoryIcon(profileDetail.category)} label={profileSectionLabel(profileDetail.category)} tone={profileCategoryTone(profileDetail.category)} />
                        <div>
                          <strong>{detailRecord?.title}</strong>
                          <span>{detailRecord?.meta || "Confirmed Profile evidence"}</span>
                          <p>{detailRecord?.description}</p>
                        </div>
                      </div>
                      <div class="profile-detail-meta">
                        <div>
                          <span>Quality</span>
                          <strong>{detailRecord && isThinProfileRecord(detailRecord) ? "Thin" : "Interview-ready"}</strong>
                          <p>{detailRecord && isThinProfileRecord(detailRecord) ? "Add metric, context, action, or source before relying on this claim." : "Has enough context to support interview answers."}</p>
                        </div>
                        <div>
                          <span>Use cases</span>
                          <strong>{profileDetailUseCases().length || "Needs mapping"}</strong>
                          <p>{profileDetailUseCases().slice(0, 2).join("; ") || "Connect this record to a JD requirement or story."}</p>
                        </div>
                        <div>
                          <span>Last updated</span>
                          <strong>{profileDetailEvidenceMatches()[0]?.updated_at ? new Date(profileDetailEvidenceMatches()[0].updated_at).toLocaleDateString() : "Legacy profile"}</strong>
                          <p>{profileDetailEvidenceMatches()[0]?.source_ids.length ? `${profileDetailEvidenceMatches()[0].source_ids.length} source link(s)` : "No canonical source link yet."}</p>
                        </div>
                      </div>
                    </section>
                  {:else if profileDetailTab === "evidence"}
                    <section class="profile-detail-list">
                      {#each profileDetailEvidenceMatches() as evidence}
                        <article>
                          <div>
                            <strong>{evidence.title || evidence.canonical_name}</strong>
                            <span>{evidence.status} · {evidence.strength} · {evidence.source_ids.length} sources</span>
                          </div>
                          <p>{shortText(evidence.content || evidence.impact || evidence.context, 180)}</p>
                          <em>{evidence.missing_details.length ? `Missing: ${evidence.missing_details.join(", ")}` : "Source-backed confirmed evidence"}</em>
                        </article>
                      {:else}
                        <p class="empty-note">This record is confirmed in the legacy Profile list, but no canonical source evidence is linked yet.</p>
                      {/each}
                    </section>
                  {:else if profileDetailTab === "stories"}
                    <section class="profile-detail-list">
                      {#each profileDetailStoryMatches() as story}
                        <article>
                          <div>
                            <strong>{shortText(story, 92)}</strong>
                            <span>Behavioral story</span>
                          </div>
                          <p>{shortText(story, 190)}</p>
                        </article>
                      {:else}
                        <div class="profile-detail-cta">
                          <strong>No story linked yet</strong>
                          <p>Start a Deep-dive to turn this fact into a STAR answer with context, action, metric, and lesson.</p>
                          <button onclick={() => { settingsTab = "practice"; practiceModes = ["profile_deep_dive", "correction"]; practiceQuestion = `Deep-dive this Profile evidence into an interview story: ${profileDetail?.draftValue ?? ""}`; profileDetail = null; }}>Start Deep-dive</button>
                        </div>
                      {/each}
                    </section>
                  {:else if profileDetailTab === "jd_matches"}
                    <section class="profile-detail-list">
                      {#each profileDetailJdMatches() as match}
                        <article>
                          <div>
                            <strong>{shortText(match.requirement, 110)}</strong>
                            <span>{match.match_type} · {match.strength}</span>
                          </div>
                          <p>{match.reasoning}</p>
                          <em>{match.gap || match.recommended_action}</em>
                        </article>
                      {:else}
                        <p class="empty-note">No active JD match uses this record yet. Select a Target JD or add stronger evidence.</p>
                      {/each}
                    </section>
                  {:else}
                    <label for="profile-detail-category">Category</label>
                    <select
                      id="profile-detail-category"
                      value={profileDetail.category}
                      onchange={(event) => updateProfileDetailCategory(inputValue(event) as ProfileListCategory)}
                    >
                      {#each profileSections as section}
                        <option value={section.key}>{section.label}</option>
                      {/each}
                    </select>
                    <div class="profile-detail-form">
                      {#each profileDetailFieldSpecs(profileDetail.category) as field}
                        <label class:wide-field={field.kind === "long"}>
                          <span>{field.label}</span>
                          {#if field.kind === "long"}
                            <textarea
                              rows="4"
                              value={profileDetail.draftFields[field.key] ?? ""}
                              placeholder={field.placeholder || ""}
                              oninput={(event) => updateProfileDetailField(field.key, inputValue(event))}
                            ></textarea>
                          {:else}
                            <input
                              value={profileDetail.draftFields[field.key] ?? ""}
                              placeholder={field.placeholder || ""}
                              oninput={(event) => updateProfileDetailField(field.key, inputValue(event))}
                            />
                          {/if}
                        </label>
                      {/each}
                    </div>
                    <details class="profile-raw-editor">
                      <summary>Raw structured text</summary>
                      <textarea rows="7" value={profileDetail.draftValue} oninput={(event) => updateProfileDetailDraft(inputValue(event))}></textarea>
                    </details>
                  {/if}
                  <div class="detail-actions">
                    <button class="danger" disabled={busy} onclick={removeProfileDetail}>Delete</button>
                    <div>
                      <button class="ghost" onclick={() => (profileDetail = null)}>Cancel</button>
                      <button disabled={busy} onclick={saveProfileDetail}>Save</button>
                    </div>
                  </div>
                </section>
              </div>
            {/if}
            {#if sourceDetail}
              <div class="profile-detail-backdrop">
                <section class="profile-detail-panel source-detail-panel" aria-label="Source evidence editor">
                  <header>
                    <div>
                      <span>Source Evidence</span>
                      <h3>{sourceDetail.record.name}</h3>
                    </div>
                    <button class="ghost" onclick={() => (sourceDetail = null)}>Close</button>
                  </header>
                  <div class="source-editor-grid">
                    <label>
                      <span>Name</span>
                      <input value={sourceDetail.draftName} oninput={(event) => (sourceDetail = sourceDetail && { ...sourceDetail, draftName: inputValue(event) })} />
                    </label>
                    <label>
                      <span>Type</span>
                      <select value={sourceDetail.draftType} onchange={(event) => (sourceDetail = sourceDetail && { ...sourceDetail, draftType: documentTypeValue(inputValue(event)) })}>
                        <option value="resume">Resume</option>
                        <option value="jd">Target JD</option>
                        <option value="project">Project</option>
                        <option value="notes">Notes</option>
                        <option value="other">Other</option>
                      </select>
                    </label>
                  </div>
                  <label for="source-detail-content">Extracted Text</label>
                  <textarea
                    id="source-detail-content"
                    rows="14"
                    value={sourceDetail.draftText}
                    oninput={(event) => (sourceDetail = sourceDetail && { ...sourceDetail, draftText: inputValue(event) })}
                  ></textarea>
                  <div class="profile-detail-meta">
                    <div>
                      <span>Words</span>
                      <strong>{sourceDetail.record.word_count}</strong>
                      <p>Editable source text is re-indexed after Save.</p>
                    </div>
                    <div>
                      <span>Sections</span>
                      <strong>{sourceDetail.record.section_count}</strong>
                      <p>Used as a quality hint for resume/JD parsing.</p>
                    </div>
                    <div>
                      <span>Document ID</span>
                      <strong>{shortText(sourceDetail.record.document_id, 32)}</strong>
                      <p>Deleting removes the source document and RAG chunks.</p>
                    </div>
                  </div>
                  <div class="detail-actions">
                    <button class="danger" disabled={busy} onclick={deleteSourceDocument}>Delete</button>
                    <div>
                      <button class="ghost" onclick={() => (sourceDetail = null)}>Cancel</button>
                      <button disabled={busy || !sourceDetail.draftText.trim()} onclick={saveSourceDocument}>Save</button>
                    </div>
                  </div>
                </section>
              </div>
            {/if}
          </section>
        {:else if settingsTab === "jd"}
          <section class="workspace-grid jd-upgrade">
            <aside class="workspace-sidebar jd-sidebar">
              <button class="primary-wide source-button" onclick={startNewJd}>
                <strong>+ New JD</strong>
                <small>Link, file, or pasted text</small>
              </button>
              <DashboardCard title="Your JDs" className="jd-list-card" compact>
                <div class="jd-list upgraded-list">
                  {#each jds as jd}
                    <button class:active={selectedJdId === jd.jd_id} onclick={() => selectJd(jd)}>
                      <IconBadge icon="JD" label={jd.jd.job_title || "Target JD"} tone={selectedJdId === jd.jd_id ? "violet" : "blue"} />
                      <span>
                        <strong>{jd.jd.job_title || jd.source_name || "Untitled JD"}</strong>
                        <small>{jd.jd.company || jd.status}</small>
                      </span>
                      <em>{selectedJdId === jd.jd_id ? "●" : ""}</em>
                    </button>
                  {:else}
                    <p class="empty-note">No JD yet. Paste a link, file path, or text.</p>
                  {/each}
                </div>
                <button class="ghost small-button" onclick={loadJds} disabled={busy}>Refresh</button>
              </DashboardCard>
              <DashboardCard title="AI Insight" className="insight-card jd-insight-card" compact>
                <strong>{selectedJd ? jdFitShortLabel() : "Add JD"}</strong>
                <p>{selectedJd ? "Use JD analysis to steer answer context, practice questions, and interviewer prep. Real fit scoring requires persisted JD signals." : "A target JD turns your Profile into a role-specific strategy."}</p>
                <div class="progress-line unavailable"><i style="width: 0%"></i></div>
              </DashboardCard>
            </aside>

            <section class="workspace-center">
              <DashboardCard className="jd-add-card">
                <div class="jd-step-header">
                  <div class="step-title"><b>1</b><h3>Add Target JD</h3></div>
                  <div class="jd-source-tabs" aria-label="JD source type">
                    <button class:active={jdSourceMode === "link"} type="button" onclick={() => (jdSourceMode = "link")}>Link</button>
                    <button class:active={jdSourceMode === "file"} type="button" onclick={() => (jdSourceMode = "file")}>File</button>
                    <button class:active={jdSourceMode === "text"} type="button" onclick={() => (jdSourceMode = "text")}>Paste</button>
                  </div>
                </div>
                <div class="jd-intake-grid">
                  {#if jdSourceMode === "link"}
                    <form class="stack" onsubmit={addJdLink}>
                      <label for="jd-url">JD Link</label>
                      <div class="inline-input jd-link-input">
                        <input id="jd-url" bind:value={jdUrl} placeholder="Paste a public job posting URL" />
                        <button disabled={busy || !jdUrl.trim()}>Read</button>
                      </div>
                    </form>
                  {:else if jdSourceMode === "file"}
                    <form class="stack" onsubmit={addJdFile}>
                      <label for="jd-file">JD File Path</label>
                      <div class="inline-input">
                        <input id="jd-file" bind:value={jdFilePath} placeholder="Paste a local .pdf, .docx, .txt, or .md path" />
                        <button disabled={busy || !jdFilePath.trim()}>Read File</button>
                      </div>
                    </form>
                  {:else}
                    <form class="stack jd-text-drop" onsubmit={addJdText}>
                      <label for="jd-text">Paste JD text</label>
                      <input bind:value={jdTextName} placeholder="job-description.txt" />
                      <textarea id="jd-text" bind:value={jdText} rows="7" placeholder="Paste the full job description here..."></textarea>
                      <button disabled={busy || !jdText.trim()}>Analyze JD</button>
                    </form>
                  {/if}
                </div>
              </DashboardCard>

              <DashboardCard className="jd-analysis-card">
                <div class="card-title-row">
                  <div class="step-title"><b>2</b><h3>JD Analysis</h3></div>
                  <div class="jd-analysis-actions">
                    <span>{selectedJd ? `Status: ${selectedJd.status}` : "Waiting for JD"}</span>
                    <button class="ghost small-button" onclick={refreshJdResearch} disabled={busy || !selectedJd}>Search Public Web</button>
                  </div>
                </div>
                {#if selectedJd}
                  {#if selectedJdNeedsReview()}
                    <section class="jd-needs-review-banner">
                      <div>
                        <strong>JD needs review</strong>
                        <span>The source page was blocked or too thin. Paste the full job description below, save edits, then refresh analysis.</span>
                      </div>
                      <button class="ghost small-button" onclick={() => (jdRawEditorOpen = true)}>Paste full JD</button>
                    </section>
                  {/if}
                  <section class="jd-priority-grid">
                    <article class="jd-focus-card responsibility-focus-card">
                      <div class="jd-focus-head">
                        <IconBadge icon="RS" label="Responsibilities" tone="blue" />
                        <div>
                          <span>Center signal</span>
                          <strong>Responsibility focus</strong>
                        </div>
                      </div>
                      <div class="jd-focus-list">
                        {#each jdResponsibilityFocus(3) as item, index}
                          <p><b>{index + 1}</b><span>{item}</span></p>
                        {:else}
                          <p><b>!</b><span>Paste the full JD to extract real responsibilities.</span></p>
                        {/each}
                      </div>
                    </article>
                    <article class="jd-focus-card company-overview-card">
                      <div class="jd-focus-head">
                        <IconBadge icon="CO" label="Company" tone="cyan" />
                        <div>
                          <span>{selectedJd.jd.company || "Company unknown"}</span>
                          <strong>Company overview</strong>
                        </div>
                      </div>
                      <div class="jd-focus-list compact">
                        {#each jdCompanyOverviewLines() as item}
                          <p><b>i</b><span>{shortText(item, 160)}</span></p>
                        {:else}
                          <p><b>?</b><span>{selectedJd.jd.company ? "Click Search Public Web to collect company signals." : "Direct employer is not confirmed; overview stays empty for third-party or blocked postings."}</span></p>
                        {/each}
                        {#each jdSourceQualityLines() as item}
                          <p><b>S</b><span>{item}</span></p>
                        {/each}
                      </div>
                    </article>
                  </section>
                  <section class="jd-ai-stream" aria-label="JD AI research status">
                    {#each jdAiResearchSteps() as step}
                      <article class:done={step.done}>
                        <span>{step.done ? "✓" : "..."}</span>
                        <div><strong>{step.label}</strong><small>{step.value}</small></div>
                      </article>
                    {/each}
                  </section>
                  <section class="jd-requirement-graph" aria-label="JD requirement evidence graph">
                    {#each jdRequirementGraphRows() as item}
                      <article>
                        <span>{shortText(item.label, 72)}</span>
                        <i style={`--graph-value: ${item.value}%`}><b></b></i>
                        <em>{item.status}</em>
                      </article>
                    {:else}
                      <p class="empty-note">Requirements graph appears after JD analysis.</p>
                    {/each}
                  </section>
                  <div class="jd-fact-strip jd-tab-metrics">
                    {#each jdTabMetricItems() as metric}
                      <MetricTile label={metric.label} value={metric.value} tone={metric.tone} dense />
                    {/each}
                  </div>
                  <div class="analysis-tabs">
                    {#each jdAnalysisTabs as tab}
                      <button class:active={jdAnalysisTab === tab} onclick={() => (jdAnalysisTab = tab)}>{tab}</button>
                    {/each}
                  </div>
                  <section class="jd-tab-panel" aria-label={`${jdAnalysisTab} detail`}>
                    <div class="jd-tab-head">
                      <div>
                        <span>{jdTabStatusText()}</span>
                        <h4>{jdAnalysisTab}</h4>
                      </div>
                      <em>{jdAnalysisTab === "Match Matrix" ? "Profile evidence comparison" : "Current tab only"}</em>
                    </div>
                    {#if jdAnalysisTab === "Match Matrix"}
                      <div class="jd-match-matrix">
                        <div class="matrix-head">
                          <h4>JD/Profile Match Matrix</h4>
                          <span>{profileFactTotal() ? "Real Profile/JD comparison" : "Add Profile facts for stronger matches"}</span>
                        </div>
                        <div class="matrix-table" role="table" aria-label="JD and Profile match matrix">
                          <div class="matrix-row matrix-header" role="row">
                            <span>JD requirement</span>
                            <span>Matched evidence</span>
                            <span>Match</span>
                            <span>Evidence source</span>
                            <span>Reasoning / gap</span>
                            <span>Action</span>
                          </div>
                          {#each jdMatchRows(10) as row}
                            <div class="matrix-row" role="row">
                              <span>{shortText(row.requirement, 76)}</span>
                              <span>{row.matchText ? shortText(row.matchText, 92) : "No confirmed Profile match yet"}</span>
                              <strong class={`match-${row.strength}`}>{row.matchType ?? row.strength}</strong>
                              <span>{row.evidenceSource}</span>
                              <span>{shortText(row.gap || row.reasoning || row.answerTopic, 96)}</span>
                              <button class="ghost tiny-button" onclick={() => handleJdSignalAction(row)}>{row.actionLabel}</button>
                            </div>
                          {:else}
                            <p class="empty-note">No JD requirements are available yet.</p>
                          {/each}
                        </div>
                      </div>
                    {:else}
                      <div class="jd-signal-stack">
                        {#each jdTabSignals() as row}
                          <article class="jd-signal-card">
                            <div>
                              <span>{row.kind.replace("_", " ")}</span>
                              <strong>{row.requirement}</strong>
                              <p>{row.matchText ? `Matched: ${shortText(row.matchText, 110)}` : row.kind === "signal" ? "Use as interview context; do not present it as a personal claim." : "No confirmed Profile evidence is linked yet."}</p>
                            </div>
                            <em class={`match-${row.strength}`}>{row.kind === "question" ? "Question" : row.strength}</em>
                            <button class="ghost small-button" onclick={() => handleJdSignalAction(row)}>{row.actionLabel}</button>
                          </article>
                        {:else}
                          <p class="empty-note">No signals in this category yet. Save a fuller JD or refresh research.</p>
                        {/each}
                      </div>
                    {/if}
                  </section>
                  <div class="jd-advanced-row">
                    <button class="ghost small-button" onclick={() => (jdRawEditorOpen = !jdRawEditorOpen)}>
                      {jdRawEditorOpen ? "Hide raw JD" : "Advanced edit"}
                    </button>
                    <button class="danger small-button" onclick={deleteJd} disabled={busy}>Delete JD</button>
                  </div>
                  {#if jdRawEditorOpen}
                    <div class="editor compact-editor jd-raw-editor">
                      <input bind:value={jdDraftName} aria-label="JD source name" />
                      <textarea bind:value={jdDraftText} rows="6" aria-label="Raw JD text"></textarea>
                      <div class="toolbar">
                        <button onclick={saveJd} disabled={busy}>Save edits</button>
                        <button class="ghost" onclick={() => (jdRawEditorOpen = false)}>Cancel</button>
                      </div>
                    </div>
                  {/if}
                {:else}
                  <p class="empty-note">Add a JD to see responsibilities, skills, Profile match, gaps, and predicted questions.</p>
                {/if}
              </DashboardCard>
            </section>

            <aside class="workspace-right jd-interviewer-panel">
              <DashboardCard className="jd-interviewer-card">
                <div class="card-title-row">
                  <div class="step-title"><b>3</b><h3>Interviewers</h3></div>
                </div>
                <form class="stack" onsubmit={analyzeInterviewers}>
                  <textarea bind:value={interviewerNames} rows="3" placeholder="Paste interviewer names, separated by commas or new lines"></textarea>
                  <button disabled={busy || !selectedJd || !interviewerNames.trim()}>Add Interviewer</button>
                </form>
                <div class="interviewer-list">
                  {#each interviewerCards() as person}
                    <button class:active={activeInterviewer()?.name === person.name} onclick={() => selectInterviewer(person.name)}>
                      <div class="avatar">{person.name.slice(0, 1)}</div>
                      <div>
                        <strong>{person.name}</strong>
                        <span>{person.role_guess || "Role needs review"}</span>
                        <small>{interviewerSourceLabel(person)}</small>
                      </div>
                      <em>{interviewerConfidence(person)}%</em>
                    </button>
                  {:else}
                    <p class="empty-note">Add interviewer names to generate public, role-relevant prep notes.</p>
                  {/each}
                </div>
                {#if activeInterviewer()}
                  {@const interviewer = activeInterviewer()!}
                  <article class="jd-interviewer-detail">
                    <div class="avatar">{interviewer.name.slice(0, 1)}</div>
                    <div>
                      <strong>{interviewer.name}</strong>
                      <span>{interviewer.role_guess || "Interview prep profile"}</span>
                      <small>{interviewerSourceLabel(interviewer)}</small>
                    </div>
                    <em>{interviewerConfidence(interviewer)}% confidence</em>
                    <div class="interviewer-source-strip">
                      <p><span>Source</span><strong>{interviewerSourceLabel(interviewer)}</strong></p>
                      <p><span>Signals</span><strong>{interviewer.public_signals.length}</strong></p>
                      <p><span>Risk</span><strong>{interviewer.risk_warning || "No major source risk"}</strong></p>
                    </div>
                    <nav>
                      <button class:active={interviewerDetailTab === "about"} onclick={() => (interviewerDetailTab = "about")}>About</button>
                      <button class:active={interviewerDetailTab === "experience"} onclick={() => (interviewerDetailTab = "experience")}>Experience</button>
                      <button class:active={interviewerDetailTab === "education"} onclick={() => (interviewerDetailTab = "education")}>Education</button>
                      <button class:active={interviewerDetailTab === "skills"} onclick={() => (interviewerDetailTab = "skills")}>Skills</button>
                    </nav>
                    <div class="jd-interviewer-facts">
                      {#each interviewerDetailLines(interviewerDetailTab).slice(0, 4) as signal}
                        <p><span>•</span>{shortText(signal, 86)}</p>
                      {:else}
                        <p><span>•</span>No reliable public detail in this section. Keep prep conservative.</p>
                      {/each}
                    </div>
                  </article>
                {/if}
              </DashboardCard>

              <DashboardCard title="JD Summary for This Interview" className="jd-summary-card">
                <div class="jd-summary-grid">
                  <button type="button" class:active={jdInsightFocus === "skills"} aria-pressed={jdInsightFocus === "skills"} onclick={() => selectJdInsight("skills")}>
                    <IconBadge icon="SK" label="Key Skills" tone="violet" /><span>Key Skills</span><strong>{jdSkillCount()}</strong>
                  </button>
                  <button type="button" class:active={jdInsightFocus === "responsibilities"} aria-pressed={jdInsightFocus === "responsibilities"} onclick={() => selectJdInsight("responsibilities")}>
                    <IconBadge icon="RS" label="Responsibilities" tone="blue" /><span>Responsibilities</span><strong>{jdRequirementCount()}</strong>
                  </button>
                  <button type="button" class:active={jdInsightFocus === "questions"} aria-pressed={jdInsightFocus === "questions"} onclick={() => selectJdInsight("questions")}>
                    <IconBadge icon="Q" label="Questions" tone="green" /><span>Questions</span><strong>{jdQuestionCount()}</strong>
                  </button>
                  <button type="button" class:active={jdInsightFocus === "fit"} aria-pressed={jdInsightFocus === "fit"} onclick={() => selectJdInsight("fit")}>
                    <IconBadge icon="FT" label="Fit" tone="amber" /><span>Fit</span><strong>{selectedJd ? jdFitShortLabel() : "--"}</strong>
                  </button>
                </div>
                <div class="jd-summary-detail">
                  <div class="jd-summary-detail-head">
                    <strong>{jdInsightTitle()}</strong>
                    <span>{jdInsightItems().length ? "Real extracted signals" : "No data yet"}</span>
                  </div>
                  <div class="jd-insight-list">
                    {#each jdInsightItems(5) as item}
                      <article class="jd-insight-row">
                        <span>{shortText(item.title, 82)}</span>
                        <em class={item.status ? `match-${item.status}` : ""}>{item.meta}</em>
                      </article>
                    {:else}
                      <p class="empty-note">Analyze a JD to populate this inspector.</p>
                    {/each}
                  </div>
                </div>
                <div class="jd-market-panel">
                  <div>
                    <strong>Similar role patterns</strong>
                    <span>{jdSimilarRoles().length ? "Used to expand prep" : "Waiting for JD signals"}</span>
                  </div>
                  <div class="role-chip-row">
                    {#each jdSimilarRoles(6) as role}
                      <span>{role}</span>
                    {:else}
                      <span>Paste fuller JD</span>
                    {/each}
                  </div>
                  <div class="public-research-list">
                    {#each jdPublicResearchLines().slice(0, 4) as signal}
                      <p>{shortText(signal, 118)}</p>
                    {:else}
                      <p>Refresh to collect company and market research. If this is a third-party posting, keep employer-specific claims out.</p>
                    {/each}
                  </div>
                </div>
                <div class="brief-list interview-brief-list">
                  {#each interviewBriefItems() as item}
                    <p><strong>{item.label}</strong><span>{item.value}</span></p>
                  {/each}
                </div>
                <div class="resume-rewrite-panel">
                  <div>
                    <strong>Resume bullets from confirmed evidence</strong>
                    <span>{resumeBulletRewrites().length || "No confirmed evidence yet"}</span>
                  </div>
                  {#each resumeBulletRewrites().slice(0, 3) as item}
                    <p>{item.bullet}<em>{item.unsupported ? "unsupported JD claim risk" : `source: ${shortText(item.source, 34)}`}</em></p>
                  {:else}
                    <p class="empty-note">Confirm Profile evidence before generating JD-specific resume bullets.</p>
                  {/each}
                </div>
                <div class="story-coverage-map">
                  {#each storyCoverageMap().slice(0, 5) as item}
                    <p><span>{shortText(item.skill, 32)}</span><i class:empty={item.count === 0}>{item.count}</i></p>
                  {/each}
                </div>
              </DashboardCard>
            </aside>
          </section>
        {:else if settingsTab === "practice"}
          <section class="workspace-grid practice-upgrade">
            <div class="practice-status-strip">
              <MetricTile label="Worker" value={displayStatus} tone="blue" dense />
              <MetricTile label="Mode" value="Practice" tone="violet" dense />
              <MetricTile label="Focus" value={practiceModes[0] ? practiceModeLabel(practiceModes[0]) : "General"} tone="cyan" dense />
              <MetricTile label="Session" value={practiceProgress()} tone="green" dense />
              <MetricTile label="Latest Question" value={shortText(activePracticeItem()?.question || practiceQuestion, 96)} tone="amber" dense />
            </div>

            <aside class="workspace-sidebar">
              <DashboardCard title="Today's Progress" className="practice-progress-card practice-progress-priority">
                <div class="practice-progress-orb" style={`--practice-progress: ${practiceProgressValue()}%`}>
                  <strong>{practiceCompletedCount()}</strong>
                  <span>/ {practiceQuestionTotal()}</span>
                </div>
                <div class="progress-line"><i style={`width: ${practiceProgressValue()}%`}></i></div>
                <div class="practice-progress-meta">
                  <span>Latest quality</span>
                  <strong>{practiceReview ? `${practiceScore()}/5` : "--"}</strong>
                </div>
              </DashboardCard>

              <DashboardCard title="Session Type" className="practice-mode-card">
                <svelte:fragment slot="actions">
                  <button class="ghost small-button" onclick={() => (practiceModesOpen = !practiceModesOpen)}>{collapsibleLabel(practiceModesOpen)}</button>
                </svelte:fragment>
                <div class="practice-session-switch">
                  <button class:active={!isCodePracticeSession()} onclick={() => setPracticeSessionKind("interview")}>
                    <IconBadge icon="Q" label="Interview" tone="violet" />
                    <span>
                      <strong>Interview</strong>
                      <small>Behavioral, technical, case, and company-fit answers.</small>
                    </span>
                  </button>
                  <button class:active={isCodePracticeSession()} onclick={() => setPracticeSessionKind("code")}>
                    <IconBadge icon="T" label="Tech" tone="cyan" />
                    <span>
                      <strong>Technical Drill</strong>
                      <small>SQL, analytics case, role-specific logic, or advanced Python coding.</small>
                    </span>
                  </button>
                </div>
                {#if practiceModesOpen && !isCodePracticeSession()}
                  <div class="practice-mode-list compact-mode-list">
                    {#each practiceModeOptions as mode}
                      <button class:active={practiceModes.includes(mode.key)} onclick={() => togglePracticeMode(mode.key)}>
                        <IconBadge icon={practiceModeIcon(mode.key)} label={mode.label} tone={practiceModeTone(mode.key)} />
                        <span>
                          <strong>{mode.label}</strong>
                          <small>{mode.description}</small>
                        </span>
                        <em>{practiceModes.includes(mode.key) ? "On" : ""}</em>
                      </button>
                    {/each}
                  </div>
                {:else if practiceModesOpen}
                  <p class="practice-card-copy">Technical drills separate problem solving from normal interview answers and focus on logic, tradeoffs, complexity, and tests.</p>
                {:else}
                  <p class="practice-card-copy">{practiceSessionKindLabel()} selected. Expand to change detailed modes.</p>
                {/if}
              </DashboardCard>

              <DashboardCard title="Question Plan" className="practice-plan-card">
                <svelte:fragment slot="actions">
                  <div class="card-action-row">
                    <button class="ghost small-button" onclick={buildPracticePlan} disabled={busy}>Generate</button>
                    <button class="ghost small-button" onclick={() => (practicePlanOpen = !practicePlanOpen)}>{collapsibleLabel(practicePlanOpen)}</button>
                  </div>
                </svelte:fragment>
                <p class="practice-card-copy">{practiceStrategy || "Generate a plan from Profile, Target JD, and recent review gaps."}</p>
                {#if practicePlanOpen}
                  <div class="practice-plan-actions">
                    <button onclick={buildPracticePlan} disabled={busy}>Generate Plan</button>
                    <button class="ghost" onclick={nextPracticeQuestion} disabled={busy}>Next</button>
                  </div>
                  <div class="practice-plan-list">
                    {#each practicePlanForSession().slice(0, 8) as item, index}
                      <button class:active={activePracticeIndex === index} onclick={() => selectPracticePlanItem(index, item)}>
                        <span>{index + 1}</span>
                        <div>
                          <strong>{shortText(item.question, 72)}</strong>
                          <small>{practiceCategoryLabel(item.category)}</small>
                        </div>
                      </button>
                    {:else}
                      <p class="empty-note">No generated plan yet.</p>
                    {/each}
                  </div>
                {:else}
                  <div class="collapsed-summary">
                    <strong>{practiceProgress()}</strong>
                    <span>{shortText(activePracticeItem()?.question || practiceQuestion || "No active question yet.", 94)}</span>
                  </div>
                {/if}
              </DashboardCard>
            </aside>

            <section class="workspace-center practice-center">
              <div class="section-card practice-session-header">
                <div class="bot-orb">AI</div>
                <div>
                  <span class="eyebrow">Practice Copilot</span>
                  <h3>{isCodePracticeSession() ? "Technical drill workspace" : practicePlanForSession().length ? "Question-first interview session" : "Generate a focused plan"}</h3>
                  <p>{isCodePracticeSession() ? "Technical drills stay separate from regular interview answers. Work the scenario, then submit for review." : "One question at a time. The answer and review appear in the conversation, not in a hidden form."}</p>
                </div>
                <button class="ghost small-button" onclick={buildPracticePlan} disabled={busy}>Generate</button>
              </div>

              <section class="practice-live-stream" aria-label="Practice AI action stream">
                {#each practiceAiSteps() as step}
                  <article class:done={step.done}>
                    <span>{step.done ? "✓" : "..."}</span>
                    <div><strong>{step.label}</strong><small>{step.value}</small></div>
                  </article>
                {/each}
              </section>

              <section class:collapsed={!practiceSetupOpen} class="practice-setup-bar" aria-label="Practice filters">
                <header class="practice-collapsible-head">
                  <div>
                    <span>Session setup</span>
                    <strong>{practiceSetupSummary()}</strong>
                  </div>
                  <div>
                    <button class="ghost small-button" onclick={() => (practiceSetupOpen = !practiceSetupOpen)}>{collapsibleLabel(practiceSetupOpen)}</button>
                    <button onclick={buildPracticePlan} disabled={busy}>{practicePlanForSession().length ? "Regenerate" : "Generate Plan"}</button>
                  </div>
                </header>
                {#if practiceSetupOpen}
                  <div class="practice-setup-grid">
                    <div class="practice-filter-group inline-filter">
                      <span>Difficulty</span>
                      <div class="difficulty-segments">
                        {#each practiceDifficultyOptions as item}
                          <button class:active={practiceDifficulty === item.key} onclick={() => (practiceDifficulty = item.key)}>{item.label}</button>
                        {/each}
                      </div>
                    </div>
                    <label class="practice-filter-group inline-filter" for="practice-question-type">
                      <span>Type</span>
                      <select id="practice-question-type" value={practiceQuestionType} onchange={(event) => updatePracticeQuestionType(inputValue(event))}>
                        {#each practiceQuestionTypes as item}
                          <option value={item.key}>{item.label}</option>
                        {/each}
                      </select>
                    </label>
                    <div class="practice-source-list compact-source-list">
                      <span>Sources</span>
                      <div>
                        {#each practiceSourceOptions as item}
                          <label>
                            <input type="checkbox" checked={practiceSourceFilters.includes(item.key)} onchange={() => togglePracticeSource(item.key)} />
                            <strong>{item.label}</strong>
                          </label>
                        {/each}
                      </div>
                    </div>
                  </div>
                {/if}
              </section>

              <DashboardCard eyebrow={isCodePracticeSession() ? "Technical Drill" : "Current Question"} className="current-question-card practice-dialogue-card">
                <svelte:fragment slot="actions">
                  <div class="question-card-actions">
                    <span>{practiceCompletedCount()} / {practiceQuestionTotal()}</span>
                    <button class="ghost small-button" onclick={nextPracticeQuestion}>Skip</button>
                  </div>
                </svelte:fragment>
                <div class="practice-dialogue-thread">
                  <article class="practice-question-message">
                    <div class="question-heading">
                      <div class="question-chips">
                        <span>{isCodePracticeSession() ? "Technical" : practiceCategoryLabel()}</span>
                        <span>{isCodePracticeSession() ? practiceCodeLanguage : practiceModes[0] ? practiceModeLabel(practiceModes[0]) : "General"}</span>
                      </div>
                      <h3>{activePracticeItem()?.question || practiceQuestion || (isCodePracticeSession() ? "Generate a technical drill to start." : "Generate a practice plan to start.")}</h3>
                    </div>
                    <p class="question-why">{activePracticeItem()?.goal || (isCodePracticeSession() ? "Choose a technical drill from the bank. Keep problem solving separate from interview Q&A." : "Questions are generated from your Profile, Target JD, selected filters, and review gaps.")}</p>
                  </article>

                  {#if !isCodePracticeSession()}
                    <form class="answer-box practice-answer-panel" onsubmit={sendPracticeChat}>
                      <div class="answer-mode-tabs" aria-label="Answer modes">
                        <button type="button" class:active={practiceAnswerMode === "text"} onclick={() => (practiceAnswerMode = "text")}>Text Answer</button>
                        <button type="button" class:active={practiceAnswerMode === "voice"} onclick={() => (practiceAnswerMode = "voice")}>Voice Answer</button>
                      </div>
                      {#if practiceAnswerMode === "voice"}
                        <div class="voice-answer-panel">
                          <p>{latestCandidateTranscript() || "No mic transcript captured yet."}</p>
                          <div class="toolbar">
                            <button type="button" class="ghost" onclick={() => startCapture("mic_input")} disabled={busy || captureStatusFor("mic_input").active}>Start Me Capture</button>
                            <button type="button" class="ghost" onclick={() => stopCapture("mic_input")} disabled={busy || !captureStatusFor("mic_input").active}>Stop</button>
                            <button type="button" onclick={useLatestVoiceAnswer} disabled={busy || !latestCandidateTranscript()}>Use Transcript</button>
                          </div>
                        </div>
                      {:else}
                        <textarea bind:value={practiceComposer} rows="7" placeholder="Type your answer to score it, or ask for a hint, rewrite, or explanation about the current question."></textarea>
                      {/if}
                      <div class="answer-actions">
                        <span>{practiceWordCount()} words</span>
                        <span>{practiceAnswerMode === "voice" ? "Use a transcript before submitting" : "Suggested: 2-3 minutes"}</span>
                        <button disabled={busy || practiceAnswerMode === "voice" || !practiceComposer.trim()}>Send</button>
                      </div>
                    </form>
                  {:else}
                    <div class="code-practice-shell">
                      <section class="code-problem-panel">
                        <div>
                          <span class="eyebrow">Problem</span>
                          <h4>{shortText(activePracticeItem()?.question || practiceQuestion || "Generate a technical prompt from the bank.", 120)}</h4>
                          <p>{activePracticeItem()?.goal || "Solve out loud: clarify assumptions, write code, then explain complexity and edge cases."}</p>
                        </div>
                        <div class="coding-detail-tabs">
                          <article>
                            <strong>Constraints</strong>
                            {#each codingPromptConstraints().slice(0, 4) as item}
                              <span>{item}</span>
                            {/each}
                          </article>
                          <article>
                            <strong>Examples</strong>
                            {#each codingPromptExamples().slice(0, 3) as item}
                              <span>{item}</span>
                            {/each}
                          </article>
                          <article>
                            <strong>Hints</strong>
                            {#each codingPromptHints().slice(0, 3) as item}
                              <span>{item}</span>
                            {/each}
                          </article>
                        </div>
                      </section>
                      <section class="code-workbench-panel">
                        <div class="code-editor-head">
                          <strong>Solution</strong>
                          <div>
                            {#if activePracticeItem()?.starter_code}
                              <button class="ghost tiny-button" type="button" onclick={() => (practiceCodeDraft = activePracticeItem()?.starter_code || practiceCodeDraft)}>Starter</button>
                            {/if}
                            <select bind:value={practiceCodeLanguage} aria-label="Code language">
                              <option>Python</option>
                              <option>JavaScript</option>
                              <option>TypeScript</option>
                              <option>SQL</option>
                              <option>Java</option>
                              <option>C++</option>
                            </select>
                          </div>
                        </div>
                        <textarea class="code-editor" bind:value={practiceCodeDraft} rows="13" placeholder="Write your solution here. ShadowTwin reviews it; it does not execute code yet."></textarea>
                        <textarea class="complexity-notes" bind:value={practiceCodeNotes} rows="4" placeholder="Approach, time/space complexity, edge cases, or tests you would mention out loud."></textarea>
                        <div class="code-action-row">
                          <span>{practiceCodeDraft.trim().split(/\n/).filter(Boolean).length} lines</span>
                          <button disabled={busy || !practiceCodeDraft.trim()} onclick={reviewCodePractice}>Review Code</button>
                        </div>
                      </section>
                    </div>
                  {/if}

                  {#if practiceReview}
                    <section class="practice-review-result">
                      <div class="review-result-head">
                        <div>
                          <span class="eyebrow">{isCodePracticeSession() ? "Technical Review Result" : "Answer Review Result"}</span>
                          <h4>{practiceReview.score}/5 · {reviewReadyForProfile(practiceReview) ? "Strong enough to save evidence" : "Needs another pass"}</h4>
                        </div>
                        <button class="ghost small-button" onclick={nextPracticeQuestion}>Next</button>
                      </div>
                      <div class="review-result-grid">
                        <article>
                          <strong>Strengths</strong>
                          {#each practiceReview.strengths.slice(0, 3) as item}
                            <p>{item}</p>
                          {:else}
                            <p class="empty-note">Submit a real answer to see strengths.</p>
                          {/each}
                        </article>
                        <article>
                          <strong>Fix Next</strong>
                          {#each practiceReview.gaps.slice(0, 3) as item}
                            <p>{item}</p>
                          {:else}
                            <p class="empty-note">No gaps returned yet.</p>
                          {/each}
                        </article>
                      </div>
                      <div class="practice-score-breakdown">
                        {#each practiceScoreBreakdown() as item}
                          <p>
                            <span>{item.label}</span>
                            <i style={`--score-value: ${(item.value / 5) * 100}%`}><b></b></i>
                            <strong>{item.value}/5</strong>
                          </p>
                        {/each}
                      </div>
                      {#if practiceReview.suggested_rewrite}
                        <div class="rewrite-panel">
                          <strong>{isCodePracticeSession() ? "Suggested explanation" : "Suggested rewrite"}</strong>
                          <p>{practiceReview.suggested_rewrite}</p>
                        </div>
                      {/if}
                      <div class="followups review-followups">
                        {#each practiceReview.follow_up_questions.slice(0, 4) as item}
                          <button class="ghost" onclick={() => { practiceQuestion = item; practiceComposer = ""; }}>{item}</button>
                        {/each}
                      </div>
                    </section>
                  {/if}
                </div>
              </DashboardCard>

              <DashboardCard title={isCodePracticeSession() ? "Technical Coaching Notes" : "Answer Guidance"} className="guidance-card">
                <svelte:fragment slot="actions">
                  <button class="ghost small-button" onclick={() => (practiceGuidanceOpen = !practiceGuidanceOpen)}>{collapsibleLabel(practiceGuidanceOpen)}</button>
                </svelte:fragment>
                {#if practiceGuidanceOpen}
                  <div class="analysis-tabs">
                    <button class:active={practiceGuidanceTab === "framework"} onclick={() => (practiceGuidanceTab = "framework")}>Framework</button>
                    <button class:active={practiceGuidanceTab === "hints"} onclick={() => (practiceGuidanceTab = "hints")}>Hints ({practiceReview?.follow_up_questions.length ?? 0})</button>
                    <button class:active={practiceGuidanceTab === "key_points"} onclick={() => (practiceGuidanceTab = "key_points")}>Key Points</button>
                  </div>
                  {#if practiceGuidanceTab === "framework"}
                    <div class="guidance-heading">
                      <h4>{isCodePracticeSession() ? "Recommended Technical Framework" : "Recommended STAR Framework"}</h4>
                      <span>{isCodePracticeSession() ? "Talk through the solution like a real interview." : "Keep each part concrete and evidence-backed."}</span>
                    </div>
                    {#if isCodePracticeSession()}
                      <div class="star-grid">
                        <div><b>1</b><strong>Clarify</strong><span>Inputs, output, constraints, edge cases.</span></div>
                        <div><b>2</b><strong>Plan</strong><span>Name the data structure and complexity target.</span></div>
                        <div><b>3</b><strong>Code</strong><span>Write readable, testable steps.</span></div>
                        <div><b>4</b><strong>Verify</strong><span>Run examples mentally and explain tradeoffs.</span></div>
                      </div>
                    {:else}
                      <div class="star-grid">
                        <div><b>S</b><strong>Situation</strong><span>Set the context and constraints.</span></div>
                        <div><b>T</b><strong>Task</strong><span>Name your responsibility and goal.</span></div>
                        <div><b>A</b><strong>Action</strong><span>Explain decisions and tradeoffs.</span></div>
                        <div><b>R</b><strong>Result</strong><span>Show impact, metric, or learning.</span></div>
                      </div>
                    {/if}
                  {:else if practiceGuidanceTab === "hints"}
                    <div class="guidance-list">
                      {#each (practiceReview?.follow_up_questions ?? []).slice(0, 5) as item}
                        <button class="ghost" onclick={() => (practiceQuestion = item)}>{item}</button>
                      {:else}
                        <p class="empty-note">Submit an answer to generate follow-up hints from the real review.</p>
                      {/each}
                    </div>
                  {:else}
                    <div class="guidance-list">
                      {#if activePracticeItem()?.goal}
                        <p>{activePracticeItem()?.goal}</p>
                      {/if}
                      {#each selectedJdSkills(5) as skill}
                        <p><strong>{skill}</strong><span>Target JD signal</span></p>
                      {:else}
                        <p class="empty-note">Add a Target JD or generate a plan to see answer-specific key points.</p>
                      {/each}
                    </div>
                  {/if}
                {:else}
                  <div class="collapsed-summary">
                    <strong>{isCodePracticeSession() ? "4-step code framework" : "STAR framework"}</strong>
                    <span>{practiceReview ? `${practiceReview.follow_up_questions.length} hints from latest review` : "Expand only when you need coaching."}</span>
                  </div>
                {/if}
              </DashboardCard>

            </section>

            <aside class="workspace-right">
              <DashboardCard title="Question Bank" className="question-bank-card">
                <svelte:fragment slot="actions">
                  <div class="card-action-row">
                    <button class="ghost small-button" onclick={() => buildPracticePlanForType(selectedQuestionBankKey)}>Generate</button>
                    <button class="ghost small-button" onclick={() => (practiceBankOpen = !practiceBankOpen)}>{collapsibleLabel(practiceBankOpen)}</button>
                  </div>
                </svelte:fragment>
                {#if practiceBankOpen}
                  <div class="bank-list">
                    {#each questionBankItems as item}
                      <button class:active={selectedQuestionBankKey === item.key} onclick={() => selectQuestionBank(item.key)}>
                        <IconBadge icon={questionBankIcon(item.label)} label={item.label} tone={item.tone} />
                        <strong>{item.label}</strong>
                        <em>{questionBankCount(item.key)}</em>
                      </button>
                    {/each}
                  </div>
                  <div class="bank-detail">
                    <div class="bank-detail-head">
                      <IconBadge icon={questionBankIcon(selectedQuestionBankItem().label)} label={selectedQuestionBankItem().label} tone={selectedQuestionBankItem().tone} />
                      <div>
                        <strong>{selectedQuestionBankItem().label}</strong>
                        <span>{questionBankCount(selectedQuestionBankItem().key)} available signals</span>
                      </div>
                    </div>
                    <p>{selectedQuestionBankDescription()}</p>
                    <div class="bank-preview-list">
                      {#each selectedQuestionBankSavedRecords() as item}
                        <div class="saved-question-row">
                          <button class="ghost" onclick={() => usePracticeQuestionText(item.text, item.type)}>{shortText(item.text, 92)}</button>
                          <button class="ghost icon-action" title="Edit saved question" aria-label="Edit saved question" onclick={() => openPracticeQuestion(item)}>Edit</button>
                          <button class="ghost icon-action danger-text" title="Delete saved question" aria-label="Delete saved question" disabled={busy} onclick={() => deletePracticeQuestion(item)}>Delete</button>
                        </div>
                      {/each}
                      {#each generatedQuestionExamplesForBank(selectedQuestionBankKey, Math.max(0, 4 - selectedQuestionBankSavedRecords().length)) as item}
                        <button class="ghost" onclick={() => usePracticeQuestionText(item, selectedQuestionBankKey)}>{shortText(item, 92)}</button>
                      {:else}
                        {#if !selectedQuestionBankSavedRecords().length}
                          <p class="empty-note">No real items yet. Generate a focused plan or add Profile/JD data first.</p>
                        {/if}
                      {/each}
                    </div>
                  </div>
                {:else}
                  <div class="collapsed-summary">
                    <strong>{selectedQuestionBankItem().label}</strong>
                    <span>{questionBankCount(selectedQuestionBankItem().key)} available signals</span>
                  </div>
                {/if}
              </DashboardCard>

              <DashboardCard title="Profile Connections" className="profile-connection-card">
                <svelte:fragment slot="actions">
                  <button class="ghost small-button" onclick={() => (practiceConnectionsOpen = !practiceConnectionsOpen)}>{collapsibleLabel(practiceConnectionsOpen)}</button>
                </svelte:fragment>
                {#if practiceConnectionsOpen}
                  <p class="practice-card-copy">Good answers can enrich these Profile areas.</p>
                  <div class="profile-connection-list">
                    {#if practiceReview?.profile_updates.length}
                      {#each practiceReview.profile_updates.slice(0, 3) as item, index}
                        <div class="connection-row">
                          <IconBadge icon="+" label="Profile update" tone={index === 0 ? "violet" : index === 1 ? "cyan" : "green"} />
                          <span>{shortText(item, 58)}</span>
                          <button class="ghost small-button" disabled={busy || !reviewReadyForProfile(practiceReview)} onclick={() => saveProfileMemory(item)}>Add</button>
                        </div>
                      {/each}
                    {:else}
                      {#each practiceConnectionSuggestions() as item}
                        <div class="connection-row">
                          <IconBadge icon="+" label={item.meta} tone={item.tone} />
                          <span>{item.title}</span>
                          <em>{item.meta}</em>
                        </div>
                      {:else}
                        <p class="empty-note">Add Profile facts, Target JD skills, or submit an answer to create real connections.</p>
                      {/each}
                    {/if}
                  </div>
                {:else}
                  <div class="collapsed-summary">
                    <strong>{practiceReview?.profile_updates.length || practiceConnectionSuggestions().length}</strong>
                    <span>possible Profile links</span>
                  </div>
                {/if}
              </DashboardCard>

              <DashboardCard title="Recent Practice" className="recent-practice-card">
                <svelte:fragment slot="actions">
                  <button class="ghost small-button" onclick={() => (practiceRecentOpen = !practiceRecentOpen)}>{collapsibleLabel(practiceRecentOpen)}</button>
                </svelte:fragment>
                {#if practiceRecentOpen}
                  {#each practiceChatMessages.filter((message) => message.role === "user").slice(-3).reverse() as message}
                    <div class="recent-row">
                      <div>
                        <strong>{shortText(message.text, 62)}</strong>
                        <span>{isCodePracticeSession() ? "Code review" : "Answer review"}</span>
                      </div>
                      <em>{practiceReview ? `${practiceScore()}/5` : "--"}</em>
                    </div>
                  {:else}
                    <p class="empty-note">No practice answers yet.</p>
                  {/each}
                {:else}
                  <div class="collapsed-summary">
                    <strong>{practiceChatMessages.filter((message) => message.role === "user").length}</strong>
                    <span>submitted answers</span>
                  </div>
                {/if}
              </DashboardCard>
            </aside>

            {#if practiceQuestionDetail}
              <div class="profile-detail-backdrop">
                <section class="profile-detail-panel practice-question-editor" aria-label="Saved practice question editor">
                  <header>
                    <div>
                      <span>Practice Question</span>
                      <h3>Edit saved question</h3>
                    </div>
                    <button class="ghost" onclick={() => (practiceQuestionDetail = null)}>Close</button>
                  </header>
                  <label for="practice-question-detail-text">Question</label>
                  <textarea
                    id="practice-question-detail-text"
                    rows="6"
                    value={practiceQuestionDetail.draftText}
                    oninput={(event) => (practiceQuestionDetail = practiceQuestionDetail && { ...practiceQuestionDetail, draftText: inputValue(event) })}
                  ></textarea>
                  <div class="source-editor-grid">
                    <label>
                      <span>Type</span>
                      <input value={practiceQuestionDetail.draftType} oninput={(event) => (practiceQuestionDetail = practiceQuestionDetail && { ...practiceQuestionDetail, draftType: inputValue(event) })} />
                    </label>
                    <label>
                      <span>Difficulty</span>
                      <select
                        value={practiceQuestionDetail.draftDifficulty}
                        onchange={(event) => (practiceQuestionDetail = practiceQuestionDetail && { ...practiceQuestionDetail, draftDifficulty: inputValue(event) as "easy" | "medium" | "hard" })}
                      >
                        <option value="easy">Easy</option>
                        <option value="medium">Medium</option>
                        <option value="hard">Hard</option>
                      </select>
                    </label>
                  </div>
                  <label for="practice-question-detail-goal">Goal</label>
                  <textarea
                    id="practice-question-detail-goal"
                    rows="4"
                    value={practiceQuestionDetail.draftGoal}
                    oninput={(event) => (practiceQuestionDetail = practiceQuestionDetail && { ...practiceQuestionDetail, draftGoal: inputValue(event) })}
                  ></textarea>
                  <div class="profile-detail-meta">
                    <div>
                      <span>Source</span>
                      <strong>{practiceQuestionDetail.record.source}</strong>
                      <p>Questions from planner, manual saves, or profile/JD follow-ups can all be edited.</p>
                    </div>
                    <div>
                      <span>Linked JD</span>
                      <strong>{practiceQuestionDetail.record.jd_id ? "Selected" : "Global"}</strong>
                      <p>JD linkage is preserved by the saved question record.</p>
                    </div>
                    <div>
                      <span>ID</span>
                      <strong>{shortText(practiceQuestionDetail.record.id, 32)}</strong>
                      <p>Deleting removes it from the local question bank.</p>
                    </div>
                  </div>
                  <div class="detail-actions">
                    <button class="danger" disabled={busy} onclick={() => deletePracticeQuestion()}>Delete</button>
                    <div>
                      <button class="ghost" onclick={() => (practiceQuestionDetail = null)}>Cancel</button>
                      <button disabled={busy || !practiceQuestionDetail.draftText.trim()} onclick={savePracticeQuestionDetail}>Save</button>
                    </div>
                  </div>
                </section>
              </div>
            {/if}

            <div class="practice-command-bar">
              <button class="ghost" onclick={endPracticeSession} disabled={busy}>End Session</button>
              <button class="ghost" onclick={buildPracticePlan} disabled={busy}>Regenerate Questions</button>
              <button class="ghost" onclick={saveCurrentPracticeQuestion} disabled={busy || !(activePracticeItem()?.question || practiceQuestion).trim()}>Save Question</button>
              <div>
                <button onclick={nextPracticeQuestion}>Next Question</button>
                <span>{practicePlan.length ? practiceProgress() : "Plan needed"}</span>
              </div>
            </div>
          </section>
        {:else if settingsTab === "session"}
          <section class="review-upgrade">
            <div class="review-status-strip">
              <MetricTile label="Worker" value={displayStatus} tone="blue" dense />
              <MetricTile label="Capture" value={activeCaptures.length ? "On" : "Off"} tone="cyan" dense />
              <MetricTile label="Reviewed" value={`${sessionSummary?.review_count ?? sessionReviews.length} answers`} tone="violet" dense />
              <MetricTile label="Queue" value={`${reviewRows().length} rows`} tone="green" dense />
              <MetricTile label="Interview Type" value={selectedJd ? `${selectedJd.jd.company || "Target company"} · ${selectedJd.jd.job_title || "Target Role"}` : "No Target JD"} tone="amber" dense />
            </div>
            {#if !reviewRows().length}
              <section class="section-card review-empty-banner">
                <div>
                  <span class="eyebrow">Review workspace</span>
                  <h3>No reviewed interview yet</h3>
                  <p>Complete a Practice answer, review code, or capture an interview session first. This page will show real reviewed answers, evidence refs, follow-ups, and Profile suggestions.</p>
                </div>
                <div>
                  <button onclick={() => (settingsTab = "practice")}>Open Practice</button>
                  <button class="ghost" onclick={() => startCapture("system_output")} disabled={busy || captureStatusFor("system_output").active}>Start Capture</button>
                </div>
              </section>
            {/if}
            <section class="review-ai-stream" aria-label="Review AI action stream">
              {#each reviewAiSteps() as step}
                <article class:done={step.done}>
                  <span>{step.done ? "✓" : "..."}</span>
                  <div><strong>{step.label}</strong><small>{step.value}</small></div>
                </article>
              {/each}
            </section>
            <section class="review-dashboard-band">
              <DashboardCard title="Action Queue" className="review-action-queue" compact>
                {#each reviewActionQueue().slice(0, 4) as action}
                  <button type="button" onclick={() => runReviewAction(action)}>
                    <IconBadge icon={action.action === "evidence" ? "+" : action.action === "rewrite" ? "RW" : action.action === "review" ? "RV" : "PR"} label={action.label} tone={action.tone} />
                    <span><strong>{action.label}</strong><small>{action.detail}</small></span>
                  </button>
                {:else}
                  <p class="empty-note">No priority action yet. Add a review or active Target JD.</p>
                {/each}
              </DashboardCard>
              <DashboardCard title="Answer Quality" className="review-quality-card" compact>
                {#each reviewQualityDistribution() as item}
                  <p>
                    <span>{item.label}</span>
                    <i style={`--quality: ${item.percent}%`}><b></b></i>
                    <strong>{item.count}</strong>
                  </p>
                {/each}
              </DashboardCard>
              <DashboardCard title="JD Heatmap" className="review-heatmap-card" compact>
                {#each reviewJdHeatmap().slice(0, 4) as item}
                  <p>
                    <span>{shortText(item.requirement, 58)}</span>
                    <i style={`--quality: ${item.value}%`}><b></b></i>
                    <strong>{item.reviewed}</strong>
                  </p>
                {:else}
                  <p class="empty-note">Select a Target JD to map reviews to requirements.</p>
                {/each}
              </DashboardCard>
              <DashboardCard title="Top Risks" className="review-risk-card" compact>
                {#each reviewTopRisks().slice(0, 4) as risk}
                  <article>
                    <IconBadge icon="!" label={risk.label} tone={risk.tone} />
                    <span><strong>{risk.label}</strong><small>{shortText(risk.detail, 78)}</small></span>
                  </article>
                {:else}
                  <p class="empty-note">No review risks detected yet.</p>
                {/each}
              </DashboardCard>
            </section>
            <div class="review-layout">
              <aside class="review-left-stack">
                <DashboardCard title={`Review Queue (${filteredReviewRows().length})`} className="review-questions-card">
                  <svelte:fragment slot="actions">
                    <button class="ghost small-button" onclick={refreshReviewPage}>Refresh</button>
                    <button class="ghost small-button danger-text" onclick={clearReviewSession} disabled={busy || !(sessionSummary?.transcript_count || sessionSummary?.answer_count || sessionSummary?.review_count)}>Clear</button>
                  </svelte:fragment>
                  <div class="review-filter-pills">
                    {#each reviewFilterOptions() as option}
                      <button class:active={reviewFilter === option.key} onclick={() => (reviewFilter = option.key)}>{option.label} <em>{reviewFilterCount(option.key)}</em></button>
                    {/each}
                  </div>
                  <div class="question-review-list">
                    {#each filteredReviewRows() as row}
                      <button class:active={activeReviewRow()?.id === row.id} onclick={() => selectReviewRow(row)}>
                        <IconBadge icon={reviewSourceIcon(row)} label={reviewSourceLabel(row)} tone={reviewSourceTone(row)} />
                        <strong>{shortText(row.question, 86)}</strong>
                        <span class:muted-score={row.score === null}>{row.score === null ? "--" : row.score}</span>
                        <small>{reviewSourceLabel(row)} · {reviewBandLabel(row.band)} · {reviewNeedsLabel(row)}</small>
                      </button>
                    {:else}
                      <p class="empty-note">No reviewed questions yet. Start capture, answer questions, or submit Practice answers.</p>
                    {/each}
                  </div>
                </DashboardCard>

                <DashboardCard title="Session Sources" className="review-readiness-card" compact>
                  <div class="review-source-metrics">
                    <p><span>Transcript events</span><strong>{sessionSummary?.transcript_count ?? 0}</strong></p>
                    <p><span>Generated answers</span><strong>{sessionSummary?.answer_count ?? 0}</strong></p>
                    <p><span>Saved reviews</span><strong>{sessionSummary?.review_count ?? sessionReviews.length}</strong></p>
                    <p><span>Evidence refs</span><strong>{sessionReviews.reduce((sum, item) => sum + (item.review.context_refs?.length ?? 0), 0)}</strong></p>
                  </div>
                </DashboardCard>

                <DashboardCard title="Recent Sessions" className="review-recent-card" compact>
                  <div class="recent-session-list">
                    {#if reviewRows().length}
                      <p><span>Latest reviewed</span><strong>{reviewRows()[0].score ?? "--"}</strong></p>
                      <p><span>Questions</span><strong>{reviewRows().length}</strong></p>
                      <p><span>Average</span><strong>{reviewAverageScore() ?? "--"}</strong></p>
                    {:else}
                      <p class="empty-note">No completed session reviews yet.</p>
                    {/if}
                  </div>
                </DashboardCard>
              </aside>

              <main class="section-card review-main-card">
                <div class="card-title-row">
                  <div>
                    <h3>{activeReviewRow()?.question || "No question selected"}</h3>
                    <p>{activeReviewRow() ? `${reviewSourceLabel(activeReviewRow())} · ${reviewNeedsLabel(activeReviewRow())}` : `${sessionSummary?.answer_count ?? 0} generated answers, ${sessionSummary?.transcript_count ?? 0} transcript events`}</p>
                  </div>
                  {#if activeReviewRow()}
                    <span class="score-pill" class:muted-score={activeReviewRow()?.score === null}>{activeReviewRow()?.score ?? "--"} / 5</span>
                  {:else}
                    <span class="score-pill muted-score">No score</span>
                  {/if}
                </div>
                {#if activeReviewRow()}
                  <div class="review-action-bar">
                    <span>{reviewSourceLabel(activeReviewRow())}</span>
                    <button class="ghost small-button" onclick={() => { settingsTab = "practice"; practiceQuestion = activeReviewRow()?.question ?? ""; }}>Practice</button>
                    <button class="ghost small-button" disabled={busy || !activeReviewRow()?.answerText.trim()} onclick={() => reviewSelectedRow(activeReviewRow())}>
                      {activeReviewRow()?.score === null ? "Review answer" : "Re-review"}
                    </button>
                    {#if activeReviewRow()?.reviewIndex !== undefined}
                      <button class="ghost small-button danger-text" disabled={busy} onclick={() => deleteReviewRow(activeReviewRow())}>Delete review</button>
                    {/if}
                  </div>
                {/if}
                <div class="analysis-tabs">
                  <button class:active={reviewTab === "overview"} onclick={() => (reviewTab = "overview")}>Overview</button>
                  <button class:active={reviewTab === "transcript"} onclick={() => (reviewTab = "transcript")}>Transcript</button>
                  <button class:active={reviewTab === "analysis"} onclick={() => (reviewTab = "analysis")}>AI Analysis</button>
                  <button class:active={reviewTab === "answer"} onclick={() => (reviewTab = "answer")}>Your Answer</button>
                  <button class:active={reviewTab === "reference"} onclick={() => (reviewTab = "reference")}>Reference</button>
                  <button class:active={reviewTab === "evidence"} onclick={() => (reviewTab = "evidence")}>Evidence</button>
                </div>
                {#if reviewTab === "overview"}
                  <p class="review-summary">{reviewTabPanelText()}</p>
                  <div class="review-overview-grid">
                    <div class="review-insight-column">
                      <h4>Strengths</h4>
                      {#each (activeReviewRow()?.review?.strengths ?? []).slice(0, 4) as item}
                        <p class="good-line"><span>OK</span>{item}</p>
                      {:else}
                        <p class="empty-note">Run an answer review to generate strengths.</p>
                      {/each}
                    </div>
                    <div class="review-insight-column">
                      <h4>Areas to Improve</h4>
                      {#each (activeReviewRow()?.review?.gaps ?? []).slice(0, 4) as item}
                        <p class="warn-line"><span>FIX</span>{item}</p>
                      {:else}
                        <p class="empty-note">Run an answer review to generate improvement areas.</p>
                      {/each}
                    </div>
                    <div class="review-context-card">
                      <span>Using context</span>
                      <strong>{activeReviewContextRefs().length}</strong>
                      <p>{activeReviewContextRefs().length ? "Retrieved source chunks attached to this review." : "No retrieved evidence attached. Keep claims cautious."}</p>
                    </div>
                  </div>
                  <div class="key-moments">
                    <h4>Review Timeline</h4>
                    <div class="key-moment-grid">
                      <div>
                        {#each reviewRows().slice(0, 5) as item, index}
                          <p><span>{item.score ?? "--"}/5</span>{shortText(item.question, 88)}</p>
                        {:else}
                          <p class="empty-note">No transcript moments available.</p>
                        {/each}
                      </div>
                      <div class="review-recording-status">
                        <span>Readiness</span>
                        <strong>{reviewReadinessScore() === null ? "Unavailable" : `${reviewReadinessScore()}%`}</strong>
                        <small>Only calculated from saved answer reviews. Dimension scores wait for a full ReviewReport.</small>
                      </div>
                    </div>
                  </div>
                {:else if reviewTab === "transcript"}
                  <section class="review-tab-panel">
                    <h4>Transcript</h4>
                    <p>{reviewTabPanelText()}</p>
                    <div class="review-transcript-list">
                      {#each transcriptEvents.slice(-8).reverse() as event}
                        <article>
                          <div class="review-transcript-head">
                            <strong>{sourceLabel(event.source)}</strong>
                            <button class="ghost small-button danger-text" disabled={busy} onclick={() => deleteTranscriptEvent(event.id)}>Delete</button>
                          </div>
                          <span>{event.is_final ? "final" : "partial"} · {Math.round(event.confidence * 100)}%</span>
                          <p>{event.text}</p>
                        </article>
                      {:else}
                        <p class="empty-note">No transcript events are stored for this session yet.</p>
                      {/each}
                    </div>
                  </section>
                {:else if reviewTab === "analysis"}
                  <section class="review-tab-panel">
                    <h4>AI Analysis</h4>
                    <p>{reviewTabPanelText()}</p>
                    <div class="review-overview-grid two-col">
                      <div class="review-insight-column">
                        <h4>Strengths</h4>
                        {#each (activeReviewRow()?.review?.strengths ?? []).slice(0, 6) as item}
                          <p class="good-line"><span>OK</span>{item}</p>
                        {:else}
                          <p class="empty-note">No answer review strengths available yet.</p>
                        {/each}
                      </div>
                      <div class="review-insight-column">
                        <h4>Gaps and Follow-ups</h4>
                        {#each [...(activeReviewRow()?.review?.gaps ?? []), ...(activeReviewRow()?.review?.follow_up_questions ?? [])].slice(0, 6) as item}
                          <p class="warn-line"><span>FIX</span>{item}</p>
                        {:else}
                          <p class="empty-note">No answer review gaps available yet.</p>
                        {/each}
                      </div>
                    </div>
                  </section>
                {:else if reviewTab === "answer"}
                  <section class="review-tab-panel">
                    <h4>Your Answer</h4>
                    <p>{reviewTabPanelText()}</p>
                  </section>
                {:else if reviewTab === "reference"}
                  <section class="review-tab-panel">
                    <h4>Reference Rewrite</h4>
                    <p>{reviewTabPanelText()}</p>
                  </section>
                {:else}
                  <section class="review-tab-panel evidence-panel">
                    <h4>Evidence References</h4>
                    <div class="evidence-strip">
                      <span>Profile {profileFactTotal()}</span>
                      <span>JD {selectedJd ? jdRequirementCount() + jdSkillCount() + jdQuestionCount() : 0}</span>
                      <span>Sources {sourceDocuments.length}</span>
                      <span>Review refs {activeReviewContextRefs().length}</span>
                      <span>Unsupported {activeReviewUnsupportedClaims().length}</span>
                    </div>
                    {#each reviewEvidenceLines(activeReviewRow()) as line}
                      <p>{line}</p>
                    {/each}
                  </section>
                {/if}
              </main>

              <aside class="review-right">
                <DashboardCard title="AI Coaching Suggestions" className="coach-panel">
                  {#each activeReviewSuggestions() as item}
                    <article class="coach-card">
                      <strong>{item}</strong>
                      <p>Turn this into a focused practice task or Profile follow-up.</p>
                      <button class="ghost" onclick={() => { settingsTab = "practice"; practiceQuestion = item; }}>Practice</button>
                    </article>
                  {:else}
                    <p class="empty-note">No coaching suggestions yet. Submit a Practice answer or complete an interview session.</p>
                  {/each}
                </DashboardCard>
                <DashboardCard title="Skills & Themes" className="theme-panel">
                  <div class="tag-cloud">
                    {#each selectedJdSkills(8) as skill}
                      <button type="button" class:active={activeReviewTheme() === skill} aria-pressed={activeReviewTheme() === skill} onclick={() => selectReviewTheme(skill)}>
                        {skill}<em>{reviewThemeCoverage(skill)}</em>
                      </button>
                    {:else}
                      <p class="empty-note">Add a Target JD to track reviewed skills and themes.</p>
                    {/each}
                  </div>
                  {#if activeReviewTheme()}
                    <div class="theme-detail">
                      <div class="theme-detail-head">
                        <strong>{activeReviewTheme()}</strong>
                        <span>{reviewThemeCoverage(activeReviewTheme())} reviewed matches</span>
                      </div>
                      <p>Shows only real Review or Practice rows that mention this skill in the question or stored answer.</p>
                      <div class="theme-row-list">
                        {#each reviewThemeRows(activeReviewTheme()).slice(0, 3) as row}
                          <button class="theme-row" onclick={() => selectReviewRow(row)}>
                            <strong>{shortText(row.question, 76)}</strong>
                            <span>{row.score || "--"} / 5 · {reviewBandLabel(row.band)}</span>
                          </button>
                        {:else}
                          <p class="empty-note">No reviewed answer covers this skill yet.</p>
                        {/each}
                      </div>
                      <button class="ghost small-button" onclick={() => practiceReviewTheme(activeReviewTheme())}>Practice this theme</button>
                    </div>
                  {/if}
                </DashboardCard>
                <DashboardCard title="Profile Suggestions" className="profile-suggestion-panel">
                  {#each activeProfileSuggestions() as item}
                    <article class="profile-suggestion-row">
                      <strong>{shortText(item, 96)}</strong>
                      <div>
                        <button class="ghost small-button" onclick={() => saveProfileMemory(item)} disabled={busy}>Send to Profile</button>
                      </div>
                    </article>
                  {:else}
                    <p class="empty-note">Profile updates appear only from saved reviews or session notes. They still require confirmation in Profile.</p>
                  {/each}
                </DashboardCard>
                <DashboardCard title="Next Actions" className="review-next-panel">
                  <button class="ghost" onclick={() => (settingsTab = "practice")}>Practice next question</button>
                  <button class="ghost" onclick={() => (settingsTab = "profile")}>Complete Profile evidence</button>
                  <button onclick={exportReviewReport}>Export Report</button>
                </DashboardCard>
              </aside>
            </div>
          </section>
        {:else}
          <section class="system-page">
            <section class="section-card system-hero-card">
              <div>
                <span class="eyebrow">System Control</span>
                <h3>Local worker, audio, storage, and window separation</h3>
                <p>Use one startup command for the full desktop loop. The console is a separate Tauri window; closing it returns focus to the interview overlay.</p>
              </div>
              <div class="system-command-card">
                <span>Startup command</span>
                <code>{startupCommand}</code>
                <button class="ghost small-button" onclick={copyStartupCommand}>Copy</button>
              </div>
            </section>

            <DashboardCard title="Worker Connection" eyebrow={health?.ok ? "Online" : "Needs attention"} className="system-card">
              <button slot="actions" class="ghost small-button" onclick={refreshSystemStatus} disabled={busy}>Refresh</button>
              <form class="system-connect-form" onsubmit={saveWorkerUrl}>
                <label for="worker-url">Worker URL</label>
                <input id="worker-url" bind:value={workerUrl} />
                <button>Reconnect</button>
              </form>
              <p>{health ? (health.mock_llm ? "Worker is reachable in mock LLM mode." : "Worker is reachable with DeepSeek enabled.") : status}</p>
              <div class="system-inline-facts">
                <span>Data: {health?.data_dir || "Unavailable"}</span>
                <span>Window: {isConsoleWindow ? "Console" : "Overlay"}</span>
                <span>Mode: {health?.mock_llm ? "Mock LLM" : health ? "DeepSeek" : "Offline"}</span>
              </div>
            </DashboardCard>

            <DashboardCard title="DeepSeek & GPU Runtime" eyebrow={appSettings?.has_deepseek_api_key ? "Key saved locally" : "Setup needed"} className="system-card">
              <form class="system-settings-form" onsubmit={saveAppSettings}>
                <label for="deepseek-key">DeepSeek API Key</label>
                <input id="deepseek-key" type="password" autocomplete="off" bind:value={deepseekApiKeyDraft} placeholder={appSettings?.has_deepseek_api_key ? "Saved on this computer" : "Paste user API key"} />
                <label for="deepseek-base">Base URL</label>
                <input id="deepseek-base" bind:value={deepseekBaseUrlDraft} />
                <label for="deepseek-chat-model">Chat model</label>
                <input id="deepseek-chat-model" bind:value={deepseekChatModelDraft} />
                <label for="deepseek-reasoner-model">Reasoner model</label>
                <input id="deepseek-reasoner-model" bind:value={deepseekReasonerModelDraft} />
                <label for="asr-device">ASR device</label>
                <select id="asr-device" bind:value={asrDeviceDraft}>
                  <option value="auto">Auto</option>
                  <option value="cuda">CUDA GPU</option>
                  <option value="cpu">CPU only</option>
                </select>
                <label class="checkbox-line" for="asr-fallback">
                  <input id="asr-fallback" type="checkbox" bind:checked={asrAllowCpuFallbackDraft} />
                  <span>Allow CPU fallback when CUDA is unavailable</span>
                </label>
                <div class="system-actions">
                  <button disabled={busy}>Save Settings</button>
                  <button class="secondary" type="button" onclick={clearDeepSeekKey} disabled={busy || !appSettings?.has_deepseek_api_key}>Remove Key</button>
                </div>
              </form>
              <p>{settingsStatus}</p>
              <div class="system-inline-facts">
                <span>Config: {appSettings?.config_dir || "Unavailable"}</span>
                <span>CUDA: {audioStatus?.stack.asr_cuda_ready ? "Detected" : "Not detected"}</span>
                <span>ASR: {audioStatus?.stack.asr_active_device || asrDeviceDraft}</span>
              </div>
            </DashboardCard>

            <div class="system-grid">
              <DashboardCard title="Window Separation" compact>
                <dl class="system-facts">
                  <div><dt>Current</dt><dd>{isConsoleWindow ? "Console" : "Overlay"}</dd></div>
                  <div><dt>Console</dt><dd>{isConsoleWindow ? "Open" : "Separate window"}</dd></div>
                  <div><dt>Overlay</dt><dd>{isConsoleWindow ? "Restored on close" : "Answer-only"}</dd></div>
                </dl>
                <div class="system-actions single">
                  {#if isConsoleWindow}
                    <button class="secondary" onclick={closeSettings}>Return to Interview</button>
                  {:else}
                    <button class="secondary" onclick={() => openSettings("system")}>Open Console</button>
                  {/if}
                </div>
              </DashboardCard>

              <DashboardCard title="Worker" compact>
                <dl class="system-facts">
                  <div><dt>LLM</dt><dd>{health?.mock_llm ? "Mock" : health ? "DeepSeek" : "Offline"}</dd></div>
                  <div><dt>Profile</dt><dd>{profileReady ? "Ready" : "Needs data"}</dd></div>
                  <div><dt>Target JD</dt><dd>{selectedJd ? selectedJd.jd.job_title || "Selected" : "Not selected"}</dd></div>
                </dl>
              </DashboardCard>

              <DashboardCard title="Audio" compact>
                <dl class="system-facts">
                  <div><dt>Status</dt><dd>{audioReady ? "Ready" : "Check devices"}</dd></div>
                  <div><dt>Devices</dt><dd>{audioStatus?.devices.length ?? 0}</dd></div>
                  <div><dt>Capture</dt><dd>{activeCaptures.length ? "Active" : "Stopped"}</dd></div>
                </dl>
                <div class="system-actions">
                  <button class="secondary" onclick={() => testCapture("system_output")} disabled={busy}>Test Interviewer</button>
                  <button class="secondary" onclick={() => testCapture("mic_input")} disabled={busy}>Test Me</button>
                </div>
              </DashboardCard>

              <DashboardCard title="ASR" compact>
                <dl class="system-facts">
                  <div><dt>Device</dt><dd>{asrLabel}</dd></div>
                  <div><dt>Model</dt><dd>{audioStatus?.stack.asr_model_size || "Unavailable"}</dd></div>
                  <div><dt>Compute</dt><dd>{audioStatus?.stack.asr_compute_type || "Not loaded"}</dd></div>
                  <div><dt>CUDA</dt><dd>{audioStatus?.stack.asr_cuda_ready ? "Ready" : "Not detected"}</dd></div>
                </dl>
              </DashboardCard>

              <DashboardCard title="Storage" compact>
                <dl class="system-facts">
                  <div><dt>Transcript</dt><dd>{health?.transcript_storage ? "Stored" : "Off"}</dd></div>
                  <div><dt>Raw audio</dt><dd>{health?.raw_audio_storage ? "Stored" : "Off"}</dd></div>
                  <div><dt>Sources</dt><dd>{sourceDocuments.length}</dd></div>
                </dl>
              </DashboardCard>

              <DashboardCard title="Data Integrity" compact>
                <dl class="system-facts">
                  <div><dt>Profile facts</dt><dd>{profileFactTotal()}</dd></div>
                  <div><dt>Target JDs</dt><dd>{jds.length}</dd></div>
                  <div><dt>Practice questions</dt><dd>{practiceQuestions.length}</dd></div>
                  <div><dt>Saved reviews</dt><dd>{sessionSummary?.review_count ?? sessionReviews.length}</dd></div>
                </dl>
                <div class="system-actions single">
                  <button class="secondary" onclick={exportDiagnostics}>Export Diagnostics</button>
                </div>
              </DashboardCard>
            </div>

            <DashboardCard title="Privacy Overlay Test" eyebrow="Windows capture exclusion" className="system-card privacy-overlay-card">
              <button slot="actions" class="ghost small-button" onclick={refreshOverlayPrivacyStatus} disabled={overlayPrivacyBusy}>Refresh</button>
              <div class="privacy-command-row">
                <button class="secondary" onclick={() => openPrivacyTestWindow("normal")} disabled={overlayPrivacyBusy}>Normal Window</button>
                <button class="secondary" onclick={() => openPrivacyTestWindow("protected")} disabled={overlayPrivacyBusy}>Protected Overlay</button>
                <button class="secondary" onclick={() => setOverlayVisibleFor("main", true)} disabled={overlayPrivacyBusy}>Show Overlay</button>
                <button class="secondary" onclick={() => setOverlayVisibleFor("main", false)} disabled={overlayPrivacyBusy}>Hide Overlay</button>
              </div>
              <div class="privacy-status-grid">
                {#each privacyTargetOrder as target}
                  {@const item = privacyStatusFor(target)}
                  <article class:active={item.visible} class:error={Boolean(item.error)}>
                    <header>
                      <div>
                        <span>{overlayTargetLabel(target)}</span>
                        <strong>{captureStatusLabel(item)}</strong>
                      </div>
                      <em>{item.visible ? "Visible" : "Hidden"}</em>
                    </header>
                    <dl>
                      <div><dt>Affinity</dt><dd>{affinityLabel(item)}</dd></div>
                      <div><dt>Click</dt><dd>{item.clickThrough ? "Through" : "Normal"}</dd></div>
                      <div><dt>HWND</dt><dd>{item.hwnd || "n/a"}</dd></div>
                    </dl>
                    {#if item.error}
                      <p>{item.error}</p>
                    {/if}
                    <div class="privacy-card-actions">
                      <button class="ghost tiny-button" onclick={() => target === "code-overlay" ? openCodeWorkspaceFromButton() : setOverlayVisibleFor(target, true)} disabled={overlayPrivacyBusy}>Show</button>
                      <button class="ghost tiny-button" onclick={() => setOverlayVisibleFor(target, false)} disabled={overlayPrivacyBusy || !item.visible}>Hide</button>
                      {#if target !== "privacy-test-normal"}
                        <button class="ghost tiny-button" onclick={() => setCaptureExclusionFor(target, !item.captureExclusionRequested)} disabled={overlayPrivacyBusy}>{item.captureExclusionRequested ? "Unprotect" : "Protect"}</button>
                        <button class="ghost tiny-button" onclick={() => setOverlayClickThroughFor(target, !item.clickThrough)} disabled={overlayPrivacyBusy || !item.visible}>{item.clickThrough ? "Click On" : "Through"}</button>
                      {/if}
                    </div>
                  </article>
                {/each}
              </div>
              <div class="privacy-log-panel">
                {#if overlayPrivacyLogs.length}
                  {#each overlayPrivacyLogs.slice(0, 8) as item}
                    <p>{item}</p>
                  {/each}
                {:else}
                  <p>No privacy overlay events yet.</p>
                {/if}
              </div>
            </DashboardCard>

            <DashboardCard title="Advanced Diagnostics" className="system-card">
              <button slot="actions" class="ghost small-button" onclick={() => (diagnosticsOpen = !diagnosticsOpen)}>{diagnosticsOpen ? "Hide" : "Show"}</button>
              {#if diagnosticsOpen}
                <div class="facts-list">
                  {#each ["system_output", "mic_input"] as source}
                    {@const probe = probeResults[source as AudioSource]}
                    {#if probe}
                      <p>{sourceLabel(source as AudioSource)}: {probe.error || (probe.has_signal ? "signal detected" : "quiet")}</p>
                    {/if}
                  {/each}
                  {#if !Object.keys(probeResults).length}
                    <p class="empty-note">Run an audio test to populate diagnostics.</p>
                  {/if}
                </div>
                {#if retrievedContext.length > 0}
                  <div class="context-debug">
                    <h3>Last context</h3>
                    {#each retrievedContext.slice(0, 3) as item}
                      <p>{item}</p>
                    {/each}
                  </div>
                {/if}
              {:else}
                <p class="empty-note">Diagnostics are collapsed by default. Expand only when you need probe details or last retrieved context.</p>
              {/if}
            </DashboardCard>
          </section>
        {/if}
          </div>
        </section>
      </aside>
    </div>
  {/if}
</main>

<style>
  :global(*) {
    box-sizing: border-box;
  }

  :global(body) {
    margin: 0;
    color: #111827;
    background: transparent;
    font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
  }

  button,
  input,
  select,
  textarea {
    font: inherit;
  }

  button {
    min-height: 38px;
    border: 1px solid #2563eb;
    border-radius: 999px;
    padding: 0 16px;
    color: #ffffff;
    background: #2563eb;
    cursor: pointer;
  }

  button:disabled {
    cursor: not-allowed;
    opacity: .55;
  }

  input,
  select,
  textarea {
    width: 100%;
    border: 1px solid #d8dee8;
    border-radius: 14px;
    padding: 12px 14px;
    color: #111827;
    background: #ffffff;
  }

  textarea {
    resize: vertical;
    line-height: 1.45;
  }

  label {
    color: #475467;
    font-size: .82rem;
    font-weight: 700;
  }

  h2,
  h3,
  p {
    margin-top: 0;
  }

  .app-shell {
    min-height: 100vh;
    padding: 0;
    display: flex;
    align-items: flex-start;
    justify-content: flex-start;
    pointer-events: none;
  }

  .app-shell.console-mode {
    pointer-events: auto;
  }

  .app-shell.code-companion-mode {
    min-height: auto;
    pointer-events: auto;
  }

  .overlay-window {
    display: flex;
    flex-direction: column;
    gap: 0;
    width: 100vw;
    min-height: 100vh;
    max-height: 100vh;
    overflow: hidden;
    border: 1px solid rgba(210, 217, 228, .58);
    border-radius: 12px;
    color: #111827;
    background: rgba(248, 250, 252, .46);
    box-shadow: none;
    backdrop-filter: blur(7px) saturate(.88);
    pointer-events: auto;
  }

  .overlay-bar {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto auto;
    gap: 8px;
    align-items: center;
    min-height: 38px;
    padding: 6px 8px 6px 10px;
    border-bottom: 1px solid rgba(210, 217, 228, .62);
    background: rgba(248, 250, 252, .34);
    cursor: grab;
    user-select: none;
  }

  .overlay-bar:active {
    cursor: grabbing;
  }

  .drag-zone {
    display: grid;
    grid-template-columns: auto auto minmax(0, 1fr);
    gap: 9px;
    align-items: center;
    min-width: 0;
    min-height: 30px;
    border: 0;
    border-radius: 12px;
    padding: 0 8px 0 0;
    color: inherit;
    text-align: left;
    background: transparent;
    cursor: grab;
    user-select: none;
  }

  .drag-zone:active {
    cursor: grabbing;
  }

  .move-grip {
    color: #98a2b3;
    font-size: 1.05rem;
    letter-spacing: 0;
    line-height: 1;
  }

  .drag-zone strong {
    min-width: 0;
    overflow: hidden;
    color: #111827;
    font-size: .86rem;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .overlay-bar > span {
    color: #2563eb;
    font-size: .72rem;
    font-weight: 800;
  }

  .overlay-readiness-strip {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 6px;
    padding: 7px 8px 0;
  }

  .overlay-readiness-strip span {
    overflow: hidden;
    min-height: 24px;
    border: 1px solid rgba(210, 217, 228, .62);
    border-radius: 8px;
    padding: 5px 7px;
    color: #667085;
    background: rgba(255, 255, 255, .44);
    font-size: .66rem;
    font-weight: 850;
    line-height: 1;
    text-align: center;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .overlay-readiness-strip span.ready {
    border-color: rgba(59, 130, 246, .28);
    color: #1d4ed8;
    background: rgba(239, 246, 255, .76);
  }

  .overlay-readiness-strip span.mode {
    border-color: rgba(20, 184, 166, .24);
    color: #0f766e;
    background: rgba(240, 253, 250, .72);
  }

  .live-dot {
    width: 9px;
    height: 9px;
    border-radius: 50%;
    background: #98a2b3;
  }

  .live-dot.active {
    background: #2563eb;
    box-shadow: 0 0 0 5px rgba(37, 99, 235, .12);
  }

  .pill-button {
    min-width: 64px;
    min-height: 32px;
    padding: 0 12px;
    border-radius: 999px;
    border-color: #d8dee8;
    color: #344054;
    background: rgba(255, 255, 255, .76);
    font-size: .76rem;
    font-weight: 800;
  }

  .pill-button.primary {
    border-color: #bfdbfe;
    color: #1d4ed8;
    background: #eaf2ff;
  }

  .compact-tools-button {
    width: 34px;
    min-width: 34px;
    min-height: 30px;
    padding: 0;
    border-radius: 10px;
    font-size: .9rem;
    line-height: 1;
  }

  .overlay-tools-panel {
    display: grid;
    gap: 8px;
    margin: 8px 8px 0;
    border: 1px solid rgba(210, 217, 228, .66);
    border-radius: 11px;
    padding: 8px;
    background: rgba(255, 255, 255, .64);
  }

  .mini-capture {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 8px;
    padding: 0;
    border-bottom: 0;
  }

  .mini-capture button {
    min-height: 38px;
    border-radius: 10px;
    border-color: #d8dee8;
    color: #344054;
    background: rgba(255, 255, 255, .74);
  }

  .mini-capture button.active {
    border-color: #93c5fd;
    color: #1d4ed8;
    background: #eff6ff;
  }

  .mini-capture span,
  .mini-capture small {
    display: block;
  }

  .mini-capture small {
    margin-top: 2px;
    color: #667085;
    font-size: .66rem;
  }

  .answer-mode-switch {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 4px;
    padding: 3px;
    border: 1px solid rgba(210, 217, 228, .66);
    border-radius: 9px;
    background: rgba(248, 250, 252, .62);
  }

  .answer-mode-switch button {
    min-height: 28px;
    border: 0;
    border-radius: 7px;
    color: #475467;
    background: transparent;
    font-size: .72rem;
    font-weight: 700;
    cursor: pointer;
  }

  .answer-mode-switch button.active {
    color: #0f172a;
    background: rgba(255, 255, 255, .82);
    box-shadow: 0 1px 3px rgba(15, 23, 42, .10);
  }

  .overlay-tool-actions {
    display: flex;
    flex-wrap: wrap;
    justify-content: flex-end;
    gap: 8px;
    padding-top: 8px;
    border-top: 1px solid rgba(210, 217, 228, .66);
  }

  .mobile-tools-hint {
    display: block;
    min-width: 0;
    overflow: hidden;
    color: #667085;
    font-size: .68rem;
    font-weight: 750;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .manual-prompt-card,
  .code-workspace-callout,
  .coding-confirm-card {
    margin: 8px 8px 0;
    border: 1px solid rgba(210, 217, 228, .52);
    border-radius: 11px;
    background: rgba(255, 255, 255, .48);
    box-shadow: none;
  }

  .overlay-main-card {
    display: grid;
    grid-template-rows: auto minmax(0, 1fr);
    flex: 1 1 auto;
    min-height: 0;
    overflow: hidden;
    margin: 8px 8px 0;
    border: 1px solid rgba(210, 217, 228, .52);
    border-radius: 11px;
    background: rgba(255, 255, 255, .44);
    box-shadow: none;
  }

  .app-shell.privacy-test-mode {
    min-height: 100vh;
    padding: 0;
    background: transparent;
  }

  .privacy-test-window {
    display: grid;
    grid-template-rows: 42px minmax(0, 1fr);
    width: 100vw;
    min-height: 100vh;
    overflow: hidden;
    border: 1px solid #d8dee8;
    border-radius: 12px;
    color: #111827;
    background: #ffffff;
  }

  .privacy-test-window.privacy-protected {
    border-color: rgba(20, 184, 166, .46);
    background: rgba(248, 253, 252, .58);
    backdrop-filter: blur(8px) saturate(.94);
  }

  .privacy-test-bar {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    align-items: center;
    gap: 10px;
    border-bottom: 1px solid rgba(210, 217, 228, .74);
    padding: 6px 8px 6px 12px;
    background: rgba(255, 255, 255, .72);
    cursor: grab;
  }

  .privacy-test-bar div {
    display: flex;
    align-items: center;
    gap: 8px;
    min-width: 0;
  }

  .privacy-test-bar span,
  .privacy-test-bar strong {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .privacy-test-bar span {
    color: #475467;
    font-size: .76rem;
    font-weight: 850;
    text-transform: uppercase;
  }

  .privacy-test-bar strong {
    border-radius: 999px;
    padding: 4px 8px;
    color: #0369a1;
    background: #e0f2fe;
    font-size: .72rem;
    font-weight: 900;
  }

  .privacy-test-body {
    display: grid;
    align-content: start;
    gap: 12px;
    min-height: 0;
    padding: 18px;
  }

  .privacy-signal {
    width: max-content;
    border-radius: 999px;
    padding: 5px 9px;
    color: #0f766e;
    background: #ccfbf1;
    font-size: .72rem;
    font-weight: 950;
    letter-spacing: 0;
  }

  .privacy-test-body h2 {
    margin: 0;
    color: #111827;
    font-size: 1.35rem;
    line-height: 1.1;
  }

  .privacy-test-facts {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 8px;
    margin: 0;
  }

  .privacy-test-facts div {
    min-width: 0;
    border: 1px solid #e4e7ec;
    border-radius: 10px;
    padding: 8px;
    background: rgba(255, 255, 255, .78);
  }

  .privacy-test-facts dt,
  .privacy-test-facts dd {
    overflow: hidden;
    margin: 0;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .privacy-test-facts dt {
    color: #667085;
    font-size: .68rem;
    font-weight: 850;
    text-transform: uppercase;
  }

  .privacy-test-facts dd {
    margin-top: 3px;
    color: #111827;
    font-size: .8rem;
    font-weight: 850;
  }

  .privacy-error {
    margin: 0;
    border: 1px solid #fecaca;
    border-radius: 10px;
    padding: 8px 10px;
    color: #991b1b;
    background: #fef2f2;
    font-size: .76rem;
    line-height: 1.35;
  }

  .privacy-test-actions,
  .privacy-command-row,
  .privacy-card-actions {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }

  .live-transcript-card {
    display: grid;
    gap: 6px;
    padding: 10px 12px;
    border-bottom: 1px solid rgba(210, 217, 228, .58);
  }

  .manual-prompt-card {
    display: grid;
    gap: 6px;
    padding: 8px;
  }

  .manual-prompt-card textarea {
    width: 100%;
    min-height: 42px;
    max-height: 72px;
    resize: vertical;
    border: 1px solid rgba(210, 217, 228, .96);
    border-radius: 10px;
    padding: 9px 10px;
    color: #111827;
    background: rgba(255, 255, 255, .62);
    font: inherit;
    font-size: .86rem;
    line-height: 1.35;
    outline: none;
  }

  .manual-prompt-card textarea:focus {
    border-color: #93c5fd;
    box-shadow: 0 0 0 3px rgba(147, 197, 253, .26);
  }

  .manual-prompt-actions {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
  }

  .manual-prompt-actions span {
    min-width: 0;
    overflow: hidden;
    color: #667085;
    font-size: .72rem;
    font-weight: 800;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .manual-prompt-actions div {
    display: flex;
    flex: 0 0 auto;
    gap: 8px;
    align-items: center;
  }

  .live-transcript-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
  }

  .live-transcript-head span,
  .coding-confirm-card span {
    color: #2563eb;
    font-size: .68rem;
    font-weight: 900;
    text-transform: uppercase;
  }

  .live-transcript-head em {
    border-radius: 999px;
    padding: 3px 7px;
    color: #047857;
    background: #dcfce7;
    font-size: .66rem;
    font-style: normal;
    font-weight: 900;
  }

  .live-transcript-card p,
  .live-transcript-card small {
    margin: 0;
    color: #111827;
    font-size: .86rem;
    line-height: 1.38;
  }

  .live-transcript-card small {
    color: #526071;
  }

  .live-transcript-card .muted {
    color: #667085;
  }

  .coding-confirm-card {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto auto;
    gap: 8px;
    align-items: center;
    padding: 8px;
  }

  .coding-confirm-card div {
    display: grid;
    gap: 3px;
    min-width: 0;
  }

  .coding-confirm-card strong {
    overflow: hidden;
    color: #101828;
    font-size: .8rem;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .code-workspace-callout {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    gap: 10px;
    align-items: center;
    padding: 8px;
    background: rgba(248, 251, 255, .68);
  }

  .code-workspace-callout > div:first-child {
    display: grid;
    gap: 4px;
    min-width: 0;
  }

  .code-workspace-callout-actions {
    display: flex;
    gap: 6px;
    align-items: center;
  }

  .code-workspace-callout span {
    color: #2563eb;
    font-size: .68rem;
    font-weight: 900;
    text-transform: uppercase;
  }

  .code-workspace-callout strong,
  .code-workspace-callout small {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .code-workspace-callout strong {
    color: #101828;
    font-size: .84rem;
  }

  .code-workspace-callout small {
    color: #667085;
    font-size: .72rem;
    font-weight: 750;
  }

  .answer-head span {
    color: #2563eb;
    font-size: .7rem;
    font-weight: 900;
    text-transform: uppercase;
  }

  .answer-panel {
    min-height: 0;
    max-height: none;
    overflow: auto;
    padding: 12px 14px;
  }

  .answer-head {
    display: flex;
    justify-content: space-between;
    gap: 10px;
    margin-bottom: 8px;
  }

  .answer-head em {
    color: #b45309;
    font-size: .72rem;
    font-style: normal;
  }

  .answer-panel p {
    margin: 0 0 10px;
    color: #1f2937;
    font-size: 1.02rem;
    line-height: 1.52;
  }

  .answer-panel p:first-of-type:not(.muted) {
    border-left: 3px solid #3b82f6;
    padding-left: 10px;
  }

  .answer-panel .muted {
    color: #667085;
  }

  .code-companion-window {
    display: flex;
    flex-direction: column;
    gap: 8px;
    width: 100vw;
    height: 100vh;
    padding: 8px;
    color: #e5edff;
    background: rgba(9, 15, 30, .16);
    backdrop-filter: blur(6px) saturate(.82);
    pointer-events: auto;
  }

  .code-companion-bar,
  .code-companion-drawer,
  .code-companion-notes {
    border: 1px solid rgba(148, 163, 184, .24);
    border-radius: 10px;
    background: rgba(15, 23, 42, .66);
    box-shadow: none;
  }

  .code-companion-bar {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    gap: 8px;
    align-items: center;
    min-height: 38px;
    padding: 6px 8px 6px 10px;
    cursor: grab;
    user-select: none;
  }

  .code-drag-zone {
    display: grid;
    grid-template-columns: auto auto minmax(0, 1fr);
    align-items: center;
    gap: 8px;
    min-width: 0;
    min-height: 30px;
    cursor: grab;
  }

  .code-drag-zone:active {
    cursor: grabbing;
  }

  .code-companion-bar span,
  .code-companion-drawer span,
  .code-companion-notes span {
    color: #93c5fd;
    font-size: .68rem;
    font-weight: 900;
    text-transform: uppercase;
  }

  .code-companion-bar .move-grip {
    color: #94a3b8;
    font-size: 1rem;
    line-height: 1;
    text-transform: none;
  }

  .code-companion-bar strong {
    overflow: hidden;
    color: #f8fafc;
    font-size: .82rem;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .icon-button {
    min-width: 34px;
    width: 34px;
    min-height: 30px;
    padding: 0;
    border-radius: 8px;
  }

  .code-window-actions {
    display: flex;
    gap: 6px;
    align-items: center;
  }

  .code-window-actions .icon-button.active {
    border-color: rgba(147, 197, 253, .56);
    color: #dbeafe;
    background: rgba(37, 99, 235, .22);
  }

  .code-companion-drawer {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    gap: 8px;
    align-items: stretch;
    padding: 8px;
  }

  .code-companion-prompt-field {
    display: grid;
    gap: 6px;
    min-width: 0;
  }

  .code-companion-prompt-head {
    display: flex;
    justify-content: space-between;
    gap: 8px;
  }

  .code-companion-drawer em,
  .code-companion-hint {
    color: #cbd5e1;
    font-size: .68rem;
    font-style: normal;
    font-weight: 760;
  }

  .code-companion-drawer textarea {
    min-height: 58px;
    max-height: 96px;
    resize: vertical;
    border-color: rgba(148, 163, 184, .36);
    color: #e5edff;
    background: rgba(2, 6, 23, .38);
    font-size: .8rem;
  }

  .code-companion-actions {
    display: grid;
    gap: 6px;
    align-content: end;
    min-width: 72px;
  }

  .code-companion-actions button {
    min-width: 72px;
    min-height: 28px;
  }

  .code-companion-hint {
    grid-column: 1 / -1;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .code-companion-output {
    display: grid;
    flex: 1 1 auto;
    grid-auto-rows: minmax(0, 1fr);
    gap: 0;
    min-height: 0;
    overflow: hidden;
  }

  .companion-code-pane {
    height: 100%;
    min-height: 0;
    max-height: none;
    overflow: hidden;
  }

  .companion-code-pane .syntax-code {
    height: 100%;
    min-height: 0;
    max-height: none;
  }

  .code-companion-notes {
    grid-column: 1 / -1;
    display: grid;
    gap: 6px;
    max-height: 112px;
    overflow: auto;
    margin-top: 2px;
    padding: 8px 10px;
    background: rgba(15, 23, 42, .52);
  }

  .code-companion-notes p {
    margin: 0;
    color: #e5edff;
    font-size: .78rem;
    line-height: 1.42;
  }

  .code-companion-mode .workspace-code-pane {
    background: rgba(11, 16, 32, .82);
    border-color: rgba(148, 163, 184, .26);
  }

  .code-companion-mode .workspace-code-pane header {
    border-bottom-color: rgba(148, 163, 184, .2);
    background: rgba(17, 24, 39, .68);
  }

  .code-companion-mode .syntax-code {
    background: rgba(11, 16, 32, .78);
  }

  .ghost,
  .secondary {
    border-color: #d8dee8;
    color: #1d4ed8;
    background: rgba(255, 255, 255, .86);
  }

  .danger {
    border-color: #dc2626;
    background: #dc2626;
  }

  .drawer-backdrop {
    position: fixed;
    inset: 0;
    display: block;
    background: #f7f8fb;
    pointer-events: auto;
    z-index: 10;
  }

  .drawer {
    display: grid;
    grid-template-rows: auto auto minmax(0, 1fr);
    gap: 16px;
    width: 100vw;
    height: 100%;
    padding: 18px 22px 22px;
    color: #111827;
    background: #f7f8fb;
    box-shadow: none;
  }

  .drawer h2 {
    margin-bottom: 0;
    color: #111827;
    font-size: 1.35rem;
    letter-spacing: 0;
  }

  .drawer-section {
    overflow: auto;
    display: grid;
    align-content: start;
    gap: 14px;
    padding-right: 2px;
  }

  .stack {
    display: grid;
    gap: 9px;
  }

  .inline-input {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    gap: 8px;
  }

  .jd-list {
    display: grid;
    gap: 8px;
  }

  .jd-list button {
    display: grid;
    gap: 3px;
    min-height: 58px;
    border: 1px solid #dde3ec;
    border-radius: 10px;
    color: #1f2937;
    text-align: left;
    background: #ffffff;
  }

  .jd-list button.active {
    border-color: #93c5fd;
    background: #eff6ff;
  }

  .jd-list small {
    color: #667085;
  }

  .editor,
  .toolbar,
  .context-debug {
    display: grid;
    gap: 10px;
  }

  .toolbar {
    grid-template-columns: repeat(3, auto);
    justify-content: start;
  }

  dt {
    color: #667085;
    font-size: .75rem;
    font-weight: 800;
    text-transform: uppercase;
  }

  dd {
    margin: 4px 0 0;
    line-height: 1.4;
    word-break: break-word;
  }

  .context-debug p {
    border: 1px solid #e8edf4;
    border-radius: 10px;
    padding: 10px;
    color: #475467;
    background: #f8fafc;
    font-size: .86rem;
  }

  .facts-list {
    display: grid;
    gap: 10px;
  }

  .facts-list > p {
    border: 1px solid #e8edf4;
    border-radius: 10px;
    padding: 10px;
    background: #f8fafc;
  }

  .facts-list p {
    margin-bottom: 0;
    color: #475467;
    line-height: 1.42;
    font-size: .88rem;
  }

  .score-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    color: #1f2937;
  }

  .score-row span {
    color: #1d4ed8;
    font-size: .84rem;
    font-weight: 800;
  }

  .console-chat-layout {
    grid-template-columns: 270px minmax(0, 1fr);
    gap: 14px;
    min-height: 0;
  }

  .profile-layout {
    position: relative;
    overflow: hidden;
    grid-template-columns: minmax(260px, 320px) minmax(0, 1fr);
  }

  .profile-layout.profile-list-closed {
    grid-template-columns: minmax(0, 1fr);
  }

  .knowledge-sidebar,
  .chat-workbench {
    min-height: 0;
    border: 1px solid #dde3ec;
    border-radius: 10px;
    background: #ffffff;
  }

  .knowledge-sidebar {
    overflow: auto;
    display: grid;
    align-content: start;
    gap: 14px;
    padding: 14px;
  }

  .profile-sidebar {
    grid-template-rows: auto auto minmax(0, 1fr) auto;
  }

  .empty-note {
    margin: 0;
    color: #475467;
    font-size: .84rem;
    line-height: 1.38;
  }

  .chat-workbench {
    display: grid;
    grid-template-rows: minmax(0, 1fr) auto auto;
    overflow: hidden;
  }

  .chat-workbench.with-topbar {
    grid-template-rows: auto minmax(0, 1fr) auto;
  }

  .chat-topbar {
    display: grid;
    grid-template-columns: auto minmax(0, 1fr) minmax(116px, 150px);
    gap: 10px;
    align-items: center;
    border-bottom: 1px solid #e8edf4;
    padding: 10px 12px;
    background: #ffffff;
  }

  .chat-thread {
    overflow: auto;
    display: grid;
    align-content: start;
    gap: 12px;
    padding: 18px;
  }

  .chat-bubble {
    display: grid;
    gap: 10px;
    max-width: 78%;
    border: 1px solid #e8edf4;
    border-radius: 10px;
    padding: 12px 14px;
    background: #f8fafc;
  }

  .chat-bubble.from-user {
    justify-self: end;
    border-color: #bfdbfe;
    background: #eff6ff;
  }

  .chat-bubble p {
    margin: 0;
    color: #1f2937;
    line-height: 1.48;
    white-space: pre-wrap;
  }

  .review-card {
    display: grid;
    gap: 9px;
    border-top: 1px solid rgba(37, 99, 235, .16);
    padding-top: 10px;
  }

  .followups {
    display: flex;
    flex-wrap: wrap;
    gap: 7px;
  }

  .followups button {
    min-height: 30px;
    border-radius: 8px;
    font-size: .78rem;
  }

  .chat-composer {
    display: grid;
    gap: 10px;
    border-top: 1px solid #e8edf4;
    padding: 12px;
    background: #ffffff;
  }

  .composer-toolbar {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    gap: 10px;
    align-items: center;
  }

  .profile-detail-backdrop {
    position: absolute;
    inset: 0;
    z-index: 20;
    display: grid;
    place-items: center;
    padding: 22px;
    background: rgba(247, 248, 251, .82);
    backdrop-filter: blur(10px);
  }

  .profile-detail-panel {
    display: grid;
    align-content: start;
    gap: 10px;
    width: min(920px, 100%);
    height: min(680px, 100%);
    border: 1px solid #dde3ec;
    border-radius: 14px;
    padding: 18px;
    background: #ffffff;
    overflow: auto;
  }

  .profile-detail-panel header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 14px;
  }

  .profile-detail-panel header div {
    display: grid;
    gap: 4px;
  }

  .profile-detail-panel header span {
    color: #667085;
    font-size: .72rem;
    font-weight: 900;
    text-transform: uppercase;
  }

  .profile-detail-panel h3 {
    margin: 0;
    color: #111827;
    font-size: 1.15rem;
  }

  .profile-detail-panel textarea {
    min-height: 120px;
    resize: none;
  }

  .profile-detail-form {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 12px;
  }

  .profile-detail-form label,
  .profile-raw-editor {
    display: grid;
    gap: 7px;
    min-width: 0;
  }

  .profile-detail-form label.wide-field {
    grid-column: 1 / -1;
  }

  .profile-detail-form input,
  .profile-detail-form textarea,
  .profile-raw-editor textarea {
    width: 100%;
    border-color: #dfe6f2;
    border-radius: 13px;
    background: #fbfcff;
    color: #172033;
    font-size: .86rem;
  }

  .profile-detail-form textarea {
    min-height: 86px;
  }

  .profile-detail-tabs {
    overflow-x: auto;
  }

  .profile-detail-overview,
  .profile-detail-list {
    display: grid;
    gap: 12px;
  }

  .detail-hero,
  .profile-detail-list article,
  .profile-detail-cta {
    display: grid;
    gap: 10px;
    border: 1px solid #e3e9f4;
    border-radius: 12px;
    padding: 12px;
    background: #fbfcff;
  }

  .detail-hero {
    grid-template-columns: auto minmax(0, 1fr);
    align-items: start;
  }

  .detail-hero strong,
  .profile-detail-list strong,
  .profile-detail-cta strong {
    color: #101828;
    font-size: .98rem;
    line-height: 1.25;
  }

  .detail-hero span,
  .profile-detail-list span,
  .profile-detail-list em {
    color: #667085;
    font-size: .74rem;
    font-style: normal;
    font-weight: 800;
  }

  .detail-hero p,
  .profile-detail-list p,
  .profile-detail-cta p {
    margin: 0;
    color: #526071;
    font-size: .84rem;
    line-height: 1.45;
  }

  .profile-detail-list article > div {
    display: flex;
    align-items: start;
    justify-content: space-between;
    gap: 12px;
  }

  .profile-raw-editor {
    border: 1px solid #e3e9f4;
    border-radius: 14px;
    padding: 10px 12px;
    background: #fbfcff;
  }

  .profile-raw-editor summary {
    cursor: pointer;
    color: #526071;
    font-size: .78rem;
    font-weight: 900;
  }

  .source-detail-panel #source-detail-content {
    min-height: 320px;
  }

  .practice-question-editor #practice-question-detail-text {
    min-height: 110px;
  }

  .practice-question-editor #practice-question-detail-goal {
    min-height: 80px;
  }

  .practice-question-editor {
    height: auto;
    max-height: min(640px, 88vh);
  }

  .profile-detail-meta {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 10px;
  }

  .profile-detail-meta div {
    display: grid;
    gap: 5px;
    border: 1px solid #e3e9f4;
    border-radius: 14px;
    padding: 11px;
    background: #fbfcff;
  }

  .profile-detail-meta span {
    color: #667085;
    font-size: .7rem;
    font-weight: 900;
    text-transform: uppercase;
  }

  .profile-detail-meta strong {
    color: #101828;
    font-size: .82rem;
    line-height: 1.28;
  }

  .profile-detail-meta p {
    margin: 0;
    color: #667085;
    font-size: .76rem;
    line-height: 1.38;
  }

  .detail-actions {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
  }

  .detail-actions div {
    display: flex;
    gap: 8px;
  }

  .console-shell {
    grid-template-columns: minmax(0, 1fr);
    gap: 0;
    padding: 0;
    background:
      radial-gradient(circle at 16% 0%, rgba(99, 102, 241, .09), transparent 30%),
      radial-gradient(circle at 88% 18%, rgba(20, 184, 166, .10), transparent 28%),
      #f8fafc;
  }

  .brand-mark {
    display: grid;
    place-items: center;
    width: 42px;
    height: 42px;
    border-radius: 14px;
    color: #ffffff;
    background: linear-gradient(135deg, #2563eb, #7c3aed);
    font-weight: 900;
  }

  .progress-line {
    overflow: hidden;
    height: 8px;
    border-radius: 999px;
    background: #edf2f7;
  }

  .progress-line i {
    display: block;
    height: 100%;
    border-radius: inherit;
    background: linear-gradient(90deg, #2563eb, #7c3aed, #14b8a6);
  }

  .console-main {
    overflow: hidden;
    display: grid;
    grid-template-rows: auto minmax(0, 1fr);
    min-width: 0;
  }

  .console-topbar {
    display: grid;
    grid-template-columns: minmax(180px, .8fr) minmax(360px, 1.2fr) auto;
    gap: 18px;
    align-items: center;
    min-height: 76px;
    border-bottom: 1px solid #e5e7f0;
    padding: 14px 24px;
    background: rgba(255, 255, 255, .76);
    cursor: grab;
  }

  .console-brand {
    display: grid;
    grid-template-columns: 40px minmax(0, 1fr);
    gap: 12px;
    align-items: center;
    min-width: 0;
  }

  .top-status {
    display: flex;
    align-items: center;
    justify-content: flex-end;
    gap: 8px;
    min-width: 0;
  }

  .console-topbar:active {
    cursor: grabbing;
  }

  .console-topbar h2 {
    margin: 0;
    color: #111827;
    font-size: 1.18rem;
  }

  .console-topbar p {
    margin: 3px 0 0;
    color: #667085;
    font-size: .82rem;
  }

  .top-tabs {
    display: grid;
    grid-template-columns: repeat(5, minmax(72px, 1fr));
    gap: 6px;
    padding: 4px;
    border: 1px solid #e2e8f0;
    border-radius: 16px;
    background: #ffffff;
  }

  .top-tabs button {
    min-height: 38px;
    border: 0;
    border-radius: 12px;
    color: #344054;
    background: transparent;
    font-weight: 800;
  }

  .top-tabs button.active {
    color: #4f46e5;
    background: #eef2ff;
  }

  .top-action {
    min-width: 118px;
  }

  .console-content {
    overflow: auto;
    min-width: 0;
    padding: 20px;
  }

  .workspace-grid {
    display: grid;
    grid-template-columns: 280px minmax(420px, 1fr) 360px;
    gap: 18px;
    min-height: 100%;
  }

  .workspace-sidebar,
  .workspace-center,
  .workspace-right,
  .review-right {
    display: grid;
    align-content: start;
    gap: 16px;
    min-width: 0;
  }

  .section-card,
  .chat-card {
    min-width: 0;
    border: 1px solid #e2e8f0;
    border-radius: 18px;
    padding: 18px;
    background: rgba(255, 255, 255, .86);
    box-shadow: 0 18px 50px rgba(15, 23, 42, .05);
  }

  .section-card h3 {
    margin: 0;
    color: #111827;
    font-size: 1rem;
  }

  .section-card h4 {
    margin: 0 0 10px;
    color: #111827;
  }

  .section-card p,
  .question-why,
  .review-summary {
    margin: 0;
    color: #475467;
    line-height: 1.52;
  }

  .primary-wide {
    width: 100%;
    min-height: 54px;
    border: 0;
    border-radius: 16px;
    background: linear-gradient(135deg, #2563eb, #7c3aed);
    font-weight: 900;
  }

  .small-button {
    min-height: 30px;
    padding: 0 12px;
    font-size: .78rem;
  }

  .card-title-row,
  .inline-actions,
  .answer-actions,
  .detail-actions {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
  }

  .structured-list,
  .source-stack,
  .bank-list,
  .question-review-list,
  .brief-list {
    display: grid;
    gap: 9px;
  }

  .upgraded-list button,
  .question-review-list button {
    min-height: 48px;
    border: 1px solid #e2e8f0;
    border-radius: 14px;
    color: #1f2937;
    text-align: left;
    background: #ffffff;
  }

  .question-review-list button {
    display: flex;
    align-items: center;
    justify-content: space-between;
  }

  .upgraded-list button.active,
  .question-review-list button.active {
    border-color: #a78bfa;
    color: #4f46e5;
    background: #f5f3ff;
  }

  .insight-card {
    background:
      radial-gradient(circle at 80% 30%, rgba(124, 58, 237, .18), transparent 36%),
      linear-gradient(135deg, #ffffff, #f8fbff);
  }

  .metric-strip {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 12px;
  }

  .metric-strip.compact {
    grid-template-columns: repeat(4, minmax(88px, 1fr));
  }

  .tone-blue {
    --tone: #2563eb;
    --tone-bg: #eff6ff;
  }

  .tone-violet {
    --tone: #6d5dfc;
    --tone-bg: #f5f3ff;
  }

  .tone-cyan {
    --tone: #0891b2;
    --tone-bg: #ecfeff;
  }

  .tone-green {
    --tone: #0f9f8f;
    --tone-bg: #ecfdf5;
  }

  .tone-amber {
    --tone: #d97706;
    --tone-bg: #fffbeb;
  }

  .tone-rose {
    --tone: #e11d48;
    --tone-bg: #fff1f2;
  }

  .count-pill,
  .score-pill {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    min-height: 30px;
    border-radius: 999px;
    padding: 0 12px;
    color: #4f46e5;
    background: #eef2ff;
    font-weight: 900;
  }

  .bot-orb {
    display: grid;
    place-items: center;
    width: 56px;
    height: 56px;
    border-radius: 20px;
    color: #ffffff;
    background: linear-gradient(135deg, #0f172a, #4f46e5);
    box-shadow: 0 12px 32px rgba(79, 70, 229, .25);
    font-weight: 900;
  }

  .chat-card {
    display: grid;
    grid-template-rows: minmax(260px, 1fr) auto;
    min-height: 560px;
    padding: 0;
    overflow: hidden;
  }

  .upgraded-thread {
    padding: 18px;
  }

  .upgraded-bubble {
    max-width: 86%;
  }

  .upgrade-composer,
  .answer-box,
  .compact-editor {
    display: grid;
    gap: 12px;
  }

  .upgrade-composer {
    border-top: 1px solid #e8edf4;
    padding: 14px;
    background: #ffffff;
  }

  .upgrade-composer textarea,
  .answer-box textarea {
    min-height: 128px;
    resize: none;
  }

  .source-stack strong,
  .connection-row span,
  .recent-row strong {
    color: #111827;
  }

  .source-stack span,
  .source-stack p,
  .connection-row em,
  .recent-row span {
    color: #667085;
    font-size: .78rem;
    font-style: normal;
  }

  .source-stack button,
  .connection-row,
  .recent-row,
  .brief-list p {
    border: 1px solid #edf1f7;
    border-radius: 12px;
    padding: 10px;
    background: #ffffff;
  }

  .interview-brief-list p {
    display: grid;
    gap: 5px;
  }

  .interview-brief-list strong,
  .resume-rewrite-panel strong {
    color: #101828;
    font-size: .8rem;
    font-weight: 900;
  }

  .interview-brief-list span,
  .resume-rewrite-panel span,
  .resume-rewrite-panel em {
    color: #667085;
    font-size: .72rem;
    font-style: normal;
    line-height: 1.4;
  }

  .resume-rewrite-panel,
  .story-coverage-map {
    display: grid;
    gap: 8px;
    border: 1px solid #e3e9f4;
    border-radius: 12px;
    padding: 10px;
    background: #fbfcff;
  }

  .resume-rewrite-panel > div {
    display: flex;
    justify-content: space-between;
    gap: 10px;
  }

  .resume-rewrite-panel p {
    display: grid;
    gap: 4px;
    margin: 0;
    color: #344054;
    font-size: .78rem;
    line-height: 1.42;
  }

  .story-coverage-map p {
    display: grid;
    grid-template-columns: minmax(0, 1fr) 26px;
    align-items: center;
    gap: 8px;
    margin: 0;
    color: #475467;
    font-size: .76rem;
  }

  .story-coverage-map span {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .story-coverage-map i {
    display: grid;
    place-items: center;
    min-width: 24px;
    height: 24px;
    border-radius: 999px;
    color: #0f766e;
    background: #dff8f5;
    font-style: normal;
    font-weight: 900;
  }

  .story-coverage-map i.empty {
    color: #b42318;
    background: #fff1f3;
  }

  .source-stack button {
    min-height: 0;
    width: 100%;
    text-align: left;
  }

  .source-stack button:hover {
    border-color: color-mix(in srgb, var(--st-primary) 28%, var(--st-border));
    background: var(--st-surface-soft);
  }

  .confirmed-evidence-list {
    display: grid;
    gap: 8px;
  }

  .confirmed-evidence-list article {
    display: grid;
    gap: 4px;
    border: 1px solid #e3e9f4;
    border-radius: 10px;
    padding: 9px;
    background: #ffffff;
  }

  .confirmed-evidence-list strong,
  .confirmed-evidence-list span,
  .confirmed-evidence-list p,
  .confirmed-evidence-list em {
    overflow: hidden;
    margin: 0;
    text-overflow: ellipsis;
  }

  .confirmed-evidence-list strong {
    color: #101828;
    font-size: .82rem;
  }

  .confirmed-evidence-list span,
  .confirmed-evidence-list p,
  .confirmed-evidence-list em {
    color: #667085;
    font-size: .72rem;
    font-style: normal;
    white-space: nowrap;
  }

  .source-editor-grid {
    display: grid;
    grid-template-columns: minmax(0, 1fr) 180px;
    gap: 12px;
  }

  .source-editor-grid label,
  .source-detail-panel label,
  .practice-question-editor label {
    display: grid;
    gap: 6px;
    color: var(--st-muted);
    font-size: .76rem;
    font-weight: 650;
  }

  .saved-question-row {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto auto;
    gap: 6px;
    align-items: center;
  }

  .saved-question-row > button:first-child {
    justify-content: flex-start;
    text-align: left;
  }

  .icon-action {
    min-width: 0;
    padding-inline: 9px;
  }

  .danger-text {
    color: var(--st-danger);
  }

  .step-title {
    display: flex;
    align-items: center;
    gap: 12px;
  }

  .step-title b {
    display: grid;
    place-items: center;
    width: 32px;
    height: 32px;
    border-radius: 11px;
    color: #ffffff;
    background: linear-gradient(135deg, #2563eb, #7c3aed);
  }

  .analysis-tabs {
    display: flex;
    flex-wrap: nowrap;
    gap: 8px;
    overflow-x: auto;
    border-bottom: 1px solid #e8edf4;
    padding-bottom: 10px;
    scrollbar-width: none;
  }

  .analysis-tabs::-webkit-scrollbar {
    display: none;
  }

  .analysis-tabs button {
    min-height: 34px;
    border-color: transparent;
    color: #475467;
    background: transparent;
    font-weight: 800;
    white-space: nowrap;
  }

  .analysis-tabs button.active {
    color: #4f46e5;
    background: #eef2ff;
  }

  .analysis-body {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(260px, .55fr);
    gap: 18px;
    margin-top: 16px;
  }

  .skill-panel {
    display: grid;
    gap: 12px;
    border: 1px solid #e8edf4;
    border-radius: 16px;
    padding: 14px;
    background: #ffffff;
  }

  .skill-row {
    display: grid;
    grid-template-columns: minmax(90px, 1fr) minmax(80px, 1fr) 42px;
    gap: 8px;
    align-items: center;
    color: #475467;
    font-size: .82rem;
  }

  .interviewer-list {
    display: grid;
    gap: 10px;
  }

  .interviewer-list button {
    display: grid;
    grid-template-columns: 42px minmax(0, 1fr) auto;
    gap: 12px;
    align-items: center;
    border: 1px solid #edf1f7;
    border-radius: 14px;
    padding: 12px;
    color: #111827;
    text-align: left;
    background: #ffffff;
  }

  .interviewer-list button.active {
    border-color: #a69bff;
    background: linear-gradient(135deg, #ffffff 0%, #faf8ff 100%);
    box-shadow: inset 3px 0 0 #5b5cf6, 0 16px 32px rgba(79, 70, 229, .08);
  }

  .avatar {
    display: grid;
    place-items: center;
    width: 42px;
    height: 42px;
    border-radius: 999px;
    color: #ffffff;
    background: linear-gradient(135deg, #0f9f8f, #4f46e5);
    font-weight: 900;
  }

  .interviewer-list strong,
  .interviewer-list span,
  .interviewer-list small {
    display: block;
  }

  .interviewer-list em {
    border-radius: 999px;
    padding: 6px 10px;
    color: #047857;
    background: #dcfce7;
    font-size: .72rem;
    font-style: normal;
    font-weight: 900;
  }

  .practice-upgrade {
    grid-template-columns: 240px minmax(0, 1fr) 300px;
  }

  .status-strip,
  .review-metrics {
    grid-template-columns: repeat(5, minmax(0, 1fr));
  }

  .current-question-card,
  .guidance-card {
    display: grid;
    gap: 16px;
  }

  .eyebrow {
    color: #4f46e5;
    font-size: .74rem;
    font-weight: 900;
    text-transform: uppercase;
  }

  .answer-box {
    border: 1px solid #e2e8f0;
    border-radius: 16px;
    padding: 12px;
    background: #ffffff;
  }

  .answer-actions span {
    color: #667085;
    font-size: .82rem;
  }

  .star-grid {
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 12px;
  }

  .star-grid div {
    display: grid;
    gap: 5px;
    border-radius: 16px;
    padding: 16px;
    background: #f8fafc;
  }

  .star-grid b {
    color: #4f46e5;
    font-size: 1.2rem;
  }

  .star-grid span {
    color: #667085;
    font-size: .82rem;
  }

  .bank-list button {
    display: grid;
    grid-template-columns: 30px minmax(0, 1fr) auto;
    gap: 10px;
    align-items: center;
    min-height: 46px;
    border: 0;
    border-radius: 12px;
    color: #1f2937;
    background: transparent;
    text-align: left;
  }

  .bank-list em {
    color: #667085;
    font-style: normal;
  }

  .review-upgrade {
    display: grid;
    gap: 18px;
  }

  .review-status-strip {
    display: grid;
    grid-template-columns: repeat(4, minmax(120px, .78fr)) minmax(260px, 1.4fr);
    gap: 12px;
  }

  .review-layout {
    display: grid;
    grid-template-columns: 250px minmax(0, 1fr) 280px;
    gap: 18px;
    align-items: start;
  }

  .review-left-stack,
  .review-right {
    display: grid;
    gap: 16px;
    min-width: 0;
  }

  .review-filter-pills {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 7px;
  }

  .review-filter-pills button {
    min-height: 34px;
    border-color: #dfe6f2;
    border-radius: 12px;
    color: #526071;
    background: #ffffff;
    font-size: .78rem;
    font-weight: 850;
  }

  .review-filter-pills button.active {
    border-color: #9388ff;
    color: #4438d8;
    background: #f4f3ff;
  }

  .question-review-list button {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    gap: 6px 10px;
    align-items: start;
    width: 100%;
    min-width: 0;
    padding: 12px;
    overflow: hidden;
  }

  .question-review-list button strong {
    display: -webkit-box;
    min-width: 0;
    overflow: hidden;
    color: #101828;
    font-size: .84rem;
    line-height: 1.28;
    overflow-wrap: anywhere;
    -webkit-box-orient: vertical;
    -webkit-line-clamp: 3;
    line-clamp: 3;
  }

  .question-review-list button span {
    justify-self: end;
    border-radius: 999px;
    padding: 5px 8px;
    color: #047857;
    background: #dff8ef;
    font-size: .76rem;
    font-weight: 900;
  }

  .question-review-list button small {
    grid-column: 1 / -1;
    color: #667085;
    font-size: .72rem;
    font-weight: 800;
  }

  .review-main-card {
    display: grid;
    gap: 16px;
  }

  :global(.review-readiness-card),
  :global(.review-questions-card),
  :global(.review-recent-card),
  :global(.coach-panel),
  :global(.theme-panel) {
    min-width: 0;
  }

  :global(.review-readiness-card) .skill-row {
    grid-template-columns: minmax(82px, 1fr) minmax(72px, 1fr) 34px;
  }

  .recent-session-list {
    display: grid;
    gap: 8px;
  }

  .recent-session-list p {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    gap: 10px;
    align-items: center;
    border: 1px solid #edf1f7;
    border-radius: 12px;
    padding: 10px;
    background: #ffffff;
  }

  .recent-session-list span {
    color: #667085;
    font-size: .78rem;
    font-weight: 850;
  }

  .recent-session-list strong {
    border-radius: 999px;
    padding: 5px 8px;
    color: #047857;
    background: #dff8ef;
    font-size: .78rem;
  }

  .review-columns {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 18px;
  }

  .review-overview-grid {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(0, 1fr) 220px;
    gap: 18px;
    align-items: start;
  }

  .review-insight-column {
    min-width: 0;
  }

  .review-insight-column h4,
  .key-moments h4 {
    margin: 0 0 10px;
    color: #101828;
    font-size: .9rem;
    font-weight: 900;
  }

  .good-line,
  .warn-line {
    margin: 8px 0;
  }

  .good-line {
    color: #047857;
  }

  .warn-line {
    color: #b45309;
  }

  .key-moments {
    display: grid;
    gap: 10px;
    border-top: 1px solid #e8edf4;
    padding-top: 14px;
  }

  .key-moments p {
    display: grid;
    grid-template-columns: 58px minmax(0, 1fr);
    gap: 10px;
  }

  .key-moment-grid {
    display: grid;
    grid-template-columns: minmax(0, 1fr) 220px;
    gap: 18px;
    align-items: start;
  }

  .key-moments span {
    color: #4f46e5;
    font-weight: 800;
  }

  .review-recording-status {
    display: grid;
    align-content: center;
    gap: 8px;
    min-height: 132px;
    border: 1px solid #dfe6f2;
    border-radius: 16px;
    padding: 14px;
    background: linear-gradient(135deg, #f8fafc 0%, #ffffff 100%);
  }

  .review-recording-status span {
    color: #667085;
    font-size: .78rem;
    font-weight: 800;
  }

  .review-recording-status strong {
    color: #101828;
    font-size: .96rem;
  }

  .review-recording-status small {
    color: #667085;
    font-size: .78rem;
    line-height: 1.36;
  }

  .coach-card {
    display: grid;
    gap: 8px;
    border: 1px solid #e8e5ff;
    border-radius: 14px;
    padding: 14px;
    background: linear-gradient(135deg, #f4f3ff 0%, #ffffff 100%);
  }

  .coach-card strong {
    color: #101828;
    font-size: .86rem;
    line-height: 1.28;
  }

  .tag-cloud {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }

  .tag-cloud button {
    display: inline-flex;
    gap: 8px;
    align-items: center;
    min-height: 34px;
    border: 1px solid transparent;
    border-radius: 999px;
    padding: 8px 10px;
    color: #4f46e5;
    background: #eef2ff;
    font-size: .82rem;
    font-weight: 800;
  }

  .tag-cloud button.active {
    border-color: #a69bff;
    color: #4438d8;
    background: #ffffff;
    box-shadow: inset 0 0 0 1px #c7d2fe, 0 10px 22px rgba(79, 70, 229, .08);
  }

  .tag-cloud em {
    color: #667085;
    font-style: normal;
  }

  .theme-detail {
    display: grid;
    gap: 10px;
    border: 1px solid #dfe6f2;
    border-radius: 16px;
    padding: 13px;
    background: #ffffff;
  }

  .theme-detail-head {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: 10px;
  }

  .theme-detail-head strong {
    color: #101828;
    font-size: .92rem;
    font-weight: 900;
  }

  .theme-detail-head span,
  .theme-detail p {
    color: #667085;
    font-size: .78rem;
    line-height: 1.42;
  }

  .theme-detail p {
    margin: 0;
  }

  .theme-row-list {
    display: grid;
    gap: 8px;
  }

  .theme-row {
    display: grid;
    gap: 5px;
    min-height: 54px;
    border: 1px solid #edf1f7;
    border-radius: 13px;
    padding: 10px;
    text-align: left;
    background: #fbfcff;
  }

  .theme-row strong {
    color: #101828;
    font-size: .82rem;
    line-height: 1.32;
  }

  .theme-row span {
    color: #667085;
    font-size: .74rem;
    font-weight: 850;
  }

  .system-page {
    display: grid;
    gap: 18px;
    max-width: 1180px;
    margin: 0 auto;
  }

  .system-grid {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 16px;
  }

  .system-connect-form {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    gap: 10px;
    align-items: end;
  }

  .system-connect-form label {
    grid-column: 1 / -1;
  }

  .system-settings-form {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 10px;
    align-items: end;
  }

  .system-settings-form label,
  .system-settings-form .checkbox-line,
  .system-settings-form .system-actions {
    grid-column: 1 / -1;
  }

  .checkbox-line {
    display: flex;
    align-items: center;
    gap: 10px;
    margin: 0;
    color: #344054;
    font-size: .84rem;
    font-weight: 800;
  }

  .checkbox-line input {
    width: 18px;
    height: 18px;
    padding: 0;
  }

  :global(.system-card) p {
    margin: 0;
    color: #526071;
    line-height: 1.48;
  }

  .system-facts {
    display: grid;
    gap: 10px;
    margin: 0;
  }

  .system-facts div {
    border-top: 1px solid #e8edf4;
    padding-top: 9px;
  }

  .system-facts div:first-child {
    border-top: 0;
    padding-top: 0;
  }

  .system-actions {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 8px;
  }

  .privacy-overlay-card {
    gap: 12px;
  }

  .privacy-command-row {
    justify-content: flex-start;
  }

  .privacy-status-grid {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 10px;
  }

  .privacy-status-grid article {
    display: grid;
    gap: 9px;
    min-width: 0;
    border: 1px solid var(--st-border);
    border-radius: 10px;
    padding: 10px;
    background: #ffffff;
  }

  .privacy-status-grid article.active {
    border-color: color-mix(in srgb, var(--st-teal) 26%, var(--st-border));
    background: var(--st-teal-soft);
  }

  .privacy-status-grid article.error {
    border-color: color-mix(in srgb, var(--st-danger) 28%, var(--st-border));
    background: var(--st-danger-soft);
  }

  .privacy-status-grid header {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    gap: 8px;
    align-items: start;
  }

  .privacy-status-grid header div,
  .privacy-status-grid dl {
    min-width: 0;
  }

  .privacy-status-grid span,
  .privacy-status-grid strong,
  .privacy-status-grid em,
  .privacy-status-grid dt,
  .privacy-status-grid dd {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .privacy-status-grid span {
    display: block;
    color: var(--st-muted);
    font-size: .7rem;
    font-weight: 850;
    text-transform: uppercase;
  }

  .privacy-status-grid strong {
    display: block;
    margin-top: 2px;
    color: var(--st-ink);
    font-size: .9rem;
  }

  .privacy-status-grid em {
    border-radius: 999px;
    padding: 4px 7px;
    color: var(--st-primary-strong);
    background: var(--st-primary-soft);
    font-size: .68rem;
    font-style: normal;
    font-weight: 850;
  }

  .privacy-status-grid dl {
    display: grid;
    gap: 5px;
    margin: 0;
  }

  .privacy-status-grid dl div {
    display: grid;
    grid-template-columns: 58px minmax(0, 1fr);
    gap: 6px;
  }

  .privacy-status-grid dt {
    color: var(--st-muted);
    font-size: .68rem;
    font-weight: 800;
  }

  .privacy-status-grid dd {
    margin: 0;
    color: var(--st-ink);
    font-size: .72rem;
    font-weight: 800;
  }

  .privacy-status-grid p {
    overflow: hidden;
    color: var(--st-danger);
    font-size: .7rem;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .privacy-card-actions {
    padding-top: 2px;
  }

  .privacy-log-panel {
    display: grid;
    gap: 5px;
    max-height: 168px;
    overflow: auto;
    border: 1px solid var(--st-border);
    border-radius: 10px;
    padding: 8px 10px;
    background: var(--st-surface-soft);
  }

  .privacy-log-panel p {
    overflow-wrap: anywhere;
    color: var(--st-muted);
    font-family: "Cascadia Code", "SFMono-Regular", Consolas, monospace;
    font-size: .7rem;
    line-height: 1.35;
  }

  /* Reference-style desktop Console overrides. Keep these last so the app window
     reads like the provided full-size desktop mockups instead of a squeezed drawer. */
  .drawer-backdrop {
    overflow: auto;
    background:
      radial-gradient(circle at 18% 0%, rgba(92, 107, 255, .11), transparent 28%),
      radial-gradient(circle at 82% 2%, rgba(45, 212, 191, .09), transparent 26%),
      linear-gradient(180deg, #fbfcff 0%, #f4f7fc 100%);
  }

  .drawer.console-shell {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    grid-template-rows: minmax(0, 1fr);
    gap: 0;
    width: 100%;
    min-width: 0;
    height: 100vh;
    min-height: 100vh;
    padding: 0;
    color: #101828;
    background:
      radial-gradient(circle at 28% 10%, rgba(94, 92, 255, .08), transparent 28%),
      radial-gradient(circle at 82% 28%, rgba(20, 184, 166, .08), transparent 26%),
      #f7f9fe;
  }

  .brand-mark {
    width: 40px;
    height: 40px;
    border-radius: 13px;
    background: linear-gradient(135deg, #4169f5 0%, #6b4dff 58%, #20b8a6 100%);
    box-shadow: 0 12px 28px rgba(75, 83, 240, .24);
  }

  .console-main {
    overflow: hidden;
    display: grid;
    grid-template-rows: 76px minmax(0, 1fr);
    min-width: 0;
  }

  .console-topbar {
    grid-template-columns: minmax(220px, .85fr) minmax(520px, 1.3fr) auto;
    gap: 20px;
    min-height: 76px;
    border-bottom: 1px solid rgba(214, 222, 235, .92);
    padding: 14px 26px;
    background: rgba(255, 255, 255, .86);
    backdrop-filter: blur(18px);
  }

  .console-brand {
    grid-template-columns: 40px minmax(0, 1fr);
  }

  .top-status {
    min-width: 260px;
  }

  .console-topbar h2 {
    color: #101828;
    font-size: 1.42rem;
    font-weight: 900;
  }

  .console-topbar p {
    color: #667085;
    font-size: .86rem;
  }

  .top-tabs {
    display: flex;
    justify-content: center;
    gap: 16px;
    border: 0;
    border-radius: 0;
    padding: 0;
    background: transparent;
  }

  .top-tabs button {
    min-width: 108px;
    min-height: 44px;
    border: 0;
    border-radius: 14px;
    color: #344054;
    background: transparent;
    font-weight: 850;
  }

  .top-tabs button.active {
    color: #4438d8;
    background: linear-gradient(180deg, #f0f1ff 0%, #ffffff 100%);
    box-shadow: inset 0 -3px 0 #5b5cf6, 0 12px 28px rgba(79, 70, 229, .08);
  }

  .top-action {
    min-width: 116px;
    border-color: #cfd8ff;
    color: #4438d8;
    background: #ffffff;
  }

  .console-content {
    overflow: auto;
    padding: 20px;
  }

  .workspace-grid {
    display: grid;
    grid-template-columns: 260px minmax(660px, 1fr) 380px;
    gap: 18px;
    min-height: calc(100vh - 116px);
  }

  .profile-upgrade {
    grid-template-columns: minmax(0, 2fr) minmax(340px, 1fr);
  }

  .jd-upgrade {
    align-items: start;
    grid-template-columns: 238px minmax(0, 1fr) 340px;
  }

  .practice-upgrade {
    grid-template-columns: 240px minmax(0, 1fr) 300px;
  }

  .review-layout {
    grid-template-columns: 250px minmax(0, 1fr) 280px;
    gap: 18px;
  }

  .section-card,
  .chat-card {
    border: 1px solid rgba(214, 222, 235, .95);
    border-radius: 16px;
    background: rgba(255, 255, 255, .94);
    box-shadow: 0 20px 48px rgba(15, 23, 42, .055);
  }

  .section-card {
    padding: 18px;
  }

  .section-card h3 {
    color: #101828;
    font-size: 1rem;
    font-weight: 900;
    letter-spacing: 0;
  }

  .section-card p,
  .question-why,
  .review-summary {
    color: #526071;
    font-size: .9rem;
    line-height: 1.58;
    white-space: pre-line;
  }

  .primary-wide {
    min-height: 50px;
    border: 0;
    border-radius: 15px;
    color: #ffffff;
    background: linear-gradient(135deg, #3d7bfd 0%, #5c5cff 48%, #7b4df7 100%);
    box-shadow: 0 16px 34px rgba(76, 92, 245, .22);
  }

  .source-button {
    display: grid;
    gap: 3px;
    align-content: center;
    text-align: left;
    padding: 0 18px;
  }

  .source-button strong,
  .source-button small {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .source-button small {
    color: rgba(255, 255, 255, .78);
    font-size: .78rem;
    font-weight: 750;
  }

  .profile-card-action-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    color: #667085;
    font-size: .78rem;
    font-weight: 800;
  }

  .profile-category-list {
    display: grid;
    gap: 8px;
  }

  .profile-category-list button {
    position: relative;
    overflow: hidden;
    display: grid;
    grid-template-columns: auto minmax(0, 1fr) auto;
    gap: 10px;
    align-items: center;
    min-height: 58px;
    border: 1px solid #dfe6f2;
    border-radius: 14px;
    padding: 10px 11px;
    color: #344054;
    text-align: left;
    background: #ffffff;
    box-shadow: 0 8px 18px rgba(15, 23, 42, .025);
  }

  .profile-category-list button::before {
    content: "";
    position: absolute;
    inset: 10px auto 10px 0;
    width: 3px;
    border-radius: 999px;
    background: transparent;
  }

  .profile-category-list button.active {
    border-color: #9388ff;
    color: #4438d8;
    background: linear-gradient(135deg, #f4f3ff 0%, #ffffff 100%);
    box-shadow: 0 14px 28px rgba(79, 70, 229, .08);
  }

  .profile-category-list button.active::before {
    background: #5b5cf6;
  }

  .profile-category-list span {
    display: grid;
    gap: 3px;
    min-width: 0;
  }

  .profile-category-list strong,
  .profile-category-list small,
  .profile-category-list em {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .profile-category-list strong {
    color: inherit;
    font-size: .86rem;
    font-weight: 900;
    line-height: 1.18;
    white-space: normal;
  }

  .profile-category-list small {
    color: #667085;
    font-size: .72rem;
    line-height: 1.25;
    white-space: normal;
  }

  .profile-category-list em {
    min-width: 30px;
    border-radius: 999px;
    padding: 5px 8px;
    color: #4438d8;
    text-align: center;
    background: #eef2ff;
    font-size: .76rem;
    font-style: normal;
    font-weight: 900;
  }

  .profile-category-detail {
    display: grid;
    gap: 10px;
    border: 1px solid #dfe6f2;
    border-radius: 15px;
    padding: 12px;
    background: linear-gradient(135deg, #ffffff 0%, #f8fbff 100%);
  }

  .profile-category-detail > div:first-child {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
  }

  .profile-category-detail strong {
    color: #101828;
    font-size: .9rem;
    font-weight: 900;
  }

  .profile-category-detail span {
    color: #5b5cf6;
    font-size: .74rem;
    font-weight: 900;
    white-space: nowrap;
  }

  .profile-category-detail p {
    margin: 0;
    color: #526071;
    font-size: .8rem;
    line-height: 1.45;
  }

  .profile-quality-strip {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 7px;
  }

  .profile-quality-strip span {
    display: grid;
    gap: 2px;
    border: 1px solid #e3e9f4;
    border-radius: 10px;
    padding: 8px;
    color: #526071;
    background: #ffffff;
    font-size: .72rem;
    font-weight: 800;
    text-transform: none;
    white-space: normal;
  }

  .profile-quality-strip b {
    color: #101828;
    font-size: .95rem;
    line-height: 1;
  }

  .profile-category-actions {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 8px;
  }

  .readiness-score {
    display: flex;
    align-items: end;
    justify-content: space-between;
    gap: 12px;
  }

  .readiness-score strong {
    color: #101828;
    font-size: 2rem;
    line-height: .95;
  }

  .readiness-score span {
    color: #0f9f8f;
    font-size: .78rem;
    font-weight: 900;
    text-align: right;
  }

  .profile-metric-row {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 10px;
  }

  .chat-card.profile-chat-card {
    display: grid;
    grid-template-rows: auto minmax(0, 1fr) auto;
    min-height: calc(100vh - 128px);
    overflow: hidden;
  }

  .profile-chat-head {
    display: grid;
    position: sticky;
    top: 0;
    z-index: 5;
    order: 1;
    grid-template-columns: minmax(0, 1fr) minmax(360px, .9fr);
    gap: 16px;
    align-items: start;
    border-bottom: 1px solid #e3e9f4;
    padding: 18px;
    background: linear-gradient(180deg, #ffffff, #f9fbff);
  }

  .profile-flow-panel {
    order: 2;
  }

  .profile-chat-head h3 {
    margin: 4px 0 6px;
    color: #101828;
    font-size: 1.15rem;
    font-weight: 900;
  }

  .profile-chat-head p {
    margin: 0;
    color: #526071;
    font-size: .9rem;
    line-height: 1.5;
  }

  .profile-chat-metrics {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 10px;
  }

  .upgraded-thread.profile-thread {
    order: 4;
    align-content: start;
    min-height: 0;
    background:
      linear-gradient(180deg, rgba(248, 250, 255, .72), rgba(255, 255, 255, .92));
  }

  .profile-message {
    max-width: 86%;
  }

  .profile-message .message-label {
    color: #5b5cf6;
    font-size: .72rem;
    font-weight: 900;
    text-transform: uppercase;
  }

  .profile-message.from-user .message-label {
    color: #4438d8;
    text-align: right;
  }

  .profile-message.advice-message {
    border-color: #c9d7ff;
    background: linear-gradient(135deg, #ffffff 0%, #f5f7ff 100%);
    box-shadow: inset 3px 0 0 #5b5cf6, 0 14px 30px rgba(79, 70, 229, .08);
  }

  .audit-badge-row {
    display: flex;
    align-items: center;
    gap: 8px;
    margin-bottom: 8px;
  }

  .audit-badge-row b {
    display: grid;
    place-items: center;
    width: 24px;
    height: 24px;
    border-radius: 9px;
    color: #ffffff;
    background: linear-gradient(135deg, #4f46e5, #0891b2);
    font-size: .66rem;
  }

  .audit-badge-row strong {
    color: #172033;
    font-size: .8rem;
    font-weight: 900;
  }

  .audit-badge-row em {
    margin-left: auto;
    border-radius: 999px;
    padding: 4px 7px;
    color: #0f766e;
    background: #dff8f3;
    font-size: .66rem;
    font-style: normal;
    font-weight: 850;
  }

  .profile-review-card {
    border-top-color: rgba(91, 92, 246, .18);
  }

  .upgrade-composer.profile-composer-box {
    position: sticky;
    top: 86px;
    z-index: 4;
    order: 3;
    border: 1px solid #d8e1ef;
    border-top: 1px solid #d8e1ef;
    border-radius: 16px;
    margin: 0 14px 14px;
    background: #ffffff;
    box-shadow: 0 16px 34px rgba(31, 41, 55, .07);
  }

  .upgrade-composer.profile-composer-box textarea {
    min-height: 112px;
    border: 0;
    padding: 12px;
    background: #ffffff;
  }

  .upgrade-composer.profile-composer-box textarea:focus {
    box-shadow: none;
  }

  .profile-composer-footer {
    display: grid;
    grid-template-columns: auto minmax(0, 1fr) auto;
    gap: 10px;
    align-items: center;
  }

  .composer-asset-row {
    display: flex;
    flex-wrap: wrap;
    gap: 7px;
  }

  .composer-asset-row button {
    min-height: 32px;
    border-color: #d7e3f4;
    background: #f8fbff;
    color: #22577a;
    font-size: .78rem;
  }

  .profile-composer-footer > span {
    min-width: 0;
    color: #667085;
    font-size: .82rem;
    line-height: 1.35;
  }

  .profile-flow-panel {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    gap: 14px;
    align-items: center;
    margin: 0 18px 12px;
    border: 1px solid #dfe6f2;
    border-radius: 16px;
    padding: 12px 14px;
    background: linear-gradient(135deg, #ffffff 0%, #f8fbff 100%);
    box-shadow: 0 10px 24px rgba(15, 23, 42, .04);
  }

  .profile-flow-panel div {
    display: grid;
    gap: 4px;
    min-width: 0;
  }

  .profile-flow-panel span,
  .profile-confirmation-inline span,
  .candidate-flow-status span,
  .candidate-field-grid span,
  .candidate-draft-editor > span,
  .profile-detail-form label > span {
    color: #667085;
    font-size: .7rem;
    font-weight: 900;
    letter-spacing: 0;
    text-transform: uppercase;
  }

  .profile-flow-panel strong {
    overflow: hidden;
    color: #172033;
    font-size: .86rem;
    line-height: 1.35;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .profile-flow-panel em {
    border-radius: 999px;
    padding: 7px 10px;
    color: #2854c5;
    background: #eef4ff;
    font-size: .76rem;
    font-style: normal;
    font-weight: 900;
  }

  .profile-candidate-deck {
    display: grid;
    gap: 12px;
    margin: 0 14px 12px;
    border: 1px solid #cfd8ff;
    border-radius: 18px;
    padding: 14px;
    background:
      linear-gradient(135deg, rgba(245, 247, 255, .98), rgba(244, 253, 250, .96)),
      #ffffff;
    box-shadow: 0 18px 40px rgba(40, 72, 140, .09);
  }

  .profile-candidate-deck header,
  .profile-candidate-deck footer,
  .candidate-conversation-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
  }

  .profile-candidate-deck header > div:first-child {
    min-width: 0;
  }

  .profile-candidate-deck h4 {
    overflow: hidden;
    margin: 3px 0 4px;
    color: #101828;
    font-size: .98rem;
    font-weight: 900;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .profile-candidate-deck p {
    margin: 0;
    color: #526071;
    font-size: .8rem;
    line-height: 1.42;
  }

  .candidate-progress-pill {
    display: flex;
    align-items: baseline;
    justify-content: center;
    min-width: 62px;
    border: 1px solid #dbe5f5;
    border-radius: 999px;
    padding: 8px 11px;
    background: #ffffff;
    color: #4f46e5;
    font-weight: 900;
  }

  .candidate-progress-pill span {
    color: #667085;
    font-size: .76rem;
  }

  .candidate-flow-status {
    display: grid;
    gap: 5px;
    border: 1px solid #e1e8f5;
    border-radius: 14px;
    padding: 11px 12px;
    background: #ffffff;
  }

  .candidate-flow-status p {
    color: #172033;
    font-size: .84rem;
    font-weight: 750;
  }

  .candidate-field-grid {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 10px;
  }

  .candidate-field-grid > div {
    display: grid;
    gap: 5px;
    min-width: 0;
    border: 1px solid #e5ebf5;
    border-radius: 13px;
    padding: 10px;
    background: rgba(255, 255, 255, .72);
  }

  .candidate-field-grid strong {
    overflow: hidden;
    color: #172033;
    font-size: .8rem;
    line-height: 1.35;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .candidate-draft-editor {
    display: grid;
    gap: 7px;
  }

  .icon-button {
    width: 34px;
    min-width: 34px;
    height: 34px;
    padding: 0;
    border-radius: 999px;
    font-size: 1.1rem;
  }

  .profile-candidate-deck textarea {
    min-height: 118px;
    border: 1px solid #d9e2f2;
    border-radius: 14px;
    padding: 12px;
    background: #ffffff;
    color: #172033;
    font-size: .86rem;
    line-height: 1.5;
    resize: vertical;
  }

  .candidate-evidence-grid {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
    gap: 10px;
  }

  .candidate-evidence-grid > div {
    display: grid;
    gap: 7px;
    border: 1px solid #e2e9f4;
    border-radius: 14px;
    padding: 11px;
    background: rgba(255, 255, 255, .76);
  }

  .candidate-evidence-grid span {
    color: #667085;
    font-size: .7rem;
    font-weight: 900;
    text-transform: uppercase;
  }

  .candidate-evidence-grid button {
    min-height: 30px;
    justify-content: flex-start;
    border-radius: 9px;
    color: #2854c5;
    text-align: left;
    font-size: .74rem;
    white-space: normal;
  }

  .candidate-conversation-row input {
    min-width: 0;
    min-height: 38px;
    border-color: #d9e2f2;
    border-radius: 12px;
    background: #ffffff;
  }

  .profile-candidate-deck footer {
    justify-content: flex-end;
  }

  .profile-candidate-deck footer button:last-child {
    background: linear-gradient(135deg, #4f46e5, #0891b2);
    box-shadow: 0 10px 20px rgba(8, 145, 178, .18);
  }

  .profile-confirmation-inline {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    gap: 10px;
    align-items: center;
    border: 1px solid #d8dcff;
    border-radius: 15px;
    padding: 11px 12px;
    background: linear-gradient(135deg, #f7f7ff 0%, #ffffff 100%);
  }

  .profile-confirmation-inline div {
    display: grid;
    gap: 4px;
    min-width: 0;
  }

  .profile-confirmation-inline strong {
    overflow: hidden;
    color: #172033;
    font-size: .86rem;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .profile-confirmation-inline p {
    overflow: hidden;
    margin: 0;
    color: #526071;
    font-size: .76rem;
    line-height: 1.35;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .profile-confirmation-inline em {
    border-radius: 999px;
    padding: 6px 9px;
    color: #0f766e;
    background: #dff8f3;
    font-size: .72rem;
    font-style: normal;
    font-weight: 900;
    text-transform: capitalize;
  }

  .profile-record-header {
    display: grid;
    grid-template-columns: auto minmax(0, 1fr) auto;
    gap: 12px;
    align-items: start;
  }

  .profile-record-header div {
    min-width: 0;
  }

  .profile-record-header h3 {
    margin: 2px 0 3px;
    color: #101828;
    font-size: 1.05rem;
    font-weight: 900;
  }

  .profile-record-header p {
    margin: 0;
    color: #667085;
    font-size: .78rem;
    line-height: 1.42;
  }

  .profile-record-header > strong {
    min-width: 34px;
    border-radius: 999px;
    padding: 6px 9px;
    color: #4438d8;
    text-align: center;
    background: #eef2ff;
    font-size: .78rem;
  }

  .profile-record-toolbar {
    display: grid;
    grid-template-columns: minmax(0, 1fr) 94px;
    gap: 8px;
  }

  .profile-record-toolbar input,
  .profile-record-toolbar select {
    min-width: 0;
    min-height: 38px;
    border-color: #dfe6f2;
    border-radius: 12px;
    background: #fbfcff;
    color: #344054;
    font-size: .82rem;
  }

  .profile-record-list {
    display: grid;
    gap: 10px;
  }

  .profile-record-card {
    display: grid;
    grid-template-columns: auto minmax(0, 1fr);
    gap: 11px;
    min-width: 0;
    border: 1px solid #dfe6f2;
    border-radius: 16px;
    padding: 14px;
    text-align: left;
    background: #ffffff;
    box-shadow: 0 9px 22px rgba(15, 23, 42, .035);
  }

  .profile-record-card:first-child {
    border-color: #9db8ff;
    background: linear-gradient(180deg, #ffffff, #fbfdff);
    box-shadow: inset 3px 0 0 #4f46e5, 0 16px 34px rgba(79, 70, 229, .08);
  }

  .profile-record-card.readonly {
    cursor: pointer;
  }

  .profile-record-card span {
    display: grid;
    gap: 5px;
    min-width: 0;
  }

  .profile-record-card strong,
  .profile-record-card small,
  .profile-record-card p {
    overflow: hidden;
    margin: 0;
    text-overflow: ellipsis;
  }

  .profile-record-card strong {
    color: #101828;
    font-size: .9rem;
    font-weight: 900;
    line-height: 1.28;
  }

  .profile-record-card small {
    color: #667085;
    font-size: .76rem;
    white-space: nowrap;
  }

  .profile-record-card p {
    display: -webkit-box;
    color: #526071;
    font-size: .8rem;
    line-height: 1.42;
    -webkit-box-orient: vertical;
    -webkit-line-clamp: 2;
    line-clamp: 2;
  }

  .profile-record-card em {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    font-style: normal;
  }

  .profile-record-card b {
    border-radius: 8px;
    padding: 4px 7px;
    color: #2854c5;
    background: #eef6ff;
    font-size: .7rem;
    line-height: 1;
  }

  .bot-orb {
    width: 58px;
    height: 58px;
    border-radius: 20px;
    background:
      radial-gradient(circle at 45% 35%, #67e8f9 0 10%, transparent 11%),
      linear-gradient(135deg, #111827 0%, #3f3dbe 68%, #18a999 100%);
    box-shadow: 0 0 0 8px #eef2ff, 0 18px 36px rgba(79, 70, 229, .24);
  }

  .metric-strip {
    gap: 12px;
  }

  .metric-strip.compact {
    grid-template-columns: repeat(4, minmax(100px, 1fr));
  }

  .upgraded-list button,
  .question-review-list button {
    border-color: #dfe6f2;
    border-radius: 14px;
    background: #ffffff;
    box-shadow: 0 8px 18px rgba(15, 23, 42, .025);
  }

  .upgraded-list button.active,
  .question-review-list button.active {
    border-color: #9388ff;
    color: #4438d8;
    background: linear-gradient(135deg, #f4f3ff 0%, #ffffff 100%);
    box-shadow: inset 3px 0 0 #5b5cf6, 0 14px 28px rgba(79, 70, 229, .08);
  }

  .chat-card {
    grid-template-rows: minmax(360px, 1fr) auto;
    min-height: 610px;
  }

  .upgraded-thread {
    padding: 22px;
    background:
      linear-gradient(180deg, rgba(248, 250, 255, .65), rgba(255, 255, 255, .9));
  }

  .chat-bubble {
    border-radius: 18px 18px 18px 8px;
    border-color: #e3e9f4;
    background: #ffffff;
    box-shadow: 0 12px 28px rgba(15, 23, 42, .045);
  }

  .chat-bubble.from-user {
    border-color: #d8dcff;
    border-radius: 18px 18px 8px 18px;
    background: #f3f4ff;
  }

  .upgrade-composer {
    gap: 12px;
    border-top: 1px solid #e3e9f4;
    padding: 16px;
    background: #ffffff;
  }

  .upgrade-composer textarea,
  .answer-box textarea {
    border-color: #dfe6f2;
    border-radius: 16px;
    background: #fbfcff;
    color: #101828;
  }

  .composer-toolbar {
    grid-template-columns: minmax(160px, .4fr) minmax(160px, .4fr) auto;
  }

  .step-card {
    padding: 24px;
  }

  .step-title b {
    width: 34px;
    height: 34px;
    border-radius: 12px;
    background: linear-gradient(135deg, #3d7bfd 0%, #6657ff 100%);
    box-shadow: 0 10px 24px rgba(79, 70, 229, .22);
  }

  .inline-input {
    grid-template-columns: minmax(0, 1fr) 98px;
  }

  .analysis-tabs {
    gap: 14px;
    border-bottom-color: #e3e9f4;
    padding-bottom: 0;
  }

  .analysis-tabs button {
    min-height: 40px;
    border-radius: 0;
    padding: 0 2px;
    color: #526071;
    background: transparent;
  }

  .analysis-tabs button.active {
    color: #4438d8;
    background: transparent;
    box-shadow: inset 0 -3px 0 #5b5cf6;
  }

  .analysis-body {
    grid-template-columns: minmax(0, 1fr) 320px;
    gap: 20px;
  }

  .skill-panel {
    border-color: #dfe6f2;
    border-radius: 16px;
    box-shadow: 0 14px 32px rgba(15, 23, 42, .04);
  }

  .interviewer-list button {
    border-color: #e3e9f4;
    border-radius: 14px;
    box-shadow: 0 10px 24px rgba(15, 23, 42, .035);
  }

  .interviewer-list button > div:not(.avatar) {
    min-width: 0;
  }

  .interviewer-list span,
  .interviewer-list small {
    overflow: hidden;
    text-overflow: ellipsis;
  }

  .interviewer-list span {
    white-space: nowrap;
  }

  .interviewer-list small {
    display: -webkit-box;
    line-clamp: 2;
    -webkit-box-orient: vertical;
    -webkit-line-clamp: 2;
  }

  .interviewer-list em {
    white-space: nowrap;
  }

  .avatar {
    background: linear-gradient(135deg, #0ea5a4, #5b5cf6);
  }

  .jd-sidebar,
  .jd-interviewer-panel {
    gap: 16px;
  }

  :global(.jd-list-card) {
    min-height: 0;
  }

  :global(.jd-list-card) .jd-list {
    display: grid;
    gap: 10px;
  }

  :global(.jd-list-card) .jd-list button {
    display: grid;
    grid-template-columns: auto minmax(0, 1fr) auto;
    gap: 10px;
    align-items: center;
    min-height: 64px;
    border: 1px solid #dfe6f2;
    border-radius: 16px;
    padding: 10px 12px;
    color: #344054;
    background: #ffffff;
    text-align: left;
    box-shadow: 0 10px 22px rgba(15, 23, 42, .035);
  }

  :global(.jd-list-card) .jd-list button.active {
    border-color: #8a82ff;
    color: #4438d8;
    background: linear-gradient(135deg, #f4f3ff 0%, #ffffff 100%);
    box-shadow: inset 3px 0 0 #5b5cf6, 0 16px 30px rgba(79, 70, 229, .10);
  }

  :global(.jd-list-card) .jd-list span {
    display: grid;
    gap: 3px;
    min-width: 0;
  }

  :global(.jd-list-card) .jd-list strong,
  :global(.jd-list-card) .jd-list small {
    overflow: hidden;
    text-overflow: ellipsis;
  }

  :global(.jd-list-card) .jd-list strong {
    color: #101828;
    font-size: .84rem;
    font-weight: 900;
    line-height: 1.22;
  }

  :global(.jd-list-card) .jd-list small {
    color: #667085;
    font-size: .76rem;
    white-space: nowrap;
  }

  :global(.jd-list-card) .jd-list em {
    color: #16a34a;
    font-size: .9rem;
    font-style: normal;
  }

  :global(.jd-insight-card) strong {
    color: #101828;
    font-size: 2rem;
    line-height: 1;
  }

  :global(.jd-add-card),
  :global(.jd-analysis-card),
  :global(.jd-interviewer-card) {
    gap: 18px;
    padding: 22px;
  }

  .jd-step-header,
  .jd-analysis-actions {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
  }

  .jd-source-tabs {
    display: grid;
    grid-template-columns: repeat(3, minmax(66px, 1fr));
    gap: 4px;
    border: 1px solid #dfe6f2;
    border-radius: 16px;
    padding: 4px;
    background: #f4f3ff;
  }

  .jd-source-tabs button {
    min-height: 34px;
    border: 0;
    border-radius: 12px;
    padding: 0 8px;
    color: #526071;
    background: transparent;
    font-weight: 850;
  }

  .jd-source-tabs button.active {
    color: #4438d8;
    background: #ffffff;
    box-shadow: 0 10px 22px rgba(79, 70, 229, .10);
  }

  .jd-intake-grid {
    display: grid;
    gap: 16px;
  }

  .jd-intake-grid label {
    color: #344054;
    font-size: .8rem;
    font-weight: 900;
  }

  .jd-link-input {
    grid-template-columns: minmax(0, 1fr) 88px;
  }

  .jd-text-drop {
    position: relative;
    border-top: 1px solid #e3e9f4;
    padding-top: 15px;
  }

  .jd-text-drop textarea {
    min-height: 126px;
    border: 1px dashed #bfc8dc;
    border-radius: 16px;
    background: linear-gradient(180deg, #ffffff 0%, #fbfcff 100%);
    text-align: center;
  }

  .jd-text-drop button {
    min-height: 46px;
    border: 0;
    border-radius: 14px;
    color: #ffffff;
    background: linear-gradient(135deg, #3d7bfd 0%, #5b5cf6 54%, #b455f7 100%);
    box-shadow: 0 16px 34px rgba(91, 92, 246, .20);
  }

  .jd-analysis-actions span {
    color: #667085;
    font-size: .78rem;
    font-weight: 750;
  }

  .jd-priority-grid {
    display: grid;
    grid-template-columns: minmax(0, 1.18fr) minmax(280px, .82fr);
    gap: 14px;
  }

  .jd-focus-card {
    align-content: start;
  }

  .jd-focus-list {
    align-content: start;
  }

  .jd-focus-card {
    display: grid;
    gap: 12px;
    border: 1px solid #dfe6f2;
    border-radius: 18px;
    padding: 16px;
    background:
      linear-gradient(135deg, rgba(255, 255, 255, .96) 0%, rgba(248, 251, 255, .98) 100%);
    box-shadow: 0 16px 34px rgba(15, 23, 42, .045);
  }

  .responsibility-focus-card {
    border-color: #cfe1ff;
    box-shadow: inset 3px 0 0 #3d7bfd, 0 16px 34px rgba(61, 123, 253, .07);
  }

  .company-overview-card {
    border-color: #c9f0ee;
    box-shadow: inset 3px 0 0 #18b7b3, 0 16px 34px rgba(24, 183, 179, .07);
  }

  .jd-focus-head {
    display: grid;
    grid-template-columns: auto minmax(0, 1fr);
    gap: 10px;
    align-items: center;
  }

  .jd-focus-head div {
    display: grid;
    gap: 2px;
    min-width: 0;
  }

  .jd-focus-head span {
    color: #5b5cf6;
    font-size: .7rem;
    font-weight: 900;
    text-transform: uppercase;
  }

  .jd-focus-head strong {
    overflow: hidden;
    color: #101828;
    font-size: 1rem;
    font-weight: 950;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .jd-focus-list {
    display: grid;
    gap: 9px;
  }

  .jd-focus-list p {
    display: grid;
    grid-template-columns: 26px minmax(0, 1fr);
    gap: 10px;
    align-items: start;
    margin: 0;
    color: #344054;
    font-size: .86rem;
    line-height: 1.42;
  }

  .jd-focus-list b {
    display: grid;
    place-items: center;
    width: 24px;
    height: 24px;
    border-radius: 9px;
    color: #1d4ed8;
    background: #eaf2ff;
    font-size: .72rem;
  }

  .jd-focus-list.compact p {
    font-size: .82rem;
  }

  .jd-focus-list.compact b {
    color: #047857;
    background: #dcfce7;
  }

  .jd-ai-stream {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 10px;
  }

  .jd-ai-stream article {
    display: grid;
    grid-template-columns: 28px minmax(0, 1fr);
    gap: 9px;
    align-items: center;
    min-height: 54px;
    border: 1px solid #e3e9f4;
    border-radius: 15px;
    padding: 10px;
    background: #fbfcff;
  }

  .jd-ai-stream article.done {
    border-color: #c9f0ee;
    background: linear-gradient(135deg, #f0fdfa 0%, #ffffff 100%);
  }

  .jd-ai-stream article > span {
    display: grid;
    place-items: center;
    width: 28px;
    height: 28px;
    border-radius: 10px;
    color: #5b5cf6;
    background: #eef2ff;
    font-size: .75rem;
    font-weight: 900;
  }

  .jd-ai-stream article.done > span {
    color: #047857;
    background: #dcfce7;
  }

  .jd-ai-stream strong,
  .jd-ai-stream small {
    display: block;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .jd-ai-stream strong {
    color: #101828;
    font-size: .78rem;
    font-weight: 900;
  }

  .jd-ai-stream small {
    color: #667085;
    font-size: .7rem;
  }

  .jd-requirement-graph {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 8px;
    margin-bottom: 12px;
  }

  .jd-requirement-graph article {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(82px, .6fr) auto;
    align-items: center;
    gap: 9px;
    border: 1px solid #e3e9f4;
    border-radius: 10px;
    padding: 8px;
    background: #ffffff;
  }

  .jd-requirement-graph span,
  .jd-requirement-graph em {
    overflow: hidden;
    color: #526071;
    font-size: .72rem;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .jd-requirement-graph em {
    color: #4438d8;
    font-style: normal;
    font-weight: 900;
  }

  .jd-requirement-graph i {
    display: block;
    overflow: hidden;
    height: 6px;
    border-radius: 999px;
    background: #edf2f8;
  }

  .jd-requirement-graph i b {
    display: block;
    width: var(--graph-value, 0%);
    height: 100%;
    border-radius: inherit;
    background: linear-gradient(90deg, #5b5cf6, #0f9f8f);
  }

  .jd-fact-strip {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 12px;
  }

  .jd-raw-editor {
    border-top: 1px solid #e3e9f4;
    padding-top: 14px;
  }

  .jd-match-matrix {
    display: grid;
    gap: 10px;
    border: 1px solid #dfe6f2;
    border-radius: 16px;
    padding: 14px;
    background: #ffffff;
  }

  .matrix-head {
    display: flex;
    align-items: flex-end;
    justify-content: space-between;
    gap: 12px;
  }

  .matrix-head h4 {
    margin: 0;
    color: #101828;
    font-size: .94rem;
  }

  .matrix-head span {
    color: #667085;
    font-size: .78rem;
  }

  .matrix-table {
    display: grid;
    gap: 6px;
  }

  .matrix-row {
    display: grid;
    grid-template-columns: minmax(0, 1.08fr) minmax(0, 1.12fr) 76px minmax(104px, .72fr) minmax(0, .9fr) 86px;
    gap: 10px;
    align-items: center;
    border: 1px solid #edf1f7;
    border-radius: 12px;
    padding: 9px 10px;
    color: #344054;
    font-size: .82rem;
    background: #fbfcff;
  }

  .matrix-header {
    border-color: transparent;
    color: #667085;
    background: transparent;
    font-size: .72rem;
    font-weight: 900;
    text-transform: uppercase;
  }

  .matrix-row strong {
    justify-self: start;
    border-radius: 999px;
    padding: 5px 8px;
    font-size: .72rem;
    text-transform: capitalize;
  }

  .match-strong {
    color: #047857;
    background: #dcfce7;
  }

  .match-medium {
    color: #92400e;
    background: #fef3c7;
  }

  .match-thin {
    color: #9f1239;
    background: #ffe4e6;
  }

  .match-missing {
    color: #667085;
    background: #eef2f7;
  }

  .jd-advanced-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    border-top: 1px solid #e3e9f4;
    padding-top: 12px;
  }

  :global(.jd-interviewer-card) .interviewer-list button {
    grid-template-columns: 42px minmax(0, 1fr) auto;
    min-height: 72px;
    border-color: #e6e1ff;
    background: linear-gradient(135deg, #ffffff 0%, #faf8ff 100%);
  }

  :global(.jd-interviewer-card) .interviewer-list button.active {
    border-color: #a69bff;
    box-shadow: inset 3px 0 0 #5b5cf6, 0 16px 32px rgba(79, 70, 229, .08);
  }

  :global(.jd-interviewer-card) form textarea {
    min-height: 82px;
    border-radius: 14px;
    resize: none;
  }

  .jd-interviewer-detail {
    display: grid;
    grid-template-columns: 52px minmax(0, 1fr) auto;
    gap: 12px;
    border: 1px solid #dfe6f2;
    border-radius: 18px;
    padding: 16px;
    background: #ffffff;
    box-shadow: 0 16px 36px rgba(15, 23, 42, .05);
  }

  .jd-interviewer-detail > div:not(.avatar) {
    min-width: 0;
  }

  .jd-interviewer-detail strong,
  .jd-interviewer-detail span,
  .jd-interviewer-detail small {
    display: block;
    overflow: hidden;
    text-overflow: ellipsis;
  }

  .jd-interviewer-detail strong {
    color: #101828;
    font-size: 1rem;
    font-weight: 900;
    white-space: nowrap;
  }

  .jd-interviewer-detail span,
  .jd-interviewer-detail small {
    color: #526071;
    font-size: .8rem;
    line-height: 1.36;
  }

  .jd-interviewer-detail > em {
    align-self: start;
    border-radius: 999px;
    padding: 6px 9px;
    color: #4438d8;
    background: #eef2ff;
    font-size: .72rem;
    font-style: normal;
    font-weight: 900;
  }

  .jd-interviewer-detail nav {
    grid-column: 1 / -1;
    display: flex;
    gap: 12px;
    border-bottom: 1px solid #e3e9f4;
    overflow: hidden;
  }

  .jd-interviewer-detail nav button {
    flex: 0 0 auto;
    min-width: auto;
    min-height: 34px;
    border: 0;
    border-radius: 0;
    padding: 0;
    color: #526071;
    background: transparent;
    font-size: .78rem;
    font-weight: 850;
    white-space: nowrap;
  }

  .jd-interviewer-detail nav button.active {
    color: #4438d8;
    box-shadow: inset 0 -3px 0 #5b5cf6;
  }

  .jd-interviewer-facts {
    grid-column: 1 / -1;
    display: grid;
    gap: 8px;
  }

  .jd-interviewer-facts p {
    display: grid;
    grid-template-columns: 18px minmax(0, 1fr);
    gap: 8px;
    margin: 0;
    color: #344054;
    font-size: .8rem;
    line-height: 1.38;
  }

  .jd-interviewer-facts span {
    color: #5b5cf6;
    font-weight: 900;
  }

  .interviewer-source-strip {
    grid-column: 1 / -1;
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 8px;
  }

  .interviewer-source-strip p {
    display: grid;
    gap: 4px;
    margin: 0;
    border: 1px solid #e3e9f4;
    border-radius: 10px;
    padding: 8px;
    background: #ffffff;
  }

  .interviewer-source-strip span,
  .interviewer-source-strip strong {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .interviewer-source-strip span {
    color: #667085;
    font-size: .68rem;
    font-weight: 900;
    text-transform: uppercase;
  }

  .interviewer-source-strip strong {
    color: #101828;
    font-size: .74rem;
  }

  .jd-summary-grid {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 10px;
  }

  .jd-summary-grid button {
    display: grid;
    gap: 7px;
    align-content: start;
    border: 1px solid #edf1f7;
    border-radius: 14px;
    padding: 12px;
    min-height: 112px;
    text-align: left;
    color: inherit;
    background: linear-gradient(135deg, #ffffff 0%, #f7faff 100%);
  }

  .jd-summary-grid button.active {
    border-color: #a69bff;
    background: linear-gradient(135deg, #f4f3ff 0%, #ffffff 100%);
    box-shadow: inset 3px 0 0 #5b5cf6, 0 16px 32px rgba(79, 70, 229, .08);
  }

  .jd-summary-grid span,
  .jd-summary-grid strong {
    display: block;
  }

  .jd-summary-grid span {
    color: #667085;
    font-size: .72rem;
    font-weight: 900;
    text-transform: uppercase;
  }

  .jd-summary-grid strong {
    color: #101828;
    font-size: 1.45rem;
    line-height: 1;
  }

  .jd-summary-detail {
    display: grid;
    gap: 10px;
    border: 1px solid #dfe6f2;
    border-radius: 16px;
    padding: 13px;
    background: #ffffff;
  }

  .jd-summary-detail-head {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: 10px;
  }

  .jd-summary-detail-head strong {
    color: #101828;
    font-size: .92rem;
    font-weight: 900;
  }

  .jd-summary-detail-head span {
    color: #667085;
    font-size: .74rem;
    font-weight: 850;
  }

  .jd-insight-list {
    display: grid;
    gap: 8px;
  }

  .jd-insight-row {
    display: grid;
    gap: 5px;
    border: 1px solid #edf1f7;
    border-radius: 13px;
    padding: 10px;
    background: #fbfcff;
  }

  .jd-insight-row span {
    color: #101828;
    font-size: .82rem;
    font-weight: 850;
    line-height: 1.32;
  }

  .jd-insight-row em {
    justify-self: start;
    border-radius: 999px;
    padding: 4px 7px;
    color: #667085;
    background: #eef2f7;
    font-size: .7rem;
    font-style: normal;
    font-weight: 850;
  }

  .jd-market-panel {
    display: grid;
    gap: 11px;
    border: 1px solid #dfe6f2;
    border-radius: 16px;
    padding: 13px;
    background: linear-gradient(135deg, #ffffff 0%, #f5fbff 100%);
  }

  .jd-market-panel > div:first-child {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: 10px;
  }

  .jd-market-panel strong {
    color: #101828;
    font-size: .92rem;
    font-weight: 900;
  }

  .jd-market-panel > div:first-child span {
    color: #667085;
    font-size: .72rem;
    font-weight: 850;
  }

  .role-chip-row {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }

  .role-chip-row span {
    border-radius: 999px;
    padding: 5px 8px;
    color: #0f766e;
    background: #ccfbf1;
    font-size: .7rem;
    font-weight: 900;
  }

  .public-research-list {
    display: grid;
    gap: 7px;
  }

  .public-research-list p {
    margin: 0;
    color: #344054;
    font-size: .78rem;
    line-height: 1.38;
  }

  .status-strip,
  .review-metrics {
    grid-template-columns: repeat(5, minmax(0, 1fr));
  }

  .answer-box {
    border-color: #dfe6f2;
    border-radius: 17px;
    padding: 14px;
    background: #ffffff;
  }

  .star-grid div {
    border: 1px solid #edf1f7;
    border-radius: 16px;
    background: linear-gradient(180deg, #ffffff, #f8faff);
  }

  .bank-list button {
    min-height: 48px;
    border: 1px solid transparent;
    border-radius: 13px;
    padding: 0 8px;
  }

  .bank-list button:hover {
    border-color: #e3e9f4;
    background: #fbfcff;
  }

  .practice-upgrade {
    align-items: start;
    grid-template-columns: 240px minmax(0, 1fr) 300px;
    padding-bottom: 88px;
  }

  .practice-status-strip {
    grid-column: 1 / -1;
    display: grid;
    grid-template-columns: repeat(4, minmax(112px, .75fr)) minmax(260px, 1.45fr);
    gap: 12px;
  }

  .practice-mode-list,
  .practice-plan-list,
  .profile-connection-list {
    display: grid;
    gap: 10px;
  }

  .practice-mode-list button,
  .practice-plan-list button {
    display: grid;
    align-items: center;
    min-width: 0;
    border: 1px solid #dfe6f2;
    border-radius: 14px;
    color: #344054;
    background: #ffffff;
    text-align: left;
    box-shadow: 0 8px 18px rgba(15, 23, 42, .025);
  }

  .practice-mode-list button {
    grid-template-columns: 30px minmax(0, 1fr) auto;
    gap: 10px;
    min-height: 58px;
    padding: 10px;
  }

  .practice-mode-list button.active,
  .practice-plan-list button.active {
    border-color: #9388ff;
    color: #4438d8;
    background: linear-gradient(135deg, #f4f3ff 0%, #ffffff 100%);
    box-shadow: inset 3px 0 0 #5b5cf6, 0 14px 28px rgba(79, 70, 229, .08);
  }

  .practice-mode-list button span,
  .practice-plan-list button div {
    display: grid;
    gap: 3px;
    min-width: 0;
  }

  .practice-mode-list strong,
  .practice-plan-list strong {
    overflow: hidden;
    color: #101828;
    font-size: .86rem;
    line-height: 1.2;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .practice-mode-list small,
  .practice-plan-list small,
  .practice-mode-list em {
    overflow: hidden;
    color: #667085;
    font-size: .74rem;
    font-style: normal;
    line-height: 1.28;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .practice-mode-list em {
    color: #5b5cf6;
    font-weight: 900;
  }

  .practice-card-copy {
    margin: 0;
    color: #526071;
    font-size: .86rem;
    line-height: 1.52;
  }

  .practice-filter-card {
    gap: 16px;
  }

  .practice-filter-group {
    display: grid;
    gap: 9px;
  }

  .practice-filter-group > span,
  .practice-source-list > span {
    color: #101828;
    font-size: .82rem;
    font-weight: 900;
  }

  .difficulty-segments {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 8px;
  }

  .difficulty-segments button {
    min-height: 38px;
    border: 1px solid #dfe6f2;
    border-radius: 12px;
    color: #526071;
    background: #ffffff;
    font-size: .82rem;
    font-weight: 850;
  }

  .difficulty-segments button.active {
    border-color: #9388ff;
    color: #4438d8;
    background: #f4f3ff;
    box-shadow: 0 10px 22px rgba(79, 70, 229, .08);
  }

  .practice-filter-group select {
    min-height: 42px;
    border-color: #dfe6f2;
    border-radius: 12px;
    color: #101828;
    background: #ffffff;
    font-weight: 800;
  }

  .practice-source-list {
    display: grid;
    gap: 10px;
  }

  .practice-source-list label {
    display: grid;
    grid-template-columns: 18px minmax(0, 1fr) auto;
    gap: 9px;
    align-items: center;
    min-height: 28px;
    color: #526071;
    font-size: .82rem;
  }

  .practice-source-list input {
    width: 16px;
    height: 16px;
    accent-color: #5b5cf6;
  }

  .practice-source-list strong {
    overflow: hidden;
    color: #344054;
    font-size: .82rem;
    font-weight: 850;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .practice-plan-actions {
    display: grid;
    grid-template-columns: minmax(0, 1fr) 76px;
    gap: 10px;
  }

  .practice-plan-actions button {
    min-height: 40px;
  }

  .practice-plan-list button {
    grid-template-columns: 30px minmax(0, 1fr);
    gap: 10px;
    min-height: 56px;
    padding: 10px;
  }

  .practice-plan-list button > span {
    display: grid;
    place-items: center;
    width: 28px;
    height: 28px;
    border-radius: 10px;
    color: #5b5cf6;
    background: #eef2ff;
    font-size: .78rem;
    font-weight: 900;
  }

  .practice-progress-orb {
    display: grid;
    place-items: center;
    width: 132px;
    height: 132px;
    margin: 2px auto 6px;
    border-radius: 999px;
    background:
      radial-gradient(circle, #ffffff 56%, transparent 57%),
      conic-gradient(#5b5cf6 0 var(--practice-progress), #e4e9f4 var(--practice-progress) 100%);
    box-shadow: inset 0 0 0 1px #eef2ff;
  }

  .practice-progress-orb strong,
  .practice-progress-orb span {
    grid-area: 1 / 1;
  }

  .practice-progress-orb strong {
    color: #101828;
    font-size: 2rem;
    line-height: 1;
  }

  .practice-progress-orb span {
    align-self: end;
    margin-bottom: 34px;
    color: #667085;
    font-size: .78rem;
    font-weight: 800;
  }

  .practice-progress-meta {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
  }

  .practice-progress-meta span {
    color: #667085;
    font-size: .78rem;
    font-weight: 800;
  }

  .practice-progress-meta strong {
    color: #101828;
    font-size: .92rem;
  }

  .question-card-actions {
    display: flex;
    align-items: center;
    gap: 10px;
  }

  .question-card-actions span {
    color: #5b5cf6;
    font-size: .82rem;
    font-weight: 900;
  }

  .question-heading {
    display: grid;
    gap: 10px;
  }

  .question-heading h3 {
    margin: 0;
    color: #101828;
    font-size: 1.45rem;
    font-weight: 900;
    line-height: 1.3;
  }

  .question-chips {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }

  .question-chips span {
    border-radius: 999px;
    padding: 6px 10px;
    color: #4438d8;
    background: #eef2ff;
    font-size: .76rem;
    font-weight: 900;
  }

  .answer-box {
    gap: 14px;
    border-color: #d9e1ee;
    border-radius: 18px;
    padding: 14px;
    background: linear-gradient(180deg, #ffffff 0%, #fbfcff 100%);
    box-shadow: inset 0 0 0 1px rgba(255, 255, 255, .75);
  }

  .answer-mode-tabs {
    display: flex;
    flex-wrap: wrap;
    gap: 22px;
    border-bottom: 1px solid #e3e9f4;
  }

  .answer-mode-tabs button {
    min-height: 36px;
    border: 0;
    border-radius: 0;
    padding: 0 2px;
    color: #526071;
    background: transparent;
    font-size: .84rem;
    font-weight: 900;
  }

  .answer-mode-tabs button.active {
    color: #4438d8;
    box-shadow: inset 0 -3px 0 #5b5cf6;
  }

  .answer-box textarea {
    min-height: 178px;
    border: 1px solid #dfe6f2;
    border-radius: 16px;
    padding: 16px;
    background: #ffffff;
    color: #101828;
    font-size: .95rem;
    line-height: 1.56;
    resize: vertical;
  }

  .voice-answer-panel {
    display: grid;
    gap: 12px;
    min-height: 178px;
    border: 1px solid #dfe6f2;
    border-radius: 16px;
    padding: 16px;
    background: #ffffff;
  }

  .voice-answer-panel p {
    margin: 0;
    color: #344054;
    line-height: 1.56;
  }

  .voice-answer-panel .toolbar {
    grid-template-columns: repeat(3, auto);
    align-self: end;
  }

  .answer-actions {
    display: grid;
    grid-template-columns: auto minmax(0, 1fr) auto;
    gap: 12px;
    align-items: center;
  }

  .answer-actions span {
    color: #667085;
    font-size: .82rem;
  }

  .answer-actions span:nth-child(2) {
    justify-self: end;
  }

  .answer-actions button {
    min-height: 42px;
    border: 0;
    border-radius: 14px;
    padding: 0 18px;
    color: #ffffff;
    background: linear-gradient(135deg, #3d7bfd 0%, #5b5cf6 54%, #7b4df7 100%);
    box-shadow: 0 14px 28px rgba(76, 92, 245, .22);
  }

  .upgraded-code {
    border: 1px solid #dfe6f2;
    border-radius: 18px;
    padding: 14px;
    background: #ffffff;
  }

  .guidance-heading {
    display: flex;
    align-items: flex-end;
    justify-content: space-between;
    gap: 14px;
  }

  .guidance-heading h4 {
    margin: 0;
    color: #101828;
    font-size: .95rem;
  }

  .guidance-heading span {
    color: #667085;
    font-size: .82rem;
  }

  .star-grid {
    gap: 12px;
  }

  .star-grid div {
    min-height: 112px;
    border: 1px solid #edf1f7;
    border-radius: 16px;
    padding: 16px;
    background: linear-gradient(180deg, #ffffff, #f8faff);
  }

  .star-grid strong {
    color: #101828;
    font-size: .9rem;
  }

  .guidance-list {
    display: grid;
    gap: 10px;
  }

  .guidance-list p,
  .guidance-list button {
    margin: 0;
    border: 1px solid #edf1f7;
    border-radius: 14px;
    padding: 12px;
    color: #1f2937;
    text-align: left;
    background: #ffffff;
  }

  .guidance-list p strong,
  .guidance-list p span {
    display: block;
  }

  .guidance-list p span {
    margin-top: 3px;
    color: #667085;
    font-size: .78rem;
  }

  .bank-list button {
    grid-template-columns: 30px minmax(0, 1fr) auto;
    gap: 10px;
    min-height: 50px;
    border: 1px solid transparent;
    border-radius: 13px;
    padding: 8px;
    color: #1f2937;
    background: transparent;
  }

  .bank-list button.active {
    border-color: #a69bff;
    color: #4438d8;
    background: #f5f3ff;
    box-shadow: inset 3px 0 0 #5b5cf6;
  }

  .bank-list strong {
    overflow: hidden;
    font-size: .92rem;
    line-height: 1.22;
    text-overflow: ellipsis;
    white-space: normal;
  }

  .bank-detail {
    display: grid;
    gap: 10px;
    border: 1px solid #dfe6f2;
    border-radius: 16px;
    padding: 12px;
    background: #ffffff;
  }

  .bank-detail-head {
    display: grid;
    grid-template-columns: 30px minmax(0, 1fr);
    gap: 10px;
    align-items: center;
  }

  .bank-detail-head strong,
  .bank-detail-head span {
    display: block;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .bank-detail-head strong {
    color: #101828;
    font-size: .9rem;
  }

  .bank-detail-head span,
  .bank-detail p {
    color: #667085;
    font-size: .8rem;
    line-height: 1.4;
  }

  .bank-preview-list {
    display: grid;
    gap: 8px;
  }

  .bank-preview-list button {
    min-height: 36px;
    border-radius: 12px;
    padding: 8px 10px;
    text-align: left;
    white-space: normal;
  }

  .profile-connection-list {
    margin-top: 2px;
  }

  .connection-row {
    display: grid;
    grid-template-columns: 30px minmax(0, 1fr) auto;
    gap: 10px;
    align-items: center;
    min-height: 48px;
    border: 1px solid #edf1f7;
    border-radius: 14px;
    padding: 9px;
    background: #ffffff;
  }

  .connection-row span {
    overflow: hidden;
    color: #101828;
    font-size: .84rem;
    font-weight: 800;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .connection-row em {
    color: #667085;
    font-size: .76rem;
    font-style: normal;
    white-space: nowrap;
  }

  .recent-row {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    gap: 12px;
    align-items: center;
    border: 1px solid #edf1f7;
    border-radius: 14px;
    padding: 12px;
    background: #ffffff;
  }

  .recent-row div {
    display: grid;
    gap: 4px;
    min-width: 0;
  }

  .recent-row strong,
  .recent-row span {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .recent-row strong {
    color: #101828;
    font-size: .86rem;
  }

  .recent-row span {
    color: #667085;
    font-size: .76rem;
  }

  .recent-row em {
    border-radius: 999px;
    padding: 6px 10px;
    color: #047857;
    background: #dff8ef;
    font-size: .78rem;
    font-style: normal;
    font-weight: 900;
  }

  .practice-command-bar {
    position: static;
    z-index: 3;
    grid-column: 1 / -1;
    display: grid;
    grid-template-columns: auto auto auto minmax(160px, 1fr);
    gap: 10px;
    align-items: center;
    border: 1px solid rgba(214, 222, 235, .95);
    border-radius: 16px;
    padding: 12px;
    background: rgba(255, 255, 255, .92);
    box-shadow: 0 -18px 38px rgba(15, 23, 42, .07);
    backdrop-filter: blur(18px);
  }

  .practice-command-bar > button,
  .practice-command-bar div > button {
    min-height: 40px;
    white-space: nowrap;
  }

  .practice-command-bar div {
    display: flex;
    align-items: center;
    justify-content: flex-end;
    gap: 12px;
    min-width: 0;
  }

  .practice-command-bar div > button {
    border: 0;
    border-radius: 13px;
    padding: 0 18px;
    color: #ffffff;
    background: linear-gradient(135deg, #3d7bfd, #5b5cf6);
    box-shadow: 0 14px 28px rgba(76, 92, 245, .2);
  }

  .practice-command-bar span {
    color: #667085;
    font-size: .78rem;
    white-space: nowrap;
  }

  .review-upgrade {
    gap: 18px;
  }

  .review-main-card {
    padding: 22px;
  }

  .score-pill {
    color: #047857;
    background: #dff8ef;
  }

  .coach-card {
    border: 1px solid #e8e5ff;
    border-radius: 15px;
    background: linear-gradient(135deg, #f8f7ff 0%, #ffffff 100%);
  }

  .profile-detail-backdrop {
    position: fixed;
    z-index: 30;
    background: rgba(248, 250, 255, .78);
  }

  .profile-detail-panel {
    border-color: #dfe6f2;
    border-radius: 20px;
    box-shadow: 0 26px 72px rgba(15, 23, 42, .16);
  }

  /* Polished desktop pass: flatter Apple-like surfaces, calmer color, clearer controls. */
  :global(body) {
    color: var(--st-ink);
    background: var(--st-canvas);
  }

  button {
    border-radius: 10px;
    border-color: var(--st-primary);
    background: var(--st-primary);
    font-weight: 680;
    letter-spacing: 0;
  }

  button:hover:not(:disabled) {
    filter: brightness(.985);
  }

  .ghost,
  .secondary,
  .small-button {
    border-color: var(--st-border-strong);
    color: var(--st-ink);
    background: rgba(255, 255, 255, .9);
    box-shadow: none;
  }

  .danger {
    border-color: color-mix(in srgb, var(--st-danger) 48%, white);
    color: var(--st-danger);
    background: var(--st-danger-soft);
  }

  .drawer-backdrop,
  .drawer.console-shell {
    background: var(--st-canvas);
  }

  .console-topbar {
    border-bottom-color: var(--st-border);
    background: rgba(255, 255, 255, .92);
  }

  .brand-mark {
    border-radius: 10px;
    background: var(--st-primary);
    box-shadow: none;
  }

  .top-tabs {
    gap: 8px;
  }

  .top-tabs button {
    min-width: 98px;
    border-radius: 10px;
    color: #2f3747;
  }

  .top-tabs button.active {
    color: var(--st-primary-strong);
    background: var(--st-primary-soft);
    box-shadow: inset 0 -2px 0 var(--st-primary);
  }

  .console-content {
    padding: 18px;
  }

  .workspace-grid,
  .review-layout {
    gap: 16px;
  }

  :global(.dashboard-card),
  .section-card,
  .chat-card,
  .hero-card,
  .jd-match-matrix,
  .bank-detail,
  .profile-category-detail,
  .jd-summary-detail,
  .voice-answer-panel,
  .answer-box,
  .upgraded-code {
    border-color: var(--st-border);
    border-radius: 12px;
    background: #ffffff;
    box-shadow: 0 1px 2px rgba(16, 24, 40, .04), 0 8px 20px rgba(16, 24, 40, .035);
  }

  :global(.metric-tile),
  .mini-metric {
    border-color: var(--st-border);
    border-radius: 12px;
    background: #ffffff;
    box-shadow: 0 1px 2px rgba(16, 24, 40, .04);
  }

  .primary-wide,
  .step-title b,
  .answer-actions button,
  .practice-command-bar div > button,
  .jd-text-drop button {
    background: var(--st-primary);
    box-shadow: none;
  }

  .bot-orb {
    width: 48px;
    height: 48px;
    border-radius: 12px;
    background: var(--st-primary);
    box-shadow: none;
  }

  .profile-category-list button.active,
  .upgraded-list button.active,
  .question-review-list button.active,
  .practice-mode-list button.active,
  .practice-plan-list button.active,
  .bank-list button.active,
  .jd-summary-grid button.active,
  :global(.jd-list-card) .jd-list button.active,
  :global(.jd-interviewer-card) .interviewer-list button.active {
    border-color: color-mix(in srgb, var(--st-primary) 42%, white);
    color: var(--st-primary-strong);
    background: var(--st-primary-soft);
    box-shadow: inset 3px 0 0 var(--st-primary);
  }

  .jd-summary-grid button,
  .bank-list button,
  .practice-mode-list button,
  .practice-plan-list button,
  .connection-row,
  .recent-row,
  .profile-record-card {
    border-radius: 11px;
    background: #ffffff;
    box-shadow: none;
  }

  .practice-command-bar {
    border-radius: 12px;
    box-shadow: 0 1px 2px rgba(16, 24, 40, .04);
  }

  .review-empty-banner {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    gap: 16px;
    align-items: center;
  }

  .review-empty-banner h3 {
    margin: 2px 0 6px;
    font-size: 1.02rem;
  }

  .review-empty-banner p {
    margin: 0;
    color: var(--st-muted);
  }

  .review-empty-banner > div:last-child {
    display: flex;
    gap: 8px;
  }

  .practice-mode-list strong,
  .practice-plan-list strong,
  .practice-mode-list small,
  .practice-plan-list small,
  .practice-mode-list em {
    white-space: normal;
  }

  .practice-mode-list small,
  .practice-plan-list small {
    display: -webkit-box;
    -webkit-box-orient: vertical;
    -webkit-line-clamp: 2;
    line-clamp: 2;
  }

  :global(.jd-insight-card) strong {
    font-size: 1.6rem;
    line-height: 1.08;
  }

  .jd-summary-grid strong {
    font-size: 1.18rem;
    line-height: 1.12;
  }

  @media (max-width: 1280px) {
    .console-topbar {
      grid-template-columns: minmax(180px, .8fr) minmax(420px, 1.2fr) auto;
      gap: 12px;
      padding-inline: 18px;
    }

    .top-status .st-chip {
      display: none;
    }

    .profile-chat-head,
    .system-grid,
    .privacy-status-grid {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }

    .system-hero-card {
      grid-template-columns: 1fr;
    }
  }

  @media (max-width: 720px) {
    .console-shell,
    .workspace-grid,
    .review-layout,
    .analysis-body,
    .system-grid,
    .system-connect-form,
    .system-settings-form,
    .profile-chat-head {
      grid-template-columns: 1fr;
    }

    .console-rail {
      display: none;
    }

    .console-topbar,
    .top-tabs,
    .metric-strip,
    .status-strip,
    .review-metrics,
    .star-grid {
      grid-template-columns: 1fr;
    }

    .inline-input {
      grid-template-columns: 1fr;
    }
  }

  @media (min-width: 1600px) {
    .profile-upgrade {
      grid-template-columns: minmax(0, 2fr) minmax(380px, .9fr);
    }

    .practice-upgrade {
      grid-template-columns: 260px minmax(680px, 1fr) 360px;
    }

    .practice-status-strip {
      grid-template-columns:
        minmax(116px, .78fr)
        minmax(116px, .78fr)
        minmax(116px, .78fr)
        minmax(116px, .78fr)
        minmax(240px, 1.55fr);
    }
  }

  /* Reference-aligned refinement: zip-inspired desktop density, soft borders, less decorative color. */
  :global(html),
  :global(body) {
    color: var(--st-ink);
    background: var(--st-canvas);
    font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    font-size: 14px;
  }

  .drawer.console-shell {
    overflow: hidden;
    color: var(--st-ink);
    background: var(--st-canvas);
  }

  .console-main {
    grid-template-rows: 64px minmax(0, 1fr);
  }

  .console-content {
    padding: 16px 20px;
    background: var(--st-canvas);
  }

  .console-content > section {
    width: 100%;
    max-width: 1560px;
    margin: 0 auto;
  }

  .console-topbar {
    grid-template-columns: minmax(220px, .85fr) minmax(440px, 1.2fr) minmax(210px, auto);
    gap: 14px;
    min-height: 64px;
    border-bottom: 1px solid var(--st-border);
    padding: 10px 22px;
    background: rgba(255, 255, 255, .94);
    backdrop-filter: blur(14px);
  }

  .console-brand {
    grid-template-columns: 32px minmax(0, 1fr);
    gap: 10px;
  }

  .brand-mark {
    width: 32px;
    height: 32px;
    border-radius: 8px;
    background: var(--st-primary);
    box-shadow: none;
    font-size: .82rem;
  }

  .console-topbar h2 {
    margin: 0;
    font-size: 1.08rem;
    font-weight: 760;
    line-height: 1.22;
  }

  .console-topbar p {
    margin: 2px 0 0;
    color: var(--st-muted);
    font-size: .78rem;
    line-height: 1.25;
  }

  .top-tabs {
    justify-content: center;
    gap: 4px;
    border: 1px solid var(--st-border);
    border-radius: 999px;
    padding: 3px;
    background: #ffffff;
  }

  .top-tabs button {
    min-width: 94px;
    min-height: 34px;
    border: 0;
    border-radius: 999px;
    padding: 0 14px;
    color: #475467;
    background: transparent;
    font-size: .84rem;
    font-weight: 680;
    box-shadow: none;
  }

  .top-tabs button.active {
    color: var(--st-primary-strong);
    background: var(--st-primary-soft);
    box-shadow: inset 0 -2px 0 color-mix(in srgb, var(--st-primary) 72%, transparent);
  }

  .top-status {
    gap: 8px;
    min-width: 210px;
  }

  .top-action {
    min-width: 92px;
  }

  button {
    min-height: 36px;
    border: 1px solid var(--st-border-strong);
    border-radius: 8px;
    padding: 0 12px;
    color: #344054;
    background: #ffffff;
    box-shadow: none;
    font-size: .82rem;
    font-weight: 680;
    letter-spacing: 0;
  }

  button:hover:not(:disabled) {
    filter: none;
    background: var(--st-surface-muted);
  }

  button:focus-visible {
    outline: 2px solid color-mix(in srgb, var(--st-primary) 50%, white);
    outline-offset: 2px;
  }

  .ghost,
  .secondary,
  .small-button {
    border-color: var(--st-border-strong);
    color: #344054;
    background: #ffffff;
    box-shadow: none;
  }

  .profile-composer-footer button,
  .inline-input button,
  .jd-text-drop button,
  .practice-plan-actions button:first-child,
  .answer-actions button,
  .voice-answer-panel .toolbar button:not(.ghost),
  .system-connect-form button,
  .review-empty-banner button:not(.ghost),
  .practice-command-bar div > button,
  .primary-wide {
    border-color: var(--st-primary);
    color: #ffffff;
    background: var(--st-primary);
    box-shadow: none;
  }

  .primary-wide:hover:not(:disabled),
  .profile-composer-footer button:hover:not(:disabled),
  .inline-input button:hover:not(:disabled),
  .jd-text-drop button:hover:not(:disabled),
  .answer-actions button:hover:not(:disabled),
  .practice-command-bar div > button:hover:not(:disabled) {
    color: #ffffff;
    background: var(--st-primary-strong);
  }

  input,
  select,
  textarea {
    min-height: 38px;
    border: 1px solid var(--st-border-strong);
    border-radius: 10px;
    background: #ffffff;
    color: var(--st-ink);
    font-size: .86rem;
    line-height: 1.5;
    box-shadow: none;
  }

  input:focus,
  select:focus,
  textarea:focus {
    border-color: color-mix(in srgb, var(--st-primary) 62%, white);
    outline: 0;
    box-shadow: 0 0 0 3px color-mix(in srgb, var(--st-primary-soft) 70%, transparent);
  }

  :global(.dashboard-card),
  .section-card,
  .chat-card,
  .jd-match-matrix,
  .bank-detail,
  .profile-category-detail,
  .jd-summary-detail,
  .voice-answer-panel,
  .answer-box,
  .upgraded-code,
  .profile-detail-panel {
    border-color: var(--st-border);
    border-radius: 12px;
    background: #ffffff;
    box-shadow: var(--st-shadow-card);
  }

  :global(.dashboard-card) {
    gap: 12px;
    padding: 15px;
  }

  :global(.dashboard-card.compact) {
    padding: 13px;
  }

  :global(.dashboard-card__header h3),
  .section-card h3,
  .chat-card h3,
  .card-title-row h3,
  .jd-step-header h3,
  .guidance-heading h4,
  .matrix-head h4 {
    color: var(--st-ink);
    font-size: .96rem;
    font-weight: 760;
    line-height: 1.25;
  }

  .eyebrow,
  :global(.dashboard-card__header span),
  .profile-category-detail span,
  .jd-summary-grid span {
    color: color-mix(in srgb, var(--st-primary) 72%, #475467);
    font-size: .68rem;
    font-weight: 760;
    letter-spacing: .02em;
    text-transform: uppercase;
  }

  .section-card p,
  .chat-card p,
  .practice-card-copy,
  .question-why,
  .review-summary,
  .empty-note {
    color: var(--st-muted);
    font-size: .84rem;
    line-height: 1.5;
  }

  .workspace-grid,
  .review-layout {
    gap: 14px;
  }

  .profile-upgrade {
    grid-template-columns: minmax(0, 1.92fr) minmax(340px, .88fr);
  }

  .jd-upgrade {
    grid-template-columns: 232px minmax(0, 1fr) 326px;
  }

  .practice-upgrade {
    grid-template-columns: 228px minmax(0, 1fr) 316px;
    gap: 14px;
    padding-bottom: 72px;
  }

  .review-layout {
    grid-template-columns: 236px minmax(0, 1fr) 318px;
  }

  .status-strip,
  .practice-status-strip,
  .review-status-strip,
  .review-metrics,
  .metric-strip {
    gap: 10px;
  }

  .practice-status-strip,
  .review-status-strip {
    grid-template-columns: repeat(4, minmax(108px, .75fr)) minmax(220px, 1.3fr);
  }

  :global(.metric-tile),
  .mini-metric {
    min-height: 50px;
    border-color: var(--st-border);
    border-radius: 12px;
    background: #ffffff;
    box-shadow: 0 1px 2px rgba(16, 24, 40, .035);
  }

  .profile-chat-card {
    min-height: calc(100vh - 104px);
    grid-template-rows: auto minmax(220px, 1fr) auto;
  }

  .profile-chat-head {
    grid-template-columns: minmax(0, 1fr) minmax(260px, 360px);
    gap: 14px;
    align-items: start;
  }

  .profile-chat-head h3 {
    font-size: 1.22rem;
    font-weight: 760;
    line-height: 1.25;
  }

  .profile-chat-metrics {
    gap: 8px;
  }

  .upgraded-thread,
  .chat-thread {
    min-height: 0;
  }

  .profile-message {
    border-radius: 12px;
    box-shadow: none;
  }

  .upgrade-composer.profile-composer-box textarea {
    min-height: 104px;
    border-radius: 10px;
    font-size: .88rem;
  }

  .profile-composer-footer {
    min-height: 40px;
  }

  .profile-category-list,
  .practice-mode-list,
  .practice-plan-list,
  .bank-list,
  .upgraded-list,
  .question-review-list {
    gap: 8px;
  }

  .profile-category-list button,
  .practice-mode-list button,
  .practice-plan-list button,
  .bank-list button,
  .upgraded-list button,
  .question-review-list button,
  .jd-summary-grid button,
  .connection-row,
  .recent-row,
  .profile-record-card,
  :global(.jd-list-card) .jd-list button,
  :global(.jd-interviewer-card) .interviewer-list button {
    border-color: var(--st-border);
    border-radius: 10px;
    background: #ffffff;
    box-shadow: none;
  }

  .profile-category-list button.active,
  .upgraded-list button.active,
  .question-review-list button.active,
  .practice-mode-list button.active,
  .practice-plan-list button.active,
  .bank-list button.active,
  .jd-summary-grid button.active,
  :global(.jd-list-card) .jd-list button.active,
  :global(.jd-interviewer-card) .interviewer-list button.active {
    border-color: color-mix(in srgb, var(--st-primary) 32%, var(--st-border-strong));
    color: var(--st-primary-strong);
    background: var(--st-primary-soft);
    box-shadow: inset 2px 0 0 var(--st-primary);
  }

  .profile-category-list strong,
  .practice-mode-list strong,
  .practice-plan-list strong,
  .bank-list strong,
  .profile-record-card strong,
  :global(.jd-list-card) .jd-list strong {
    font-size: .82rem;
    font-weight: 760;
    line-height: 1.25;
  }

  .profile-category-list small,
  .practice-mode-list small,
  .practice-plan-list small,
  .bank-detail p,
  .profile-record-card small,
  .profile-record-card p {
    font-size: .74rem;
    line-height: 1.38;
  }

  .progress-line {
    height: 6px;
    background: #edf1f7;
  }

  .progress-line i {
    background: var(--st-primary);
  }

  :global(.jd-add-card),
  :global(.jd-analysis-card),
  :global(.jd-interviewer-card) {
    gap: 14px;
    padding: 16px;
  }

  .jd-source-tabs,
  .difficulty-segments {
    border-radius: 12px;
    background: var(--st-surface-muted);
  }

  .jd-source-tabs button,
  .difficulty-segments button,
  .analysis-tabs button,
  .answer-mode-tabs button,
  .review-filter-pills button,
  .jd-interviewer-detail nav button {
    font-size: .8rem;
    font-weight: 680;
  }

  .jd-source-tabs button.active,
  .difficulty-segments button.active,
  .analysis-tabs button.active,
  .answer-mode-tabs button.active,
  .review-filter-pills button.active,
  .jd-interviewer-detail nav button.active {
    color: var(--st-primary-strong);
    background: #ffffff;
    box-shadow: inset 0 -2px 0 var(--st-primary);
  }

  .jd-text-drop textarea {
    min-height: 112px;
    border-radius: 10px;
    background: #ffffff;
    text-align: left;
  }

  .jd-fact-strip,
  .jd-summary-grid,
  .review-overview-grid {
    gap: 10px;
  }

  .jd-summary-grid button {
    min-height: 88px;
    padding: 10px;
  }

  .jd-summary-grid strong {
    font-size: 1rem;
    font-weight: 760;
  }

  :global(.jd-insight-card) strong {
    font-size: 1.28rem;
    font-weight: 760;
  }

  .matrix-row {
    border-radius: 10px;
    padding: 8px 10px;
    background: var(--st-surface-soft);
    font-size: .78rem;
  }

  .jd-interviewer-detail {
    grid-template-columns: 42px minmax(0, 1fr) auto;
    border-radius: 12px;
    padding: 12px;
    box-shadow: none;
  }

  .avatar {
    width: 36px;
    height: 36px;
  }

  .practice-session-header {
    display: grid;
    grid-template-columns: 32px minmax(0, 1fr) auto;
    gap: 12px;
    align-items: center;
    padding: 12px 14px;
  }

  .practice-session-header h3 {
    margin: 2px 0 3px;
    font-size: 1rem;
    font-weight: 760;
  }

  .practice-session-header p {
    margin: 0;
  }

  .practice-center {
    display: grid;
    align-content: start;
    gap: 14px;
    min-width: 0;
  }

  .practice-session-switch {
    display: grid;
    gap: 8px;
  }

  .practice-session-switch button {
    display: grid;
    grid-template-columns: 30px minmax(0, 1fr);
    gap: 10px;
    align-items: center;
    min-height: 62px;
    border-color: var(--st-border);
    border-radius: 14px;
    padding: 10px;
    color: var(--st-ink);
    text-align: left;
    background: #ffffff;
  }

  .practice-session-switch button.active {
    border-color: color-mix(in srgb, var(--st-primary) 34%, var(--st-border-strong));
    color: var(--st-primary-strong);
    background: var(--st-primary-soft);
    box-shadow: inset 3px 0 0 var(--st-primary);
  }

  .practice-session-switch span {
    display: grid;
    gap: 3px;
    min-width: 0;
  }

  .practice-session-switch strong,
  .practice-session-switch small {
    overflow: hidden;
    text-overflow: ellipsis;
  }

  .practice-session-switch strong {
    font-size: .84rem;
    font-weight: 700;
  }

  .practice-session-switch small {
    color: var(--st-muted);
    font-size: .74rem;
    line-height: 1.35;
  }

  .compact-mode-list {
    border-top: 1px solid var(--st-border);
    padding-top: 10px;
  }

  .card-action-row {
    display: flex;
    flex-wrap: wrap;
    justify-content: flex-end;
    gap: 6px;
  }

  .collapsed-summary {
    display: grid;
    gap: 4px;
    border: 1px solid var(--st-border);
    border-radius: 12px;
    padding: 10px;
    background: var(--st-surface-soft);
  }

  .collapsed-summary strong,
  .collapsed-summary span {
    display: block;
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
  }

  .collapsed-summary strong {
    color: var(--st-ink);
    font-size: .84rem;
    font-weight: 700;
    white-space: nowrap;
  }

  .collapsed-summary span {
    color: var(--st-muted);
    font-size: .76rem;
    line-height: 1.35;
  }

  .practice-setup-bar {
    display: grid;
    gap: 12px;
    border: 1px solid var(--st-border);
    border-radius: 16px;
    padding: 12px;
    background: #ffffff;
    box-shadow: var(--st-shadow-card);
  }

  .practice-setup-bar.collapsed {
    gap: 0;
  }

  .practice-collapsible-head {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    gap: 12px;
    align-items: center;
  }

  .practice-collapsible-head > div:first-child {
    display: grid;
    gap: 3px;
    min-width: 0;
  }

  .practice-collapsible-head > div:last-child {
    display: flex;
    justify-content: flex-end;
    gap: 8px;
  }

  .practice-collapsible-head span {
    color: var(--st-muted);
    font-size: .7rem;
    font-weight: 700;
    text-transform: uppercase;
  }

  .practice-collapsible-head strong {
    overflow: hidden;
    color: var(--st-ink);
    font-size: .9rem;
    font-weight: 700;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .practice-collapsible-head button:not(.ghost) {
    border-color: var(--st-primary);
    color: #ffffff;
    background: var(--st-primary);
  }

  .practice-setup-grid {
    display: grid;
    grid-template-columns: minmax(210px, .76fr) minmax(150px, .42fr) minmax(0, 1.3fr);
    gap: 12px;
    align-items: start;
    border-top: 1px solid var(--st-border);
    padding-top: 12px;
  }

  .inline-filter {
    display: grid;
    gap: 6px;
  }

  .inline-filter > span,
  .compact-source-list > span {
    color: var(--st-muted);
    font-size: .7rem;
    font-weight: 700;
    text-transform: uppercase;
  }

  .compact-source-list {
    display: grid;
    gap: 6px;
    min-width: 0;
  }

  .compact-source-list > div {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 6px;
  }

  .compact-source-list label {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    min-height: 28px;
    border: 1px solid var(--st-border);
    border-radius: 999px;
    padding: 0 8px;
    background: var(--st-surface-soft);
    color: #344054;
  }

  .compact-source-list input {
    width: 13px;
    height: 13px;
    accent-color: var(--st-primary);
  }

  .compact-source-list strong {
    overflow: hidden;
    text-overflow: ellipsis;
    font-size: .74rem;
    font-weight: 650;
    white-space: nowrap;
  }

  :global(.practice-dialogue-card) {
    min-height: 460px;
  }

  .practice-dialogue-thread {
    display: grid;
    gap: 14px;
  }

  .practice-question-message {
    display: grid;
    gap: 10px;
    border: 1px solid var(--st-border);
    border-radius: 14px;
    padding: 14px;
    background: linear-gradient(180deg, #ffffff 0%, var(--st-surface-soft) 100%);
  }

  .practice-answer-panel {
    margin: 0;
  }

  .code-practice-shell {
    display: grid;
    grid-template-columns: minmax(220px, .72fr) minmax(0, 1.28fr);
    gap: 14px;
    align-items: stretch;
  }

  .code-problem-panel,
  .code-workbench-panel {
    display: grid;
    gap: 12px;
    border: 1px solid var(--st-border);
    border-radius: 14px;
    padding: 14px;
    background: #ffffff;
  }

  .code-problem-panel {
    align-content: start;
    background: linear-gradient(180deg, #ffffff 0%, #f8fbff 100%);
  }

  .code-problem-panel h4 {
    margin: 4px 0 8px;
    color: var(--st-ink);
    font-size: 1rem;
    line-height: 1.35;
  }

  .code-problem-panel p {
    margin: 0;
    color: var(--st-muted);
    font-size: .84rem;
    line-height: 1.5;
  }

  .code-editor-head,
  .code-action-row,
  .review-result-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
  }

  .code-editor-head strong {
    color: var(--st-ink);
    font-size: .86rem;
  }

  .code-editor-head select {
    width: 132px;
  }

  .code-editor {
    min-height: 300px;
    border-radius: 12px;
    background: #0f172a;
    color: #e5edf7;
    font-family: "Cascadia Code", "SFMono-Regular", Consolas, monospace;
    font-size: .84rem;
    line-height: 1.58;
  }

  .complexity-notes {
    min-height: 96px;
    border-radius: 12px;
  }

  .code-action-row span {
    color: var(--st-muted);
    font-size: .78rem;
  }

  .code-action-row button {
    border-color: var(--st-primary);
    color: #ffffff;
    background: var(--st-primary);
  }

  .practice-review-result {
    display: grid;
    gap: 12px;
    border: 1px solid color-mix(in srgb, var(--st-primary) 26%, var(--st-border));
    border-radius: 16px;
    padding: 14px;
    background: linear-gradient(180deg, #ffffff 0%, var(--st-primary-soft) 100%);
  }

  .review-result-head h4 {
    margin: 2px 0 0;
    color: var(--st-ink);
    font-size: 1rem;
    font-weight: 700;
  }

  .review-result-grid {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 10px;
  }

  .review-result-grid article,
  .rewrite-panel {
    display: grid;
    gap: 7px;
    border: 1px solid var(--st-border);
    border-radius: 12px;
    padding: 12px;
    background: #ffffff;
  }

  .review-result-grid strong,
  .rewrite-panel strong {
    color: var(--st-ink);
    font-size: .82rem;
  }

  .review-result-grid p,
  .rewrite-panel p {
    margin: 0;
    color: #344054;
    font-size: .82rem;
    line-height: 1.5;
  }

  .practice-score-breakdown {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 8px;
  }

  .practice-score-breakdown p {
    display: grid;
    gap: 5px;
    margin: 0;
    border: 1px solid var(--st-border);
    border-radius: 10px;
    padding: 8px;
    background: #ffffff;
  }

  .practice-score-breakdown span {
    color: var(--st-muted);
    font-size: .7rem;
    font-weight: 900;
  }

  .practice-score-breakdown i {
    display: block;
    overflow: hidden;
    height: 6px;
    border-radius: 999px;
    background: #e8eef6;
  }

  .practice-score-breakdown i b {
    display: block;
    width: var(--score-value, 0%);
    height: 100%;
    border-radius: inherit;
    background: linear-gradient(90deg, var(--st-primary), var(--st-teal));
  }

  .practice-score-breakdown strong {
    color: var(--st-ink);
    font-size: .8rem;
  }

  .review-followups {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }

  .review-followups button {
    min-height: 32px;
    border-radius: 999px;
    white-space: normal;
  }

  .bot-orb {
    width: 32px;
    height: 32px;
    border-radius: 8px;
    background: var(--st-primary);
    box-shadow: none;
    font-size: .68rem;
    font-weight: 760;
  }

  .practice-progress-orb {
    width: 92px;
    height: 92px;
    margin: 0 auto 8px;
    box-shadow: inset 0 0 0 1px var(--st-border);
  }

  .practice-progress-orb strong {
    font-size: 1.35rem;
  }

  .practice-progress-orb span {
    margin-bottom: 24px;
    font-size: .72rem;
  }

  .question-heading {
    gap: 8px;
  }

  .question-heading h3 {
    font-size: 1.18rem;
    font-weight: 760;
    line-height: 1.34;
  }

  .question-chips span {
    border-radius: 999px;
    padding: 4px 8px;
    color: var(--st-primary-strong);
    background: var(--st-primary-soft);
    font-size: .72rem;
    font-weight: 680;
  }

  .answer-box {
    gap: 12px;
    border-radius: 12px;
    padding: 12px;
    background: #ffffff;
    box-shadow: none;
  }

  .answer-mode-tabs {
    gap: 16px;
    border-bottom-color: var(--st-border);
  }

  .answer-box textarea,
  .voice-answer-panel {
    min-height: 154px;
    border-radius: 10px;
    font-size: .9rem;
  }

  .answer-actions {
    grid-template-columns: auto minmax(0, 1fr) auto;
    gap: 10px;
  }

  .answer-actions span {
    font-size: .78rem;
  }

  .star-grid {
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 10px;
  }

  .star-grid div {
    min-height: 86px;
    border-radius: 10px;
    padding: 12px;
    background: var(--st-surface-soft);
  }

  .guidance-list p,
  .guidance-list button,
  .bank-preview-list button,
  .coach-card,
  .theme-detail,
  .theme-row {
    border-color: var(--st-border);
    border-radius: 10px;
    background: #ffffff;
    box-shadow: none;
  }

  .practice-command-bar {
    gap: 8px;
    border-radius: 12px;
    padding: 10px;
    background: rgba(255, 255, 255, .96);
    box-shadow: 0 1px 2px rgba(16, 24, 40, .04);
  }

  .practice-command-bar > button,
  .practice-command-bar div > button {
    min-height: 36px;
  }

  .review-empty-banner {
    padding: 14px 16px;
  }

  .review-main-card {
    padding: 16px;
  }

  .tag-cloud button {
    min-height: 30px;
    border-radius: 999px;
    color: #344054;
    background: #ffffff;
  }

  .tag-cloud button.active {
    border-color: color-mix(in srgb, var(--st-primary) 34%, var(--st-border-strong));
    color: var(--st-primary-strong);
    background: var(--st-primary-soft);
  }

  .profile-detail-panel {
    width: min(900px, 94vw);
    height: min(680px, 88vh);
    padding: 16px;
  }

  @media (max-width: 1280px) {
    .console-topbar {
      grid-template-columns: minmax(180px, .75fr) minmax(400px, 1fr) auto;
      padding-inline: 16px;
    }

    .top-tabs button {
      min-width: 84px;
      padding-inline: 10px;
    }

    .top-status .st-chip {
      display: none;
    }

    .jd-upgrade,
    .practice-upgrade,
    .review-layout {
      grid-template-columns: 220px minmax(0, 1fr) 288px;
    }

    .practice-setup-grid {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }

    .compact-source-list {
      grid-column: 1 / -1;
    }

    .code-practice-shell {
      grid-template-columns: 1fr;
    }
  }

  @media (max-width: 1024px) {
    .console-main {
      grid-template-rows: auto minmax(0, 1fr);
    }

    .console-topbar,
    .top-tabs,
    .workspace-grid,
    .review-layout,
    .practice-status-strip,
    .review-status-strip,
    .profile-chat-head,
    .review-empty-banner {
      grid-template-columns: 1fr;
    }

    .top-tabs {
      justify-content: stretch;
    }

    .top-tabs button {
      width: 100%;
    }

    .practice-setup-grid,
    .review-result-grid {
      grid-template-columns: 1fr;
    }

    .practice-collapsible-head {
      grid-template-columns: 1fr;
    }

    .practice-collapsible-head > div:last-child {
      justify-content: stretch;
    }

    .practice-collapsible-head > div:last-child button {
      flex: 1;
    }
  }

  /* Second refinement after screenshot QA: lighter typography and quieter unavailable states. */
  :global(html),
  :global(body) {
    font-size: 13px;
    font-weight: 400;
  }

  button {
    font-size: .8rem;
    font-weight: 600;
  }

  button:disabled {
    border-color: #e4e7ec;
    color: #98a2b3;
    background: #f8fafc;
    opacity: 1;
    cursor: not-allowed;
  }

  .top-tabs button,
  .st-chip,
  .small-button,
  .ghost,
  .secondary {
    font-weight: 600;
  }

  .console-topbar h2 {
    font-size: 1.06rem;
    font-weight: 700;
  }

  .console-topbar p,
  .section-card p,
  .chat-card p,
  .practice-card-copy,
  .question-why,
  .review-summary,
  .empty-note,
  .bank-detail p,
  .profile-record-card p {
    font-size: .82rem;
  }

  :global(.dashboard-card__header h3),
  .section-card h3,
  .chat-card h3,
  .card-title-row h3,
  .jd-step-header h3,
  .guidance-heading h4,
  .matrix-head h4 {
    font-size: .94rem;
    font-weight: 700;
  }

  .profile-chat-head h3 {
    font-size: 1.16rem;
    font-weight: 700;
  }

  .question-heading h3 {
    font-size: 1.12rem;
    font-weight: 700;
  }

  .profile-category-list strong,
  .practice-mode-list strong,
  .practice-plan-list strong,
  .bank-list strong,
  .profile-record-card strong,
  :global(.jd-list-card) .jd-list strong {
    font-weight: 650;
  }

  .profile-category-list small,
  .practice-mode-list small,
  .practice-plan-list small,
  .profile-record-card small {
    white-space: normal;
  }

  .profile-category-list small,
  .practice-mode-list small,
  .practice-plan-list small {
    display: -webkit-box;
    -webkit-box-orient: vertical;
    -webkit-line-clamp: 2;
    line-clamp: 2;
  }

  .progress-line.unavailable i {
    background: transparent;
  }

  .progress-line.unavailable {
    background: #edf1f7;
  }

  :global(.review-readiness-card) .empty-note {
    margin: 0;
  }

  .score-pill {
    font-weight: 650;
  }

  .score-pill.muted-score {
    color: var(--st-muted);
    background: var(--st-surface-muted);
  }

  /* Third refinement: flatter split-view surfaces and clearer tab bodies. */
  .drawer-backdrop,
  .drawer.console-shell,
  .console-content {
    background: var(--st-canvas);
  }

  .drawer.console-shell {
    background-image: none;
  }

  .console-topbar {
    background: rgba(255, 255, 255, .96);
  }

  .console-content {
    padding: 18px 22px;
  }

  :global(.dashboard-card),
  .section-card,
  .chat-card,
  .jd-match-matrix,
  .bank-detail,
  .profile-category-detail,
  .jd-summary-detail,
  .voice-answer-panel,
  .answer-box,
  .upgraded-code,
  .profile-detail-panel {
    border-color: var(--st-border);
    border-radius: 16px;
    box-shadow: var(--st-shadow-card);
  }

  :global(.metric-tile),
  .mini-metric {
    border-radius: 14px;
  }

  .profile-category-list button,
  .practice-mode-list button,
  .practice-plan-list button,
  .bank-list button,
  .upgraded-list button,
  .question-review-list button,
  .jd-summary-grid button,
  .connection-row,
  .recent-row,
  .profile-record-card,
  :global(.jd-list-card) .jd-list button,
  :global(.jd-interviewer-card) .interviewer-list button,
  .review-transcript-list article {
    border-radius: 14px;
  }

  .profile-category-list button.active,
  .upgraded-list button.active,
  .question-review-list button.active,
  .practice-mode-list button.active,
  .practice-plan-list button.active,
  .bank-list button.active,
  .jd-summary-grid button.active,
  :global(.jd-list-card) .jd-list button.active,
  :global(.jd-interviewer-card) .interviewer-list button.active {
    background: var(--st-primary-soft);
    box-shadow: inset 3px 0 0 var(--st-primary);
  }

  .profile-record-card:first-child {
    border-color: var(--st-border);
    box-shadow: none;
  }

  .profile-record-card:hover,
  .profile-category-list button:hover,
  .practice-mode-list button:hover,
  .practice-plan-list button:hover,
  .bank-list button:hover,
  .jd-summary-grid button:hover {
    border-color: color-mix(in srgb, var(--st-primary) 28%, var(--st-border));
    background: #ffffff;
  }

  .profile-chat-head,
  .upgraded-thread.profile-thread,
  .upgraded-thread,
  .chat-thread {
    background: #ffffff;
  }

  .profile-message {
    max-width: 82%;
    border-color: var(--st-border);
    background: var(--st-surface-soft);
  }

  .profile-message.from-user {
    background: var(--st-primary-soft);
  }

  .profile-composer-footer > span,
  .answer-actions span,
  .jd-analysis-actions span,
  .theme-detail-head span,
  .theme-detail p {
    color: var(--st-muted);
  }

  .review-tab-panel {
    display: grid;
    gap: 14px;
    min-height: 360px;
    border: 1px solid var(--st-border);
    border-radius: 16px;
    padding: 16px;
    background: #ffffff;
  }

  .review-tab-panel h4,
  .review-insight-column h4,
  .key-moments h4 {
    margin: 0;
    color: var(--st-ink);
    font-size: .88rem;
    font-weight: 650;
  }

  .review-tab-panel p {
    margin: 0;
    color: var(--st-muted);
    font-size: .84rem;
    line-height: 1.55;
    white-space: pre-line;
  }

  .review-overview-grid.two-col {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .review-transcript-list {
    display: grid;
    gap: 10px;
  }

  .review-transcript-list article {
    display: grid;
    gap: 5px;
    border: 1px solid var(--st-border);
    padding: 11px 12px;
    background: var(--st-surface-soft);
  }

  .review-transcript-list strong {
    color: var(--st-ink);
    font-size: .82rem;
  }

  .review-transcript-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
  }

  .review-transcript-head button {
    min-height: 26px;
  }

  .review-transcript-list span {
    color: var(--st-subtle);
    font-size: .72rem;
    font-weight: 650;
    text-transform: uppercase;
  }

  .evidence-panel p {
    border: 1px solid var(--st-border);
    border-radius: 12px;
    padding: 10px 12px;
    background: var(--st-surface-soft);
  }

  .system-page {
    max-width: 1380px;
  }

  .system-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }

  .system-actions.single {
    grid-template-columns: 1fr;
  }

  .system-hero-card {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(320px, .56fr);
    gap: 18px;
    align-items: center;
  }

  .system-hero-card h3 {
    margin: 2px 0 6px;
    font-size: 1.16rem;
  }

  .system-command-card {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    gap: 8px;
    align-items: center;
    border: 1px solid var(--st-border);
    border-radius: 14px;
    padding: 12px;
    background: var(--st-surface-soft);
  }

  .system-command-card span {
    grid-column: 1 / -1;
    color: var(--st-primary-strong);
    font-size: .68rem;
    font-weight: 850;
    text-transform: uppercase;
  }

  .system-command-card code {
    overflow: hidden;
    border: 1px solid var(--st-border);
    border-radius: 10px;
    padding: 9px 10px;
    color: var(--st-ink);
    background: #ffffff;
    font-size: .84rem;
    font-weight: 760;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .system-inline-facts {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }

  .system-inline-facts span {
    max-width: 100%;
    overflow: hidden;
    border: 1px solid var(--st-border);
    border-radius: 999px;
    padding: 6px 9px;
    color: var(--st-muted);
    background: var(--st-surface-soft);
    font-size: .72rem;
    font-weight: 760;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .chat-card.profile-chat-card {
    grid-template-rows: auto auto minmax(180px, 260px) auto auto;
    min-height: auto;
  }

  .upgraded-thread.profile-thread {
    max-height: 260px;
    overflow: auto;
  }

  .compact-categories {
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 8px;
  }

  .compact-categories button {
    grid-template-columns: auto minmax(0, 1fr) auto;
    gap: 7px;
    min-height: 48px;
    padding: 8px;
  }

  .compact-categories button :global(.icon-badge) {
    width: 28px;
    height: 28px;
  }

  .compact-categories strong {
    font-size: .72rem;
    line-height: 1.15;
  }

  .compact-categories small {
    display: none;
  }

  .compact-categories em {
    min-width: 24px;
    padding: 4px 6px;
    font-size: .68rem;
  }

  .profile-category-detail {
    gap: 8px;
    padding: 11px;
  }

  .profile-category-actions button {
    min-height: 32px;
  }

  .compact-categories button {
    align-items: stretch;
  }

  .compact-categories em {
    display: grid;
    place-items: center;
    gap: 1px;
    line-height: 1;
  }

  .compact-categories em small {
    display: block;
    color: var(--st-muted);
    font-size: .54rem;
    font-weight: 650;
  }

  .category-health {
    display: block;
    width: 100%;
    height: 4px;
    overflow: hidden;
    border-radius: 999px;
    background: #edf2f8;
  }

  .category-health b {
    display: block;
    width: var(--health, 8%);
    height: 100%;
    border-radius: inherit;
    background: linear-gradient(90deg, var(--st-primary), var(--st-teal));
  }

  .profile-record-card {
    grid-template-columns: auto minmax(0, 1fr);
    gap: 12px;
    padding: 12px;
  }

  .profile-record-card .record-icon-stack {
    display: grid;
    gap: 8px;
    align-content: start;
    justify-items: center;
  }

  .record-icon-stack small {
    border-radius: 999px;
    padding: 4px 6px;
    color: var(--st-teal);
    background: var(--st-teal-soft);
    font-size: .62rem;
    font-weight: 850;
    line-height: 1;
  }

  .profile-record-card .record-content {
    display: grid;
    gap: 7px;
    min-width: 0;
  }

  .record-title-row {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    gap: 8px;
    align-items: center;
  }

  .record-title-row i {
    border: 1px solid var(--st-border);
    border-radius: 999px;
    padding: 4px 7px;
    color: var(--st-primary-strong);
    background: #ffffff;
    font-size: .64rem;
    font-style: normal;
    font-weight: 850;
  }

  .record-fact-grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 6px;
  }

  .record-fact-grid span {
    display: grid;
    gap: 2px;
    min-width: 0;
    border: 1px solid var(--st-border);
    border-radius: 10px;
    padding: 7px 8px;
    background: var(--st-surface-soft);
  }

  .record-fact-grid b {
    overflow: hidden;
    color: var(--st-subtle);
    background: transparent;
    padding: 0;
    font-size: .62rem;
    font-weight: 850;
    text-overflow: ellipsis;
    text-transform: uppercase;
    white-space: nowrap;
  }

  .record-fact-grid em {
    overflow: hidden;
    color: var(--st-ink);
    font-size: .72rem;
    font-style: normal;
    font-weight: 700;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .profile-record-card .record-tags {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }

  .profile-record-card .record-tags b {
    border-radius: 999px;
    padding: 4px 8px;
    background: #eef6ff;
    color: #2854c5;
    font-size: .68rem;
  }

  .jd-needs-review-banner {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    gap: 12px;
    align-items: center;
    border: 1px solid color-mix(in srgb, var(--st-warning) 28%, white);
    border-radius: var(--st-radius-md);
    padding: 12px;
    background: var(--st-warning-soft);
  }

  .jd-needs-review-banner div {
    display: grid;
    gap: 3px;
    min-width: 0;
  }

  .jd-needs-review-banner strong {
    color: #7c2d12;
    font-size: .84rem;
  }

  .jd-needs-review-banner span {
    color: #7c2d12;
    font-size: .78rem;
    line-height: 1.45;
  }

  .matrix-row {
    grid-template-columns: minmax(0, 1.05fr) minmax(0, 1.12fr) 76px minmax(96px, .72fr) minmax(0, .86fr) 92px;
  }

  .tiny-button {
    min-height: 30px;
    padding: 0 9px;
    font-size: .72rem;
  }

  .jd-signal-stack {
    display: grid;
    gap: 10px;
  }

  .jd-signal-card {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto auto;
    gap: 12px;
    align-items: center;
    border: 1px solid var(--st-border);
    border-radius: var(--st-radius-md);
    padding: 12px;
    background: var(--st-surface-soft);
  }

  .jd-signal-card div {
    display: grid;
    gap: 5px;
    min-width: 0;
  }

  .jd-signal-card span {
    color: var(--st-primary);
    font-size: .68rem;
    font-weight: 850;
    text-transform: uppercase;
  }

  .jd-signal-card strong {
    color: var(--st-ink);
    font-size: .86rem;
    line-height: 1.35;
  }

  .jd-signal-card p {
    margin: 0;
    color: var(--st-muted);
    font-size: .76rem;
    line-height: 1.42;
  }

  .jd-signal-card > em {
    border-radius: 999px;
    padding: 5px 8px;
    font-size: .68rem;
    font-style: normal;
    font-weight: 850;
    text-transform: capitalize;
  }

  .review-upgrade {
    max-width: 1480px;
    margin: 0 auto;
  }

  .review-status-strip {
    grid-template-columns: repeat(4, minmax(128px, .8fr)) minmax(280px, 1.35fr);
  }

  .review-ai-stream {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 9px;
    margin: 12px 0 16px;
  }

  .review-ai-stream article {
    display: grid;
    grid-template-columns: 28px minmax(0, 1fr);
    gap: 9px;
    align-items: center;
    min-height: 52px;
    border: 1px solid var(--st-border);
    border-radius: 12px;
    padding: 9px 10px;
    background: #ffffff;
  }

  .review-ai-stream article.done {
    border-color: color-mix(in srgb, var(--st-teal) 26%, var(--st-border));
    background: var(--st-teal-soft);
  }

  .review-ai-stream article > span {
    display: grid;
    place-items: center;
    width: 26px;
    height: 26px;
    border-radius: 8px;
    color: var(--st-primary-strong);
    background: var(--st-primary-soft);
    font-size: .68rem;
    font-weight: 900;
  }

  .review-ai-stream article.done > span {
    color: var(--st-teal);
    background: #dff8f5;
  }

  .review-ai-stream strong,
  .review-ai-stream small {
    display: block;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .review-ai-stream strong {
    color: var(--st-ink);
    font-size: .78rem;
    font-weight: 900;
  }

  .review-ai-stream small {
    color: var(--st-muted);
    font-size: .7rem;
  }

  .review-dashboard-band {
    display: grid;
    grid-template-columns: 1.1fr .8fr .85fr .9fr;
    gap: 12px;
    margin-bottom: 16px;
  }

  :global(.review-action-queue .dashboard-card__body) {
    display: grid;
    gap: 8px;
  }

  :global(.review-action-queue) button {
    display: grid;
    grid-template-columns: auto minmax(0, 1fr);
    align-items: center;
    gap: 9px;
    border: 1px solid var(--st-border);
    border-radius: 10px;
    padding: 9px;
    text-align: left;
    background: #ffffff;
  }

  :global(.review-action-queue) span,
  :global(.review-quality-card) p,
  :global(.review-heatmap-card) p {
    min-width: 0;
  }

  :global(.review-action-queue) strong,
  :global(.review-action-queue) small {
    display: block;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  :global(.review-action-queue) strong {
    color: var(--st-ink);
    font-size: .8rem;
  }

  :global(.review-action-queue) small {
    color: var(--st-muted);
    font-size: .72rem;
  }

  :global(.review-quality-card) p,
  :global(.review-heatmap-card) p {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(72px, .7fr) 28px;
    align-items: center;
    gap: 9px;
    margin: 0 0 8px;
    color: var(--st-muted);
    font-size: .74rem;
  }

  :global(.review-quality-card) p:last-child,
  :global(.review-heatmap-card) p:last-child {
    margin-bottom: 0;
  }

  :global(.review-quality-card) span,
  :global(.review-heatmap-card) span {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  :global(.review-quality-card) i,
  :global(.review-heatmap-card) i {
    display: block;
    overflow: hidden;
    height: 6px;
    border-radius: 999px;
    background: #e8eef6;
  }

  :global(.review-quality-card) i b,
  :global(.review-heatmap-card) i b {
    display: block;
    width: var(--quality, 0%);
    height: 100%;
    border-radius: inherit;
    background: linear-gradient(90deg, var(--st-primary), var(--st-teal));
  }

  :global(.review-quality-card) strong,
  :global(.review-heatmap-card) strong {
    color: var(--st-ink);
    font-size: .8rem;
    text-align: right;
  }

  :global(.review-risk-card .dashboard-card__body) {
    display: grid;
    gap: 8px;
  }

  :global(.review-risk-card) article {
    display: grid;
    grid-template-columns: auto minmax(0, 1fr);
    align-items: center;
    gap: 9px;
    border: 1px solid var(--st-border);
    border-radius: 10px;
    padding: 8px;
    background: #ffffff;
  }

  :global(.review-risk-card) strong,
  :global(.review-risk-card) small {
    display: block;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  :global(.review-risk-card) strong {
    color: var(--st-ink);
    font-size: .78rem;
  }

  :global(.review-risk-card) small {
    color: var(--st-muted);
    font-size: .7rem;
  }

  .review-layout {
    grid-template-columns: 280px minmax(0, 1fr) 330px;
    gap: 18px;
  }

  .review-filter-pills {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 7px;
  }

  .review-filter-pills button {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    padding-inline: 10px;
  }

  .review-filter-pills em {
    border-radius: 999px;
    padding: 2px 6px;
    color: var(--st-primary-strong);
    background: #ffffff;
    font-size: .68rem;
    font-style: normal;
  }

  .question-review-list {
    display: grid;
    gap: 8px;
  }

  .question-review-list button {
    grid-template-columns: 32px minmax(0, 1fr) auto;
    gap: 8px 10px;
    align-items: center;
    border: 1px solid var(--st-border);
    background: #ffffff;
  }

  .question-review-list button strong {
    -webkit-line-clamp: 2;
    line-clamp: 2;
  }

  .question-review-list button small {
    grid-column: 2 / -1;
  }

  .question-review-list button > span:not(.icon-badge) {
    justify-self: end;
    min-width: 34px;
    text-align: center;
  }

  .muted-score {
    color: var(--st-muted) !important;
    background: var(--st-surface-muted) !important;
  }

  .review-source-metrics {
    display: grid;
    gap: 8px;
  }

  .review-source-metrics p {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    gap: 8px;
    margin: 0;
    border: 1px solid var(--st-border);
    border-radius: 12px;
    padding: 9px 10px;
    background: var(--st-surface-soft);
  }

  .review-source-metrics span {
    color: var(--st-muted);
    font-size: .76rem;
    font-weight: 750;
  }

  .review-source-metrics strong {
    color: var(--st-ink);
    font-size: .82rem;
  }

  .review-action-bar {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
    border: 1px solid var(--st-border);
    border-radius: 14px;
    padding: 9px;
    background: var(--st-surface-soft);
  }

  .review-action-bar > span {
    margin-right: auto;
    color: var(--st-muted);
    font-size: .78rem;
    font-weight: 850;
  }

  .review-context-card {
    display: grid;
    align-content: start;
    gap: 8px;
    border: 1px solid color-mix(in srgb, var(--st-teal) 24%, var(--st-border));
    border-radius: 16px;
    padding: 14px;
    background: linear-gradient(135deg, #ffffff 0%, var(--st-teal-soft) 100%);
  }

  .review-context-card span {
    color: var(--st-teal);
    font-size: .72rem;
    font-weight: 900;
    text-transform: uppercase;
  }

  .review-context-card strong {
    color: var(--st-ink);
    font-size: 2rem;
    line-height: 1;
  }

  .review-context-card p {
    margin: 0;
    color: var(--st-muted);
    font-size: .78rem;
    line-height: 1.42;
  }

  .good-line,
  .warn-line {
    display: grid;
    grid-template-columns: 34px minmax(0, 1fr);
    gap: 8px;
    align-items: start;
    border: 1px solid var(--st-border);
    border-radius: 12px;
    padding: 9px 10px;
    background: #ffffff;
    font-size: .82rem;
    line-height: 1.42;
  }

  .good-line span,
  .warn-line span {
    border-radius: 999px;
    padding: 3px 5px;
    font-size: .6rem;
    font-weight: 900;
    text-align: center;
  }

  .good-line span {
    color: #047857;
    background: #dff8ef;
  }

  .warn-line span {
    color: #92400e;
    background: #fef3c7;
  }

  .evidence-strip {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }

  .evidence-strip span {
    border: 1px solid var(--st-border);
    border-radius: 999px;
    padding: 6px 9px;
    color: var(--st-primary-strong);
    background: var(--st-primary-soft);
    font-size: .72rem;
    font-weight: 850;
  }

  .coach-card {
    border-radius: 14px;
    background: linear-gradient(135deg, #ffffff 0%, var(--st-primary-soft) 100%);
  }

  .profile-suggestion-row {
    display: grid;
    gap: 9px;
    border: 1px solid var(--st-border);
    border-radius: 14px;
    padding: 12px;
    background: #ffffff;
  }

  .profile-suggestion-row strong {
    color: var(--st-ink);
    font-size: .82rem;
    line-height: 1.42;
  }

  :global(.review-next-panel) {
    gap: 9px;
  }

  .jd-priority-grid {
    grid-template-columns: minmax(0, 1.35fr) minmax(280px, .65fr);
  }

  .responsibility-focus-card {
    min-height: 168px;
  }

  .jd-tab-metrics {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }

  .jd-tab-panel {
    display: grid;
    gap: 12px;
    border: 1px solid var(--st-border);
    border-radius: 14px;
    padding: 14px;
    background: var(--st-surface-soft);
  }

  .jd-tab-head {
    display: flex;
    align-items: flex-end;
    justify-content: space-between;
    gap: 12px;
    border-bottom: 1px solid var(--st-border);
    padding-bottom: 10px;
  }

  .jd-tab-head div {
    display: grid;
    gap: 3px;
    min-width: 0;
  }

  .jd-tab-head span,
  .jd-tab-head em {
    color: var(--st-muted);
    font-size: .72rem;
    font-style: normal;
    font-weight: 700;
    text-transform: uppercase;
  }

  .jd-tab-head h4 {
    margin: 0;
    color: var(--st-ink);
    font-size: 1rem;
    font-weight: 760;
  }

  .jd-signal-stack {
    display: grid;
    gap: 10px;
  }

  .jd-signal-card {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto auto;
    gap: 12px;
    align-items: center;
    border: 1px solid var(--st-border);
    border-radius: 12px;
    padding: 12px;
    background: #ffffff;
  }

  .jd-signal-card div {
    display: grid;
    gap: 4px;
    min-width: 0;
  }

  .jd-signal-card span {
    color: var(--st-primary-strong);
    font-size: .7rem;
    font-weight: 760;
    text-transform: uppercase;
  }

  .jd-signal-card strong {
    color: var(--st-ink);
    font-size: .9rem;
    line-height: 1.35;
  }

  .jd-signal-card p {
    margin: 0;
    color: var(--st-muted);
    font-size: .8rem;
    line-height: 1.42;
  }

  .jd-signal-card > em {
    justify-self: start;
    border-radius: 999px;
    padding: 5px 8px;
    font-size: .72rem;
    font-style: normal;
    font-weight: 760;
    text-transform: capitalize;
  }

  .practice-upgrade {
    grid-template-columns: 216px minmax(640px, 1fr) 276px;
  }

  .practice-live-stream {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 8px;
  }

  .practice-live-stream article {
    display: grid;
    grid-template-columns: 26px minmax(0, 1fr);
    gap: 8px;
    align-items: center;
    min-height: 48px;
    border: 1px solid var(--st-border);
    border-radius: 12px;
    padding: 8px;
    background: #ffffff;
  }

  .practice-live-stream article.done {
    border-color: color-mix(in srgb, var(--st-success) 24%, var(--st-border));
    background: var(--st-success-soft);
  }

  .practice-live-stream article > span {
    display: grid;
    place-items: center;
    width: 24px;
    height: 24px;
    border-radius: 8px;
    color: var(--st-primary-strong);
    background: var(--st-primary-soft);
    font-size: .7rem;
    font-weight: 760;
  }

  .practice-live-stream strong,
  .practice-live-stream small {
    display: block;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .practice-live-stream strong {
    color: var(--st-ink);
    font-size: .78rem;
  }

  .practice-live-stream small {
    color: var(--st-muted);
    font-size: .7rem;
  }

  :global(.practice-dialogue-card) {
    min-height: 560px;
  }

  .code-practice-shell {
    grid-template-columns: minmax(300px, .82fr) minmax(420px, 1.18fr);
  }

  .coding-detail-tabs {
    display: grid;
    gap: 10px;
  }

  .coding-detail-tabs article {
    display: grid;
    gap: 6px;
    border: 1px solid var(--st-border);
    border-radius: 12px;
    padding: 10px;
    background: #ffffff;
  }

  .coding-detail-tabs strong {
    color: var(--st-ink);
    font-size: .78rem;
  }

  .coding-detail-tabs span {
    color: var(--st-muted);
    font-size: .76rem;
    line-height: 1.42;
  }

  .code-editor-head > div {
    display: inline-flex;
    align-items: center;
    gap: 8px;
  }

  .code-editor {
    min-height: 360px;
  }

  .code-workspace-page {
    display: grid;
    gap: 16px;
    min-height: calc(100vh - 132px);
  }

  .code-workspace-hero {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
    border: 1px solid var(--st-border);
    border-radius: 14px;
    padding: 14px 16px;
    background: #ffffff;
    box-shadow: var(--st-shadow-card);
  }

  .code-workspace-hero div:first-child {
    display: grid;
    gap: 4px;
    min-width: 0;
  }

  .code-workspace-hero h3,
  .code-workspace-hero p {
    margin: 0;
  }

  .code-workspace-hero h3 {
    color: var(--st-ink);
    font-size: 1.16rem;
    font-weight: 760;
  }

  .code-workspace-hero p {
    color: var(--st-muted);
    font-size: .84rem;
    line-height: 1.42;
  }

  .code-workspace-actions {
    display: flex;
    flex-wrap: wrap;
    justify-content: flex-end;
    gap: 8px;
  }

  .code-workspace-details-drawer {
    display: grid;
    grid-template-columns: minmax(300px, .84fr) minmax(300px, 1fr) auto;
    gap: 16px;
    min-height: 0;
  }

  .code-problem-workspace,
  .code-output-workspace,
  .workspace-code-pane,
  .workspace-explain-pane {
    min-width: 0;
    border: 1px solid var(--st-border);
    border-radius: 14px;
    background: #ffffff;
    box-shadow: var(--st-shadow-card);
  }

  .code-problem-workspace,
  .code-output-workspace {
    display: grid;
    grid-template-rows: auto minmax(0, 1fr);
    overflow: hidden;
  }

  .code-workspace-section-head,
  .workspace-code-pane header,
  .workspace-explain-pane header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    border-bottom: 1px solid var(--st-border);
    padding: 10px 12px;
    background: var(--st-surface-soft);
  }

  .code-workspace-section-head div {
    display: grid;
    gap: 2px;
    min-width: 0;
  }

  .code-workspace-section-head span,
  .workspace-code-pane header span,
  .workspace-explain-pane header span {
    color: var(--st-primary-strong);
    font-size: .72rem;
    font-weight: 760;
    text-transform: uppercase;
  }

  .code-workspace-section-head strong,
  .workspace-code-pane header strong,
  .workspace-explain-pane header strong {
    color: var(--st-ink);
    font-size: .84rem;
    font-weight: 760;
  }

  .code-workspace-section-head em {
    border-radius: 999px;
    padding: 5px 8px;
    color: var(--st-warning);
    background: var(--st-warning-soft);
    font-size: .72rem;
    font-style: normal;
    font-weight: 760;
  }

  .code-problem-workspace textarea {
    min-height: 0;
    height: 100%;
    resize: none;
    border: 0;
    border-radius: 0;
    padding: 14px;
    color: var(--st-ink);
    background: #ffffff;
    font: inherit;
    font-size: .9rem;
    line-height: 1.48;
    outline: none;
  }

  .code-reference-grid {
    display: grid;
    grid-template-columns: minmax(0, 1.08fr) minmax(280px, .92fr);
    gap: 12px;
    min-height: 0;
    padding: 12px;
  }

  .code-only-grid {
    grid-template-columns: minmax(0, 1fr);
    height: 100%;
  }

  .code-workspace-detail-actions {
    display: grid;
    gap: 8px;
    align-content: end;
    min-width: 116px;
  }

  .workspace-code-pane,
  .workspace-explain-pane {
    display: grid;
    grid-template-rows: auto minmax(0, 1fr);
    overflow: hidden;
    box-shadow: none;
  }

  .workspace-code-pane {
    background: #0b1020;
    border-color: #1f2a44;
  }

  .workspace-code-pane header {
    border-bottom-color: rgba(148, 163, 184, .22);
    background: #111827;
  }

  .workspace-code-pane header span {
    color: #93c5fd;
  }

  .workspace-code-pane header strong {
    color: #dbeafe;
  }

  .syntax-code {
    overflow: auto;
    margin: 0;
    padding: 14px 0;
    color: #dbeafe;
    background: #0b1020;
    font-family: "Cascadia Code", "SFMono-Regular", Consolas, monospace;
    font-size: .9rem;
    line-height: 1.55;
    tab-size: 2;
  }

  .code-line {
    display: block;
    min-height: 1.55em;
    padding: 0 16px;
    white-space: pre;
  }

  .code-line:hover {
    background: rgba(147, 197, 253, .08);
  }

  .tok-plain {
    color: #dbeafe;
  }

  .tok-keyword {
    color: #c084fc;
    font-weight: 700;
  }

  .tok-string {
    color: #86efac;
  }

  .tok-comment {
    color: #94a3b8;
    font-style: italic;
  }

  .tok-number {
    color: #fbbf24;
  }

  .tok-operator {
    color: #67e8f9;
  }

  .workspace-explain-pane {
    background: #ffffff;
  }

  .workspace-explain-pane p,
  .workspace-empty {
    margin: 0;
    padding: 12px 14px;
    color: var(--st-ink);
    font-size: .92rem;
    line-height: 1.52;
  }

  .workspace-empty {
    color: var(--st-muted);
  }

  /* Compact workspace pass: fewer frames, smaller controls, more room for content. */
  .console-main {
    grid-template-rows: 56px minmax(0, 1fr);
  }

  .console-topbar {
    grid-template-columns: minmax(180px, .72fr) minmax(340px, 1fr) minmax(170px, auto);
    gap: 10px;
    min-height: 56px;
    padding: 8px 16px;
  }

  .console-brand {
    grid-template-columns: 30px minmax(0, 1fr);
    gap: 9px;
  }

  .brand-mark {
    width: 30px;
    height: 30px;
    border-radius: 8px;
  }

  .console-topbar h2 {
    font-size: 1rem;
    line-height: 1.16;
  }

  .console-topbar p {
    margin-top: 1px;
    font-size: .74rem;
    line-height: 1.2;
  }

  .top-tabs {
    gap: 3px;
    padding: 3px;
  }

  .top-tabs button {
    min-width: 82px;
    min-height: 30px;
    padding: 0 10px;
    font-size: .78rem;
  }

  .top-status {
    gap: 6px;
    min-width: 0;
  }

  .top-status .st-chip {
    min-height: 28px;
    padding: 0 8px;
    font-size: .72rem;
  }

  .top-action {
    min-width: 80px;
    min-height: 30px;
  }

  .console-content {
    padding: 12px 16px;
  }

  .code-workspace-page {
    display: flex;
    flex-direction: column;
    gap: 10px;
    min-height: calc(100vh - 88px);
  }

  .code-workspace-hero {
    gap: 10px;
    border-radius: 10px;
    padding: 10px 12px;
    box-shadow: none;
  }

  .code-workspace-hero h3 {
    font-size: 1rem;
  }

  .code-workspace-hero p {
    font-size: .78rem;
  }

  .code-workspace-actions {
    flex-wrap: nowrap;
    gap: 6px;
  }

  .code-workspace-actions button {
    min-height: 30px;
    padding-inline: 10px;
  }

  .code-workspace-details-drawer {
    grid-template-columns: minmax(260px, .78fr) minmax(260px, 1fr) auto;
    gap: 10px;
  }

  .code-only-workspace {
    flex: 1 1 auto;
    min-height: 0;
  }

  .code-only-workspace .code-reference-grid,
  .code-only-workspace .workspace-code-pane,
  .code-only-workspace .syntax-code {
    min-height: 0;
  }

  .code-only-workspace .code-reference-grid {
    height: 100%;
    grid-template-columns: minmax(0, 1fr);
  }

  .code-only-workspace .workspace-code-pane,
  .code-only-workspace .syntax-code {
    height: 100%;
  }

  .code-problem-workspace,
  .code-output-workspace,
  .workspace-code-pane,
  .workspace-explain-pane {
    border-radius: 10px;
    box-shadow: none;
  }

  .code-workspace-section-head,
  .workspace-code-pane header,
  .workspace-explain-pane header {
    padding: 8px 10px;
  }

  .code-problem-workspace textarea {
    padding: 10px;
    font-size: .84rem;
    line-height: 1.42;
  }

  .code-reference-grid {
    grid-template-columns: minmax(0, 1.16fr) minmax(240px, .84fr);
    gap: 8px;
    padding: 8px;
  }

  .syntax-code {
    padding: 10px 0;
    font-size: .84rem;
    line-height: 1.48;
  }

  .code-line {
    min-height: 1.48em;
    padding: 0 12px;
  }

  .workspace-explain-pane p,
  .workspace-empty {
    padding: 10px 12px;
    font-size: .86rem;
    line-height: 1.46;
  }

  @media (max-width: 1280px) {
    .compact-categories {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }

    .jd-priority-grid,
    .practice-live-stream,
    .review-ai-stream,
    .review-dashboard-band,
    .jd-tab-metrics {
      grid-template-columns: 1fr;
    }

    .matrix-row,
    .jd-signal-card,
    .jd-needs-review-banner {
      grid-template-columns: 1fr;
    }

    .candidate-field-grid,
    .record-fact-grid,
    .profile-detail-form {
      grid-template-columns: 1fr;
    }

    .system-grid {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }

    .review-layout {
      grid-template-columns: 260px minmax(0, 1fr);
    }

    .review-right {
      grid-column: 1 / -1;
      grid-template-columns: repeat(3, minmax(0, 1fr));
    }
  }

  @media (max-width: 1024px) {
    .jd-upgrade,
    .practice-upgrade {
      grid-template-columns: 1fr;
    }

    .code-practice-shell,
    .code-workspace-details-drawer,
    .code-reference-grid,
    .privacy-status-grid,
    .privacy-test-facts {
      grid-template-columns: 1fr;
    }
  }
</style>
