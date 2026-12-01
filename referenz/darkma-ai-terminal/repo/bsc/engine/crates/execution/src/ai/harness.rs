//! `AI-K04` (the operator's approval of 30.11.2026 of the proposal
//! `bsc/docs/6_VORSCHLAEGE/ai_k04_harness_claude_code.md`): the harness,
//! Claude Code, Anthropic's unchanged binary at the configured version,
//! run by the AI service as its child, non-interactive (`claude -p`),
//! signed in with the operator's own Claude subscription
//! (`darkbotctl bsc ai login` runs its `auth login`; the token is the
//! binary's, in the keychain entry of its own configuration directory:
//! nothing here ever sees it).
//!
//! What is here is what a run is made of, without a process: its place
//! ([`Paths`]), its environment (cleared: no API key, no token, no base
//! URL can reach it, so the subscription login is the one it can use),
//! its locked arguments ([`run_args`]: no built-in tool, the one MCP
//! server `bsc` of its session, nothing asks, nothing persists, no other
//! configuration), the login's state from `auth status` ([`login_of`]),
//! the prompt with the session's earlier turns ([`prompt_text`]), the
//! fixed system part with the model's notes and the program memory's core
//! ([`system_part`]), and its answer line by line ([`events_of`]). JSON
//! only at this edge: the MCP configuration it is handed and the lines it
//! writes are the binary's format.

use super::config::AiConfig;
use super::cost::{Counted, Usage};
use super::sessions::{Item, Kind};
use super::settings::SessionSettings;
use super::{HarnessAuth, Provider, service::HarnessSeen};
use serde_json::{Value, json};
use std::path::{Path, PathBuf};

/// Where the harness lives under the AI directory the controller names
/// (`~/.darkbot/bsc/ai`): the binary of each version, its own
/// configuration directory (the login), each session's empty work
/// directory.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Paths {
    pub binary: PathBuf,
    pub config_dir: PathBuf,
    pub work_root: PathBuf,
    /// The controller whose `bsc mcp <session_id>` is a run's one MCP
    /// server.
    pub controller: PathBuf,
    /// The operator's home (the keychain's and the controller's).
    pub home: PathBuf,
}

impl Paths {
    /// The places under `ai_dir` for `version`.
    pub fn under(ai_dir: &Path, version: &str, controller: &Path, home: &Path) -> Paths {
        Paths {
            binary: ai_dir.join("claude-code").join(version).join("claude"),
            config_dir: ai_dir.join("claude"),
            work_root: ai_dir.join("work"),
            controller: controller.to_path_buf(),
            home: home.to_path_buf(),
        }
    }

    /// The empty work directory of `session_id`'s runs.
    pub fn work(&self, session_id: &str) -> PathBuf {
        self.work_root.join(session_id)
    }
}

/// The whole environment of a harness process (the service starts it with
/// an empty one): no `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN`,
/// `CLAUDE_CODE_OAUTH_TOKEN`, `ANTHROPIC_BASE_URL` or profile, so a key
/// never takes the subscription's place; no update, no telemetry, no
/// error report, no feature flag.
pub fn env(paths: &Paths) -> Vec<(&'static str, String)> {
    vec![
        ("HOME", paths.home.display().to_string()),
        ("PATH", "/usr/bin:/bin".to_string()),
        ("CLAUDE_CONFIG_DIR", paths.config_dir.display().to_string()),
        ("CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC", "1".to_string()),
        ("DISABLE_UPDATES", "1".to_string()),
        ("DISABLE_AUTOUPDATER", "1".to_string()),
    ]
}

/// AI-K10: the header the pass-through counts a request's session by
/// (never sent to the provider).
pub const SESSION_HEADER: &str = "x-darkbot-session";

/// AI-K10: the key a run on the API key names: the pass-through puts the
/// operator's key in its place; this one never reaches the provider.
pub const API_PLACEHOLDER: &str = "darkbot-pass-through";

/// AI-K10: how one run signs in.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Way {
    /// The operator's Claude subscription (its login), straight to the
    /// provider; not billed.
    Subscription,
    /// The operator's API key: through the pass-through on the loopback
    /// (the key put in there, every answer counted); billed.
    Api,
}

/// AI-K10: the environment of a run on the API key: [`env`], the
/// pass-through at `port` of the loopback as the provider, its placeholder
/// key, and the session named in the header the pass-through counts by.
pub fn api_env(paths: &Paths, port: u16, session_id: &str) -> Vec<(&'static str, String)> {
    let mut all = env(paths);
    all.push(("ANTHROPIC_BASE_URL", format!("http://127.0.0.1:{port}")));
    all.push(("ANTHROPIC_API_KEY", API_PLACEHOLDER.to_string()));
    all.push((
        "ANTHROPIC_CUSTOM_HEADERS",
        format!("{SESSION_HEADER}: {session_id}"),
    ));
    all
}

/// AI-K10: the way of a run under the operator's choice `auth`, with the
/// harness as `seen` at `now_unix_ms`; `Err`: why none (its error item).
/// "Subscription, then API" takes the API key while the subscription
/// cannot run (not signed in, or its usage limit reached until a later
/// time); the binary is needed either way.
pub fn way(auth: HarnessAuth, seen: &HarnessSeen, now_unix_ms: u64) -> Result<Way, String> {
    let refusal = || match seen.state.as_str() {
        "NOT_SUBSCRIPTION" => seen.detail.clone(),
        state => format!("AI_HARNESS_{state}: {}", seen.detail),
    };
    if seen.state == "NOT_INSTALLED" {
        return Err(refusal());
    }
    let limited = seen
        .subscription_limited_until_unix_ms
        .is_some_and(|until| now_unix_ms < until);
    match auth {
        HarnessAuth::ApiOnly => Ok(Way::Api),
        HarnessAuth::SubscriptionOnly => match may_run(seen) {
            true => Ok(Way::Subscription),
            false => Err(refusal()),
        },
        HarnessAuth::SubscriptionThenApi => match may_run(seen) && !limited {
            true => Ok(Way::Subscription),
            false => Ok(Way::Api),
        },
    }
}

/// AI-K10: whether a run's failure text says the subscription's usage
/// limit is reached, and the reset time it names (`|<unix seconds>`).
pub fn limit_of(detail: &str) -> Option<Option<u64>> {
    let text = detail.to_ascii_lowercase();
    if !["usage limit", "hit your limit", "limit reached"]
        .iter()
        .any(|w| text.contains(w))
    {
        return None;
    }
    let resets = detail.split_once('|').and_then(|(_, rest)| {
        let digits: String = rest.chars().take_while(char::is_ascii_digit).collect();
        digits.parse::<u64>().ok().map(seconds_or_ms)
    });
    Some(resets)
}

/// A time the binary names in seconds or milliseconds, in milliseconds.
fn seconds_or_ms(n: u64) -> u64 {
    if n < 100_000_000_000 { n * 1000 } else { n }
}

/// AI-K10: until when the subscription is passed over: the reset time
/// named (when it is later than `now_unix_ms`), else `pause_ms` from now.
pub fn limited_until(resets: Option<u64>, now_unix_ms: u64, pause_ms: u64) -> u64 {
    resets
        .filter(|at| *at > now_unix_ms)
        .unwrap_or(now_unix_ms.saturating_add(pause_ms))
}

/// The arguments of `auth status` (its JSON).
pub const STATUS_ARGS: [&str; 3] = ["auth", "status", "--json"];

/// The MCP configuration of a run of `session_id`: the one server `bsc`,
/// the controller's `bsc mcp <session_id>` (its writes as the session's
/// permission and the operator's approvals allow, `AI-K07`).
pub fn mcp_config(controller: &Path, session_id: &str) -> String {
    json!({
        "mcpServers": {
            "bsc": {
                "type": "stdio",
                "command": controller.display().to_string(),
                "args": ["bsc", "mcp", session_id],
            }
        }
    })
    .to_string()
}

/// The locked arguments of one run with `settings` (the prompt comes on
/// the standard input): its model and effort, no built-in tool, only the
/// `bsc` MCP server of `mcp` and all its tools (what they may write is
/// theirs to decide), nothing that asks (anything that would ask is
/// refused), no session kept, no slash command, no settings file but its
/// own, its turns and its estimate bounded. Refused: a provider other than
/// Anthropic, a model the price table does not hold.
pub fn run_args(
    cfg: &AiConfig,
    settings: &SessionSettings,
    mcp: &str,
    system: &str,
) -> Result<Vec<String>, String> {
    if settings.provider != Provider::Anthropic {
        return Err(format!(
            "NOT_ANTHROPIC: the harness runs Anthropic's models; the session's provider is {}",
            settings.provider.name()
        ));
    }
    let model = cfg
        .model(&settings.model_id)
        .ok_or_else(|| format!("{} is no model of the price table", settings.model_id))?;
    let mut a: Vec<String> = [
        "-p",
        "--output-format",
        "stream-json",
        "--verbose",
        "--model",
        &model.id,
        "--effort",
        &settings.effort.name().to_ascii_lowercase(),
        "--settings",
        &json!({ "alwaysThinkingEnabled": settings.thinking }).to_string(),
        "--tools",
        "",
        "--strict-mcp-config",
        "--mcp-config",
        mcp,
        "--allowedTools",
        "mcp__bsc",
        "--permission-mode",
        "dontAsk",
        "--permission-prompts",
        "none",
        "--no-session-persistence",
        "--disable-slash-commands",
        "--restricted",
        "--max-turns",
        &cfg.harness.max_turns.to_string(),
        "--max-budget-usd",
        &super::config::micro_text(cfg.harness.max_budget_micro_usd),
    ]
    .iter()
    .map(|s| s.to_string())
    .collect();
    if !system.is_empty() {
        a.push("--append-system-prompt".into());
        a.push(system.into());
    }
    Ok(a)
}

/// `AI-K12`: the arguments of a run whose prompt carries attachments: its
/// standard input is one user message of the binary's stream format
/// ([`stream_input`]) in place of plain text.
pub const STREAM_INPUT_ARGS: [&str; 2] = ["--input-format", "stream-json"];

/// Standard base64 (with padding) of `bytes`.
pub fn base64(bytes: &[u8]) -> String {
    const A: &[u8; 64] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    let mut out = String::with_capacity(bytes.len().div_ceil(3) * 4);
    for c in bytes.chunks(3) {
        let n = (u32::from(c[0]) << 16)
            | (u32::from(*c.get(1).unwrap_or(&0)) << 8)
            | u32::from(*c.get(2).unwrap_or(&0));
        for (i, shift) in [18, 12, 6, 0].into_iter().enumerate() {
            match i <= c.len() {
                true => out.push(A[(n >> shift) as usize & 63] as char),
                false => out.push('='),
            }
        }
    }
    out
}

/// One attachment as a run hands it to the model: its name, media type,
/// whether it is an image, and its bytes.
pub struct Part<'a> {
    pub name: &'a str,
    pub media_type: &'a str,
    pub image: bool,
    pub bytes: &'a [u8],
}

/// `AI-K12`: the one user message of a run with attachments (the binary's
/// stream format, one line): the prompt's text, then each attachment in
/// its order, an image as a base64 image block, a text as a text block
/// with its name.
pub fn stream_input(text: &str, parts: &[Part<'_>]) -> String {
    let mut content = vec![json!({"type": "text", "text": text})];
    for p in parts {
        content.push(match p.image {
            true => json!({
                "type": "image",
                "source": {"type": "base64", "media_type": p.media_type, "data": base64(p.bytes)}
            }),
            false => json!({
                "type": "text",
                "text": format!(
                    "<attachment name=\"{}\" media_type=\"{}\">\n{}\n</attachment>",
                    p.name.replace('"', "'"),
                    p.media_type,
                    String::from_utf8_lossy(p.bytes)
                )
            }),
        });
    }
    json!({"type": "user", "message": {"role": "user", "content": content}}).to_string()
}

/// The login as `auth status` reports it.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Login {
    /// Signed in with a Claude subscription (`authMethod` `claude.ai`).
    Subscription { expires_unix_ms: Option<u64> },
    /// Not signed in.
    None,
    /// Signed in another way (e.g. a console account billed by usage):
    /// never run.
    Other(String),
}

/// Milliseconds since 1970 of an ISO 8601 UTC time
/// (`YYYY-MM-DDTHH:MM:SS[.fff]Z`).
fn iso_ms(text: &str) -> Option<u64> {
    let b = text.as_bytes();
    let digits = |from: usize, to: usize| -> Option<u64> {
        let s = text.get(from..to)?;
        s.bytes()
            .all(|c| c.is_ascii_digit())
            .then(|| s.parse().ok())?
    };
    if b.len() < 20
        || b[4] != b'-'
        || b[7] != b'-'
        || b[10] != b'T'
        || b[13] != b':'
        || b[16] != b':'
    {
        return None;
    }
    let (y, mo, d) = (digits(0, 4)?, digits(5, 7)?, digits(8, 10)?);
    let (h, mi, s) = (digits(11, 13)?, digits(14, 16)?, digits(17, 19)?);
    let rest = &text[19..];
    let ms = match rest.strip_prefix('.') {
        None if rest == "Z" => 0,
        None => return None,
        Some(f) => {
            let f = f.strip_suffix('Z')?;
            if f.is_empty() || f.len() > 9 || !f.bytes().all(|c| c.is_ascii_digit()) {
                return None;
            }
            format!("{f:0<3}")[..3].parse::<u64>().ok()?
        }
    };
    if !(1..=12).contains(&mo) || !(1..=31).contains(&d) || h > 23 || mi > 59 || s > 60 {
        return None;
    }
    let yy = if mo <= 2 { y as i64 - 1 } else { y as i64 };
    let era = yy.div_euclid(400);
    let yoe = yy.rem_euclid(400);
    let mp = (mo as i64 + 9) % 12;
    let doy = (153 * mp + 2) / 5 + d as i64 - 1;
    let days = era * 146_097 + yoe * 365 + yoe / 4 - yoe / 100 + doy - 719_468;
    u64::try_from(days)
        .ok()
        .map(|days| ((days * 24 + h) * 60 + mi) * 60_000 + s * 1000 + ms)
}

/// The login of `auth status`'s JSON. An expiry it cannot read is none
/// (the login itself still counts).
pub fn login_of(text: &str) -> Result<Login, String> {
    let v: Value =
        serde_json::from_str(text).map_err(|e| format!("auth status is no JSON: {e}"))?;
    let signed_in = v["loggedIn"]
        .as_bool()
        .ok_or("auth status names no loggedIn")?;
    let method = v["authMethod"]
        .as_str()
        .ok_or("auth status names no authMethod")?;
    if !signed_in {
        return Ok(Login::None);
    }
    if method != "claude.ai" {
        return Ok(Login::Other(method.to_string()));
    }
    let expires_unix_ms = match &v["loginExpiresAt"] {
        Value::Number(n) => n.as_u64().map(seconds_or_ms),
        Value::String(s) => iso_ms(s),
        _ => None,
    };
    Ok(Login::Subscription { expires_unix_ms })
}

/// What the app shows of the harness: its binary's check (`Err`: why it
/// is not installed as configured) and its login at `now_unix_ms`.
pub fn seen(
    cfg: &AiConfig,
    binary: Result<(), String>,
    login: Result<Login, String>,
    now_unix_ms: u64,
) -> HarnessSeen {
    let state = |state: &str, detail: String, expires: Option<u64>| HarnessSeen {
        state: state.to_string(),
        detail,
        login_expires_unix_ms: expires,
        subscription_limited_until_unix_ms: None,
    };
    if let Err(why) = binary {
        return state("NOT_INSTALLED", why, None);
    }
    match login {
        Err(why) => state("NOT_SIGNED_IN", format!("the login's state: {why}"), None),
        Ok(Login::None) => state(
            "NOT_SIGNED_IN",
            "sign in with /login in the AI terminal (or darkbotctl bsc ai login)".into(),
            None,
        ),
        Ok(Login::Other(method)) => state(
            "NOT_SUBSCRIPTION",
            format!(
                "AI_LOGIN_NOT_SUBSCRIPTION: signed in with {method}, not a Claude subscription; nothing runs (/logout, then /login)"
            ),
            None,
        ),
        Ok(Login::Subscription { expires_unix_ms }) => match expires_unix_ms {
            Some(at) if at <= now_unix_ms => state(
                "NOT_SIGNED_IN",
                "the login expired: /login in the AI terminal".into(),
                Some(at),
            ),
            Some(at) if at - now_unix_ms <= cfg.harness.login_warn_ms => state(
                "LOGIN_EXPIRES",
                "the login expires soon: renew it with /login in the AI terminal".into(),
                Some(at),
            ),
            at => state(
                "SIGNED_IN",
                "signed in with the Claude subscription".into(),
                at,
            ),
        },
    }
}

/// Whether a run may start under `seen`.
pub fn may_run(seen: &HarnessSeen) -> bool {
    seen.state == "SIGNED_IN" || seen.state == "LOGIN_EXPIRES"
}

/// The fixed frame of every run's system part.
pub const FRAME: &str = "You are Darkma, the assistant of the operator of DarkBot BSC. You reach the program only through the tools of the MCP server bsc; what they cannot do, you cannot do. Writes go through the operator's approval. Keep your own notes with the tool ai_note_write (a topic such as optimizer, open or decided, and a short text): what was discussed, what is open, where to go on. The newest note of each topic is given to every later run, also in other sessions.";

/// A run's system part: the frame, the model's notes (newest of each
/// topic first) and the program memory's core, each named.
pub fn system_part(notes: &str, core: &str) -> String {
    let mut out = String::from(FRAME);
    if !notes.is_empty() {
        out.push_str("\n\nYour notes (newest first):\n\n");
        out.push_str(notes);
    }
    if !core.is_empty() {
        out.push_str("\n\nThe program memory's core (each entry's place and first line; the tools read an entry whole):\n\n");
        out.push_str(core);
    }
    out
}

/// The prompt a run is given: the session's earlier turns (the operator's
/// prompts and the answers' texts, the newest whole items within
/// `max_bytes`, in their order) and then the prompt.
pub fn prompt_text(earlier: &[Item], prompt: &str, max_bytes: usize) -> String {
    let mut kept: Vec<String> = Vec::new();
    let mut used = 0;
    for item in earlier.iter().rev() {
        let who = match item.kind {
            Kind::Prompt => "operator",
            Kind::Text => "you",
            _ => continue,
        };
        let with = match item.attachments.len() {
            0 => String::new(),
            n => format!(" (with {n} attachments)"),
        };
        let block = format!("[{who}{with}]\n{}\n\n", item.text);
        if used + block.len() > max_bytes {
            break;
        }
        used += block.len();
        kept.push(block);
    }
    if kept.is_empty() {
        return prompt.to_string();
    }
    kept.reverse();
    format!(
        "<earlier-in-this-session>\n{}</earlier-in-this-session>\n\n{prompt}",
        kept.concat()
    )
}

/// One thing a run's line says.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Event {
    Text {
        model: String,
        text: String,
    },
    Thinking {
        model: String,
        text: String,
    },
    ToolCall {
        model: String,
        name: String,
        input: String,
    },
    /// Something the service names in the transcript (an MCP server that
    /// did not connect).
    System(String),
    /// AI-K10: the subscription's usage limit refused the run's requests
    /// (until the reset time named).
    Limited {
        resets_unix_ms: Option<u64>,
    },
    /// The run's end: failed or not, its last text, its turns, its time,
    /// its id and what each model used.
    Done {
        failed: bool,
        detail: String,
        turns: u64,
        duration_ms: u64,
        answer_id: String,
        used: Vec<Counted>,
    },
}

fn u(v: &Value, key: &str) -> u64 {
    v[key].as_u64().unwrap_or(0)
}

/// What one line of `--output-format stream-json` says (a line of another
/// type says nothing). Err: the line is no JSON object.
pub fn events_of(line: &str) -> Result<Vec<Event>, String> {
    let v: Value = serde_json::from_str(line).map_err(|e| format!("a line is no JSON: {e}"))?;
    if !v.is_object() {
        return Err("a line is no JSON object".into());
    }
    let mut out = Vec::new();
    match v["type"].as_str().unwrap_or_default() {
        "system" if v["subtype"] == "init" => {
            for s in v["mcp_servers"].as_array().into_iter().flatten() {
                let status = s["status"].as_str().unwrap_or("unknown");
                if status != "connected" {
                    out.push(Event::System(format!(
                        "the MCP server {} is {status}",
                        s["name"].as_str().unwrap_or("?")
                    )));
                }
            }
        }
        "rate_limit_event" => {
            let info = &v["rate_limit_info"];
            if info["status"] == "rejected" {
                out.push(Event::Limited {
                    resets_unix_ms: info["resetsAt"].as_u64().map(seconds_or_ms),
                });
            }
        }
        "assistant" => {
            let model = v["message"]["model"]
                .as_str()
                .unwrap_or_default()
                .to_string();
            for block in v["message"]["content"].as_array().into_iter().flatten() {
                match block["type"].as_str().unwrap_or_default() {
                    "text" => out.push(Event::Text {
                        model: model.clone(),
                        text: block["text"].as_str().unwrap_or_default().to_string(),
                    }),
                    "thinking" => out.push(Event::Thinking {
                        model: model.clone(),
                        text: block["thinking"].as_str().unwrap_or_default().to_string(),
                    }),
                    "tool_use" => out.push(Event::ToolCall {
                        model: model.clone(),
                        name: block["name"].as_str().unwrap_or_default().to_string(),
                        input: block["input"].to_string(),
                    }),
                    _ => {}
                }
            }
        }
        "result" => {
            let answer_id = v["session_id"].as_str().unwrap_or_default().to_string();
            let mut used: Vec<Counted> = v["modelUsage"]
                .as_object()
                .into_iter()
                .flatten()
                .map(|(model, m)| Counted {
                    model_id: model.clone(),
                    answer_id: answer_id.clone(),
                    usage: Usage {
                        input_tokens: u(m, "inputTokens"),
                        cache_read_tokens: u(m, "cacheReadInputTokens"),
                        cache_write_unsplit_tokens: u(m, "cacheCreationInputTokens"),
                        output_tokens: u(m, "outputTokens"),
                        ..Default::default()
                    },
                })
                .collect();
            if used.is_empty() && v["usage"].is_object() {
                // Without the per-model figures: the run's usage, priced
                // as a model the table does not name (its dearest).
                let w = &v["usage"];
                used.push(Counted {
                    model_id: String::new(),
                    answer_id: answer_id.clone(),
                    usage: Usage {
                        input_tokens: u(w, "input_tokens"),
                        cache_read_tokens: u(w, "cache_read_input_tokens"),
                        cache_write_unsplit_tokens: u(w, "cache_creation_input_tokens"),
                        output_tokens: u(w, "output_tokens"),
                        ..Default::default()
                    },
                });
            }
            let subtype = v["subtype"].as_str().unwrap_or_default();
            let failed = v["is_error"].as_bool().unwrap_or(true) || subtype != "success";
            let detail = match failed {
                false => String::new(),
                true => {
                    let errors: Vec<String> = v["errors"]
                        .as_array()
                        .into_iter()
                        .flatten()
                        .map(|e| e.as_str().map_or_else(|| e.to_string(), str::to_string))
                        .collect();
                    let said = v["result"].as_str().unwrap_or_default();
                    [subtype.to_string(), errors.join("; "), said.to_string()]
                        .into_iter()
                        .filter(|s| !s.is_empty())
                        .collect::<Vec<_>>()
                        .join(": ")
                }
            };
            out.push(Event::Done {
                failed,
                detail,
                turns: u(&v, "num_turns"),
                duration_ms: u(&v, "duration_ms"),
                answer_id,
                used,
            });
        }
        _ => {}
    }
    Ok(out)
}

/// `text` cut into pieces of at most `max_bytes` (at character
/// boundaries), each a transcript item of its own.
pub fn pieces(text: &str, max_bytes: usize) -> Vec<&str> {
    let mut out = Vec::new();
    let mut rest = text;
    while rest.len() > max_bytes {
        let mut at = max_bytes;
        while !rest.is_char_boundary(at) {
            at -= 1;
        }
        out.push(&rest[..at]);
        rest = &rest[at..];
    }
    if !rest.is_empty() || out.is_empty() {
        out.push(rest);
    }
    out
}

/// The SHA-256 of the file at `path`, lowercase hex.
pub fn file_sha256(path: &Path) -> Result<String, String> {
    use sha2::{Digest, Sha256};
    use std::io::Read;
    let mut f = std::fs::File::open(path).map_err(|e| format!("{}: {e}", path.display()))?;
    let mut h = Sha256::new();
    let mut buf = vec![0u8; 1 << 20];
    loop {
        let n = f
            .read(&mut buf)
            .map_err(|e| format!("{}: {e}", path.display()))?;
        if n == 0 {
            break;
        }
        h.update(&buf[..n]);
    }
    Ok(darkbot_bsc_record::hex(&h.finalize()))
}

/// The binary's check against the configuration: present, a regular
/// file of the operator, executable, its SHA-256 the configured one.
pub fn binary_checked(cfg: &AiConfig, binary: &Path) -> Result<(), String> {
    use std::os::unix::fs::{MetadataExt, PermissionsExt};
    let meta = std::fs::symlink_metadata(binary).map_err(|_| {
        format!(
            "{} {} is not installed at {} (darkbotctl bsc ai harness install)",
            cfg.harness.name,
            cfg.harness.version,
            binary.display()
        )
    })?;
    if !meta.is_file() || meta.permissions().mode() & 0o100 == 0 || meta.mode() & 0o022 != 0 {
        return Err(format!(
            "{} is no executable file only its owner may change",
            binary.display()
        ));
    }
    let sha = file_sha256(binary)?;
    match sha == cfg.harness.sha256 {
        true => Ok(()),
        false => Err(format!(
            "HARNESS_CHANGED: {} has SHA-256 {sha}, the configured {} {} has {}",
            binary.display(),
            cfg.harness.name,
            cfg.harness.version,
            cfg.harness.sha256
        )),
    }
}

#[cfg(test)]
mod tests {
    use super::super::config::tests::CONFIG;
    use super::super::{Effort, Permission, ThinkingDisplay};
    use super::*;

    fn cfg() -> AiConfig {
        AiConfig::parse(CONFIG).unwrap()
    }

    fn settings(provider: Provider) -> SessionSettings {
        SessionSettings {
            provider,
            model_id: "claude-opus-5-5".into(),
            effort: Effort::High,
            thinking: true,
            thinking_display: ThinkingDisplay::Summary,
            ultracode: false,
            permission: Permission::ReadOnly,
        }
    }

    /// AI-K04: a run's arguments hold every lock of the approved proposal
    /// (no built-in tool, only its session's bsc server, nothing asks,
    /// nothing persists, no slash command, no other configuration, its
    /// bounds) with the session's model and effort; another provider and a
    /// model outside the price table are refused; its environment holds
    /// no key, token, base URL or profile.
    #[test]
    fn a_run_is_locked_and_its_environment_holds_no_key() {
        let c = cfg();
        let p = Paths::under(
            Path::new("/h/.darkbot/bsc/ai"),
            &c.harness.version,
            Path::new("/r/ops/darkbotctl"),
            Path::new("/h"),
        );
        assert_eq!(
            p.binary,
            PathBuf::from("/h/.darkbot/bsc/ai/claude-code/2.1.332/claude")
        );
        let mcp = mcp_config(&p.controller, "s-1");
        let v: Value = serde_json::from_str(&mcp).unwrap();
        assert_eq!(v["mcpServers"].as_object().unwrap().len(), 1);
        assert_eq!(v["mcpServers"]["bsc"]["command"], "/r/ops/darkbotctl");
        assert_eq!(v["mcpServers"]["bsc"]["args"], json!(["bsc", "mcp", "s-1"]));
        let a = run_args(&c, &settings(Provider::Anthropic), &mcp, "frame").unwrap();
        let after = |flag: &str| a[a.iter().position(|x| x == flag).unwrap() + 1].clone();
        assert_eq!(a[0], "-p");
        assert_eq!(after("--model"), "claude-opus-5-5");
        assert_eq!(after("--effort"), "high");
        assert_eq!(after("--tools"), "");
        assert_eq!(after("--mcp-config"), mcp);
        assert_eq!(after("--allowedTools"), "mcp__bsc");
        assert_eq!(after("--permission-mode"), "dontAsk");
        assert_eq!(after("--permission-prompts"), "none");
        assert_eq!(after("--output-format"), "stream-json");
        assert_eq!(after("--max-turns"), "40");
        assert_eq!(after("--max-budget-usd"), "5");
        assert_eq!(after("--append-system-prompt"), "frame");
        assert_eq!(after("--settings"), "{\"alwaysThinkingEnabled\":true}");
        for flag in [
            "--strict-mcp-config",
            "--no-session-persistence",
            "--disable-slash-commands",
            "--restricted",
        ] {
            assert!(a.iter().any(|x| x == flag), "{flag}");
        }
        for loose in [
            "--dangerously-skip-permissions",
            "--bare",
            "--add-dir",
            "--resume",
        ] {
            assert!(!a.iter().any(|x| x == loose), "{loose}");
        }
        assert!(
            run_args(&c, &settings(Provider::Ollama), &mcp, "")
                .unwrap_err()
                .starts_with("NOT_ANTHROPIC")
        );
        let mut other = settings(Provider::Anthropic);
        other.model_id = "claude-x".into();
        assert!(run_args(&c, &other, &mcp, "").is_err());
        let e = env(&p);
        let names: Vec<&str> = e.iter().map(|(k, _)| *k).collect();
        assert_eq!(
            names,
            [
                "HOME",
                "PATH",
                "CLAUDE_CONFIG_DIR",
                "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC",
                "DISABLE_UPDATES",
                "DISABLE_AUTOUPDATER"
            ]
        );
        assert!(
            e.iter().all(|(k, _)| !k.contains("KEY")
                && !k.contains("TOKEN")
                && !k.contains("BASE_URL"))
        );
        assert_eq!(e[2].1, "/h/.darkbot/bsc/ai/claude");
    }

    /// AI-K04: the login's state: only a Claude subscription runs; another
    /// method is NOT_SUBSCRIPTION (AI_LOGIN_NOT_SUBSCRIPTION); the expiry
    /// (ISO or a number) warns within the configured time and stops at it;
    /// a missing binary is NOT_INSTALLED.
    /// AI-K10: the way of a run by the operator's choice: "subscription
    /// only" as before; "subscription, then API" on the key while the
    /// subscription cannot run or its limit holds; "API only" on the key
    /// without a login; never without the binary. A run on the key names
    /// the pass-through, its placeholder and its session, nothing else.
    #[test]
    fn a_run_takes_the_subscription_or_the_api_key_as_the_operator_chose() {
        let seen = |state: &str, limited: Option<u64>| HarnessSeen {
            state: state.into(),
            detail: "d".into(),
            login_expires_unix_ms: None,
            subscription_limited_until_unix_ms: limited,
        };
        use HarnessAuth::*;
        let signed = seen("SIGNED_IN", None);
        let out = seen("NOT_SIGNED_IN", None);
        let limited = seen("SIGNED_IN", Some(2_000));
        assert_eq!(way(SubscriptionOnly, &signed, 1_000), Ok(Way::Subscription));
        assert_eq!(
            way(SubscriptionOnly, &out, 1_000),
            Err("AI_HARNESS_NOT_SIGNED_IN: d".into())
        );
        assert_eq!(
            way(SubscriptionOnly, &limited, 1_000),
            Ok(Way::Subscription)
        );
        assert_eq!(
            way(SubscriptionThenApi, &signed, 1_000),
            Ok(Way::Subscription)
        );
        assert_eq!(way(SubscriptionThenApi, &out, 1_000), Ok(Way::Api));
        assert_eq!(way(SubscriptionThenApi, &limited, 1_000), Ok(Way::Api));
        assert_eq!(
            way(SubscriptionThenApi, &limited, 2_000),
            Ok(Way::Subscription)
        );
        assert_eq!(way(ApiOnly, &out, 1_000), Ok(Way::Api));
        for auth in HarnessAuth::ALL {
            assert_eq!(
                way(auth, &seen("NOT_INSTALLED", None), 1_000),
                Err("AI_HARNESS_NOT_INSTALLED: d".into())
            );
        }
        // The limit as the binary says it: its event, its result's text.
        let event = r#"{"type":"rate_limit_event","rate_limit_info":{"status":"rejected","resetsAt":1798632000,"rateLimitType":"five_hour"}}"#;
        assert_eq!(
            events_of(event).unwrap(),
            [Event::Limited {
                resets_unix_ms: Some(1_798_632_000_000)
            }]
        );
        let allowed =
            r#"{"type":"rate_limit_event","rate_limit_info":{"status":"allowed_warning"}}"#;
        assert_eq!(events_of(allowed).unwrap(), []);
        assert_eq!(
            limit_of("Claude AI usage limit reached|1798632000"),
            Some(Some(1_798_632_000_000))
        );
        assert_eq!(limit_of("You've hit your limit · resets 3pm"), Some(None));
        assert_eq!(limit_of("error_max_turns"), None);
        assert_eq!(limited_until(Some(5_000), 1_000, 60_000), 5_000);
        assert_eq!(limited_until(Some(500), 1_000, 60_000), 61_000);
        assert_eq!(limited_until(None, 1_000, 60_000), 61_000);
        let p = Paths::under(
            Path::new("/h/.darkbot/bsc/ai"),
            "2.1.332",
            Path::new("/r/ops/darkbotctl"),
            Path::new("/h"),
        );
        let api = api_env(&p, 18_781, "s-1");
        assert_eq!(&api[..env(&p).len()], env(&p).as_slice());
        assert_eq!(
            &api[env(&p).len()..],
            [
                ("ANTHROPIC_BASE_URL", "http://127.0.0.1:18781".to_string()),
                ("ANTHROPIC_API_KEY", "darkbot-pass-through".to_string()),
                (
                    "ANTHROPIC_CUSTOM_HEADERS",
                    "x-darkbot-session: s-1".to_string()
                ),
            ]
        );
        assert_eq!(
            super::super::budget::utc_text(1_798_632_000_250),
            "2026-12-30 12:00 UTC"
        );
    }

    #[test]
    fn only_a_subscription_login_runs_and_its_expiry_warns() {
        let c = cfg();
        let off = r#"{"loggedIn":false,"authMethod":"none","loginExpiresAt":null}"#;
        assert_eq!(login_of(off).unwrap(), Login::None);
        let console = r#"{"loggedIn":true,"authMethod":"console","loginExpiresAt":null}"#;
        assert_eq!(login_of(console).unwrap(), Login::Other("console".into()));
        let iso = r#"{"loggedIn":true,"authMethod":"claude.ai","loginExpiresAt":"2026-12-30T12:00:00.250Z"}"#;
        let at = 1_798_632_000_250;
        assert_eq!(
            login_of(iso).unwrap(),
            Login::Subscription {
                expires_unix_ms: Some(at)
            }
        );
        let secs = r#"{"loggedIn":true,"authMethod":"claude.ai","loginExpiresAt":1798632000}"#;
        assert_eq!(
            login_of(secs).unwrap(),
            Login::Subscription {
                expires_unix_ms: Some(1_798_632_000_000)
            }
        );
        assert!(login_of("nope").is_err());
        let day = 86_400_000;
        let s = |login: &str, now: u64| seen(&c, Ok(()), login_of(login), now);
        assert_eq!(s(iso, at - 30 * day).state, "SIGNED_IN");
        assert_eq!(s(iso, at - 2 * day).state, "LOGIN_EXPIRES");
        assert_eq!(s(iso, at).state, "NOT_SIGNED_IN");
        assert_eq!(s(off, 0).state, "NOT_SIGNED_IN");
        let other = s(console, 0);
        assert_eq!(other.state, "NOT_SUBSCRIPTION");
        assert!(other.detail.starts_with("AI_LOGIN_NOT_SUBSCRIPTION"));
        assert!(!may_run(&other));
        assert!(may_run(&s(iso, at - 2 * day)));
        let missing = seen(&c, Err("not there".into()), login_of(iso), 0);
        assert_eq!(
            (missing.state.as_str(), missing.detail.as_str()),
            ("NOT_INSTALLED", "not there")
        );
        let dir = std::env::temp_dir().join(format!("bsc-harness-bin-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let bin = dir.join("claude");
        assert!(
            binary_checked(&c, &bin)
                .unwrap_err()
                .contains("is not installed")
        );
        std::fs::write(&bin, b"#!/bin/sh\n").unwrap();
        use std::os::unix::fs::PermissionsExt;
        std::fs::set_permissions(&bin, std::fs::Permissions::from_mode(0o700)).unwrap();
        assert!(
            binary_checked(&c, &bin)
                .unwrap_err()
                .starts_with("HARNESS_CHANGED")
        );
        let _ = std::fs::remove_dir_all(&dir);
    }

    /// AI-K04: a run's answer: texts, thinking and tool calls with their
    /// model; an MCP server that did not connect; the end with what each
    /// model used and why it failed.
    #[test]
    fn a_runs_lines_become_its_items_and_its_usage() {
        let init = r#"{"type":"system","subtype":"init","mcp_servers":[{"name":"bsc","status":"failed"}]}"#;
        assert_eq!(
            events_of(init).unwrap(),
            [Event::System("the MCP server bsc is failed".into())]
        );
        let ok_init = r#"{"type":"system","subtype":"init","mcp_servers":[{"name":"bsc","status":"connected"}]}"#;
        assert!(events_of(ok_init).unwrap().is_empty());
        let msg = r#"{"type":"assistant","message":{"model":"claude-opus-5-5","content":[{"type":"thinking","thinking":"hm"},{"type":"text","text":"Hi"},{"type":"tool_use","name":"mcp__bsc__bsc_modules","input":{}}]}}"#;
        assert_eq!(
            events_of(msg).unwrap(),
            [
                Event::Thinking {
                    model: "claude-opus-5-5".into(),
                    text: "hm".into()
                },
                Event::Text {
                    model: "claude-opus-5-5".into(),
                    text: "Hi".into()
                },
                Event::ToolCall {
                    model: "claude-opus-5-5".into(),
                    name: "mcp__bsc__bsc_modules".into(),
                    input: "{}".into()
                },
            ]
        );
        let done = r#"{"type":"result","subtype":"success","is_error":false,"num_turns":2,"duration_ms":900,"session_id":"c-1","result":"Hi","modelUsage":{"claude-opus-5-5":{"inputTokens":10,"outputTokens":5,"cacheReadInputTokens":3,"cacheCreationInputTokens":2}}}"#;
        let Event::Done {
            failed,
            detail,
            turns,
            duration_ms,
            answer_id,
            used,
        } = events_of(done).unwrap().remove(0)
        else {
            panic!()
        };
        assert_eq!(
            (
                failed,
                detail.as_str(),
                turns,
                duration_ms,
                answer_id.as_str()
            ),
            (false, "", 2, 900, "c-1")
        );
        assert_eq!(used.len(), 1);
        assert_eq!(used[0].model_id, "claude-opus-5-5");
        assert_eq!(
            (
                used[0].usage.input_tokens,
                used[0].usage.output_tokens,
                used[0].usage.cache_read_tokens,
                used[0].usage.cache_write_unsplit_tokens
            ),
            (10, 5, 3, 2)
        );
        let cut = r#"{"type":"result","subtype":"error_max_turns","is_error":true,"num_turns":40,"usage":{"input_tokens":7,"output_tokens":1}}"#;
        let Event::Done {
            failed,
            detail,
            used,
            ..
        } = events_of(cut).unwrap().remove(0)
        else {
            panic!()
        };
        assert!(failed);
        assert_eq!(detail, "error_max_turns");
        assert_eq!(
            (used[0].model_id.as_str(), used[0].usage.input_tokens),
            ("", 7)
        );
        assert!(
            events_of(r#"{"type":"user","message":{}}"#)
                .unwrap()
                .is_empty()
        );
        assert!(events_of("[1]").is_err());
        assert!(events_of("x").is_err());
    }

    /// AI-K04/K11: a run is given the session's earlier prompts and texts
    /// (the newest whole items within the bound) and its system part names
    /// the notes and the program memory.
    #[test]
    fn a_run_is_given_the_earlier_turns_the_notes_and_the_memory() {
        let item = |seq: u64, kind: Kind, text: &str| {
            let mut i = super::super::sessions::tests::item(seq, kind, text);
            i.session_id = "s-1".into();
            i
        };
        let earlier = [
            item(1, Kind::Prompt, "first"),
            item(2, Kind::ThinkingSummary, "hidden"),
            item(3, Kind::Text, "answer one"),
            item(4, Kind::Prompt, "second"),
            item(5, Kind::Text, "answer two"),
        ];
        let all = prompt_text(&earlier, "now", 10_000);
        assert_eq!(
            all,
            "<earlier-in-this-session>\n[operator]\nfirst\n\n[you]\nanswer one\n\n[operator]\nsecond\n\n[you]\nanswer two\n\n</earlier-in-this-session>\n\nnow"
        );
        let newest = prompt_text(&earlier, "now", 20);
        assert!(
            newest.contains("answer two") && !newest.contains("second"),
            "{newest}"
        );
        assert_eq!(prompt_text(&earlier, "now", 0), "now");
        let s = system_part("[n000001 open 1]\nask\n\n", "1 a.md:1 A\n");
        assert!(s.starts_with(FRAME));
        assert!(s.contains("Your notes (newest first):\n\n[n000001 open 1]"));
        assert!(s.contains("program memory's core"));
        assert_eq!(system_part("", ""), FRAME);
        let mut with = item(6, Kind::Prompt, "see");
        with.attachments = vec!["a-1".into(), "a-2".into()];
        assert!(
            prompt_text(&[with], "now", 1_000).contains("[operator (with 2 attachments)]\nsee")
        );
        assert_eq!(base64(b""), "");
        assert_eq!(base64(b"f"), "Zg==");
        assert_eq!(base64(b"fo"), "Zm8=");
        assert_eq!(base64(b"foo"), "Zm9v");
        assert_eq!(base64(b"foobar"), "Zm9vYmFy");
        let line = stream_input(
            "look",
            &[
                Part {
                    name: "a.png",
                    media_type: "image/png",
                    image: true,
                    bytes: b"\x89PNG",
                },
                Part {
                    name: "l\"og.txt",
                    media_type: "text/plain",
                    image: false,
                    bytes: b"x\ny",
                },
            ],
        );
        assert!(!line.contains('\n'));
        let v: Value = serde_json::from_str(&line).unwrap();
        assert_eq!(
            (v["type"].as_str(), v["message"]["role"].as_str()),
            (Some("user"), Some("user"))
        );
        let c = v["message"]["content"].as_array().unwrap();
        assert_eq!(c[0], json!({"type": "text", "text": "look"}));
        assert_eq!(
            c[1],
            json!({"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "iVBORw=="}})
        );
        assert_eq!(
            c[2]["text"],
            "<attachment name=\"l'og.txt\" media_type=\"text/plain\">\nx\ny\n</attachment>"
        );
        assert_eq!(pieces("abcdef", 4), ["abcd", "ef"]);
        assert_eq!(pieces("ääa", 3), ["ä", "äa"]);
        assert_eq!(pieces("", 4), [""]);
    }
}
