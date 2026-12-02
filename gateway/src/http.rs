//! HTTP routes: session, command inlet, WebSocket upgrade and the static files of the frontend.

use std::net::SocketAddr;
use std::path::Path;
use std::sync::atomic::AtomicUsize;
use std::sync::Arc;
use std::time::Duration;

use axum::body::Body;
use axum::extract::{DefaultBodyLimit, Request, State};
use axum::http::header::{
    CACHE_CONTROL, CONTENT_SECURITY_POLICY, CONTENT_TYPE, REFERRER_POLICY, SET_COOKIE,
    X_CONTENT_TYPE_OPTIONS, X_FRAME_OPTIONS,
};
use axum::http::{HeaderMap, HeaderName, HeaderValue, StatusCode};
use axum::middleware::{self, Next};
use axum::response::{IntoResponse, Response};
use axum::routing::{get, post};
use axum::Router;
use tokio::sync::watch;
use tower::ServiceExt;
use tower_http::services::{ServeDir, ServeFile};
use tower_http::set_header::SetResponseHeaderLayer;

use crate::config::GatewayConfig;
use crate::hub::StateHub;
use crate::session::{self, SessionStore, CSRF_HEADER};
use crate::{command, files, query, ws};

pub(crate) const PROTOBUF: &str = "application/x-protobuf";

pub struct AppState {
    pub cfg: GatewayConfig,
    pub hub: Arc<StateHub>,
    pub sessions: SessionStore,
    pub clients: AtomicUsize,
    /// The gateway's own address, the only `Host` a request may name.
    pub host: String,
    /// The gateway's own origin and the additional ones of the configuration.
    pub allowed_origins: Vec<String>,
    /// Turns true when the gateway shuts down.
    pub shutdown: watch::Receiver<bool>,
}

impl AppState {
    /// `addr` is the bound address: with port 0 in the configuration only it knows the port.
    pub fn new(
        cfg: GatewayConfig,
        hub: Arc<StateHub>,
        addr: SocketAddr,
        shutdown: watch::Receiver<bool>,
    ) -> Arc<Self> {
        let own_origin = format!("http://{addr}");
        Arc::new(Self {
            sessions: SessionStore::new(
                cfg.max_sessions,
                Duration::from_millis(cfg.session_ttl_ms),
            ),
            host: addr.to_string(),
            allowed_origins: std::iter::once(own_origin)
                .chain(cfg.additional_origins.iter().cloned())
                .collect(),
            cfg,
            hub,
            clients: AtomicUsize::new(0),
            shutdown,
        })
    }
}

pub fn router(state: Arc<AppState>) -> Router {
    let command_limit = DefaultBodyLimit::max(state.cfg.max_client_frame_bytes);
    let file_limit = DefaultBodyLimit::max(state.cfg.max_added_file_bytes);
    let header = SetResponseHeaderLayer::if_not_present;
    Router::new()
        .route("/ws/v1/gateway", get(ws::upgrade))
        .route("/api/v1/session", get(session_bootstrap))
        .route(
            "/api/v1/command",
            post(command::command).layer(command_limit),
        )
        .route("/api/v1/query", post(query::query).layer(command_limit))
        .route(
            "/api/v1/file",
            get(files::read).merge(post(files::add).layer(file_limit)),
        )
        .route(
            "/api/v1/attachment",
            get(files::read_attachment).merge(post(files::add_attachment).layer(file_limit)),
        )
        .fallback(spa)
        .layer(middleware::from_fn_with_state(state.clone(), enforce_host))
        .layer(header(
            CONTENT_SECURITY_POLICY,
            HeaderValue::from_static(
                // 'wasm-unsafe-eval' lets the page compile the WebAssembly of the 3D preview,
                // which it loads from the gateway itself. It allows no script from a string.
                "default-src 'self'; connect-src 'self'; img-src 'self' data:; \
                 style-src 'self' 'unsafe-inline'; script-src 'self' 'wasm-unsafe-eval'; \
                 font-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; \
                 form-action 'self'",
            ),
        ))
        .layer(header(
            X_CONTENT_TYPE_OPTIONS,
            HeaderValue::from_static("nosniff"),
        ))
        .layer(header(X_FRAME_OPTIONS, HeaderValue::from_static("DENY")))
        .layer(header(
            REFERRER_POLICY,
            HeaderValue::from_static("no-referrer"),
        ))
        .with_state(state)
}

/// What every request that changes or asks something has to bring: a valid session, an allowed
/// origin and the CSRF token of its session. The error is the answer to send.
#[allow(clippy::result_large_err)]
pub(crate) fn guard_change(app: &AppState, headers: &HeaderMap) -> Result<(), Response> {
    if !session::has_valid_session(headers, &app.sessions) {
        return Err((StatusCode::UNAUTHORIZED, "session required").into_response());
    }
    if let Err(why) = session::check_origin(headers, &app.allowed_origins) {
        return Err((StatusCode::FORBIDDEN, why).into_response());
    }
    if !session::has_csrf_token(headers, &app.sessions) {
        return Err((StatusCode::FORBIDDEN, "csrf token rejected").into_response());
    }
    Ok(())
}

/// Every route answers only under the gateway's own name: a page that reached the port through
/// another host name (DNS rebinding) is refused.
async fn enforce_host(State(app): State<Arc<AppState>>, req: Request, next: Next) -> Response {
    if let Err(why) = session::check_host(req.headers(), &app.host) {
        return (StatusCode::FORBIDDEN, why).into_response();
    }
    next.run(req).await
}

/// The session of the app window: its cookie (HttpOnly, SameSite=Strict) and its CSRF token.
/// A request gets them with the app secret or with the cookie of a session that is still valid.
/// The window keeps the secret in memory only, so after a reload it comes with its cookie alone.
async fn session_bootstrap(State(app): State<Arc<AppState>>, headers: HeaderMap) -> Response {
    if let Err(why) = session::check_fetch_site(&headers) {
        return (StatusCode::FORBIDDEN, why).into_response();
    }
    let existing = session::session_token(&headers)
        .and_then(|token| app.sessions.csrf(&token).map(|csrf| (token, csrf)));
    let (token, csrf) = match existing {
        Some(session) => session,
        None if session::has_app_secret(&headers, &app.cfg.app_secret) => app.sessions.issue(),
        None => {
            return (StatusCode::UNAUTHORIZED, "app secret or session required").into_response()
        }
    };
    (
        StatusCode::NO_CONTENT,
        [
            (CACHE_CONTROL, "no-store".to_owned()),
            (SET_COOKIE, session::set_cookie(&token)),
            (HeaderName::from_static(CSRF_HEADER), csrf),
        ],
    )
        .into_response()
}

async fn spa(State(app): State<Arc<AppState>>, req: Request) -> Response {
    let Some(dir) = app.cfg.static_dir.as_deref() else {
        return (StatusCode::NOT_FOUND, "static dir not configured").into_response();
    };
    let path = req.uri().path().to_owned();
    let mut res = serve_static(dir, req).await;
    let policy = cache_policy(&path, &res);
    res.headers_mut()
        .insert(CACHE_CONTROL, HeaderValue::from_static(policy));
    res
}

/// A path the frontend's router owns (a deep link): no file extension, outside /assets/ and /api/.
fn client_route(path: &str) -> bool {
    !path.starts_with("/assets/")
        && !path.starts_with("/api/")
        && !path.rsplit('/').next().unwrap_or("").contains('.')
}

/// The frontend's static files. A client route is index.html with 200: a deep link, a reload or a
/// second window (WebKit drops a main-frame load answered 404). A missing file keeps 404, with
/// index.html as its body.
async fn serve_static(dir: &Path, req: Request) -> Response {
    let index = ServeFile::new(dir.join("index.html"));
    let files = ServeDir::new(dir);
    let served = if client_route(req.uri().path()) {
        files.fallback(index).oneshot(req).await
    } else {
        files.not_found_service(index).oneshot(req).await
    };
    match served {
        Ok(res) => res.map(Body::new),
        Err(never) => match never {},
    }
}

/// Content-hashed build assets never change and may be cached forever. Everything else, above all
/// index.html (it names the bundle and with it the schema id), is revalidated on every load.
fn cache_policy(path: &str, res: &Response) -> &'static str {
    let html = res
        .headers()
        .get(CONTENT_TYPE)
        .and_then(|v| v.to_str().ok())
        .is_some_and(|ct| ct.starts_with("text/html"));
    if path.starts_with("/assets/") && res.status() == StatusCode::OK && !html {
        "public, max-age=31536000, immutable"
    } else {
        "no-cache"
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn res(status: StatusCode, content_type: &str) -> Response {
        let mut r = Response::new(Body::empty());
        *r.status_mut() = status;
        r.headers_mut()
            .insert(CONTENT_TYPE, HeaderValue::from_str(content_type).unwrap());
        r
    }

    #[test]
    fn index_is_revalidated_and_hashed_assets_are_immutable() {
        assert_eq!(
            cache_policy("/", &res(StatusCode::OK, "text/html")),
            "no-cache"
        );
        assert_eq!(
            cache_policy(
                "/projects",
                &res(StatusCode::OK, "text/html; charset=utf-8")
            ),
            "no-cache"
        );
        assert_eq!(
            cache_policy(
                "/assets/index-abc.js",
                &res(StatusCode::OK, "text/javascript")
            ),
            "public, max-age=31536000, immutable"
        );
        // A vanished old asset falls back to index.html: never cache that under the asset URL.
        assert_eq!(
            cache_policy("/assets/old.js", &res(StatusCode::OK, "text/html")),
            "no-cache"
        );
    }

    #[test]
    fn only_paths_without_extension_outside_assets_and_api_are_client_routes() {
        for path in ["/", "/projects", "/projects/7/rules"] {
            assert!(client_route(path), "{path}");
        }
        for path in [
            "/assets/app.js",
            "/assets/x",
            "/api/v1/nothing",
            "/favicon.ico",
        ] {
            assert!(!client_route(path), "{path}");
        }
    }
}
