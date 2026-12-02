//! Test helper, not part of the product: plays the background service for the tests of the
//! gateway. It writes `EngineFrame` messages to stdout (4-byte big-endian length, then the frame)
//! and exits when its stdin is closed, as the real service does.
//!
//! ```text
//! fake_service [control=<host:port>] [generations=<file>] [<step>...]
//! ```
//!
//! With `control=`, the helper first connects to that TCP address and writes the line
//! `pid=<its process id>`. Then the steps given as arguments run, in order, and after them every
//! line the helper receives over the control connection, as one step each. When that connection
//! is closed, or without one after the last argument, it stays idle, like a service whose state
//! does not change. When its stdin is closed it writes the line `stdin-closed` to the control
//! connection and exits with code 0.
//!
//! Steps:
//!
//! ```text
//! hello=<generation>     EngineHello with that generation
//! hello                  EngineHello with the generation from the file given by `generations=`:
//!                        the number in the file plus one, written back (a first start reads 0)
//! state=<seq>            StateFull with that seq, payload: a darkcad.v1.CoreStatus
//! state=<seq>,<bytes>    StateFull with that seq and a payload of <bytes> filler bytes
//! burst=<count>,<bytes>  <count> StateFull in a row, seq continuing after the last one sent
//! too-large=<seq>        StateTooLarge notice with that seq
//! foreign=<seq>          StateFull with the Hello's generation plus one (breaks the contract)
//! exit=<code>            exit at once with that code
//! stay                   ignore a closed stdin, so the gateway has to kill the process
//! env=<NAME>             write `env=<NAME>:set` or `env=<NAME>:unset` to the control connection
//! ```

use std::io::{BufRead, BufReader, Read, Write};
use std::net::{Shutdown, TcpStream};
use std::path::PathBuf;
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::Duration;

use bytes::Bytes;
use darkcad_gateway::darkcad::v1::{CoreStatus, StorageState};
use darkcad_gateway::darkcad::{PROJECT, TOPICS};
use darkcad_gateway::proto::{
    engine_frame, EngineFrame, EngineHello, StateFull, StateQuality, StateTooLarge,
};
use darkcad_gateway::SCHEMA_ID;
use prost::Message;

/// Set by the step `stay`: a closed stdin is ignored.
static STAY: AtomicBool = AtomicBool::new(false);

fn fail(what: &str) -> ! {
    eprintln!("fake_service: {what}");
    std::process::exit(2)
}

struct Service {
    control: Option<TcpStream>,
    generations: Option<PathBuf>,
    source_id: String,
    generation: u64,
    last_seq: u64,
}

impl Service {
    fn send(&self, msg: engine_frame::Msg) {
        let body = EngineFrame { msg: Some(msg) }.encode_to_vec();
        let mut out = std::io::stdout().lock();
        let written = out
            .write_all(&(body.len() as u32).to_be_bytes())
            .and_then(|()| out.write_all(&body))
            .and_then(|()| out.flush());
        if written.is_err() {
            // Nobody reads any more: the gateway is gone.
            std::process::exit(1);
        }
    }

    /// The persisted generation plus one, stored for the next start.
    fn next_generation(&self) -> u64 {
        let Some(file) = &self.generations else {
            fail("`hello` without a generation needs `generations=<file>`");
        };
        let stored = std::fs::read_to_string(file).unwrap_or_default();
        let next = stored.trim().parse::<u64>().unwrap_or(0) + 1;
        if std::fs::write(file, next.to_string()).is_err() {
            fail("cannot write the generation file");
        }
        next
    }

    fn hello(&mut self, generation: u64) {
        self.generation = generation;
        self.send(engine_frame::Msg::Hello(EngineHello {
            project: PROJECT as i32,
            schema_id: SCHEMA_ID.to_owned(),
            source_id: self.source_id.clone(),
            generation,
            topics: TOPICS.iter().map(|t| t.id as i32).collect(),
        }));
    }

    fn state(&mut self, generation: u64, seq: u64, payload: Vec<u8>) {
        self.last_seq = seq;
        self.send(engine_frame::Msg::State(StateFull {
            topic: TOPICS[0].id as i32,
            generation,
            seq,
            source_timestamp_unix_ns: 1,
            quality: StateQuality::Ok as i32,
            source_id: self.source_id.clone(),
            payload: Bytes::from(payload),
        }));
    }

    fn report(&self, line: &str) {
        if let Some(mut control) = self.control.as_ref() {
            // A test that closed its end does not wait for the line.
            let _ = writeln!(control, "{line}");
        }
    }

    fn step(&mut self, step: &str) {
        let (name, value) = step.split_once('=').unwrap_or((step, ""));
        if name == "env" {
            let state = if std::env::var_os(value).is_some() {
                "set"
            } else {
                "unset"
            };
            return self.report(&format!("env={value}:{state}"));
        }
        let numbers: Vec<u64> = value
            .split(',')
            .filter(|number| !number.is_empty())
            .map(|number| number.parse().unwrap_or_else(|_| fail(step)))
            .collect();
        let filler = |bytes: u64| vec![8u8; bytes as usize];
        match (name, numbers.as_slice()) {
            ("hello", []) => self.hello(self.next_generation()),
            ("hello", [generation]) => self.hello(*generation),
            ("state", [seq]) => {
                let status = CoreStatus {
                    core_version: "0.1.0".to_owned(),
                    storage_state: StorageState::Ok as i32,
                };
                self.state(self.generation, *seq, status.encode_to_vec());
            }
            ("state", [seq, bytes]) => self.state(self.generation, *seq, filler(*bytes)),
            ("burst", [count, bytes]) => {
                for _ in 0..*count {
                    self.state(self.generation, self.last_seq + 1, filler(*bytes));
                }
            }
            ("too-large", [seq]) => {
                self.last_seq = *seq;
                self.send(engine_frame::Msg::StateTooLarge(StateTooLarge {
                    topic: TOPICS[0].id as i32,
                    generation: self.generation,
                    seq: *seq,
                    source_timestamp_unix_ns: 1,
                    source_id: self.source_id.clone(),
                    payload_bytes: 300_000,
                }));
            }
            ("foreign", [seq]) => self.state(self.generation + 1, *seq, filler(4)),
            ("exit", [code]) => std::process::exit(*code as i32),
            ("stay", []) => STAY.store(true, Ordering::SeqCst),
            _ => fail(step),
        }
    }
}

/// Exits when stdin is closed, the way the gateway asks its service to stop.
fn watch_stdin(control: Option<TcpStream>) {
    std::thread::spawn(move || {
        let mut sink = [0u8; 64];
        while matches!(std::io::stdin().read(&mut sink), Ok(read) if read > 0) {}
        if STAY.load(Ordering::SeqCst) {
            return;
        }
        if let Some(mut control) = control {
            // A test that closed its end does not wait for the line.
            let _ = writeln!(control, "stdin-closed");
            // Windows drops unsent data when a process exits with an open socket: close the
            // sending side and give the line a moment to reach the test.
            let _ = control.shutdown(Shutdown::Write);
            let _ = control.set_read_timeout(Some(Duration::from_millis(200)));
            while matches!(control.read(&mut sink), Ok(read) if read > 0) {}
        }
        std::process::exit(0);
    });
}

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let option = |name: &str| {
        args.iter()
            .find_map(|arg| arg.strip_prefix(name)?.strip_prefix('='))
    };
    let control = option("control").map(|addr| {
        TcpStream::connect(addr).unwrap_or_else(|_| fail("cannot connect to the control address"))
    });
    let clone = |stream: &TcpStream| {
        stream
            .try_clone()
            .unwrap_or_else(|_| fail("cannot clone the control connection"))
    };
    let mut service = Service {
        control: control.as_ref().map(clone),
        generations: option("generations").map(PathBuf::from),
        source_id: format!("fake-service-{}", std::process::id()),
        generation: 0,
        last_seq: 0,
    };
    service.report(&format!("pid={}", std::process::id()));
    watch_stdin(control.as_ref().map(clone));

    let is_option = |arg: &&String| arg.starts_with("control=") || arg.starts_with("generations=");
    for step in args.iter().filter(|arg| !is_option(arg)) {
        service.step(step);
    }
    if let Some(control) = control {
        for line in BufReader::new(control).lines() {
            match line {
                Ok(step) => service.step(step.trim()),
                Err(_) => break,
            }
        }
    }
    // Idle like a healthy service without changes, until stdin is closed or the process is killed.
    loop {
        std::thread::park();
    }
}
