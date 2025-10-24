# 02 — World Engine Spec

## State

- **Grid:** 2D tiles with optional elevation `z`. World coords `(x,y,z)` are integers.
- **Agents:** `Agent { id, pos, inventory, drives, role, life_stage }`
- **Resources:** patches with yield and regen function (none/linear/logistic).
- **Buildings:** placeables with recipes and affordances.
- **Blocked tiles:** immutable per-seed blockers (terrain/buildings) defined in `WorldConfig.blocked`.
- **Market:** posted‑offer orderbook per item; escrowed trades.
- **Event Log:** append‑only, hashed for determinism.

## Tick Loop

```
for tick in 0..T:
  collect_valid_actions()
  resolve_movement()
  resolve_gather_craft_build()
  clear_market()
  apply_sanctions()
  update_drives_and_rewards()
  log_events()
  emit_observations()
```

### Invariants

- No negative inventory; conservation within tolerance.
- Determinism from `seed`; replay equals golden hash.
- All state changes only in the engine (never client‑side).

## Movement Resolution

- **Validation:** a MOVE action defines `dir ∈ {N,S,E,W}` and `steps ∈ [1,10]`. Invalid requests are
  dropped before the tick loop.
- **Queue semantics:** each agent may hold at most one MOVE per tick; submitting a new MOVE replaces
  the previous one before resolution.
- **Substep simulation:** movement unfolds over `steps` substeps. For substep `k`, collect agents
  whose MOVE still has remaining steps and process them in deterministic priority order.
- **Priority order:** compute `initiative = blake3(seed || tick || agent_id)` (interpreted as
  little‑endian `u128`) once per tick. Order by `(initiative, agent_id)` ascending so replay from the
  same seed yields identical resolution while distributing priority across agents.
- **Collision rules:**
  - If the destination tile is outside world bounds or marked impassable (building, terrain), the
    MOVE fails; the agent stays put and remaining substeps are discarded.
  - If another agent already claimed the destination earlier in the same substep, the MOVE is
    blocked; the agent remains at its current tile and the action ends.
  - **Swaps:** if two agents attempt to swap positions and both destinations are unblocked apart from
    the counterpart agent, allow the swap in a single substep once the higher‑priority agent moves
    out; the lower‑priority agent then enters the vacated tile.
  - **Trailing chains:** if multiple agents form a queue moving in the same direction, each substep
    succeeds so long as the next tile becomes free during the substep; otherwise the remainder of the
    queue halts.
- **State updates:** successful moves update agent position instantly for the current substep so
  subsequent MOVE, GATHER, or BUILD resolution sees the new coordinates.
- **Events:** every MOVE emits either `move.succeeded` with `{agent_id, from, to, steps_taken}` or
  `move.blocked` with `{agent_id, pos, reason}` (see Event Log schema).

## Resource Regeneration

- **none**: fixed stock.
- **linear**: `y(t+1)=min(K, y(t)+r)`
- **logistic**: `y(t+1)=y(t) + r * y(t) * (1 - y(t)/K)`

## Property Rights

Start unowned; later phases add claims, taxes, and permissions.

---

## Schema Serialization & Validation Flow

1. **Authoritative structs (Rust):** the engine defines `Action`, `Observation`, and `WorldState`
   structs. They derive `Serialize`/`Deserialize` (serde) and `schemars::JsonSchema` so the generated
   schemas stay in lockstep with the code.
2. **Schema export (`build.rs` hook, Phase 0):** during `cargo build`, the engine emits JSON Schema
   files into `schemas/*.schema.json`. These are checked into the repo and treated as the API
   contract.
3. **Server enforcement:** HTTP handlers load the frozen schemas at startup and validate incoming
   payloads (`serde_json::Value` → `jsonschema::Validator`). Only validated payloads are converted to
   strongly typed structs before reaching engine mutators.
4. **Python clients:** the router SDK ships with the same schema files; outgoing actions are
   validated client‑side to fail fast before hitting the server. Observations from the server are
   validated again to guard against drift during development.
5. **Tests:** 
   - Rust unit tests assert schema round‑trip stability (`Action` → JSON → `Action`).
   - Python tests load the same files via `jsonschema` and ensure sample payloads pass, while common
     failure cases (missing fields, bad enums) raise deterministic errors.
6. **Versioning:** any schema change requires updating the associated doc section, bumping the API
   version, regenerating the files, and running compatibility tests. Backward‑incompatible changes
   must be called out in `docs/adr/` with migration notes.

Keep `schemas/` as the single source of truth for cross‑language validation; never hand‑roll schema
copies in downstream clients.

---

## Event Log Schema & Hashing

- **Record structure:**
  ```
  Event {
    tick: u64,
    seq: u32,            # per-tick monotonic counter
    kind: String,        # e.g., "move.succeeded", "resource.delta"
    actor: Option<String>,
    target: Option<String>,
    location: Option<{x:i32,y:i32,z:i32}>,
    payload: serde_json::Value,
    hash: String         # lowercase hex, see below
  }
  ```
- **Canonical serialization:** before hashing, serialize `Event` without the `hash` field using
  canonical JSON (sorted keys, no insignificant whitespace).
- **Hash chain:** compute `event_hash = blake3(prev_hash || canonical_bytes)` where `prev_hash` is the
  previous event hash (for the first event of the run, use the simulation seed encoded as bytes).
  Store `event_hash` in the record’s `hash` field; this forms a tamper‑evident log.
- **Event categories (initial set):**
  - `tick.start` / `tick.end`
  - `action.accepted` / `action.rejected`
  - `move.succeeded` / `move.blocked`
  - `resource.delta` (gather, regen)
  - `inventory.delta`
  - `market.order_open` / `market.order_fill` (Phase 4+)
  - `reward.update`
  - `governance.*` (Phase 6+)
- **Invariants:**
  - `seq` increments by 1 for each event within a tick starting at 0.
  - Replays with identical seeds and action traces must reproduce the same event sequence and hashes.
  - The log is append‑only; tests assert that truncation or mutation changes the final hash and fails
    verification.
- **Access patterns:** the engine exposes a streaming iterator; server routes provide pagination and
  hash verification endpoints (`/log?after=<hash>`).

Document any new event kinds in this section and add property tests that assert canonical encoding
and hash chaining remain deterministic.

### Required Tests

- **Unit:** deterministic MOVE initiative ordering with seeded RNG; swap and block scenarios produce
  the documented `move.*` events; out‑of‑bounds and impassable tiles halt motion without mutating
  state.
- **Property:** random action traces replay to the same final world hash and event hash chain when
  seeded identically; perturbing the trace (e.g., removing a MOVE) changes the final hash.
- **Regression fixtures:** golden JSON files for `move.succeeded` and `move.blocked` events, checked
  against canonical serialization to guard against accidental field reorder or type drift.
- **Event log verification:** append random events in a test harness and assert that truncation or
  mutation invalidates downstream hashes; ensure `seq` strictly increments within ticks.
