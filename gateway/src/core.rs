//! One call of the core: a fixed command line, bytes in over its standard input, bytes out.
//! Every command, query and file of the interface is such a call. The gateway reads none of
//! the bytes it passes on.

use std::io;
use std::process::Stdio;
use std::time::Duration;

use tokio::io::AsyncWriteExt;
use tokio::process::Command;

use crate::config::{self, GatewayConfig};

/// The console window Windows would open for a console program started from an app.
#[cfg(windows)]
const CREATE_NO_WINDOW: u32 = 0x0800_0000;

/// What a call of the core has answered.
pub(crate) struct Answer {
    /// The exit code; `None` if the core was ended from outside.
    pub code: Option<i32>,
    pub stdout: Vec<u8>,
    /// The error output as text: the reason of a refusal.
    pub stderr: String,
}

/// Calls the core with `line` after its configured arguments and `input` on its standard input.
/// A call that takes longer than the configured time is ended.
pub(crate) async fn call(cfg: &GatewayConfig, line: &[&str], input: Vec<u8>) -> io::Result<Answer> {
    let mut command = Command::new(&cfg.core_program);
    command
        .args(&cfg.core_args)
        .args(line)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        // The secret reaches the core only where an action needs it, on the standard input.
        .env_remove(config::app_secret_var())
        .kill_on_drop(true);
    #[cfg(windows)]
    command.creation_flags(CREATE_NO_WINDOW);
    let mut child = command.spawn()?;
    let stdin = child.stdin.take();
    // Written while the output is read: a core that answers before it has read everything
    // must not block on a full pipe.
    let write = async move {
        if let Some(mut stdin) = stdin {
            let _ = stdin.write_all(&input).await;
        }
    };
    let run = async {
        let ((), output) = tokio::join!(write, child.wait_with_output());
        output
    };
    let limit = Duration::from_millis(cfg.core_call_timeout_ms);
    let output = tokio::time::timeout(limit, run).await.map_err(|_| {
        io::Error::new(io::ErrorKind::TimedOut, "the core did not answer in time")
    })??;
    Ok(Answer {
        code: output.status.code(),
        stdout: output.stdout,
        stderr: String::from_utf8_lossy(&output.stderr).trim().to_owned(),
    })
}
