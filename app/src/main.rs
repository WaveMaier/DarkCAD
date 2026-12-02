//! The DarkCAD app: one window, the gateway and through it the background service.
//!
//! The app holds no domain logic. It starts the gateway inside its own process, the gateway
//! starts the background service, and the window shows the page the gateway serves. The page
//! cannot call into the app: no capability is defined, so the app refuses every call from it.

// A release build under Windows is a window program without a console.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::error::Error;
use std::process::ExitCode;
use std::sync::Mutex;

use darkcad_gateway::{Gateway, GatewayConfig};
use tauri::{AppHandle, Manager, RunEvent, Url, WebviewUrl, WebviewWindowBuilder};
use tauri_plugin_dialog::{DialogExt, MessageDialogKind};
use tracing::{error, info, warn};

const WINDOW: &str = "main";
const TITLE: &str = "DarkCAD";
/// The size the window opens with and the smallest it can get, in logical pixels.
const SIZE: (f64, f64) = (1440.0, 900.0);
const MIN_SIZE: (f64, f64) = (1024.0, 700.0);
/// What the app does not start with: its exit code.
const START_FAILED: i32 = 1;

/// The gateway of the running app. It is taken out and shut down when the app exits.
struct Running(Mutex<Option<Gateway>>);

fn main() -> ExitCode {
    tracing_subscriber::fmt()
        .with_writer(std::io::stderr)
        .init();
    let built = tauri::Builder::default()
        // The first plugin on purpose: a second start ends in it, before anything else starts.
        .plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| {
            show_window(app);
        }))
        .plugin(tauri_plugin_dialog::init())
        .setup(|app| {
            let app = app.handle();
            if let Err(e) = start(app) {
                error!(error = %e, "app did not start");
                app.exit(START_FAILED);
            }
            Ok(())
        })
        .build(tauri::generate_context!());
    match built {
        Ok(app) => {
            app.run(|app, event| {
                if let RunEvent::Exit = event {
                    stop(app);
                }
            });
            ExitCode::SUCCESS
        }
        Err(e) => {
            error!(error = %e, "app did not start");
            ExitCode::FAILURE
        }
    }
}

/// Starts the gateway, with it the background service, and opens the window on the page the
/// gateway serves.
fn start(app: &AppHandle) -> Result<(), Box<dyn Error>> {
    let secret = new_secret()?;
    // An unbundled app takes the service program and the frontend directory from the gateway's
    // environment variables.
    let config = GatewayConfig::from_env_with_secret(secret.clone())?;
    let gateway = tauri::async_runtime::block_on(darkcad_gateway::start(config))?;
    // The secret travels in the fragment: it is never sent to a server and never logged, and the
    // page removes it from its address when it loads.
    let page = Url::parse(&format!("http://{}/#secret={secret}", gateway.addr()))?;
    tauri::async_runtime::spawn(report_give_up(app.clone(), gateway.gave_up()));
    app.manage(Running(Mutex::new(Some(gateway))));
    WebviewWindowBuilder::new(app, WINDOW, WebviewUrl::External(page))
        .title(TITLE)
        .inner_size(SIZE.0, SIZE.1)
        .min_inner_size(MIN_SIZE.0, MIN_SIZE.1)
        .build()?;
    Ok(())
}

/// Shuts the gateway down and waits until the background service is gone.
fn stop(app: &AppHandle) {
    let gateway = app
        .try_state::<Running>()
        .and_then(|running| running.0.lock().ok()?.take());
    if let Some(gateway) = gateway {
        tauri::async_runtime::block_on(gateway.shutdown());
    }
}

/// A second start of the app: the running one shows its window.
fn show_window(app: &AppHandle) {
    info!("started a second time; showing the running window");
    let Some(window) = app.get_webview_window(WINDOW) else {
        return;
    };
    for shown in [window.unminimize(), window.show(), window.set_focus()] {
        if let Err(e) = shown {
            warn!(error = %e, "the window could not be brought to the front");
        }
    }
}

/// Tells the user in a system dialog why the background service is not restarted any more.
async fn report_give_up(app: AppHandle, gave_up: impl std::future::Future<Output = String>) {
    let reason = gave_up.await;
    app.dialog()
        .message(reason)
        .title(TITLE)
        .kind(MessageDialogKind::Error)
        .show(|_| {});
}

/// The secret only this app and its own window know, new on every start.
fn new_secret() -> Result<String, getrandom::Error> {
    let mut bytes = [0u8; 32];
    getrandom::fill(&mut bytes)?;
    Ok(bytes.iter().map(|byte| format!("{byte:02x}")).collect())
}
