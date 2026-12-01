//! Generated types of the transport contract, package `darkbot.control.v1` (see build.rs).
#![allow(clippy::all)]

include!(concat!(env!("OUT_DIR"), "/darkbot.control.v1.rs"));

/// `Error` collides with `std::error::Error`; the gateway calls the wire message `WireError`.
pub use self::Error as WireError;
