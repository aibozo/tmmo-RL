# Agent Router (python/router/)

The router package provides lightweight helpers for talking to the engine/server, consuming the event log, and wiring agent policies into synchronous or streaming loops.

## Components

- `Client`: thin HTTP wrapper over `/observe`, `/act`, `/tick`, `/log`, and `/log/stream`.
  - Validates log payloads with pydantic models (`LogEvent`, `LogPage`, `LogProof`).
  - `stream_logs()` iterates SSE events; `verify_tail()` replays a proof round-trip.
  - `log_follower()` returns a `LogFollower` configured with optional kind filters and hash-check interval.
  - `observe_batch(agent_ids, include_world=False)` targets `POST /observe_batch` (see `docs/01-architecture.md`);
    it automatically falls back to per-agent `GET /observe` calls when the bulk endpoint is unavailable,
    returning the same `{ tick, max_batch, observations }` envelope as the server contract.
- `LogFollower`: drains the SSE stream while periodically verifying tail hashes. Use `follow()` for streaming iteration or `drain(n)` to grab batches.
- `AgentLoop`: synchronous helper that runs `observe → policy → act → tick` and attaches log streaming.
  - Accepts callables/pydantic actions; supports custom follower factories to swap async/batched implementations later.
  - Returns a `LoopResult` snapshot (observation, action payload, tick number, captured events).
- `AsyncAgentLoop`: same contract as `AgentLoop`, but policies and handlers are `async` callables. Useful when batching policy evaluation or sharing the HTTP client across tasks.
- `AsyncBatchAgentLoop`: batches observations/actions for many agents at once. Used by `python/agents/runner.MultiAgentController` to fan out per-agent policies while sharing a single log follower.

## Usage Patterns

```python
from python.router import AgentLoop, Client

client = Client("http://localhost:8080")
loop = AgentLoop(
    client,
    agent_id="A0",
    policy=lambda obs: {"type": "MOVE", "dir": "E", "steps": 1},
    log_kinds=["move.succeeded", "move.blocked"],
    verify_interval=25,
)

result = loop.step()
for event in result.events:
    print(event.kind, event.hash)
```

### Async/Batched Agents

- `AsyncAgentLoop` uses `asyncio.to_thread` under the hood so existing synchronous `Client` methods work in async contexts.
- `AsyncBatchAgentLoop`/`MultiAgentController` call `Client.observe_batch()` once per tick (with automatic fallback)
  to amortize HTTP and proof costs, then group drained log events by actor, making it easy to build population-level controllers.
- `Client.stream_logs()` is compatible with dedicated streaming tasks; share follower instances per cohort and route by `actor`.
- Provide a custom `follower_factory` when you need specialized batching (e.g., shard the log stream across worker tasks) while keeping the `drain()` interface.

## Testing

- Router unit tests fixture out HTTP responses to cover SSE parsing, tail mismatches, and loop behavior (`python/router/tests/test_router.py`).
- E2E smoke test uses `AgentLoop` to validate observe/act/tick integration (`tests/e2e/test_minimal_loop.py`).

## Future Work

- Add async `AgentLoopAsync` with concurrent observations and batched policy evaluation.
- Expose log tail cursors over websockets for high-frequency consumers.
- Provide CLI tooling for tailing logs with hash verification to assist debugging.
