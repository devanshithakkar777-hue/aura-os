//! AURA desktop shell.
//! - Starts the bundled Python backend (aura-backend.exe) in the user session, unless one is already running.
//! - Closing the window hides AURA to the system tray; the backend keeps running.
//! - Global emergency stop: Ctrl+Shift+F12 (works while AURA is hidden).
//! - Tray menu: Open, Emergency stop, Quit. Single instance. Optional start with Windows (--minimized).
//! - User data lives in %LOCALAPPDATA%\AURA, outside the install folder, so updates and uninstall keep it.

use std::io::Write;
use std::net::{SocketAddr, TcpStream};
use std::path::PathBuf;
use std::process::{Child, Command};
use std::sync::Mutex;
use std::time::{Duration, Instant};

use tauri::menu::{Menu, MenuItem};
use tauri::tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent};
use tauri::{AppHandle, Emitter, Manager, RunEvent, WindowEvent};
use tauri_plugin_autostart::MacosLauncher;
use tauri_plugin_global_shortcut::ShortcutState;

const BACKEND_ADDR: &str = "127.0.0.1:8765";

/// Backend process state: the child (if we started it) and the per-launch API token.
struct Backend {
    child: Mutex<Option<Child>>,
    token: String,
}

const MAX_RESTARTS: usize = 5;
const RESTART_WINDOW: Duration = Duration::from_secs(300);

fn data_dir() -> PathBuf {
    std::env::var_os("LOCALAPPDATA")
        .map(PathBuf::from)
        .or_else(|| std::env::var_os("HOME").map(|h| PathBuf::from(h).join(".local").join("share")))
        .unwrap_or_else(|| PathBuf::from("."))
        .join("AURA")
}

fn backend_running() -> bool {
    let addr: SocketAddr = BACKEND_ADDR.parse().expect("valid address");
    TcpStream::connect_timeout(&addr, Duration::from_millis(300)).is_ok()
}

fn spawn_backend(app: &AppHandle, token: &str) -> Option<Child> {
    let exe_name = if cfg!(windows) { "aura-backend.exe" } else { "aura-backend" };
    let exe = app.path().resource_dir().ok()?.join("backend").join(exe_name);
    if !exe.exists() {
        // Development: start it yourself with scripts\start_backend.bat
        println!("[aura] bundled backend not found at {}", exe.display());
        return None;
    }
    let mut cmd = Command::new(&exe);
    cmd.env("AURA_DATA_DIR", data_dir())
        .env("AURA_API_TOKEN", token)
        // The backend exits on its own if this app crashes or is force-closed (no orphan holding the port).
        .env("AURA_PARENT_PID", std::process::id().to_string());
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        const CREATE_NO_WINDOW: u32 = 0x0800_0000;
        cmd.creation_flags(CREATE_NO_WINDOW);
    }
    match cmd.spawn() {
        Ok(child) => Some(child),
        Err(err) => {
            eprintln!("[aura] failed to start backend: {err}");
            None
        }
    }
}

/// Supervisor: restarts the bundled backend if it exits, with a restart budget so a crash loop stops.
fn supervise(app: AppHandle) {
    std::thread::spawn(move || {
        let mut restarts: Vec<Instant> = Vec::new();
        loop {
            std::thread::sleep(Duration::from_secs(2));
            let state = app.state::<Backend>();
            let mut guard = state.child.lock().expect("backend lock");
            let exited = match guard.as_mut() {
                Some(child) => matches!(child.try_wait(), Ok(Some(_))),
                None => false,
            };
            if !exited {
                continue;
            }
            restarts.retain(|t| t.elapsed() < RESTART_WINDOW);
            if restarts.len() >= MAX_RESTARTS {
                eprintln!("[aura] backend crashed {MAX_RESTARTS} times in 5 minutes; not restarting");
                let _ = app.emit("aura://backend-status", "failed");
                *guard = None;
                continue;
            }
            restarts.push(Instant::now());
            eprintln!("[aura] backend exited; restarting ({} of {MAX_RESTARTS})", restarts.len());
            let _ = app.emit("aura://backend-status", "restarting");
            *guard = spawn_backend(&app, &state.token);
        }
    });
}

#[tauri::command]
fn backend_token(state: tauri::State<'_, Backend>) -> String {
    state.token.clone()
}

/// Native emergency stop: works even if the web UI is frozen or hidden.
fn emergency_stop(app: &AppHandle) {
    let addr: SocketAddr = BACKEND_ADDR.parse().expect("valid address");
    let token = app.state::<Backend>().token.clone();
    if let Ok(mut s) = TcpStream::connect_timeout(&addr, Duration::from_millis(500)) {
        let req = format!(
            "POST /api/v1/system/emergency-stop HTTP/1.1\r\nHost: 127.0.0.1\r\nAuthorization: Bearer {token}\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"
        );
        let _ = s.write_all(req.as_bytes());
    }
    // Also tell the UI so it mutes the microphone and stops speaking.
    let _ = app.emit("aura://emergency-stop", ());
}

fn show_main(app: &AppHandle) {
    if let Some(w) = app.get_webview_window("main") {
        let _ = w.show();
        let _ = w.unminimize();
        let _ = w.set_focus();
    }
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| show_main(app)))
        .plugin(tauri_plugin_autostart::init(MacosLauncher::LaunchAgent, Some(vec!["--minimized"])))
        .plugin(tauri_plugin_notification::init())
        .plugin(
            tauri_plugin_global_shortcut::Builder::new()
                .with_shortcuts(["ctrl+shift+F12"])
                .expect("valid emergency-stop shortcut")
                .with_handler(|app, _shortcut, event| {
                    if event.state == ShortcutState::Pressed {
                        emergency_stop(app);
                    }
                })
                .build(),
        )
        .invoke_handler(tauri::generate_handler![backend_token])
        .setup(|app| {
            // A backend already listening (dev: scripts\\start_backend.bat) runs without a token.
            let (child, token) = if backend_running() {
                println!("[aura] using backend already running on {BACKEND_ADDR}");
                (None, String::new())
            } else {
                let token = uuid::Uuid::new_v4().simple().to_string();
                (spawn_backend(app.handle(), &token), token)
            };
            let supervised = child.is_some();
            app.manage(Backend { child: Mutex::new(child), token });

            // Start-with-Windows stores the exe path that turned it on. After an install, update or a dev
            // build, that path can be stale (laptop: it pointed at the repo debug build). Installed builds
            // re-register themselves so the entry always starts THIS exe. Debug builds never touch it.
            #[cfg(not(debug_assertions))]
            {
                use tauri_plugin_autostart::ManagerExt;
                let al = app.autolaunch();
                if al.is_enabled().unwrap_or(false) {
                    let _ = al.enable();
                }
            }
            if supervised {
                supervise(app.handle().clone());
            }

            let open = MenuItem::with_id(app, "open", "Open AURA", true, None::<&str>)?;
            let stop = MenuItem::with_id(app, "stop", "Emergency stop", true, None::<&str>)?;
            let quit = MenuItem::with_id(app, "quit", "Quit AURA", true, None::<&str>)?;
            let menu = Menu::with_items(app, &[&open, &stop, &quit])?;
            let mut tray = TrayIconBuilder::with_id("aura")
                .tooltip("AURA")
                .menu(&menu)
                .show_menu_on_left_click(false)
                .on_menu_event(|app, event| match event.id.as_ref() {
                    "open" => show_main(app),
                    "stop" => emergency_stop(app),
                    "quit" => app.exit(0),
                    _ => {}
                })
                .on_tray_icon_event(|tray, event| {
                    if let TrayIconEvent::Click { button: MouseButton::Left, button_state: MouseButtonState::Up, .. } = event {
                        show_main(tray.app_handle());
                    }
                });
            if let Some(icon) = app.default_window_icon() {
                tray = tray.icon(icon.clone());
            }
            tray.build(app)?;

            if std::env::args().any(|a| a == "--minimized") {
                if let Some(w) = app.get_webview_window("main") {
                    let _ = w.hide();
                }
            }
            Ok(())
        })
        .on_window_event(|window, event| {
            // Close = hide to tray. Quit from the tray menu to stop AURA.
            if let WindowEvent::CloseRequested { api, .. } = event {
                api.prevent_close();
                let _ = window.hide();
            }
        })
        .build(tauri::generate_context!())
        .expect("error while building AURA")
        .run(|app, event| {
            if let RunEvent::Exit = event {
                if let Some(state) = app.try_state::<Backend>() {
                    if let Some(mut child) = state.child.lock().expect("backend lock").take() {
                        let _ = child.kill();
                    }
                }
            }
        });
}
