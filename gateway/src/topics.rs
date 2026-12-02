//! Topic table: the static binding of a topic to its class, project and payload type.
//!
//! The gateway sends the table in its Welcome; the client compares it with its own and refuses a
//! topic whose binding differs. The table itself is product data and lives in the product module;
//! this module holds its row type and the lookups.

use crate::darkcad::TOPICS;
use crate::proto::{ProjectId, TopicClass, TopicDescriptor, TopicId};

/// One row of the topic table.
#[derive(Debug, Clone, Copy)]
pub struct TopicSpec {
    pub id: TopicId,
    pub(crate) class: TopicClass,
    pub(crate) project: ProjectId,
    /// For display and logs only, never a routing key.
    pub(crate) wire_name: &'static str,
    /// Fully qualified name of the payload message.
    pub(crate) payload_type: &'static str,
}

impl TopicSpec {
    /// The descriptor sent in the Welcome. A topic in the table is always served.
    fn descriptor(&self) -> TopicDescriptor {
        TopicDescriptor {
            topic: self.id as i32,
            class: self.class as i32,
            project: self.project as i32,
            wire_name: self.wire_name.to_owned(),
            payload_type: self.payload_type.to_owned(),
            available: true,
        }
    }
}

/// The row of a topic number as it came over the wire; `None` for a number outside the table.
pub(crate) fn spec_from_wire(raw: i32) -> Option<&'static TopicSpec> {
    let id = TopicId::try_from(raw).ok()?;
    TOPICS.iter().find(|t| t.id == id)
}

/// The STATE topics: the ones the hub keeps a value for.
pub(crate) fn state_topics() -> impl Iterator<Item = &'static TopicSpec> {
    TOPICS.iter().filter(|t| t.class == TopicClass::State)
}

/// The whole table as sent in the Welcome.
pub fn descriptors() -> Vec<TopicDescriptor> {
    TOPICS.iter().map(TopicSpec::descriptor).collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn ids_are_unique_and_named() {
        let mut seen = std::collections::HashSet::new();
        for t in TOPICS {
            assert!(seen.insert(t.id as i32), "duplicate topic id {:?}", t.id);
            assert!(!t.wire_name.is_empty() && !t.payload_type.is_empty());
            assert_ne!(t.id, TopicId::Unspecified);
        }
    }

    #[test]
    fn a_number_outside_the_table_has_no_row() {
        assert!(spec_from_wire(TOPICS[0].id as i32).is_some());
        for raw in [0, 1, 89, 91, -1, i32::MAX] {
            assert!(spec_from_wire(raw).is_none(), "{raw}");
        }
    }
}
