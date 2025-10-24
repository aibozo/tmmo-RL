#[cfg(test)]
mod tests {
    use super::*;
    use crate::actions::{Action, Direction};
    use crate::agents::{Agent, Drives, LifeStage};
    use crate::config::{BlockConfig, WorldConfig};
    use crate::events::Event;
    use uuid::Uuid;

    fn events(world: &World) -> Vec<Event> {
        world.event_slice(None, 1024, None).events
    }

    #[test]
    fn move_within_bounds_emits_success_event() {
        let mut world = World::new(WorldConfig::default());
        let agent_id = world.agents[0].id;
        world
            .apply(
                agent_id,
                Action::MOVE {
                    dir: Direction::E,
                    steps: 3,
                },
            )
            .unwrap();
        world.step();

        assert_eq!(world.agents[0].x, 3);
        let events = events(&world);
        let kinds: Vec<&str> = events.iter().map(|e| e.kind.as_str()).collect();
        assert_eq!(kinds, vec!["action.accepted", "tick.start", "move.succeeded", "tick.end"]);
        assert_eq!(world.log_tail_hash(), events.last().unwrap().hash);
    }

    #[test]
    fn move_out_of_bounds_logs_blocked() {
        let mut world = World::new(WorldConfig::default());
        let agent_id = world.agents[0].id;
        world
            .apply(
                agent_id,
                Action::MOVE {
                    dir: Direction::W,
                    steps: 1,
                },
            )
            .unwrap();
        world.step();

        let events = events(&world);
        let kinds: Vec<&str> = events.iter().map(|e| e.kind.as_str()).collect();
        assert_eq!(kinds, vec!["action.accepted", "tick.start", "move.blocked", "tick.end"]);
    }

    #[test]
    fn event_log_is_deterministic() {
        let cfg = WorldConfig::default();

        let mut world_a = World::new(cfg.clone());
        let agent_a = world_a.agents[0].id;
        world_a
            .apply(
                agent_a,
                Action::MOVE {
                    dir: Direction::N,
                    steps: 2,
                },
            )
            .unwrap();
        world_a.step();

        let mut world_b = World::new(cfg);
        let agent_b = world_b.agents[0].id;
        world_b
            .apply(
                agent_b,
                Action::MOVE {
                    dir: Direction::N,
                    steps: 2,
                },
            )
            .unwrap();
        world_b.step();

        let events_a = events(&world_a);
        let events_b = events(&world_b);

        assert_eq!(events_a, events_b);
        assert_eq!(world_a.log_tail_hash(), world_b.log_tail_hash());
    }

    #[test]
    fn opposing_moves_swap_positions() {
        let mut world = World::new(WorldConfig::default());

        let second_id = Uuid::from_u128(2);
        world.agents.push(Agent {
            id: second_id,
            name: "A1".into(),
            x: 1,
            y: 0,
            z: 0,
            inventory: vec![],
            drives: Drives::default(),
            life_stage: LifeStage::Adult,
        });

        let first_id = world.agents[0].id;

        world
            .apply(
                first_id,
                Action::MOVE {
                    dir: Direction::E,
                    steps: 1,
                },
            )
            .unwrap();
        world
            .apply(
                second_id,
                Action::MOVE {
                    dir: Direction::W,
                    steps: 1,
                },
            )
            .unwrap();

        world.step();

        assert_eq!((world.agents[0].x, world.agents[0].y), (1, 0));
        assert_eq!((world.agents[1].x, world.agents[1].y), (0, 0));

        let events = events(&world);
        let kinds: Vec<&str> = events.iter().map(|e| e.kind.as_str()).collect();
        assert_eq!(
            kinds,
            vec![
                "action.accepted",
                "action.accepted",
                "tick.start",
                "move.succeeded",
                "move.succeeded",
                "tick.end"
            ]
        );
    }

    #[test]
    fn queued_moves_progress_in_order() {
        let mut world = World::new(WorldConfig::default());

        let agent_a = world.agents[0].id;
        world.agents[0].x = 0;
        world.agents[0].y = 0;

        let agent_b = Uuid::from_u128(3);
        let agent_c = Uuid::from_u128(4);

        world.agents.push(Agent {
            id: agent_b,
            name: "B".into(),
            x: 1,
            y: 0,
            z: 0,
            inventory: vec![],
            drives: Drives::default(),
            life_stage: LifeStage::Adult,
        });
        world.agents.push(Agent {
            id: agent_c,
            name: "C".into(),
            x: 2,
            y: 0,
            z: 0,
            inventory: vec![],
            drives: Drives::default(),
            life_stage: LifeStage::Adult,
        });

        for agent_id in [agent_a, agent_b, agent_c] {
            world
                .apply(
                    agent_id,
                    Action::MOVE {
                        dir: Direction::E,
                        steps: 1,
                    },
                )
                .unwrap();
        }

        world.step();

        assert_eq!((world.agents[0].x, world.agents[0].y), (1, 0));
        assert_eq!((world.agents[1].x, world.agents[1].y), (2, 0));
        assert_eq!((world.agents[2].x, world.agents[2].y), (3, 0));

        let move_events: Vec<&Event> = events(&world)
            .iter()
            .filter(|e| e.kind == "move.succeeded")
            .collect();
        assert_eq!(move_events.len(), 3);
    }

    #[test]
    fn multi_step_queue_advances() {
        let mut world = World::new(WorldConfig::default());

        let agent_a = world.agents[0].id;

        let agent_b = Uuid::from_u128(10);
        world.agents.push(Agent {
            id: agent_b,
            name: "B".into(),
            x: 1,
            y: 0,
            z: 0,
            inventory: vec![],
            drives: Drives::default(),
            life_stage: LifeStage::Adult,
        });

        for (agent_id, dir) in [(agent_a, Direction::E), (agent_b, Direction::E)] {
            world
                .apply(
                    agent_id,
                    Action::MOVE {
                        dir,
                        steps: 2,
                    },
                )
                .unwrap();
        }

        world.step();

        assert_eq!((world.agents[0].x, world.agents[0].y), (2, 0));
        assert_eq!((world.agents[1].x, world.agents[1].y), (3, 0));

        let succeeded: Vec<&Event> = events(&world)
            .iter()
            .filter(|e| e.kind == "move.succeeded")
            .collect();
        assert_eq!(succeeded.len(), 2);
        for event in succeeded {
            assert_eq!(event.payload.get("steps_taken").and_then(|v| v.as_i64()), Some(2));
        }
    }

    #[test]
    fn move_blocked_by_impassable_tile() {
        let mut cfg = WorldConfig::default();
        cfg.blocked.push(BlockConfig { x: 1, y: 0, z: 0 });
        let mut world = World::new(cfg);

        let agent_id = world.agents[0].id;
        world
            .apply(
                agent_id,
                Action::MOVE {
                    dir: Direction::E,
                    steps: 1,
                },
            )
            .unwrap();
        world.step();

        assert_eq!((world.agents[0].x, world.agents[0].y), (0, 0));

        let events = events(&world);
        let blocked = events
            .iter()
            .find(|e| e.kind == "move.blocked")
            .expect("blocked event emitted");
        assert_eq!(blocked.payload.get("reason").and_then(|v| v.as_str()).unwrap(), "impassable");
    }
}
