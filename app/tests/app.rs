//! The app as a program, with the real background service and the built frontend: a second start
//! stays one app, a hard kill leaves no process behind, and a service that cannot be started does
//! not take the app down.
//!
//! Before: `uv sync` in core/ and `npm run build` in frontend/. Under Linux the app needs a
//! display and a session bus: `dbus-run-session -- xvfb-run -a cargo test`.

use std::collections::HashMap;
use std::io::{BufRead, BufReader};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, ExitStatus, Stdio};
use std::sync::mpsc::{self, Receiver};
use std::sync::{Mutex, MutexGuard, PoisonError};
use std::time::{Duration, Instant};

use sysinfo::{Pid, ProcessRefreshKind, ProcessStatus, ProcessesToUpdate, System, UpdateKind};

/// A cold start of the system's web view on a build machine takes its time.
const WAIT: Duration = Duration::from_secs(90);

/// One app at a time: a second one would only show the first.
static ONE_APP: Mutex<()> = Mutex::new(());

fn one_app() -> MutexGuard<'static, ()> {
    ONE_APP.lock().unwrap_or_else(PoisonError::into_inner)
}

fn repo() -> &'static Path {
    Path::new(env!("CARGO_MANIFEST_DIR"))
        .parent()
        .expect("the app lies in the repository")
}

/// The `darkcad` program of the core, as `uv sync` installs it.
fn service_program() -> PathBuf {
    let venv = repo().join("core").join(".venv");
    let program = if cfg!(windows) {
        venv.join("Scripts").join("darkcad.exe")
    } else {
        venv.join("bin").join("darkcad")
    };
    assert!(
        program.is_file(),
        "{} is missing: run `uv sync` in core/",
        program.display()
    );
    program
}

fn frontend() -> PathBuf {
    let dist = repo().join("frontend").join("dist");
    assert!(
        dist.join("index.html").is_file(),
        "{} is missing: run `npm run build` in frontend/",
        dist.display()
    );
    dist
}

/// An empty directory of one test for the app data and the storage.
fn scratch(test: &str) -> PathBuf {
    let dir = Path::new(env!("CARGO_TARGET_TMPDIR")).join(test);
    if dir.exists() {
        std::fs::remove_dir_all(&dir).expect("the old scratch directory can be removed");
    }
    std::fs::create_dir_all(&dir).expect("the scratch directory can be created");
    dir
}

/// One process with what tells it apart from a later one with the same id.
type Started = u64;

fn processes() -> System {
    let mut system = System::new().expect("the process list can be read");
    system.refresh_processes_specifics(
        ProcessesToUpdate::All,
        true,
        ProcessRefreshKind::nothing().with_cmd(UpdateKind::Always),
    );
    system
}

/// A running app with the lines it has logged so far.
struct App {
    child: Child,
    lines: Receiver<String>,
    log: Vec<String>,
}

impl App {
    /// Starts the app the way an unbundled app is started: its parts come from the environment.
    /// The variable names are written out: they are the program's interface.
    fn start(test: &str, service: &Path, tune: &[(&str, &str)]) -> Self {
        let scratch = scratch(test);
        let mut child = Command::new(env!("CARGO_BIN_EXE_darkcad-app"))
            .env("DARKCAD_GATEWAY_SERVICE_PROGRAM", service)
            .env("DARKCAD_GATEWAY_SERVICE_ARGS", "dienst")
            .env("DARKCAD_GATEWAY_STATIC_DIR", frontend())
            .env("DARKCAD_APP_DATA", scratch.join("app-data"))
            .env("DARKCAD_ABLAGE", scratch.join("ablage"))
            .envs(tune.iter().copied())
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::piped())
            .spawn()
            .expect("the app starts");
        let mut stderr = BufReader::new(child.stderr.take().expect("stderr is captured"));
        let (seen, lines) = mpsc::channel();
        std::thread::spawn(move || {
            let mut line = Vec::new();
            while matches!(stderr.read_until(b'\n', &mut line), Ok(read) if read > 0) {
                // The system's libraries write there too, not always as UTF-8.
                if seen
                    .send(String::from_utf8_lossy(&line).into_owned())
                    .is_err()
                {
                    break;
                }
                line.clear();
            }
        });
        Self {
            child,
            lines,
            log: Vec::new(),
        }
    }

    /// Whether the app has logged a line with `text` by now.
    fn has_logged(&mut self, text: &str) -> bool {
        self.log.extend(self.lines.try_iter());
        self.log.iter().any(|line| line.contains(text))
    }

    /// Waits until the app has logged a line with `text`.
    fn logs(&mut self, text: &str) {
        let asked = Instant::now();
        while !self.has_logged(text) {
            assert!(
                asked.elapsed() < WAIT,
                "the app did not log \"{text}\". Its log:\n{}",
                self.log.concat()
            );
            std::thread::sleep(Duration::from_millis(50));
        }
    }

    fn is_running(&mut self) -> bool {
        matches!(self.child.try_wait(), Ok(None))
    }

    /// Waits until the app has ended by itself.
    fn ended(&mut self) -> ExitStatus {
        let asked = Instant::now();
        loop {
            if let Some(status) = self.child.try_wait().expect("the app can be waited for") {
                return status;
            }
            assert!(asked.elapsed() < WAIT, "the app did not end");
            std::thread::sleep(Duration::from_millis(50));
        }
    }

    /// Every process the app started, directly or through one of them.
    fn family(&self) -> HashMap<Pid, Started> {
        let system = processes();
        let mut family = HashMap::from([(Pid::from_u32(self.child.id()), 0)]);
        loop {
            let found = family.len();
            for (pid, process) in system.processes() {
                // Under Linux the threads are listed as well; they are no processes.
                let child = process.thread_kind().is_none()
                    && process
                        .parent()
                        .is_some_and(|parent| family.contains_key(&parent));
                if child {
                    family.insert(*pid, process.start_time());
                }
            }
            if family.len() == found {
                break;
            }
        }
        family.remove(&Pid::from_u32(self.child.id()));
        family
    }

    /// The processes of the background service among the app's family.
    fn service(&self) -> Vec<Pid> {
        let system = processes();
        let mut service: Vec<Pid> = self
            .family()
            .into_keys()
            .filter(|pid| {
                system
                    .process(*pid)
                    .is_some_and(|process| process.cmd().iter().any(|arg| arg == "dienst"))
            })
            .collect();
        service.sort();
        service
    }

    /// Ends the app the hard way, without any chance to clean up, and proves that every process
    /// it started is gone afterwards.
    fn kill_hard(mut self) {
        let family = self.family();
        self.child.kill().expect("the app can be killed");
        self.child.wait().expect("the app can be waited for");
        let asked = Instant::now();
        loop {
            let system = processes();
            let left: Vec<String> = family
                .iter()
                .filter_map(|(pid, started)| {
                    let process = system.process(*pid)?;
                    // An ended process nobody has collected yet is gone as well.
                    let there = process.start_time() == *started
                        && process.status() != ProcessStatus::Zombie;
                    there.then(|| format!("{pid} {:?}", process.cmd()))
                })
                .collect();
            if left.is_empty() {
                return;
            }
            assert!(
                asked.elapsed() < WAIT,
                "processes of the app are left behind: {left:?}"
            );
            std::thread::sleep(Duration::from_millis(50));
        }
    }
}

#[test]
fn a_second_start_shows_the_running_app_and_starts_nothing() {
    let _one = one_app();
    let mut first = App::start("second-start-first", &service_program(), &[]);
    // The real window has loaded the page, got its session and opened the stream.
    first.logs("client connected");
    let service = first.service();
    assert!(!service.is_empty(), "the app runs no background service");

    let mut second = App::start("second-start-second", &service_program(), &[]);
    assert!(second.ended().success());
    assert!(
        !second.has_logged("gateway listening"),
        "the second start started a gateway of its own"
    );

    first.logs("started a second time");
    assert!(first.is_running());
    assert_eq!(first.service(), service, "the background service changed");
    first.kill_hard();
}

#[test]
fn a_hard_kill_leaves_no_process_behind() {
    let _one = one_app();
    let mut app = App::start("hard-kill", &service_program(), &[]);
    app.logs("client connected");
    assert!(
        !app.service().is_empty(),
        "the app runs no background service"
    );
    app.kill_hard();
}

#[test]
fn a_service_that_cannot_be_started_does_not_take_the_app_down() {
    let _one = one_app();
    let missing = repo().join("no-such-program");
    let tune = [
        ("DARKCAD_GATEWAY_SERVICE_MAX_FAILURES", "2"),
        ("DARKCAD_GATEWAY_SERVICE_RESTART_BACKOFF_MS", "10"),
    ];
    let mut app = App::start("no-service", &missing, &tune);
    app.logs("background service is not restarted any more");
    // The window still gets its page and its stream; the reason is shown in a system dialog.
    app.logs("client connected");
    assert!(app.is_running());
    app.kill_hard();
}
