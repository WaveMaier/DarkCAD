//! The gateway as a program: configuration from the environment, one line with the bound address
//! on stdout, logs on stderr, shutdown on Ctrl-C.

use std::io::Write;
use std::process::ExitCode;

use darkcad_gateway::darkcad::ENV_PREFIX;
use darkcad_gateway::GatewayConfig;

#[tokio::main]
async fn main() -> ExitCode {
    tracing_subscriber::fmt()
        .with_writer(std::io::stderr)
        .init();
    match run().await {
        Ok(()) => ExitCode::SUCCESS,
        Err(e) => {
            tracing::error!(error = %e, "gateway stopped");
            ExitCode::FAILURE
        }
    }
}

async fn run() -> Result<(), Box<dyn std::error::Error>> {
    let gateway = darkcad_gateway::start(GatewayConfig::from_env()?).await?;
    // The only line on stdout: the caller learns the picked port from it.
    let announced = writeln!(std::io::stdout(), "{ENV_PREFIX}ADDR={}", gateway.addr());
    let interrupted = match announced {
        Ok(()) => tokio::signal::ctrl_c().await,
        Err(e) => Err(e),
    };
    gateway.shutdown().await;
    Ok(interrupted?)
}
