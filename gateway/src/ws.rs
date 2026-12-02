//! WebSocket route `/ws/v1/gateway`: Hello and Welcome, Subscribe and Unsubscribe, Heartbeat and
//! Pong. Every binary message is exactly one `ClientMessage` or `ServerMessage`. A subscription is
//! one latest-value slot of the hub, so nothing is queued for a client.

use std::collections::HashMap;
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::Arc;
use std::time::Duration;

use axum::extract::ws::{CloseFrame, Message, WebSocket, WebSocketUpgrade};
use axum::extract::State;
use axum::http::{HeaderMap, StatusCode};
use axum::response::{IntoResponse, Response};
use prost::Message as _;
use tokio_stream::wrappers::WatchStream;
use tokio_stream::{StreamExt, StreamMap};

use crate::http::AppState;
use crate::hub::{CachedState, Slot};
use crate::proto::{
    client_message, server_message, AckReason, AckStatus, ClientMessage, ControlAck, ErrorCode,
    Heartbeat, ServerLimits, ServerMessage, StateWatermark, Subscribe, TopicId, Unsubscribe,
    Welcome, WelcomeStatus, WireError,
};
use crate::{session, topics, PROTOCOL_MAJOR, PROTOCOL_MINOR, SCHEMA_ID};

pub async fn upgrade(
    State(app): State<Arc<AppState>>,
    headers: HeaderMap,
    ws: WebSocketUpgrade,
) -> Response {
    if let Err(why) = session::check_origin(&headers, &app.allowed_origins) {
        return (StatusCode::FORBIDDEN, why).into_response();
    }
    if !session::has_valid_session(&headers, &app.sessions) {
        return (StatusCode::UNAUTHORIZED, "session required").into_response();
    }
    // Atomic reservation prevents a concurrent upgrade from exceeding max_clients.
    if !reserve_slot(&app.clients, app.cfg.max_clients) {
        return (StatusCode::SERVICE_UNAVAILABLE, "client limit").into_response();
    }
    // The slot belongs to the upgrade from here on: it is given back even if the upgrade fails.
    let slot = SlotGuard(app.clone());
    let size = app.cfg.max_client_frame_bytes;
    ws.max_message_size(size)
        .max_frame_size(size)
        .on_upgrade(move |socket| run(app, socket, slot))
}

/// Reserves one client slot below `limit` in one atomic step: two concurrent upgrades never both
/// take the last slot.
fn reserve_slot(clients: &AtomicUsize, limit: usize) -> bool {
    let mut n = clients.load(Ordering::Acquire);
    while n < limit {
        match clients.compare_exchange_weak(n, n + 1, Ordering::AcqRel, Ordering::Acquire) {
            Ok(_) => return true,
            Err(current) => n = current,
        }
    }
    false
}

struct SlotGuard(Arc<AppState>);

impl Drop for SlotGuard {
    fn drop(&mut self) {
        self.0.clients.fetch_sub(1, Ordering::AcqRel);
    }
}

/// The connection is over; nothing more can be sent on it.
struct Closed;

struct Client {
    app: Arc<AppState>,
    socket: WebSocket,
    id: String,
    streams: StreamMap<TopicId, WatchStream<Slot>>,
    /// Highest (generation, seq) handed to this client per topic, reported in the heartbeat.
    sent: HashMap<TopicId, (u64, u64)>,
    heartbeat_id: u64,
    pending: Option<u64>,
    missed: u32,
}

async fn run(app: Arc<AppState>, socket: WebSocket, _slot: SlotGuard) {
    let mut client = Client {
        app,
        socket,
        id: session::random_token(12),
        streams: StreamMap::new(),
        sent: HashMap::new(),
        heartbeat_id: 0,
        pending: None,
        missed: 0,
    };
    if client.handshake().await.is_ok() {
        tracing::info!(connection = %client.id, "client connected");
        // Every way out of the loop has already closed or lost the connection.
        let _ = client.serve().await;
        tracing::info!(connection = %client.id, "client disconnected");
    }
}

fn decode(message: &Message) -> Option<client_message::Msg> {
    match message {
        Message::Binary(bytes) => ClientMessage::decode(bytes.as_ref()).ok()?.msg,
        _ => None,
    }
}

impl Client {
    /// A client that stops reading must not hold a connection slot or memory: a send that does
    /// not complete within the liveness window closes the connection.
    fn send_timeout(&self) -> Duration {
        self.app.cfg.liveness_window()
    }

    async fn send(&mut self, msg: server_message::Msg) -> Result<(), Closed> {
        let frame = Message::Binary(ServerMessage { msg: Some(msg) }.encode_to_vec().into());
        match tokio::time::timeout(self.send_timeout(), self.socket.send(frame)).await {
            Ok(sent) => sent.map_err(|_| Closed),
            Err(_) => {
                tracing::warn!(connection = %self.id, "client stopped reading; connection closed");
                Err(Closed)
            }
        }
    }

    /// Bounded like every send: a client that stopped reading cannot hold the slot while closing.
    async fn close(&mut self, code: u16, why: &'static str) {
        let frame = Message::Close(Some(CloseFrame {
            code,
            reason: why.into(),
        }));
        // The connection ends either way; a close frame that cannot be delivered changes nothing.
        let _ = tokio::time::timeout(self.send_timeout(), self.socket.send(frame)).await;
    }

    async fn ack(
        &mut self,
        request_id: u32,
        topic: i32,
        outcome: Result<(), (AckReason, &'static str)>,
    ) -> Result<(), Closed> {
        let (status, reason, detail) = match outcome {
            Ok(()) => (AckStatus::Accepted, AckReason::Unspecified, ""),
            Err((reason, detail)) => (AckStatus::Rejected, reason, detail),
        };
        self.send(server_message::Msg::ControlAck(ControlAck {
            request_id,
            topic,
            status: status as i32,
            reason: reason as i32,
            detail: detail.to_owned(),
        }))
        .await
    }

    async fn error(
        &mut self,
        topic: Option<TopicId>,
        code: ErrorCode,
        detail: &str,
    ) -> Result<(), Closed> {
        self.send(server_message::Msg::Error(WireError {
            topic: topic.map_or(0, |t| t as i32),
            request_id: None,
            code: code as i32,
            retryable: false,
            message: detail.to_owned(),
        }))
        .await
    }

    async fn protocol_violation(&mut self, detail: &str) -> Result<(), Closed> {
        self.error(None, ErrorCode::ProtocolViolation, detail)
            .await?;
        self.close(1002, "protocol violation").await;
        Err(Closed)
    }

    async fn handshake(&mut self) -> Result<(), Closed> {
        let timeout = Duration::from_millis(self.app.cfg.handshake_timeout_ms);
        let incoming = tokio::time::timeout(timeout, self.socket.recv())
            .await
            .map_err(|_| Closed)?
            .ok_or(Closed)?
            .map_err(|_| Closed)?;
        let Some(client_message::Msg::Hello(hello)) = decode(&incoming) else {
            self.close(1002, "expected Hello").await;
            return Err(Closed);
        };
        // The major version decides compatibility. Within a major only additive fields exist, so a
        // different schema_id is diagnostic and never blocks.
        let accepted = hello.protocol_major == PROTOCOL_MAJOR;
        if accepted && hello.schema_id != SCHEMA_ID {
            tracing::info!(
                connection = %self.id,
                client_minor = hello.protocol_minor,
                client_schema = %hello.schema_id,
                "compatible schema skew"
            );
        }
        let cfg = &self.app.cfg;
        let welcome = Welcome {
            status: if accepted {
                WelcomeStatus::Accepted
            } else {
                WelcomeStatus::RejectedMajor
            } as i32,
            protocol_major: PROTOCOL_MAJOR,
            protocol_minor: PROTOCOL_MINOR,
            schema_id: SCHEMA_ID.to_owned(),
            connection_id: self.id.clone(),
            server_time_unix_ns: crate::unix_ns_now(),
            limits: Some(ServerLimits {
                max_state_full_bytes: cfg.max_state_full_bytes,
                heartbeat_interval_ms: cfg.heartbeat_interval_ms,
                stale_after_missed_heartbeats: cfg.stale_after_missed_heartbeats,
                unsubscribe_grace_ms: cfg.unsubscribe_grace_ms,
                // A limit of EVENT topics, which this gateway does not serve: left unset, the
                // client keeps its own default.
                max_catchup_retries: 0,
            }),
            topics: topics::descriptors(),
            reject_reason: if accepted { "" } else { "major mismatch" }.to_owned(),
        };
        self.send(server_message::Msg::Welcome(welcome)).await?;
        if !accepted {
            self.close(1002, "handshake rejected").await;
            return Err(Closed);
        }
        Ok(())
    }

    async fn serve(&mut self) -> Result<(), Closed> {
        let mut shutdown = self.app.shutdown.clone();
        let mut timer = tokio::time::interval(self.app.cfg.heartbeat_interval());
        timer.set_missed_tick_behavior(tokio::time::MissedTickBehavior::Delay);
        timer.tick().await;
        loop {
            tokio::select! {
                incoming = self.socket.recv() => {
                    let message = incoming.ok_or(Closed)?.map_err(|_| Closed)?;
                    self.on_message(message).await?;
                }
                Some((topic, slot)) = self.streams.next(), if !self.streams.is_empty() => {
                    if let Some(state) = slot {
                        self.push(topic, &state).await?;
                    }
                }
                _ = timer.tick() => self.heartbeat().await?,
                () = crate::shutdown_requested(&mut shutdown) => {
                    self.close(1001, "gateway shutting down").await;
                    return Ok(());
                }
            }
        }
    }

    /// The newest value of a subscribed topic, or the topic error that stands for it.
    async fn push(&mut self, topic: TopicId, state: &CachedState) -> Result<(), Closed> {
        if state.too_large {
            return self
                .error(
                    Some(topic),
                    ErrorCode::FrameTooLarge,
                    "state too large; the subscription stays and the next valid state restores the topic",
                )
                .await;
        }
        self.send(server_message::Msg::StateFull(state.to_frame()))
            .await?;
        self.sent.insert(topic, (state.generation, state.seq));
        Ok(())
    }

    async fn heartbeat(&mut self) -> Result<(), Closed> {
        if self.pending.is_some() {
            self.missed += 1;
            if self.missed >= self.app.cfg.stale_after_missed_heartbeats {
                self.close(1001, "pong timeout").await;
                return Err(Closed);
            }
        }
        self.heartbeat_id += 1;
        let state_watermarks = self
            .sent
            .iter()
            .map(|(topic, (generation, seq))| StateWatermark {
                topic: *topic as i32,
                generation: *generation,
                highest_seq_sent: *seq,
            })
            .collect();
        self.send(server_message::Msg::Heartbeat(Heartbeat {
            heartbeat_id: self.heartbeat_id,
            server_time_unix_ns: crate::unix_ns_now(),
            state_watermarks,
        }))
        .await?;
        self.pending = Some(self.heartbeat_id);
        Ok(())
    }

    async fn on_message(&mut self, message: Message) -> Result<(), Closed> {
        match message {
            Message::Close(_) => return Err(Closed),
            Message::Ping(_) | Message::Pong(_) => return Ok(()),
            _ => {}
        }
        match decode(&message) {
            Some(client_message::Msg::Subscribe(s)) => self.subscribe(s).await,
            Some(client_message::Msg::Unsubscribe(u)) => self.unsubscribe(u).await,
            Some(client_message::Msg::Pong(pong)) => {
                if self.pending == Some(pong.heartbeat_id) {
                    self.pending = None;
                    self.missed = 0;
                }
                Ok(())
            }
            Some(client_message::Msg::Hello(_)) => self.protocol_violation("duplicate Hello").await,
            None => self.protocol_violation("invalid frame").await,
        }
    }

    async fn subscribe(&mut self, s: Subscribe) -> Result<(), Closed> {
        let Some(spec) = topics::spec_from_wire(s.topic) else {
            let unknown = Err((AckReason::UnknownTopic, ""));
            return self.ack(s.request_id, s.topic, unknown).await;
        };
        // The hub keeps a value for STATE topics only.
        let Some(slot) = self.app.hub.subscribe(spec.id) else {
            let unavailable = Err((AckReason::TopicUnavailable, "not a STATE topic"));
            return self.ack(s.request_id, s.topic, unavailable).await;
        };
        if s.cursor.is_some() {
            let cursor = Err((AckReason::InvalidCursorForState, ""));
            return self.ack(s.request_id, s.topic, cursor).await;
        }
        self.ack(s.request_id, s.topic, Ok(())).await?;
        // The stream yields the current value at once and every newer one after it.
        self.streams.insert(spec.id, WatchStream::new(slot));
        Ok(())
    }

    async fn unsubscribe(&mut self, u: Unsubscribe) -> Result<(), Closed> {
        let Some(spec) = topics::spec_from_wire(u.topic) else {
            let unknown = Err((AckReason::UnknownTopic, ""));
            return self.ack(u.request_id, u.topic, unknown).await;
        };
        if self.streams.remove(&spec.id).is_none() {
            let not_subscribed = Err((AckReason::NotSubscribed, ""));
            return self.ack(u.request_id, u.topic, not_subscribed).await;
        }
        self.sent.remove(&spec.id);
        self.ack(u.request_id, u.topic, Ok(())).await
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// The client limit holds under concurrency: of many racing reservations exactly `limit`
    /// win, and a released slot can be taken again.
    #[test]
    fn client_slots_never_exceed_the_limit() {
        let clients = Arc::new(AtomicUsize::new(0));
        let threads: Vec<_> = (0..16)
            .map(|_| {
                let c = clients.clone();
                std::thread::spawn(move || (0..100).filter(|_| reserve_slot(&c, 7)).count())
            })
            .collect();
        let won: usize = threads.into_iter().map(|t| t.join().unwrap()).sum();
        assert_eq!((won, clients.load(Ordering::Acquire)), (7, 7));
        assert!(!reserve_slot(&clients, 7));
        clients.fetch_sub(1, Ordering::AcqRel);
        assert!(reserve_slot(&clients, 7));
        assert!(!reserve_slot(&AtomicUsize::new(0), 0));
    }
}
