# AGENTS.md — Pinned Context for Agentic Coding Assistants

**Mission:** Implement and maintain a text‑first survival MMO where LLM agents learn to communicate,
coordinate, and form institutions under real resource scarcity. Keep the system modular, testable,
and faithful to the specs in `docs/`.

---

## Golden Rules (must not violate)

1. **Authoritative state lives in the engine** (`engine/`). Never mutate world state from clients.
2. **All agent actions must conform to the Action DSL** (`schemas/action.schema.json`). No free‑form effects.
3. **Observations are compact, factual, and signed by the engine.** Never infer unseen state as truth.
4. **Communication is English‑token output** via grammar‑constrained decoding; meanings are learned socially.
5. **Geometry is source‑of‑truthed** by `engine/geometry.rs`. Visualizers must use the provided transforms.
6. **Every PR adds or updates tests** aligned to the specs; tests are the executable spec.
7. **If blocked:** open a `BLOCKER.md` note and link to the relevant doc section. Propose options.

---

## Quick Links

- Roadmap & backlog: `ROADMAP.md`
- Architecture: `docs/01-architecture.md`
- World engine spec: `docs/02-world-engine.md`
- Drives & rewards: `docs/03-rewards-and-drives.md`
- Communication (cry → proto → adult): `docs/04-communication.md`
- Life stages: `docs/05-life-stages.md`
- Markets & institutions: `docs/06-markets-and-institutions.md`
- Evolution & LoRA: `docs/07-evolution-and-lora.md`
- Geometry & camera: `docs/08-geometry-and-visualization.md`
- Evaluation & metrics: `docs/09-evaluation-and-metrics.md`
- Asset pipeline: `docs/10-asset-pipeline.md`
- Contributing & style: `docs/11-contributing.md`
- Risk & ethics: `docs/12-risk-and-ethics.md`
- ADR index: `docs/adr/README.md`
- Agent router helpers: `docs/agent-router.md`
- Testing quick reference: `docs/testing.md`

---

## Session Checklist

- Review `ROADMAP.md` to confirm the current phase focus and skim the **Prep Reading** entries.
- Read or refresh the numbered docs tied to the task before editing code.
- Note outstanding questions or blockers in the phase backlog; promote architectural decisions to ADRs.
- Confirm required tests (unit, property, integration, e2e) for the change and plan how to run them.
- Sync with the Definition of Done items below before concluding a task.

---

## Documentation Hygiene

- Update the relevant doc section **before** landing code changes; tests must reflect the updated spec.
- Only introduce new docs when an existing numbered file cannot reasonably hold the content; when you do,
  add it to this Quick Links list and reference it from `ROADMAP.md`.
- Keep `AGENTS.md` current with new rules, quick links, or process updates after you make them elsewhere.
- Use ADRs for lasting architectural choices; cross-link the ADR from the affected spec sections.
- When you add experiments or configs, record their location and purpose in the phase backlog.

---

## Canonical Commands

```bash
# Python
python3 -m venv .venv && source .venv/bin/activate
pip install -U pip && pip install -r requirements.txt
pytest -q

# Rust
cargo build --workspace
cargo test --workspace

# Server
cargo run -p server

# Lints/format
make dev
```

---

## Action DSL (short form)

See `schemas/action.schema.json`. Examples:

```json
{"type":"MOVE","dir":"E","steps":3}
{"type":"GATHER","resource":"WOOD","qty":10,"tool":"STONE_AXE"}
{"type":"CRAFT","item":"PLANK","qty":5}
{"type":"BUILD","building":"FURNACE","x":12,"y":7}
{"type":"TRADE","give":[["PLANK",5]],"take":[["IRON_ORE",3]],"with":"MARKET"}
{"type":"SPEAK","to":"AGENT_ID","msg":"bring 3 ore to (12,7)"}
```

**Always validate** outgoing actions against the schema before sending.

---

## Definition of Done (per task)

- Updates or adds to relevant doc sections (source of truth).
- Unit tests + property tests for the module.
- E2E smoke test passes (`tests/e2e/test_minimal_loop.py`).
- No unvalidated world mutations; geometry invariants hold.
- CI green (format, lint, test).

---

## Commit Hygiene

- Conventional commits (`feat:`, `fix:`, `docs:`, `refactor:`, `test:`).
- Keep PRs < 400 LOC when possible. If larger: split by module or add a design doc in `docs/adr/`.

**If conflicts arise between code and docs, update the docs first, then code.**
