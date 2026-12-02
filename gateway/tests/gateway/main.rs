//! Integration tests of the gateway. The gateway runs inside the test process; the background
//! service is the helper program `examples/fake_service.rs`, which every test drives step by
//! step over a control connection. This file holds what the tests share: the control connection,
//! a plain HTTP client and a WebSocket client.
//!
//! The access tests run on Tokio's current-thread runtime, the stream and process tests on the
//! multi-thread runtime, as the gateway program does.

mod access;
mod golden;
mod process;
mod stream;

use std::net::SocketAddr;
use std::path::{Path, PathBuf};
use std::sync::OnceLock;
use std::time::Duration;

use darkcad_gateway::darkcad::TOPICS;
use darkcad_gateway::proto::{
    client_message, server_message, ClientMessage, ControlAck, Hello, Pong, ServerMessage,
    StateFull, Subscribe, Unsubscribe, Welcome,
};
use darkcad_gateway::{Gateway, GatewayConfig, PROTOCOL_MAJOR, PROTOCOL_MINOR, SCHEMA_ID};
use futures_util::{FutureExt, SinkExt, StreamExt};
use prost::Message as _;
use tokio::io::{AsyncBufReadExt, AsyncReadExt, AsyncWriteExt, BufReader, Lines};
use tokio::net::tcp::{OwnedReadHalf, OwnedWriteHalf};
use tokio::net::{TcpListener, TcpStream};
use tokio_tungstenite::tungstenite::client::IntoClientRequest;
use tokio_tungstenite::tungstenite::http::{HeaderName, HeaderValue};
use tokio_tungstenite::tungstenite::{Error as WsError, Message};
use tokio_tungstenite::WebSocketStream;

const SECRET: &str = "test-app-secret";
/// Upper bound for everything a test expects to happen. Reaching it fails the test.
const WAIT: Duration = Duration::from_secs(20);
/// The number of the one topic.
const STATUS: i32 = TOPICS[0].id as i32;

async fn within<T>(what: &str, future: impl std::future::Future<Output = T>) -> T {
    tokio::time::timeout(WAIT, future)
        .await
        .unwrap_or_else(|_| panic!("timeout: {what}"))
}

/// Whether the gateway has stopped restarting its service.
fn gave_up(gateway: &Gateway) -> bool {
    gateway.gave_up().now_or_never().is_some()
}

/// The helper program that plays the background service. Cargo builds it and names its path, so
/// the tests do not depend on how Cargo lays out its target directory.
fn fake_service() -> PathBuf {
    static PATH: OnceLock<PathBuf> = OnceLock::new();
    PATH.get_or_init(|| {
        let cargo = std::env::var_os("CARGO").unwrap_or_else(|| "cargo".into());
        let built = std::process::Command::new(cargo)
            .args(["build", "--locked", "--example", "fake_service"])
            .arg("--message-format=json")
            .current_dir(env!("CARGO_MANIFEST_DIR"))
            .stderr(std::process::Stdio::inherit())
            .output()
            .expect("cargo runs");
        assert!(
            built.status.success(),
            "cargo could not build the example fake_service"
        );
        String::from_utf8(built.stdout)
            .expect("cargo writes UTF-8")
            .lines()
            .filter_map(|line| serde_json::from_str::<serde_json::Value>(line).ok())
            .filter(|message| message["target"]["name"] == "fake_service")
            .find_map(|message| message["executable"].as_str().map(PathBuf::from))
            .expect("cargo names the executable of the example fake_service")
    })
    .clone()
}

/// A fresh, empty directory for one test.
fn scratch(test: &str) -> PathBuf {
    let dir = Path::new(env!("CARGO_TARGET_TMPDIR")).join(test);
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).unwrap();
    dir
}

/// Kills a process the way a crash does: at once and from outside.
fn kill_hard(pid: u32) {
    let pid = pid.to_string();
    #[cfg(unix)]
    let killed = std::process::Command::new("kill")
        .args(["-9", &pid])
        .status();
    #[cfg(windows)]
    let killed = std::process::Command::new("taskkill")
        .args(["/F", "/PID", &pid])
        .status();
    assert!(killed.unwrap().success(), "process {pid} not killed");
}

/// The test's end of the control connections: every start of the helper connects once.
struct Control {
    listener: TcpListener,
}

impl Control {
    async fn bind() -> Self {
        let listener = TcpListener::bind("127.0.0.1:0").await.unwrap();
        Self { listener }
    }

    /// The helper argument that makes it connect here.
    fn arg(&self) -> String {
        format!("control={}", self.listener.local_addr().unwrap())
    }

    /// A configuration whose service is the helper, connected here and running `steps` first.
    fn config(&self, steps: &[&str]) -> GatewayConfig {
        let args = std::iter::once(self.arg())
            .chain(steps.iter().map(|step| (*step).to_owned()))
            .collect();
        GatewayConfig::new(fake_service(), args, SECRET.to_owned())
    }

    /// The next start of the helper.
    async fn started(&self) -> Service {
        let (stream, _) = within("the service starts", self.listener.accept())
            .await
            .unwrap();
        let (read, write) = stream.into_split();
        let mut service = Service {
            lines: BufReader::new(read).lines(),
            write,
            pid: 0,
        };
        let pid = service.line().await.expect("the service reports its pid");
        service.pid = pid.strip_prefix("pid=").unwrap().parse().unwrap();
        service
    }

    /// No further start of the helper within `time`.
    async fn no_start_within(&self, time: Duration) {
        let started = tokio::time::timeout(time, self.listener.accept()).await;
        assert!(started.is_err(), "the service was started again");
    }
}

/// One running helper process.
struct Service {
    lines: Lines<BufReader<OwnedReadHalf>>,
    write: OwnedWriteHalf,
    pid: u32,
}

impl Service {
    async fn step(&mut self, step: &str) {
        self.write
            .write_all(format!("{step}\n").as_bytes())
            .await
            .unwrap();
    }

    /// The next line the helper reports; `None` when the process is gone.
    async fn line(&mut self) -> Option<String> {
        // A killed process may reset the connection instead of closing it.
        within("a line from the service", self.lines.next_line())
            .await
            .unwrap_or(None)
    }

    /// The process is gone: its end of the control connection is closed.
    async fn gone(&mut self) {
        assert_eq!(self.line().await, None, "the service is still there");
    }
}

/// A started gateway with its first service process.
async fn start(
    steps: &[&str],
    tune: impl FnOnce(&mut GatewayConfig),
) -> (Gateway, Control, Service) {
    let control = Control::bind().await;
    let mut config = control.config(steps);
    tune(&mut config);
    let gateway = darkcad_gateway::start(config).await.unwrap();
    let service = control.started().await;
    (gateway, control, service)
}

struct Reply {
    status: u16,
    headers: Vec<(String, String)>,
    body: Vec<u8>,
}

impl Reply {
    fn header(&self, name: &str) -> Option<&str> {
        self.headers
            .iter()
            .find(|(n, _)| n.eq_ignore_ascii_case(name))
            .map(|(_, v)| v.as_str())
    }
}

/// One HTTP/1.1 request, written by hand so that a test controls every header. `Host` is the
/// gateway's own address unless the test sets it.
async fn http(
    addr: SocketAddr,
    method: &str,
    path: &str,
    headers: &[(&str, &str)],
    body: &[u8],
) -> Reply {
    let mut request = format!(
        "{method} {path} HTTP/1.1\r\nConnection: close\r\nContent-Length: {}\r\n",
        body.len()
    );
    if !headers.iter().any(|(n, _)| n.eq_ignore_ascii_case("host")) {
        request += &format!("Host: {addr}\r\n");
    }
    for (name, value) in headers {
        request += &format!("{name}: {value}\r\n");
    }
    request += "\r\n";
    let mut stream = TcpStream::connect(addr).await.unwrap();
    stream.write_all(request.as_bytes()).await.unwrap();
    stream.write_all(body).await.unwrap();
    let mut raw = Vec::new();
    // A refused request may be answered and closed before its body was read.
    let _ = within("the HTTP answer", stream.read_to_end(&mut raw)).await;
    let split = raw
        .windows(4)
        .position(|w| w == b"\r\n\r\n")
        .expect("an HTTP answer");
    let head = String::from_utf8(raw[..split].to_vec()).unwrap();
    let mut lines = head.split("\r\n");
    let status = lines.next().unwrap().split(' ').nth(1).unwrap();
    Reply {
        status: status.parse().unwrap(),
        headers: lines
            .filter_map(|line| line.split_once(": "))
            .map(|(n, v)| (n.to_owned(), v.to_owned()))
            .collect(),
        body: raw[split + 4..].to_vec(),
    }
}

fn origin(addr: SocketAddr) -> String {
    format!("http://{addr}")
}

/// A session as the app window holds it: the cookie pair and the CSRF token.
struct Session {
    cookie: String,
    csrf: String,
}

async fn session(addr: SocketAddr) -> Session {
    session_with(addr, SECRET).await
}

async fn session_with(addr: SocketAddr, secret: &str) -> Session {
    // The header name as the app window sends it.
    let headers = [("X-DarkCAD-App-Secret", secret)];
    let reply = http(addr, "GET", "/api/v1/session", &headers, b"").await;
    assert_eq!(reply.status, 204);
    let cookie = reply.header("set-cookie").unwrap();
    Session {
        cookie: cookie.split(';').next().unwrap().to_owned(),
        csrf: reply.header("x-csrf-token").unwrap().to_owned(),
    }
}

/// Opens the WebSocket with exactly the given headers (plus `Host`, unless given); a refused
/// upgrade is its HTTP status.
async fn upgrade(
    addr: SocketAddr,
    headers: &[(&str, &str)],
) -> Result<WebSocketStream<TcpStream>, u16> {
    let mut request = format!("ws://{addr}/ws/v1/gateway")
        .into_client_request()
        .unwrap();
    for (name, value) in headers {
        request.headers_mut().insert(
            HeaderName::from_bytes(name.as_bytes()).unwrap(),
            HeaderValue::from_str(value).unwrap(),
        );
    }
    let stream = TcpStream::connect(addr).await.unwrap();
    match within(
        "the upgrade",
        tokio_tungstenite::client_async(request, stream),
    )
    .await
    {
        Ok((ws, _)) => Ok(ws),
        Err(WsError::Http(response)) => Err(response.status().as_u16()),
        Err(e) => panic!("upgrade failed: {e}"),
    }
}

/// A WebSocket client after its handshake.
struct Client {
    ws: WebSocketStream<TcpStream>,
    welcome: Welcome,
    requests: u32,
}

impl Client {
    async fn connect(addr: SocketAddr, session: &Session) -> Self {
        let headers = [("origin", origin(addr)), ("cookie", session.cookie.clone())];
        let headers: Vec<(&str, &str)> = headers.iter().map(|(n, v)| (*n, v.as_str())).collect();
        let ws = upgrade(addr, &headers).await.expect("the upgrade");
        Self::greet(ws, PROTOCOL_MAJOR).await
    }

    async fn greet(ws: WebSocketStream<TcpStream>, protocol_major: u32) -> Self {
        let mut client = Self {
            ws,
            welcome: Welcome::default(),
            requests: 0,
        };
        client
            .send(client_message::Msg::Hello(Hello {
                protocol_major,
                protocol_minor: PROTOCOL_MINOR,
                schema_id: SCHEMA_ID.to_owned(),
                capabilities: None,
            }))
            .await;
        match client.recv().await {
            Some(server_message::Msg::Welcome(welcome)) => client.welcome = welcome,
            other => panic!("expected the Welcome, got {other:?}"),
        }
        client
    }

    async fn send(&mut self, msg: client_message::Msg) {
        let bytes = ClientMessage { msg: Some(msg) }.encode_to_vec();
        self.ws.send(Message::Binary(bytes.into())).await.unwrap();
    }

    /// The next message of the gateway, however long it takes; `None` when the connection is
    /// closed.
    async fn read(&mut self) -> Option<server_message::Msg> {
        loop {
            match self.ws.next().await {
                Some(Ok(Message::Binary(bytes))) => {
                    return ServerMessage::decode(bytes).unwrap().msg;
                }
                Some(Ok(Message::Close(_)) | Err(_)) | None => return None,
                Some(Ok(_)) => {}
            }
        }
    }

    /// The next message of the gateway; `None` when the connection is closed.
    async fn recv(&mut self) -> Option<server_message::Msg> {
        within("a message of the gateway", self.read()).await
    }

    /// The next message that is no heartbeat, however long it takes. Every heartbeat is answered.
    async fn read_past_heartbeats(&mut self) -> Option<server_message::Msg> {
        loop {
            match self.read().await {
                Some(server_message::Msg::Heartbeat(heartbeat)) => {
                    let pong = Pong {
                        heartbeat_id: heartbeat.heartbeat_id,
                    };
                    self.send(client_message::Msg::Pong(pong)).await;
                }
                other => return other,
            }
        }
    }

    /// The next message that is no heartbeat. Heartbeats do not extend the time it may take.
    async fn next(&mut self) -> Option<server_message::Msg> {
        within("a message besides heartbeats", self.read_past_heartbeats()).await
    }

    async fn state(&mut self) -> StateFull {
        match self.next().await {
            Some(server_message::Msg::StateFull(state)) => state,
            other => panic!("expected a state, got {other:?}"),
        }
    }

    async fn ack(&mut self) -> ControlAck {
        match self.next().await {
            Some(server_message::Msg::ControlAck(ack)) => ack,
            other => panic!("expected an ack, got {other:?}"),
        }
    }

    async fn subscribe(&mut self, topic: i32) -> ControlAck {
        self.requests += 1;
        let subscribe = Subscribe {
            request_id: self.requests,
            topic,
            cursor: None,
            start_policy: 0,
        };
        self.send(client_message::Msg::Subscribe(subscribe)).await;
        let ack = self.ack().await;
        assert_eq!((ack.request_id, ack.topic), (self.requests, topic));
        ack
    }

    async fn unsubscribe(&mut self, topic: i32) -> ControlAck {
        self.requests += 1;
        let unsubscribe = Unsubscribe {
            request_id: self.requests,
            topic,
        };
        self.send(client_message::Msg::Unsubscribe(unsubscribe))
            .await;
        self.ack().await
    }

    /// A connected client that subscribed the status topic and is about to get its current state.
    async fn subscribed(addr: SocketAddr, session: &Session) -> Self {
        let mut client = Self::connect(addr, session).await;
        client.subscribe(STATUS).await;
        client
    }

    /// Answers heartbeats for `time` and fails on any other message.
    async fn nothing_but_heartbeats_for(&mut self, time: Duration) {
        let quiet = tokio::time::timeout(time, self.read_past_heartbeats()).await;
        assert!(quiet.is_err(), "unexpected message: {:?}", quiet.unwrap());
    }
}
