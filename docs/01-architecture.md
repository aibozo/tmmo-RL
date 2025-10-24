# 01 — Architecture Overview

**Core idea:** authoritative, deterministic **text engine** with a separate **visualizer**.
Agents interact only through a **strict JSON Action DSL** and a **message channel** (English tokens).

## Components

- **engine (Rust):** world state, rules, rewards, geometry, tick loop, event log.
- **server (Rust):** HTTP API over the engine (observe/act/tick/reset), JSON schemas enforced.
- **python/router:** client SDK + batch/stream router for agent calls; grammar‑constrained message validation. Includes `Client`, `LogFollower`, and `AgentLoop` helpers for synchronous integrations; async/batched adapters live alongside.
- **python/envs:** PettingZoo‑style adapter for training or scripted agents.
- **python/training:** stubs for message‑head PPO and offline BC/DAgger for caregiving.
- **visualizer:** pluggable; subscribes to state deltas and uses engine geometry transforms.

### Data Flow (tick)

1. Server collects pending **Action**s for each agent (schema‑validated).
2. Engine applies actions → resolves physics/markets/rewards → updates drives and logs events.
3. Engine emits per‑agent **Observation** objects and global **WorldState** deltas.
4. Router batches observations to models; collects structured actions and messages for next tick.

---

## Rust Workspace Layout

### `engine/` crate

- `lib.rs` — orchestrates tick execution; exposes `Engine::tick`, reset, and seed management APIs.
- `world.rs` — authoritative state container (`World`, `Tile`, `Inventory`); enforces invariants on
  mutation.
- `actions.rs` — strongly‑typed representation of the JSON Action DSL plus schema validation helpers.
- `agents.rs` — agent registry, life‑cycle hooks, and observation assembly.
- `resources.rs` — regeneration math, depletion rules, and resource descriptors.
- `market.rs` — posted‑offer orderbook, escrow bookkeeping, and price history buffers (Phase 4+).
- `rewards.rs` — decomposition into external/homeostatic/social components.
- `geometry.rs` — tile/world/camera transforms; authoritative source for spatial math.
- `lifecycle.rs` — scenario bootstrap, respawn, and phase‑dependent feature toggles.
- `config.rs` — loading and validating YAML configs (`configs/`), with deterministic defaults.
- `errors.rs` — error taxonomy to keep deterministic failures auditable.
- `tests.rs` — Rust unit/property fixtures; mirrors mandatory checks from the roadmap.

Cross‑module calls always flow through `lib.rs` to keep mutation centralized and auditable.

### `server/` crate

- `main.rs` currently hosts the axum/actix (TBD) bootstrap, handler registration, and shared state.
- Planned submodules:
  - `routes::health` — `/health` readiness probe (Phase 0 smoke test).
  - `routes::reset` — `/reset` world initialization + seed selection.
  - `routes::tick` — `/tick` and `/act` bridging HTTP payloads to engine calls.
  - `schemas` — thin wrappers around JSON schema validators to reject malformed payloads before
    dispatch.
- The server owns no world state; it forwards validated requests to the engine and streams signed
  observations back to clients.

---

## HTTP Smoke Tests (Phase 0)

- `GET /health` returns `{"ok": true, "version": "<semver>"}` when the server can reach the engine.
  The test harness asserts HTTP 200, stable JSON keys, and propagates CI build metadata where
  available.
- `POST /reset` accepts `{ "seed": <u64?> }` and responds with `{ "seed": <u64>, "world_hash": "<hex>" }`.
  `POST /spawn` creates an additional agent and returns `{ "agent_id": "<uuid>" }`; this powers
  multi-agent smoke tests.
  Smoke tests verify:
  - Missing seed → engine chooses deterministic default (`configs/bootstrap.yaml`).
  - Provided seed → response echoes the same seed and the world hash matches the engine replay log.
  - Second reset with same seed reproduces the same hash (deterministic replay contract).

### Observation API

- `GET /observe` accepts an optional `agent_id` query parameter to fetch a specific agent snapshot;
  legacy behavior (returning the first agent) is preserved when omitted.
- `POST /observe_batch` (finalized contract):
  - **Request body**
    ```json
    {
      "agent_ids": ["A0", "A1", "..."],
      "include_world": false    // optional, defaults to false
    }
    ```
    - `agent_ids` must be unique, non-empty strings.
    - Maximum batch size (`max_batch_observe`, default 32) is enforced server-side; exceeding it
      returns HTTP `413` with `{ "error": "BATCH_LIMIT_EXCEEDED", "max": 32 }`.
    - Omitted `agent_ids` → HTTP `400` with `{"error":"MISSING_AGENT_IDS"}`.
    - `include_world=true` triggers an additional `world_delta` payload identical to `/observe`; use
      sparingly because it scales with map size.
  - **Response body**
    ```json
    {
      "tick": 1234,
      "max_batch": 32,
      "observations": {
        "A0": { "ok": true, "observation": { /* Observation */ } },
        "A1": {
          "ok": false,
          "error": { "code": "AGENT_NOT_FOUND", "message": "agent A1 not registered" }
        }
      },
      "world_delta": { /* optional, when include_world=true */ }
    }
    ```
    - Successful entries embed the canonical Observation schema (see `docs/02-world-engine.md`).
      Each observation includes:
      - `nearby_agents`: other known agents within five Manhattan steps (id, name, life_stage,
        drives snapshot, distance) to power caregiving/coordination policies.
      - `market_quotes`: per-resource summaries derived from visible `ResourcePatch` data with
        stock and a deterministic placeholder price so scripted traders can make decisions without
        additional HTTP calls.
    - Failed entries never block the rest of the batch; clients inspect `ok`/`error` per agent.
  - **Semantics & fallback**
    - Partial failures still return HTTP `200` so controllers can keep progressing.
    - Per-agent errors include stable codes (`AGENT_NOT_FOUND`, `AGENT_DELETED`, `RATE_LIMITED`);
      unexpected errors trigger HTTP `5xx` with the usual server trace envelope.
    - Clients must gracefully degrade: if the server responds with HTTP `404` (older builds) or
      `{"error":"UNIMPLEMENTED"}`, fall back to issuing individual `GET /observe` calls.
    - Batches should align with the router’s log follower sharding so that `AsyncBatchAgentLoop`
      consumers can amortize network and verification costs.

These expectations live in `tests/e2e/test_minimal_loop.py`; mirror them when adding new language or
bindings so clients share identical readiness checks.

---

## Log Streaming API (Phase 1+)

- **Endpoint:** `GET /log`
  - **Query params**
    - `after=<hash>` — return events strictly after the provided hash. Use `"genesis"` (default) for
      the first page.
    - `limit=<int>` — number of events to return (clamped to `[1, 512]`, default `128`).
    - `kind=<csv>` — optional filter for event kinds (e.g., `move.succeeded,move.blocked`).
  - **Response payload**
    ```json
    {
      "events": [Event, ...],   // schema from docs/02-world-engine.md
      "next": "<hash|null>",    // hash of the last returned event; null when at tail
      "proof": {
        "seed": "<hex>",        // simulation seed tied to this log stream
        "tail_hash": "<hash>"   // expected hash at server tail to enable client verification
      }
    }
    ```
  - **Semantics**
    - Pagination is cursor-based via event hashes; clients reissue the request with `after=<next>`.
    - When the engine emits new events, the tail hash changes. Clients detect divergence by comparing
      previously observed tail hashes; if mismatched, restart from a trusted checkpoint.
    - The server forwards events directly from the engine iterator without mutating payloads; any
      filtering happens before response serialization.
- **Streaming variant:** for long-lived consumers, `GET /log/stream?after=<hash>` opens a server-sent
  events (SSE) channel where each event is emitted as its canonical JSON plus `hash`. Heartbeat
  frames (`event: keepalive`) fire every 5 seconds when idle.
- **Security & throttling**
  - Both endpoints enforce rate limits (e.g., 30 requests/min per API key) to deter replay abuse.
  - SSE connections require authentication and time out after 5 minutes idle unless the client sends
    a `ping` frame.
- **Testing**
  - Unit tests mock the event iterator to ensure pagination, filters, and proof fields are wired
    correctly.
  - Integration tests seed deterministic runs, request paginated logs, and verify hash chains and
    `next` cursors align with engine outputs.
