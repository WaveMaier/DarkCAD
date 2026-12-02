//! State hub: exactly one latest value per STATE topic (`watch::Sender`) and one latest-value slot
//! per subscription (`watch::Receiver`). No ring, no delta, no queue: a subscriber that falls
//! behind sees the newest value next, never a backlog.

use std::collections::HashMap;
use std::sync::Arc;

use bytes::Bytes;
use thiserror::Error;
use tokio::sync::watch;

use crate::proto::{StateFull, StateQuality, TopicId};
use crate::topics;

/// The latest value of one topic as the hub keeps it.
#[derive(Debug, Clone)]
pub struct CachedState {
    pub topic: TopicId,
    pub generation: u64,
    pub seq: u64,
    pub quality: StateQuality,
    pub source_timestamp_unix_ns: i64,
    pub source_id: Arc<str>,
    pub payload: Bytes,
    /// The newest state exceeded the size limit: subscribers get FRAME_TOO_LARGE for this topic
    /// instead of an older value; the payload is not kept.
    pub too_large: bool,
}

impl CachedState {
    pub fn to_frame(&self) -> StateFull {
        StateFull {
            topic: self.topic as i32,
            generation: self.generation,
            seq: self.seq,
            source_timestamp_unix_ns: self.source_timestamp_unix_ns,
            quality: self.quality as i32,
            source_id: self.source_id.to_string(),
            payload: self.payload.clone(),
        }
    }
}

/// What a subscription sees: nothing before the first value of its topic, then the latest one.
pub type Slot = Option<Arc<CachedState>>;

/// One state as its source published it.
#[derive(Debug, Clone)]
pub struct StateUpdate {
    pub topic: TopicId,
    pub generation: u64,
    pub seq: u64,
    pub source_timestamp_unix_ns: i64,
    pub source_id: Arc<str>,
    pub payload: Bytes,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum PublishOutcome {
    Applied,
    /// A newer seq of a topic that is still too large: the marker takes the new identity without
    /// notifying subscribers again (no repeated FRAME_TOO_LARGE per publish).
    RefreshedTooLarge,
    IgnoredOlderGeneration,
    IgnoredOlderSeq,
    IgnoredDuplicate,
}

#[derive(Debug, Error, Clone, PartialEq, Eq)]
pub enum PublishError {
    #[error("topic is not a STATE topic of the table")]
    UnknownTopic,
    #[error("payload of {bytes} bytes exceeds the limit of {max}")]
    TooLarge { bytes: usize, max: usize },
}

pub struct StateHub {
    slots: HashMap<TopicId, watch::Sender<Slot>>,
    max_state_bytes: usize,
}

impl StateHub {
    pub fn new(max_state_bytes: usize) -> Self {
        let slots = topics::state_topics()
            .map(|t| (t.id, watch::channel::<Slot>(None).0))
            .collect();
        Self {
            slots,
            max_state_bytes,
        }
    }

    /// Publisher order: a newer generation wins, the same generation only with a higher seq, an
    /// older generation is discarded. The size limit is hard: a new state that is too large
    /// replaces the value by a marker without payload (a topic error instead of an old value),
    /// the source stays attached; the result is then `TooLarge`.
    pub fn publish(&self, update: StateUpdate) -> Result<PublishOutcome, PublishError> {
        self.store(update, None)
    }

    /// A state its source declared too large (`StateTooLarge`): exactly the rule above for a
    /// payload of `bytes` that was never sent.
    pub fn publish_too_large(
        &self,
        update: StateUpdate,
        bytes: u64,
    ) -> Result<PublishOutcome, PublishError> {
        self.store(update, Some(bytes))
    }

    fn store(&self, u: StateUpdate, declared: Option<u64>) -> Result<PublishOutcome, PublishError> {
        let tx = self.slots.get(&u.topic).ok_or(PublishError::UnknownTopic)?;
        let too_large = declared.is_some() || u.payload.len() > self.max_state_bytes;
        let bytes = declared.map_or(u.payload.len(), |b| {
            usize::try_from(b).unwrap_or(usize::MAX)
        });

        let mut outcome = PublishOutcome::Applied;
        tx.send_if_modified(|slot| {
            if let Some(cur) = slot.as_ref() {
                if u.generation < cur.generation {
                    outcome = PublishOutcome::IgnoredOlderGeneration;
                    return false;
                }
                if u.generation == cur.generation {
                    if u.seq < cur.seq {
                        outcome = PublishOutcome::IgnoredOlderSeq;
                        return false;
                    }
                    if u.seq == cur.seq {
                        outcome = PublishOutcome::IgnoredDuplicate;
                        return false;
                    }
                }
            }
            let refresh = too_large
                && slot
                    .as_ref()
                    .is_some_and(|cur| cur.too_large && cur.generation == u.generation);
            *slot = Some(Arc::new(CachedState {
                topic: u.topic,
                generation: u.generation,
                seq: u.seq,
                quality: if too_large {
                    StateQuality::Unknown
                } else {
                    StateQuality::Ok
                },
                source_timestamp_unix_ns: u.source_timestamp_unix_ns,
                source_id: u.source_id.clone(),
                payload: if too_large {
                    Bytes::new()
                } else {
                    u.payload.clone()
                },
                too_large,
            }));
            if refresh {
                outcome = PublishOutcome::RefreshedTooLarge;
            }
            !refresh
        });
        // Only a newly stored marker is a topic error; an older, duplicate or refreshed one is not.
        if too_large && outcome == PublishOutcome::Applied {
            return Err(PublishError::TooLarge {
                bytes,
                max: self.max_state_bytes,
            });
        }
        Ok(outcome)
    }

    /// The source of `topics` is lost: their values stay as the last known ones, marked
    /// SOURCE_DETACHED with unchanged (generation, seq). Subscribers get the mark at once and a
    /// new subscriber never sees the old value as OK. Returns the number of marked topics.
    pub fn mark_detached(&self, topics: &[TopicId]) -> usize {
        let mut changed = 0;
        for topic in topics {
            if let Some(tx) = self.slots.get(topic) {
                tx.send_if_modified(|slot| match slot.as_ref() {
                    Some(cur) if cur.quality != StateQuality::SourceDetached => {
                        let mut next = (**cur).clone();
                        next.quality = StateQuality::SourceDetached;
                        *slot = Some(Arc::new(next));
                        changed += 1;
                        true
                    }
                    _ => false,
                });
            }
        }
        changed
    }

    /// The latest-value slot of one subscription; `None` for a topic the hub does not keep.
    pub fn subscribe(&self, topic: TopicId) -> Option<watch::Receiver<Slot>> {
        self.slots.get(&topic).map(watch::Sender::subscribe)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const TOPIC: TopicId = TopicId::DarkcadStatus;

    fn update(generation: u64, seq: u64) -> StateUpdate {
        StateUpdate {
            topic: TOPIC,
            generation,
            seq,
            source_timestamp_unix_ns: 1,
            source_id: Arc::from("test"),
            payload: Bytes::from_static(b"\x08\x01"),
        }
    }

    fn current(hub: &StateHub) -> Arc<CachedState> {
        hub.subscribe(TOPIC).unwrap().borrow().clone().unwrap()
    }

    #[test]
    fn ordering_rules() {
        let hub = StateHub::new(1024);
        assert_eq!(hub.publish(update(1, 5)), Ok(PublishOutcome::Applied));
        assert_eq!(
            hub.publish(update(1, 4)),
            Ok(PublishOutcome::IgnoredOlderSeq)
        );
        assert_eq!(
            hub.publish(update(1, 5)),
            Ok(PublishOutcome::IgnoredDuplicate)
        );
        assert_eq!(hub.publish(update(1, 9)), Ok(PublishOutcome::Applied));
        assert_eq!(
            hub.publish(update(0, 99)),
            Ok(PublishOutcome::IgnoredOlderGeneration)
        );
        assert_eq!(hub.publish(update(2, 1)), Ok(PublishOutcome::Applied));
        let cur = current(&hub);
        assert_eq!((cur.generation, cur.seq), (2, 1));
    }

    #[test]
    fn detached_mark_keeps_generation_and_seq_and_is_seen_by_a_new_subscriber() {
        let hub = StateHub::new(1024);
        hub.publish(update(3, 7)).unwrap();
        assert_eq!(hub.mark_detached(&[TOPIC]), 1);
        assert_eq!(hub.mark_detached(&[TOPIC]), 0, "marked once");
        let cur = current(&hub);
        assert_eq!(cur.quality, StateQuality::SourceDetached);
        assert_eq!((cur.generation, cur.seq), (3, 7));
        // The same seq again changes nothing; a newer one is OK again.
        assert_eq!(
            hub.publish(update(3, 7)),
            Ok(PublishOutcome::IgnoredDuplicate)
        );
        assert_eq!(current(&hub).quality, StateQuality::SourceDetached);
        assert_eq!(hub.publish(update(3, 8)), Ok(PublishOutcome::Applied));
        assert_eq!(current(&hub).quality, StateQuality::Ok);
    }

    #[test]
    fn an_oversized_state_is_a_marker_until_the_next_valid_one() {
        let hub = StateHub::new(4);
        let sized = |seq, bytes| StateUpdate {
            payload: Bytes::from(vec![0u8; bytes]),
            ..update(1, seq)
        };
        assert_eq!(
            hub.publish(sized(1, 5)),
            Err(PublishError::TooLarge { bytes: 5, max: 4 })
        );
        // The oversized newest state replaces the value by a marker without payload, never OK.
        let cur = current(&hub);
        assert!(cur.too_large && cur.payload.is_empty());
        assert_eq!(cur.quality, StateQuality::Unknown);
        // Still too large at the next seq: the identity follows, subscribers are not told again.
        let mut rx = hub.subscribe(TOPIC).unwrap();
        rx.borrow_and_update();
        assert_eq!(
            hub.publish_too_large(sized(2, 0), 300_000),
            Ok(PublishOutcome::RefreshedTooLarge)
        );
        assert!(!rx.has_changed().unwrap());
        assert_eq!(current(&hub).seq, 2);
        // A later state that fits replaces the marker.
        assert_eq!(hub.publish(sized(3, 2)), Ok(PublishOutcome::Applied));
        assert!(!current(&hub).too_large);
        // An older oversized update changes nothing and is no topic error.
        assert_eq!(
            hub.publish(sized(1, 5)),
            Ok(PublishOutcome::IgnoredOlderSeq)
        );
        assert_eq!(current(&hub).payload.len(), 2);
    }

    #[test]
    fn a_topic_outside_the_table_is_refused() {
        let hub = StateHub::new(1024);
        let foreign = StateUpdate {
            topic: TopicId::Unspecified,
            ..update(1, 1)
        };
        assert_eq!(hub.publish(foreign), Err(PublishError::UnknownTopic));
        assert!(hub.subscribe(TopicId::Unspecified).is_none());
    }

    /// The memory bound of the gateway: a subscription that is never read holds one value, the
    /// newest, however many were published in the meantime.
    #[test]
    fn a_subscription_that_is_not_read_holds_only_the_latest_value() {
        let hub = StateHub::new(1024);
        let mut idle = hub.subscribe(TOPIC).unwrap();
        let first = Arc::downgrade(&{
            hub.publish(update(1, 1)).unwrap();
            current(&hub)
        });
        for seq in 2..=1000 {
            hub.publish(update(1, seq)).unwrap();
        }
        assert!(first.upgrade().is_none(), "a replaced value is freed");
        assert_eq!(idle.borrow_and_update().as_ref().unwrap().seq, 1000);
        assert!(!idle.has_changed().unwrap(), "nothing else is pending");
    }
}
