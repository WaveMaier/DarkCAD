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
use tracing::warn;

use crate::darkcad::{AllowedAction, ALLOWED_ACTIONS, COMMAND};
use crate::http::{AppState, PROTOBUF};
use crate::proto::{CommandRejectReason, CommandRequest, CommandResponse, CommandStatus};
use crate::{core, http};

pub async fn command(
    State(app): State<Arc<AppState>>,
    headers: HeaderMap,
    body: Bytes,
) -> Response {
    if let Err(refused) = http::guard_change(&app, &headers) {
        return refused;
    }
    let content_type = headers.get(CONTENT_TYPE).and_then(|v| v.to_str().ok());
    if !content_type.is_some_and(|ct| ct.eq_ignore_ascii_case(PROTOBUF)) {
        return (StatusCode::UNSUPPORTED_MEDIA_TYPE, "protobuf required").into_response();
    }
    let Ok(request) = CommandRequest::decode(body.clone()) else {
        return (StatusCode::BAD_REQUEST, "invalid command").into_response();
    };
    let window = Duration::from_millis(app.cfg.command_time_window_ms);
    let response = match admitted(&request, crate::unix_ns_now(), window) {
        Ok(action) => pass_on(&app, &request, action, &body).await,
        Err(refused) => refused.encode_to_vec(),
    };
    (
        [(CONTENT_TYPE, PROTOBUF), (CACHE_CONTROL, "no-store")],
        response,
    )
        .into_response()
}

/// The action of a well-formed command received at `now_unix_ns`, or the answer that refuses it.
fn admitted(
    request: &CommandRequest,
    now_unix_ns: i64,
    window: Duration,
) -> Result<AllowedAction, CommandResponse> {
    let distance = i128::from(request.issued_at_unix_ns) - i128::from(now_unix_ns);
    if distance.unsigned_abs() > window.as_nanos() {
        return Err(rejected(
            request,
            CommandRejectReason::InvalidParams,
            "Zeitstempel des Befehls liegt außerhalb des erlaubten Zeitfensters",
        ));
    }
    allowed_action(&request.action).ok_or_else(|| {
        rejected(
            request,
            CommandRejectReason::Forbidden,
            "Aktion nicht erlaubt",
        )
    })
}

/// Passes an allowed command on to the core as its fixed call and returns the core's answer.
/// The gateway reads neither the parameters nor the answer; it only makes sure there is one.
async fn pass_on(
    app: &AppState,
    request: &CommandRequest,
    action: AllowedAction,
    body: &Bytes,
) -> Vec<u8> {
    let mut input = Vec::with_capacity(body.len() + app.cfg.app_secret.len() + 1);
    if action.with_secret {
        input.extend_from_slice(app.cfg.app_secret.as_bytes());
        input.push(b'\n');
    }
    input.extend_from_slice(body);
    match core::call(&app.cfg, &[COMMAND, &request.action], input).await {
        Ok(answer)
            if answer.code == Some(0)
                && CommandResponse::decode(answer.stdout.as_slice()).is_ok() =>
        {
            answer.stdout
        }
        Ok(answer) => {
            warn!(action = %request.action, code = ?answer.code, stderr = %answer.stderr, "command failed in the core");
            unavailable(request)
        }
        Err(e) => {
            warn!(action = %request.action, error = %e, "command did not reach the core");
            unavailable(request)
        }
    }
}

fn unavailable(request: &CommandRequest) -> Vec<u8> {
    rejected(
        request,
        CommandRejectReason::EngineUnavailable,
        "Der Kern hat nicht geantwortet. Ob der Befehl ausgeführt wurde, zeigt der neue Stand.",
    )
    .encode_to_vec()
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
    fn an_action_outside_the_allowlist_is_forbidden() {
        let allowed = ALLOWED_ACTIONS[0].0;
        assert!(admitted(&request(allowed, NOW), NOW, WINDOW).is_ok());
        let nearly = format!("{allowed} ");
        for action in ["rule.add", "", "anything", nearly.as_str()] {
            let response = admitted(&request(action, NOW), NOW, WINDOW).unwrap_err();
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
        let reason = |issued| {
            admitted(&request("rule.add", issued), NOW, WINDOW)
                .unwrap_err()
                .reject_reason
        };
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
