use std::path::PathBuf;

// The only source of the generated Rust types: ../protocol/schemas. Pure Rust (protox), no protoc.
fn main() -> Result<(), Box<dyn std::error::Error>> {
    let root = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../protocol/schemas");
    let files = [
        "darkbot/control/v1/topics.proto",
        "darkbot/control/v1/stream.proto",
        "darkbot/control/v1/commands.proto",
        "darkbot/control/v1/engine_feed.proto",
        "darkcad/v1/status.proto",
        "darkcad/v1/app.proto",
    ];
    // The whole schema directory: a change in any schema file regenerates the code.
    println!("cargo:rerun-if-changed={}", root.display());
    let fds = protox::compile(files.iter().map(|f| root.join(f)), [root.as_path()])?;
    let mut cfg = prost_build::Config::new();
    cfg.bytes(["."]);
    cfg.compile_fds(fds)?;
    Ok(())
}
