use std::{
    collections::{HashMap, VecDeque},
    sync::{
        atomic::{AtomicBool, Ordering},
        Mutex, OnceLock,
    },
};

static CODE_OVERLAY_OPENING: AtomicBool = AtomicBool::new(false);
static APP_QUITTING: AtomicBool = AtomicBool::new(false);
static PRIVACY_STATE: OnceLock<Mutex<PrivacyOverlayState>> = OnceLock::new();
static WORKER_SIDECAR: OnceLock<Mutex<Option<tauri_plugin_shell::process::CommandChild>>> =
    OnceLock::new();

const CAPTURE_EXCLUSION_TARGETS: &[&str] = &["main", "code-overlay", "privacy-test-overlay"];
const PRIVACY_STATUS_TARGETS: &[&str] = &[
    "main",
    "code-overlay",
    "privacy-test-overlay",
    "privacy-test-normal",
];

#[derive(Debug, Clone, Copy)]
struct PrivacyTargetState {
    capture_exclusion_requested: bool,
    click_through: bool,
}

impl PrivacyTargetState {
    fn for_label(label: &str) -> Self {
        Self {
            capture_exclusion_requested: is_capture_exclusion_target(label),
            click_through: false,
        }
    }
}

#[derive(Debug, Default)]
struct PrivacyOverlayState {
    targets: HashMap<String, PrivacyTargetState>,
    logs: VecDeque<String>,
}

fn privacy_state() -> &'static Mutex<PrivacyOverlayState> {
    PRIVACY_STATE.get_or_init(|| Mutex::new(PrivacyOverlayState::default()))
}

fn worker_sidecar() -> &'static Mutex<Option<tauri_plugin_shell::process::CommandChild>> {
    WORKER_SIDECAR.get_or_init(|| Mutex::new(None))
}

struct AtomicFlagGuard(&'static AtomicBool);

impl Drop for AtomicFlagGuard {
    fn drop(&mut self) {
        self.0.store(false, Ordering::SeqCst);
    }
}

#[derive(Debug, serde::Serialize)]
#[serde(rename_all = "camelCase")]
struct OverlayPrivacyStatus {
    target: String,
    visible: bool,
    capture_exclusion_requested: bool,
    capture_exclusion_applied: bool,
    affinity: Option<u32>,
    click_through: bool,
    hwnd: Option<String>,
    error: Option<String>,
}

#[derive(Debug, serde::Serialize)]
#[serde(rename_all = "camelCase")]
struct OverlayPrivacyReport {
    statuses: Vec<OverlayPrivacyStatus>,
    logs: Vec<String>,
}

fn is_capture_exclusion_target(label: &str) -> bool {
    CAPTURE_EXCLUSION_TARGETS.contains(&label)
}

fn is_known_privacy_target(label: &str) -> bool {
    PRIVACY_STATUS_TARGETS.contains(&label)
}

fn privacy_target_state(label: &str) -> PrivacyTargetState {
    privacy_state()
        .lock()
        .ok()
        .and_then(|state| state.targets.get(label).copied())
        .unwrap_or_else(|| PrivacyTargetState::for_label(label))
}

fn update_privacy_target_state(
    label: &str,
    update: impl FnOnce(&mut PrivacyTargetState),
) -> PrivacyTargetState {
    let mut next = PrivacyTargetState::for_label(label);
    if let Ok(mut state) = privacy_state().lock() {
        let entry = state
            .targets
            .entry(label.to_string())
            .or_insert_with(|| PrivacyTargetState::for_label(label));
        update(entry);
        next = *entry;
    }
    next
}

fn push_privacy_log(message: impl Into<String>) {
    let message = message.into();
    eprintln!("[privacy-overlay] {message}");
    if let Ok(mut state) = privacy_state().lock() {
        let timestamp = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .map(|duration| duration.as_secs())
            .unwrap_or_default();
        state.logs.push_back(format!("{timestamp}: {message}"));
        while state.logs.len() > 80 {
            state.logs.pop_front();
        }
    }
}

fn privacy_logs() -> Vec<String> {
    privacy_state()
        .lock()
        .map(|state| state.logs.iter().cloned().collect())
        .unwrap_or_default()
}

fn exclusion_affinity_value() -> u32 {
    0x00000011
}

fn no_affinity_value() -> u32 {
    0x00000000
}

#[cfg(windows)]
fn native_hwnd_string(window: &tauri::WebviewWindow) -> Result<String, String> {
    let hwnd = window.hwnd().map_err(|error| error.to_string())?;
    Ok(format!("0x{:x}", hwnd.0 as usize))
}

#[cfg(not(windows))]
fn native_hwnd_string(_window: &tauri::WebviewWindow) -> Result<String, String> {
    Ok("unsupported".to_string())
}

#[cfg(windows)]
fn query_display_affinity(window: &tauri::WebviewWindow) -> Result<u32, String> {
    use windows::Win32::UI::WindowsAndMessaging::GetWindowDisplayAffinity;

    let hwnd = window.hwnd().map_err(|error| error.to_string())?;
    let mut affinity = no_affinity_value();
    unsafe {
        GetWindowDisplayAffinity(hwnd, &mut affinity)
            .map_err(|error| format!("GetWindowDisplayAffinity failed: {error}"))?;
    }
    Ok(affinity)
}

#[cfg(not(windows))]
fn query_display_affinity(_window: &tauri::WebviewWindow) -> Result<u32, String> {
    Err("Capture exclusion is only supported on Windows.".to_string())
}

#[cfg(windows)]
fn apply_display_affinity(window: &tauri::WebviewWindow, enabled: bool) -> Result<u32, String> {
    use windows::Win32::UI::WindowsAndMessaging::{
        SetWindowDisplayAffinity, WDA_EXCLUDEFROMCAPTURE, WDA_NONE,
    };

    let hwnd = window.hwnd().map_err(|error| error.to_string())?;
    let affinity = if enabled {
        WDA_EXCLUDEFROMCAPTURE
    } else {
        WDA_NONE
    };
    unsafe {
        SetWindowDisplayAffinity(hwnd, affinity)
            .map_err(|error| format!("SetWindowDisplayAffinity failed: {error}"))?;
    }
    query_display_affinity(window)
}

#[cfg(not(windows))]
fn apply_display_affinity(_window: &tauri::WebviewWindow, _enabled: bool) -> Result<u32, String> {
    Err("Capture exclusion is only supported on Windows.".to_string())
}

fn overlay_privacy_status(
    app: &tauri::AppHandle,
    target: &str,
    error: Option<String>,
) -> OverlayPrivacyStatus {
    use tauri::Manager;

    let target_state = privacy_target_state(target);
    let mut visible = false;
    let mut hwnd = None;
    let mut affinity = None;
    let mut status_error = error;

    if let Some(window) = app.get_webview_window(target) {
        visible = window.is_visible().unwrap_or(false);
        match native_hwnd_string(&window) {
            Ok(value) => hwnd = Some(value),
            Err(error) => {
                if status_error.is_none() {
                    status_error = Some(error);
                }
            }
        }
        match query_display_affinity(&window) {
            Ok(value) => affinity = Some(value),
            Err(error) => {
                if status_error.is_none() && target_state.capture_exclusion_requested {
                    status_error = Some(error);
                }
            }
        }
    }

    OverlayPrivacyStatus {
        target: target.to_string(),
        visible,
        capture_exclusion_requested: target_state.capture_exclusion_requested,
        capture_exclusion_applied: affinity == Some(exclusion_affinity_value()),
        affinity,
        click_through: target_state.click_through,
        hwnd,
        error: status_error,
    }
}

fn overlay_privacy_report(app: &tauri::AppHandle) -> OverlayPrivacyReport {
    OverlayPrivacyReport {
        statuses: PRIVACY_STATUS_TARGETS
            .iter()
            .map(|target| overlay_privacy_status(app, target, None))
            .collect(),
        logs: privacy_logs(),
    }
}

fn set_capture_exclusion_inner(
    app: &tauri::AppHandle,
    target: &str,
    enabled: bool,
) -> Result<OverlayPrivacyStatus, String> {
    use tauri::Manager;

    if !is_capture_exclusion_target(target) {
        return Err(format!("{target} does not support capture exclusion."));
    }

    update_privacy_target_state(target, |state| {
        state.capture_exclusion_requested = enabled;
    });

    let error = if let Some(window) = app.get_webview_window(target) {
        match apply_display_affinity(&window, enabled) {
            Ok(affinity) => {
                push_privacy_log(format!(
                    "{target}: capture exclusion {} (affinity=0x{affinity:x})",
                    if enabled { "enabled" } else { "disabled" }
                ));
                None
            }
            Err(error) => {
                push_privacy_log(format!(
                    "{target}: capture exclusion {} failed: {error}",
                    if enabled { "enable" } else { "disable" }
                ));
                Some(error)
            }
        }
    } else {
        let error = format!("{target} window is not open.");
        push_privacy_log(error.clone());
        Some(error)
    };

    Ok(overlay_privacy_status(app, target, error))
}

fn apply_requested_capture_exclusion(app: &tauri::AppHandle, target: &str) {
    let state = privacy_target_state(target);
    if is_capture_exclusion_target(target) && state.capture_exclusion_requested {
        let _ = set_capture_exclusion_inner(app, target, true);
    }
}

fn set_overlay_visible_inner(
    app: &tauri::AppHandle,
    target: &str,
    visible: bool,
) -> Result<OverlayPrivacyStatus, String> {
    use tauri::Manager;

    if !is_known_privacy_target(target) {
        return Err(format!("{target} is not a privacy overlay target."));
    }

    if app.get_webview_window(target).is_none() && visible {
        if target == "privacy-test-normal" {
            return open_privacy_test_window_inner(app, "normal");
        }
        if target == "privacy-test-overlay" {
            return open_privacy_test_window_inner(app, "protected");
        }
    }

    let error = if let Some(window) = app.get_webview_window(target) {
        let result = if visible {
            let show_result = window.show().map_err(|error| error.to_string());
            if show_result.is_ok() {
                let _ = window.unminimize();
                let _ = window.set_focus();
                apply_requested_capture_exclusion(app, target);
            }
            show_result
        } else {
            window.hide().map_err(|error| error.to_string())
        };

        match result {
            Ok(()) => {
                push_privacy_log(format!(
                    "{target}: {}",
                    if visible { "shown" } else { "hidden" }
                ));
                None
            }
            Err(error) => {
                push_privacy_log(format!(
                    "{target}: {} failed: {error}",
                    if visible { "show" } else { "hide" }
                ));
                Some(error)
            }
        }
    } else {
        let error = format!("{target} window is not open.");
        push_privacy_log(error.clone());
        Some(error)
    };

    Ok(overlay_privacy_status(app, target, error))
}

fn set_overlay_click_through_inner(
    app: &tauri::AppHandle,
    target: &str,
    enabled: bool,
) -> Result<OverlayPrivacyStatus, String> {
    use tauri::Manager;

    if !is_capture_exclusion_target(target) {
        return Err(format!("{target} does not support click-through."));
    }

    let error = if let Some(window) = app.get_webview_window(target) {
        match window.set_ignore_cursor_events(enabled) {
            Ok(()) => {
                update_privacy_target_state(target, |state| {
                    state.click_through = enabled;
                });
                push_privacy_log(format!(
                    "{target}: click-through {}",
                    if enabled { "enabled" } else { "disabled" }
                ));
                None
            }
            Err(error) => {
                let error = error.to_string();
                push_privacy_log(format!(
                    "{target}: click-through {} failed: {error}",
                    if enabled { "enable" } else { "disable" }
                ));
                Some(error)
            }
        }
    } else {
        let error = format!("{target} window is not open.");
        push_privacy_log(error.clone());
        Some(error)
    };

    Ok(overlay_privacy_status(app, target, error))
}

fn open_privacy_test_window_inner(
    app: &tauri::AppHandle,
    kind: &str,
) -> Result<OverlayPrivacyStatus, String> {
    use tauri::{Manager, WebviewUrl, WebviewWindowBuilder};

    let (target, title, protected) = match kind {
        "normal" => ("privacy-test-normal", "ShadowTwin Privacy Test", false),
        "protected" => ("privacy-test-overlay", "ShadowTwin Protected Overlay", true),
        _ => return Err("Privacy test window kind must be normal or protected.".to_string()),
    };

    if let Some(window) = app.get_webview_window(target) {
        window.show().map_err(|error| error.to_string())?;
        let _ = window.unminimize();
        window.set_focus().map_err(|error| error.to_string())?;
        if protected {
            apply_requested_capture_exclusion(app, target);
        }
        return Ok(overlay_privacy_status(app, target, None));
    }

    let url = format!("?view=privacy-test&kind={kind}");
    let window = if protected {
        update_privacy_target_state(target, |state| {
            state.capture_exclusion_requested = true;
        });
        WebviewWindowBuilder::new(app, target, WebviewUrl::App(url.into()))
            .title(title)
            .inner_size(460.0, 300.0)
            .resizable(false)
            .decorations(false)
            .always_on_top(true)
            .transparent(true)
            .shadow(false)
            .skip_taskbar(true)
            .center()
            .build()
            .map_err(|error| error.to_string())?
    } else {
        update_privacy_target_state(target, |state| {
            state.capture_exclusion_requested = false;
            state.click_through = false;
        });
        WebviewWindowBuilder::new(app, target, WebviewUrl::App(url.into()))
            .title(title)
            .inner_size(560.0, 380.0)
            .min_inner_size(460.0, 320.0)
            .resizable(true)
            .decorations(true)
            .always_on_top(false)
            .skip_taskbar(false)
            .center()
            .build()
            .map_err(|error| error.to_string())?
    };

    window.set_focus().map_err(|error| error.to_string())?;
    let error = if protected {
        match set_capture_exclusion_inner(app, target, true) {
            Ok(status) => status.error,
            Err(error) => Some(error),
        }
    } else {
        push_privacy_log(format!("{target}: normal comparison window opened"));
        None
    };

    Ok(overlay_privacy_status(app, target, error))
}

fn setup_privacy_tray(app: &mut tauri::App) -> tauri::Result<()> {
    use tauri::{
        menu::{Menu, MenuItem, PredefinedMenuItem},
        tray::TrayIconBuilder,
    };

    let show_overlay = MenuItem::with_id(
        app,
        "privacy_show_overlay",
        "Show Overlay",
        true,
        None::<&str>,
    )?;
    let hide_overlay = MenuItem::with_id(
        app,
        "privacy_hide_overlay",
        "Hide Overlay",
        true,
        None::<&str>,
    )?;
    let enable_exclusion = MenuItem::with_id(
        app,
        "privacy_enable_exclusion",
        "Enable Capture Exclusion",
        true,
        None::<&str>,
    )?;
    let disable_exclusion = MenuItem::with_id(
        app,
        "privacy_disable_exclusion",
        "Disable Capture Exclusion",
        true,
        None::<&str>,
    )?;
    let toggle_click = MenuItem::with_id(
        app,
        "privacy_toggle_click_through",
        "Toggle Click-Through",
        true,
        None::<&str>,
    )?;
    let quit = MenuItem::with_id(app, "privacy_quit", "Quit", true, None::<&str>)?;
    let separator_a = PredefinedMenuItem::separator(app)?;
    let separator_b = PredefinedMenuItem::separator(app)?;
    let menu = Menu::with_items(
        app,
        &[
            &show_overlay,
            &hide_overlay,
            &separator_a,
            &enable_exclusion,
            &disable_exclusion,
            &toggle_click,
            &separator_b,
            &quit,
        ],
    )?;

    let mut tray = TrayIconBuilder::with_id("shadowtwin-privacy")
        .tooltip("ShadowTwin Privacy Overlay")
        .menu(&menu)
        .show_menu_on_left_click(true)
        .on_menu_event(|app, event| handle_privacy_tray_menu(app, event.id().as_ref()));
    if let Some(icon) = app.default_window_icon() {
        tray = tray.icon(icon.clone());
    }
    tray.build(app)?;
    Ok(())
}

fn handle_privacy_tray_menu(app: &tauri::AppHandle, id: &str) {
    let result = match id {
        "privacy_show_overlay" => set_overlay_visible_inner(app, "main", true).map(|_| ()),
        "privacy_hide_overlay" => set_overlay_visible_inner(app, "main", false).map(|_| ()),
        "privacy_enable_exclusion" => {
            let mut last = Ok(());
            for target in CAPTURE_EXCLUSION_TARGETS {
                if let Err(error) = set_capture_exclusion_inner(app, target, true) {
                    last = Err(error);
                }
            }
            last
        }
        "privacy_disable_exclusion" => {
            let mut last = Ok(());
            for target in CAPTURE_EXCLUSION_TARGETS {
                if let Err(error) = set_capture_exclusion_inner(app, target, false) {
                    last = Err(error);
                }
            }
            last
        }
        "privacy_toggle_click_through" => {
            let enabled = !privacy_target_state("main").click_through;
            set_overlay_click_through_inner(app, "main", enabled).map(|_| ())
        }
        "privacy_quit" => {
            APP_QUITTING.store(true, Ordering::SeqCst);
            push_privacy_log("quit requested from tray");
            stop_worker_sidecar();
            app.exit(0);
            Ok(())
        }
        _ => Ok(()),
    };

    if let Err(error) = result {
        push_privacy_log(format!("tray action {id} failed: {error}"));
    }
}

fn start_worker_sidecar(app: &tauri::App) {
    use tauri_plugin_shell::ShellExt;

    if worker_sidecar()
        .lock()
        .map(|child| child.is_some())
        .unwrap_or(false)
    {
        return;
    }

    let command = match app
        .shell()
        .sidecar("shadowtwin-worker")
        .map(|command| command.args(["--host", "0.0.0.0", "--port", "8765"]))
    {
        Ok(command) => command,
        Err(error) => {
            push_privacy_log(format!("worker sidecar unavailable: {error}"));
            return;
        }
    };

    let (mut rx, child) = match command.spawn() {
        Ok(result) => result,
        Err(error) => {
            push_privacy_log(format!("worker sidecar failed to start: {error}"));
            return;
        }
    };

    if let Ok(mut slot) = worker_sidecar().lock() {
        *slot = Some(child);
    }
    push_privacy_log("worker sidecar started on 0.0.0.0:8765");

    tauri::async_runtime::spawn(async move {
        while let Some(event) = rx.recv().await {
            let message = format!("{event:?}");
            if message.contains("Stdout") || message.contains("Stderr") {
                push_privacy_log(format!("worker sidecar: {}", message.chars().take(180).collect::<String>()));
            }
            if message.contains("Terminated") {
                if let Ok(mut slot) = worker_sidecar().lock() {
                    *slot = None;
                }
                push_privacy_log(format!("worker sidecar stopped: {message}"));
                break;
            }
        }
    });
}

fn stop_worker_sidecar() {
    if let Ok(mut slot) = worker_sidecar().lock() {
        if let Some(child) = slot.take() {
            let _ = child.kill();
        }
    }
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_opener::init())
        .plugin(tauri_plugin_shell::init())
        .setup(|app| {
            use tauri::{Manager, WindowEvent};

            setup_privacy_tray(app)?;
            start_worker_sidecar(app);

            if let Some(main) = app.get_webview_window("main") {
                let handle = app.handle().clone();
                let main_for_event = main.clone();
                let _ = main.set_skip_taskbar(true);
                let _ = set_capture_exclusion_inner(&handle, "main", true);
                main.on_window_event(move |event| match event {
                    WindowEvent::CloseRequested { api, .. } => {
                        if !APP_QUITTING.load(Ordering::SeqCst) {
                            api.prevent_close();
                            let _ = main_for_event.hide();
                            push_privacy_log("main: close request hidden to tray");
                        }
                    }
                    WindowEvent::Moved(_) | WindowEvent::Resized(_) => {
                        sync_code_overlay_position(&handle);
                    }
                    _ => {}
                });
            }
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            open_console_window,
            open_code_overlay_window,
            capture_screen_text,
            set_local_privacy_mode,
            open_privacy_test_window,
            set_capture_exclusion,
            set_overlay_visible,
            set_overlay_click_through,
            get_overlay_privacy_status
        ])
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}

#[derive(Debug, serde::Deserialize)]
struct ScreenshotScriptOutput {
    ok: bool,
    path: Option<String>,
    width: Option<u32>,
    height: Option<u32>,
    error: Option<String>,
}

#[derive(Debug, serde::Deserialize)]
struct OcrScriptOutput {
    ok: bool,
    text: Option<String>,
    #[serde(rename = "lineCount")]
    line_count: Option<u32>,
    engine: Option<String>,
    error: Option<String>,
}

#[derive(Debug, serde::Serialize)]
struct ScreenTextCapture {
    text: String,
    engine: String,
    line_count: u32,
    image_path: String,
    width: u32,
    height: u32,
    error: Option<String>,
}

#[tauri::command]
async fn capture_screen_text(app: tauri::AppHandle) -> Result<ScreenTextCapture, String> {
    tauri::async_runtime::spawn_blocking(move || capture_screen_text_sync(app))
        .await
        .map_err(|error| error.to_string())?
}

#[tauri::command]
async fn open_privacy_test_window(
    app: tauri::AppHandle,
    kind: String,
) -> Result<OverlayPrivacyStatus, String> {
    open_privacy_test_window_inner(&app, kind.as_str())
}

#[tauri::command]
async fn set_capture_exclusion(
    app: tauri::AppHandle,
    target: String,
    enabled: bool,
) -> Result<OverlayPrivacyStatus, String> {
    set_capture_exclusion_inner(&app, target.as_str(), enabled)
}

#[tauri::command]
async fn set_overlay_visible(
    app: tauri::AppHandle,
    target: String,
    visible: bool,
) -> Result<OverlayPrivacyStatus, String> {
    set_overlay_visible_inner(&app, target.as_str(), visible)
}

#[tauri::command]
async fn set_overlay_click_through(
    app: tauri::AppHandle,
    target: String,
    enabled: bool,
) -> Result<OverlayPrivacyStatus, String> {
    set_overlay_click_through_inner(&app, target.as_str(), enabled)
}

#[tauri::command]
async fn get_overlay_privacy_status(app: tauri::AppHandle) -> Result<OverlayPrivacyReport, String> {
    Ok(overlay_privacy_report(&app))
}

fn capture_screen_text_sync(app: tauri::AppHandle) -> Result<ScreenTextCapture, String> {
    use std::thread;
    use std::time::Duration;
    use tauri::Manager;

    let windows_to_restore = ["main", "code-overlay"]
        .iter()
        .filter_map(|label| app.get_webview_window(label))
        .collect::<Vec<_>>();

    for window in &windows_to_restore {
        let _ = window.hide();
    }
    thread::sleep(Duration::from_millis(140));

    let result = capture_screen_text_from_scripts(&app);

    for window in &windows_to_restore {
        let _ = window.show();
    }
    sync_code_overlay_position(&app);
    if let Some(main) = app.get_webview_window("main") {
        let _ = main.set_focus();
    }

    result
}

fn capture_screen_text_from_scripts(app: &tauri::AppHandle) -> Result<ScreenTextCapture, String> {
    use std::fs;
    use std::path::{Path, PathBuf};
    use std::process::{Command, Output};
    use std::time::{SystemTime, UNIX_EPOCH};

    fn find_script_root(app: &tauri::AppHandle) -> Result<PathBuf, String> {
        use tauri::Manager;

        let mut starts = Vec::new();
        if let Ok(root) = std::env::var("SHADOWTWIN_ROOT") {
            starts.push(PathBuf::from(root));
        }
        if let Ok(cwd) = std::env::current_dir() {
            starts.push(cwd);
        }
        if let Ok(exe) = std::env::current_exe() {
            if let Some(parent) = exe.parent() {
                starts.push(parent.to_path_buf());
            }
        }
        if let Ok(resource_dir) = app.path().resource_dir() {
            starts.push(resource_dir);
        }

        for start in starts {
            for candidate in start.ancestors() {
                if candidate
                    .join("scripts")
                    .join("capture-screenshot.ps1")
                    .exists()
                    && candidate.join("scripts").join("ocr-image.ps1").exists()
                {
                    return Ok(candidate.to_path_buf());
                }
            }
        }
        Err("ShadowTwin scripts folder was not found.".to_string())
    }

    fn run_powershell_script(script: &Path, args: &[(&str, &Path)]) -> Result<String, String> {
        let mut command = Command::new("powershell.exe");
        command
            .arg("-NoProfile")
            .arg("-ExecutionPolicy")
            .arg("Bypass")
            .arg("-File")
            .arg(script);
        for (name, value) in args {
            command.arg(name).arg(value);
        }

        #[cfg(target_os = "windows")]
        {
            use std::os::windows::process::CommandExt;
            command.creation_flags(0x08000000);
        }

        let output: Output = command.output().map_err(|error| error.to_string())?;
        if !output.status.success() {
            let stderr = String::from_utf8_lossy(&output.stderr).trim().to_string();
            return Err(if stderr.is_empty() {
                format!("{} exited with {}", script.display(), output.status)
            } else {
                stderr
            });
        }
        Ok(String::from_utf8_lossy(&output.stdout)
            .trim_start_matches('\u{feff}')
            .trim()
            .to_string())
    }

    let script_root = find_script_root(app)?;
    let capture_script = script_root.join("scripts").join("capture-screenshot.ps1");
    let ocr_script = script_root.join("scripts").join("ocr-image.ps1");

    let mut capture_dir = std::env::temp_dir();
    capture_dir.push("shadowtwin-screen-ocr");
    fs::create_dir_all(&capture_dir).map_err(|error| error.to_string())?;
    let timestamp = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map_err(|error| error.to_string())?
        .as_millis();
    let image_path = capture_dir.join(format!("screen-{timestamp}.png"));

    let capture_json =
        run_powershell_script(&capture_script, &[("-OutputPath", image_path.as_path())])?;
    let capture: ScreenshotScriptOutput = serde_json::from_str(&capture_json)
        .map_err(|error| format!("Could not parse screenshot result: {error}"))?;
    if !capture.ok {
        return Err(capture
            .error
            .unwrap_or_else(|| "Screenshot capture failed.".to_string()));
    }

    let resolved_image = capture
        .path
        .as_deref()
        .map(PathBuf::from)
        .unwrap_or_else(|| image_path.clone());
    let ocr_json = run_powershell_script(&ocr_script, &[("-ImagePath", resolved_image.as_path())])?;
    let ocr: OcrScriptOutput = serde_json::from_str(&ocr_json)
        .map_err(|error| format!("Could not parse OCR result: {error}"))?;
    if !ocr.ok {
        return Err(ocr.error.unwrap_or_else(|| "OCR failed.".to_string()));
    }

    Ok(ScreenTextCapture {
        text: ocr.text.unwrap_or_default().trim().to_string(),
        engine: ocr.engine.unwrap_or_else(|| "none".to_string()),
        line_count: ocr.line_count.unwrap_or(0),
        image_path: resolved_image.display().to_string(),
        width: capture.width.unwrap_or(0),
        height: capture.height.unwrap_or(0),
        error: ocr.error,
    })
}

fn sync_code_overlay_position(app: &tauri::AppHandle) {
    use tauri::Manager;

    let Some(window) = app.get_webview_window("code-overlay") else {
        return;
    };
    let code_width = window
        .outer_size()
        .ok()
        .map(|size| size.width)
        .unwrap_or(540);
    if let Some(position) = code_overlay_target_position(app, code_width) {
        let _ = window.set_position(position);
    }
}

fn code_overlay_target_position(
    app: &tauri::AppHandle,
    code_width: u32,
) -> Option<tauri::PhysicalPosition<i32>> {
    use tauri::{Manager, PhysicalPosition};

    let main = app.get_webview_window("main")?;
    let main_position = main.outer_position().ok()?;
    let main_size = main.outer_size().ok()?;
    let mut x = main_position.x + main_size.width as i32 + 10;
    let y = main_position.y;

    if let Ok(Some(monitor)) = main.current_monitor() {
        let monitor_position = monitor.position();
        let monitor_size = monitor.size();
        let monitor_left = monitor_position.x;
        let monitor_right = monitor_position.x + monitor_size.width as i32;
        if x + code_width as i32 > monitor_right - 8 {
            let left_x = main_position.x - code_width as i32 - 10;
            x = if left_x >= monitor_left + 8 {
                left_x
            } else {
                (monitor_right - code_width as i32 - 8).max(monitor_left + 8)
            };
        }
    }

    Some(PhysicalPosition::new(x, y))
}

#[tauri::command]
async fn open_code_overlay_window(app: tauri::AppHandle) -> Result<(), String> {
    use tauri::{Manager, WebviewUrl, WebviewWindowBuilder};

    if let Some(window) = app.get_webview_window("code-overlay") {
        sync_code_overlay_position(&app);
        window.show().map_err(|error| error.to_string())?;
        apply_requested_capture_exclusion(&app, "code-overlay");
        window.set_focus().map_err(|error| error.to_string())?;
        return Ok(());
    }

    if CODE_OVERLAY_OPENING
        .compare_exchange(false, true, Ordering::SeqCst, Ordering::SeqCst)
        .is_err()
    {
        for _ in 0..8 {
            std::thread::sleep(std::time::Duration::from_millis(50));
            if let Some(window) = app.get_webview_window("code-overlay") {
                sync_code_overlay_position(&app);
                window.show().map_err(|error| error.to_string())?;
                apply_requested_capture_exclusion(&app, "code-overlay");
                window.set_focus().map_err(|error| error.to_string())?;
                return Ok(());
            }
        }
        return Ok(());
    }
    let _opening_guard = AtomicFlagGuard(&CODE_OVERLAY_OPENING);

    if let Some(window) = app.get_webview_window("code-overlay") {
        sync_code_overlay_position(&app);
        window.show().map_err(|error| error.to_string())?;
        apply_requested_capture_exclusion(&app, "code-overlay");
        window.set_focus().map_err(|error| error.to_string())?;
        return Ok(());
    }

    let position = code_overlay_target_position(&app, 540)
        .unwrap_or_else(|| tauri::PhysicalPosition::new(660, 80));

    let window = WebviewWindowBuilder::new(
        &app,
        "code-overlay",
        WebviewUrl::App("?view=code-overlay".into()),
    )
    .title("ShadowTwin Code")
    .inner_size(540.0, 620.0)
    .min_inner_size(360.0, 360.0)
    .position(position.x as f64, position.y as f64)
    .resizable(true)
    .decorations(false)
    .always_on_top(true)
    .transparent(true)
    .shadow(false)
    .skip_taskbar(true)
    .build()
    .map_err(|error| error.to_string())?;

    sync_code_overlay_position(&app);
    apply_requested_capture_exclusion(&app, "code-overlay");
    window.set_focus().map_err(|error| error.to_string())?;
    Ok(())
}

#[tauri::command]
async fn set_local_privacy_mode(app: tauri::AppHandle, hidden: bool) -> Result<(), String> {
    use tauri::Manager;

    if hidden {
        for label in ["code-overlay", "console"] {
            if let Some(window) = app.get_webview_window(label) {
                let _ = window.hide();
            }
        }
        if let Some(main) = app.get_webview_window("main") {
            main.minimize().map_err(|error| error.to_string())?;
        }
        return Ok(());
    }

    if let Some(main) = app.get_webview_window("main") {
        main.show().map_err(|error| error.to_string())?;
        main.unminimize().map_err(|error| error.to_string())?;
        apply_requested_capture_exclusion(&app, "main");
        main.set_focus().map_err(|error| error.to_string())?;
    }
    sync_code_overlay_position(&app);
    Ok(())
}

#[tauri::command]
async fn open_console_window(app: tauri::AppHandle, tab: Option<String>) -> Result<(), String> {
    use tauri::{Emitter, Manager, WebviewUrl, WebviewWindowBuilder, WindowEvent};

    let requested_tab = tab.unwrap_or_else(|| "profile".to_string());
    let next_tab = match requested_tab.as_str() {
        "profile" | "jd" | "practice" | "session" | "system" => requested_tab,
        _ => "profile".to_string(),
    };
    if let Some(window) = app.get_webview_window("console") {
        window.show().map_err(|error| error.to_string())?;
        window.set_focus().map_err(|error| error.to_string())?;
        let _ = window.emit("console-tab", next_tab);
        return Ok(());
    }

    let console_url = format!("?view=console&tab={}", next_tab);
    let window = WebviewWindowBuilder::new(&app, "console", WebviewUrl::App(console_url.into()))
        .title("ShadowTwin Console")
        .inner_size(1680.0, 960.0)
        .min_inner_size(1280.0, 760.0)
        .resizable(true)
        .decorations(true)
        .always_on_top(false)
        .shadow(true)
        .center()
        .build()
        .map_err(|error| error.to_string())?;

    let app_for_close = app.clone();
    window.on_window_event(move |event| {
        if matches!(event, WindowEvent::Destroyed) {
            if let Some(main) = app_for_close.get_webview_window("main") {
                let _ = main.show();
                let _ = main.set_focus();
            }
        }
    });

    window.set_focus().map_err(|error| error.to_string())?;
    let _ = window.emit("console-tab", next_tab);
    Ok(())
}
