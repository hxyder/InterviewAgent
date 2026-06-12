# ShadowTwin Interview Copilot

ShadowTwin is a Windows-first, local-first interview copilot. It combines a Tauri + Svelte desktop UI with a Python worker for document intake, JD analysis, practice planning, live answer assistance, ASR, and a phone companion.

> Disclaimer: This project is open-source software provided as-is. It does not guarantee interview outcomes, answer correctness, privacy against every screen-sharing tool, employment results, legal compliance, or suitability for any specific use. You are responsible for how you use it, what data you enter, and whether its use is allowed in your interview, workplace, school, platform, or jurisdiction.

![ShadowTwin console demo](docs/assets/readme/shadowtwin-console-demo.png)

![ShadowTwin Target JD demo](docs/assets/readme/shadowtwin-target-jd-demo.png)

![ShadowTwin Practice demo](docs/assets/readme/shadowtwin-practice-demo.png)

![ShadowTwin mobile companion demo](docs/assets/readme/shadowtwin-mobile-demo.png)

## 中文说明

### 它能做什么

ShadowTwin 的目标是把面试准备和面试辅助做成一个本地优先的工作台：

- Profile: 导入简历、项目、笔记、链接或文件，先提取候选事实，再由用户确认。
- Target JD: 粘贴岗位描述或链接，提取职责、技能、风险点和 JD/Profile 匹配。
- Practice: 按 JD 和 Profile 生成练习问题，记录回答，做复盘。
- Interview overlay: 面试时显示轻量浮窗，辅助生成答案或代码思路。
- Mobile companion: 手机连接电脑，查看实时答案/代码，并远程隐藏/显示电脑端浮窗。

### 环境要求

- Windows 10/11
- Node.js 22+
- pnpm 10+
- Python 3.12+
- uv
- Rust stable
- Visual Studio Build Tools 2022 with C++ build tools
- 可选: NVIDIA GPU + CUDA，用于更快的本地 Whisper/faster-whisper ASR
- 可选: DeepSeek API Key，用于真实 AI 回答；没有 key 时默认 mock mode

### 安装依赖

```powershell
git clone https://github.com/hxyder/InterviewAgent.git
cd InterviewAgent
.\scripts\dev-env.ps1
pnpm install
pnpm run sync:worker
```

如果要使用音频转写能力：

```powershell
pnpm run sync:worker-audio
```

### 配置 AI

复制 `.env.example` 为 `.env`，填入你的 key：

```powershell
Copy-Item .env.example .env
notepad .env
```

常用配置：

```env
DEEPSEEK_API_KEY=your_own_key
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL_CHAT=deepseek-chat
DEEPSEEK_MODEL_REASONER=deepseek-reasoner
SHADOWTWIN_MOCK_LLM=false
SHADOWTWIN_STORE_TRANSCRIPT=true
SHADOWTWIN_STORE_AUDIO=false
```

也可以在应用的 System 页面里配置 DeepSeek key。key 会保存在本机用户配置目录，不应该提交到 GitHub。

### 开发模式运行

一个命令启动 worker + 桌面端：

```powershell
pnpm run dev
```

或者分开启动：

```powershell
pnpm run dev:worker
pnpm run dev:desktop
```

默认 worker 端口是 `8765`，桌面前端开发端口是 `1420`。

### 手机怎么连接电脑

1. 电脑和手机连接同一个 Wi-Fi/局域网。
2. 在电脑端打开 ShadowTwin。
3. 点击浮窗或工具区里的 `Phone` 按钮复制手机链接。
4. 把链接发到手机，或在手机浏览器打开。链接类似：

```text
http://电脑局域网IP:8765/mobile#token=一次性配对token
```

5. 手机页面可以查看实时答案、代码块和同步状态，也可以点：
   - `Send`: 发送问题或补充 prompt 到电脑端。
   - `Screen`: 让电脑端分析当前屏幕/代码题上下文。
   - `Hide PC` / `Show PC`: 隐藏或显示电脑端浮窗。
   - `Protect`: 请求窗口捕获保护。
   - `Merged`: 同时看答案和代码。

安全边界：

- 手机不是完整客户端，只是 companion。AI、ASR、文档和数据仍在电脑 worker 上。
- 手机必须带 token 才能访问实时状态。
- 非本机局域网客户端只能访问 `/mobile*`，不能访问文档、设置等本机 API。
- 这不是绝对隐身工具。它不能保证绕过所有屏幕共享、录屏、远程会议或操作系统级监控。

### 什么情况下可能不能用

- 电脑和手机不在同一局域网，或 Wi-Fi 隔离阻止设备互访。
- Windows 防火墙拦截 `8765` 端口。
- 公司/学校网络禁止局域网访问。
- VPN、热点、访客网络导致手机访问不到电脑 IP。
- 浏览器不支持 EventSource 时，手机端会退回轮询，实时性会下降。
- 没有 DeepSeek key 且没有关闭 mock mode 时，回答是模拟/规则 fallback，不代表真实模型输出。
- ASR 依赖音频设备、驱动、权限和模型下载；首次运行可能较慢。
- 某些会议软件或安全软件可能仍能捕获窗口、音频或进程信息。

### 直接使用安装包

如果 GitHub Releases 提供了 Windows 安装包：

1. 下载最新 Release 里的 `.msi` 或 `.exe` installer。
2. 安装并启动 ShadowTwin。
3. 在 System 页面填入 DeepSeek key。
4. 如果要手机连接，允许 Windows 防火墙放行本地网络访问。

当前仓库不提交大体积 sidecar 二进制。自己构建安装包：

```powershell
pnpm install
pnpm run sync:worker-audio
pnpm run build:worker:cpu
pnpm run tauri:build
```

安装包输出通常在：

```text
apps/desktop/src-tauri/target/release/bundle/
```

如果你有合适的 NVIDIA/CUDA 环境，可以用完整 worker 打包：

```powershell
pnpm run build:worker
pnpm run tauri:build
```

### 初始版本可能存在的问题

- AI 回答可能不准确、过度概括、遗漏上下文或产生不支持的说法。
- JD 解析、公开网页抓取、LinkedIn/招聘网站读取可能失败或只得到登录页文本。
- Profile 事实需要用户确认；不要把未确认内容当作真实经历。
- 评分、匹配和建议是辅助信号，不是客观面试分数。
- 代码题答案需要人工检查复杂度、边界条件和平台签名。
- 手机同步依赖局域网稳定性，弱网下可能延迟或断开。
- 本地音频转写受设备、环境噪音、语言、模型和 GPU/CPU 性能影响。

### 怎么测试可靠性

建议每次正式使用前做 5 分钟自测：

```powershell
pnpm run check
pnpm run test:worker
```

手动检查：

1. System 页确认 worker healthy、mock mode 状态正确。
2. Profile 页导入一段 demo 简历，只确认你认可的事实。
3. Target JD 页粘贴 demo JD，检查职责、技能和匹配是否合理。
4. Practice 页生成 3-5 个问题，确认问题和 JD/Profile 有关联。
5. 手机打开 `Phone` 链接，确认答案/代码能同步，`Hide`/`Show` 能作用到电脑端。
6. 用不重要的 mock 面试问题测试 10-20 次，记录错误类型：事实错误、延迟、漏听、回答太泛、代码不完整。
7. 正式使用时保留人工判断，重要回答必须自己核对。

### 隐私建议

- 不要提交 `.env`、真实简历、真实 JD、录音、截图、数据库或 `data/` 内容。
- 默认不存 raw audio；如果你打开了 `SHADOWTWIN_STORE_AUDIO=true`，请自行管理风险。
- Transcript 默认会存本地；不想保存时设置 `SHADOWTWIN_STORE_TRANSCRIPT=false`。
- API key 只使用你自己的 key，不要把 key 分享给别人或写进 README/issue。

### 开源许可

MIT License。你可以使用、复制、修改和分发，但软件按原样提供，不承担任何保证或责任。详见 [LICENSE](LICENSE)。

## English Guide

### What it does

ShadowTwin is a local-first interview preparation and assistive desktop workspace:

- Profile: import resumes, projects, notes, links, or files; review extracted evidence before confirming it.
- Target JD: analyze job descriptions, responsibilities, skills, risks, and JD/Profile matches.
- Practice: generate role-specific questions, practice answers, and review feedback.
- Interview overlay: show a compact answer/code assist window during live sessions.
- Mobile companion: connect your phone to the computer to view synced answers/code and remotely hide/show the desktop overlay.

### Requirements

- Windows 10/11
- Node.js 22+
- pnpm 10+
- Python 3.12+
- uv
- Rust stable
- Visual Studio Build Tools 2022 with C++ tools
- Optional: NVIDIA GPU + CUDA for faster local ASR
- Optional: DeepSeek API key for real AI answers; without a key the app stays in mock mode

### Install

```powershell
git clone https://github.com/hxyder/InterviewAgent.git
cd InterviewAgent
.\scripts\dev-env.ps1
pnpm install
pnpm run sync:worker
```

For audio transcription:

```powershell
pnpm run sync:worker-audio
```

### Configure AI

Copy `.env.example` to `.env` and add your own key:

```powershell
Copy-Item .env.example .env
notepad .env
```

Common settings:

```env
DEEPSEEK_API_KEY=your_own_key
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL_CHAT=deepseek-chat
DEEPSEEK_MODEL_REASONER=deepseek-reasoner
SHADOWTWIN_MOCK_LLM=false
SHADOWTWIN_STORE_TRANSCRIPT=true
SHADOWTWIN_STORE_AUDIO=false
```

You can also configure the key from the System page. The key is stored locally and must not be committed.

### Run in development

Start worker and desktop together:

```powershell
pnpm run dev
```

Or run them separately:

```powershell
pnpm run dev:worker
pnpm run dev:desktop
```

The default worker is `http://127.0.0.1:8765`; the desktop dev server uses `http://127.0.0.1:1420`.

### Use the phone companion

1. Put your phone and computer on the same Wi-Fi/LAN.
2. Open ShadowTwin on the computer.
3. Click `Phone` in the overlay/tools area to copy the paired link.
4. Open the link on your phone. It looks like:

```text
http://computer-lan-ip:8765/mobile#token=pairing-token
```

5. On the phone you can view synced answers/code and use:
   - `Send`: send a question or prompt to the desktop.
   - `Screen`: ask the desktop to analyze the current screen/code context.
   - `Hide PC` / `Show PC`: hide or show the desktop overlay.
   - `Protect`: request capture exclusion for the overlay.
   - `Merged`: show answer and code together.

Boundaries:

- The phone is not a standalone app. AI, ASR, documents, and storage run on the computer.
- Remote phone access requires the token.
- LAN clients are restricted to `/mobile*` endpoints.
- This is not guaranteed stealth software. It cannot defeat all screen sharing, recording, operating-system monitoring, or workplace controls.

### When it may not work

- Phone and computer are not on the same network.
- Wi-Fi client isolation blocks device-to-device traffic.
- Windows Firewall blocks port `8765`.
- Corporate/school networks, VPNs, guest networks, or hotspots block LAN access.
- The browser lacks EventSource support; sync falls back to polling.
- No DeepSeek key is configured and mock mode is still enabled.
- ASR model download, audio permissions, drivers, noise, CPU/GPU performance, or language mix reduce transcription quality.
- Meeting/security software may still capture windows, audio, or process information.

### Use an installer

If a GitHub Release provides a Windows `.msi` or `.exe` installer:

1. Download the latest installer.
2. Install and launch ShadowTwin.
3. Add your DeepSeek key on the System page.
4. Allow Windows Firewall LAN access if you want phone pairing.

This repo does not commit large generated sidecar binaries. Build your own installer:

```powershell
pnpm install
pnpm run sync:worker-audio
pnpm run build:worker:cpu
pnpm run tauri:build
```

Installer outputs are usually under:

```text
apps/desktop/src-tauri/target/release/bundle/
```

For a GPU-enabled worker build:

```powershell
pnpm run build:worker
pnpm run tauri:build
```

### Known early-version risks

- AI answers can be wrong, incomplete, too generic, or unsupported by your evidence.
- JD parsing and public web extraction can fail, especially on login-gated sites.
- Profile facts should be user-confirmed before being treated as true.
- Scores and matches are assistive signals, not objective interview grades.
- Coding answers require human review for correctness, complexity, edge cases, and platform signatures.
- Phone sync depends on LAN stability.
- Local ASR quality depends on device setup, noise, language, and hardware.

### Reliability testing

Run automated checks:

```powershell
pnpm run check
pnpm run test:worker
```

Before any serious use:

1. Confirm worker health and mock mode on the System page.
2. Import a demo resume/profile note and confirm only accurate facts.
3. Paste a demo JD and review responsibilities, skills, and match rows.
4. Generate 3-5 practice questions and verify they are grounded in the JD/Profile.
5. Open the phone link and test sync plus Hide/Show.
6. Try 10-20 low-stakes questions and record failure patterns.
7. Keep human judgment in the loop; verify important answers yourself.

### Privacy guidance

- Do not commit `.env`, real resumes, real JDs, recordings, screenshots, databases, or `data/` content.
- Raw audio is off by default. If you enable `SHADOWTWIN_STORE_AUDIO=true`, you own that risk.
- Transcripts are stored locally by default; set `SHADOWTWIN_STORE_TRANSCRIPT=false` to disable.
- Use your own API key and never paste it into issues, screenshots, commits, or README files.

### License

MIT License. You may use, copy, modify, and distribute the software, but it is provided as-is with no warranty or liability. See [LICENSE](LICENSE).
