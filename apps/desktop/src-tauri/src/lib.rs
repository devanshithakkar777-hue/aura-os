//! AURA desktop shell.
//! - Starts the bundled Python backend (aura-backend.exe) in the user session, unless one is already running.
//! - Closing the window hides AURA to the system tray; the backend keeps running.
//! - Tray menu: Open, Emergency stop, Quit. Single instance. Optional start with Windows (--minimized).
//! - User data lives in %LOCALAPPDATA%\AURA, outside the install folder, so updates and uninstall keep it.

use std::io::Write;
use std::net::{SocketAddr, TcpStream};
use std::path::PathBuf;
use std::process::{Child, Command};
use std::sync::Mutex;
use std::time::Duration;

use tauri::menu::{Menu, MenuItem};
use tauri::tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent};
use tauri::{AppHandle, Emitter, Manager, RunEvent, WindowEvent};
use tauri_plugin_autostart::MacosLauncher;

const BACKEND_ADDR: &str = "127.0.0.1:8765";

struct Backend(Mutex<Option<Child>>);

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

fn spawn_backend(app: &AppHandle) -> Option<Child> {
    if backend_running() {
        println!("[aura] backend already running on {BACKEND_ADDR}");
        return None;
    }
    let exe_name = if cfg!(windows) { "aura-backend.exe" } else { "aura-backend" };
    let exe = app.path().resource_dir().ok()?.join("backend").join(exe_name);
    if !exe.exists() {
        // Development: start it yourself with scripts\start_backend.bat
        println!("[aura] bundled backend not found at {}", exe.display());
        return None;
    }
    let mut cmd = Command::new(&exe);
    cmd.env("AURA_DATA_DIR", data_dir());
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

/// Native emergency stop: works even if the web UI is frozen or hidden.
fn emergency_stop(app: &AppHandle) {
    let addr: SocketAddr = BACKEND_ADDR.parse().expect("valid address");
    if let Ok(mut s) = TcpStream::connect_timeout(&addr, Duration::from_millis(500)) {
        let _ = s.write_all(
            b"POST /api/v1/system/emergency-stop HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Length: 0\r\nConnection: close\r\n\r\n",
        );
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
        .setup(|app| {
            let child = spawn_backend(app.handle());
            app.manage(Backend(Mutex::new(child)));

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
                    if let Some(mut child) = state.0.lock().expect("backend lock").take() {
                        let _ = child.kill();
                    }
                }
            }
        });
}
