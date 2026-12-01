use crate::{
    config::GatewayConfig,
    engine::SourceRegistry,
    hub::StateHub,
    session::{self, SessionStore},
    ws,
};
use axum::{
    body::Body,
    extract::{DefaultBodyLimit, Request, State},
    http::{
        header::{
            CACHE_CONTROL, CONTENT_SECURITY_POLICY, CONTENT_TYPE, REFERRER_POLICY, SET_COOKIE,
            X_CONTENT_TYPE_OPTIONS, X_FRAME_OPTIONS,
        },
        HeaderMap, HeaderValue, StatusCode,
    },
    middleware::{self, Next},
    response::{IntoResponse, Response},
    routing::{get, post},
    Router,
};
use std::{
    sync::{
        atomic::{AtomicUsize, Ordering},
        Arc,
    },
    time::{Duration, Instant},
};
use tower::ServiceExt;
use tower_http::{
    services::{ServeDir, ServeFile},
    set_header::SetResponseHeaderLayer,
    trace::TraceLayer,
};
pub struct AppState {
    pub cfg: GatewayConfig,
    pub control: crate::control::Control,
    pub hub: Arc<StateHub>,
    pub registry: Arc<SourceRegistry>,
    pub sessions: SessionStore,
    pub clients: AtomicUsize,
    pub started_at: Instant,
}
impl AppState {
    pub fn new(cfg: GatewayConfig, hub: Arc<StateHub>, registry: Arc<SourceRegistry>) -> Arc<Self> {
        let control = crate::control::Control::from_env(&cfg.limits);
        Arc::new(Self {
            cfg,
            control,
            hub,
            registry,
            sessions: SessionStore::new(64, Duration::from_secs(12 * 3600)),
            clients: AtomicUsize::new(0),
            started_at: Instant::now(),
        })
    }
}
pub fn router(state: Arc<AppState>) -> Router {
    Router::new().route("/ws/v1/gateway",get(ws::upgrade)).route("/api/v1/session",get(session_bootstrap)).route("/api/v1/command",get(crate::control::lookup).post(crate::control::command).layer(DefaultBodyLimit::max(4096)))
 // AI-K05 (plan §7.7): the content inlet, its own bound; the same checks, `bsc.ai.prompt` alone.
 .route("/api/v1/command/content",post(crate::control::content_command).layer(DefaultBodyLimit::max(state.cfg.limits.content_max_bytes)))
 .route("/api/v1/project0/process",get(crate::control::process))
 .route("/api/v1/bsc/process",get(crate::control::bsc_process))
 .route("/api/v1/bsc/query",post(crate::control::bsc_query).layer(DefaultBodyLimit::max(state.cfg.limits.max_client_frame_bytes)))
 .route("/api/v1/project0/query",post(crate::control::project0_query).layer(DefaultBodyLimit::max(state.cfg.limits.max_client_frame_bytes)))
 .route("/api/v1/logs",get(crate::control::logs))
 // AI-K12: one AI chat image by its attachment id (the owner's file, images only).
 .route("/api/v1/bsc/ai/attachment",get(crate::control::bsc_ai_attachment))
 .route("/healthz",get(healthz)).fallback(spa)
 .layer(middleware::from_fn_with_state(state.clone(),enforce_host))
 .layer(SetResponseHeaderLayer::if_not_present(CONTENT_SECURITY_POLICY,HeaderValue::from_static("default-src 'self'; connect-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'; font-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")))
 .layer(SetResponseHeaderLayer::if_not_present(X_CONTENT_TYPE_OPTIONS,HeaderValue::from_static("nosniff")))
 .layer(SetResponseHeaderLayer::if_not_present(X_FRAME_OPTIONS,HeaderValue::from_static("DENY")))
 .layer(SetResponseHeaderLayer::if_not_present(REFERRER_POLICY,HeaderValue::from_static("no-referrer")))
 .layer(TraceLayer::new_for_http()).with_state(state)
}
async fn enforce_host(State(app): State<Arc<AppState>>, req: Request, next: Next) -> Response {
    if let Err(e) = session::check_host(req.headers(), &app.cfg) {
        return (StatusCode::FORBIDDEN, e).into_response();
    }
    next.run(req).await
}
async fn healthz(State(app): State<Arc<AppState>>) -> Response {
    let sources: Vec<String> = app
        .registry
        .snapshot()
        .into_iter()
        .map(|(p, s)| format!("{p:?}={:?}", s.state))
        .collect();
    (
        StatusCode::OK,
        [(CACHE_CONTROL, "no-store")],
        format!(
            "ok uptime_s={} clients={} sessions={} sources=[{}]",
            app.started_at.elapsed().as_secs(),
            app.clients.load(Ordering::Relaxed),
            app.sessions.len(),
            sources.join(",")
        ),
    )
        .into_response()
}
async fn session_bootstrap(State(app): State<Arc<AppState>>, headers: HeaderMap) -> Response {
    if let Err(e) = session::check_fetch_site(&headers) {
        return (StatusCode::FORBIDDEN, e).into_response();
    }
    let mut r = StatusCode::NO_CONTENT.into_response();
    r.headers_mut()
        .insert(CACHE_CONTROL, HeaderValue::from_static("no-store"));
    let existing = session::cookie_value(&headers, &app.cfg.session_cookie)
        .filter(|t| app.sessions.validate(t));
    let token = existing.unwrap_or_else(|| {
        let t = app.sessions.issue();
        r.headers_mut().append(
            SET_COOKIE,
            session::set_cookie(&app.cfg.session_cookie, &t, app.cfg.secure_cookie()),
        );
        t
    });
    if let Some(csrf) = app
        .sessions
        .csrf_of(&token)
        .and_then(|s| HeaderValue::from_str(&s).ok())
    {
        r.headers_mut().insert("x-csrf-token", csrf);
    }
    r
}
async fn spa(State(app): State<Arc<AppState>>, headers: HeaderMap, req: Request) -> Response {
    let Some(dir) = app.cfg.static_dir.clone() else {
        return (StatusCode::NOT_FOUND, "static dir not configured").into_response();
    };
    let path = req.uri().path().to_owned();
    let mut res = serve_static(&dir, req).await;
    let policy = cache_policy(&path, &res);
    res.headers_mut()
        .insert(CACHE_CONTROL, HeaderValue::from_static(policy));
    if !session::has_valid_session(&headers, &app.cfg, &app.sessions) {
        let t = app.sessions.issue();
        res.headers_mut().append(
            SET_COOKIE,
            session::set_cookie(&app.cfg.session_cookie, &t, app.cfg.secure_cookie()),
        );
    }
    res
}

/// A path the app's router owns (a deep link such as /bsc/ai): no file extension, outside /assets/ and /api/.
fn client_route(path: &str) -> bool {
    !path.starts_with("/assets/")
        && !path.starts_with("/api/")
        && !path.rsplit('/').next().unwrap_or("").contains('.')
}

/// The app's static files. A client route is index.html with 200: a deep link, a reload or a second window
/// of the app (WebKit drops a main-frame load answered 404 — the desktop app's second window stayed white,
/// operator 23.11.2026). A missing file keeps 404 (index.html as its body).
async fn serve_static(dir: &std::path::Path, req: Request) -> Response {
    let index = ServeFile::new(dir.join("index.html"));
    if client_route(req.uri().path()) {
        match ServeDir::new(dir).fallback(index).oneshot(req).await {
            Ok(r) => r.map(Body::new),
            Err(e) => match e {},
        }
    } else {
        match ServeDir::new(dir)
            .not_found_service(index)
            .oneshot(req)
            .await
        {
            Ok(r) => r.map(Body::new),
            Err(e) => match e {},
        }
    }
}

/// Content-hashed Vite assets never change and may be cached forever. Everything else, above all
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
mod spa_tests {
    use super::*;
    /// Operator 23.11.2026: a client route answers 200 (the desktop app's second window loads it); a missing
    /// file answers 404.
    #[tokio::test]
    async fn client_routes_are_the_index_with_200_and_missing_files_404() {
        let dir = std::env::temp_dir().join(format!("darkbot-spa-test-{}", std::process::id()));
        std::fs::create_dir_all(dir.join("assets")).unwrap();
        std::fs::write(dir.join("index.html"), "<!doctype html>app").unwrap();
        std::fs::write(dir.join("assets/app-1.js"), "js").unwrap();
        for (path, want) in [
            ("/", StatusCode::OK),
            ("/ai", StatusCode::OK),
            ("/bsc/ai", StatusCode::OK),
            ("/project-0", StatusCode::OK),
            ("/assets/app-1.js", StatusCode::OK),
            ("/assets/old-2.js", StatusCode::NOT_FOUND),
            ("/favicon.ico", StatusCode::NOT_FOUND),
            ("/api/v1/nothing", StatusCode::NOT_FOUND),
        ] {
            let req = Request::builder().uri(path).body(Body::empty()).unwrap();
            assert_eq!(serve_static(&dir, req).await.status(), want, "{path}");
        }
        let _ = std::fs::remove_dir_all(&dir);
    }
}

#[cfg(test)]
mod cache_tests {
    use super::*;
    fn res(status: StatusCode, ct: &str) -> Response {
        let mut r = Response::new(Body::empty());
        *r.status_mut() = status;
        r.headers_mut()
            .insert(CONTENT_TYPE, HeaderValue::from_str(ct).unwrap());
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
                "/project-0",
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
}
