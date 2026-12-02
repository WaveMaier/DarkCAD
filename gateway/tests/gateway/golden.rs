//! The golden bytes of the contract read the same in every language. This is Rust's side.

use darkcad_gateway::darkcad::v1::CoreStatus;
use darkcad_gateway::proto::{engine_frame, CommandRequest, EngineFrame};
use prost::Message as _;
use serde_json::Value;

fn spec(name: &str) -> Value {
    let text = include_str!("../../../protocol/golden/golden.json");
    serde_json::from_str::<Value>(text).expect("golden.json is JSON")[name].clone()
}

fn bytes(hex: &str) -> Vec<u8> {
    (0..hex.len())
        .step_by(2)
        .map(|i| u8::from_str_radix(&hex[i..i + 2], 16).expect("hex digits"))
        .collect()
}

fn hex(data: &[u8]) -> String {
    data.iter().map(|b| format!("{b:02x}")).collect()
}

fn text(value: &Value) -> &str {
    value.as_str().expect("a string")
}

/// A 64-bit value, which golden.json holds as a string.
fn wide(value: &Value) -> i128 {
    text(value).parse().expect("a number as string")
}

#[test]
fn reads_the_engine_hello() {
    let want = spec("engine_hello");
    let frame = EngineFrame::decode(bytes(text(&want["bytes_hex"])).as_slice()).expect("decodes");
    let Some(engine_frame::Msg::Hello(hello)) = frame.msg else {
        panic!("expected a hello");
    };
    assert_eq!(i64::from(hello.project), want["project"].as_i64().unwrap());
    assert_eq!(hello.schema_id, text(&want["schema_id"]));
    assert_eq!(hello.source_id, text(&want["source_id"]));
    assert_eq!(i128::from(hello.generation), wide(&want["generation"]));
    let topics: Vec<i64> = hello.topics.iter().map(|t| i64::from(*t)).collect();
    let wanted: Vec<i64> = want["topics"]
        .as_array()
        .unwrap()
        .iter()
        .map(|t| t.as_i64().unwrap())
        .collect();
    assert_eq!(topics, wanted);
}

#[test]
fn reads_the_core_status() {
    let want = spec("core_status");
    let status = CoreStatus::decode(bytes(text(&want["bytes_hex"])).as_slice()).expect("decodes");
    assert_eq!(status.core_version, text(&want["core_version"]));
    assert_eq!(
        i64::from(status.storage_state),
        want["storage_state"].as_i64().unwrap()
    );
}

#[test]
fn reads_the_full_state() {
    let want = spec("state_full");
    let frame = EngineFrame::decode(bytes(text(&want["bytes_hex"])).as_slice()).expect("decodes");
    let Some(engine_frame::Msg::State(state)) = frame.msg else {
        panic!("expected a state");
    };
    assert_eq!(i64::from(state.topic), want["topic"].as_i64().unwrap());
    assert_eq!(i128::from(state.generation), wide(&want["generation"]));
    assert_eq!(i128::from(state.seq), wide(&want["seq"]));
    assert_eq!(
        i128::from(state.source_timestamp_unix_ns),
        wide(&want["source_timestamp_unix_ns"])
    );
    assert_eq!(i64::from(state.quality), want["quality"].as_i64().unwrap());
    assert_eq!(state.source_id, text(&want["source_id"]));
    let payload = spec(text(&want["payload"]));
    assert_eq!(hex(&state.payload), text(&payload["bytes_hex"]));
}

#[test]
fn reads_the_command_request() {
    let want = spec("command_request");
    let request =
        CommandRequest::decode(bytes(text(&want["bytes_hex"])).as_slice()).expect("decodes");
    assert_eq!(
        i64::from(request.project),
        want["project"].as_i64().unwrap()
    );
    assert_eq!(request.request_id, text(&want["request_id"]));
    assert_eq!(request.action, text(&want["action"]));
    assert_eq!(request.resource_id, text(&want["resource_id"]));
    let expected = request.expected.expect("an expected version");
    assert_eq!(
        expected.content_version,
        text(&want["expected_content_version"])
    );
    assert_eq!(hex(&request.params), text(&want["params_hex"]));
    assert_eq!(
        i128::from(request.issued_at_unix_ns),
        wide(&want["issued_at_unix_ns"])
    );
}
