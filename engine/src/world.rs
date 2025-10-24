use crate::actions::{Action, Direction};
use crate::agents::{Agent, Drives, LifeStage};
use crate::config::WorldConfig;
use crate::errors::EngineError;
use crate::events::{EventLocation, EventLog, EventSlice};
use crate::resources::ResourcePatch;
use blake3::Hasher;
use rand::{rngs::StdRng, Rng, SeedableRng};
use serde_json::json;
use std::collections::{HashMap, HashSet};
use uuid::Uuid;

#[derive(Debug)]
pub struct World {
    pub width: i32,
    pub height: i32,
    pub tick: u64,
    pub agents: Vec<Agent>,
    pub resources: Vec<ResourcePatch>,
    #[allow(dead_code)]
    rng: StdRng,
    event_log: EventLog,
    pending_actions: Vec<(Uuid, Action)>,
    blocked: HashSet<(i32, i32, i32)>,
    pub seed: u64,
}

impl World {
    pub fn new(cfg: WorldConfig) -> Self {
        let mut rng = StdRng::seed_from_u64(cfg.seed);
        let agents = vec![Agent {
            id: Uuid::from_u128(rng.gen()),
            name: "A0".into(),
            x: 0,
            y: 0,
            z: 0,
            inventory: vec![],
            drives: Drives {
                hunger: 0.8,
                thirst: 0.8,
                temperature: 0.7,
                fatigue: 0.6,
                social: 0.5,
            },
            life_stage: LifeStage::Adult,
        }];
        let resources = vec![];
        let event_log = EventLog::new(cfg.seed);
        let mut blocked = HashSet::new();
        for entry in &cfg.blocked {
            blocked.insert((entry.x, entry.y, entry.z));
        }

        Self {
            width: cfg.width,
            height: cfg.height,
            tick: 0,
            agents,
            resources,
            rng,
            event_log,
            pending_actions: Vec::new(),
            blocked,
            seed: cfg.seed,
        }
    }

    pub fn reset(&mut self, cfg: WorldConfig) {
        *self = Self::new(cfg);
    }

    pub fn add_blocker(&mut self, x: i32, y: i32, z: i32) {
        self.blocked.insert((x, y, z));
    }

    pub fn spawn_agent(&mut self, name: Option<String>) -> Uuid {
        let id = Uuid::from_u128(self.rng.gen());
        let name = name.unwrap_or_else(|| format!("A{}", self.agents.len()));
        let x = self.rng.gen_range(0..self.width.max(1));
        let y = self.rng.gen_range(0..self.height.max(1));
        let agent = Agent {
            id,
            name,
            x,
            y,
            z: 0,
            inventory: vec![],
            drives: Drives {
                hunger: 0.8,
                thirst: 0.8,
                temperature: 0.7,
                fatigue: 0.6,
                social: 0.5,
            },
            life_stage: LifeStage::Adult,
        };
        self.agents.push(agent);
        id
    }

    pub fn apply(&mut self, id: Uuid, action: Action) -> Result<(), EngineError> {
        let tick = self.tick;
        let action_kind = action.kind();
        let agent_index = match self.agents.iter().position(|a| a.id == id) {
            Some(i) => i,
            None => {
                self.event_log.append(
                    tick,
                    "action.rejected",
                    Some(id.to_string()),
                    None,
                    None,
                    json!({
                        "action": action_kind,
                        "reason": "unknown_agent"
                    }),
                );
                return Err(EngineError::InvalidAction);
            }
        };

        let agent = &self.agents[agent_index];
        let location = EventLocation {
            x: agent.x,
            y: agent.y,
            z: agent.z,
        };

        match &action {
            Action::MOVE { steps, .. } if *steps <= 0 || *steps > 10 => {
                self.event_log.append(
                    tick,
                    "action.rejected",
                    Some(id.to_string()),
                    None,
                    Some(location),
                    json!({
                        "action": action_kind,
                        "reason": "invalid_steps",
                        "steps": steps
                    }),
                );
                return Err(EngineError::InvalidAction);
            }
            Action::MOVE { .. } => {
                self.pending_actions
                    .retain(|(existing_id, _)| *existing_id != id);
                self.event_log.append(
                    tick,
                    "action.accepted",
                    Some(id.to_string()),
                    None,
                    Some(location),
                    json!({ "action": action_kind }),
                );
                self.pending_actions.push((id, action));
                Ok(())
            }
            other => {
                self.event_log.append(
                    tick,
                    "action.rejected",
                    Some(id.to_string()),
                    None,
                    Some(location),
                    json!({
                        "action": action_kind,
                        "reason": "unsupported_action",
                        "details": serde_json::to_value(other).unwrap_or_else(|_| json!({ "error": "serialize_failed" }))
                    }),
                );
                Err(EngineError::InvalidAction)
            }
        }
    }

    pub fn step(&mut self) {
        let tick = self.tick;
        self.event_log.append(
            tick,
            "tick.start",
            None,
            None,
            None,
            json!({ "tick": tick }),
        );

        self.resolve_movement(tick);

        self.tick += 1;
        self.event_log.append(
            tick,
            "tick.end",
            None,
            None,
            None,
            json!({ "tick": tick, "next_tick": self.tick }),
        );
    }

    fn resolve_movement(&mut self, tick: u64) {
        if self.pending_actions.is_empty() {
            return;
        }

        let pending = std::mem::take(&mut self.pending_actions);
        let mut move_commands: Vec<MoveCommand> = Vec::new();
        let mut cmd_index_by_agent: HashMap<Uuid, usize> = HashMap::new();

        for (agent_id, action) in pending {
            if let Action::MOVE { dir, steps } = action {
                if let Some(agent_index) = self.agents.iter().position(|a| a.id == agent_id) {
                    let agent = &self.agents[agent_index];
                    let start = (agent.x, agent.y, agent.z);
                    let initiative = movement_initiative(self.seed, tick, agent_id);
                    let cmd = MoveCommand {
                        agent_index,
                        agent_id,
                        dir,
                        steps_requested: steps,
                        steps_remaining: steps,
                        steps_completed: 0,
                        initiative,
                        start_position: start,
                        failure_reason: None,
                        failure_location: None,
                    };
                    cmd_index_by_agent.insert(agent_id, move_commands.len());
                    move_commands.push(cmd);
                }
            }
        }

        if move_commands.is_empty() {
            return;
        }

        let mut occupancy = self.current_occupancy();
        let max_steps = move_commands
            .iter()
            .map(|cmd| cmd.steps_requested)
            .max()
            .unwrap_or(0);

        for _substep in 0..max_steps {
            let mut active_indices: Vec<usize> = move_commands
                .iter()
                .enumerate()
                .filter_map(|(idx, cmd)| (cmd.steps_remaining > 0).then_some(idx))
                .collect();

            if active_indices.is_empty() {
                break;
            }

            active_indices.sort_by(|a, b| {
                let ca = &move_commands[*a];
                let cb = &move_commands[*b];
                ca.initiative
                    .cmp(&cb.initiative)
                    .then_with(|| ca.agent_id.cmp(&cb.agent_id))
            });

            let mut pending_list = active_indices;
            while !pending_list.is_empty() {
                let mut progressed = false;
                let mut i = 0;
                while i < pending_list.len() {
                    let idx = pending_list[i];
                    match self.attempt_step(
                        idx,
                        &mut move_commands,
                        &mut occupancy,
                        &cmd_index_by_agent,
                    ) {
                        StepOutcome::Moved => {
                            move_commands[idx].steps_remaining -= 1;
                            move_commands[idx].steps_completed += 1;
                            progressed = true;
                            pending_list.remove(i);
                        }
                        StepOutcome::Deferred => {
                            i += 1;
                        }
                        StepOutcome::Swapped { partner_idx } => {
                            move_commands[idx].steps_remaining -= 1;
                            move_commands[idx].steps_completed += 1;
                            if let Some(cmd) = move_commands.get_mut(partner_idx) {
                                cmd.steps_remaining -= 1;
                                cmd.steps_completed += 1;
                            }
                            progressed = true;
                            pending_list.remove(i);
                            if let Some(pos) = pending_list
                                .iter()
                                .position(|candidate| *candidate == partner_idx)
                            {
                                pending_list.remove(pos);
                            }
                        }
                        StepOutcome::Blocked { reason, location } => {
                            move_commands[idx].steps_remaining = 0;
                            move_commands[idx].failure_reason = Some(reason);
                            move_commands[idx].failure_location = Some(location);
                            progressed = true;
                            pending_list.remove(i);
                        }
                    }
                }

                if !progressed {
                    for idx in pending_list.drain(..) {
                        let agent = &self.agents[move_commands[idx].agent_index];
                        move_commands[idx].steps_remaining = 0;
                        move_commands[idx].failure_reason = Some("occupied".to_string());
                        move_commands[idx].failure_location = Some(EventLocation {
                            x: agent.x,
                            y: agent.y,
                            z: agent.z,
                        });
                    }
                }
            }
        }

        for cmd in move_commands {
            let agent = &self.agents[cmd.agent_index];
            let from = EventLocation {
                x: cmd.start_position.0,
                y: cmd.start_position.1,
                z: cmd.start_position.2,
            };
            let to = EventLocation {
                x: agent.x,
                y: agent.y,
                z: agent.z,
            };

            if cmd.steps_completed == cmd.steps_requested && cmd.failure_reason.is_none() {
                self.event_log.append(
                    tick,
                    "move.succeeded",
                    Some(cmd.agent_id.to_string()),
                    None,
                    Some(to.clone()),
                    json!({
                        "action": "MOVE",
                        "dir": format!("{:?}", cmd.dir),
                        "requested_steps": cmd.steps_requested,
                        "steps_taken": cmd.steps_completed,
                        "from": { "x": from.x, "y": from.y, "z": from.z },
                        "to": { "x": to.x, "y": to.y, "z": to.z }
                    }),
                );
            } else {
                let reason = cmd
                    .failure_reason
                    .clone()
                    .unwrap_or_else(|| "blocked".to_string());
                let loc = cmd.failure_location.clone().unwrap_or(EventLocation {
                    x: agent.x,
                    y: agent.y,
                    z: agent.z,
                });
                self.event_log.append(
                    tick,
                    "move.blocked",
                    Some(cmd.agent_id.to_string()),
                    None,
                    Some(loc.clone()),
                    json!({
                        "action": "MOVE",
                        "dir": format!("{:?}", cmd.dir),
                        "requested_steps": cmd.steps_requested,
                        "steps_taken": cmd.steps_completed,
                        "reason": reason
                    }),
                );
            }
        }
    }

    fn attempt_step(
        &mut self,
        cmd_idx: usize,
        commands: &mut [MoveCommand],
        occupancy: &mut HashMap<(i32, i32, i32), usize>,
        cmd_index_by_agent: &HashMap<Uuid, usize>,
    ) -> StepOutcome {
        if commands[cmd_idx].steps_remaining <= 0 {
            return StepOutcome::Blocked {
                reason: "no_steps".to_string(),
                location: current_location(&self.agents[commands[cmd_idx].agent_index]),
            };
        }

        let agent_index = commands[cmd_idx].agent_index;
        let agent = &self.agents[agent_index];
        let from = (agent.x, agent.y, agent.z);
        let (dx, dy) = dir_vector(commands[cmd_idx].dir);
        let target = (agent.x + dx, agent.y + dy, agent.z);

        if !self.in_bounds(target.0, target.1) {
            return StepOutcome::Blocked {
                reason: "out_of_bounds".to_string(),
                location: EventLocation {
                    x: agent.x,
                    y: agent.y,
                    z: agent.z,
                },
            };
        }

        if self.blocked.contains(&target) {
            return StepOutcome::Blocked {
                reason: "impassable".to_string(),
                location: EventLocation {
                    x: agent.x,
                    y: agent.y,
                    z: agent.z,
                },
            };
        }

        if let Some(&occupant_idx) = occupancy.get(&target) {
            if occupant_idx == agent_index {
                // Should not happen; treat as blocked to avoid loops.
                return StepOutcome::Blocked {
                    reason: "occupied".to_string(),
                    location: EventLocation {
                        x: agent.x,
                        y: agent.y,
                        z: agent.z,
                    },
                };
            }

            let occupant_id = self.agents[occupant_idx].id;
            if let Some(&occ_cmd_idx) = cmd_index_by_agent.get(&occupant_id) {
                if commands[occ_cmd_idx].steps_remaining > 0 {
                    let occupant = &self.agents[occupant_idx];
                    let (odx, ody) = dir_vector(commands[occ_cmd_idx].dir);
                    let occupant_target = (occupant.x + odx, occupant.y + ody, occupant.z);
                    if occupant_target == from {
                        // Perform swap.
                        occupancy.remove(&from);
                        occupancy.remove(&target);
                        occupancy.insert(target, agent_index);
                        occupancy.insert(from, occupant_idx);

                        let agent_index_b = commands[occ_cmd_idx].agent_index;
                        let (agent_mut, partner_mut) =
                            split_two_mut(&mut self.agents, agent_index, agent_index_b);
                        agent_mut.x = target.0;
                        agent_mut.y = target.1;
                        agent_mut.z = target.2;
                        partner_mut.x = from.0;
                        partner_mut.y = from.1;
                        partner_mut.z = from.2;

                        return StepOutcome::Swapped {
                            partner_idx: occ_cmd_idx,
                        };
                    }

                    return StepOutcome::Deferred;
                }
            }

            return StepOutcome::Blocked {
                reason: "occupied".to_string(),
                location: EventLocation {
                    x: agent.x,
                    y: agent.y,
                    z: agent.z,
                },
            };
        }

        // Move succeeds.
        let entry = occupancy.remove(&from);
        debug_assert!(entry.is_some());
        occupancy.insert(target, agent_index);
        let agent_mut = self.agents.get_mut(agent_index).expect("agent index valid");
        agent_mut.x = target.0;
        agent_mut.y = target.1;
        agent_mut.z = target.2;

        StepOutcome::Moved
    }

    fn current_occupancy(&self) -> HashMap<(i32, i32, i32), usize> {
        let mut map = HashMap::new();
        for (idx, agent) in self.agents.iter().enumerate() {
            map.insert((agent.x, agent.y, agent.z), idx);
        }
        map
    }

    fn in_bounds(&self, x: i32, y: i32) -> bool {
        x >= 0 && y >= 0 && x < self.width && y < self.height
    }

    pub fn event_slice(
        &self,
        after: Option<&str>,
        limit: usize,
        kinds: Option<&HashSet<String>>,
    ) -> EventSlice {
        self.event_log.slice(after, limit, kinds)
    }

    pub fn log_tail_hash(&self) -> String {
        self.event_log.tail_hash()
    }

    pub fn log_seed(&self) -> u64 {
        self.event_log.seed()
    }
}

fn dir_vector(dir: Direction) -> (i32, i32) {
    match dir {
        Direction::N => (0, -1),
        Direction::S => (0, 1),
        Direction::E => (1, 0),
        Direction::W => (-1, 0),
    }
}

fn current_location(agent: &Agent) -> EventLocation {
    EventLocation {
        x: agent.x,
        y: agent.y,
        z: agent.z,
    }
}

fn movement_initiative(seed: u64, tick: u64, agent_id: Uuid) -> u128 {
    let mut hasher = Hasher::new();
    hasher.update(&seed.to_le_bytes());
    hasher.update(&tick.to_le_bytes());
    hasher.update(agent_id.as_bytes());
    let output = hasher.finalize();
    let bytes = output.as_bytes();
    // Use first 16 bytes for u128 little endian.
    u128::from_le_bytes(bytes[0..16].try_into().expect("blake3 output >= 16 bytes"))
}

struct MoveCommand {
    agent_index: usize,
    agent_id: Uuid,
    dir: Direction,
    steps_requested: i32,
    steps_remaining: i32,
    steps_completed: i32,
    initiative: u128,
    start_position: (i32, i32, i32),
    failure_reason: Option<String>,
    failure_location: Option<EventLocation>,
}

enum StepOutcome {
    Moved,
    Blocked {
        reason: String,
        location: EventLocation,
    },
    Deferred,
    Swapped {
        partner_idx: usize,
    },
}

fn split_two_mut<T>(slice: &mut [T], a: usize, b: usize) -> (&mut T, &mut T) {
    assert!(a != b);
    let len = slice.len();
    assert!(a < len && b < len);
    if a < b {
        let (left, right) = slice.split_at_mut(b);
        (&mut left[a], &mut right[0])
    } else {
        let (left, right) = slice.split_at_mut(a);
        (&mut right[0], &mut left[b])
    }
}
