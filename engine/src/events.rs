use blake3::Hasher;
use serde::{Deserialize, Serialize};
use serde_json::Value;
use std::collections::{BTreeMap, HashSet};

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct EventLocation {
    pub x: i32,
    pub y: i32,
    pub z: i32,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct Event {
    pub tick: u64,
    pub seq: u32,
    pub kind: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub actor: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub target: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub location: Option<EventLocation>,
    pub payload: Value,
    pub hash: String,
}

#[derive(Debug, Clone)]
pub struct EventSlice {
    pub events: Vec<Event>,
    pub next: Option<String>,
    pub tail_hash: String,
}

#[derive(Debug, Clone)]
pub struct EventLog {
    seed: u64,
    events: Vec<Event>,
    prev_hash: Vec<u8>,
    current_tick: Option<u64>,
    next_seq: u32,
}

impl EventLog {
    pub fn new(seed: u64) -> Self {
        Self {
            seed,
            events: Vec::new(),
            prev_hash: seed.to_le_bytes().to_vec(),
            current_tick: None,
            next_seq: 0,
        }
    }

    #[allow(clippy::too_many_arguments)]
    pub fn append(
        &mut self,
        tick: u64,
        kind: impl Into<String>,
        actor: Option<String>,
        target: Option<String>,
        location: Option<EventLocation>,
        payload: Value,
    ) -> Event {
        if self.current_tick != Some(tick) {
            self.current_tick = Some(tick);
            self.next_seq = 0;
        }

        let seq = self.next_seq;
        self.next_seq += 1;

        let mut event = Event {
            tick,
            seq,
            kind: kind.into(),
            actor,
            target,
            location,
            payload,
            hash: String::new(),
        };

        let canonical_value = serde_json::to_value(EventNoHash {
            tick: event.tick,
            seq: event.seq,
            kind: &event.kind,
            actor: event.actor.as_deref(),
            target: event.target.as_deref(),
            location: event.location.as_ref(),
            payload: &event.payload,
        })
        .expect("serialize event");

        let canonical_json = canonical_json_string(&canonical_value);
        let mut hasher = Hasher::new();
        hasher.update(&self.prev_hash);
        hasher.update(canonical_json.as_bytes());
        let output = hasher.finalize();
        let hash_hex = output.to_hex().to_string();

        event.hash = hash_hex.clone();
        self.prev_hash = output.as_bytes().to_vec();
        self.events.push(event.clone());
        event
    }

    pub fn slice(
        &self,
        after: Option<&str>,
        limit: usize,
        kinds: Option<&HashSet<String>>,
    ) -> EventSlice {
        if limit == 0 {
            return EventSlice {
                events: Vec::new(),
                next: None,
                tail_hash: self.tail_hash(),
            };
        }

        let mut start_idx = 0usize;
        if let Some(cursor) = after {
            if cursor != "genesis" {
                if let Some(pos) = self.events.iter().position(|e| e.hash == cursor) {
                    start_idx = pos.saturating_add(1);
                }
            }
        }

        let mut events = Vec::new();
        let mut last_idx: Option<usize> = None;

        for (idx, event) in self.events.iter().enumerate().skip(start_idx) {
            if let Some(filter) = kinds {
                if !filter.contains(&event.kind) {
                    continue;
                }
            }

            events.push(event.clone());
            last_idx = Some(idx);

            if events.len() == limit {
                break;
            }
        }

        let next = match (events.last(), last_idx) {
            (Some(last_event), Some(idx)) => {
                let mut has_more = false;
                for event in self.events.iter().skip(idx + 1) {
                    if let Some(filter) = kinds {
                        if !filter.contains(&event.kind) {
                            continue;
                        }
                    }
                    has_more = true;
                    break;
                }
                if has_more {
                    Some(last_event.hash.clone())
                } else {
                    None
                }
            }
            _ => None,
        };

        EventSlice {
            events,
            next,
            tail_hash: self.tail_hash(),
        }
    }

    pub fn tail_hash(&self) -> String {
        hex::encode(&self.prev_hash)
    }

    pub fn seed(&self) -> u64 {
        self.seed
    }

    pub fn len(&self) -> usize {
        self.events.len()
    }

    pub fn is_empty(&self) -> bool {
        self.events.is_empty()
    }
}

#[derive(Serialize)]
struct EventNoHash<'a> {
    tick: u64,
    seq: u32,
    kind: &'a str,
    #[serde(skip_serializing_if = "Option::is_none")]
    actor: Option<&'a str>,
    #[serde(skip_serializing_if = "Option::is_none")]
    target: Option<&'a str>,
    #[serde(skip_serializing_if = "Option::is_none")]
    location: Option<&'a EventLocation>,
    payload: &'a Value,
}

fn canonical_json_string(value: &Value) -> String {
    let canonical_value = canonicalize(value);
    serde_json::to_string(&canonical_value).expect("canonical json serialization")
}

fn canonicalize(value: &Value) -> Value {
    match value {
        Value::Null | Value::Bool(_) | Value::Number(_) | Value::String(_) => value.clone(),
        Value::Array(items) => Value::Array(items.iter().map(canonicalize).collect()),
        Value::Object(map) => {
            let mut sorted = BTreeMap::new();
            for (k, v) in map.iter() {
                sorted.insert(k.clone(), canonicalize(v));
            }
            let mut new_map = serde_json::Map::new();
            for (k, v) in sorted {
                new_map.insert(k, v);
            }
            Value::Object(new_map)
        }
    }
}
