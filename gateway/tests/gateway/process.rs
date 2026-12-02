//! Processes: the gateway gives up on a service that keeps failing, takes its service with it
//! when it stops, and the gateway program announces its address.

use std::process::Stdio;
use std::time::{Duration, Instant};

use darkcad_gateway::darkcad::{APP_SECRET_HEADER, ENV_PREFIX};
use darkcad_gateway::proto::StateQuality;
use darkcad_gateway::GatewayConfig;
use tokio::io::{AsyncBufReadExt, AsyncReadExt, BufReader};
use tokio::net::TcpStream;
use tokio::process::Command;

use super::{
    fake_service, http, session, session_with, start, within, Client, Control, SECRET, WAIT,
};

/// Waits for the reason the gateway keeps once it stops restarting its service.
async fn give_up_reason(gateway: &darkcad_gateway::Gateway) -> String {
    let asked = Instant::now();
    loop {
        if let Some(reason) = gateway.give_up_reason() {
            return reason.to_owned();
        }
        assert!(asked.elapsed() < WAIT, "the gateway did not give up");
        tokio::time::sleep(Duration::from_millis(10)).await;
    }
}

#[tokio::test]
async fn a_service_that_keeps_failing_is_not_restarted_any_more_and_the_reason_is_kept() {
    let backoff = Duration::from_millis(30);
    let (gateway, control, mut first) = start(&[], |config| {
        config.service_max_failures = 3;
        config.service_restart_backoff_ms = 30;
    })
    .await;
    let addr = gateway.addr();
    let session = session(addr).await;
    first.step("hello=1").await;
    first.step("state=1").await;
    let mut watching = Client::subscribed(addr, &session).await;
    assert_eq!(watching.state().await.quality, StateQuality::Ok as i32);
    assert_eq!(gateway.give_up_reason(), None);

    // Three failures in a row: an exit after a state, then two exits before any Hello.
    first.step("exit=3").await;
    first.gone().await;
    for _ in 0..2 {
        let mut next = control.started().await;
        next.step("exit=3").await;
        next.gone().await;
    }
    let reason = give_up_reason(&gateway).await;
    assert!(reason.contains("3-mal"), "{reason}");
    assert!(reason.contains("Letzter Grund: "), "{reason}");
    // No fourth start, however long the backoff would have been.
    control.no_start_within(backoff * 20).await;

    // The gateway itself keeps serving: the last value, marked as not current.
    assert_eq!(
        watching.state().await.quality,
        StateQuality::SourceDetached as i32
    );
    let mut late = Client::subscribed(addr, &session).await;
    assert_eq!(
        late.state().await.quality,
        StateQuality::SourceDetached as i32
    );
    assert_eq!(gateway.give_up_reason(), Some(reason.as_str()));

    gateway.shutdown().await;
}

#[tokio::test]
async fn a_service_program_that_cannot_be_started_is_given_up_with_its_reason() {
    let missing = fake_service().with_file_name("no-such-program");
    let mut config = GatewayConfig::new(missing, Vec::new(), SECRET.to_owned());
    config.service_max_failures = 2;
    config.service_restart_backoff_ms = 10;
    let gateway = darkcad_gateway::start(config).await.unwrap();
    let reason = give_up_reason(&gateway).await;
    assert!(reason.contains("2-mal"), "{reason}");
    assert!(reason.contains("Start fehlgeschlagen"), "{reason}");
    // The gateway serves without its service.
    assert_eq!(http(gateway.addr(), "GET", "/", &[], b"").await.status, 404);
    gateway.shutdown().await;
}

#[tokio::test]
async fn failures_outside_the_window_do_not_add_up() {
    let (gateway, control, mut first) = start(&[], |config| {
        config.service_max_failures = 2;
        config.service_failure_window_ms = 150;
        config.service_restart_backoff_ms = 10;
    })
    .await;
    first.step("exit=1").await;
    let mut service = control.started().await;
    // Each further failure comes after the window of the one before has passed.
    for _ in 0..3 {
        tokio::time::sleep(Duration::from_millis(300)).await;
        service.step("exit=1").await;
        service = control.started().await;
    }
    assert_eq!(gateway.give_up_reason(), None);
    gateway.shutdown().await;
}

#[tokio::test]
async fn a_shutdown_leaves_no_service_behind() {
    // The service exits when its stdin is closed.
    const OWN_SECRET: &str = "the-secret-of-this-gateway-alone";
    let (gateway, _control, mut service) = start(&["hello=1", "state=1"], |config| {
        config.app_secret = OWN_SECRET.to_owned();
    })
    .await;
    let addr = gateway.addr();
    let mut client = Client::subscribed(addr, &session_with(addr, OWN_SECRET).await).await;
    assert_eq!(client.state().await.seq, 1);
    gateway.shutdown().await;
    assert_eq!(service.line().await.as_deref(), Some("stdin-closed"));
    service.gone().await;
    // The window's connection is closed and nobody answers as this gateway any more. (The port
    // itself may already belong to the gateway of a test that runs beside this one.)
    while client.recv().await.is_some() {}
    if TcpStream::connect(addr).await.is_ok() {
        let secret = [(APP_SECRET_HEADER, OWN_SECRET)];
        let reply = http(addr, "GET", "/api/v1/session", &secret, b"").await;
        assert_eq!(reply.status, 401);
    }

    // The service ignores its closed stdin: it is killed after the grace.
    let grace = Duration::from_millis(300);
    let (gateway, _control, mut service) = start(&["hello=1", "stay", "state=1"], |config| {
        config.service_shutdown_grace_ms = 300;
    })
    .await;
    let addr = gateway.addr();
    let mut client = Client::subscribed(addr, &session(addr).await).await;
    assert_eq!(client.state().await.seq, 1);
    let asked = Instant::now();
    gateway.shutdown().await;
    assert!(asked.elapsed() >= grace, "killed before the grace was over");
    service.gone().await;

    // A dropped handle shuts down as well.
    let (gateway, _control, mut service) = start(&["hello=1", "state=1"], |_| {}).await;
    drop(gateway);
    assert_eq!(service.line().await.as_deref(), Some("stdin-closed"));
    service.gone().await;
}

/// The gateway program with its configuration from the environment and the helper as its service.
fn gateway_program(control: &Control) -> Command {
    let var = |setting: &str| format!("{ENV_PREFIX}{setting}");
    let mut command = Command::new(env!("CARGO_BIN_EXE_darkcad-gateway"));
    command
        .env(var("SERVICE_PROGRAM"), fake_service())
        .env(
            var("SERVICE_ARGS"),
            format!("{}\nhello=1\nstate=1", control.arg()),
        )
        .env(var("APP_SECRET"), SECRET)
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .kill_on_drop(true);
    command
}

#[tokio::test]
async fn the_program_prints_its_address_and_a_killed_program_leaves_no_service_behind() {
    let control = Control::bind().await;
    let mut program = gateway_program(&control).spawn().unwrap();
    let mut stdout = BufReader::new(program.stdout.take().unwrap());
    let mut line = String::new();
    within("the address line", stdout.read_line(&mut line))
        .await
        .unwrap();
    let addr = line
        .strip_prefix(&format!("{ENV_PREFIX}ADDR="))
        .and_then(|addr| addr.trim_end().parse().ok())
        .unwrap_or_else(|| panic!("unexpected first line: {line:?}"));
    let mut service = control.started().await;

    // The program serves: session with the secret from the environment, state of its service.
    let mut client = Client::subscribed(addr, &session(addr).await).await;
    assert_eq!(client.state().await.seq, 1);
    // The service does not see the app secret.
    let secret_var = format!("{ENV_PREFIX}APP_SECRET");
    service.step(&format!("env={secret_var}")).await;
    assert_eq!(
        service.line().await,
        Some(format!("env={secret_var}:unset"))
    );
    let own_var = format!("{ENV_PREFIX}SERVICE_PROGRAM");
    service.step(&format!("env={own_var}")).await;
    assert_eq!(service.line().await, Some(format!("env={own_var}:set")));

    // Killed without any chance to clean up: the service sees its stdin close and exits itself.
    program.kill().await.unwrap();
    assert_eq!(service.line().await.as_deref(), Some("stdin-closed"));
    service.gone().await;
    // The address line was the only output on stdout.
    let mut rest = String::new();
    stdout.read_to_string(&mut rest).await.unwrap();
    assert_eq!(rest, "");
}

#[tokio::test]
async fn the_program_refuses_to_start_without_its_app_secret() {
    let control = Control::bind().await;
    let mut command = gateway_program(&control);
    command.env_remove(format!("{ENV_PREFIX}APP_SECRET"));
    let output = within("the program ends", command.output()).await.unwrap();
    assert!(!output.status.success());
    assert!(output.stdout.is_empty());
    control.no_start_within(Duration::from_millis(100)).await;
}

/// Ctrl-C ends the program in order: the service is asked to exit and the exit code is 0.
#[cfg(unix)]
#[tokio::test]
async fn an_interrupted_program_shuts_down_in_order() {
    let control = Control::bind().await;
    let mut program = gateway_program(&control).spawn().unwrap();
    let mut service = control.started().await;
    let mut line = String::new();
    let mut stdout = BufReader::new(program.stdout.take().unwrap());
    within("the address line", stdout.read_line(&mut line))
        .await
        .unwrap();

    let pid = program.id().unwrap().to_string();
    let interrupted = std::process::Command::new("kill")
        .args(["-INT", &pid])
        .status()
        .unwrap();
    assert!(interrupted.success());
    assert_eq!(service.line().await.as_deref(), Some("stdin-closed"));
    service.gone().await;
    let status = within("the program ends", program.wait()).await.unwrap();
    assert!(status.success(), "{status}");
}
