param(
  [int]$Port = 8910,
  [switch]$ReuseWorker,
  [switch]$UseConfiguredLlm,
  [string]$ResumeDocx = "",
  [string]$ResumePdf = ""
)

$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Net.Http

$repo = Split-Path -Parent $PSScriptRoot
$tmp = Join-Path $repo ".tmp"
New-Item -ItemType Directory -Force -Path $tmp | Out-Null

$stamp = [int][double]::Parse((Get-Date -UFormat %s))
$dataDir = Join-Path $tmp "api-smoke-data-$stamp"
$resultPath = Join-Path $tmp "api-smoke-result-$stamp.json"
$outLog = Join-Path $tmp "api-smoke-$stamp.out.log"
$errLog = Join-Path $tmp "api-smoke-$stamp.err.log"
$baseUrl = "http://127.0.0.1:$Port"
$workerProcess = $null
$exitCode = 0
$results = [ordered]@{}

function Add-Result {
  param([string]$Name, [bool]$Ok, [object]$Detail = $null)
  $script:results[$Name] = [ordered]@{
    ok = $Ok
    detail = $Detail
  }
}

function Invoke-SmokeJson {
  param(
    [string]$Method,
    [string]$Path,
    [object]$Body = $null
  )
  $uri = "$baseUrl$Path"
  if ($null -eq $Body) {
    return Invoke-RestMethod -Uri $uri -Method $Method
  }
  $json = $Body | ConvertTo-Json -Depth 12
  return Invoke-RestMethod -Uri $uri -Method $Method -ContentType "application/json; charset=utf-8" -Body $json
}

function Invoke-SmokeJsonLines {
  param(
    [string]$Method,
    [string]$Path,
    [object]$Body = $null
  )
  $uri = "$baseUrl$Path"
  $json = $Body | ConvertTo-Json -Depth 12
  $client = [System.Net.Http.HttpClient]::new()
  try {
    $content = [System.Net.Http.StringContent]::new($json, [System.Text.Encoding]::UTF8, "application/json")
    if ($Method.ToUpperInvariant() -ne "POST") {
      throw "Invoke-SmokeJsonLines currently supports POST only."
    }
    $response = $client.PostAsync($uri, $content).GetAwaiter().GetResult()
    $responseText = $response.Content.ReadAsStringAsync().GetAwaiter().GetResult()
    if (-not $response.IsSuccessStatusCode) {
      throw "Request to $uri failed with $([int]$response.StatusCode): $responseText"
    }
  } finally {
    $client.Dispose()
  }
  $lines = @()
  $reader = [System.IO.StringReader]::new($responseText)
  while ($true) {
    $line = $reader.ReadLine()
    if ($null -eq $line) {
      break
    }
    if ([string]::IsNullOrWhiteSpace($line)) {
      continue
    }
    try {
      $lines += ($line | ConvertFrom-Json -ErrorAction Stop)
    } catch {
      throw "Unable to parse NDJSON line from $uri. Line: $line"
    }
  }
  return $lines
}

function Contains-AnyText {
  param(
    [string]$Text,
    [string[]]$Needles
  )
  if ($null -eq $Text) {
    return $false
  }
  $lowerText = $Text.ToLowerInvariant()
  foreach ($needle in $Needles) {
    if ($lowerText.Contains($needle.ToLowerInvariant())) {
      return $true
    }
  }
  return $false
}

function Wait-Worker {
  $deadline = (Get-Date).AddSeconds(35)
  while ((Get-Date) -lt $deadline) {
    try {
      $health = Invoke-SmokeJson -Method Get -Path "/health"
      return $health
    } catch {
      Start-Sleep -Milliseconds 600
    }
  }
  throw "Worker did not become healthy at $baseUrl"
}

try {
  if (-not $ReuseWorker) {
    $existing = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($existing) {
      throw "Port $Port is already in use by PID $($existing.OwningProcess). Use -ReuseWorker or choose another -Port."
    }

    New-Item -ItemType Directory -Force -Path $dataDir | Out-Null
    $mockValue = if ($UseConfiguredLlm) { "" } else { "true" }
    $command = @"
Set-Location '$repo'
`$env:SHADOWTWIN_DATA_DIR = '$dataDir'
`$env:SHADOWTWIN_STORE_TRANSCRIPT = 'true'
if ('$mockValue') { `$env:SHADOWTWIN_MOCK_LLM = '$mockValue' }
uv --directory services/python-worker run uvicorn shadowtwin_worker.api:app --host 127.0.0.1 --port $Port
"@
    $workerProcess = Start-Process -FilePath "powershell.exe" -ArgumentList @("-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", $command) -WorkingDirectory $repo -RedirectStandardOutput $outLog -RedirectStandardError $errLog -WindowStyle Hidden -PassThru
  }

  $health = Wait-Worker
  Add-Result "health" $true @{ mock_llm = $health.mock_llm; data_dir = $health.data_dir }

  $profileText = "I built a Svelte and FastAPI interview copilot, connected document evidence to generated answers, and improved the practice workflow around JD-specific questions."
  $profileIntake = Invoke-SmokeJson -Method Post -Path "/profile/intake" -Body @{ content = $profileText; source_type = "auto" }
  Add-Result "profile_intake_text" ($profileIntake.review.score -ge 1) @{ source_type = $profileIntake.source_type; document_type = $profileIntake.document_type; candidates = $profileIntake.review.profile_updates.Count }

  foreach ($blockedProfileLink in @("https://www.linkedin.com/in/example-profile", "https://www.linkedin.com/login")) {
    $profileLink = Invoke-SmokeJson -Method Post -Path "/profile/intake" -Body @{ content = $blockedProfileLink; source_type = "auto" }
    $linkSummary = $profileLink.summary
    $blockedMarkers = @(
      "blocked direct reading",
      "could not read this link directly",
      "sign in",
      "forgot password",
      "enable javascript",
      "login to view",
      "sign in to view"
    )
    $isProfileBlock = (
      $profileLink.source_type -eq "link" -and
      $profileLink.document_type -eq "notes" -and
      $profileLink.document_id -and
      -not $profileLink.profile_candidates.Count -and
      (Contains-AnyText -Text $linkSummary -Needles $blockedMarkers)
    )
    Add-Result "profile_intake_link_$($blockedProfileLink.Replace('://','_').Replace('/','_'))" $isProfileBlock @{ summary = $linkSummary; document_type = $profileLink.document_type }
  }

  foreach ($filePath in @($ResumeDocx, $ResumePdf) | Where-Object { $_ }) {
    $name = Split-Path -Leaf $filePath
    if (Test-Path -LiteralPath $filePath) {
      $fileIntake = Invoke-SmokeJson -Method Post -Path "/profile/intake" -Body @{ content = $filePath; source_type = "auto" }
      Add-Result "profile_intake_file_$name" ($fileIntake.word_count -gt 20) @{ word_count = $fileIntake.word_count; document_type = $fileIntake.document_type; chunks = $fileIntake.chunks_indexed }
    } else {
      Add-Result "profile_intake_file_$name" $false "File not found"
    }
  }

  $profileUploadText = "Name: Smoke Candidate`nExperience`nBuilt a Svelte and FastAPI interview copilot for JD-profile evidence workflows and evidence-quality checks.`nSkills`nPython, FastAPI, Svelte, Retrieval, Tauri"
  $profileUploadBase64 = [Convert]::ToBase64String([System.Text.Encoding]::UTF8.GetBytes($profileUploadText))
  $profileUpload = Invoke-SmokeJson -Method Post -Path "/profile/intake/upload" -Body @{
    name = "smoke-profile.txt"
    content_base64 = $profileUploadBase64
  }
  Add-Result "profile_intake_upload" ($profileUpload.source_type -eq "file" -and $profileUpload.profile_candidates.Count -gt 0) @{ source_type = $profileUpload.source_type; candidates = $profileUpload.profile_candidates.Count; document_type = $profileUpload.document_type }

  $csvPath = Join-Path $tmp "shadowtwin-smoke-profile.csv"
  Set-Content -Encoding UTF8 -LiteralPath $csvPath -Value "section,value`nskills,Python and SQL`nproject,Built a retrieval workflow with measurable evidence quality checks"
  $csvIntake = Invoke-SmokeJson -Method Post -Path "/profile/intake" -Body @{ content = $csvPath; source_type = "auto" }
  Add-Result "profile_intake_file_csv" ($csvIntake.source_type -eq "file" -and $csvIntake.word_count -gt 5) @{ document_type = $csvIntake.document_type; words = $csvIntake.word_count }

  $htmlPath = Join-Path $tmp "shadowtwin-smoke-profile.html"
  Set-Content -Encoding UTF8 -LiteralPath $htmlPath -Value "<html><body><h1>Project Evidence</h1><p>Automated reporting workflow, improved stakeholder visibility, and documented tradeoffs.</p></body></html>"
  $htmlIntake = Invoke-SmokeJson -Method Post -Path "/profile/intake" -Body @{ content = $htmlPath; source_type = "auto" }
  Add-Result "profile_intake_file_html" ($htmlIntake.source_type -eq "file" -and $htmlIntake.word_count -gt 5) @{ document_type = $htmlIntake.document_type; words = $htmlIntake.word_count }

  $jd = Invoke-SmokeJson -Method Post -Path "/jds/text" -Body @{
    name = "smoke-jd.txt"
    text = "Company: NovaData`nML Platform Engineer`nResponsibilities`nBuild FastAPI services and retrieval workflows`nRequirements`nPython FastAPI Svelte SQL"
  }
  Add-Result "jd_text" ($jd.jd_id -and $jd.status -eq "ready") @{ jd_id = $jd.jd_id; company = $jd.jd.company; title = $jd.jd.job_title }

  $blockedJd = Invoke-SmokeJson -Method Post -Path "/jds/url" -Body @{ url = "https://www.linkedin.com/jobs/view/shadowtwin-smoke-999" }
  Add-Result "jd_url_blocked_needs_review" ($blockedJd.status -eq "needs_review") @{ jd_id = $blockedJd.jd_id; status = $blockedJd.status }

  $research = Invoke-SmokeJson -Method Post -Path "/jds/$($jd.jd_id)/research" -Body @{}
  Add-Result "jd_research" ($research.interview_focus.Count -gt 0) @{ focus_count = $research.interview_focus.Count; notes_count = $research.research_notes.Count }

  $interviewers = Invoke-SmokeJson -Method Post -Path "/jds/$($jd.jd_id)/interviewers" -Body @{ names = @("Sam Lee") }
  Add-Result "jd_interviewers" ($interviewers.interviewers.Count -ge 1) @{ count = $interviewers.interviewers.Count; first = $interviewers.interviewers[0].name }

  $plan = Invoke-SmokeJson -Method Post -Path "/practice/plan" -Body @{
    jd_id = $jd.jd_id
    focus_modes = @("mock_interview", "correction", "scoring")
    include_coding = $true
    difficulty = "medium"
    question_type = "all"
    sources = @("position", "profile", "technical")
    count = 7
  }
  Add-Result "practice_plan" ($plan.items.Count -gt 0) @{ count = $plan.items.Count; first = $plan.items[0].question }

  $savedQuestion = Invoke-SmokeJson -Method Post -Path "/practice/questions" -Body @{
    text = $plan.items[0].question
    jd_id = $jd.jd_id
    source = "smoke"
    type = $plan.items[0].category
    difficulty = "medium"
    goal = $plan.items[0].goal
  }
  Add-Result "practice_question_save" ([bool]$savedQuestion.question.id) @{ id = $savedQuestion.question.id; text = $savedQuestion.question.text }

  $updatedQuestion = Invoke-SmokeJson -Method Patch -Path "/practice/questions/$($savedQuestion.question.id)" -Body @{
    text = "$($savedQuestion.question.text) Mention edge cases and evidence."
    type = "coding"
    goal = "Check clarity, edge cases, and role fit."
  }
  Add-Result "practice_question_update" ($updatedQuestion.question.type -eq "coding") @{ id = $updatedQuestion.question.id; type = $updatedQuestion.question.type }

  $review = Invoke-SmokeJson -Method Post -Path "/interview/review-answer" -Body @{
    jd_id = $jd.jd_id
    question = "Tell me about a backend project."
    answer = "I built a FastAPI service with retrieval, connected it to a Svelte interface, added tests, and explained tradeoffs around evidence quality."
  }
  Add-Result "practice_review_answer" ($review.score -ge 1) @{ score = $review.score; strengths = $review.strengths.Count; gaps = $review.gaps.Count }

  $chat = Invoke-SmokeJson -Method Post -Path "/chat" -Body @{ message = "How should I answer why this ML platform role?"; jd_id = $jd.jd_id; save_session = $true }
  $forbiddenAnswerClaims = @(
    "30%",
    "vector search",
    "vector store",
    "real-time model inference",
    "real time model inference",
    "async endpoints",
    "latency low",
    "sql for logging",
    "previous company",
    "last two years",
    "feature store",
    "in production",
    "deployed fastapi"
  )
  $chatForbidden = Contains-AnyText -Text $chat.message -Needles $forbiddenAnswerClaims
  Add-Result "chat_with_jd" ($chat.message -and $chat.retrieved_context.Count -gt 0 -and -not $chatForbidden) @{ context_count = $chat.retrieved_context.Count; answer = $chat.message }

  $chatStream = Invoke-SmokeJsonLines -Method Post -Path "/chat/stream" -Body @{
    message = "Give me a short JD-fit answer in English."
    jd_id = $jd.jd_id
    save_session = $false
  }
  $chatStreamDone = $chatStream | Where-Object { $_.type -eq "done" } | Select-Object -First 1
  $chatStreamChunks = $chatStream | Where-Object { $_.type -eq "chunk" }
  $chatStreamForbidden = Contains-AnyText -Text $chatStreamDone.text -Needles $forbiddenAnswerClaims
  Add-Result "chat_stream_ndjson" (
    $chatStream.Count -gt 0 -and
    ($chatStream | Where-Object { $_.type -eq "start" }) -and
    $chatStreamChunks.Count -gt 0 -and
    $null -ne $chatStreamDone -and
    -not $chatStreamForbidden
  ) @{ chunks = $chatStreamChunks.Count; done = $chatStreamDone.text }

  $answerGenerate = Invoke-SmokeJson -Method Post -Path "/answers/generate" -Body @{
    question = "How should I answer why this role matters to my background?"
    jd_id = $jd.jd_id
  }
  $answerGenerateForbidden = Contains-AnyText -Text $answerGenerate.answer.short_answer -Needles $forbiddenAnswerClaims
  Add-Result "answers_generate" ($answerGenerate.answer.short_answer -and $answerGenerate.retrieved_context.Count -gt 0 -and -not $answerGenerateForbidden) @{ context_count = $answerGenerate.retrieved_context.Count; answer = $answerGenerate.answer.short_answer }

  $translate = Invoke-SmokeJson -Method Post -Path "/transcripts/translate" -Body @{
    text = "Please explain how you optimized retrieval and answer feedback workflows."
    target_language = "Chinese"
  }
  Add-Result "transcript_translate" ($translate.translated_text -and $translate.source_language -and $translate.target_language) @{ translated_text = $translate.translated_text; source_language = $translate.source_language; target_language = $translate.target_language }

  $event = Invoke-SmokeJson -Method Post -Path "/transcripts/events" -Body @{
    id = "smoke_sys_1"
    timestamp = 1
    source = "system_output"
    speaker = "interviewer"
    text = "Tell me about your strongest backend project."
    is_final = $true
    confidence = 0.91
  }
  Add-Result "transcript_event" ($event.id -eq "smoke_sys_1") @{ id = $event.id; source = $event.source }

  $summary = Invoke-SmokeJson -Method Get -Path "/sessions/default/summary"
  Add-Result "session_summary" ($summary.answer_count -ge 1 -and $summary.transcript_count -ge 1) @{ answers = $summary.answer_count; transcripts = $summary.transcript_count }

  $audio = Invoke-SmokeJson -Method Get -Path "/audio/status"
  Add-Result "audio_status" ($null -ne $audio.stack) @{ devices = $audio.devices.Count; active = $audio.capture.Count }

  $documents = Invoke-SmokeJson -Method Get -Path "/documents"
  Add-Result "documents" ($documents.Count -ge 1) @{ count = $documents.Count }

  $firstDocument = $documents | Select-Object -First 1
  if ($firstDocument) {
    $documentDetail = Invoke-SmokeJson -Method Get -Path "/documents/$($firstDocument.document_id)"
    Add-Result "document_detail" ([bool]$documentDetail.text) @{ id = $documentDetail.document_id; words = $documentDetail.word_count }
    $documentUpdate = Invoke-SmokeJson -Method Patch -Path "/documents/$($firstDocument.document_id)" -Body @{
      name = $documentDetail.name
      document_type = "notes"
      text = "$($documentDetail.text)`nSmoke edit confirmed."
    }
    Add-Result "document_update" ($documentUpdate.document_type -eq "notes" -and $documentUpdate.text -match "Smoke edit") @{ id = $documentUpdate.document_id; type = $documentUpdate.document_type }
  }

  $deleteQuestion = Invoke-SmokeJson -Method Delete -Path "/practice/questions/$($savedQuestion.question.id)"
  Add-Result "practice_question_delete" ($deleteQuestion.ok -eq $true) @{ id = $savedQuestion.question.id }

  $deleteTranscript = Invoke-SmokeJson -Method Delete -Path "/sessions/default/transcripts/smoke_sys_1"
  Add-Result "transcript_delete" ($deleteTranscript.ok -eq $true) @{ id = "smoke_sys_1" }

  $ok = -not ($results.GetEnumerator() | Where-Object { -not $_.Value.ok })
  $summaryObject = [ordered]@{
    ok = $ok
    base_url = $baseUrl
    data_dir = if ($ReuseWorker) { "existing worker" } else { $dataDir }
    results = $results
  }
  $summaryObject | ConvertTo-Json -Depth 16 | Set-Content -Encoding UTF8 -Path $resultPath
  $summaryObject | ConvertTo-Json -Depth 16
  if (-not $ok) {
    $script:exitCode = 1
  }
} finally {
  if ($workerProcess -and -not $workerProcess.HasExited) {
    Stop-Process -Id $workerProcess.Id -Force -ErrorAction SilentlyContinue
  }
  if (-not $ReuseWorker) {
    $listener = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($listener) {
      Stop-Process -Id $listener.OwningProcess -Force -ErrorAction SilentlyContinue
    }
  }
}

if ($exitCode -ne 0) {
  exit $exitCode
}
