#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod backend;

use backend::{spawn_backend, BackendProcess};
use tauri::{Emitter, Manager};

/// Starts the backend again. Target of the Dashboard's "Restart Backend" button.
#[tauri::command]
async fn start_backend(
    app: tauri::AppHandle,
    state: tauri::State<'_, BackendProcess>,
) -> Result<String, String> {
    spawn_backend(app, &state)
}

fn stop_backend(app: &tauri::AppHandle) {
    if let Some(mut child) = app.state::<BackendProcess>().0.lock().unwrap().take() {
        let _ = child.kill();
        let _ = child.wait();
    }
}

fn main() {
    tauri::Builder::default()
        .plugin(tauri_plugin_shell::init())
        .plugin(tauri_plugin_fs::init())
        .plugin(tauri_plugin_process::init())
        .manage(BackendProcess(std::sync::Mutex::new(None)))
        .invoke_handler(tauri::generate_handler![start_backend])
        .setup(|app| {
            // Off the main thread: freeing the port takes seconds, and the window must not wait for it.
            let handle = app.handle().clone();
            std::thread::spawn(move || {
                let state = handle.state::<BackendProcess>();
                if let Err(e) = spawn_backend(handle.clone(), state.inner()) {
                    eprintln!("Backend error: {e}");
                    let _ = handle.emit("backend-status", format!("error: {e}"));
                }
            });
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("error building tauri application")
        .run(|app, event| {
            if matches!(
                event,
                tauri::RunEvent::Exit | tauri::RunEvent::ExitRequested { .. }
            ) {
                stop_backend(app);
            }
        });
}
