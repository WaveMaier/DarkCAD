//! `AI-K04` (the operator's approval of 30.11.2026): the AI service's
//! harness worker. On its own thread it looks every `BSC_AI_HARNESS_POLL_MS`
//! for a prompt no item answers yet and answers it with one run of Claude
//! Code (`claude -p`, the binary at the configured version and SHA-256,
//! signed by Anthropic's team), one run at a time:
//!
//! - before a run: the binary checked, the login a Claude subscription
//!   (`auth status`; another method: `AI_LOGIN_NOT_SUBSCRIPTION`, nothing
//!   runs), the monthly limit set and not reached (from the program's own
//!   counters), the session's provider Anthropic;
//! - the run: the locked arguments and the cleared environment of
//!   [`darkbot_bsc_execution::ai::harness`], an empty work directory of
//!   the session, the earlier turns and the prompt on its standard input;
//! - its lines become the session's transcript items as they come (texts,
//!   thinking summaries as the session shows them, tool calls); its end is
//!   counted into the cost ledger as the subscription's (not billed, the
//!   API equivalent by the price table) and closes the turn;
//! - the operator's stop (`bsc ai stop`), the time limit and the service's
//!   own stop interrupt it (SIGINT), and kill it after the grace time.
//!
//! AI-K10 (the operator's decision A of 01.12.2026): the AI settings' sign-in
//! of the harness, "subscription only" from the factory. "Subscription,
//! then API": a run whose subscription answers that its usage limit is
//! reached is run again on the API key (through the pass-through, billed),
//! and the runs go on the key until the limit's reset; "API only": every run
//! on the key, no login needed. A run on the key is counted by the
//! pass-through, answer by answer, never a second time here.
//!
//! The trading runtime is not touched: the harness is the AI service's
//! child, never the runtime's.

use crate::Service;
use darkbot_bsc_execution::ai::config::AiConfig;
use darkbot_bsc_execution::ai::cost::Usage;
use darkbot_bsc_execution::ai::harness::{self as h, Event, Paths, Way};
use darkbot_bsc_execution::ai::service::HarnessSeen;
use darkbot_bsc_execution::ai::sessions::{self, Item, Kind};
use darkbot_bsc_execution::ai::{
    HarnessAuth, ThinkingDisplay, attachments, budget, memory, notes, settings,
};
use std::io::{BufRead, BufReader, Read, Write};
use std::os::unix::fs::{DirBuilderExt, MetadataExt};
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::sync::Arc;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::mpsc;
use std::time::{Duration, Instant};

/// The check of the binary's signature: Anthropic's team (`Err`: why not).
pub type Signature = fn(&Path, &str) -> Result<(), String>;

/// `codesign --verify --strict` with the requirement that the leaf
/// certificate is the team's.
pub fn codesigned(binary: &Path, team_id: &str) -> Result<(), String> {
    let requirement =
        format!("=anchor apple generic and certificate leaf[subject.OU] = \"{team_id}\"");
    let out = Command::new("/usr/bin/codesign")
        .args(["--verify", "--strict", "-R", &requirement])
        .arg(binary)
        .env_clear()
        .env("PATH", "/usr/bin:/bin")
        .stdin(Stdio::null())
        .output()
        .map_err(|e| format!("codesign: {e}"))?;
    match out.status.success() {
        true => Ok(()),
        false => Err(format!(
            "HARNESS_SIGNATURE: {} is not signed by team {team_id}: {}",
            binary.display(),
            String::from_utf8_lossy(&out.stderr).trim()
        )),
    }
}

/// The worker: the AI owners' directory, the configuration, the harness's
/// places, the commit whose program memory a run is given, the signature
/// check.
pub struct Worker {
    pub sources: PathBuf,
    pub cfg: AiConfig,
    pub paths: Paths,
    pub commit: Option<String>,
    pub signature: Signature,
}

/// How a run ended before its end line.
#[derive(Clone, Debug, PartialEq, Eq)]
enum Cut {
    Operator,
    Timeout,
    ServiceStopped,
}

/// How one run ended: its end line, its cut, the subscription's limit it
/// met (AI-K10: the reset time named, if any), its exit, its error tail.
struct Ended {
    done: Option<Event>,
    cut: Option<Cut>,
    limited: Option<Option<u64>>,
    status: std::io::Result<std::process::ExitStatus>,
    stderr_tail: String,
}

impl Ended {
    /// AI-K10: the run failed on the subscription's usage limit (its event,
    /// or its failure's text); the reset time named, if any.
    fn limit(&self) -> Option<Option<u64>> {
        if self.cut.is_some() {
            return None;
        }
        match &self.done {
            Some(Event::Done { failed: false, .. }) => None,
            Some(Event::Done { detail, .. }) => self.limited.or_else(|| h::limit_of(detail)),
            _ => self.limited,
        }
    }
}

fn now() -> u64 {
    darkbot_bsc_record::observed_now().unwrap_or(0)
}

fn add(sum: &mut Usage, u: &Usage) {
    sum.input_tokens += u.input_tokens;
    sum.cache_write_5m_tokens += u.cache_write_5m_tokens;
    sum.cache_write_1h_tokens += u.cache_write_1h_tokens;
    sum.cache_read_tokens += u.cache_read_tokens;
    sum.output_tokens += u.output_tokens;
    sum.cache_write_unsplit_tokens += u.cache_write_unsplit_tokens;
}

/// A process's end within `limit`, else killed.
fn bounded_output(mut cmd: Command, limit: Duration) -> Result<(bool, String), String> {
    let mut child = cmd
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .spawn()
        .map_err(|e| e.to_string())?;
    let mut out = child.stdout.take().ok_or("no stdout")?;
    let reader = std::thread::spawn(move || {
        let mut text = String::new();
        let _ = out.by_ref().take(1 << 20).read_to_string(&mut text);
        text
    });
    let until = Instant::now() + limit;
    loop {
        match child.try_wait().map_err(|e| e.to_string())? {
            Some(status) => {
                let text = reader.join().unwrap_or_default();
                return Ok((status.success(), text));
            }
            None if Instant::now() >= until => {
                let _ = child.kill();
                let _ = child.wait();
                return Err(format!("no answer within {} ms", limit.as_millis()));
            }
            None => std::thread::sleep(Duration::from_millis(20)),
        }
    }
}

impl Worker {
    /// The binary's identity on file (a change is checked again).
    fn identity(&self) -> Option<(u64, u64, u64, i64, i64)> {
        std::fs::metadata(&self.paths.binary)
            .ok()
            .map(|m| (m.dev(), m.ino(), m.len(), m.mtime(), m.mtime_nsec()))
    }

    /// The binary's whole check: the configured SHA-256 and the team's
    /// signature.
    fn binary_checked(&self) -> Result<(), String> {
        h::binary_checked(&self.cfg, &self.paths.binary)?;
        (self.signature)(&self.paths.binary, &self.cfg.harness.team_id)
    }

    /// The login as `auth status` of the binary reports it.
    fn login(&self) -> Result<h::Login, String> {
        let mut cmd = Command::new(&self.paths.binary);
        cmd.args(h::STATUS_ARGS)
            .env_clear()
            .envs(h::env(&self.paths))
            .current_dir(&self.paths.home);
        // `auth status` ends with 1 when nobody is signed in; its JSON says so.
        let (_, text) = bounded_output(
            cmd,
            Duration::from_millis(self.cfg.harness.timeout_ms.min(30_000)),
        )
        .map_err(|e| format!("auth status: {e}"))?;
        h::login_of(&text)
    }

    /// The worker's loop until `stop`.
    pub fn run(&self, service: &Service, stop: &AtomicBool) {
        let poll = Duration::from_millis(self.cfg.harness.poll_ms);
        let beat = Duration::from_millis(self.cfg.limits.service_heartbeat_ms);
        let mut identity = None;
        let mut binary: Result<(), String> = Err("not checked yet".into());
        let mut checked_login: Option<Instant> = None;
        let mut seen: Option<HarnessSeen> = None;
        // AI-K10: until when the subscription's usage limit holds.
        let mut limited: Option<u64> = None;
        while !stop.load(Ordering::SeqCst) {
            let id = self.identity();
            if id != identity || id.is_none() {
                binary = self.binary_checked();
                identity = id;
                checked_login = None;
            }
            let waiting = match sessions::waiting(&self.sources) {
                Ok(w) => w,
                Err(e) => {
                    service.harness_noted(seen.clone(), None, Some(format!("the sessions: {e}")));
                    Vec::new()
                }
            };
            if checked_login.is_none_or(|t| t.elapsed() >= beat) || !waiting.is_empty() {
                let login = match &binary {
                    Ok(()) => self.login(),
                    Err(_) => Err("the binary is not as configured".into()),
                };
                let mut next = h::seen(&self.cfg, binary.clone(), login, now());
                next.subscription_limited_until_unix_ms = limited.filter(|until| now() < *until);
                checked_login = Some(Instant::now());
                // AI-K12: pending attachments past their period lapse.
                if let Err(e) = attachments::expire(&self.sources, &self.cfg, now()) {
                    service.harness_noted(None, None, Some(format!("the attachments: {e}")));
                }
                if seen.as_ref() != Some(&next) {
                    service.harness_noted(Some(next.clone()), None, None);
                }
                seen = Some(next);
            }
            if let (Some(prompt), Some(s)) = (waiting.first(), seen.clone()) {
                if let Some(until) = self.answer(service, stop, prompt, &s) {
                    limited = Some(until);
                    let mut next = s;
                    next.subscription_limited_until_unix_ms = Some(until);
                    service.harness_noted(Some(next.clone()), None, None);
                    seen = Some(next);
                }
                continue;
            }
            std::thread::sleep(poll);
        }
    }

    /// One item of the session (several when its text is above the item
    /// bound); a write that fails is noted.
    fn item(
        &self,
        service: &Service,
        sid: &str,
        kind: Kind,
        text: &str,
        model: Option<&str>,
        usage: Option<(Usage, u128)>,
    ) {
        let texts = h::pieces(text, self.cfg.limits.item_max_bytes);
        let last = texts.len() - 1;
        for (n, piece) in texts.into_iter().enumerate() {
            let u = if n == last { usage } else { None };
            if let Err(e) =
                sessions::append(&self.sources, &self.cfg, sid, kind, piece, model, u, now())
            {
                service.harness_noted(None, None, Some(format!("the transcript of {sid}: {e}")));
            }
        }
    }

    /// The way of a run, and the operator's choice of it (AI-K10), or what
    /// refuses it before it starts (its error item's text).
    fn admitted(&self, seen: &HarnessSeen, sid: &str) -> Result<(Way, HarnessAuth), String> {
        let s =
            settings::current(&self.sources).map_err(|e| format!("SETTINGS_UNREADABLE: {e}"))?;
        let auth = s.harness_auth_or(&self.cfg);
        let way = h::way(auth, seen, now())?;
        self.room(way)?;
        match sessions::session(&self.sources, sid) {
            Ok(Some(_)) => Ok((way, auth)),
            Ok(None) => Err(format!("{sid} is no session")),
            Err(e) => Err(format!("the session: {e}")),
        }
    }

    /// The monthly limit's room for a run of `way`: the subscription needs
    /// no key, the API a key set (AI-K10); the limit counts all the same.
    fn room(&self, way: Way) -> Result<(), String> {
        let s =
            settings::current(&self.sources).map_err(|e| format!("SETTINGS_UNREADABLE: {e}"))?;
        let key_set = match way {
            Way::Subscription => true,
            Way::Api => {
                let set: Vec<_> = (1..=self.cfg.key.slots)
                    .map(|slot| s.key_of(slot))
                    .filter(|k| k.present)
                    .collect();
                if !set.is_empty() && set.iter().all(|k| k.disabled == Some(true)) {
                    return Err(
                        "AI_KEYS_OFF: every API key set is switched off; switch one on in the AI settings"
                            .into(),
                    );
                }
                !set.is_empty()
            }
        };
        let b = budget::Budget::at(&self.sources, &self.cfg, &s, now())
            .map_err(|e| format!("LEDGER_UNREADABLE: {e}"))?;
        budget::admit(key_set, &b).map_err(|r| r.reason())
    }

    /// The system part of a run: the notes and the program memory's core.
    fn system(&self) -> String {
        let notes = notes::all(&self.sources)
            .map(|all| notes::run_part(&all, self.cfg.notes.run_max_bytes))
            .unwrap_or_default();
        let core = self
            .commit
            .as_deref()
            .and_then(|c| memory::entries(&self.sources, c).ok())
            .map(|e| memory::core(&e, self.cfg.memory.core_max_bytes))
            .unwrap_or_default();
        h::system_part(&notes, &core)
    }

    /// Answers `prompt` with one run (AI-K10: a second one on the API key
    /// when the subscription's usage limit refused the first and the
    /// operator chose "subscription, then API"). Until when the
    /// subscription's limit holds, when a run met it.
    fn answer(
        &self,
        service: &Service,
        stop: &AtomicBool,
        prompt: &Item,
        seen: &HarnessSeen,
    ) -> Option<u64> {
        let sid = prompt.session_id.as_str();
        let (way, auth) = match self.admitted(seen, sid) {
            Ok(w) => w,
            Err(why) => {
                self.item(service, sid, Kind::Error, &why, None, None);
                return None;
            }
        };
        let ended = self.run_once(service, stop, prompt, seen, way)?;
        let Some(resets) = (way == Way::Subscription).then(|| ended.limit()).flatten() else {
            self.close(service, sid, ended, way);
            return None;
        };
        let until = h::limited_until(resets, now(), self.cfg.harness.limit_pause_ms);
        if auth != HarnessAuth::SubscriptionThenApi {
            self.close(service, sid, ended, way);
            return Some(until);
        }
        // What the subscription's run used before its limit counts as its.
        if let Some(Event::Done { used, .. }) = &ended.done {
            self.counted(service, sid, used, Way::Subscription);
        }
        let mut next = seen.clone();
        next.subscription_limited_until_unix_ms = Some(until);
        service.harness_noted(Some(next.clone()), None, None);
        let said = format!(
            "AI_SUBSCRIPTION_LIMIT: the subscription's usage limit is reached until {}; the turn runs again on the API key (billed)",
            budget::utc_text(until)
        );
        self.item(service, sid, Kind::System, &said, None, None);
        if let Err(why) = self.room(Way::Api) {
            self.item(service, sid, Kind::Error, &why, None, None);
            return Some(until);
        }
        if let Some(ended) = self.run_once(service, stop, prompt, &next, Way::Api) {
            self.close(service, sid, ended, Way::Api);
        }
        Some(until)
    }

    /// One run of `prompt` signed in by `way`; none when it did not start
    /// (its error item written).
    fn run_once(
        &self,
        service: &Service,
        stop: &AtomicBool,
        prompt: &Item,
        seen: &HarnessSeen,
        way: Way,
    ) -> Option<Ended> {
        let sid = prompt.session_id.as_str();
        let session = match sessions::session(&self.sources, sid) {
            Ok(Some(s)) => s,
            _ => return None,
        };
        let earlier = sessions::items_before(&self.sources, sid, prompt.seq).unwrap_or_default();
        let mut input = h::prompt_text(&earlier, &prompt.text, self.cfg.harness.history_max_bytes);
        let mcp = h::mcp_config(&self.paths.controller, sid);
        let mut args = match h::run_args(&self.cfg, &session.settings, &mcp, &self.system()) {
            Ok(a) => a,
            Err(why) => {
                self.item(service, sid, Kind::Error, &why, None, None);
                return None;
            }
        };
        // AI-K12: the prompt's attachments go with it as one message of the
        // binary's stream format.
        if !prompt.attachments.is_empty() {
            let mut held = Vec::new();
            for id in &prompt.attachments {
                match (
                    attachments::get(&self.sources, id),
                    attachments::bytes(&self.sources, id),
                ) {
                    (Ok(Some(a)), Ok(Some(b))) => held.push((a, b)),
                    _ => {
                        let why = format!("AI_ATTACHMENT_GONE: {id} is not on file");
                        self.item(service, sid, Kind::Error, &why, None, None);
                        return None;
                    }
                }
            }
            let parts: Vec<h::Part<'_>> = held
                .iter()
                .map(|(a, b)| h::Part {
                    name: &a.name,
                    media_type: &a.media_type,
                    image: a.kind == attachments::Kind::Image,
                    bytes: b,
                })
                .collect();
            input = h::stream_input(&input, &parts) + "\n";
            args.extend(h::STREAM_INPUT_ARGS.iter().map(|a| a.to_string()));
        }
        let work = self.paths.work(sid);
        if let Err(e) = std::fs::DirBuilder::new()
            .recursive(true)
            .mode(0o700)
            .create(&work)
        {
            let why = format!("AI_HARNESS_WORK_DIR: {}: {e}", work.display());
            self.item(service, sid, Kind::Error, &why, None, None);
            return None;
        }
        let env = match way {
            Way::Subscription => h::env(&self.paths),
            Way::Api => h::api_env(&self.paths, self.cfg.pass_through_port, sid),
        };
        let spawned = Command::new(&self.paths.binary)
            .args(&args)
            .env_clear()
            .envs(env)
            .current_dir(&work)
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .spawn();
        let mut child = match spawned {
            Ok(c) => c,
            Err(e) => {
                let why = format!("AI_HARNESS_NOT_STARTED: {e}");
                self.item(service, sid, Kind::Error, &why, None, None);
                return None;
            }
        };
        service.harness_noted(Some(seen.clone()), Some(Some(sid.to_string())), None);
        let started = Instant::now();
        if let Some(mut stdin) = child.stdin.take() {
            std::thread::spawn(move || {
                let _ = stdin.write_all(input.as_bytes());
            });
        }
        let (tx, rx) = mpsc::channel::<String>();
        let stdout = child.stdout.take();
        let reader = std::thread::spawn(move || {
            if let Some(out) = stdout {
                for line in BufReader::new(out).lines() {
                    let Ok(line) = line else { break };
                    if tx.send(line).is_err() {
                        break;
                    }
                }
            }
        });
        let stderr = child.stderr.take();
        let errors = std::thread::spawn(move || {
            let mut text = String::new();
            if let Some(mut e) = stderr {
                let mut all = Vec::new();
                let _ = e.read_to_end(&mut all);
                let tail = &all[all.len().saturating_sub(2_000)..];
                text = String::from_utf8_lossy(tail).trim().to_string();
            }
            text
        });
        let poll = Duration::from_millis(self.cfg.harness.poll_ms);
        let timeout = Duration::from_millis(self.cfg.harness.timeout_ms);
        let grace = Duration::from_millis(self.cfg.harness.stop_grace_ms);
        let display = session.settings.thinking_display;
        let mut cut: Option<(Cut, Instant)> = None;
        let mut done: Option<Event> = None;
        let mut limited: Option<Option<u64>> = None;
        let mut killed = false;
        loop {
            match rx.recv_timeout(poll) {
                Ok(line) => match h::events_of(&line) {
                    Err(e) => self.item(
                        service,
                        sid,
                        Kind::System,
                        &format!("AI_HARNESS_LINE: {e}"),
                        None,
                        None,
                    ),
                    Ok(events) => {
                        for ev in events {
                            match ev {
                                Event::Text { model, text } => {
                                    self.item(service, sid, Kind::Text, &text, Some(&model), None)
                                }
                                Event::Thinking { model, text } => {
                                    if display != ThinkingDisplay::Off && !text.is_empty() {
                                        self.item(
                                            service,
                                            sid,
                                            Kind::ThinkingSummary,
                                            &text,
                                            Some(&model),
                                            None,
                                        )
                                    }
                                }
                                Event::ToolCall { model, name, input } => self.item(
                                    service,
                                    sid,
                                    Kind::ToolCall,
                                    &format!("{name} {input}"),
                                    Some(&model),
                                    None,
                                ),
                                Event::System(text) => {
                                    self.item(service, sid, Kind::System, &text, None, None)
                                }
                                Event::Limited { resets_unix_ms } => limited = Some(resets_unix_ms),
                                end @ Event::Done { .. } => done = Some(end),
                            }
                        }
                    }
                },
                Err(mpsc::RecvTimeoutError::Disconnected) => break,
                Err(mpsc::RecvTimeoutError::Timeout) => {}
            }
            if cut.is_none() {
                let why = if stop.load(Ordering::SeqCst) {
                    Some(Cut::ServiceStopped)
                } else if started.elapsed() >= timeout {
                    Some(Cut::Timeout)
                } else if sessions::stopped_after(&self.sources, sid, prompt.seq).unwrap_or(false) {
                    Some(Cut::Operator)
                } else {
                    None
                };
                if let Some(why) = why {
                    // SIGINT: the turn ends cleanly; the binary is the
                    // system's kill, the process the child's own id.
                    let _ = Command::new("/bin/kill")
                        .args(["-INT", &child.id().to_string()])
                        .env_clear()
                        .stdin(Stdio::null())
                        .stdout(Stdio::null())
                        .stderr(Stdio::null())
                        .status();
                    cut = Some((why, Instant::now()));
                }
            } else if let Some((_, at)) = &cut
                && !killed
                && at.elapsed() >= grace
            {
                let _ = child.kill();
                killed = true;
            }
        }
        let status = child.wait();
        let _ = reader.join();
        let stderr_tail = errors.join().unwrap_or_default();
        // No turn runs any more before its last item says how it ended: a
        // reader that sees that item never sees the turn as running.
        service.harness_noted(Some(seen.clone()), Some(None), None);
        Some(Ended {
            done,
            cut: cut.map(|(c, _)| c),
            limited,
            status,
            stderr_tail,
        })
    }

    /// What a run of `way` used, with its cost by the price table: a run on
    /// the subscription counted into the ledger as its (not billed); one on
    /// the API key was counted by the pass-through answer by answer, so
    /// only priced here (AI-K10). Its usage, its cost, whether estimated.
    fn counted(
        &self,
        service: &Service,
        sid: &str,
        used: &[darkbot_bsc_execution::ai::cost::Counted],
        way: Way,
    ) -> (Usage, u128, bool) {
        let mut usage = Usage::default();
        let mut cost: u128 = 0;
        let mut estimated = false;
        for c in used {
            let priced = match way {
                Way::Subscription => {
                    budget::count_subscription(&self.sources, &self.cfg, sid, c, now())
                        .map(|e| (e.usage, e.cost_pico_usd, e.estimated))
                }
                Way::Api => budget::price(&self.cfg, c).map(|p| (c.usage, p.pico_usd, p.estimated)),
            };
            match priced {
                Ok((u, pico, est)) => {
                    add(&mut usage, &u);
                    cost += pico;
                    estimated |= est;
                }
                Err(e) => service.harness_noted(None, None, Some(format!("the ledger: {e}"))),
            }
        }
        if way == Way::Subscription {
            service.ledger_moved();
        }
        (usage, cost, estimated)
    }

    /// The turn's last item: what the run used (counted by its way), and
    /// how it ended.
    fn close(&self, service: &Service, sid: &str, ended: Ended, way: Way) {
        let Ended {
            done,
            cut,
            status,
            stderr_tail,
            ..
        } = ended;
        let cut_text = |c: &Cut| match c {
            Cut::Operator => "the operator stopped the turn".to_string(),
            Cut::Timeout => format!(
                "AI_HARNESS_TIMEOUT: stopped after {} ms (BSC_AI_HARNESS_TIMEOUT_MS)",
                self.cfg.harness.timeout_ms
            ),
            Cut::ServiceStopped => {
                "AI_SERVICE_STOPPED: the AI service stopped during the turn".into()
            }
        };
        let Some(Event::Done {
            failed,
            detail,
            turns,
            duration_ms,
            used,
            ..
        }) = done
        else {
            let why = match &cut {
                Some(c) => cut_text(c),
                None => format!(
                    "AI_HARNESS_EXITED: the run ended without its result ({}){}",
                    status.map_or_else(|e| e.to_string(), |s| s.to_string()),
                    match stderr_tail.is_empty() {
                        true => String::new(),
                        false => format!(": {stderr_tail}"),
                    }
                ),
            };
            let kind = if cut == Some(Cut::Operator) {
                Kind::System
            } else {
                Kind::Error
            };
            return self.item(service, sid, kind, &why, None, None);
        };
        let (usage, cost, estimated) = self.counted(service, sid, &used, way);
        let model = used
            .first()
            .map(|c| c.model_id.as_str())
            .filter(|m| !m.is_empty());
        let equivalent =
            darkbot_bsc_execution::ai::config::micro_text(cost.div_ceil(1_000_000) as u64);
        let about = if estimated { "at most " } else { "" };
        let counted = match way {
            Way::Subscription => format!(
                "{turns} turns in {} s; Claude subscription, not billed (API equivalent {about}{equivalent} USD)",
                duration_ms / 1000,
            ),
            Way::Api => format!(
                "{turns} turns in {} s; API key, billed ({about}{equivalent} USD)",
                duration_ms / 1000,
            ),
        };
        let (kind, text) = match (&cut, failed) {
            (Some(c), _) => (
                if *c == Cut::Operator {
                    Kind::System
                } else {
                    Kind::Error
                },
                format!("{}; {counted}", cut_text(c)),
            ),
            (None, true) => (
                Kind::Error,
                format!("AI_HARNESS_FAILED: {detail}; {counted}"),
            ),
            (None, false) => (Kind::System, format!("Done: {counted}")),
        };
        self.item(service, sid, kind, &text, model, Some((usage, cost)));
    }
}

/// The worker on its own thread until `stop` is set; joined at the
/// service's end (its run interrupted first).
pub fn spawn(
    worker: Worker,
    service: Arc<Service>,
    stop: Arc<AtomicBool>,
) -> std::thread::JoinHandle<()> {
    std::thread::spawn(move || worker.run(&service, &stop))
}
