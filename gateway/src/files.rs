//! File routes `GET` and `POST /api/v1/file`. A file is never named by a path: only by project,
//! revision, area and file name. The core resolves these and refuses everything that is not a
//! plain file in that folder of the project.

use std::sync::Arc;

use axum::body::Bytes;
use axum::extract::{RawQuery, State};
use axum::http::header::{CACHE_CONTROL, CONTENT_SECURITY_POLICY, CONTENT_TYPE, X_FRAME_OPTIONS};
use axum::http::{HeaderMap, StatusCode};
use axum::response::{IntoResponse, Response};
use tracing::warn;

use crate::darkcad::{ADD_FILE, FILE, FILE_AREAS, REFUSED};
use crate::http::{AppState, PROTOBUF};
use crate::{core, http, session};

/// One file of a project as the query string of the route names it.
struct FileRef {
    project: String,
    revision: String,
    area: String,
    name: String,
    request_id: String,
}

impl FileRef {
    /// `None` if project or revision are not plain numbers or the name is missing.
    fn from_query(query: Option<&str>) -> Option<Self> {
        let value = |name| param(query.unwrap_or(""), name).unwrap_or_default();
        let file = Self {
            project: value("project"),
            revision: value("revision"),
            area: value("area"),
            name: value("name"),
            request_id: value("request_id"),
        };
        let numbers = [&file.project, &file.revision]
            .iter()
            .all(|n| !n.is_empty() && n.len() <= 9 && n.bytes().all(|b| b.is_ascii_digit()));
        (numbers && !file.name.is_empty()).then_some(file)
    }
}

/// The value of one parameter of a query string, decoded.
fn param(query: &str, name: &str) -> Option<String> {
    let raw = query
        .split('&')
        .filter_map(|pair| pair.split_once('='))
        .find_map(|(key, value)| (key == name).then_some(value))?;
    let mut bytes = Vec::with_capacity(raw.len());
    let mut rest = raw.bytes();
    while let Some(byte) = rest.next() {
        match byte {
            b'+' => bytes.push(b' '),
            b'%' => {
                let hex = [rest.next()?, rest.next()?];
                let hex = std::str::from_utf8(&hex).ok()?;
                bytes.push(u8::from_str_radix(hex, 16).ok()?);
            }
            other => bytes.push(other),
        }
    }
    String::from_utf8(bytes).ok()
}

/// The content type the preview needs. Everything else is plain bytes.
fn content_type(name: &str) -> &'static str {
    let extension = name.rsplit('.').next().unwrap_or("").to_ascii_lowercase();
    match extension.as_str() {
        "pdf" => "application/pdf",
        "png" => "image/png",
        "jpg" | "jpeg" => "image/jpeg",
        "gif" => "image/gif",
        "webp" => "image/webp",
        "dxf" | "txt" | "md" => "text/plain; charset=utf-8",
        _ => "application/octet-stream",
    }
}

/// `GET /api/v1/file?project=&revision=&area=&name=`: the content of one file, for the preview.
pub async fn read(
    State(app): State<Arc<AppState>>,
    headers: HeaderMap,
    RawQuery(query): RawQuery,
) -> Response {
    if !session::has_valid_session(&headers, &app.sessions) {
        return (StatusCode::UNAUTHORIZED, "session required").into_response();
    }
    if let Err(why) = session::check_fetch_site(&headers) {
        return (StatusCode::FORBIDDEN, why).into_response();
    }
    let Some(file) = FileRef::from_query(query.as_deref()) else {
        return (
            StatusCode::BAD_REQUEST,
            "project, revision and name required",
        )
            .into_response();
    };
    if !FILE_AREAS.contains(&file.area.as_str()) {
        return (StatusCode::BAD_REQUEST, "unknown area").into_response();
    }
    // After `--` every value is a value, also a name that starts with a dash.
    let line = [
        FILE,
        "--",
        &file.project,
        &file.revision,
        &file.area,
        &file.name,
    ];
    match core::call(&app.cfg, &line, Vec::new()).await {
        Ok(answer) if answer.code == Some(0) => (
            [
                (CONTENT_TYPE, content_type(&file.name)),
                (CACHE_CONTROL, "no-store"),
                // The page itself shows a PDF in a frame; nobody else may frame it, and
                // nothing in a file runs as a script.
                (X_FRAME_OPTIONS, "SAMEORIGIN"),
                (
                    CONTENT_SECURITY_POLICY,
                    "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'self'",
                ),
            ],
            answer.stdout,
        )
            .into_response(),
        Ok(answer) if answer.code == Some(REFUSED) => {
            (StatusCode::NOT_FOUND, answer.stderr).into_response()
        }
        other => {
            warn!(failed = ?other.err(), "file not read from the core");
            (StatusCode::BAD_GATEWAY, "the core did not answer").into_response()
        }
    }
}

/// `POST /api/v1/file?project=&revision=&name=&request_id=`: the body becomes a file in the
/// inputs of the project. The answer is a `CommandResponse`.
pub async fn add(
    State(app): State<Arc<AppState>>,
    headers: HeaderMap,
    RawQuery(query): RawQuery,
    body: Bytes,
) -> Response {
    if let Err(refused) = http::guard_change(&app, &headers) {
        return refused;
    }
    let Some(file) = FileRef::from_query(query.as_deref()) else {
        return (
            StatusCode::BAD_REQUEST,
            "project, revision and name required",
        )
            .into_response();
    };
    let line = [
        ADD_FILE,
        "--",
        &file.project,
        &file.revision,
        &file.name,
        &file.request_id,
    ];
    match core::call(&app.cfg, &line, body.to_vec()).await {
        Ok(answer) if answer.code == Some(0) => (
            [(CONTENT_TYPE, PROTOBUF), (CACHE_CONTROL, "no-store")],
            answer.stdout,
        )
            .into_response(),
        other => {
            warn!(failed = ?other.err(), "file not added by the core");
            (StatusCode::BAD_GATEWAY, "the core did not answer").into_response()
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_file_is_named_by_numbers_and_a_decoded_name() {
        let query = "project=7&revision=2&area=outputs&name=7_Haube%20links_Rev2.0+neu.step";
        let file = FileRef::from_query(Some(query)).unwrap();
        assert_eq!((file.project.as_str(), file.revision.as_str()), ("7", "2"));
        assert_eq!(file.name, "7_Haube links_Rev2.0 neu.step");
        for bad in [
            "project=x&revision=1&name=a",
            "project=1&revision=-1&name=a",
            "project=1&revision=1",
            "project=1&revision=1&name=%zz",
            "",
        ] {
            assert!(FileRef::from_query(Some(bad)).is_none(), "{bad}");
        }
    }
}
