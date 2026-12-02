//! The one module that is specific to DarkCAD: its names, its topic table and its action
//! allowlist. Every other module of the gateway is product-neutral and reads them from here.

use crate::proto::{ProjectId, TopicClass, TopicId};
use crate::topics::TopicSpec;

/// Generated payload types of the package `darkcad.v1`. The gateway forwards payloads as bytes
/// and never reads them; the types are here for the programs that link this library.
#[allow(clippy::all, rustdoc::all)]
pub mod v1 {
    include!(concat!(env!("OUT_DIR"), "/darkcad.v1.rs"));
}

/// Prefix of every environment variable of the gateway and of the address line its binary prints.
pub const ENV_PREFIX: &str = "DARKCAD_GATEWAY_";

/// Request header that carries the app secret on `GET /api/v1/session`.
pub const APP_SECRET_HEADER: &str = "x-darkcad-app-secret";

/// Name of the session cookie.
pub const SESSION_COOKIE: &str = "darkcad_session";

/// The project the background service has to announce in its `EngineHello`.
pub const PROJECT: ProjectId = ProjectId::Darkcad;

/// Topic table. It has to match `protocol/schemas/darkbot/control/v1/topics.proto` and
/// `frontend/src/core/realtime/topicTable.ts`.
pub const TOPICS: &[TopicSpec] = &[TopicSpec {
    id: TopicId::DarkcadStatus,
    class: TopicClass::State,
    project: ProjectId::Darkcad,
    wire_name: "darkcad.status",
    payload_type: "darkcad.v1.CoreStatus",
}];

/// An action the gateway passes on to the core. This phase has none, so the type has no value and
/// nothing can pass the allowlist. The first action adds its variant here; the compiler then asks
/// for its fixed call of the core in the command inlet.
#[derive(Debug, Clone, Copy)]
pub enum AllowedAction {}

/// Action allowlist: the only names `CommandRequest.action` may carry, each with its action.
pub const ALLOWED_ACTIONS: &[(&str, AllowedAction)] = &[];

#[cfg(test)]
mod tests {
    use super::*;
    use crate::topics;

    #[test]
    fn the_table_holds_exactly_the_status_topic() {
        let table = topics::descriptors();
        assert_eq!(table.len(), 1);
        let status = &table[0];
        assert_eq!(status.topic, 90);
        assert_eq!(status.class, TopicClass::State as i32);
        assert_eq!(status.project, ProjectId::Darkcad as i32);
        assert_eq!(status.wire_name, "darkcad.status");
        assert_eq!(status.payload_type, "darkcad.v1.CoreStatus");
        assert!(status.available);
    }

    #[test]
    fn no_action_is_allowed_in_this_phase() {
        assert!(ALLOWED_ACTIONS.is_empty());
    }
}
