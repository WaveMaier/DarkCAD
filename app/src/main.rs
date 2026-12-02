//! The DarkCAD app: one window, the gateway and through it the background service.
//!
//! The app holds no domain logic. It starts the gateway inside its own process, the gateway
//! starts the background service, and the window shows the page the gateway serves. The page
//! cannot call into the app: no capability is defined, so the app refuses every call from it.

// A release build under Windows is a window program without a console.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::error::Error;
use std::path::Path;
use std::process::ExitCode;
use std::sync::Mutex;

use darkcad_gateway::{Gateway, GatewayConfig};
use tauri::webview::{NewWindowFeatures, NewWindowResponse};
use tauri::{AppHandle, Manager, RunEvent, Url, WebviewUrl, WebviewWindowBuilder, Wry};
use tauri_plugin_dialog::{DialogExt, MessageDialogKind};
use tracing::{error, info, warn};

const WINDOW: &str = "main";
const TITLE: &str = "DarkCAD";
/// The AI window: the one further window the page may open, at this path of the gateway.
const AI_WINDOW: &str = "ai";
const AI_TITLE: &str = "DarkCAD AI";
const AI_PATH: &str = "/ai";
/// The size the window opens with and the smallest it can get, in logical pixels.
const SIZE: (f64, f64) = (1440.0, 900.0);
const MIN_SIZE: (f64, f64) = (1024.0, 700.0);
/// What the app does not start with: its exit code.
const START_FAILED: i32 = 1;
/// Where the built app carries the core and the interface, inside its resources.
const CORE_FOLDER: &str = "darkcad";
const FRONTEND_FOLDER: &str = "frontend";
const CORE_PROGRAM: &str = if cfg!(windows) {
    "darkcad.exe"
} else {
    "darkcad"
};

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
                report_start_failure(app, e.as_ref());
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
            // Without an app there is nothing that could show a dialog: the log line is all.
            error!(error = %e, "app did not start");
            ExitCode::FAILURE
        }
    }
}

/// Starts the gateway, with it the background service, and opens the window on the page the
/// gateway serves.
fn start(app: &AppHandle) -> Result<(), Box<dyn Error>> {
    // The configuration carries the secret only this app and its own window know, new on every
    // start.
    let config = match app.path().resource_dir() {
        Ok(resources) => configuration(&resources)?,
        Err(_) => GatewayConfig::unbundled()?,
    };
    let secret = config.app_secret.clone();
    let gateway = tauri::async_runtime::block_on(darkcad_gateway::start(config))?;
    // The secret travels in the fragment: it is never sent to a server and never logged, and the
    // page removes it from its address when it loads.
    let page = Url::parse(&format!("http://{}/#secret={secret}", gateway.addr()))?;
    tauri::async_runtime::spawn(report_give_up(app.clone(), gateway.gave_up()));
    app.manage(Running(Mutex::new(Some(gateway))));
    let (opener, own) = (app.clone(), page.clone());
    WebviewWindowBuilder::new(app, WINDOW, WebviewUrl::External(page))
        .title(TITLE)
        .inner_size(SIZE.0, SIZE.1)
        .min_inner_size(MIN_SIZE.0, MIN_SIZE.1)
        .on_new_window(move |url, features| ai_window(&opener, &own, &url, features))
        .build()?;
    Ok(())
}

/// The page asks for a further window. The app opens exactly one: its own AI window, the page
/// `/ai` of its own gateway. Every other address is refused, so no page from elsewhere ever
/// gets a window of this app.
fn ai_window(
    app: &AppHandle,
    own: &Url,
    wanted: &Url,
    features: NewWindowFeatures,
) -> NewWindowResponse<Wry> {
    if wanted.origin() != own.origin() || wanted.path() != AI_PATH {
        warn!(url = %wanted, "a window for another address was refused");
        return NewWindowResponse::Deny;
    }
    if let Some(open) = app.get_webview_window(AI_WINDOW) {
        // It is open already: it comes to the front instead of a second one.
        let _ = open.set_focus();
        return NewWindowResponse::Deny;
    }
    // The window starts empty; the page that asked for it loads its address into it.
    let Ok(blank) = Url::parse("about:blank") else {
        return NewWindowResponse::Deny;
    };
    let built = WebviewWindowBuilder::new(app, AI_WINDOW, WebviewUrl::External(blank))
        .window_features(features)
        .title(AI_TITLE)
        .min_inner_size(MIN_SIZE.0, MIN_SIZE.1)
        .build();
    match built {
        Ok(window) => NewWindowResponse::Create { window },
        Err(e) => {
            warn!(error = %e, "the AI window could not be opened");
            NewWindowResponse::Deny
        }
    }
}

/// The built app brings the core and the interface along in its resources. An app started
/// without them (development, tests) is told by the environment where they are.
fn configuration(resources: &Path) -> Result<GatewayConfig, darkcad_gateway::ConfigError> {
    let core = resources.join(CORE_FOLDER).join(CORE_PROGRAM);
    let frontend = resources.join(FRONTEND_FOLDER);
    if core.is_file() && frontend.join("index.html").is_file() {
        info!(core = %core.display(), "started from its bundle");
        Ok(GatewayConfig::bundled(core, frontend))
    } else {
        GatewayConfig::unbundled()
    }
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
    let Some(window) = app.get_webview_window(WINDOW) else {
        warn!("started a second time; there is no window to show");
        return;
    };
    // Every step is tried, whatever the one before it did.
    let steps = [window.unminimize(), window.show(), window.set_focus()];
    match steps.into_iter().find_map(Result::err) {
        None => info!("started a second time; the running window is shown"),
        Some(e) => warn!(error = %e, "started a second time; the window could not be shown"),
    }
}

/// Shows `text` to the user in a system dialog and does not wait for it: `closed` runs once the
/// user has closed the dialog.
fn tell_user(app: &AppHandle, text: String, closed: impl FnOnce() + Send + 'static) {
    app.dialog()
        .message(text)
        .title(TITLE)
        .kind(MessageDialogKind::Error)
        .show(move |_| closed());
}

/// Tells the user why the app does not start and ends the app when the dialog is closed. A log
/// line alone would tell nobody: a window program shows no stderr.
fn report_start_failure(app: &AppHandle, reason: &dyn Error) {
    error!(error = %reason, "app did not start");
    let exiting = app.clone();
    tell_user(
        app,
        format!("{TITLE} kann nicht starten: {reason}"),
        move || {
            exiting.exit(START_FAILED);
        },
    );
}

/// Tells the user why the background service is not restarted any more.
async fn report_give_up(app: AppHandle, gave_up: impl std::future::Future<Output = String>) {
    let reason = gave_up.await;
    tell_user(&app, reason, || {});
}
