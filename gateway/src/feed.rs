//! Feed from the background service.
//!
//! The gateway starts the service as a child process and reads `EngineFrame` messages from its
//! stdout: a 4-byte big-endian length, then the encoded frame. The first frame is an
//! `EngineHello` (project, schema id, source id, generation, topics). After it come `StateFull`
//! frames that carry the Hello's source id and exact generation with seq > 0 and quality OK, or a
//! `StateTooLarge` notice instead of a payload beyond the limit. No frame is longer than the
//! largest valid state frame of its source. A frame that breaks this contract ends the run.
//!
//! The service sends a state only when it changes. A running, silent service is healthy: there is
//! no bound on the time between two frames. Its topics become SOURCE_DETACHED only when the
//! process exits, its stream ends or a frame breaks the contract.
//!
//! The gateway never writes to the service. It keeps the service's stdin open; closing it is the
//! signal to exit. A lost service is started again with a growing delay, until it failed too
//! often within a short time.

use std::collections::{HashSet, VecDeque};
use std::process::{ExitStatus, Stdio};
use std::sync::Arc;
use std::time::{Duration, Instant};

use bytes::Bytes;
use prost::Message;
use sha2::{Digest, Sha256};
use thiserror::Error;
use tokio::io::{AsyncRead, AsyncReadExt};
use tokio::process::{Child, ChildStdin, Command};
use tokio::sync::watch;
use tokio::task::JoinHandle;
use tracing::{error, info, warn};

use crate::config::{self, GatewayConfig};
use crate::darkcad::{PROJECT, SECRET_FINGERPRINT_ENV};
use crate::hub::{PublishError, PublishOutcome, StateHub, StateUpdate};
use crate::proto::{engine_frame, EngineFrame, EngineHello, StateFull, StateQuality, TopicId};
use crate::{shutdown_requested, topics, SCHEMA_ID};

/// Envelope reserve of the feed contract (engine_feed.proto): no frame exceeds
/// `max_state_full_bytes` plus this many bytes.
const ENVELOPE_RESERVE: usize = 4096;

/// Why a run of the service ended. The text reaches the user when the gateway stops restarting
/// the service, hence German.
#[derive(Debug, Error)]
enum Lost {
    #[error("Start fehlgeschlagen: {0}")]
    Start(std::io::Error),
    #[error("Prozess beendet")]
    Exited,
    #[error("Datenstrom beendet")]
    StreamEnded,
    #[error("kein Hello innerhalb von {0:?}")]
    NoHello(Duration),
    #[error("Lesefehler: {0}")]
    Read(std::io::Error),
    #[error("Vertragsverletzung: {0}")]
    Violation(String),
}

/// The SHA-256 of the app secret as lower-case hex: what the service gets instead of the secret.
fn fingerprint(secret: &str) -> String {
    Sha256::digest(secret.as_bytes())
        .iter()
        .map(|byte| format!("{byte:02x}"))
        .collect()
}

fn violation(what: impl Into<String>) -> Lost {
    Lost::Violation(what.into())
}

/// What the service announced in its Hello. Every later frame has to match it.
struct Source {
    id: Arc<str>,
    generation: u64,
    topics: HashSet<TopicId>,
    /// The exact largest valid frame of this source.
    max_frame: usize,
}

impl Source {
    /// The update of one state frame, if the frame carries the identity of the Hello.
    fn update(
        &self,
        topic: i32,
        source_id: &str,
        generation: u64,
        seq: u64,
        source_timestamp_unix_ns: i64,
        payload: Bytes,
    ) -> Result<StateUpdate, Lost> {
        let topic = TopicId::try_from(topic)
            .ok()
            .filter(|topic| self.topics.contains(topic))
            .ok_or_else(|| violation("Zustand für ein Thema, das im Hello fehlt"))?;
        if source_id != &*self.id || generation != self.generation || seq == 0 {
            return Err(violation(
                "Zustand passt nicht zum Hello: Quelle, Generation oder Folge",
            ));
        }
        Ok(StateUpdate {
            topic,
            generation,
            seq,
            source_timestamp_unix_ns,
            source_id: self.id.clone(),
            payload,
        })
    }
}

/// The exact largest valid state frame of one source: a `StateFull` with `max_payload` bytes,
/// every other field at its longest encoding (u64::MAX, i64::MIN, the highest topic number) and
/// the source id of its Hello.
fn max_state_frame(max_payload: usize, source_id: &str) -> usize {
    EngineFrame {
        msg: Some(engine_frame::Msg::State(StateFull {
            topic: topics::state_topics()
                .map(|t| t.id as i32)
                .max()
                .unwrap_or(0),
            generation: u64::MAX,
            seq: u64::MAX,
            source_timestamp_unix_ns: i64::MIN,
            quality: StateQuality::Ok as i32,
            source_id: source_id.to_owned(),
            payload: Bytes::from(vec![0u8; max_payload]),
        })),
    }
    .encoded_len()
}

/// The next frame of the stream; `None` when the stream ended between two frames.
async fn next_frame<R: AsyncRead + Unpin>(
    reader: &mut R,
    max: usize,
) -> Result<Option<EngineFrame>, Lost> {
    let mut prefix = [0u8; 4];
    if reader.read(&mut prefix[..1]).await.map_err(Lost::Read)? == 0 {
        return Ok(None);
    }
    reader
        .read_exact(&mut prefix[1..])
        .await
        .map_err(Lost::Read)?;
    let size = u32::from_be_bytes(prefix) as usize;
    if size == 0 || size > max {
        return Err(violation(format!(
            "Rahmen mit {size} Byte, erlaubt sind 1 bis {max}"
        )));
    }
    let mut frame = vec![0u8; size];
    reader.read_exact(&mut frame).await.map_err(Lost::Read)?;
    EngineFrame::decode(Bytes::from(frame))
        .map(Some)
        .map_err(|e| violation(format!("Rahmen nicht lesbar: {e}")))
}

/// Makes sure the service is gone: its closed stdin asks it to exit, after the grace it is killed.
async fn stop(mut child: Child, stdin: Option<ChildStdin>, grace: Duration) -> Option<ExitStatus> {
    drop(stdin);
    match tokio::time::timeout(grace, child.wait()).await {
        Ok(Ok(status)) => return Some(status),
        Ok(Err(e)) => warn!(error = %e, "waiting for the background service failed"),
        Err(_) => warn!(?grace, "background service ignored its closed stdin"),
    }
    if let Err(e) = child.kill().await {
        error!(error = %e, "background service could not be killed");
    }
    child.try_wait().ok().flatten()
}

/// Process creation flag of Windows: the new console program gets no console window.
#[cfg(windows)]
const CREATE_NO_WINDOW: u32 = 0x0800_0000;

struct Feed {
    cfg: GatewayConfig,
    hub: Arc<StateHub>,
    /// The topics the service may announce and publish: the STATE topics of its project.
    owned: Vec<TopicId>,
}

/// Starts the service and keeps it running until `shutdown` turns true. `give_up` receives the
/// reason once the service is not restarted any more.
pub fn spawn(
    cfg: GatewayConfig,
    hub: Arc<StateHub>,
    shutdown: watch::Receiver<bool>,
    give_up: watch::Sender<Option<String>>,
) -> JoinHandle<()> {
    let owned = topics::state_topics()
        .filter(|t| t.project == PROJECT)
        .map(|t| t.id)
        .collect();
    tokio::spawn(Feed { cfg, hub, owned }.supervise(shutdown, give_up))
}

impl Feed {
    fn max_payload(&self) -> usize {
        self.cfg.max_state_full_bytes as usize
    }

    /// The largest frame the contract allows for any source.
    fn contract_max_frame(&self) -> usize {
        self.max_payload().saturating_add(ENVELOPE_RESERVE)
    }

    async fn supervise(
        self,
        mut shutdown: watch::Receiver<bool>,
        give_up: watch::Sender<Option<String>>,
    ) {
        let window = Duration::from_millis(self.cfg.service_failure_window_ms);
        let backoff = Duration::from_millis(self.cfg.service_restart_backoff_ms);
        let mut failures: VecDeque<Instant> = VecDeque::new();
        loop {
            let Some(reason) = self.run(&mut shutdown).await else {
                return;
            };
            let now = Instant::now();
            failures.push_back(now);
            while failures
                .front()
                .is_some_and(|at| now.duration_since(*at) > window)
            {
                failures.pop_front();
            }
            if failures.len() >= self.cfg.service_max_failures {
                let reason = format!(
                    "Der Hintergrunddienst ist {}-mal innerhalb von {window:?} ausgefallen und \
                     wird nicht mehr neu gestartet. Letzter Grund: {reason}",
                    failures.len()
                );
                error!(%reason, "background service is not restarted any more");
                give_up.send_replace(Some(reason));
                return;
            }
            let delay = backoff.saturating_mul(u32::try_from(failures.len()).unwrap_or(u32::MAX));
            warn!(%reason, restart_in = ?delay, "background service lost");
            tokio::select! {
                () = tokio::time::sleep(delay) => {}
                () = shutdown_requested(&mut shutdown) => return,
            }
        }
    }

    fn command(&self) -> Command {
        let mut command = Command::new(&self.cfg.service_program);
        command
            .args(&self.cfg.service_args)
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::inherit())
            // The app secret is for the app window alone; the service never sees it. It gets
            // the fingerprint, so the core can tell a command of the running app.
            .env_remove(config::app_secret_var())
            .env(SECRET_FINGERPRINT_ENV, fingerprint(&self.cfg.app_secret))
            // The last resort if the gateway's tasks are dropped without a shutdown.
            .kill_on_drop(true);
        // The service is a console program. Started from an app without a console, Windows
        // would open a console window for it.
        #[cfg(windows)]
        command.creation_flags(CREATE_NO_WINDOW);
        command
    }

    /// One run of the service: start it, feed the hub until the run ends, make sure the process
    /// is gone. Returns why the run ended, or `None` when the gateway shuts down.
    async fn run(&self, shutdown: &mut watch::Receiver<bool>) -> Option<String> {
        let mut child = match self.command().spawn() {
            Ok(child) => child,
            Err(e) => return Some(Lost::Start(e).to_string()),
        };
        info!(program = %self.cfg.service_program.display(), "background service started");
        // Held open for the whole run: the service takes its closing as the signal to exit.
        let stdin = child.stdin.take();
        let lost = match child.stdout.take() {
            // Frames the service wrote before it exited are still applied: reading comes before
            // the exit. The exit alone ends the run if something else keeps the stream open.
            Some(mut stdout) => tokio::select! {
                biased;
                () = shutdown_requested(shutdown) => None,
                read = self.consume(&mut stdout) => Some(read.err().unwrap_or(Lost::StreamEnded)),
                _ = child.wait() => Some(Lost::Exited),
            },
            None => Some(Lost::Start(std::io::Error::other("stdout is not captured"))),
        };
        if lost.is_some() {
            // A lost source shows at once: subscribers keep the last value, marked as not
            // current. A shutdown marks nothing: the subscribers lose their connection instead.
            let detached = self.hub.mark_detached(&self.owned);
            info!(detached_topics = detached, "background service detached");
        }
        let grace = Duration::from_millis(self.cfg.service_shutdown_grace_ms);
        let status = stop(child, stdin, grace).await.map_or_else(
            || "exit status unknown".to_owned(),
            |status| status.to_string(),
        );
        info!(%status, "background service stopped");
        lost.map(|lost| format!("{lost} ({status})"))
    }

    /// Reads the feed of one run: the Hello, then frames until the stream ends (`Ok`) or a frame
    /// breaks the contract.
    async fn consume<R: AsyncRead + Unpin>(&self, stdout: &mut R) -> Result<(), Lost> {
        let hello_timeout = Duration::from_millis(self.cfg.service_hello_timeout_ms);
        let first = next_frame(stdout, self.contract_max_frame());
        let source = match tokio::time::timeout(hello_timeout, first)
            .await
            .map_err(|_| Lost::NoHello(hello_timeout))??
        {
            Some(EngineFrame {
                msg: Some(engine_frame::Msg::Hello(hello)),
            }) => self.accept(hello)?,
            Some(_) => return Err(violation("erster Rahmen ist kein Hello")),
            None => return Ok(()),
        };
        info!(source_id = %source.id, generation = source.generation, "background service attached");
        while let Some(frame) = next_frame(stdout, source.max_frame).await? {
            self.apply(&source, frame)?;
        }
        Ok(())
    }

    fn accept(&self, hello: EngineHello) -> Result<Source, Lost> {
        if hello.project != PROJECT as i32
            || hello.schema_id != SCHEMA_ID
            || hello.source_id.is_empty()
            || hello.generation == 0
        {
            return Err(violation(
                "Hello passt nicht: Projekt, Schema, Quelle oder Generation",
            ));
        }
        let mut topics = HashSet::new();
        for raw in &hello.topics {
            let owned = TopicId::try_from(*raw)
                .ok()
                .filter(|topic| self.owned.contains(topic));
            if !owned.is_some_and(|topic| topics.insert(topic)) {
                return Err(violation(
                    "Hello nennt ein fremdes, unbekanntes oder doppeltes Thema",
                ));
            }
        }
        if topics.is_empty() {
            return Err(violation("Hello nennt kein Thema"));
        }
        // From the Hello on the exact bound of this source replaces the contract maximum.
        let max_frame = max_state_frame(self.max_payload(), &hello.source_id);
        if max_frame > self.contract_max_frame() {
            return Err(violation("source_id ist zu lang für die Rahmengrenze"));
        }
        Ok(Source {
            id: Arc::from(hello.source_id),
            generation: hello.generation,
            topics,
            max_frame,
        })
    }

    /// One frame after the Hello into the hub. A state that is older than the applied one is
    /// discarded and the run goes on; a frame that does not match the Hello ends it.
    fn apply(&self, source: &Source, frame: EngineFrame) -> Result<(), Lost> {
        let (update, declared) = match frame.msg {
            Some(engine_frame::Msg::State(s)) => {
                // The service reports OK only; the gateway alone marks a value as not current.
                if s.quality != StateQuality::Ok as i32 {
                    return Err(violation("Zustand mit anderer Qualität als OK"));
                }
                let update = source.update(
                    s.topic,
                    &s.source_id,
                    s.generation,
                    s.seq,
                    s.source_timestamp_unix_ns,
                    s.payload,
                )?;
                (update, None)
            }
            Some(engine_frame::Msg::StateTooLarge(s)) => {
                if s.payload_bytes == 0 {
                    return Err(violation("Meldung „zu groß“ ohne Größe"));
                }
                // The same identity rules as a state; the payload was never sent.
                let update = source.update(
                    s.topic,
                    &s.source_id,
                    s.generation,
                    s.seq,
                    s.source_timestamp_unix_ns,
                    Bytes::new(),
                )?;
                (update, Some(s.payload_bytes))
            }
            // Part of the frame contract, without effect here: this feed needs no periodic frames.
            Some(engine_frame::Msg::Heartbeat(_)) => return Ok(()),
            Some(engine_frame::Msg::Hello(_)) | None => {
                return Err(violation("unerwarteter Rahmen nach dem Hello"))
            }
        };
        let (topic, seq) = (update.topic, update.seq);
        let published = match declared {
            Some(bytes) => self.hub.publish_too_large(update, bytes),
            None => self.hub.publish(update),
        };
        match published {
            Ok(PublishOutcome::IgnoredOlderGeneration) => warn!(
                ?topic,
                generation = source.generation,
                seq,
                "state discarded: its generation is older than the applied one"
            ),
            Ok(PublishOutcome::IgnoredOlderSeq | PublishOutcome::IgnoredDuplicate) => warn!(
                ?topic,
                generation = source.generation,
                seq,
                "state discarded: its seq is not newer than the applied one"
            ),
            Ok(PublishOutcome::Applied | PublishOutcome::RefreshedTooLarge) => {}
            Err(e @ PublishError::TooLarge { .. }) => warn!(
                ?topic,
                error = %e,
                "topic is too large until its next valid state; the service stays attached"
            ),
            Err(PublishError::UnknownTopic) => {
                return Err(violation("Zustand für ein Thema ohne Speicherplatz"))
            }
        }
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::proto::{Heartbeat, ProjectId, StateTooLarge};

    const TOPIC: TopicId = TopicId::DarkcadStatus;
    const SOURCE: &str = "TEST_ONLY";
    const GENERATION: u64 = 7;

    fn feed(max_payload: u32) -> Feed {
        let mut cfg = GatewayConfig::new("unused".into(), Vec::new(), "secret".to_owned());
        cfg.max_state_full_bytes = max_payload;
        cfg.service_hello_timeout_ms = 50;
        Feed {
            hub: Arc::new(StateHub::new(max_payload as usize)),
            cfg,
            owned: vec![TOPIC],
        }
    }

    fn framed(msg: engine_frame::Msg) -> Vec<u8> {
        let body = EngineFrame { msg: Some(msg) }.encode_to_vec();
        [(body.len() as u32).to_be_bytes().to_vec(), body].concat()
    }

    fn hello() -> EngineHello {
        EngineHello {
            project: ProjectId::Darkcad as i32,
            schema_id: SCHEMA_ID.to_owned(),
            source_id: SOURCE.to_owned(),
            generation: GENERATION,
            topics: vec![TOPIC as i32],
        }
    }

    fn state(seq: u64, payload: usize) -> StateFull {
        StateFull {
            topic: TOPIC as i32,
            generation: GENERATION,
            seq,
            source_timestamp_unix_ns: 1,
            quality: StateQuality::Ok as i32,
            source_id: SOURCE.to_owned(),
            payload: Bytes::from(vec![8u8; payload]),
        }
    }

    fn stream(frames: impl IntoIterator<Item = engine_frame::Msg>) -> Vec<u8> {
        frames.into_iter().flat_map(framed).collect()
    }

    async fn consume(feed: &Feed, bytes: &[u8]) -> Result<(), Lost> {
        let mut reader = bytes;
        feed.consume(&mut reader).await
    }

    fn current(feed: &Feed) -> Option<(u64, u64, StateQuality, bool)> {
        let slot = feed.hub.subscribe(TOPIC).unwrap().borrow().clone();
        slot.map(|s| (s.generation, s.seq, s.quality, s.too_large))
    }

    fn is_violation(result: Result<(), Lost>) -> bool {
        matches!(result, Err(Lost::Violation(_)))
    }

    #[tokio::test]
    async fn a_hello_and_its_states_reach_the_hub_until_the_stream_ends() {
        let feed = feed(1024);
        let bytes = stream([
            engine_frame::Msg::Hello(hello()),
            engine_frame::Msg::State(state(1, 4)),
            engine_frame::Msg::Heartbeat(Heartbeat::default()),
            engine_frame::Msg::State(state(5, 4)),
        ]);
        assert!(consume(&feed, &bytes).await.is_ok());
        assert_eq!(
            current(&feed),
            Some((GENERATION, 5, StateQuality::Ok, false))
        );
        // An empty stream ended before its Hello: no violation, nothing applied.
        let silent = self::feed(1024);
        assert!(consume(&silent, &[]).await.is_ok());
        assert_eq!(current(&silent), None);
    }

    #[tokio::test]
    async fn the_first_frame_has_to_be_a_valid_hello() {
        let refused = |msg| async move {
            let feed = feed(1024);
            let bytes = stream([msg, engine_frame::Msg::State(state(1, 4))]);
            is_violation(consume(&feed, &bytes).await) && current(&feed).is_none()
        };
        assert!(refused(engine_frame::Msg::State(state(1, 4))).await);
        let changed = |change: fn(&mut EngineHello)| {
            let mut hello = hello();
            change(&mut hello);
            engine_frame::Msg::Hello(hello)
        };
        assert!(refused(changed(|h| h.project = 0)).await);
        assert!(refused(changed(|h| h.schema_id = "0".repeat(64))).await);
        assert!(refused(changed(|h| h.source_id.clear())).await);
        assert!(refused(changed(|h| h.generation = 0)).await);
        assert!(refused(changed(|h| h.topics.clear())).await);
        assert!(refused(changed(|h| h.topics = vec![TOPIC as i32; 2])).await);
        assert!(refused(changed(|h| h.topics = vec![1])).await);
        assert!(refused(changed(|h| h.topics = vec![0])).await);
    }

    #[tokio::test]
    async fn a_service_without_hello_runs_into_the_timeout() {
        let feed = feed(1024);
        let (_service, mut stdout) = tokio::io::duplex(64);
        assert!(matches!(
            feed.consume(&mut stdout).await,
            Err(Lost::NoHello(_))
        ));
    }

    #[tokio::test]
    async fn a_frame_that_does_not_match_the_hello_ends_the_run() {
        let ends = |msg| async move {
            let feed = feed(1024);
            let bytes = stream([
                engine_frame::Msg::Hello(hello()),
                engine_frame::Msg::State(state(1, 4)),
                msg,
                engine_frame::Msg::State(state(9, 4)),
            ]);
            // The valid state before the frame is applied, nothing after it.
            is_violation(consume(&feed, &bytes).await)
                && current(&feed) == Some((GENERATION, 1, StateQuality::Ok, false))
        };
        let changed = |change: fn(&mut StateFull)| {
            let mut state = state(2, 4);
            change(&mut state);
            engine_frame::Msg::State(state)
        };
        assert!(ends(changed(|s| s.source_id = "other".to_owned())).await);
        assert!(ends(changed(|s| s.generation = GENERATION + 1)).await);
        assert!(ends(changed(|s| s.generation = GENERATION - 1)).await);
        assert!(ends(changed(|s| s.seq = 0)).await);
        assert!(ends(changed(|s| s.quality = StateQuality::Stale as i32)).await);
        assert!(ends(changed(|s| s.topic = 1)).await);
        assert!(ends(engine_frame::Msg::Hello(hello())).await);
        let too_large = |payload_bytes, generation| {
            engine_frame::Msg::StateTooLarge(StateTooLarge {
                topic: TOPIC as i32,
                generation,
                seq: 2,
                source_timestamp_unix_ns: 1,
                source_id: SOURCE.to_owned(),
                payload_bytes,
            })
        };
        assert!(ends(too_large(0, GENERATION)).await);
        assert!(ends(too_large(300_000, GENERATION + 1)).await);
    }

    #[tokio::test]
    async fn a_too_large_notice_marks_its_topic_and_the_next_state_restores_it() {
        let feed = feed(1024);
        let notice = engine_frame::Msg::StateTooLarge(StateTooLarge {
            topic: TOPIC as i32,
            generation: GENERATION,
            seq: 2,
            source_timestamp_unix_ns: 1,
            source_id: SOURCE.to_owned(),
            payload_bytes: 300_000,
        });
        let mut bytes = stream([
            engine_frame::Msg::Hello(hello()),
            engine_frame::Msg::State(state(1, 4)),
            notice,
        ]);
        assert!(consume(&feed, &bytes).await.is_ok());
        assert_eq!(
            current(&feed),
            Some((GENERATION, 2, StateQuality::Unknown, true))
        );
        bytes.extend(framed(engine_frame::Msg::State(state(3, 4))));
        assert!(consume(&feed, &bytes).await.is_ok());
        assert_eq!(
            current(&feed),
            Some((GENERATION, 3, StateQuality::Ok, false))
        );
    }

    /// The exact frame bound of one source: the largest valid frame passes, one byte more breaks
    /// the contract, and a source id that needs a frame beyond the contract maximum is refused at
    /// the Hello.
    #[tokio::test]
    async fn the_exact_frame_bound_admits_the_largest_frame_and_refuses_one_byte_more() {
        let largest = |payload| StateFull {
            generation: u64::MAX,
            seq: u64::MAX,
            source_timestamp_unix_ns: i64::MIN,
            ..state(0, payload)
        };
        let hello = || EngineHello {
            generation: u64::MAX,
            ..hello()
        };
        let exact = max_state_frame(1024, SOURCE);
        let frame = EngineFrame {
            msg: Some(engine_frame::Msg::State(largest(1024))),
        };
        assert_eq!(frame.encoded_len(), exact);
        assert!(max_state_frame(262_144, SOURCE) <= 262_144 + ENVELOPE_RESERVE);

        let feed = self::feed(1024);
        let fits = stream([
            engine_frame::Msg::Hello(hello()),
            engine_frame::Msg::State(largest(1024)),
        ]);
        assert!(consume(&feed, &fits).await.is_ok());
        assert_eq!(
            current(&feed),
            Some((u64::MAX, u64::MAX, StateQuality::Ok, false))
        );

        let feed = self::feed(1024);
        let one_more = stream([
            engine_frame::Msg::Hello(hello()),
            engine_frame::Msg::State(largest(1025)),
        ]);
        assert!(is_violation(consume(&feed, &one_more).await));
        assert_eq!(current(&feed), None);

        let long_source = stream([engine_frame::Msg::Hello(EngineHello {
            source_id: "s".repeat(5_000),
            ..hello()
        })]);
        assert!(is_violation(consume(&feed, &long_source).await));
    }

    #[tokio::test]
    async fn broken_framing_ends_the_run() {
        let feed = feed(1024);
        let hello = framed(engine_frame::Msg::Hello(hello()));
        let with = |tail: &[u8]| [hello.clone(), tail.to_vec()].concat();
        // A length of zero and a length beyond the bound break the contract.
        assert!(is_violation(consume(&feed, &with(&[0, 0, 0, 0])).await));
        assert!(is_violation(
            consume(&feed, &with(&u32::MAX.to_be_bytes())).await
        ));
        // Bytes that are no EngineFrame.
        assert!(is_violation(
            consume(&feed, &with(&[0, 0, 0, 2, 0xff, 0xff])).await
        ));
        // A stream that ends inside a frame is a read error, not a clean end.
        for cut in [&[0u8, 0][..], &[0, 0, 0, 9, 1, 2][..]] {
            assert!(matches!(
                consume(&feed, &with(cut)).await,
                Err(Lost::Read(_))
            ));
        }
    }
}
