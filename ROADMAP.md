# ROADMAP.md — Phased Plan, Deliverables, and Exit Criteria

This roadmap breaks the project into phases. Each phase lists **deliverables**, **tests**, and
**exit criteria** so we can iterate safely.

---

## How to Use This Roadmap

- Start every work session by checking `AGENTS.md` for the phase focus and review the **Prep Reading**
  listed below before modifying code.
- Keep deliverables and tests in lockstep: update docs first, wire tests, then implement.
- Log new open questions or blocked items in the relevant phase backlog; promote them to ADRs when
  the decision scope is architectural.
- Do not split off new docs unless necessary—extend existing numbered specs and link them from
  `AGENTS.md` when you do.

---

## Phase 0 — Bootstrap & Scaffolding

**Deliverables**
- Rust workspace with `engine/` and `server/` crates; Python client & tests.
- JSON Schemas for actions/observations/world.
- Minimal `World` with tiles, agents, inventories; `/health` and `/reset` endpoints.

**Tests**
- Unit: schema round‑trips, action validation.
- Integration: minimal tick loop (spawn → observe → act → tick).

**Exit Criteria**
- `cargo test --workspace` and `pytest -q` pass.
- `curl :8080/health` returns `{"ok":true}` when server runs.

**Prep Reading**
- `docs/01-architecture.md` (overall layout)
- `docs/02-world-engine.md` (state & tick skeleton)
- `docs/11-contributing.md` (workflow expectations)

**Backlog (Next)**
- Document the initial module boundaries for `engine/src/` and `server/src/` in `docs/01-architecture.md`.
- Outline schema generation and validation flow (Rust ↔ JSON) in `schemas/README` or `docs/02-world-engine.md`.
- Capture smoke-test fixtures for `/health` and `/reset` endpoints in `tests/` docs or comments.

**Deferred Ideas**
- Document optional tooling for API inspection (e.g., local OpenAPI viewer).
- Evaluate whether to publish a minimal public dataset of tick transcripts.

---

## Phase 1 — World, Actions & Invariants

**Deliverables**
- Action DSL implemented: MOVE, GATHER, CRAFT, BUILD, TRADE, SPEAK.
- Deterministic tick + event log; resource regeneration (renewable vs non‑renewable).
- Property rights placeholder (unowned by default).

**Tests**
- Property tests: conservation (no negative inventory), deterministic replay from seed.
- Invariants: bounds checks, collision rules, resource regen curves.

**Exit Criteria**
- 1k‑tick replay matches hash; regen within tolerance bands.

**Prep Reading**
- `docs/02-world-engine.md` (tick loop, invariants)
- `schemas/action.schema.json` (DSL contract)
- `docs/08-geometry-and-visualization.md` (spatial consistency)

**Backlog (Next)**
- Specify tie‑breaking for simultaneous MOVE actions and collision responses.
- Document resource depletion/respawn tables and calibration knobs.
- Draft event log schema (fields, hashing strategy) and link to replay tooling.

**Deferred Ideas**
- Evaluate adding reversible physics hooks for debugging replays.
- Consider spatial partitioning strategies once map size expands.

---

## Phase 2 — Drives & Rewards (Homeostasis)

**Deliverables**
- Drives: hunger, thirst, temperature, fatigue, social.
- Reward stack: external, homeostatic, social; potential‑based shaping hook.

**Tests**
- Unit: drive decay/restore math; shaping is potential‑based (policy‑invariant).
- Integration: agents survive with scripted policies.

**Exit Criteria**
- Survival baseline > X% across seeds; reward decomposition logged per tick.

**Prep Reading**
- `docs/03-rewards-and-drives.md` (reward stack)
- `configs/` drive defaults
- `docs/05-life-stages.md` (caregiver interplay)

**Backlog (Next)**
- Tabulate decay/restore parameter ranges and justify defaults.
- Define logging schema for per-drive contributions (JSON field names, units).
- Outline scripted baseline agents used for survival evaluation.

**Deferred Ideas**
- Explore adaptive drive weights tied to governance policies.
- Research tooling for visualizing drive trajectories in dashboards.

---

## Phase 3 — Communication: Cry → Proto → Adult

**Deliverables**
- Grammar‑constrained message channel; infant cry tokens; child whitelist.
- Message head (or VQ/Gumbel bottleneck) path separated from base semantics.
- Router batching for agent I/O; JSON grammar enforcement.

**Tests**
- Unit: grammar constraints; schema validation; message budget enforcement.
- Integration: side‑quest referential game accuracy improves with training.

**Exit Criteria**
- Referential accuracy ≥ threshold; topographic similarity measured & logged.

**Prep Reading**
- `docs/04-communication.md` (channel progression)
- `python/router/` docs or README (batching expectations)
- `docs/05-life-stages.md` (development unlocks)

**Backlog (Next)**
- Specify grammar representation (e.g., JSON schema, PEG) and storage location.
- Describe message budget enforcement and quota reset rules.
- Plan evaluation tasks for referential accuracy and pragmatic informativeness.

**Deferred Ideas**
- Investigate message obfuscation/noise models to stress emergent robustness.
- Consider interlingua benchmarks for cross-population comprehension.

---

## Phase 4 — Markets & Sanctions

**Deliverables**
- Posted‑offer market; inventory escrow; simple sanctions (fines/exile) for theft.
- Price history; HHI concentration metric; reputation.

**Tests**
- Unit: clearing logic; escrow invariants; sanction triggers.
- Integration: shortages raise prices; sanctions reduce theft rates.

**Exit Criteria**
- Price elasticity observed in controlled experiments; theft < baseline with sanctions.

**Prep Reading**
- `docs/06-markets-and-institutions.md` (market structure)
- `docs/03-rewards-and-drives.md` (sanction impacts on reward)
- Event log spec (Phase 1 backlog)

**Backlog (Next)**
- Define market order schema, escrow lifecycle, and audit fields.
- Document sanction triggers and appeal mechanisms, even if stubbed.
- Outline experiment design for price elasticity measurement.

**Deferred Ideas**
- Add taxation policy templates for later governance phases.
- Explore automated market makers for thinly traded goods.

---

## Phase 5 — Life Stages & Care

**Deliverables**
- Infant/child/adult with unlockable modalities; caregiver rewards; BC/DAgger pipeline for mentoring.
- Token budgets tied to energy/wealth.

**Tests**
- Infants survive with caregivers; children transition to proto‑language.

**Exit Criteria**
- Population persists across generations at target rate under baseline policy.

**Prep Reading**
- `docs/05-life-stages.md` (stage capabilities)
- `docs/03-rewards-and-drives.md` (caregiver incentives)
- `docs/04-communication.md` (language unlock path)

**Backlog (Next)**
- Document state transitions and unlocking criteria per life stage.
- Specify imitation/DAgger dataset requirements and storage guidance.
- Clarify energy/token budget formulas and their link to drives/inventory.

**Deferred Ideas**
- Plan for parental leave policies once governance is active.
- Explore memory inheritance structures for cultural transmission.

---

## Phase 6 — Institutions & Governance

**Deliverables**
- Proposal/vote/execute loop; taxes/quotas; dispute resolution.
- Difference rewards option for group credit assignment.

**Tests**
- Unit: proposal lifecycle; majority thresholds; enforcement.
- Integration: governance stabilizes volatility in shock experiments.

**Exit Criteria**
- Volatility reduction under governance vs anarchy benchmarks.

**Prep Reading**
- `docs/06-markets-and-institutions.md` (governance section)
- ADRs related to sanctions/markets
- `docs/09-evaluation-and-metrics.md` (stability metrics)

**Backlog (Next)**
- Specify proposal object schema, including signature and quorum metadata.
- Document enforcement pipeline (proposal → vote → execution → audit).
- Outline scenario configs for governance effectiveness experiments.

**Deferred Ideas**
- Evaluate quadratic or conviction voting variants.
- Consider agent roles (e.g., judiciary) and their reward structures.

---

## Phase 7 — Evolution & Adapters (LoRA)

**Deliverables**
- Reproduction, selection, crossover/mutation for adapters and memory seeds.
- Hot‑swappable adapters per task/role.

**Tests**
- Fitness tracking; lineage logs; adapter safety checks.

**Exit Criteria**
- Population‑level performance improves over generations in fixed scenarios.

**Prep Reading**
- `docs/07-evolution-and-lora.md` (adapter strategy)
- Training stubs in `python/training/`
- Relevant ADRs on model storage

**Backlog (Next)**
- Document adapter repository layout, versioning, and retention policy.
- Define fitness evaluation pipeline and logging artifacts.
- Plan safety checks (e.g., norm caps, anomaly detection) before deployment.

**Deferred Ideas**
- Investigate multi-parent crossover schemes.
- Explore curriculum generation tied to governance states.

---

## Phase 8 — Visualizer & Geometry Hardening

**Deliverables**
- Deterministic transforms (tile ↔ world ↔ camera); occlusion and anchoring rules.
- Isometric camera; asset anchors; rotation handling.

**Tests**
- Golden‑image tests from seeded states; pose/anchor property tests.

**Exit Criteria**
- Visualizer renders consistent scenes across seeds/platforms.

**Prep Reading**
- `docs/08-geometry-and-visualization.md` (frames & projection)
- `docs/10-asset-pipeline.md` (anchors & manifests)
- Engine geometry module overview

**Backlog (Next)**
- Specify golden-scene fixtures and comparison tolerances.
- Document sprite/asset manifest schema and validation steps.
- Outline camera configuration parameters and defaults.

**Deferred Ideas**
- Add dynamic lighting/shadow models once deterministic core is stable.
- Explore VR or immersive viewers for analysis.

---

## Phase 9 — E2E Studies & Paper Kit

**Deliverables**
- Reproducible experiment configs; metric dashboards; ablation scripts.
- Ethics & risk doc; release checklist.

**Exit Criteria**
- Two flagship experiments reproducible from a single command.

**Prep Reading**
- `docs/09-evaluation-and-metrics.md` (metrics catalog)
- `docs/12-risk-and-ethics.md` (ethics guardrails)
- Prior experiment ADRs and configs

**Backlog (Next)**
- Document experiment template format and directory structure.
- Define dashboard data sources and refresh cadence.
- Draft release checklist, including red-teaming requirements.

**Deferred Ideas**
- Plan for external replication packages or competitions.
- Consider long-horizon longitudinal studies across governance regimes.

---

## Global Backlog Scratchpad

- Extend `docs/01-architecture.md` with a maintained component interaction diagram (textual or mermaid).
- Capture data retention and privacy policy once log volume and content are finalized.
- Keep ADR index curated; archive superseded decisions with reasons.
- Add end-to-end tests for `AsyncBatchAgentLoop` once multi-agent policies are live and server exposes bulk observe.
- Extend caregiver/trader e2e coverage (using the scripted policies in `python/agents/policies/`) once
  the server surfaces the needed drive/market fields over `/observe_batch`.
