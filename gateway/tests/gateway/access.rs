//! Access protection: app secret, session, Host, Origin and CSRF token on every route.

use std::time::{SystemTime, UNIX_EPOCH};

use darkcad_gateway::darkcad::SESSION_COOKIE;
use darkcad_gateway::proto::{
    server_message, CommandRejectReason, CommandRequest, CommandResponse, CommandStatus, ErrorCode,
    ProjectId, TopicClass, WelcomeStatus,
};
use darkcad_gateway::{topics, APP_SECRET_HEADER, SCHEMA_ID};
use prost::Message;

use super::{http, origin, scratch, session, start, upgrade, Client, Session, SECRET, STATUS};

const READY: [&str; 2] = ["hello=1", "state=1"];
const PROTOBUF: (&str, &str) = ("content-type", "application/x-protobuf");

fn unix_ns_now() -> i64 {
    let since = SystemTime::now().duration_since(UNIX_EPOCH).unwrap();
    i64::try_from(since.as_nanos()).unwrap()
}

fn command(issued_at_unix_ns: i64) -> Vec<u8> {
    CommandRequest {
        project: ProjectId::Darkcad as i32,
        request_id: "0b0e7c1e-58a5-4c59-9f43-1a52c0f4d7aa".to_owned(),
        action: "darkcad.project.delete".to_owned(),
        issued_at_unix_ns,
        ..CommandRequest::default()
    }
    .encode_to_vec()
}

/// The session route answers a request that carries the app secret or the cookie of a valid
/// session, and nobody else.
#[tokio::test]
async fn a_session_needs_the_app_secret_or_a_valid_session_cookie() {
    let (gateway, _control, _service) = start(&READY, |_| {}).await;
    let addr = gateway.addr();
    let get = |headers: Vec<(&'static str, String)>| async move {
        let headers: Vec<(&str, &str)> = headers.iter().map(|(n, v)| (*n, v.as_str())).collect();
        http(addr, "GET", "/api/v1/session", &headers, b"").await
    };
    let secret = |value: &str| (APP_SECRET_HEADER, value.to_owned());
    let forged = ("cookie", format!("{SESSION_COOKIE}={}", "0".repeat(64)));

    // Neither: no secret, a wrong secret, a cookie that names no session.
    for refused in [
        get(vec![]).await,
        get(vec![secret("wrong")]).await,
        get(vec![secret("")]).await,
        get(vec![secret(&format!("{SECRET}x"))]).await,
        get(vec![forged.clone()]).await,
        get(vec![secret("wrong"), forged.clone()]).await,
    ] {
        assert_eq!(refused.status, 401);
        assert!(refused.header("set-cookie").is_none());
        assert!(refused.header("x-csrf-token").is_none());
    }

    // The secret alone: a new session, its cookie and its CSRF token.
    let issued = get(vec![secret(SECRET)]).await;
    assert_eq!(issued.status, 204);
    assert_eq!(issued.header("cache-control"), Some("no-store"));
    let cookie = issued.header("set-cookie").unwrap().to_owned();
    assert!(cookie.starts_with(&format!("{SESSION_COOKIE}=")));
    assert!(cookie.contains("; HttpOnly") && cookie.contains("; SameSite=Strict"));
    let csrf = issued.header("x-csrf-token").unwrap().to_owned();
    assert!(!csrf.is_empty() && !cookie.contains(&csrf));
    let pair = ("cookie", cookie.split(';').next().unwrap().to_owned());

    // The valid cookie alone, as after a reload of the window: the same session again. A wrong
    // secret beside it changes nothing, and neither does the right one.
    for headers in [
        vec![pair.clone()],
        vec![secret("wrong"), pair.clone()],
        vec![secret(SECRET), pair.clone()],
    ] {
        let again = get(headers).await;
        assert_eq!(again.status, 204);
        assert_eq!(again.header("set-cookie"), Some(cookie.as_str()));
        assert_eq!(again.header("x-csrf-token"), Some(csrf.as_str()));
    }
    // The secret with a cookie that names no session: a new session.
    let fresh = get(vec![secret(SECRET), forged]).await;
    assert_eq!(fresh.status, 204);
    assert_ne!(fresh.header("set-cookie"), Some(cookie.as_str()));
    assert_ne!(fresh.header("x-csrf-token"), Some(csrf.as_str()));

    // Neither the secret nor a session helps from another site or under another host name.
    for mut headers in [vec![secret(SECRET)], vec![pair.clone()]] {
        headers.push(("sec-fetch-site", "cross-site".to_owned()));
        assert_eq!(get(headers).await.status, 403);
    }
    let other_host = get(vec![secret(SECRET), ("host", "evil.example".to_owned())]).await;
    assert_eq!(other_host.status, 403);
    assert!(other_host.header("set-cookie").is_none());

    gateway.shutdown().await;
}

/// An expired session is no session: its cookie alone gets nothing, on any route.
#[tokio::test]
async fn an_expired_session_cookie_is_refused() {
    let (gateway, _control, _service) = start(&READY, |config| {
        config.session_ttl_ms = 200;
    })
    .await;
    let addr = gateway.addr();
    let Session { cookie, .. } = session(addr).await;
    tokio::time::sleep(std::time::Duration::from_millis(400)).await;

    let expired = http(addr, "GET", "/api/v1/session", &[("cookie", &cookie)], b"").await;
    assert_eq!(expired.status, 401);
    assert!(expired.header("set-cookie").is_none());
    assert!(expired.header("x-csrf-token").is_none());
    let headers = [("origin", origin(addr)), ("cookie", cookie)];
    let headers: Vec<(&str, &str)> = headers.iter().map(|(n, v)| (*n, v.as_str())).collect();
    assert_eq!(upgrade(addr, &headers).await.err(), Some(401));

    gateway.shutdown().await;
}

#[tokio::test]
async fn the_websocket_needs_host_origin_and_session() {
    let (gateway, _control, _service) = start(&READY, |_| {}).await;
    let addr = gateway.addr();
    let Session { cookie, .. } = session(addr).await;
    let own = origin(addr);
    let refused = |headers: Vec<(&'static str, String)>| async move {
        let headers: Vec<(&str, &str)> = headers.iter().map(|(n, v)| (*n, v.as_str())).collect();
        upgrade(addr, &headers).await.err()
    };
    let good = || vec![("origin", own.clone()), ("cookie", cookie.clone())];

    // Missing or unknown session.
    assert_eq!(refused(vec![("origin", own.clone())]).await, Some(401));
    let forged = format!("{SESSION_COOKIE}={}", "0".repeat(64));
    assert_eq!(
        refused(vec![("origin", own.clone()), ("cookie", forged)]).await,
        Some(401)
    );
    // Missing or foreign origin.
    assert_eq!(refused(vec![("cookie", cookie.clone())]).await, Some(403));
    for foreign in [
        "http://evil.example".to_owned(),
        format!("https://{addr}"),
        format!("http://127.0.0.1:{}", addr.port().wrapping_add(1)),
        "null".to_owned(),
    ] {
        let headers = vec![("origin", foreign), ("cookie", cookie.clone())];
        assert_eq!(refused(headers).await, Some(403));
    }
    // Foreign host name, as a rebound DNS name would send it.
    for host in [
        "evil.example".to_owned(),
        format!("evil.example:{}", addr.port()),
    ] {
        let mut headers = good();
        headers.push(("host", host));
        assert_eq!(refused(headers).await, Some(403));
    }
    // Only the bound address is the gateway's name, as host and as origin.
    let localhost = format!("localhost:{}", addr.port());
    let mut headers = good();
    headers.push(("host", localhost.clone()));
    assert_eq!(refused(headers).await, Some(403));
    let headers = vec![
        ("origin", format!("http://{localhost}")),
        ("cookie", cookie.clone()),
    ];
    assert_eq!(refused(headers).await, Some(403));
    assert_eq!(refused(good()).await, None);

    gateway.shutdown().await;
}

/// An origin from the configuration, such as the frontend's development server, is accepted
/// beside the gateway's own; every other origin stays refused.
#[tokio::test]
async fn an_additional_origin_from_the_configuration_is_accepted() {
    const DEV: &str = "http://127.0.0.1:5173";
    let (gateway, _control, _service) = start(&READY, |config| {
        config.additional_origins = vec![DEV.to_owned()];
    })
    .await;
    let addr = gateway.addr();
    let Session { cookie, csrf } = session(addr).await;
    let own = origin(addr);

    for (origin, accepted) in [
        (DEV, true),
        (own.as_str(), true),
        ("http://127.0.0.1:5174", false),
        ("http://localhost:5173", false),
        ("https://127.0.0.1:5173", false),
    ] {
        let headers = [("origin", origin), ("cookie", cookie.as_str())];
        let upgraded = upgrade(addr, &headers).await;
        assert_eq!(upgraded.err(), (!accepted).then_some(403), "{origin}");
        let headers = [
            ("origin", origin),
            ("cookie", cookie.as_str()),
            ("x-csrf-token", csrf.as_str()),
            PROTOBUF,
        ];
        let answer = http(
            addr,
            "POST",
            "/api/v1/command",
            &headers,
            &command(unix_ns_now()),
        )
        .await;
        assert_eq!(answer.status, if accepted { 200 } else { 403 }, "{origin}");
    }

    gateway.shutdown().await;
}

#[tokio::test]
async fn the_welcome_carries_the_limits_and_the_topic_table() {
    let (gateway, _control, _service) = start(&READY, |config| {
        config.heartbeat_interval_ms = 7_000;
        config.stale_after_missed_heartbeats = 3;
    })
    .await;
    let addr = gateway.addr();
    let session = session(addr).await;

    let client = Client::connect(addr, &session).await;
    let welcome = &client.welcome;
    assert_eq!(welcome.status, WelcomeStatus::Accepted as i32);
    assert_eq!(welcome.schema_id, SCHEMA_ID);
    let limits = welcome.limits.as_ref().unwrap();
    assert_eq!(limits.max_state_full_bytes, 262_144);
    assert_eq!(limits.heartbeat_interval_ms, 7_000);
    assert_eq!(limits.stale_after_missed_heartbeats, 3);
    assert_eq!(limits.unsubscribe_grace_ms, 2_000);
    assert_eq!(welcome.topics, topics::descriptors());
    let status = &welcome.topics[0];
    assert_eq!(status.topic, STATUS);
    assert_eq!(status.class, TopicClass::State as i32);
    assert_eq!(status.project, ProjectId::Darkcad as i32);
    assert_eq!(status.wire_name, "darkcad.status");
    assert_eq!(status.payload_type, "darkcad.v1.CoreStatus");
    assert!(status.available);

    // Another major version is refused in the Welcome and the connection is closed.
    let headers = [("origin", origin(addr)), ("cookie", session.cookie.clone())];
    let headers: Vec<(&str, &str)> = headers.iter().map(|(n, v)| (*n, v.as_str())).collect();
    let ws = upgrade(addr, &headers).await.unwrap();
    let mut other_major = Client::greet(ws, 2).await;
    assert_eq!(
        other_major.welcome.status,
        WelcomeStatus::RejectedMajor as i32
    );
    assert!(other_major.recv().await.is_none());

    // A first message that is no Hello closes the connection.
    let mut no_hello = upgrade(addr, &headers).await.unwrap();
    futures_util::SinkExt::send(
        &mut no_hello,
        tokio_tungstenite::tungstenite::Message::Binary(vec![0xff].into()),
    )
    .await
    .unwrap();
    let mut no_hello = Client {
        ws: no_hello,
        welcome: Default::default(),
        requests: 0,
    };
    assert!(no_hello.recv().await.is_none());

    gateway.shutdown().await;
}

#[tokio::test]
async fn a_command_needs_session_host_origin_and_csrf_token_and_is_forbidden() {
    let (gateway, _control, _service) = start(&READY, |_| {}).await;
    let addr = gateway.addr();
    let Session { cookie, csrf } = session(addr).await;
    let other = session(addr).await;
    let own = origin(addr);
    let post = |headers: Vec<(&'static str, String)>, body: Vec<u8>| async move {
        let headers: Vec<(&str, &str)> = headers.iter().map(|(n, v)| (*n, v.as_str())).collect();
        http(addr, "POST", "/api/v1/command", &headers, &body).await
    };
    let good = || {
        vec![
            ("cookie", cookie.clone()),
            ("origin", own.clone()),
            ("x-csrf-token", csrf.clone()),
            (PROTOBUF.0, PROTOBUF.1.to_owned()),
        ]
    };
    let without = |name: &str| -> Vec<(&'static str, String)> {
        good().into_iter().filter(|(n, _)| *n != name).collect()
    };
    let with = |name: &'static str, value: &str| {
        let mut headers = without(name);
        headers.push((name, value.to_owned()));
        headers
    };
    let now = unix_ns_now();
    let status = |headers| async move { post(headers, command(now)).await.status };

    assert_eq!(status(without("cookie")).await, 401);
    let forged = format!("{SESSION_COOKIE}={}", "0".repeat(64));
    assert_eq!(status(with("cookie", &forged)).await, 401);
    assert_eq!(status(with("host", "evil.example")).await, 403);
    assert_eq!(status(without("origin")).await, 403);
    assert_eq!(status(with("origin", "http://evil.example")).await, 403);
    assert_eq!(status(without("x-csrf-token")).await, 403);
    assert_eq!(status(with("x-csrf-token", "")).await, 403);
    assert_eq!(status(with("x-csrf-token", &"0".repeat(64))).await, 403);
    // The token of another session is not the token of this one.
    assert_eq!(status(with("x-csrf-token", &other.csrf)).await, 403);
    assert_eq!(status(with("content-type", "application/json")).await, 415);
    assert_eq!(status(without("content-type")).await, 415);

    // A body that is no CommandRequest, and one beyond the size limit.
    assert_eq!(post(good(), vec![0xff, 0xff]).await.status, 400);
    assert_eq!(post(good(), vec![0u8; 5_000]).await.status, 413);
    // The route takes nothing but a POST.
    let get = http(addr, "GET", "/api/v1/command", &[], b"").await;
    assert_eq!(get.status, 405);

    // A well-formed command passes every check and ends at the allowlist: DarkCAD never
    // deletes a project.
    let answer = post(good(), command(now)).await;
    assert_eq!(answer.status, 200);
    assert_eq!(answer.header("content-type"), Some(PROTOBUF.1));
    assert_eq!(answer.header("cache-control"), Some("no-store"));
    let response = CommandResponse::decode(answer.body.as_slice()).unwrap();
    assert_eq!(response.status, CommandStatus::Rejected as i32);
    assert_eq!(
        response.reject_reason,
        CommandRejectReason::Forbidden as i32
    );
    assert_eq!(response.detail, "Aktion nicht erlaubt");
    assert_eq!(response.request_id, "0b0e7c1e-58a5-4c59-9f43-1a52c0f4d7aa");
    assert!(response.command_id.is_empty() && response.persisted.is_none());

    // Outside the time window it does not even reach the allowlist.
    let hour = 3_600_000_000_000;
    for issued in [now - hour, now + hour, 0] {
        let answer = post(good(), command(issued)).await;
        assert_eq!(answer.status, 200);
        let response = CommandResponse::decode(answer.body.as_slice()).unwrap();
        assert_eq!(response.status, CommandStatus::Rejected as i32);
        assert_eq!(
            response.reject_reason,
            CommandRejectReason::InvalidParams as i32
        );
        assert!(!response.detail.is_empty());
    }

    gateway.shutdown().await;
}

#[tokio::test]
async fn the_frontend_is_served_with_a_fallback_to_its_index() {
    let scratch = scratch("static");
    let dir = scratch.join("public");
    std::fs::create_dir_all(dir.join("assets")).unwrap();
    std::fs::write(dir.join("index.html"), "<!doctype html>app").unwrap();
    std::fs::write(dir.join("assets/app-1.js"), "js").unwrap();
    std::fs::write(scratch.join("outside.txt"), "outside").unwrap();
    let (gateway, _control, _service) = start(&READY, |config| {
        config.static_dir = Some(dir.clone());
    })
    .await;
    let addr = gateway.addr();
    let get = |path: &'static str| async move { http(addr, "GET", path, &[], b"").await };

    for path in ["/", "/projects", "/projects/7/rules"] {
        let index = get(path).await;
        assert_eq!(index.status, 200, "{path}");
        assert_eq!(index.body, b"<!doctype html>app", "{path}");
        assert_eq!(index.header("cache-control"), Some("no-cache"), "{path}");
        // A page alone never gets a session.
        assert!(index.header("set-cookie").is_none(), "{path}");
    }
    let asset = get("/assets/app-1.js").await;
    assert_eq!((asset.status, asset.body.as_slice()), (200, &b"js"[..]));
    assert_eq!(
        asset.header("cache-control"),
        Some("public, max-age=31536000, immutable")
    );
    for path in ["/assets/old-2.js", "/favicon.ico", "/api/v1/nothing"] {
        assert_eq!(get(path).await.status, 404, "{path}");
    }
    // Nothing outside the directory is reachable.
    for path in ["/../outside.txt", "/assets/%2e%2e/%2e%2e/outside.txt"] {
        let outside = get(path).await;
        assert_ne!(outside.status, 200, "{path}");
        assert_ne!(outside.body, b"outside", "{path}");
    }

    let index = get("/").await;
    assert_eq!(index.header("x-content-type-options"), Some("nosniff"));
    assert_eq!(index.header("x-frame-options"), Some("DENY"));
    assert!(index
        .header("content-security-policy")
        .is_some_and(|csp| csp.contains("default-src 'self'")));
    let other_host = http(addr, "GET", "/", &[("host", "evil.example")], b"").await;
    assert_eq!(other_host.status, 403);

    gateway.shutdown().await;
    let _ = std::fs::remove_dir_all(scratch);
}

#[tokio::test]
async fn without_a_static_directory_no_page_is_served() {
    let (gateway, _control, _service) = start(&READY, |_| {}).await;
    let page = http(gateway.addr(), "GET", "/", &[], b"").await;
    assert_eq!(page.status, 404);
    assert!(page.header("set-cookie").is_none());
    gateway.shutdown().await;
}

#[tokio::test]
async fn the_configuration_is_checked_at_the_start() {
    let control = super::Control::bind().await;
    let mut config = control.config(&READY);
    config.app_secret.clear();
    assert!(darkcad_gateway::start(config).await.is_err());
    let mut config = control.config(&READY);
    config.heartbeat_interval_ms = 0;
    assert!(darkcad_gateway::start(config).await.is_err());
    // A refused configuration starts nothing.
    control
        .no_start_within(std::time::Duration::from_millis(200))
        .await;
}

/// After the handshake a frame that is no ClientMessage is a protocol violation.
#[tokio::test]
async fn an_invalid_frame_closes_the_connection() {
    let (gateway, _control, _service) = start(&READY, |_| {}).await;
    let addr = gateway.addr();
    let mut client = Client::subscribed(addr, &session(addr).await).await;
    assert_eq!(client.state().await.seq, 1);
    futures_util::SinkExt::send(
        &mut client.ws,
        tokio_tungstenite::tungstenite::Message::Text("no protobuf".into()),
    )
    .await
    .unwrap();
    match client.next().await {
        Some(server_message::Msg::Error(error)) => {
            assert_eq!(error.code, ErrorCode::ProtocolViolation as i32);
        }
        other => panic!("expected a protocol violation, got {other:?}"),
    }
    assert!(client.recv().await.is_none());
    gateway.shutdown().await;
}

/// The core of this test is a shell: it answers with the command line it was called with.
#[cfg(unix)]
#[tokio::test]
async fn queries_and_files_reach_the_core_as_fixed_calls_and_need_a_session() {
    let (gateway, _control, _service) = start(&READY, |config| {
        config.core_program = "/bin/sh".into();
        config.core_args = ["-c", "cat >/dev/null; echo \"$@\"", "core"]
            .map(str::to_owned)
            .to_vec();
    })
    .await;
    let addr = gateway.addr();
    let Session { cookie, csrf } = session(addr).await;
    let own = origin(addr);
    let change = [
        ("cookie", cookie.as_str()),
        ("origin", own.as_str()),
        ("x-csrf-token", csrf.as_str()),
    ];

    let asked = http(addr, "POST", "/api/v1/query", &change, b"anything").await;
    assert_eq!(asked.status, 200);
    assert_eq!(asked.body, b"app-abfrage\n");
    assert_eq!(
        http(addr, "POST", "/api/v1/query", &change[1..], b"")
            .await
            .status,
        401
    );
    assert_eq!(
        http(addr, "POST", "/api/v1/query", &change[..2], b"")
            .await
            .status,
        403
    );

    // A file is named by project, revision, area and name. The name is one value, whatever
    // stands in it.
    let file = "/api/v1/file?project=7&revision=2&area=outputs&name=-x%20..%2F..%2Fa.pdf";
    let look = [
        ("cookie", cookie.as_str()),
        ("sec-fetch-site", "same-origin"),
    ];
    let shown = http(addr, "GET", file, &look, b"").await;
    assert_eq!(shown.status, 200);
    assert_eq!(shown.body, b"app-datei -- 7 2 outputs -x ../../a.pdf\n");
    assert_eq!(shown.header("content-type"), Some("application/pdf"));
    assert_eq!(shown.header("x-frame-options"), Some("SAMEORIGIN"));
    assert_eq!(http(addr, "GET", file, &look[1..], b"").await.status, 401);
    let cross_site = [
        ("cookie", cookie.as_str()),
        ("sec-fetch-site", "cross-site"),
    ];
    assert_eq!(http(addr, "GET", file, &cross_site, b"").await.status, 403);
    for bad in [
        "/api/v1/file?project=7&revision=2&area=rules&name=a",
        "/api/v1/file?project=..&revision=2&area=inputs&name=a",
        "/api/v1/file?project=7&revision=2&area=inputs",
    ] {
        assert_eq!(
            http(addr, "GET", bad, &look, b"").await.status,
            400,
            "{bad}"
        );
    }

    let add = "/api/v1/file?project=7&revision=0&name=Platine.step&request_id=r-1";
    let added = http(addr, "POST", add, &change, b"content").await;
    assert_eq!(added.status, 200);
    assert_eq!(
        added.body,
        b"app-datei-hinzufuegen -- 7 0 Platine.step r-1\n"
    );
    assert_eq!(http(addr, "POST", add, &change[..2], b"").await.status, 403);

    gateway.shutdown().await;
}
