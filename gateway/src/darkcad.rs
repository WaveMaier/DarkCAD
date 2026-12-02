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

/// Name of the session cookie.
pub const SESSION_COOKIE: &str = "darkcad_session";

/// The project the background service has to announce in its `EngineHello`.
pub const PROJECT: ProjectId = ProjectId::Darkcad;

/// The environment variable that carries the fingerprint (SHA-256, hex) of the app secret to the
/// background service. The core compares it with the secret a command brings along.
pub(crate) const SECRET_FINGERPRINT_ENV: &str = "DARKCAD_APP_SECRET_SHA256";

/// Topic table. It has to match `protocol/schemas/darkbot/control/v1/topics.proto` and
/// `frontend/src/core/realtime/topicTable.ts`.
pub const TOPICS: &[TopicSpec] = &[
    TopicSpec {
        id: TopicId::DarkcadStatus,
        class: TopicClass::State,
        project: ProjectId::Darkcad,
        wire_name: "darkcad.status",
        payload_type: "darkcad.v1.CoreStatus",
    },
    TopicSpec {
        id: TopicId::DarkcadProjects,
        class: TopicClass::State,
        project: ProjectId::Darkcad,
        wire_name: "darkcad.projects",
        payload_type: "darkcad.v1.ProjectsState",
    },
    TopicSpec {
        id: TopicId::DarkcadRules,
        class: TopicClass::State,
        project: ProjectId::Darkcad,
        wire_name: "darkcad.rules",
        payload_type: "darkcad.v1.RulesState",
    },
    TopicSpec {
        id: TopicId::DarkcadConnection,
        class: TopicClass::State,
        project: ProjectId::Darkcad,
        wire_name: "darkcad.connection",
        payload_type: "darkcad.v1.ConnectionState",
    },
    TopicSpec {
        id: TopicId::DarkcadClients,
        class: TopicClass::State,
        project: ProjectId::Darkcad,
        wire_name: "darkcad.clients",
        payload_type: "darkcad.v1.ClientsState",
    },
    TopicSpec {
        id: TopicId::DarkcadAi,
        class: TopicClass::State,
        project: ProjectId::Darkcad,
        wire_name: "darkcad.ai",
        payload_type: "darkcad.v1.AiState",
    },
];

/// An action the gateway passes on to the core.
#[derive(Debug, Clone, Copy)]
pub(crate) struct AllowedAction {
    /// The core takes this action only from the running app: the call brings the app secret.
    pub with_secret: bool,
}

const PLAIN: AllowedAction = AllowedAction { with_secret: false };
const FROM_APP: AllowedAction = AllowedAction { with_secret: true };

/// Action allowlist: the only names `CommandRequest.action` may carry, each with its action.
pub(crate) const ALLOWED_ACTIONS: &[(&str, AllowedAction)] = &[
    ("darkcad.project.create", PLAIN),
    ("darkcad.revision.create", PLAIN),
    ("darkcad.rule.add", PLAIN),
    ("darkcad.rule.change", PLAIN),
    ("darkcad.rule.delete", PLAIN),
    ("darkcad.freecad.open", PLAIN),
    ("darkcad.freecad.connect", PLAIN),
    ("darkcad.revision.lock", FROM_APP),
    ("darkcad.revision.unlock", FROM_APP),
    ("darkcad.client.enter", PLAIN),
    ("darkcad.ai.chat.create", PLAIN),
    ("darkcad.ai.chat.set", PLAIN),
    ("darkcad.ai.prompt", PLAIN),
    ("darkcad.ai.stop", PLAIN),
    ("darkcad.ai.attachment.remove", PLAIN),
    ("darkcad.ai.login", PLAIN),
    ("darkcad.ai.logout", PLAIN),
];

/// The command of the core that runs the background service.
pub(crate) const SERVICE: &str = "dienst";

/// The fixed command lines of the core: what stands in front of the values of one call.
pub(crate) const COMMAND: &str = "app-befehl";
pub(crate) const QUERY: &str = "app-abfrage";
pub(crate) const FILE: &str = "app-datei";
pub(crate) const ADD_FILE: &str = "app-datei-hinzufuegen";
pub(crate) const ATTACHMENT: &str = "app-anhang";
pub(crate) const ADD_ATTACHMENT: &str = "app-anhang-hinzufuegen";
/// The exit code of the core for a call it refuses; its reason is on the error output.
pub(crate) const REFUSED: i32 = 3;
/// The areas of a project a file can be read from.
pub(crate) const FILE_AREAS: &[&str] = &["inputs", "freecad", "outputs"];

#[cfg(test)]
mod tests {
    use super::*;
    use crate::topics;

    #[test]
    fn the_table_starts_with_the_status_topic_and_holds_only_darkcad() {
        let table = topics::descriptors();
        assert_eq!(table.len(), 6);
        let status = &table[0];
        assert_eq!(status.topic, 90);
        assert_eq!(status.class, TopicClass::State as i32);
        assert_eq!(status.wire_name, "darkcad.status");
        assert_eq!(status.payload_type, "darkcad.v1.CoreStatus");
        for (row, number) in table.iter().zip(90..) {
            assert_eq!(row.topic, number);
            assert_eq!(row.project, ProjectId::Darkcad as i32);
            assert!(row.available && row.wire_name.starts_with("darkcad."));
        }
    }

    #[test]
    fn only_lock_and_unlock_bring_the_app_secret() {
        let with_secret: Vec<&str> = ALLOWED_ACTIONS
            .iter()
            .filter(|(_, action)| action.with_secret)
            .map(|(name, _)| *name)
            .collect();
        assert_eq!(
            with_secret,
            ["darkcad.revision.lock", "darkcad.revision.unlock"]
        );
    }
}
