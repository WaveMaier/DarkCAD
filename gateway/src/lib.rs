//! Gateway between the app window and the background service.
//!
//! It starts the service as a child process, keeps the latest value of every topic the service
//! reports and pushes it over one WebSocket to the window. Commands come back as single HTTP
//! requests. The gateway is transport only: it holds no domain logic and decides nothing about
//! the domain.
//!
//! [`start`] runs the gateway inside the calling program and returns its [`Gateway`] handle.

mod command;
mod config;
mod core;
pub mod darkcad;
mod feed;
mod files;
mod http;
mod hub;
pub mod proto;
mod query;
mod session;
pub mod topics;
mod ws;

use std::future::Future;
use std::net::{Ipv4Addr, SocketAddr};
use std::sync::Arc;
use std::time::{SystemTime, UNIX_EPOCH};

use thiserror::Error;
use tokio::net::TcpListener;
use tokio::sync::watch;
use tokio::task::JoinHandle;
use tracing::{error, info};

pub use config::{ConfigError, GatewayConfig};
pub use session::APP_SECRET_HEADER;

/// Major version of the wire protocol. A client with another major is refused in the Welcome.
pub const PROTOCOL_MAJOR: u32 = 1;
/// Minor version of the wire protocol. Minors only add optional fields and never refuse a client.
pub const PROTOCOL_MINOR: u32 = 0;
/// Fingerprint of the schema files (protocol/scripts/schema-id.sh). The frontend carries the
/// same value; the background service has to announce it in its Hello.
pub const SCHEMA_ID: &str = include_str!("../../protocol/schema_id.txt");

/// Why the gateway did not start.
#[derive(Debug, Error)]
pub enum StartError {
    #[error(transparent)]
    Config(#[from] ConfigError),
    #[error("cannot listen on the loopback interface: {0}")]
    Listen(std::io::Error),
}

/// A running gateway. Dropping the handle shuts the gateway down as well, without waiting for it.
pub struct Gateway {
    addr: SocketAddr,
    shutdown: watch::Sender<bool>,
    give_up: watch::Receiver<Option<String>>,
    feed: JoinHandle<()>,
    server: JoinHandle<()>,
}

impl Gateway {
    /// The loopback address the gateway listens on, with the port the system picked.
    pub fn addr(&self) -> SocketAddr {
        self.addr
    }

    /// Completes once the gateway stops restarting the background service, with the reason as a
    /// text for the user. It never completes as long as the service runs or is being restarted.
    pub fn gave_up(&self) -> impl Future<Output = String> + Send + 'static {
        let mut give_up = self.give_up.clone();
        async move {
            let reason = match give_up.wait_for(Option::is_some).await {
                Ok(reason) => reason.clone(),
                Err(_) => None,
            };
            match reason {
                Some(reason) => reason,
                // The gateway was shut down without ever giving up.
                None => std::future::pending().await,
            }
        }
    }

    /// Shuts the gateway down and returns when the background service is gone and the port is
    /// closed. The service gets its closed stdin and a grace period, then it is killed.
    pub async fn shutdown(self) {
        self.shutdown.send_replace(true);
        // A task that panicked has reported that itself; there is nothing left to stop then.
        let _ = self.feed.await;
        let _ = self.server.await;
    }
}

/// Starts the gateway: binds the loopback port, starts the background service and serves until
/// the returned handle is shut down or dropped. Has to be called inside a Tokio runtime.
pub async fn start(config: GatewayConfig) -> Result<Gateway, StartError> {
    config.validate()?;
    let listener = TcpListener::bind((Ipv4Addr::LOCALHOST, config.port))
        .await
        .map_err(StartError::Listen)?;
    let addr = listener.local_addr().map_err(StartError::Listen)?;
    let (shutdown, stop) = watch::channel(false);
    let hub = Arc::new(hub::StateHub::new(config.max_state_full_bytes as usize));
    let (gave_up, give_up) = watch::channel(None);
    let feed = feed::spawn(config.clone(), hub.clone(), stop.clone(), gave_up);
    let router = http::router(http::AppState::new(config, hub, addr, stop.clone()));
    let server = tokio::spawn(async move {
        let mut stop = stop;
        let served = axum::serve(listener, router)
            .with_graceful_shutdown(async move { shutdown_requested(&mut stop).await });
        if let Err(e) = served.await {
            error!(error = %e, "gateway server failed");
        }
    });
    info!(%addr, "gateway listening");
    Ok(Gateway {
        addr,
        shutdown,
        give_up,
        feed,
        server,
    })
}

/// Completes when the gateway shuts down: the handle asked for it or was dropped.
async fn shutdown_requested(stop: &mut watch::Receiver<bool>) {
    // An error means the handle is gone, which is a shutdown as well.
    let _ = stop.wait_for(|stop| *stop).await;
}

fn unix_ns_now() -> i64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .ok()
        .and_then(|since| i64::try_from(since.as_nanos()).ok())
        .unwrap_or(0)
}

#[cfg(test)]
mod tests {
    #[test]
    fn schema_id_is_a_bare_sha256() {
        assert_eq!(
            super::SCHEMA_ID.len(),
            64,
            "schema_id.txt must hold exactly the id, no newline"
        );
        assert!(super::SCHEMA_ID.bytes().all(|b| b.is_ascii_hexdigit()));
    }
}
