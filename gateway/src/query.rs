//! Query inlet `POST /api/v1/query`: body the product's `QueryRequest`, answer its
//! `QueryResponse`, both `application/x-protobuf`. A query reads one page of a list
//! from the core. The interface sends one only when it is operated or a topic names a new
//! version, never on a timer.

use std::sync::Arc;

use axum::body::Bytes;
use axum::extract::State;
use axum::http::header::{CACHE_CONTROL, CONTENT_TYPE};
use axum::http::{HeaderMap, StatusCode};
use axum::response::{IntoResponse, Response};
use tracing::warn;

use crate::darkcad::QUERY;
use crate::http::{AppState, PROTOBUF};
use crate::{core, http};

pub async fn query(State(app): State<Arc<AppState>>, headers: HeaderMap, body: Bytes) -> Response {
    if let Err(refused) = http::guard_change(&app, &headers) {
        return refused;
    }
    match core::call(&app.cfg, &[QUERY], body.to_vec()).await {
        Ok(answer) if answer.code == Some(0) => (
            [(CONTENT_TYPE, PROTOBUF), (CACHE_CONTROL, "no-store")],
            answer.stdout,
        )
            .into_response(),
        Ok(answer) => {
            warn!(code = ?answer.code, stderr = %answer.stderr, "query failed in the core");
            (StatusCode::BAD_GATEWAY, "the core did not answer").into_response()
        }
        Err(e) => {
            warn!(error = %e, "query did not reach the core");
            (StatusCode::BAD_GATEWAY, "the core did not answer").into_response()
        }
    }
}
