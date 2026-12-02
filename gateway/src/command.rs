//! Command inlet `POST /api/v1/command`: body `CommandRequest`, answer `CommandResponse`, both
//! `application/x-protobuf`. The gateway decides nothing about the domain; it refuses what may
//! not reach the core: a request without session, origin or CSRF token, a command outside the
//! time window and an action that is not on the allowlist.

use std::sync::Arc;
use std::time::Duration;

use axum::body::Bytes;
use axum::extract::State;
use axum::http::header::{CACHE_CONTROL, CONTENT_TYPE};
use axum::http::{HeaderMap, StatusCode};
use axum::response::{IntoResponse, Response};
use prost::Message;

use crate::darkcad::{AllowedAction, ALLOWED_ACTIONS};
use crate::http::AppState;
use crate::proto::{CommandRejectReason, CommandRequest, CommandResponse, CommandStatus};
use crate::session;

const PROTOBUF: &str = "application/x-protobuf";

pub async fn command(
    State(app): State<Arc<AppState>>,
    headers: HeaderMap,
    body: Bytes,
) -> Response {
    if !session::has_valid_session(&headers, &app.sessions) {
        return (StatusCode::UNAUTHORIZED, "session required").into_response();
    }
    if let Err(why) = session::check_origin(&headers, &app.allowed_origins) {
        return (StatusCode::FORBIDDEN, why).into_response();
    }
    if !session::has_csrf_token(&headers, &app.sessions) {
        return (StatusCode::FORBIDDEN, "csrf token rejected").into_response();
    }
    let content_type = headers.get(CONTENT_TYPE).and_then(|v| v.to_str().ok());
    if !content_type.is_some_and(|ct| ct.eq_ignore_ascii_case(PROTOBUF)) {
        return (StatusCode::UNSUPPORTED_MEDIA_TYPE, "protobuf required").into_response();
    }
    let Ok(request) = CommandRequest::decode(body) else {
        return (StatusCode::BAD_REQUEST, "invalid command").into_response();
    };
    let window = Duration::from_millis(app.cfg.command_time_window_ms);
    let response = answer(&request, crate::unix_ns_now(), window);
    (
        [(CONTENT_TYPE, PROTOBUF), (CACHE_CONTROL, "no-store")],
        response.encode_to_vec(),
    )
        .into_response()
}

/// The answer to a well-formed command received at `now_unix_ns`.
fn answer(request: &CommandRequest, now_unix_ns: i64, window: Duration) -> CommandResponse {
    let distance = i128::from(request.issued_at_unix_ns) - i128::from(now_unix_ns);
    if distance.unsigned_abs() > window.as_nanos() {
        return rejected(
            request,
            CommandRejectReason::InvalidParams,
            "Zeitstempel des Befehls liegt außerhalb des erlaubten Zeitfensters",
        );
    }
    let Some(action) = allowed_action(&request.action) else {
        return rejected(
            request,
            CommandRejectReason::Forbidden,
            "Aktion nicht erlaubt",
        );
    };
    // An allowed action is passed on to the core with fixed arguments. No action exists yet, so
    // no value can arrive here; the first one has to be handled at this place.
    match action {}
}

fn allowed_action(name: &str) -> Option<AllowedAction> {
    ALLOWED_ACTIONS
        .iter()
        .find(|(allowed, _)| *allowed == name)
        .map(|(_, action)| *action)
}

fn rejected(
    request: &CommandRequest,
    reason: CommandRejectReason,
    detail: &str,
) -> CommandResponse {
    CommandResponse {
        status: CommandStatus::Rejected as i32,
        request_id: request.request_id.clone(),
        reject_reason: reason as i32,
        detail: detail.to_owned(),
        ..CommandResponse::default()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const NOW: i64 = 1_800_000_000_000_000_000;
    const WINDOW: Duration = Duration::from_secs(30);

    fn request(action: &str, issued_at_unix_ns: i64) -> CommandRequest {
        CommandRequest {
            request_id: "5f0c2c0e-6f0b-4d53-9d0f-0d6a3a8f2b11".to_owned(),
            action: action.to_owned(),
            issued_at_unix_ns,
            ..CommandRequest::default()
        }
    }

    #[test]
    fn every_action_is_forbidden() {
        for action in ["rule.add", "", "anything"] {
            let response = answer(&request(action, NOW), NOW, WINDOW);
            assert_eq!(response.status, CommandStatus::Rejected as i32);
            assert_eq!(
                response.reject_reason,
                CommandRejectReason::Forbidden as i32
            );
            assert_eq!(response.detail, "Aktion nicht erlaubt");
            assert_eq!(response.request_id, "5f0c2c0e-6f0b-4d53-9d0f-0d6a3a8f2b11");
            assert!(response.command_id.is_empty() && response.persisted.is_none());
        }
    }

    #[test]
    fn a_command_outside_the_time_window_is_refused_before_the_allowlist() {
        let window_ns = i64::try_from(WINDOW.as_nanos()).unwrap();
        let reason = |issued| answer(&request("rule.add", issued), NOW, WINDOW).reject_reason;
        let (inside, outside) = (
            CommandRejectReason::Forbidden as i32,
            CommandRejectReason::InvalidParams as i32,
        );
        assert_eq!(reason(NOW - window_ns), inside);
        assert_eq!(reason(NOW + window_ns), inside);
        assert_eq!(reason(NOW - window_ns - 1), outside);
        assert_eq!(reason(NOW + window_ns + 1), outside);
        assert_eq!(reason(0), outside);
        assert_eq!(reason(i64::MIN), outside);
        assert_eq!(reason(i64::MAX), outside);
    }
}
