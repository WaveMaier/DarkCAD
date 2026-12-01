use darkbot_gateway::{
    clock,
    config::GatewayConfig,
    engine::{EngineFeed, SourceRegistry},
    feeds::UnixSocketFeed,
    http::{self, AppState},
    hub::StateHub,
    overview,
};
use std::sync::Arc;
use tracing::{info, warn};
use tracing_subscriber::EnvFilter;
fn engine_feeds(cfg: &GatewayConfig) -> Vec<Arc<dyn EngineFeed>> {
    cfg.feeds
        .iter()
        .enumerate()
        .map(|(i, f)| {
            UnixSocketFeed::owning(
                f.project,
                f.label,
                f.socket.clone(),
                cfg.limits.max_state_full_bytes as usize,
                darkbot_gateway::config::owned_topics(&cfg.feeds, i),
                f.auxiliary.is_some(),
            ) as Arc<dyn EngineFeed>
        })
        .collect()
}
#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    tracing_subscriber::fmt()
        .with_env_filter(
            EnvFilter::try_from_default_env()
                .unwrap_or_else(|_| EnvFilter::new("info,tower_http=warn")),
        )
        .init();
    let cfg = GatewayConfig::from_env()?;
    info!(bind=%cfg.bind,static_dir=?cfg.static_dir,"gateway configuration");
    if cfg.static_dir.is_none() {
        warn!("no SPA static dir; use Vite proxy");
    }
    let hub = Arc::new(StateHub::new(cfg.limits.max_state_full_bytes as usize));
    let registry = SourceRegistry::new();
    for feed in engine_feeds(&cfg) {
        darkbot_gateway::engine::spawn_supervisor(feed, hub.clone(), registry.clone(), &cfg);
    }
    let generation = overview::gateway_generation()?;
    // system.clock: the measuring service's last measurement, from one ClockHandle.
    match clock::ClockConfig::from_env() {
        Ok(c) => {
            clock::spawn_publisher(hub.clone(), &c, generation);
        }
        Err(e) => warn!(error = %e, "system.clock: no record directory"),
    }
    let state = AppState::new(cfg.clone(), hub.clone(), registry.clone());
    overview::spawn_publisher(hub, registry, &cfg, generation, Some(state.clone()));
    let app = http::router(state);
    let listener = tokio::net::TcpListener::bind(cfg.bind).await?;
    info!(bind=%cfg.bind,"gateway listening");
    axum::serve(listener, app)
        .with_graceful_shutdown(async {
            let _ = tokio::signal::ctrl_c().await;
        })
        .await?;
    Ok(())
}
