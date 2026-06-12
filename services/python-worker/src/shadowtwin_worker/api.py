from __future__ import annotations

import base64
import hashlib
import html
import ipaddress
import json
import re
import secrets
import socket
import time
from pathlib import Path
from threading import Condition

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse

from shadowtwin_worker.answer_engine import AnswerEngine, classify_question
from shadowtwin_worker.audio.asr import transcribe_file
from shadowtwin_worker.audio.capture import audio_stack_status, list_audio_devices
from shadowtwin_worker.audio.live_capture import capture_manager
from shadowtwin_worker.config import get_settings
from shadowtwin_worker.config import update_user_config, user_config_dir
from shadowtwin_worker.documents.extractors import heuristic_jd, heuristic_profile
from shadowtwin_worker.documents.ingest import (
    delete_saved_document,
    extract_text_from_path,
    list_saved_documents,
    read_saved_document,
    save_document,
    update_saved_document,
)
from shadowtwin_worker.documents.url_fetch import fetch_visible_text
from shadowtwin_worker.interview_review import InterviewReviewEngine
from shadowtwin_worker.jd_store import JdStore
from shadowtwin_worker.llm.deepseek_adapter import DeepSeekAdapter
from shadowtwin_worker.match_engine import MatchEngine
from shadowtwin_worker.models import (
    AnswerPayload,
    AppSettingsResponse,
    AppSettingsUpdateRequest,
    AudioCaptureRequest,
    AudioCaptureStatus,
    AudioCaptureStopRequest,
    AudioProbeRequest,
    AudioProbeResponse,
    ChatRequest,
    ChatResponse,
    DocumentDetailRecord,
    DocumentRecord,
    DocumentUpdateRequest,
    GenerateAnswerRequest,
    GenerateAnswerResponse,
    HealthResponse,
    IngestFileRequest,
    IngestResponse,
    IngestTextRequest,
    IngestUrlRequest,
    InterviewAnswerReviewRequest,
    InterviewAnswerReviewResponse,
    InterviewerResearchRequest,
    InterviewerResearchResponse,
    JdRecord,
    JdFileRequest,
    JdTextRequest,
    JdUpdateRequest,
    JdUrlRequest,
    MobileActionDrainResponse,
    MobileActionEnvelope,
    MobileActionRequest,
    MobileCompanionState,
    MobileInfoResponse,
    ProfileIntakeRequest,
    ProfileIntakeResponse,
    ProfileCandidateUpdate,
    ProfileFileUploadRequest,
    ProfileItemDeleteRequest,
    ProfileItemRequest,
    ProfileItemUpdateRequest,
    ProfileNotesRequest,
    PracticePlanRequest,
    PracticePlanResponse,
    PracticeQuestionRecord,
    PracticeQuestionSaveRequest,
    PracticeQuestionSaveResponse,
    PracticeQuestionUpdateRequest,
    ProfileEvidence,
    ProfileEvidenceListResponse,
    ProfileEvidenceTransitionRequest,
    ProfileCategory,
    SessionSummaryResponse,
    TranscribeFileRequest,
    TranscriptTranslateRequest,
    TranscriptTranslateResponse,
    TranscriptEvent,
)
from shadowtwin_worker.profile_evidence_store import ProfileEvidenceStore
from shadowtwin_worker.profile_store import ProfileStore
from shadowtwin_worker.practice_planner import PracticePlanner
from shadowtwin_worker.practice_store import PracticeQuestionStore
from shadowtwin_worker.rag.store import RagStore
from shadowtwin_worker.session_store import SessionStore
from shadowtwin_worker.skill_normalization import canonicalize_skill_list, extract_known_skills
from shadowtwin_worker.translation import translate_transcript_text


app = FastAPI(title="ShadowTwin Worker", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"^(https?://(localhost|127\.0\.0\.1|tauri\.localhost)(:\d+)?|tauri://localhost|null)$",
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

_MOBILE_TOKEN = secrets.token_urlsafe(24)
_MOBILE_STATE = MobileCompanionState(status="Waiting for desktop overlay")
_MOBILE_ACTIONS: list[MobileActionEnvelope] = []
_MOBILE_STATE_VERSION = 0
_MOBILE_STATE_CONDITION = Condition()
_MOBILE_PRIVACY_NOTE = (
    "Phone companion can hide or minimize ShadowTwin windows on the computer. "
    "It does not hide the normal OS process or bypass screen-sharing software."
)


def _is_loopback_client(host: str | None) -> bool:
    if not host or host in {"testclient", "localhost"}:
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return host.endswith(".localhost")


def _mobile_auth_token(request: Request) -> str:
    authorization = request.headers.get("authorization", "")
    if authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return request.query_params.get("token", "").strip()


def _require_mobile_token(request: Request) -> None:
    if _is_loopback_client(request.client.host if request.client else None):
        return
    if not secrets.compare_digest(_mobile_auth_token(request), _MOBILE_TOKEN):
        raise HTTPException(status_code=401, detail="Invalid mobile companion token")


def _app_settings_response() -> AppSettingsResponse:
    settings = get_settings()
    asr_device = settings.asr_device.strip().lower()
    if asr_device not in {"auto", "cuda", "cpu"}:
        asr_device = "auto"
    return AppSettingsResponse(
        has_deepseek_api_key=bool(settings.deepseek_api_key),
        deepseek_base_url=settings.deepseek_base_url,
        deepseek_model_chat=settings.deepseek_model_chat,
        deepseek_model_reasoner=settings.deepseek_model_reasoner,
        data_dir=str(settings.data_dir),
        config_dir=str(user_config_dir()),
        store_transcript=settings.store_transcript,
        store_audio=settings.store_audio,
        mask_sensitive_info=settings.mask_sensitive_info,
        mock_llm=settings.mock_llm,
        asr_device=asr_device,  # type: ignore[arg-type]
        asr_allow_cpu_fallback=settings.asr_allow_cpu_fallback,
        asr_compute_type=settings.asr_compute_type,
        asr_cpu_compute_type=settings.asr_cpu_compute_type,
    )


def _publish_mobile_state(next_state: MobileCompanionState) -> MobileCompanionState:
    global _MOBILE_STATE, _MOBILE_STATE_VERSION
    with _MOBILE_STATE_CONDITION:
        _MOBILE_STATE_VERSION += 1
        _MOBILE_STATE = next_state.model_copy(update={"sync_version": _MOBILE_STATE_VERSION})
        _MOBILE_STATE_CONDITION.notify_all()
        return _MOBILE_STATE


@app.middleware("http")
async def restrict_lan_clients_to_mobile(request: Request, call_next):
    if _is_loopback_client(request.client.host if request.client else None):
        return await call_next(request)
    if request.url.path == "/mobile" or request.url.path.startswith("/mobile/"):
        return await call_next(request)
    return JSONResponse(
        {"detail": "LAN clients can only access ShadowTwin mobile companion endpoints."},
        status_code=403,
    )


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    settings = get_settings()
    return HealthResponse(
        ok=True,
        mock_llm=settings.mock_llm,
        data_dir=str(settings.data_dir),
        transcript_storage=settings.store_transcript,
        raw_audio_storage=settings.store_audio,
    )


@app.get("/settings", response_model=AppSettingsResponse)
def read_app_settings(request: Request) -> AppSettingsResponse:
    if not _is_loopback_client(request.client.host if request.client else None):
        raise HTTPException(status_code=403, detail="Settings can only be read locally")
    return _app_settings_response()


@app.post("/settings", response_model=AppSettingsResponse)
def update_app_settings(payload: AppSettingsUpdateRequest, request: Request) -> AppSettingsResponse:
    if not _is_loopback_client(request.client.host if request.client else None):
        raise HTTPException(status_code=403, detail="Settings can only be changed locally")

    updates: dict[str, object | None] = {}
    if payload.clear_deepseek_api_key:
        updates["deepseek_api_key"] = None
    elif payload.deepseek_api_key is not None and payload.deepseek_api_key.strip():
        updates["deepseek_api_key"] = payload.deepseek_api_key.strip()

    for key in (
        "deepseek_base_url",
        "deepseek_model_chat",
        "deepseek_model_reasoner",
        "data_dir",
        "store_transcript",
        "store_audio",
        "mask_sensitive_info",
        "asr_device",
        "asr_allow_cpu_fallback",
        "asr_compute_type",
        "asr_cpu_compute_type",
    ):
        value = getattr(payload, key)
        if value is not None:
            updates[key] = value
    if updates:
        update_user_config(updates)
    return _app_settings_response()


@app.get("/mobile", response_class=HTMLResponse)
def mobile_companion_page() -> HTMLResponse:
    return HTMLResponse(_mobile_page_html())


@app.get("/mobile/info", response_model=MobileInfoResponse)
def mobile_info(request: Request) -> MobileInfoResponse:
    port = request.url.port or 8765
    is_local = _is_loopback_client(request.client.host if request.client else None)
    local_url = _mobile_url("127.0.0.1", port, include_token=is_local)
    lan_urls = [
        _mobile_url(host, port, include_token=is_local)
        for host in _lan_ipv4_addresses()
        if _can_connect_to_mobile_host(host, port)
    ]
    return MobileInfoResponse(
        enabled=True,
        local_url=local_url,
        lan_urls=lan_urls,
        token=_MOBILE_TOKEN if is_local else None,
        privacy_note=_MOBILE_PRIVACY_NOTE,
    )


@app.get("/mobile/state", response_model=MobileCompanionState)
def mobile_state(request: Request) -> MobileCompanionState:
    _require_mobile_token(request)
    return _MOBILE_STATE


@app.get("/mobile/stream")
def mobile_state_stream(request: Request) -> StreamingResponse:
    _require_mobile_token(request)

    def generate():
        last_version = -1
        while True:
            with _MOBILE_STATE_CONDITION:
                if last_version == _MOBILE_STATE_VERSION:
                    _MOBILE_STATE_CONDITION.wait(timeout=2)
                last_version = _MOBILE_STATE_VERSION
                payload = _MOBILE_STATE.model_dump()
                payload["sync_version"] = _MOBILE_STATE_VERSION
            yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.post("/mobile/state", response_model=MobileCompanionState)
def update_mobile_state(payload: MobileCompanionState, request: Request) -> MobileCompanionState:
    if not _is_loopback_client(request.client.host if request.client else None):
        raise HTTPException(status_code=403, detail="Only the local desktop can publish mobile state")
    return _publish_mobile_state(_trim_mobile_state(payload))


@app.post("/mobile/actions", response_model=MobileActionEnvelope)
def enqueue_mobile_action(payload: MobileActionRequest, request: Request) -> MobileActionEnvelope:
    _require_mobile_token(request)
    envelope = MobileActionEnvelope(
        id=f"mobile-{int(time.time() * 1000)}-{secrets.token_hex(3)}",
        action=payload,
    )
    updates: dict[str, object] = {}
    if payload.type == "set_merge":
        updates["merged"] = bool(payload.value)
    elif payload.type in {"hide_desktop", "show_desktop", "hide_overlay", "show_overlay"}:
        hidden = payload.type in {"hide_desktop", "hide_overlay"}
        updates["local_hidden"] = hidden
        updates["desktop_visible"] = not hidden
    elif payload.type in {"enable_capture_exclusion", "disable_capture_exclusion"}:
        updates["capture_exclusion"] = payload.type == "enable_capture_exclusion"
    elif payload.type == "toggle_click_through":
        updates["click_through"] = bool(payload.value) if payload.value is not None else not _MOBILE_STATE.click_through
    if updates:
        _publish_mobile_state(_MOBILE_STATE.model_copy(update={**updates, "updated_at": time.time()}))
    _MOBILE_ACTIONS.append(envelope)
    del _MOBILE_ACTIONS[:-30]
    return envelope


@app.get("/mobile/actions", response_model=MobileActionDrainResponse)
def drain_mobile_actions(request: Request) -> MobileActionDrainResponse:
    if not _is_loopback_client(request.client.host if request.client else None):
        raise HTTPException(status_code=403, detail="Only the local desktop can drain mobile actions")
    actions = list(_MOBILE_ACTIONS)
    _MOBILE_ACTIONS.clear()
    return MobileActionDrainResponse(actions=actions)


@app.post("/documents/text", response_model=IngestResponse)
def ingest_text(payload: IngestTextRequest) -> IngestResponse:
    document_id = save_document(payload.name, payload.document_type, payload.text)
    chunks = RagStore().index_document(document_id, payload.text)
    profile = ProfileStore().merge_resume_text(payload.text, payload.name) if payload.document_type == "resume" else None
    jd_record = JdStore().create_from_text(name=payload.name, text=payload.text) if payload.document_type == "jd" else None
    jd = jd_record.jd if jd_record else None
    _persist_structured_outputs(document_id, profile, jd)
    return IngestResponse(document_id=document_id, chunks_indexed=chunks, profile=profile, jd=jd)


@app.post("/documents/file", response_model=IngestResponse)
def ingest_file(payload: IngestFileRequest) -> IngestResponse:
    try:
        name, text = extract_text_from_path(payload.path)
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return ingest_text(IngestTextRequest(name=name, document_type=payload.document_type, text=text))


@app.post("/documents/url", response_model=IngestResponse)
def ingest_url(payload: IngestUrlRequest) -> IngestResponse:
    try:
        name, text = fetch_visible_text(payload.url)
    except Exception as exc:
        name = _name_for_unreadable_document_link(payload.url)
        text = _unreadable_document_link_note(payload.url, exc)
        document_id = save_document(name, "notes", text)
        chunks = RagStore().index_document(document_id, text)
        return IngestResponse(document_id=document_id, chunks_indexed=chunks, profile=None, jd=None)
    return ingest_text(IngestTextRequest(name=name, document_type=payload.document_type, text=text))


@app.get("/documents", response_model=list[DocumentRecord])
def list_documents(scope: str | None = None) -> list[DocumentRecord]:
    if scope not in {None, "profile", "target_jd", "general"}:
        raise HTTPException(status_code=400, detail="Invalid document scope")
    return list_saved_documents(scope=scope)


@app.get("/documents/{document_id}", response_model=DocumentDetailRecord)
def read_document(document_id: str) -> DocumentDetailRecord:
    try:
        return read_saved_document(document_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Document not found") from exc


@app.patch("/documents/{document_id}", response_model=DocumentDetailRecord)
def update_document(document_id: str, payload: DocumentUpdateRequest) -> DocumentDetailRecord:
    try:
        return update_saved_document(document_id, payload)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Document not found") from exc


@app.delete("/documents/{document_id}", response_model=dict)
def delete_document(document_id: str) -> dict:
    delete_saved_document(document_id)
    return {"ok": True}


@app.post("/answers/generate", response_model=GenerateAnswerResponse)
def generate_answer(payload: GenerateAnswerRequest) -> GenerateAnswerResponse:
    response = _generate_answer(payload)
    SessionStore().append_answer(payload.question, response.answer)
    return response


@app.post("/chat", response_model=ChatResponse)
def chat(payload: ChatRequest) -> ChatResponse:
    live_context = _chat_live_context(payload)
    request = GenerateAnswerRequest(
        question=payload.message,
        jd_id=payload.jd_id,
        question_type=payload.question_type,
        recent_conversation=[],
        live_context=live_context,
        answer_mode=payload.answer_mode,
    )
    response = _generate_answer(request)
    if payload.save_session:
        SessionStore().append_answer(payload.message, response.answer)
    return ChatResponse(
        message=response.answer.short_answer,
        answer=response.answer,
        retrieved_context=response.retrieved_context,
    )


@app.post("/chat/stream")
def chat_stream(payload: ChatRequest) -> StreamingResponse:
    live_context = _chat_live_context(payload)
    request = GenerateAnswerRequest(
        question=payload.message,
        jd_id=payload.jd_id,
        question_type=payload.question_type,
        recent_conversation=[],
        live_context=live_context,
        answer_mode=payload.answer_mode,
    )

    def generate():
        chunks: list[str] = []
        yield _stream_line("start", "")
        try:
            for chunk in AnswerEngine().stream_answer_text(
                request,
                live_context=live_context,
                answer_language=payload.answer_language,
            ):
                chunks.append(chunk)
                yield _stream_line("chunk", chunk)
            text = "".join(chunks).strip()
            if text and payload.save_session:
                SessionStore().append_answer(
                    payload.message,
                    AnswerPayload(confidence="medium", key_bullets=[], short_answer=text, follow_up_prep=[], risk_warning=""),
                )
            yield _stream_line("done", text)
        except Exception as exc:
            yield _stream_line("error", str(exc))

    return StreamingResponse(generate(), media_type="application/x-ndjson")


def _chat_live_context(payload: ChatRequest) -> str:
    parts: list[str] = []
    if payload.live_context.strip():
        parts.append(payload.live_context.strip())
    history = [
        f"{item.role}: {' '.join(item.content.split())}"
        for item in payload.history[-8:]
        if item.content.strip()
    ]
    if history:
        parts.append("Recent console conversation:\n" + "\n".join(history))
    return "\n\n".join(parts)[:8000]


def _generate_answer(payload: GenerateAnswerRequest) -> GenerateAnswerResponse:
    if payload.question_type.value == "unknown":
        payload.question_type = classify_question(payload.question)
    return AnswerEngine().generate(payload)


def _mobile_url(host: str, port: int, *, include_token: bool) -> str:
    token_fragment = f"#token={_MOBILE_TOKEN}" if include_token else ""
    return f"http://{host}:{port}/mobile{token_fragment}"


def _lan_ipv4_addresses() -> list[str]:
    candidates: list[str] = []
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, family=socket.AF_INET):
            address = info[4][0]
            ip = ipaddress.ip_address(address)
            if ip.is_loopback or ip.is_link_local or ip.is_multicast:
                continue
            candidates.append(address)
    except OSError:
        pass

    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("8.8.8.8", 80))
            address = probe.getsockname()[0]
            ip = ipaddress.ip_address(address)
            if not (ip.is_loopback or ip.is_link_local or ip.is_multicast):
                candidates.append(address)
    except OSError:
        pass

    unique: list[str] = []
    for address in candidates:
        if address not in unique:
            unique.append(address)
    return unique


def _can_connect_to_mobile_host(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=0.18):
            return True
    except OSError:
        return False


def _trim_mobile_state(payload: MobileCompanionState) -> MobileCompanionState:
    code_blocks = [
        block.model_copy(update={"code": block.code[:20000], "language": block.language[:32] or "text"})
        for block in payload.code_blocks[:3]
        if block.code.strip()
    ]
    messages = [
        item.model_copy(update={"text": item.text[:6000]})
        for item in payload.messages[-12:]
        if item.text.strip()
    ]
    return payload.model_copy(
        update={
            "question": payload.question[:8000],
            "transcript": payload.transcript[:8000],
            "translation": payload.translation[:4000],
            "answer": payload.answer[:16000],
            "code_prompt": payload.code_prompt[:14000],
            "code_status": payload.code_status[:240],
            "status": payload.status[:240],
            "code_blocks": code_blocks,
            "messages": messages,
            "updated_at": time.time(),
        }
    )


def _mobile_page_html() -> str:
    title = html.escape("ShadowTwin Mobile")
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover" />
  <title>{title}</title>
  <style>
    :root {{
      color-scheme: dark;
      font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      background: #10131a;
      color: #f4f7fb;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      min-height: 100vh;
      background: #10131a;
    }}
    .app {{
      display: grid;
      grid-template-rows: auto minmax(0, 1fr) auto;
      min-height: 100vh;
      padding: env(safe-area-inset-top) 10px env(safe-area-inset-bottom);
      gap: 8px;
    }}
    header {{
      position: sticky;
      top: 0;
      z-index: 2;
      display: grid;
      gap: 8px;
      padding: 10px 0 6px;
      background: rgba(16, 19, 26, .96);
      backdrop-filter: blur(18px);
    }}
    .topline, .tabs, .composer-actions {{
      display: flex;
      align-items: center;
      gap: 6px;
    }}
    .topline strong {{
      min-width: 0;
      flex: 1;
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
      font-size: .9rem;
    }}
    .badge {{
      border: 1px solid rgba(148, 163, 184, .28);
      border-radius: 999px;
      padding: 4px 8px;
      color: #b9c7dc;
      font-size: .72rem;
      font-weight: 800;
    }}
    button {{
      border: 1px solid rgba(148, 163, 184, .22);
      border-radius: 999px;
      min-height: 34px;
      padding: 0 12px;
      color: #eef5ff;
      background: rgba(255, 255, 255, .08);
      font: inherit;
      font-size: .8rem;
      font-weight: 800;
    }}
    button.active {{
      border-color: rgba(125, 211, 252, .54);
      color: #07111f;
      background: #9be7ff;
    }}
    button.danger {{
      border-color: rgba(251, 113, 133, .45);
      background: rgba(190, 18, 60, .34);
    }}
    .desktop-controls {{
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 6px;
    }}
    .desktop-controls button {{
      min-width: 0;
      padding: 0 8px;
    }}
    main {{
      min-height: 0;
      overflow: auto;
      display: grid;
      align-content: start;
      gap: 8px;
      padding-bottom: 4px;
    }}
    .chat {{
      display: grid;
      gap: 8px;
    }}
    .bubble {{
      max-width: 88%;
      border: 1px solid rgba(148, 163, 184, .18);
      border-radius: 16px;
      padding: 10px 12px;
      font-size: .94rem;
      line-height: 1.45;
      white-space: pre-wrap;
      word-break: break-word;
    }}
    .bubble.user {{
      justify-self: start;
      border-bottom-left-radius: 6px;
      color: #d9e5f7;
      background: rgba(255, 255, 255, .08);
    }}
    .bubble.assistant {{
      justify-self: end;
      border-bottom-right-radius: 6px;
      color: #06101f;
      background: #a7f3d0;
    }}
    .code-card {{
      border: 1px solid rgba(148, 163, 184, .26);
      border-radius: 14px;
      overflow: hidden;
      background: rgba(7, 10, 20, .96);
    }}
    .code-card header {{
      position: static;
      display: flex;
      justify-content: space-between;
      padding: 8px 10px;
      background: rgba(17, 24, 39, .92);
      border-bottom: 1px solid rgba(148, 163, 184, .2);
    }}
    pre {{
      margin: 0;
      min-height: 260px;
      overflow: auto;
      padding: 12px;
      color: #dbeafe;
      font: 13px/1.55 "Cascadia Code", "SFMono-Regular", Consolas, monospace;
      white-space: pre;
    }}
    .empty {{
      border: 1px dashed rgba(148, 163, 184, .26);
      border-radius: 14px;
      padding: 18px;
      color: #aebbd0;
      text-align: center;
    }}
    form {{
      display: grid;
      gap: 8px;
      padding: 8px 0 10px;
      background: rgba(16, 19, 26, .96);
    }}
    textarea {{
      width: 100%;
      min-height: 58px;
      max-height: 130px;
      resize: vertical;
      border: 1px solid rgba(148, 163, 184, .24);
      border-radius: 14px;
      padding: 11px 12px;
      color: #f4f7fb;
      background: rgba(255, 255, 255, .08);
      font: inherit;
      line-height: 1.35;
    }}
    .composer-actions {{
      justify-content: space-between;
    }}
    .hint {{
      min-width: 0;
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
      color: #95a4b8;
      font-size: .76rem;
    }}
  </style>
</head>
<body>
  <div class="app">
    <header>
      <div class="topline">
        <strong id="status">Connecting...</strong>
        <span class="badge" id="stream">idle</span>
        <button id="hide">Hide PC</button>
      </div>
      <div class="tabs">
        <button id="tab-answer" class="active" type="button">Answer</button>
        <button id="tab-code" type="button">Code</button>
        <button id="tab-merge" type="button">Merged</button>
      </div>
      <div class="desktop-controls">
        <button id="show-overlay" type="button">Show</button>
        <button id="hide-overlay" type="button">Hide</button>
        <button id="protect" type="button">Protect</button>
        <button id="click-through" type="button">Click</button>
        <button id="clear" type="button">Clear</button>
        <button id="privacy-test" type="button">Test</button>
      </div>
    </header>
    <main id="content"></main>
    <form id="composer">
      <textarea id="prompt" placeholder="Send a question or code prompt"></textarea>
      <div class="composer-actions">
        <span class="hint" id="hint">Phone companion ready</span>
        <div>
          <button id="screen" type="button">Screen</button>
          <button type="submit" class="active">Send</button>
        </div>
      </div>
    </form>
  </div>
  <script>
    const hash = new URLSearchParams(location.hash.slice(1));
    const query = new URLSearchParams(location.search);
    const token = hash.get("token") || query.get("token") || localStorage.getItem("shadowtwin.mobileToken") || "";
    if (token) localStorage.setItem("shadowtwin.mobileToken", token);
    let state = null;
    let view = "answer";
    let merged = false;
    let streamConnected = false;
    let pollHandle = null;
    let lastSyncAt = 0;
    const content = document.getElementById("content");
    const statusEl = document.getElementById("status");
    const streamEl = document.getElementById("stream");
    const hintEl = document.getElementById("hint");
    const hideButton = document.getElementById("hide");
    const showOverlayButton = document.getElementById("show-overlay");
    const hideOverlayButton = document.getElementById("hide-overlay");
    const protectButton = document.getElementById("protect");
    const clickThroughButton = document.getElementById("click-through");
    const clearButton = document.getElementById("clear");
    const privacyTestButton = document.getElementById("privacy-test");
    const promptEl = document.getElementById("prompt");

    function headers() {{
      return token ? {{ "Content-Type": "application/json", "Authorization": "Bearer " + token }} : {{ "Content-Type": "application/json" }};
    }}
    async function api(path, options = {{}}) {{
      const response = await fetch(path, {{ ...options, headers: {{ ...headers(), ...(options.headers || {{}}) }} }});
      if (!response.ok) throw new Error(await response.text());
      return response.json();
    }}
    function escapeHtml(value) {{
      return String(value || "").replace(/[&<>"']/g, (char) => ({{ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }}[char]));
    }}
    function bubble(role, text) {{
      return `<div class="bubble ${{role}}">${{escapeHtml(text)}}</div>`;
    }}
    function renderChat() {{
      const rows = (state && state.messages && state.messages.length) ? state.messages : [];
      let html = '<section class="chat">';
      if (rows.length) {{
        html += rows.map((item) => bubble(item.role === "user" ? "user" : "assistant", item.text)).join("");
      }} else if (state && (state.question || state.answer)) {{
        if (state.question) html += bubble("user", state.question);
        if (state.answer) html += bubble("assistant", state.answer);
      }} else {{
        html += '<div class="empty">Waiting for transcript or phone message.</div>';
      }}
      return html + "</section>";
    }}
    function renderCode() {{
      const blocks = (state && state.code_blocks) || [];
      if (!blocks.length) return '<div class="empty">No code yet. Tap Screen or send a coding prompt.</div>';
      return blocks.map((block, index) => `
        <section class="code-card">
          <header><strong>${{escapeHtml(block.language || "code")}}</strong><span>${{index + 1}}/${{blocks.length}}</span></header>
          <pre>${{escapeHtml(block.code)}}</pre>
        </section>
      `).join("");
    }}
    function render() {{
      const desktopHidden = Boolean(state && (state.local_hidden || state.desktop_visible === false));
      const protectedOn = Boolean(state && state.capture_exclusion);
      const clickThroughOn = Boolean(state && state.click_through);
      statusEl.textContent = state ? (state.status || "Ready") : (token ? "Connecting..." : "Missing token");
      streamEl.textContent = state && state.answer_streaming ? "live" : (streamConnected ? "sync" : "poll");
      hideButton.textContent = desktopHidden ? "Show PC" : "Hide PC";
      showOverlayButton.classList.toggle("active", !desktopHidden);
      hideOverlayButton.classList.toggle("danger", desktopHidden);
      protectButton.textContent = protectedOn ? "Unprotect" : "Protect";
      protectButton.classList.toggle("active", protectedOn);
      clickThroughButton.classList.toggle("active", clickThroughOn);
      document.getElementById("tab-answer").classList.toggle("active", view === "answer" && !merged);
      document.getElementById("tab-code").classList.toggle("active", view === "code" && !merged);
      document.getElementById("tab-merge").classList.toggle("active", merged);
      if (merged) content.innerHTML = renderChat() + renderCode();
      else content.innerHTML = view === "code" ? renderCode() : renderChat();
    }}
    async function refresh() {{
      if (!token) {{
        hintEl.textContent = "Open the paired link copied from desktop.";
        render();
        return;
      }}
      try {{
        state = await api("/mobile/state");
        lastSyncAt = Date.now();
        merged = Boolean(state.merged);
        hintEl.textContent = state.code_status || "Synced";
        render();
      }} catch (error) {{
        hintEl.textContent = "Sync failed";
      }}
    }}
    function ensureSyncWatchdog() {{
      if (pollHandle) return;
      pollHandle = setInterval(() => {{
        if (!streamConnected || Date.now() - lastSyncAt > 2600) refresh();
      }}, 1000);
    }}
    function startStateSync() {{
      if (!token || !window.EventSource) {{
        refresh();
        pollHandle = setInterval(refresh, 900);
        return;
      }}
      const stream = new EventSource("/mobile/stream?token=" + encodeURIComponent(token));
      stream.onopen = () => {{
        streamConnected = true;
        ensureSyncWatchdog();
      }};
      stream.onmessage = (event) => {{
        try {{
          state = JSON.parse(event.data);
          lastSyncAt = Date.now();
          merged = Boolean(state.merged);
          hintEl.textContent = state.code_status || (streamConnected ? "Live sync" : "Synced");
          render();
        }} catch {{
          hintEl.textContent = "Bad sync packet";
        }}
      }};
      stream.onerror = () => {{
        streamConnected = false;
        hintEl.textContent = "Reconnecting...";
        ensureSyncWatchdog();
      }};
      refresh();
      ensureSyncWatchdog();
    }}
    async function sendAction(type, extra = {{}}) {{
      await api("/mobile/actions", {{ method: "POST", body: JSON.stringify({{ type, ...extra }}) }});
      await refresh();
      window.setTimeout(refresh, 450);
    }}
    document.getElementById("tab-answer").onclick = () => {{ view = "answer"; merged = false; sendAction("set_merge", {{ value: false }}).catch(() => render()); render(); }};
    document.getElementById("tab-code").onclick = () => {{ view = "code"; merged = false; sendAction("open_code").catch(() => {{}}); sendAction("set_merge", {{ value: false }}).catch(() => render()); render(); }};
    document.getElementById("tab-merge").onclick = () => {{ merged = !merged; sendAction("set_merge", {{ value: merged }}).catch(() => render()); render(); }};
    hideButton.onclick = () => sendAction(state && (state.local_hidden || state.desktop_visible === false) ? "show_desktop" : "hide_desktop").catch(() => {{ hintEl.textContent = "Action failed"; }});
    showOverlayButton.onclick = () => sendAction("show_overlay").catch(() => {{ hintEl.textContent = "Show failed"; }});
    hideOverlayButton.onclick = () => sendAction("hide_overlay").catch(() => {{ hintEl.textContent = "Hide failed"; }});
    protectButton.onclick = () => sendAction(state && state.capture_exclusion ? "disable_capture_exclusion" : "enable_capture_exclusion").catch(() => {{ hintEl.textContent = "Protect failed"; }});
    clickThroughButton.onclick = () => sendAction("toggle_click_through", {{ value: !(state && state.click_through) }}).catch(() => {{ hintEl.textContent = "Click-through failed"; }});
    clearButton.onclick = () => sendAction("clear").catch(() => {{ hintEl.textContent = "Clear failed"; }});
    privacyTestButton.onclick = () => sendAction("open_privacy_test").catch(() => {{ hintEl.textContent = "Test window failed"; }});
    document.getElementById("screen").onclick = () => sendAction("analyze_screen", {{ text: promptEl.value }}).then(() => {{ promptEl.value = ""; }}).catch(() => {{ hintEl.textContent = "Screen action failed"; }});
    document.getElementById("composer").onsubmit = (event) => {{
      event.preventDefault();
      const text = promptEl.value.trim();
      if (!text) return;
      promptEl.value = "";
      sendAction("send_prompt", {{ text }}).catch(() => {{ hintEl.textContent = "Send failed"; }});
    }};
    startStateSync();
  </script>
</body>
</html>"""


@app.get("/profile", response_model=object)
def read_profile() -> object:
    return ProfileStore().get()


@app.post("/profile/notes", response_model=object)
def add_profile_notes(payload: ProfileNotesRequest) -> object:
    return ProfileStore().add_notes(payload.notes)


@app.post("/profile/items", response_model=object)
def add_profile_item(payload: ProfileItemRequest) -> object:
    return ProfileStore().add_item(payload)


@app.patch("/profile/items", response_model=object)
def update_profile_item(payload: ProfileItemUpdateRequest) -> object:
    return ProfileStore().update_item(payload)


@app.api_route("/profile/items/delete", methods=["POST", "DELETE"], response_model=object)
def delete_profile_item(payload: ProfileItemDeleteRequest) -> object:
    return ProfileStore().delete_item(payload)


@app.get("/profile/evidence", response_model=ProfileEvidenceListResponse)
def list_profile_evidence(status: str | None = None) -> ProfileEvidenceListResponse:
    if status not in {None, "candidate", "confirmed", "needs_clarification", "rejected", "archived", "updated"}:
        raise HTTPException(status_code=400, detail="Invalid evidence status")
    return ProfileEvidenceListResponse(items=ProfileEvidenceStore().list(status=status))


@app.post("/profile/evidence/{evidence_id}/transition", response_model=ProfileEvidence)
def transition_profile_evidence(evidence_id: str, payload: ProfileEvidenceTransitionRequest) -> ProfileEvidence:
    try:
        evidence = ProfileEvidenceStore().transition(evidence_id, payload.status, content=payload.content)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Profile evidence not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if evidence.status == "confirmed":
        ProfileStore().add_item(ProfileItemRequest(category=evidence.category, value=evidence.content))
    return evidence


@app.post("/profile/intake", response_model=ProfileIntakeResponse)
def profile_intake(payload: ProfileIntakeRequest) -> ProfileIntakeResponse:
    source_type = _infer_profile_intake_source(payload.content, payload.source_type)
    text = payload.content.strip()
    name = "profile-memory.txt"
    document_id = ""
    document_type = "notes"
    chunks_indexed = 0

    if source_type == "link":
        try:
            original_url = text
            name, text = fetch_visible_text(text)
        except Exception as exc:
            original_url = text
            name = _name_for_unreadable_profile_link(original_url)
            text = _unreadable_profile_link_note(original_url, exc)
        else:
            if _is_low_quality_profile_page(text):
                name = _name_for_unreadable_profile_link(original_url)
                text = _unreadable_profile_link_note(
                    original_url,
                    RuntimeError("Fetched page did not contain a readable profile source"),
                )
    elif source_type == "file":
        try:
            name, text = extract_text_from_path(text)
        except (FileNotFoundError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    elif source_type == "text":
        name = "profile-source.md"

    return _profile_intake_from_text(text=text, name=name, source_type=source_type, jd_id=payload.jd_id)


@app.post("/profile/intake/upload", response_model=ProfileIntakeResponse)
def profile_intake_upload(payload: ProfileFileUploadRequest) -> ProfileIntakeResponse:
    try:
        raw = base64.b64decode(payload.content_base64, validate=True)
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid file content") from exc
    if not raw:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")

    upload_dir = get_settings().data_dir / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    safe_name = _safe_upload_name(payload.name)
    upload_path = upload_dir / f"{hashlib.sha1(raw).hexdigest()[:10]}-{safe_name}"
    upload_path.write_bytes(raw)
    if upload_path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}:
        text = "\n".join(
            [
                f"Image attachment: {safe_name}",
                "ShadowTwin received this image as Profile source evidence, but OCR/vision extraction is not enabled in this local worker.",
                "Ask the user to paste the visible text, upload the original resume/document file, or describe the image content before saving Profile facts.",
            ]
        )
        return _profile_intake_from_text(text=text, name=safe_name, source_type="file", jd_id=payload.jd_id)
    try:
        name, text = extract_text_from_path(upload_path)
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _profile_intake_from_text(text=text, name=name, source_type="file", jd_id=payload.jd_id)


def _profile_intake_from_text(*, text: str, name: str, source_type: str, jd_id: str | None) -> ProfileIntakeResponse:
    document_id = ""
    chunks_indexed = 0
    document_type = "notes"
    if source_type in {"link", "file", "text"}:
        document_type = _classify_profile_document_type(name, text, source_type)
        if document_type == "jd":
            record = JdStore().create_from_text(name=name, text=text)
            return ProfileIntakeResponse(
                source_type=source_type,
                document_id=record.document_id,
                document_type="jd",
                chunks_indexed=0,
                word_count=len(text.split()),
                section_count=_section_count(text),
                summary="This looks like a Target JD. I saved it to Target JD instead of Profile, so it will not be used as candidate evidence.",
                review=InterviewAnswerReviewResponse(
                    score=1,
                    strengths=["Routed external job data to Target JD."],
                    gaps=["Profile facts were not created from this JD. Add resume, LinkedIn, or project evidence for candidate data."],
                    follow_up_questions=["Open Target JD to review role requirements and run JD/Profile matching."],
                    profile_updates=[],
                    suggested_rewrite="",
                    risk_warning="Classified as Target JD, not user Profile evidence.",
                    context_refs=[record.jd_id],
                    unsupported_claims=[],
                ),
                profile_candidates=[],
                follow_up_questions=["Open Target JD to analyze this role against confirmed Profile evidence."],
            )
        document_id = save_document(name, document_type, text)
        chunks_indexed = RagStore().index_document(document_id, text)

    review = InterviewReviewEngine().review(
        InterviewAnswerReviewRequest(
            question=(
                "Profile intake: summarize the source, identify high-quality candidate facts, "
                "and reject vague or unsupported claims."
            ),
            answer=_clip_for_profile_review(text),
            jd_id=jd_id,
        )
    )
    structured_candidates, follow_up_questions = _analyze_profile_candidates(text, name, document_type=document_type, source_type=source_type)
    structured_candidates = _filter_profile_candidates_against_existing(structured_candidates)
    if structured_candidates:
        structured_candidates = ProfileEvidenceStore().stage_candidates(
            structured_candidates,
            source_id=document_id or _profile_memory_source_id(text, name),
            source_name=name,
            source_type=source_type if source_type != "memory" else "user_note",
            raw_text=text,
        )
    profile_candidates = _profile_candidate_updates(text, name, structured_candidates)
    if profile_candidates:
        review.profile_updates = _merge_profile_candidate_updates(review.profile_updates, profile_candidates)
    review.follow_up_questions = _dedupe_candidates([*follow_up_questions, *review.follow_up_questions])[:8]
    return ProfileIntakeResponse(
        source_type=source_type,
        document_id=document_id,
        document_type=document_type,
        chunks_indexed=chunks_indexed,
        word_count=len(text.split()),
        section_count=_section_count(text),
        summary=_summarize_profile_intake(text, source_type, document_type=document_type),
        review=review,
        profile_candidates=structured_candidates,
        follow_up_questions=review.follow_up_questions,
    )


@app.get("/jds", response_model=list[JdRecord])
def list_jds() -> list[JdRecord]:
    return JdStore().list()


@app.post("/jds/text", response_model=JdRecord)
def create_jd_from_text(payload: JdTextRequest) -> JdRecord:
    return JdStore().create_from_text(name=payload.name, text=payload.text)


@app.post("/jds/url", response_model=JdRecord)
def create_jd_from_url(payload: JdUrlRequest) -> JdRecord:
    try:
        name, text = fetch_visible_text(payload.url)
    except Exception as exc:
        store = JdStore()
        record = store.create_from_text(
            name=_name_for_unreadable_jd_link(payload.url),
            text=_unreadable_jd_link_note(payload.url, exc),
            source_url=payload.url,
        )
        record.status = "needs_review"
        store.save(record)
        return record
    if _is_low_quality_jd_page(text):
        store = JdStore()
        record = store.create_from_text(
            name=_name_for_unreadable_jd_link(payload.url),
            text=_unreadable_jd_link_note(payload.url, RuntimeError("Fetched page did not contain a readable job description")),
            source_url=payload.url,
        )
        record.status = "needs_review"
        store.save(record)
        return record
    return JdStore().create_from_text(name=name, text=text, source_url=payload.url)


@app.post("/jds/file", response_model=JdRecord)
def create_jd_from_file(payload: JdFileRequest) -> JdRecord:
    try:
        name, text = extract_text_from_path(payload.path)
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return JdStore().create_from_text(name=name, text=text)


@app.get("/jds/{jd_id}", response_model=JdRecord)
def read_jd(jd_id: str) -> JdRecord:
    try:
        return JdStore().get(jd_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="JD not found") from exc


@app.get("/jds/{jd_id}/match")
def match_jd(jd_id: str) -> object:
    try:
        record = JdStore().get(jd_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="JD not found") from exc
    return MatchEngine().match_jd(record)


@app.patch("/jds/{jd_id}", response_model=JdRecord)
def update_jd(jd_id: str, payload: JdUpdateRequest) -> JdRecord:
    try:
        return JdStore().update(jd_id, payload)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="JD not found") from exc


@app.post("/jds/{jd_id}/research", response_model=JdRecord)
def refresh_jd_research(jd_id: str) -> JdRecord:
    try:
        return JdStore().research(jd_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="JD not found") from exc


@app.post("/jds/{jd_id}/interviewers", response_model=InterviewerResearchResponse)
def research_jd_interviewers(jd_id: str, payload: InterviewerResearchRequest) -> InterviewerResearchResponse:
    try:
        record, briefs = JdStore().research_interviewers(jd_id, payload.names)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="JD not found") from exc
    return InterviewerResearchResponse(interviewers=briefs, notes=record.research_notes)


@app.delete("/jds/{jd_id}", response_model=dict)
def delete_jd(jd_id: str) -> dict:
    JdStore().delete(jd_id)
    return {"ok": True}


@app.post("/transcripts/events", response_model=TranscriptEvent)
def add_transcript_event(payload: TranscriptEvent) -> TranscriptEvent:
    SessionStore().append_transcript(payload)
    return payload


@app.post("/transcripts/translate", response_model=TranscriptTranslateResponse)
def translate_transcript(payload: TranscriptTranslateRequest) -> TranscriptTranslateResponse:
    return translate_transcript_text(payload.text, target_language=payload.target_language)


@app.get("/sessions/default")
def read_default_session() -> dict:
    return SessionStore().read()


@app.get("/sessions/default/summary", response_model=SessionSummaryResponse)
def read_default_session_summary() -> SessionSummaryResponse:
    return SessionStore().summary()


@app.delete("/sessions/default/transcripts/{event_id}", response_model=dict)
def delete_transcript_event(event_id: str) -> dict:
    removed = SessionStore().delete_transcript(event_id)
    return {"ok": removed}


@app.delete("/sessions/default/answers/{index}", response_model=dict)
def delete_session_answer(index: int) -> dict:
    removed = SessionStore().delete_answer(index)
    return {"ok": removed}


@app.delete("/sessions/default/reviews/{index}", response_model=dict)
def delete_session_review(index: int) -> dict:
    removed = SessionStore().delete_review(index)
    return {"ok": removed}


@app.delete("/sessions/default", response_model=dict)
def clear_default_session() -> dict:
    SessionStore().clear()
    return {"ok": True}


@app.post("/interview/review-answer", response_model=InterviewAnswerReviewResponse)
def review_interview_answer(payload: InterviewAnswerReviewRequest) -> InterviewAnswerReviewResponse:
    review = InterviewReviewEngine().review(payload)
    _stage_review_profile_updates(payload, review)
    if payload.save_session:
        SessionStore().append_review(payload, review)
    return review


@app.post("/practice/plan", response_model=PracticePlanResponse)
def create_practice_plan(payload: PracticePlanRequest) -> PracticePlanResponse:
    return PracticePlanner().build(payload)


@app.get("/practice/questions", response_model=list[PracticeQuestionRecord])
def list_practice_questions() -> list[PracticeQuestionRecord]:
    return PracticeQuestionStore().list()


@app.post("/practice/questions", response_model=PracticeQuestionSaveResponse)
def save_practice_question(payload: PracticeQuestionSaveRequest) -> PracticeQuestionSaveResponse:
    return PracticeQuestionSaveResponse(question=PracticeQuestionStore().save(payload))


@app.patch("/practice/questions/{question_id}", response_model=PracticeQuestionSaveResponse)
def update_practice_question(question_id: str, payload: PracticeQuestionUpdateRequest) -> PracticeQuestionSaveResponse:
    try:
        question = PracticeQuestionStore().update(question_id, payload)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Practice question not found") from exc
    return PracticeQuestionSaveResponse(question=question)


@app.delete("/practice/questions/{question_id}", response_model=dict)
def delete_practice_question(question_id: str) -> dict:
    removed = PracticeQuestionStore().delete(question_id)
    return {"ok": removed}


@app.get("/audio/status")
def audio_status() -> dict:
    return {
        "stack": audio_stack_status(),
        "devices": [device.__dict__ for device in list_audio_devices()],
        "capture": [status.model_dump(mode="json") for status in capture_manager.status()],
    }


@app.get("/audio/capture/status", response_model=list[AudioCaptureStatus])
def audio_capture_status() -> list[AudioCaptureStatus]:
    return capture_manager.status()


@app.post("/audio/capture/start", response_model=AudioCaptureStatus)
def start_audio_capture(payload: AudioCaptureRequest) -> AudioCaptureStatus:
    try:
        return capture_manager.start(payload)
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/audio/capture/stop", response_model=AudioCaptureStatus)
def stop_audio_capture(payload: AudioCaptureStopRequest) -> AudioCaptureStatus:
    return capture_manager.stop(payload)


@app.post("/audio/capture/probe", response_model=AudioProbeResponse)
def probe_audio_capture(payload: AudioProbeRequest) -> AudioProbeResponse:
    return capture_manager.probe(payload)


@app.post("/audio/transcribe-file", response_model=list[TranscriptEvent])
def transcribe_audio_file(payload: TranscribeFileRequest) -> list[TranscriptEvent]:
    try:
        events = transcribe_file(payload.path, source=payload.source, model_size=payload.model_size)
    except (FileNotFoundError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    for event in events:
        SessionStore().append_transcript(event)
    return events


def _infer_profile_intake_source(content: str, source_type: str) -> str:
    if source_type != "auto":
        return source_type

    value = content.strip()
    if value.lower().startswith(("http://", "https://")):
        return "link"
    if _looks_like_local_document_path(value):
        return "file"
    if len(value) > 700 or value.count("\n") >= 6:
        return "text"
    return "memory"


def _looks_like_local_document_path(value: str) -> bool:
    if "\n" in value:
        return False
    suffix = Path(value.strip('"')).suffix.lower()
    if suffix not in {".pdf", ".docx", ".xlsx", ".txt", ".md", ".csv", ".json", ".html", ".htm"}:
        return False
    return value.startswith("\\\\") or Path(value).drive != "" or Path(value).is_absolute()


def _clip_for_profile_review(text: str) -> str:
    cleaned = " ".join(text.split())
    if len(cleaned) <= 6000:
        return cleaned
    return cleaned[:6000].rstrip() + "..."


def _classify_profile_document_type(name: str, text: str, source_type: str) -> str:
    if source_type == "link":
        return "notes"
    lower_name = name.lower()
    lower_text = text.lower()
    if _looks_like_target_jd(lower_text):
        return "jd"
    if any(marker in lower_name for marker in ("resume", "cv", "h1b", "curriculum")):
        return "resume"
    resume_markers = sum(marker in lower_text for marker in ("education", "experience", "skills", "publication", "projects", "research"))
    if resume_markers >= 3:
        return "resume"
    if any(marker in lower_text for marker in ("project", "problem", "objective", "result", "impact", "challenge")):
        return "project"
    return "notes"


def _looks_like_target_jd(lower_text: str) -> bool:
    jd_markers = (
        "job description",
        "responsibilities",
        "requirements",
        "qualifications",
        "preferred qualifications",
        "minimum qualifications",
        "what you will do",
        "what you'll do",
        "about the role",
        "we are looking for",
        "you will",
        "equal opportunity",
        "apply now",
    )
    candidate_markers = ("my experience", "my role", "i built", "i developed", "i managed", "education", "gpa")
    jd_score = sum(marker in lower_text for marker in jd_markers)
    candidate_score = sum(marker in lower_text for marker in candidate_markers)
    return jd_score >= 2 and jd_score > candidate_score


def _safe_upload_name(name: str) -> str:
    normalized = Path(name.replace("\\", "/")).name.strip()
    if not normalized:
        normalized = "profile-upload.txt"
    safe = "".join(ch if ch.isalnum() or ch in {" ", ".", "-", "_"} else "-" for ch in normalized).strip(" .")
    return (safe or "profile-upload.txt")[:140]


def _profile_memory_source_id(text: str, name: str) -> str:
    digest = hashlib.sha1(f"{name}|{text[:1200]}".encode("utf-8")).hexdigest()[:14]
    return f"profile_source_{digest}"


def _stage_review_profile_updates(payload: InterviewAnswerReviewRequest, review: InterviewAnswerReviewResponse) -> None:
    updates = [item for item in review.profile_updates if item.strip()]
    if not updates:
        return
    candidates = [
        _profile_candidate(
            category=profileCategoryFromReviewUpdate(update),
            title=_candidate_title_from_text(update, "Review evidence"),
            content=update,
            source_name="Answer review",
            confidence="medium",
            rationale="Detected from an answer review. Requires user confirmation before it becomes Profile evidence.",
            follow_up_questions=_follow_up_questions_for_fact(update),
        )
        for update in updates[:5]
    ]
    source_text = f"Question: {payload.question}\nAnswer: {payload.answer}"
    ProfileEvidenceStore().stage_candidates(
        candidates,
        source_id=_profile_memory_source_id(source_text, "answer-review"),
        source_name="Answer review",
        source_type="practice_answer",
        raw_text=source_text,
    )


def profileCategoryFromReviewUpdate(value: str) -> ProfileCategory:
    lower = value.lower()
    if any(term in lower for term in ("skill", "tools:", "power bi", "sql", "python", "tableau")) and len(value.split()) <= 40:
        return "skills"
    if any(term in lower for term in ("role:", "project", "built", "created", "led", "managed", "automated", "dashboard")):
        return "work_experience"
    return "interview_insights"


def _analyze_profile_candidates(
    text: str,
    source_name: str,
    *,
    document_type: str,
    source_type: str,
) -> tuple[list[ProfileCandidateUpdate], list[str]]:
    heuristic_candidates, heuristic_questions = _heuristic_profile_candidates(text, source_name)
    contextual_candidates = _profile_context_update_candidates(text, source_name)
    if contextual_candidates:
        heuristic_candidates = _merge_profile_candidate_sources(contextual_candidates, heuristic_candidates)
    normalized_outline = _profile_candidate_outline(heuristic_candidates)
    existing_profile_context = _profile_context_summary()
    llm = DeepSeekAdapter()
    if llm.is_mock:
        return heuristic_candidates, heuristic_questions

    try:
        payload = llm.chat_json(
            [
                {
                    "role": "system",
                    "content": (
                        "You extract interview profile facts from resumes, links, notes, and project descriptions. "
                        "Return only evidence-backed facts as JSON. Do not invent employers, dates, metrics, tools, "
                        "degrees, or outcomes. Prefer concise, user-editable candidate facts over raw chunks. "
                        "Never use a company/location line as a job role. If the title is missing, set Role to "
                        "'Needs title confirmation' and keep the employer in Company/Context. "
                        "When the user provides a correction or missing field for an existing Profile record, "
                        "return an updated version of that existing record instead of creating a duplicate."
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        "Extract candidate facts for ShadowTwin Profile confirmation cards.\n"
                        "Allowed categories: education, skills, research_focus, publications, work_experience, "
                        "teaching, awards, behavioral_stories, interview_insights.\n"
                        "For resume experience, synthesize each role/project into one LinkedIn-style Work Experience fact with "
                        "role, company/context, dates, action, tools, impact, and interview value when supported. "
                        "For education, synthesize school, degree, dates, GPA, and location when supported. "
                        "For skills, group related tools instead of returning one raw chunk. Ask follow-up questions when a bullet lacks "
                        "metrics, scope, ownership, or outcome.\n"
                        "Work optimized_content must use these lines when possible: Role, Company/Context, Location, Dates, Actions, "
                        "Tools, Impact, Interview value. Do not set Role to an employer, school, city, or state. "
                        "If the source contains multiple roles at the same company, return separate work_experience candidates.\n"
                        "If the source is a short correction such as GPA, dates, title, location, or company, match it against "
                        "the existing confirmed Profile context and output the full updated record.\n"
                        'Return JSON: {"candidates":[{"category":"","title":"","content":"","optimized_content":"","rationale":"",'
                        '"confidence":"high|medium|low","follow_up_questions":[]}],"follow_up_questions":[]}.\n'
                        f"Source name: {source_name}\nSource type: {source_type}\nDocument type: {document_type}\n"
                        f"Existing confirmed Profile context:\n{existing_profile_context or '(none)'}\n"
                        f"Normalized parser outline:\n{normalized_outline or '(none)'}\n"
                        f"Source text:\n{_clip_for_profile_review(text)}"
                    ),
                },
            ],
            temperature=0.1,
            max_tokens=2400,
        )
    except Exception:
        return heuristic_candidates, heuristic_questions

    candidates = _coerce_profile_candidates(payload.get("candidates"), source_name)
    questions = _dedupe_candidates([*list(_string_list(payload.get("follow_up_questions"))), *heuristic_questions])[:8]
    if not candidates:
        return heuristic_candidates, questions
    if contextual_candidates:
        return _merge_profile_candidate_sources(contextual_candidates, _merge_profile_candidate_sources(candidates, heuristic_candidates))[:18], questions
    return _merge_profile_candidate_sources(candidates, heuristic_candidates)[:18], questions


def _heuristic_profile_candidates(text: str, source_name: str) -> tuple[list[ProfileCandidateUpdate], list[str]]:
    extracted = heuristic_profile(text, source_name)
    candidates: list[ProfileCandidateUpdate] = []

    def add(category: str, content: str, *, title: str = "", confidence: str = "medium", questions: list[str] | None = None) -> None:
        cleaned = " ".join(content.split()).strip()
        if len(cleaned) < 4:
            return
        candidates.append(
            _profile_candidate(
                category=category,
                title=title,
                content=cleaned,
                source_name=source_name,
                confidence=confidence,
                rationale="Extracted from uploaded source evidence.",
                follow_up_questions=questions or [],
            )
        )

    resume_education = _resume_education_candidates(text, source_name)
    resume_skills = _resume_skill_candidates(text, source_name)
    resume_work = _resume_work_candidates(text, source_name)
    resume_projects = _resume_project_candidates(text, source_name)
    candidates.extend([*resume_education, *resume_skills, *resume_work, *resume_projects])

    if not resume_education:
        for item in extracted.education[:5]:
            add("education", item, title="Education", confidence="high")
    if not resume_skills:
        skill_summary = _skills_summary_candidate(extracted.skills)
        if skill_summary:
            add("skills", skill_summary, title="Technical skills", confidence="high")
    if not resume_work:
        work_items = _structured_work_fallback(extracted.work_experience) or _group_work_experience(extracted.work_experience)
    else:
        work_items = []
    for item in work_items[:8]:
        add(
            "work_experience",
            item,
            title=_candidate_title_from_text(item, "Work experience"),
            questions=_follow_up_questions_for_fact(item),
        )
    for item in extracted.research_focus[:6]:
        add("research_focus", item, title="Research focus")
    for item in extracted.publications[:5]:
        add("publications", item, title="Publication", confidence="high")
    for item in extracted.teaching[:4]:
        add("teaching", item, title="Teaching")
    for item in extracted.awards[:4]:
        add("awards", item, title="Award", confidence="high")
    if not resume_projects:
        for project in extracted.projects[:4]:
            parts = [project.title, project.impact, project.objective, project.problem]
            value = next((part for part in parts if part), "")
            if value and not _looks_action_or_continuation_line(value):
                add(
                    "work_experience",
                    _format_project_candidate_content(
                        title=project.title or "Project experience",
                        dates=_extract_date_range(value),
                        actions=project.objective or project.problem or value,
                        tools=project.tools,
                        impact=project.impact,
                    ),
                    title=f"Project - {project.title or 'Project experience'}",
                    questions=_follow_up_questions_for_fact(value),
                )

    questions = _dedupe_candidates(
        question
        for candidate in candidates
        for question in candidate.follow_up_questions
    )[:8]
    if not questions and candidates:
        questions = [
            "Which result, metric, or business outcome should be attached to the strongest experience?",
            "Which part did you personally own versus support?",
        ]
    return _dedupe_profile_candidates(candidates), questions


def _profile_candidate_updates(
    text: str,
    source_name: str,
    structured_candidates: list[ProfileCandidateUpdate] | None = None,
) -> list[str]:
    if structured_candidates is None:
        structured_candidates, _questions = _heuristic_profile_candidates(text, source_name)
    return _dedupe_candidates(
        f"{_profile_category_label(candidate.category)}: {candidate.optimized_content or candidate.content}"
        for candidate in structured_candidates
    )


def _coerce_profile_candidates(raw: object, source_name: str) -> list[ProfileCandidateUpdate]:
    if not isinstance(raw, list):
        return []
    candidates: list[ProfileCandidateUpdate] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        content = str(item.get("content", "")).strip()
        if not content:
            continue
        candidates.append(
            _profile_candidate(
                category=str(item.get("category", "")),
                title=str(item.get("title", "")),
                content=content,
                optimized_content=str(item.get("optimized_content", "")).strip(),
                source_name=str(item.get("source_name") or source_name),
                confidence=str(item.get("confidence", "medium")),
                rationale=str(item.get("rationale", "")),
                follow_up_questions=list(_string_list(item.get("follow_up_questions"))),
            )
        )
    return _dedupe_profile_candidates(candidates)


def _profile_candidate(
    *,
    category: str,
    title: str,
    content: str,
    source_name: str,
    confidence: str,
    rationale: str,
    follow_up_questions: list[str],
    optimized_content: str = "",
) -> ProfileCandidateUpdate:
    normalized_category = _normalize_profile_category(category)
    normalized_confidence = confidence if confidence in {"high", "medium", "low"} else "medium"
    cleaned = " ".join(content.split()).strip()
    title_value = (title or _candidate_title_from_text(cleaned, _profile_category_label(normalized_category)))[:120]
    optimized = _optimized_profile_candidate_content(normalized_category, title_value, optimized_content or cleaned)
    optimized = _repair_profile_candidate_content(normalized_category, title_value, optimized)
    quality_questions = _profile_candidate_quality_questions(normalized_category, optimized)
    digest = hashlib.sha1(f"{source_name}|{normalized_category}|{_profile_candidate_key(normalized_category, optimized)}".encode("utf-8")).hexdigest()[:12]
    return ProfileCandidateUpdate(
        id=f"profile_candidate_{digest}",
        category=normalized_category,
        title=title_value,
        content=cleaned,
        optimized_content=optimized,
        rationale=rationale or "Extracted from source evidence for user confirmation.",
        confidence=normalized_confidence,
        source_name=source_name,
        follow_up_questions=_dedupe_candidates([*follow_up_questions, *quality_questions])[:3],
    )


def _normalize_profile_category(value: str) -> str:
    cleaned = value.strip().lower().replace("-", "_").replace(" ", "_")
    aliases = {
        "experience": "work_experience",
        "employment": "work_experience",
        "work": "work_experience",
        "project": "work_experience",
        "projects": "work_experience",
        "research": "research_focus",
        "publication": "publications",
        "award": "awards",
        "honor": "awards",
        "honors": "awards",
        "story": "behavioral_stories",
        "behavioral": "behavioral_stories",
        "insight": "interview_insights",
    }
    allowed = {
        "education",
        "skills",
        "research_focus",
        "publications",
        "work_experience",
        "teaching",
        "awards",
        "behavioral_stories",
        "interview_insights",
    }
    normalized = aliases.get(cleaned, cleaned)
    return normalized if normalized in allowed else "interview_insights"


def _profile_category_label(category: str) -> str:
    return {
        "education": "Education",
        "skills": "Skills",
        "research_focus": "Research Focus",
        "publications": "Publications",
        "work_experience": "Work Experience",
        "teaching": "Teaching",
        "awards": "Awards",
        "behavioral_stories": "Behavioral Stories",
        "interview_insights": "Interview Insights",
    }.get(category, "Interview Insights")


def _dedupe_profile_candidates(candidates: list[ProfileCandidateUpdate]) -> list[ProfileCandidateUpdate]:
    seen: set[str] = set()
    output: list[ProfileCandidateUpdate] = []
    for candidate in candidates:
        key = f"{candidate.category}|{_profile_candidate_key(candidate.category, candidate.optimized_content or candidate.content)}"
        if not candidate.content.strip() or key in seen:
            continue
        if any(_same_profile_candidate(candidate, existing) for existing in output):
            continue
        seen.add(key)
        output.append(candidate)
    return output


def _merge_profile_candidate_sources(
    primary: list[ProfileCandidateUpdate],
    secondary: list[ProfileCandidateUpdate],
) -> list[ProfileCandidateUpdate]:
    output: list[ProfileCandidateUpdate] = []
    for candidate in [*primary, *secondary]:
        if not candidate.content.strip():
            continue
        if any(_same_profile_candidate(candidate, existing) for existing in output):
            continue
        output.append(candidate)
    return output


def _same_profile_candidate(left: ProfileCandidateUpdate, right: ProfileCandidateUpdate) -> bool:
    if left.category != right.category:
        return False
    left_value = left.optimized_content or left.content
    right_value = right.optimized_content or right.content
    left_identity = _profile_candidate_identity(left)
    right_identity = _profile_candidate_identity(right)
    if left_identity and right_identity and left_identity == right_identity:
        return True
    left_key = _profile_candidate_key(left.category, left_value)
    right_key = _profile_candidate_key(right.category, right_value)
    if left_key and right_key and left_key == right_key:
        return True
    if left.category in {"work_experience", "education"} and _candidate_token_overlap(left_value, right_value) >= 0.82:
        return True
    return False


def _profile_candidate_identity(candidate: ProfileCandidateUpdate) -> str:
    fields = _profile_field_map(candidate.optimized_content or candidate.content)
    if candidate.category == "work_experience":
        role = _identity_token(fields.get("role") or candidate.title)
        company = _identity_token(fields.get("company/context") or fields.get("company"))
        dates = _identity_token(fields.get("dates"))
        if role and company:
            return "|".join(part for part in (role, company, dates) if part)
    if candidate.category == "education":
        school = _identity_token(fields.get("school") or candidate.title)
        degree = _identity_token(fields.get("degree"))
        if school:
            return "|".join(part for part in (school, degree) if part)
    if candidate.category == "skills":
        cluster = _identity_token(fields.get("skill cluster") or candidate.title)
        if cluster:
            return cluster
    return ""


def _identity_token(value: str | None) -> str:
    if not value:
        return ""
    text = value.lower().replace(".", "")
    text = re.sub(r"\b(?:jan|january)\b", "jan", text)
    text = re.sub(r"\b(?:feb|february)\b", "feb", text)
    text = re.sub(r"\b(?:mar|march)\b", "mar", text)
    text = re.sub(r"\b(?:apr|april)\b", "apr", text)
    text = re.sub(r"\b(?:jun|june)\b", "jun", text)
    text = re.sub(r"\b(?:jul|july)\b", "jul", text)
    text = re.sub(r"\b(?:aug|august)\b", "aug", text)
    text = re.sub(r"\b(?:sep|sept|september)\b", "sep", text)
    text = re.sub(r"\b(?:oct|october)\b", "oct", text)
    text = re.sub(r"\b(?:nov|november)\b", "nov", text)
    text = re.sub(r"\b(?:dec|december)\b", "dec", text)
    return re.sub(r"[^a-z0-9+#]+", " ", text).strip()


def _filter_profile_candidates_against_existing(candidates: list[ProfileCandidateUpdate]) -> list[ProfileCandidateUpdate]:
    if not candidates:
        return []
    profile = ProfileStore().get()
    existing_by_category: dict[str, list[str]] = {
        "education": profile.education,
        "skills": profile.skills,
        "research_focus": profile.research_focus,
        "publications": profile.publications,
        "work_experience": profile.work_experience,
        "teaching": profile.teaching,
        "awards": profile.awards,
        "behavioral_stories": profile.behavioral_stories,
        "interview_insights": profile.interview_insights,
    }
    output: list[ProfileCandidateUpdate] = []
    for candidate in candidates:
        value = candidate.optimized_content or candidate.content
        key = _profile_candidate_key(candidate.category, value)
        is_duplicate = False
        for existing in existing_by_category.get(candidate.category, []):
            existing_key = _profile_candidate_key(candidate.category, existing)
            if key and existing_key and (key == existing_key or _candidate_token_overlap(value, existing) >= 0.78):
                is_duplicate = not _profile_candidate_adds_new_detail(candidate.category, value, existing)
                break
        if not is_duplicate:
            output.append(candidate)
    return output


def _profile_candidate_adds_new_detail(category: str, candidate_value: str, existing_value: str) -> bool:
    candidate_fields = _profile_field_map(candidate_value)
    existing_fields = _profile_field_map(existing_value)
    if not candidate_fields:
        return False
    if category == "work_experience":
        for key in ("role", "company/context", "company", "location", "dates", "tools"):
            candidate_detail = candidate_fields.get(key, "").strip()
            existing_detail = existing_fields.get(key, "").strip()
            if _usable_profile_detail(candidate_detail) and not _usable_profile_detail(existing_detail):
                return True
        candidate_impact = candidate_fields.get("impact", "").strip()
        existing_impact = existing_fields.get("impact", "").strip()
        if _usable_profile_detail(candidate_impact) and not _usable_profile_detail(existing_impact):
            return True
        if (
            _usable_profile_detail(candidate_impact)
            and _usable_profile_detail(existing_impact)
            and candidate_impact.lower() != existing_impact.lower()
            and _detail_has_metric(candidate_impact)
            and not _detail_has_metric(existing_impact)
        ):
            return True
        return False
    keys_by_category = {
        "education": ("gpa", "degree", "school", "location", "dates", "details"),
        "skills": ("skill cluster", "tools", "details", "evidence"),
    }
    for key in keys_by_category.get(category, ("details", "evidence", "title")):
        candidate_detail = candidate_fields.get(key, "").strip()
        if not _usable_profile_detail(candidate_detail):
            continue
        existing_detail = existing_fields.get(key, "").strip()
        if not _usable_profile_detail(existing_detail):
            return True
        if key == "gpa" and _normalize_gpa_detail(candidate_detail) != _normalize_gpa_detail(existing_detail):
            return True
        if candidate_detail.lower() != existing_detail.lower() and candidate_detail.lower() not in existing_detail.lower():
            return True
    return False


def _usable_profile_detail(value: str) -> bool:
    cleaned = " ".join(value.split()).strip().lower()
    return bool(cleaned and cleaned not in {"n/a", "na", "none", "null", "unknown", "not applicable", "not specified"})


def _normalize_gpa_detail(value: str) -> str:
    match = re.search(r"[0-4](?:\.\d{1,3})?", value)
    return f"{float(match.group(0)):g}" if match else " ".join(value.lower().split())


def _detail_has_metric(value: str) -> bool:
    lower = value.lower()
    return bool(re.search(r"\d", value) or any(marker in lower for marker in ("increased", "reduced", "improved", "saved", "grew", "%")))


def _optimized_profile_candidate_content(category: str, title: str, value: str) -> str:
    structured = "\n".join(" ".join(line.split()) for line in value.splitlines() if line.strip())
    if not structured:
        return ""
    if _looks_structured_profile_value(structured):
        return structured
    cleaned = " ".join(value.split()).strip()
    if category == "work_experience":
        tools = _extract_known_tools(cleaned)
        impact = _extract_impact_phrase(cleaned)
        dates = _extract_date_range(cleaned)
        company = _extract_company_hint(cleaned)
        parts = [
            f"Role: {title}",
            f"Company/Context: {company}" if company else "",
            f"Dates: {dates}" if dates else "",
            f"Actions: {cleaned}",
            f"Tools: {', '.join(tools)}" if tools else "",
            f"Impact: {impact}" if impact else "Impact: Needs metric, scope, or business outcome confirmation.",
        ]
        return "\n".join(part for part in parts if part)
    if category == "education":
        dates = _extract_date_range(cleaned)
        parts = [
            f"School: {title if title != 'Education' else cleaned}",
            f"Dates: {dates}" if dates else "",
            f"Details: {cleaned}",
        ]
        return "\n".join(part for part in parts if part)
    if category == "skills":
        tools = _extract_known_tools(cleaned)
        return "\n".join(
            [
                f"Skill cluster: {title if title != 'Skill' else 'Technical skills'}",
                f"Tools: {', '.join(tools) if tools else cleaned}",
                f"Evidence: {cleaned}",
            ]
        )
    return cleaned


def _looks_structured_profile_value(value: str) -> bool:
    lower = value.lower()
    markers = ("role:", "school:", "skill cluster:", "tools:", "impact:", "dates:", "company/context:", "actions:")
    return sum(marker in lower for marker in markers) >= 2


def _profile_candidate_outline(candidates: list[ProfileCandidateUpdate]) -> str:
    lines: list[str] = []
    for candidate in candidates[:14]:
        value = (candidate.optimized_content or candidate.content).strip()
        if not value:
            continue
        lines.append(f"- {candidate.category} | {candidate.title}\n{value[:900]}")
    return "\n".join(lines)[:6000]


def _profile_context_summary() -> str:
    profile = ProfileStore().get()
    groups = (
        ("education", profile.education),
        ("work_experience", profile.work_experience),
        ("skills", profile.skills),
        ("research_focus", profile.research_focus),
        ("publications", profile.publications),
        ("teaching", profile.teaching),
        ("awards", profile.awards),
        ("behavioral_stories", profile.behavioral_stories),
        ("interview_insights", profile.interview_insights),
    )
    lines: list[str] = []
    for category, values in groups:
        for index, value in enumerate(values[:8], start=1):
            cleaned = "\n".join(line for line in value.splitlines() if line.strip())
            if cleaned:
                lines.append(f"- {category}[{index}]\n{cleaned[:700]}")
    return "\n".join(lines)[:7000]


def _profile_context_update_candidates(text: str, source_name: str) -> list[ProfileCandidateUpdate]:
    lower = text.lower()
    if not any(marker in lower for marker in ("update", "udpate", "correct", "change", "set", "add", "gpa")):
        return []
    candidates: list[ProfileCandidateUpdate] = []
    candidates.extend(_education_context_update_candidates(text, source_name))
    return _dedupe_profile_candidates(candidates)


def _education_context_update_candidates(text: str, source_name: str) -> list[ProfileCandidateUpdate]:
    updates = _extract_education_gpa_updates(text)
    if not updates:
        return []
    profile = ProfileStore().get()
    candidates: list[ProfileCandidateUpdate] = []
    for target, gpa in updates:
        existing = _match_education_profile_item(profile.education, target)
        if not existing:
            continue
        updated = _upsert_structured_profile_field(existing, "GPA", gpa)
        if not _profile_candidate_adds_new_detail("education", updated, existing):
            continue
        fields = _profile_field_map(updated)
        title = fields.get("school") or fields.get("degree") or target.title()
        candidates.append(
            _profile_candidate(
                category="education",
                title=title,
                content=updated,
                optimized_content=updated,
                source_name=source_name,
                confidence="high",
                rationale="Matched your correction to an existing Education record; confirm to update that record.",
                follow_up_questions=[],
            )
        )
    return candidates


def _extract_education_gpa_updates(text: str) -> list[tuple[str, str]]:
    normalized = " ".join(text.replace("G.P.A.", "GPA").replace("g.p.a.", "GPA").split())
    if "gpa" not in normalized.lower():
        return []
    target_pattern = r"(bachelor(?:'s)?|undergrad(?:uate)?|master(?:'s)?|graduate|phd|doctorate|mba|b\.?\s?s\.?|m\.?\s?s\.?)"
    score_pattern = r"([0-4](?:\.\d{1,3})?)(?:\s*/\s*4(?:\.0+)?)?"
    chunks = [normalized, *re.split(r"\s*(?:,|;|\band\b)\s*", normalized)]
    seen: set[str] = set()
    output: list[tuple[str, str]] = []

    def add(target: str, score: str) -> None:
        canonical = _canonical_education_target(target)
        if not canonical:
            return
        try:
            numeric = float(score)
        except ValueError:
            return
        if numeric < 0 or numeric > 4.33:
            return
        gpa = f"{numeric:g}"
        key = f"{canonical}|{gpa}"
        if key not in seen:
            seen.add(key)
            output.append((canonical, gpa))

    for chunk in chunks:
        if not chunk:
            continue
        for match in re.finditer(rf"{score_pattern}\s*(?:for|in|on|to)\s*(?:my\s+)?{target_pattern}\b", chunk, flags=re.IGNORECASE):
            add(match.group(2), match.group(1))
        for match in re.finditer(
            rf"\b{target_pattern}\b(?:[^0-9]{{0,45}}?)(?:gpa\s*)?(?:is|=|:|to)?\s*{score_pattern}",
            chunk,
            flags=re.IGNORECASE,
        ):
            add(match.group(1), match.group(2))
    return output


def _canonical_education_target(value: str) -> str:
    cleaned = re.sub(r"[^a-z]+", "", value.lower())
    if cleaned in {"bachelor", "bachelors", "undergrad", "undergraduate", "bs"}:
        return "bachelor"
    if cleaned in {"master", "masters", "graduate", "mba", "ms"}:
        return "master"
    if cleaned in {"phd", "doctorate"}:
        return "doctoral"
    return ""


def _match_education_profile_item(items: list[str], target: str) -> str:
    aliases = {
        "bachelor": ("bachelor", "undergrad", "b.s", "bs ", "business administration"),
        "master": ("master", "graduate", "m.s", "ms ", "quantitative finance"),
        "doctoral": ("phd", "doctor", "doctoral"),
    }.get(target, (target,))
    for item in items:
        lower = f" {item.lower()} "
        if any(alias in lower for alias in aliases):
            return item
    return ""


def _upsert_structured_profile_field(value: str, label: str, next_value: str) -> str:
    target_key = label.lower()
    lines: list[str] = []
    replaced = False
    for raw in value.splitlines():
        line = raw.strip()
        if not line:
            continue
        if ":" in line:
            key, current = line.split(":", 1)
            normalized_key = key.strip().lower()
            current_value = current.strip()
            if normalized_key == target_key:
                lines.append(f"{label}: {next_value}")
                replaced = True
                continue
            if normalized_key in {"details", "impact", "evidence"} and not _usable_profile_detail(current_value):
                continue
        lines.append(line)
    if not replaced:
        insert_at = len(lines)
        if target_key == "gpa":
            anchor_keys = {"school", "degree", "location", "dates"}
            anchors = [index for index, line in enumerate(lines) if line.split(":", 1)[0].strip().lower() in anchor_keys]
            if anchors:
                insert_at = max(anchors) + 1
        lines.insert(insert_at, f"{label}: {next_value}")
    return "\n".join(lines)


def _resume_education_candidates(text: str, source_name: str) -> list[ProfileCandidateUpdate]:
    lines = _profile_section_lines(text, {"education"}, stop={"skills", "experience", "work experience", "project", "projects"})
    entries: list[dict[str, object]] = []
    current: dict[str, object] | None = None
    for raw in lines:
        line = _strip_profile_bullet(_normalize_profile_line(raw))
        if not line:
            continue
        if _looks_school_line(line):
            if current:
                entries.append(current)
            school, location = _split_name_location(line)
            current = {"school": school, "location": location, "degree": "", "dates": "", "details": []}
            continue
        if _looks_degree_line(line):
            dates = _extract_date_range(line)
            degree = _remove_text(line, dates).strip(" -,\t")
            if current is None:
                current = {"school": degree or "Education", "location": "", "degree": degree, "dates": dates, "details": []}
            else:
                current["degree"] = degree or current.get("degree", "")
                current["dates"] = dates or current.get("dates", "")
            continue
        if current is not None:
            details = list(current.get("details", []))
            details.append(line)
            current["details"] = details
    if current:
        entries.append(current)

    candidates: list[ProfileCandidateUpdate] = []
    for entry in entries[:6]:
        school = str(entry.get("school", "")).strip()
        degree = str(entry.get("degree", "")).strip()
        dates = str(entry.get("dates", "")).strip()
        location = str(entry.get("location", "")).strip()
        details = " ".join(str(item) for item in entry.get("details", []) if str(item).strip()).strip()
        if not school and not degree:
            continue
        optimized = "\n".join(
            part
            for part in (
                f"School: {school}" if school else "",
                f"Degree: {degree}" if degree else "",
                f"Location: {location}" if location else "",
                f"Dates: {dates}" if dates else "",
                f"Details: {details}" if details else "",
            )
            if part
        )
        candidates.append(
            _profile_candidate(
                category="education",
                title=school or degree or "Education",
                content=optimized,
                optimized_content=optimized,
                source_name=source_name,
                confidence="high",
                rationale="Grouped from resume education section.",
                follow_up_questions=[],
            )
        )
    return candidates


def _resume_skill_candidates(text: str, source_name: str) -> list[ProfileCandidateUpdate]:
    lines = _profile_section_lines(text, {"skills", "technical skills"}, stop={"education", "experience", "work experience", "project", "projects"})
    clusters: list[tuple[str, list[str]]] = []
    current_label = "Technical skills"
    current_values: list[str] = []
    for raw in lines:
        line = _strip_profile_bullet(_normalize_profile_line(raw))
        if not line:
            continue
        if ":" in line and line.index(":") <= 28:
            if current_values:
                clusters.append((current_label, current_values))
            label, value = line.split(":", 1)
            current_label = label.strip().title() or "Technical skills"
            current_values = [value.strip()] if value.strip() else []
        else:
            current_values.append(line)
    if current_values:
        clusters.append((current_label, current_values))

    candidates: list[ProfileCandidateUpdate] = []
    for label, values in clusters[:6]:
        evidence = " ".join(values).strip(" ,")
        if not evidence:
            continue
        known_tools = _extract_known_tools(evidence)
        optimized = "\n".join(
            [
                f"Skill cluster: {label}",
                f"Tools: {', '.join(known_tools) if known_tools else evidence}",
                f"Details: {evidence}",
            ]
        )
        candidates.append(
            _profile_candidate(
                category="skills",
                title=label,
                content=optimized,
                optimized_content=optimized,
                source_name=source_name,
                confidence="high",
                rationale="Grouped from resume skills section.",
                follow_up_questions=[],
            )
        )
    return candidates


def _resume_work_candidates(text: str, source_name: str) -> list[ProfileCandidateUpdate]:
    lines = _profile_section_lines(text, {"experience", "work experience"}, stop={"education", "skills", "project", "projects", "publications", "awards"})
    blocks = _parse_work_blocks(lines)
    candidates: list[ProfileCandidateUpdate] = []
    for block in blocks[:10]:
        role = str(block.get("role", "")).strip() or "Needs title confirmation"
        company = str(block.get("company", "")).strip()
        location = str(block.get("location", "")).strip()
        dates = str(block.get("dates", "")).strip()
        bullets = [str(item).strip() for item in block.get("bullets", []) if str(item).strip()]
        if _bad_role_value(role):
            if not company:
                company, location_hint = _split_name_location(role)
                location = location or location_hint
            role = "Needs title confirmation"
        if role == "Needs title confirmation" and not bullets:
            continue
        body = " ".join(bullets)
        actions = _compact_profile_sentence(body or company or role, limit=700)
        tools = _extract_known_tools(body)
        impact = _extract_impact_phrase(body)
        interview_value = _interview_value_for_work(role, body, tools)
        optimized = "\n".join(
            part
            for part in (
                f"Role: {role}",
                f"Company/Context: {company}" if company else "",
                f"Location: {location}" if location else "",
                f"Dates: {dates}" if dates else "",
                f"Actions: {actions}" if actions else "",
                f"Tools: {', '.join(tools)}" if tools else "",
                f"Impact: {impact}" if impact else "Impact: Needs metric, scope, or business outcome confirmation.",
                f"Interview value: {interview_value}" if interview_value else "",
            )
            if part
        )
        candidates.append(
            _profile_candidate(
                category="work_experience",
                title=role,
                content=optimized,
                optimized_content=optimized,
                source_name=source_name,
                confidence="high" if company and bullets else "medium",
                rationale="Grouped from resume experience section.",
                follow_up_questions=_follow_up_questions_for_work_block(role, dates, body, impact),
            )
        )
    return candidates


def _resume_project_candidates(text: str, source_name: str) -> list[ProfileCandidateUpdate]:
    lines = _profile_section_lines(text, {"project", "projects"}, stop={"education", "skills", "experience", "work experience", "publications", "awards"})
    projects: list[dict[str, object]] = []
    current: dict[str, object] | None = None

    def flush() -> None:
        nonlocal current
        if current and (current.get("title") or current.get("actions")):
            projects.append(current)
        current = None

    for raw in lines:
        line = _strip_profile_bullet(_normalize_profile_line(raw))
        if not line:
            continue
        header = _parse_project_header(line)
        if header and (current is None or current.get("actions")):
            flush()
            title, dates = header
            current = {"title": title, "dates": dates, "actions": []}
            continue
        if current is None:
            current = {"title": "Project experience", "dates": "", "actions": []}
        actions = list(current.get("actions", []))
        actions.append(line)
        current["actions"] = actions
    flush()

    candidates: list[ProfileCandidateUpdate] = []
    for project in projects[:5]:
        title = str(project.get("title", "")).strip() or "Project experience"
        dates = str(project.get("dates", "")).strip()
        actions = " ".join(str(item) for item in project.get("actions", []) if str(item).strip())
        if not actions and title == "Project experience":
            continue
        tools = _extract_known_tools(f"{title} {actions}")
        impact = _extract_impact_phrase(actions)
        optimized = _format_project_candidate_content(title=title, dates=dates, actions=actions or title, tools=tools, impact=impact)
        candidates.append(
            _profile_candidate(
                category="work_experience",
                title=f"Project - {title}",
                content=optimized,
                optimized_content=optimized,
                source_name=source_name,
                confidence="high" if actions else "medium",
                rationale="Grouped from resume project section.",
                follow_up_questions=_follow_up_questions_for_fact(actions or title),
            )
        )
    return candidates


def _parse_project_header(line: str) -> tuple[str, str] | None:
    if _looks_action_or_continuation_line(line):
        return None
    dates = _extract_date_range(line)
    if dates:
        title = _remove_text(line, dates).strip(" -,\t")
        return title or "Project experience", dates
    if len(line.split()) <= 14 and any(term in line.lower() for term in ("analysis", "dashboard", "model", "forecast", "project", "system")):
        return line, ""
    return None


def _format_project_candidate_content(*, title: str, dates: str, actions: str, tools: list[str], impact: str) -> str:
    compact_actions = _compact_profile_sentence(actions, limit=700)
    normalized_tools = canonicalize_skill_list(tools)
    return "\n".join(
        part
        for part in (
            f"Role: Project - {title}",
            "Company/Context: Academic or portfolio project",
            f"Dates: {dates}" if dates else "",
            f"Actions: {compact_actions}" if compact_actions else "",
            f"Tools: {', '.join(normalized_tools)}" if normalized_tools else "",
            f"Impact: {impact}" if impact else "Impact: Needs metric, scope, or business outcome confirmation.",
            "Interview value: Use this project to explain problem framing, technical approach, and measurable result.",
        )
        if part
    )


def _skills_summary_candidate(skills: list[str]) -> str:
    cleaned = canonicalize_skill_list(skills)
    if not cleaned:
        return ""
    return "\n".join(
        [
            "Skill cluster: Technical skills",
            f"Tools: {', '.join(cleaned)}",
            f"Details: {', '.join(cleaned)}",
        ]
    )


def _structured_work_fallback(items: list[str]) -> list[str]:
    filtered = [item for item in items if not _bad_role_value(item)]
    return _group_work_experience(filtered)


def _parse_work_blocks(lines: list[str]) -> list[dict[str, object]]:
    blocks: list[dict[str, object]] = []
    current_company = ""
    current_location = ""
    current: dict[str, object] | None = None

    def flush() -> None:
        nonlocal current
        if current and (current.get("role") or current.get("bullets")):
            blocks.append(current)
        current = None

    for raw in lines:
        original = _normalize_profile_line(raw)
        line = _strip_profile_bullet(original)
        if not line:
            continue
        if _looks_company_location_line(line):
            if current and current.get("bullets"):
                flush()
            current_company, current_location = _split_name_location(line)
            continue
        parsed = _parse_role_line(line)
        if parsed:
            role, dates, inline_company, inline_location = parsed
            flush()
            current = {
                "role": role,
                "company": inline_company or current_company,
                "location": inline_location or current_location,
                "dates": dates,
                "bullets": [],
            }
            if inline_company:
                current_company = inline_company
            if inline_location:
                current_location = inline_location
            continue
        if current is None:
            if current_company:
                current = {
                    "role": "Needs title confirmation",
                    "company": current_company,
                    "location": current_location,
                    "dates": "",
                    "bullets": [],
                }
            else:
                continue
        bullets = list(current.get("bullets", []))
        bullets.append(line)
        current["bullets"] = bullets
    flush()
    return blocks


def _profile_section_lines(text: str, starts: set[str], stop: set[str]) -> list[str]:
    output: list[str] = []
    active = False
    for raw in text.splitlines():
        line = _normalize_profile_line(raw)
        if not line:
            continue
        marker = line.strip(" :\t-*•").lower()
        if marker in starts:
            active = True
            continue
        if active and marker in stop:
            break
        if active:
            output.append(line)
    return output


def _normalize_profile_line(line: str) -> str:
    cleaned = " ".join(line.replace("\u2013", "-").replace("\u2014", "-").replace("每", "-").split())
    if not cleaned:
        return ""
    return _repair_spaced_pdf_text(cleaned)


def _repair_spaced_pdf_text(line: str) -> str:
    tokens = line.split()
    single_tokens = [token for token in tokens if len(token.strip(".,")) == 1 and token.strip(".,").isalnum()]
    if len(tokens) < 8 or len(single_tokens) / max(len(tokens), 1) < 0.55:
        return line
    compact = "".join(tokens)
    compact = re.sub(r"(?i)(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)\.?(\d{4})", r"\1. \2", compact)
    compact = re.sub(r"(\d{4})-(?=[A-Z])", r"\1 - ", compact)
    compact = re.sub(r"(?i)-(present|current)", r" - \1", compact)
    compact = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", compact)
    compact = re.sub(r"\b(PM|BI|QA|RLS)(?=(Analyst|Manager|Engineer|Developer|Specialist))", r"\1 ", compact)
    compact = re.sub(r"\b(Principal|Principle|Senior|Junior|Associate|Project|Product|Data|Business|Software)(?=(Analyst|Manager|Engineer|Developer|Specialist))", r"\1 ", compact)
    return " ".join(compact.split())


def _strip_profile_bullet(line: str) -> str:
    return line.strip(" \t-*•")


def _looks_school_line(line: str) -> bool:
    lower = line.lower()
    return any(term in lower for term in ("university", "college", "school", "institute")) and not _extract_date_range(line)


def _looks_degree_line(line: str) -> bool:
    lower = line.lower()
    return any(term in lower for term in ("bachelor", "master", "phd", "doctor", "degree", "science", "arts", "finance", "administration")) and bool(
        _extract_date_range(line)
    )


def _looks_company_location_line(line: str) -> bool:
    if _extract_date_range(line) or _contains_role_title(line):
        return False
    name, location = _split_name_location(line)
    if not location:
        return False
    lower_name = name.lower()
    company_terms = (
        "solutions",
        "technology",
        "technologies",
        "energy",
        "llc",
        "inc",
        "corp",
        "company",
        "co.",
        "group",
        "university",
        "education",
        "bank",
        "systems",
    )
    return len(name.split()) <= 8 and any(term in lower_name for term in company_terms)


def _split_name_location(line: str) -> tuple[str, str]:
    cleaned = line.strip(" ,")
    match = re.match(r"(.+),\s*([A-Z]{2}|China|Canada|United States|USA|UK|U\.K\.|Germany|France|India|Singapore)$", cleaned)
    if match:
        before = match.group(1).strip()
        region = match.group(2).strip()
        words = before.split()
        if len(words) >= 2:
            city_tokens = [words[-1]]
            city_prefixes = {"New", "Los", "San", "St.", "St", "Las", "Fort", "Kansas", "Salt", "West", "North", "South", "East"}
            if len(words) >= 3 and words[-2].strip(",") in city_prefixes:
                city_tokens.insert(0, words[-2])
            company_words = words[: -len(city_tokens)]
            if company_words:
                return " ".join(company_words).strip(" ,"), f"{' '.join(city_tokens).strip(' ,')}, {region}"
    return cleaned, ""


def _parse_role_line(line: str) -> tuple[str, str, str, str] | None:
    cleaned = line.strip(" ,")
    if not cleaned or len(cleaned.split()) > 18:
        return None
    dates = _extract_date_range(cleaned)
    inline_company = ""
    inline_location = ""
    if dates:
        role_part = _remove_text(cleaned, dates).strip(" -,")
        if _contains_role_title(role_part):
            return role_part, dates, "", ""
        return None
    if _looks_action_or_continuation_line(cleaned):
        return None
    if "," in cleaned:
        first, rest = [part.strip() for part in cleaned.split(",", 1)]
        if _contains_role_title(first):
            inline_company, inline_location = _split_name_location(rest)
            return first, "", inline_company, inline_location
    if _contains_role_title(cleaned) and not _looks_company_location_line(cleaned):
        return cleaned, "", "", ""
    return None


def _contains_role_title(line: str) -> bool:
    return bool(
        re.search(
            r"\b(?:analyst|engineer|intern|assistant|researcher|scientist|consultant|manager|developer|specialist|associate|director|principal|principle|pm)\b",
            line,
            flags=re.IGNORECASE,
        )
    )


def _looks_action_or_continuation_line(line: str) -> bool:
    words = line.split()
    if not words:
        return True
    first = words[0].strip(" ,.;:").lower()
    action_starts = {
        "lead",
        "led",
        "own",
        "owns",
        "built",
        "build",
        "created",
        "create",
        "automated",
        "automate",
        "managed",
        "manage",
        "prepared",
        "prepare",
        "translated",
        "translate",
        "converted",
        "convert",
        "evaluated",
        "evaluate",
        "preprocessed",
        "preprocess",
        "found",
        "set",
        "delivered",
        "deliver",
        "improved",
        "improve",
        "optimized",
        "optimize",
        "reduced",
        "reduce",
        "dashboards",
        "for",
        "in",
    }
    if first in action_starts:
        return True
    if line.endswith(".") and len(words) > 6:
        return True
    if words[0][:1].islower():
        return True
    return False


def _bad_role_value(value: str) -> bool:
    cleaned = " ".join(value.split()).strip()
    if not cleaned:
        return True
    if _looks_company_location_line(cleaned):
        return True
    lower = cleaned.lower()
    company_terms = ("solutions", "technology", "technologies", "energy", "llc", "inc", "corp", "company", "co.", "university")
    if not _contains_role_title(cleaned) and any(term in lower for term in company_terms):
        return True
    return False


def _repair_profile_candidate_content(category: str, title: str, value: str) -> str:
    if category != "work_experience" or not _looks_structured_profile_value(value):
        return value
    fields = _profile_field_map(value)
    role = fields.get("role", "").strip()
    company = fields.get("company/context", "").strip() or fields.get("company", "").strip()
    location = fields.get("location", "").strip()
    if role and _bad_role_value(role):
        inferred_company, inferred_location = _split_name_location(role)
        company = company or inferred_company
        location = location or inferred_location
        role = title if title and not _bad_role_value(title) else "Needs title confirmation"
    actions = fields.get("actions", "").strip()
    if company and actions and _same_profile_fragment(actions, company):
        actions = ""
    tools = ", ".join(_extract_known_tools(" ".join([fields.get("tools", ""), actions, role])))
    ordered = [
        ("Role", role or "Needs title confirmation"),
        ("Company/Context", company),
        ("Location", location if _usable_profile_detail(location) else ""),
        ("Dates", fields.get("dates", "").strip()),
        ("Actions", actions),
        ("Tools", tools),
        ("Impact", fields.get("impact", "").strip() or "Needs metric, scope, or business outcome confirmation."),
        ("Interview value", fields.get("interview value", "").strip()),
    ]
    return "\n".join(f"{key}: {val}" for key, val in ordered if val)


def _profile_field_map(value: str) -> dict[str, str]:
    fields: dict[str, str] = {}
    for line in value.splitlines():
        if ":" not in line:
            continue
        key, val = line.split(":", 1)
        key = key.strip().lower()
        if key and len(key) <= 32:
            fields[key] = val.strip()
    return fields


def _profile_candidate_quality_questions(category: str, value: str) -> list[str]:
    if category != "work_experience":
        return []
    fields = _profile_field_map(value)
    role = fields.get("role", "")
    questions: list[str] = []
    if "principle" in role.lower():
        questions.append("Confirm whether the title should be 'Principal PM Analyst' or exactly 'Principle PM Analyst'.")
    if not fields.get("company/context"):
        questions.append("Which company or project context should this role be attached to?")
    impact = fields.get("impact", "")
    if not impact or "needs metric" in impact.lower():
        questions.append("Which metric, audience, or business result best proves this experience?")
    return questions


def _same_profile_fragment(left: str, right: str) -> bool:
    left_key = re.sub(r"[^a-z0-9]+", " ", left.lower()).strip()
    right_key = re.sub(r"[^a-z0-9]+", " ", right.lower()).strip()
    return bool(left_key and right_key and (left_key == right_key or left_key in right_key or right_key in left_key))


def _remove_text(text: str, chunk: str) -> str:
    return text.replace(chunk, "") if chunk else text


def _compact_profile_sentence(text: str, *, limit: int) -> str:
    cleaned = " ".join(text.split()).strip()
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[:limit].rsplit(" ", 1)[0].rstrip(" ,;") + "..."


def _interview_value_for_work(role: str, body: str, tools: list[str]) -> str:
    lower = body.lower()
    values: list[str] = []
    if any(term in lower for term in ("stakeholder", "client", "leadership", "vp", "director")):
        values.append("stakeholder communication")
    if any(term in lower for term in ("dashboard", "report", "kpi", "power bi", "tableau")):
        values.append("BI reporting")
    if any(term in lower for term in ("forecast", "model", "machine learning", "random forest", "regression")):
        values.append("analytics modeling")
    if any(term in lower for term in ("automated", "power query", "python", "mysql", "sql")) or tools:
        values.append("automation and data workflow ownership")
    if not values:
        return ""
    return f"Use this {role} example to discuss {', '.join(_dedupe_candidates(values)[:3])}."


def _follow_up_questions_for_work_block(role: str, dates: str, body: str, impact: str) -> list[str]:
    questions: list[str] = []
    if role == "Needs title confirmation" or "principle" in role.lower():
        questions.append("Confirm the exact job title that should appear for this experience.")
    if not dates:
        questions.append("What date range should be attached to this role?")
    if not impact or "needs metric" in impact.lower():
        questions.append("Which metric, audience, or business result best proves this experience?")
    if not any(term in body.lower() for term in ("owned", "led", "built", "created", "managed", "automated", "delivered")):
        questions.append("What did you personally own versus support in this role?")
    return questions[:3]


def _profile_candidate_key(category: str, value: str) -> str:
    text = " ".join(value.lower().split())
    text = re.sub(
        r"\b(?:role|school|degree|skill cluster|tools|impact|dates|actions|details|company/context|location|interview value|evidence):",
        " ",
        text,
    )
    if category == "education":
        text = re.split(r"\b(?:dates|details|gpa)\b|[|\n]", text, maxsplit=1)[0]
    elif category == "skills":
        text = re.sub(r"\b(?:skills?|tools?|technical|cluster|evidence)\b", " ", text)
    else:
        text = re.split(r"\b(?:actions|tools|impact)\b|[|\n]", text, maxsplit=1)[0]
    return re.sub(r"[^a-z0-9+#. ]+", " ", text).strip()[:160]


def _candidate_token_overlap(left: str, right: str) -> float:
    left_tokens = set(re.findall(r"[a-z0-9+#.]{3,}", left.lower()))
    right_tokens = set(re.findall(r"[a-z0-9+#.]{3,}", right.lower()))
    if not left_tokens or not right_tokens:
        return 0.0
    stop = {"role", "school", "tools", "actions", "impact", "dates", "details", "skills", "with", "and", "the", "for"}
    left_tokens -= stop
    right_tokens -= stop
    return len(left_tokens & right_tokens) / max(1, min(len(left_tokens), len(right_tokens)))


def _extract_known_tools(text: str) -> list[str]:
    skills = extract_known_skills(text)
    if "MySQL" in skills and "SQL" not in skills:
        mysql_index = skills.index("MySQL")
        skills.insert(mysql_index, "SQL")
    preferred = [
        "SQL",
        "MySQL",
        "Excel",
        "VBA",
        "Power Query",
        "Power BI",
        "Tableau",
        "Python",
        "DAX",
        "FastAPI",
        "Svelte",
        "React",
        "Tauri",
        "AWS",
        "Azure",
        "Docker",
        "Kubernetes",
    ]
    order = {skill: index for index, skill in enumerate(preferred)}
    return sorted(skills, key=lambda skill: (order.get(skill, len(order)), skills.index(skill)))[:8]


def _extract_impact_phrase(text: str) -> str:
    sentences = re.split(r"(?<=[.!?])\s+|;\s*", text)
    for sentence in sentences:
        lower = sentence.lower()
        if any(term in lower for term in ("increased", "reduced", "improved", "saved", "grew", "optimized", "%", "users", "dashboard", "dashboards")):
            return _compact_profile_sentence(sentence, limit=260)
    return ""


def _extract_date_range(text: str) -> str:
    match = re.search(
        r"((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?\s+\d{4}|\d{4})\s*(?:-|–|to)\s*((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?\s+\d{4}|\d{4}|present|current)",
        text,
        flags=re.IGNORECASE,
    )
    return " - ".join(match.groups()) if match else ""


def _extract_company_hint(text: str) -> str:
    match = re.search(r"\b(?:at|@)\s+([A-Z][A-Za-z0-9&., ]{2,50})(?:,|\.|;|\s+-|\s+\|)", text)
    if match:
        return match.group(1).strip()
    return ""


def _string_list(value: object) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


def _group_work_experience(items: list[str]) -> list[str]:
    if not items:
        return []
    grouped: list[str] = []
    current: list[str] = []
    for item in items:
        lower = item.lower()
        looks_header = (
            any(token in lower for token in ("intern", "analyst", "engineer", "assistant", "researcher", "scientist", "consultant", "manager"))
            and len(item.split()) <= 16
        )
        if looks_header and current:
            grouped.append(" ".join(current))
            current = [item]
        else:
            current.append(item)
            if len(" ".join(current)) > 420:
                grouped.append(" ".join(current))
                current = []
    if current:
        grouped.append(" ".join(current))
    return grouped


def _candidate_title_from_text(text: str, fallback: str) -> str:
    cleaned = " ".join(text.split()).strip()
    if not cleaned:
        return fallback
    first = cleaned.split(". ", 1)[0].split(" - ", 1)[0].strip()
    return (first or fallback)[:80]


def _follow_up_questions_for_fact(text: str) -> list[str]:
    lower = text.lower()
    questions: list[str] = []
    if not any(char.isdigit() for char in text) and not any(term in lower for term in ("increased", "reduced", "improved", "saved", "grew", "optimized")):
        questions.append("What metric, scale, or outcome can make this experience more specific?")
    if not any(term in lower for term in ("led", "built", "designed", "owned", "created", "implemented", "managed", "analyzed")):
        questions.append("What did you personally own in this work?")
    return questions[:2]


def _merge_profile_candidate_updates(existing: list[str], additions: list[str]) -> list[str]:
    return _dedupe_candidates([*additions, *existing])[:24]


def _dedupe_candidates(items: list[str]) -> list[str]:
    seen: set[str] = set()
    output: list[str] = []
    for item in items:
        cleaned = " ".join(item.split()).strip()
        key = cleaned.lower()
        if not cleaned or key in seen:
            continue
        seen.add(key)
        output.append(cleaned)
    return output


def _section_count(text: str) -> int:
    markers = {
        "education",
        "skills",
        "experience",
        "work experience",
        "project",
        "projects",
        "publication",
        "publications",
        "teaching",
        "awards",
        "research",
    }
    return sum(1 for line in text.splitlines() if line.strip(" :\t-*•").lower() in markers)


def _summarize_profile_intake(text: str, source_type: str, *, document_type: str = "notes") -> str:
    cleaned = " ".join(text.split())
    if not cleaned:
        return "No readable profile content was found."
    if source_type == "link" and "ShadowTwin could not read this link directly." in cleaned:
        return (
            "The link was saved as source evidence, but the page blocked direct reading. "
            "Paste the exported profile text, upload a resume, or add project notes so ShadowTwin can extract confirmed facts."
        )
    label = {
        "link": "Read the link and indexed it as source evidence.",
        "file": f"Read the file, classified it as {document_type}, and indexed it as source evidence.",
        "text": f"Indexed the pasted source as {document_type} evidence.",
        "memory": "Reviewed this memory before saving anything to Profile.",
    }.get(source_type, "Reviewed this profile source.")
    preview = cleaned[:360].rstrip()
    if len(cleaned) > 360:
        preview += "..."
    return f"{label} Summary: {preview}"


def _name_for_unreadable_profile_link(url: str) -> str:
    digest = hashlib.sha1(url.encode("utf-8")).hexdigest()[:10]
    return f"unreadable-profile-link-{digest}.txt"


def _name_for_unreadable_document_link(url: str) -> str:
    digest = hashlib.sha1(url.encode("utf-8")).hexdigest()[:10]
    return f"unreadable-link-{digest}.txt"


def _unreadable_document_link_note(url: str, error: Exception) -> str:
    return "\n".join(
        [
            f"Source link: {url}",
            "ShadowTwin could not read this link directly.",
            f"Fetch error: {error}",
            "This source was saved as notes evidence only. Paste exported text or upload a local file if the page requires login, blocks automation, or renders content with JavaScript.",
        ]
    )


def _unreadable_profile_link_note(url: str, error: Exception) -> str:
    return "\n".join(
        [
            f"Profile link: {url}",
            "ShadowTwin could not read this link directly.",
            f"Fetch error: {error}",
            "This often happens when a site blocks automated local fetches, requires login, or returns an anti-bot status such as 999.",
            "Ask the user to paste exported profile text, upload a resume PDF, or add rough project notes before saving Profile facts.",
        ]
    )


def _name_for_unreadable_jd_link(url: str) -> str:
    digest = hashlib.sha1(url.encode("utf-8")).hexdigest()[:10]
    return f"unreadable-jd-link-{digest}.txt"


def _unreadable_jd_link_note(url: str, error: Exception) -> str:
    return "\n".join(
        [
            f"Target JD link: {url}",
            "ShadowTwin could not read this job posting directly.",
            f"Fetch error: {error}",
            "This often happens when a career site blocks automated local fetches, requires login, or returns an anti-bot status.",
            "Treat this as a needs_review JD shell. Ask the user to paste the full job description or provide a local file before generating role-specific strategy.",
        ]
    )


def _is_low_quality_jd_page(text: str) -> bool:
    cleaned = " ".join(text.split()).strip()
    lower = cleaned.lower()
    if len(cleaned.split()) < 70:
        return True
    block_markers = (
        "sign in",
        "join now",
        "forgot password",
        "enable javascript",
        "access denied",
        "captcha",
        "cloudflare",
        "blocked",
        "not found",
        "login",
        "unsupported browser",
        "invalid status code",
    )
    if any(marker in lower for marker in block_markers) and len(cleaned.split()) < 260:
        return True
    job_markers = (
        "responsibilities",
        "requirements",
        "qualifications",
        "what you will do",
        "about the role",
        "skills",
        "experience",
        "job description",
        "preferred",
    )
    marker_count = sum(1 for marker in job_markers if marker in lower)
    return marker_count < 2 and len(cleaned.split()) < 360


def _is_low_quality_profile_page(text: str) -> bool:
    cleaned = " ".join(text.split()).strip()
    lower = cleaned.lower()
    word_count = len(cleaned.split())
    if word_count < 50:
        return True
    block_markers = (
        "sign in",
        "join now",
        "forgot password",
        "enable javascript",
        "access denied",
        "captcha",
        "cloudflare",
        "blocked",
        "not found",
        "login",
        "unsupported browser",
        "invalid status code",
        "sign in to view",
    )
    if "sign in to view" in lower or ("forgot password" in lower and "join now" in lower):
        return True
    profile_markers = (
        "experience",
        "education",
        "skills",
        "projects",
        "publications",
        "research",
        "about",
    )
    marker_count = sum(1 for marker in profile_markers if marker in lower)
    if any(marker in lower for marker in block_markers) and (word_count < 700 or marker_count < 3):
        return True
    return marker_count < 2 and word_count < 260


def _persist_structured_outputs(document_id: str, profile, jd) -> None:
    settings = get_settings()
    if profile is not None:
        (settings.data_dir / "profiles" / f"{document_id}.profile.json").write_text(
            profile.model_dump_json(indent=2),
            encoding="utf-8",
        )
    if jd is not None:
        (settings.data_dir / "profiles" / f"{document_id}.jd.json").write_text(
            jd.model_dump_json(indent=2),
            encoding="utf-8",
        )


def _stream_line(kind: str, text: str) -> str:
    return json.dumps({"type": kind, "text": text}, ensure_ascii=False) + "\n"
