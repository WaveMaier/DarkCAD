//! Access checks of the HTTP and WebSocket routes: app secret, session cookie, CSRF token and
//! the allowlists of Host and Origin.

use std::collections::HashMap;
use std::sync::{Mutex, MutexGuard, PoisonError};
use std::time::{Duration, Instant};

use axum::http::header::{COOKIE, HOST, ORIGIN};
use axum::http::HeaderMap;
use subtle::ConstantTimeEq;

use crate::darkcad::SESSION_COOKIE;

/// Request header that carries the app secret on `GET /api/v1/session`.
pub const APP_SECRET_HEADER: &str = "x-app-secret";

/// Response header of the session route and request header of every change.
pub const CSRF_HEADER: &str = "x-csrf-token";

struct Session {
    created: Instant,
    seen: Instant,
    csrf: String,
}

pub struct SessionStore {
    inner: Mutex<HashMap<String, Session>>,
    cap: usize,
    ttl: Duration,
}

impl SessionStore {
    pub fn new(cap: usize, ttl: Duration) -> Self {
        Self {
            inner: Mutex::new(HashMap::new()),
            cap,
            ttl,
        }
    }

    /// The map stays consistent under every operation, so a lock poisoned by a panic elsewhere
    /// is still safe to use.
    fn sessions(&self) -> MutexGuard<'_, HashMap<String, Session>> {
        self.inner.lock().unwrap_or_else(PoisonError::into_inner)
    }

    /// A new session: its token for the cookie and its CSRF token.
    pub fn issue(&self) -> (String, String) {
        let (token, csrf) = (random_token(32), random_token(32));
        let now = Instant::now();
        let mut sessions = self.sessions();
        sessions.retain(|_, s| now.duration_since(s.seen) < self.ttl);
        if sessions.len() >= self.cap {
            let oldest = sessions
                .iter()
                .min_by_key(|(_, s)| s.created)
                .map(|(token, _)| token.clone());
            if let Some(token) = oldest {
                sessions.remove(&token);
            }
        }
        let session = Session {
            created: now,
            seen: now,
            csrf: csrf.clone(),
        };
        sessions.insert(token.clone(), session);
        (token, csrf)
    }

    /// The CSRF token of a session that exists and has not expired. Counts as a use of it.
    pub fn csrf(&self, token: &str) -> Option<String> {
        let now = Instant::now();
        let mut sessions = self.sessions();
        match sessions.get_mut(token) {
            Some(s) if now.duration_since(s.seen) < self.ttl => {
                s.seen = now;
                Some(s.csrf.clone())
            }
            Some(_) => {
                sessions.remove(token);
                None
            }
            None => None,
        }
    }
}

/// `bytes` random bytes from the operating system as lower-case hex.
pub fn random_token(bytes: usize) -> String {
    let mut raw = vec![0u8; bytes];
    getrandom::fill(&mut raw).expect("the operating system provides random bytes");
    raw.iter().map(|b| format!("{b:02x}")).collect()
}

/// Equality without an early exit at the first different byte. Only the length may show in the
/// timing; both secrets compared here have a fixed length.
fn same_secret(presented: &[u8], expected: &[u8]) -> bool {
    presented.ct_eq(expected).into()
}

fn header<'a>(headers: &'a HeaderMap, name: &str) -> Option<&'a str> {
    headers.get(name).and_then(|v| v.to_str().ok())
}

/// The request carries the secret the app gave only to its own window.
pub fn has_app_secret(headers: &HeaderMap, app_secret: &str) -> bool {
    header(headers, APP_SECRET_HEADER)
        .is_some_and(|presented| same_secret(presented.as_bytes(), app_secret.as_bytes()))
}

pub fn session_token(headers: &HeaderMap) -> Option<String> {
    headers
        .get_all(COOKIE)
        .iter()
        .filter_map(|v| v.to_str().ok())
        .flat_map(|s| s.split(';'))
        .map(str::trim)
        .find_map(|part| {
            let (name, value) = part.split_once('=')?;
            (name == SESSION_COOKIE).then(|| value.to_owned())
        })
}

/// The `Set-Cookie` value of a session. The gateway listens on loopback without TLS, so the
/// cookie carries no `Secure`.
pub fn set_cookie(token: &str) -> String {
    format!("{SESSION_COOKIE}={token}; Path=/; HttpOnly; SameSite=Strict")
}

pub fn has_valid_session(headers: &HeaderMap, store: &SessionStore) -> bool {
    session_token(headers).is_some_and(|token| store.csrf(&token).is_some())
}

/// The request carries the CSRF token of its session.
pub fn has_csrf_token(headers: &HeaderMap, store: &SessionStore) -> bool {
    let expected = session_token(headers).and_then(|token| store.csrf(&token));
    match (header(headers, CSRF_HEADER), expected) {
        (Some(presented), Some(expected)) => same_secret(presented.as_bytes(), expected.as_bytes()),
        _ => false,
    }
}

/// The request names the gateway's own address as its `Host`.
pub fn check_host(headers: &HeaderMap, own: &str) -> Result<(), &'static str> {
    match header(headers, HOST.as_str()) {
        Some(host) if host.eq_ignore_ascii_case(own) => Ok(()),
        Some(_) => Err("host not allowed"),
        None => Err("host missing"),
    }
}

pub fn check_origin(headers: &HeaderMap, allowed: &[String]) -> Result<(), &'static str> {
    match header(headers, ORIGIN.as_str()) {
        Some(origin) if allowed.iter().any(|a| a.eq_ignore_ascii_case(origin)) => Ok(()),
        Some(_) => Err("origin not allowed"),
        None => Err("origin missing"),
    }
}

pub fn check_fetch_site(headers: &HeaderMap) -> Result<(), &'static str> {
    match header(headers, "sec-fetch-site") {
        None | Some("same-origin") | Some("none") => Ok(()),
        _ => Err("cross-site fetch rejected"),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn headers(pairs: &[(&str, &str)]) -> HeaderMap {
        let mut map = HeaderMap::new();
        for (name, value) in pairs {
            map.append(
                axum::http::HeaderName::from_bytes(name.as_bytes()).unwrap(),
                axum::http::HeaderValue::from_str(value).unwrap(),
            );
        }
        map
    }

    #[test]
    fn the_session_cookie_is_http_only_and_same_site_strict() {
        assert_eq!(
            set_cookie("t"),
            format!("{SESSION_COOKIE}=t; Path=/; HttpOnly; SameSite=Strict")
        );
    }

    #[test]
    fn sessions_are_bounded_and_expire() {
        let store = SessionStore::new(2, Duration::from_secs(60));
        let (first, csrf) = store.issue();
        assert_eq!(store.csrf(&first), Some(csrf));
        store.issue();
        store.issue();
        assert_eq!(store.sessions().len(), 2);
        assert_eq!(store.csrf("unknown"), None);

        let expired = SessionStore::new(2, Duration::ZERO);
        let (token, _) = expired.issue();
        assert_eq!(expired.csrf(&token), None);
    }

    #[test]
    fn tokens_are_random_hex() {
        let (a, b) = (random_token(32), random_token(32));
        assert_eq!(a.len(), 64);
        assert!(a.bytes().all(|c| c.is_ascii_hexdigit()));
        assert_ne!(a, b);
    }

    #[test]
    fn only_the_exact_app_secret_passes() {
        let with = |value| headers(&[(APP_SECRET_HEADER, value)]);
        assert!(has_app_secret(&with("secret"), "secret"));
        assert!(!has_app_secret(&with("secreT"), "secret"));
        assert!(!has_app_secret(&with("secret1"), "secret"));
        assert!(!has_app_secret(&with(""), "secret"));
        assert!(!has_app_secret(&HeaderMap::new(), "secret"));
    }

    #[test]
    fn the_csrf_token_belongs_to_its_session() {
        let store = SessionStore::new(4, Duration::from_secs(60));
        let ((mine, csrf), (_, other_csrf)) = (store.issue(), store.issue());
        let cookie = format!("unrelated=1; {SESSION_COOKIE}={mine}");
        assert!(has_valid_session(&headers(&[("cookie", &cookie)]), &store));
        let request = |csrf: &str| headers(&[("cookie", &cookie), (CSRF_HEADER, csrf)]);
        assert!(has_csrf_token(&request(&csrf), &store));
        assert!(!has_csrf_token(&request(&other_csrf), &store));
        assert!(!has_csrf_token(&headers(&[("cookie", &cookie)]), &store));
        assert!(!has_csrf_token(&headers(&[(CSRF_HEADER, &csrf)]), &store));
    }

    #[test]
    fn host_origin_and_fetch_site_follow_their_allowlists() {
        let host = |value| headers(&[("host", value)]);
        assert!(check_host(&host("127.0.0.1:4000"), "127.0.0.1:4000").is_ok());
        assert!(check_host(&host("127.0.0.1:4001"), "127.0.0.1:4000").is_err());
        assert!(check_host(&host("localhost:4000"), "127.0.0.1:4000").is_err());
        assert!(check_host(&host("evil.example"), "127.0.0.1:4000").is_err());
        assert!(check_host(&HeaderMap::new(), "127.0.0.1:4000").is_err());

        let origins = ["http://127.0.0.1:4000".to_owned()];
        let origin = |value| headers(&[("origin", value)]);
        assert!(check_origin(&origin("http://127.0.0.1:4000"), &origins).is_ok());
        assert!(check_origin(&origin("https://127.0.0.1:4000"), &origins).is_err());
        assert!(check_origin(&origin("null"), &origins).is_err());
        assert!(check_origin(&HeaderMap::new(), &origins).is_err());

        let site = |value| headers(&[("sec-fetch-site", value)]);
        assert!(check_fetch_site(&HeaderMap::new()).is_ok());
        assert!(check_fetch_site(&site("same-origin")).is_ok());
        assert!(check_fetch_site(&site("none")).is_ok());
        assert!(check_fetch_site(&site("cross-site")).is_err());
        assert!(check_fetch_site(&site("same-site")).is_err());
    }
}
