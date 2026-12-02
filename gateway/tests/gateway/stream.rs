//! State push: current value on subscribe, every newer one after it, detach and restart of the
//! service, the generation rule and a subscriber that falls behind or stops reading.

use std::net::SocketAddr;
use std::time::{Duration, Instant};

use darkcad_gateway::darkcad::v1::{CoreStatus, StorageState};
use darkcad_gateway::proto::{
    client_message, server_message, AckReason, AckStatus, ErrorCode, EventCursor, StateFull,
    StateQuality, StateWatermark, Subscribe,
};
use prost::Message;

use super::{gave_up, kill_hard, origin, scratch, session, start, upgrade, within, Client, STATUS};

const OK: i32 = StateQuality::Ok as i32;
const DETACHED: i32 = StateQuality::SourceDetached as i32;

/// Generation, seq and quality of a state.
fn key(state: &StateFull) -> (u64, u64, i32) {
    (state.generation, state.seq, state.quality)
}

#[tokio::test(flavor = "multi_thread", worker_threads = 2)]
async fn a_subscriber_gets_the_current_state_and_every_newer_one() {
    let (gateway, _control, mut service) = start(&["hello=4", "state=1"], |_| {}).await;
    let addr = gateway.addr();
    let session = session(addr).await;

    let mut first = Client::connect(addr, &session).await;
    let ack = first.subscribe(STATUS).await;
    assert_eq!(ack.status, AckStatus::Accepted as i32);
    let current = first.state().await;
    assert_eq!((current.topic, key(&current)), (STATUS, (4, 1, OK)));
    assert!(current.source_id.starts_with("fake-service-"));
    let status = CoreStatus::decode(current.payload).unwrap();
    assert_eq!(status.core_version, "0.1.0");
    assert_eq!(status.storage_state, StorageState::Ok as i32);

    for seq in 2..=5 {
        service.step(&format!("state={seq}")).await;
        assert_eq!(key(&first.state().await), (4, seq, OK));
    }
    // A later subscriber starts with the current value, not with the history.
    let mut late = Client::subscribed(addr, &session).await;
    assert_eq!(key(&late.state().await), (4, 5, OK));
    service.step("state=6").await;
    assert_eq!(key(&first.state().await), (4, 6, OK));
    assert_eq!(key(&late.state().await), (4, 6, OK));

    // Anything outside the table is unknown.
    for unknown in [0, 1, 89, 95, 1000] {
        let ack = first.subscribe(unknown).await;
        assert_eq!(ack.status, AckStatus::Rejected as i32, "{unknown}");
        assert_eq!(ack.reason, AckReason::UnknownTopic as i32, "{unknown}");
        let ack = first.unsubscribe(unknown).await;
        assert_eq!(ack.reason, AckReason::UnknownTopic as i32, "{unknown}");
    }
    // A cursor belongs to EVENT topics, which do not exist.
    let with_cursor = Subscribe {
        request_id: 77,
        topic: STATUS,
        cursor: Some(EventCursor::default()),
        start_policy: 0,
    };
    first
        .send(client_message::Msg::Subscribe(with_cursor))
        .await;
    let ack = first.ack().await;
    assert_eq!(ack.status, AckStatus::Rejected as i32);
    assert_eq!(ack.reason, AckReason::InvalidCursorForState as i32);

    // After an unsubscribe nothing is pushed; a new subscription starts with the current value.
    assert_eq!(
        first.unsubscribe(STATUS).await.status,
        AckStatus::Accepted as i32
    );
    let again = first.unsubscribe(STATUS).await;
    assert_eq!(again.reason, AckReason::NotSubscribed as i32);
    service.step("state=7").await;
    assert_eq!(key(&late.state().await), (4, 7, OK));
    assert_eq!(
        first.subscribe(STATUS).await.status,
        AckStatus::Accepted as i32
    );
    assert_eq!(key(&first.state().await), (4, 7, OK));

    gateway.shutdown().await;
}

#[tokio::test(flavor = "multi_thread", worker_threads = 2)]
async fn the_heartbeat_reports_what_was_sent_to_this_client() {
    let (gateway, _control, _service) = start(&["hello=2", "state=9"], |config| {
        config.heartbeat_interval_ms = 200;
        config.stale_after_missed_heartbeats = 10;
    })
    .await;
    let addr = gateway.addr();
    let mut client = Client::subscribed(addr, &session(addr).await).await;
    assert_eq!(key(&client.state().await), (2, 9, OK));
    let mut ids = Vec::new();
    while ids.len() < 2 {
        match client.recv().await {
            Some(server_message::Msg::Heartbeat(heartbeat)) => {
                let sent = StateWatermark {
                    topic: STATUS,
                    generation: 2,
                    highest_seq_sent: 9,
                };
                assert_eq!(heartbeat.state_watermarks, [sent]);
                assert!(heartbeat.server_time_unix_ns > 0);
                ids.push(heartbeat.heartbeat_id);
            }
            other => panic!("expected a heartbeat, got {other:?}"),
        }
    }
    assert_eq!(ids, [1, 2]);
    gateway.shutdown().await;
}

/// The service sends a state only when it changes. A running service that says nothing for
/// longer than every time bound of the gateway is healthy: its state stays OK, nothing is pushed
/// and it is not restarted.
#[tokio::test(flavor = "multi_thread", worker_threads = 2)]
async fn a_silent_service_stays_ok() {
    let (gateway, control, _service) = start(&["hello=1", "state=1"], |config| {
        config.heartbeat_interval_ms = 200;
        config.stale_after_missed_heartbeats = 3;
        config.unsubscribe_grace_ms = 100;
        config.handshake_timeout_ms = 300;
        config.command_time_window_ms = 300;
        config.service_hello_timeout_ms = 300;
        config.service_restart_backoff_ms = 10;
        config.service_failure_window_ms = 300;
        config.service_shutdown_grace_ms = 300;
    })
    .await;
    // More than three times the longest bound above, the liveness window of 600 ms.
    let silence = Duration::from_secs(2);
    let addr = gateway.addr();
    let session = session(addr).await;

    let mut watching = Client::subscribed(addr, &session).await;
    let before = watching.state().await;
    assert_eq!(key(&before), (1, 1, OK));
    watching.nothing_but_heartbeats_for(silence).await;

    let mut late = Client::subscribed(addr, &session).await;
    assert_eq!(late.state().await, before);
    control.no_start_within(Duration::from_millis(100)).await;
    assert!(!gave_up(&gateway));

    gateway.shutdown().await;
}

#[tokio::test(flavor = "multi_thread", worker_threads = 2)]
async fn a_killed_service_is_detached_at_once_and_its_restart_brings_a_higher_generation() {
    let generations = scratch("restart").join("generation");
    let generations_arg = format!("generations={}", generations.display());
    let liveness = Duration::from_secs(2);
    let (gateway, control, mut service) = start(&[&generations_arg], |config| {
        config.heartbeat_interval_ms = 1_000;
        config.stale_after_missed_heartbeats = 2;
        config.service_restart_backoff_ms = 50;
    })
    .await;
    let addr = gateway.addr();
    let session = session(addr).await;
    service.step("hello").await;
    service.step("state=1").await;
    let mut watching = Client::subscribed(addr, &session).await;
    let alive = watching.state().await;
    assert_eq!(key(&alive), (1, 1, OK));

    kill_hard(service.pid);
    let killed = Instant::now();
    let detached = watching.state().await;
    assert!(
        killed.elapsed() < liveness,
        "detached only after {:?}",
        killed.elapsed()
    );
    // The last value stays, marked as not current.
    assert_eq!(key(&detached), (1, 1, DETACHED));
    assert_eq!(detached.payload, alive.payload);
    service.gone().await;
    // A new subscriber never sees the old value as OK.
    let mut late = Client::subscribed(addr, &session).await;
    assert_eq!(key(&late.state().await), (1, 1, DETACHED));

    let mut restarted = control.started().await;
    assert_ne!(restarted.pid, service.pid);
    restarted.step("hello").await;
    restarted.step("state=1").await;
    assert_eq!(key(&watching.state().await), (2, 1, OK));
    assert_eq!(key(&late.state().await), (2, 1, OK));
    assert!(!gave_up(&gateway));

    gateway.shutdown().await;
}

#[tokio::test(flavor = "multi_thread", worker_threads = 2)]
async fn a_state_that_is_older_than_the_applied_one_is_discarded() {
    // Every start of the service is driven from here: steps given as arguments would run again
    // at each restart.
    let (gateway, control, mut first) = start(&[], |config| {
        config.service_restart_backoff_ms = 20;
    })
    .await;
    let addr = gateway.addr();
    let session = session(addr).await;
    first.step("hello=5").await;
    first.step("state=3").await;
    let mut watching = Client::subscribed(addr, &session).await;
    assert_eq!(key(&watching.state().await), (5, 3, OK));

    // Same generation, lower seq: discarded. The frame after it breaks the contract, so the
    // gateway closes the service's stdin once it has read both.
    first.step("state=2").await;
    first.step("foreign=9").await;
    assert_eq!(first.line().await.as_deref(), Some("stdin-closed"));
    assert_eq!(key(&watching.state().await), (5, 3, DETACHED));

    // The restarted service announces a lower generation: its state is discarded as well.
    let mut lower = control.started().await;
    lower.step("hello=3").await;
    lower.step("state=7").await;
    lower.step("foreign=8").await;
    assert_eq!(lower.line().await.as_deref(), Some("stdin-closed"));
    let mut late = Client::subscribed(addr, &session).await;
    assert_eq!(key(&late.state().await), (5, 3, DETACHED));

    // A higher generation is applied. It is the first thing the subscribers see after the mark.
    let mut higher = control.started().await;
    higher.step("hello=6").await;
    higher.step("state=1").await;
    assert_eq!(key(&watching.state().await), (6, 1, OK));
    assert_eq!(key(&late.state().await), (6, 1, OK));

    gateway.shutdown().await;
}

#[tokio::test(flavor = "multi_thread", worker_threads = 2)]
async fn a_state_that_is_too_large_is_an_error_of_its_topic_and_the_next_one_restores_it() {
    let (gateway, control, mut service) = start(&["hello=1", "state=1"], |config| {
        config.max_state_full_bytes = 1024;
    })
    .await;
    let addr = gateway.addr();
    let mut client = Client::subscribed(addr, &session(addr).await).await;
    assert_eq!(key(&client.state().await), (1, 1, OK));

    // Declared too large by the service, then sent too large within the frame bound.
    for (too_large, restored) in [("too-large=2", 3), ("state=4,1030", 5)] {
        service.step(too_large).await;
        match client.next().await {
            Some(server_message::Msg::Error(error)) => {
                assert_eq!(error.code, ErrorCode::FrameTooLarge as i32);
                assert_eq!(error.topic, STATUS);
            }
            other => panic!("expected FRAME_TOO_LARGE, got {other:?}"),
        }
        service.step(&format!("state={restored}")).await;
        assert_eq!(key(&client.state().await), (1, restored, OK));
    }
    // The service stayed attached the whole time.
    control.no_start_within(Duration::from_millis(100)).await;

    gateway.shutdown().await;
}

/// The burst of the two tests below: 75 MiB of states. A queue of them would show in the memory
/// of the process. What a connection holds in transit is far less, a few MiB in the buffers of
/// the operating system: a subscriber that did not read gets less than half of the burst.
const STATES: u64 = 600;
const STATE_BYTES: u64 = 128 * 1024;

/// Peak resident memory of this process in bytes.
#[cfg(target_os = "linux")]
fn peak_memory() -> u64 {
    let status = std::fs::read_to_string("/proc/self/status").unwrap();
    let line = status.lines().find(|l| l.starts_with("VmHWM:")).unwrap();
    let kib: u64 = line.split_whitespace().nth(1).unwrap().parse().unwrap();
    kib * 1024
}

/// Fails if the process holds a queue of the burst: it would have grown by the states that a
/// subscriber did not read.
#[cfg(target_os = "linux")]
fn assert_no_queue_since(peak_before: u64) {
    let grown = peak_memory() - peak_before;
    assert!(
        grown < STATES * STATE_BYTES / 3,
        "the process grew by {grown} bytes"
    );
}

/// Reads states until the one with the seq `last` and returns how many that were. Each has to be
/// newer than the one before: a subscriber never gets an older state or the same one again.
async fn states_until(client: &mut Client, last: u64) -> u64 {
    let (mut read, mut newest) = (0, 0);
    while newest < last {
        let seq = client.state().await.seq;
        assert!(seq > newest, "state {seq} came after state {newest}");
        newest = seq;
        read += 1;
    }
    read
}

/// One attempt to open a further connection for the session, closed again at once; a refused
/// one is its HTTP status.
async fn one_more_connection(addr: SocketAddr, cookie: &str) -> Result<(), u16> {
    let own = origin(addr);
    let headers = [("origin", own.as_str()), ("cookie", cookie)];
    upgrade(addr, &headers).await.map(drop)
}

/// Asks for a further connection until the gateway has a slot for it and returns when that was.
async fn slot_freed(addr: SocketAddr, cookie: String) -> Instant {
    loop {
        match one_more_connection(addr, &cookie).await {
            Ok(()) => return Instant::now(),
            Err(503) => tokio::time::sleep(Duration::from_millis(20)).await,
            Err(status) => panic!("the connection was refused with {status}"),
        }
    }
}

/// A subscriber that falls behind is sent no backlog: the gateway keeps one value per topic and
/// queues nothing. When the subscriber reads again it gets what was already on its way and then
/// the newest state.
#[tokio::test(flavor = "multi_thread", worker_threads = 2)]
async fn a_subscriber_that_falls_behind_gets_the_newest_state_and_no_backlog() {
    // The default liveness window of 30 s is far longer than the burst takes: this subscriber
    // is slow, not gone, and stays connected.
    let (gateway, _control, mut service) = start(&["hello=1", "state=1"], |_| {}).await;
    let addr = gateway.addr();
    let session = session(addr).await;
    let mut behind = Client::subscribed(addr, &session).await;
    assert_eq!(key(&behind.state().await), (1, 1, OK));
    let mut reading = Client::subscribed(addr, &session).await;
    assert_eq!(key(&reading.state().await), (1, 1, OK));

    // `behind` reads nothing until the gateway holds the last state of the burst. The subscriber
    // beside it reads all the time and shows when that is.
    #[cfg(target_os = "linux")]
    let peak_before = peak_memory();
    service.step(&format!("burst={STATES},{STATE_BYTES}")).await;
    let last = 1 + STATES;
    states_until(&mut reading, last).await;
    // `behind` was connected during the whole burst and read none of it.
    #[cfg(target_os = "linux")]
    assert_no_queue_since(peak_before);

    // It reads again: what its connection held in transit, then the newest state. What was
    // published in between is skipped.
    let read = states_until(&mut behind, last).await;
    assert!(read < STATES / 2, "{read} states were kept for it");

    gateway.shutdown().await;
}

/// A subscriber that stops reading altogether loses its connection once the liveness window has
/// passed. Nothing is queued for it: it gets what was on its way and nothing more. A subscriber
/// beside it that keeps reading is served the whole time.
#[tokio::test(flavor = "multi_thread", worker_threads = 2)]
async fn a_subscriber_that_stops_reading_builds_no_backlog_and_is_disconnected() {
    let liveness = Duration::from_millis(400);
    let (gateway, _control, mut service) = start(&["hello=1", "state=1"], |config| {
        config.heartbeat_interval_ms = 200;
        config.stale_after_missed_heartbeats = 2;
        config.max_clients = 2;
    })
    .await;
    let addr = gateway.addr();
    let session = session(addr).await;
    let mut stalled = Client::subscribed(addr, &session).await;
    assert_eq!(key(&stalled.state().await), (1, 1, OK));
    let mut reading = Client::subscribed(addr, &session).await;
    assert_eq!(key(&reading.state().await), (1, 1, OK));
    assert_eq!(
        one_more_connection(addr, &session.cookie).await,
        Err(503),
        "both slots are taken"
    );

    // From here on `stalled` reads nothing, while the service publishes the burst. The slot is
    // watched beside the burst, so that the time until it is free does not grow with the time
    // the burst takes on this machine.
    #[cfg(target_os = "linux")]
    let peak_before = peak_memory();
    let stalled_at = Instant::now();
    let freed = tokio::spawn(slot_freed(addr, session.cookie.clone()));
    service.step(&format!("burst={STATES},{STATE_BYTES}")).await;
    let last = 1 + STATES;
    states_until(&mut reading, last).await;
    // Nothing was queued for `stalled` while it was still connected.
    #[cfg(target_os = "linux")]
    assert_no_queue_since(peak_before);

    // The reader stays connected and keeps answering heartbeats, so the slot that becomes free
    // is the one of the stalled subscriber.
    let reader = tokio::spawn(async move { reading.read_past_heartbeats().await });

    // The gateway gives the stalled subscriber's slot away without it reading a single byte.
    // Its own worst case is two and a half liveness windows after the subscriber's last answer:
    // three heartbeat intervals until two heartbeats count as missed, then one window for a
    // close frame that cannot be written either. The bound leaves the same time again for a
    // slow machine.
    let freed_after = within("the stalled subscriber's slot is free", freed)
        .await
        .unwrap()
        .duration_since(stalled_at);
    assert!(
        freed_after < liveness * 5,
        "disconnected only after {freed_after:?}"
    );

    // What was on its way when it stopped reading is all it ever gets: a fraction, then the end.
    let mut received = 0;
    let mut highest = 0;
    while let Some(message) = stalled.recv().await {
        if let server_message::Msg::StateFull(state) = message {
            received += 1;
            highest = state.seq;
        }
    }
    assert!(received < STATES / 2, "{received} states were kept for it");
    assert!(highest < last);

    // The reader was served the whole time: its connection ends only with the gateway.
    assert!(!reader.is_finished());
    gateway.shutdown().await;
    assert_eq!(
        within("the reader's connection ends", reader)
            .await
            .unwrap(),
        None
    );
}
