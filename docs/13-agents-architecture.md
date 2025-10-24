# 13 — Agents Architecture (Detailed)

This document specifies a **scalable, learnable, and inspectable** agent design that fits the
text‑first OSRS‑style world. It emphasizes emergent language, reasoning, social learning, and
institution‑aware behavior under scarcity.

---

## 0) Design Goals

- **Scalable:** many lightweight agents + a few “institutional” heavy agents; routing and batching first‑class.
- **Learnable language:** English‑token messaging with meanings learned socially (cry → proto → adult).
- **Reasonable reasoning:** hierarchical skills/options, planning over a structured Action DSL.
- **Social intelligence:** personality vectors, affect, ToM (theory of mind), reputation & norms.
- **Modular & testable:** each module has clear interfaces, schemas, and unit tests.
- **Compute‑aware:** token and compute budgets tied to drives/wealth; macro‑actions and event‑driven prompting.

---

## 1) Top‑Level Agent Kernel

```
AgentKernel
  ├─ BeliefState              # current world/local beliefs + social beliefs (ToM)
  ├─ MemorySystem             # scratch, episodic, semantic, social graphs
  ├─ Personality & Affect     # latent traits + fast-changing affect
  ├─ OptionLibrary            # hierarchical skills with preconditions/effects
  ├─ Planner                  # choose options; route to LLM only when needed
  ├─ Communication            # message head & interpreter; grammar-constrained outputs
  ├─ DecisionRouter           # decide action vs. speak vs. rest vs. trade
  └─ Learners                 # RL (message head), BC/DAgger (caregiving), adapters (LoRA)
```

### Tick Loop (Plan–Act–Reflect)

1. **Perceive:** digest Observation → update BeliefState (map tiles; resource facts; market quotes; laws).
2. **Retrieve:** fetch minimal Memory bundles relevant to this context (top‑k episodic + semantic facts).
3. **Decide route:** `DecisionRouter` chooses **Option** or escalation to `Planner` (LLM) if uncertain.
4. **Plan/Refine:** `Planner` expands into macro‑actions; estimates value & risk (sanctions, travel time).
5. **Communicate:** if coordination needed, produce a **message** via the emergent head (English tokens).
6. **Act:** emit one structured **Action** (or macro) for this tick.
7. **Reflect:** log outcome; update Memory; update ToM/reputation; apply learning signals.

---

## 2) Representations

### 2.1 Personality Vector (16D)

`p ∈ [-1,1]^16` with named axes:

1. risk, 2. patience (time preference), 3. reciprocity, 4. dominance,
5. empathy, 6. fairness, 7. compliance, 8. curiosity,
9. industriousness, 10. thrift, 11. foresight, 12. exploration,
13. greed (vs altruism), 14. trust_baseline, 15. coalition_pref, 16. deception_propensity.

**Influences:** reward weights, discount γ, exploration temperature τ, sanction thresholds, negotiation style,
token budget allocation, and message style (concise vs verbose).

> See `schemas/personality.schema.json` and `configs/agents.yaml`.

### 2.2 Affect (fast state)

`a_t = (valence, arousal, dominance) ∈ [-1,1]^3` computed from drive deltas and outcomes. Affects exploration,
risk and sanction willingness transiently.

### 2.3 Theory of Mind (ToM)

For each other agent `j`, maintain `TomProfile_j`:

- `p_hat_j` (estimate of their personality vector + covariance),
- `trust_j ∈ [-1,1]`, `reputation_j ≥ 0`,
- capability tags (skills known), alliance/faction, promise‑keeping score,
- behavioral models (likelihood of defection/cooperation under contexts).

Updates via Bayesian/EMA from observed actions, prices, messages, and sanctions.

### 2.4 Memory System

- **Scratch:** per‑tick working set (not persisted).
- **Episodic:** JSONL records with embeddings + salience/TTL; RAG on top‑k.
- **Semantic:** distilled facts/triples, recipes, laws; versioned.
- **Social Graph:** weighted multigraph of interactions; quick features (degree, reciprocity, triads).

Schemas in `schemas/memory_record.schema.json`.

---

## 3) Decision Router & Options

`DecisionRouter` chooses among: **ACT**, **SPEAK**, **REST**, **TRADE**, **REQUEST_HELP**. It uses
uncertainty (value variance), risk/sanction estimates, token budget, and time pressure.

**OptionLibrary** holds macro‑actions:

```
Option: name, preconditions, effects, cost model, success model, policy_hint
Examples: GATHER_WOOD, MINE_IRON, MAKE_AXE, HUNT_FISH, BUILD_FURNACE, SCOUT_REGION, ESCORT_INFANT
```

Options can call sub‑options (hierarchy). Success models update from outcomes (Bayesian bandits).

---

## 4) Planner (LLM-assisted, structured)

Planner produces **short JSON plans** (never free‑form world mutations). It may consult tools:
`/query_map`, `/query_market`, `/query_laws`. Plans compress into **one tick action** or a **macro**.

- **Escalation policy:** only route complex, high‑impact, or uncertain choices to the LLM.
- **Compute budget:** token allowance from energy/wealth; severe deficits clamp budgets.

---

## 5) Communication (Emergent but readable)

- Output must conform to **English‑token grammar** (configurable whitelist).
- **MessageHead**: learns a lexicon via RL (PPO/GRPO); listener uses separate embeddings.
- Optional **VQ/Gumbel** bottleneck to discretize codes → tokens.
- Pragmatic listener (optional) approximates cooperative inference.

Metrics: referential accuracy, topographic similarity, mutual intelligibility across groups.

---

## 6) Internal/External Rewards Coupling

Total reward \( r = w_E r_E + w_H r_H + w_S r_S + r_{shape} \).

- `w_*` come from a *softmax* of a linear map of personality + affect.
- Drives modulate γ and τ: `γ = σ(β_γ · p + κ_γ · a + b)`, `τ = σ(β_τ · p + κ_τ · a + b)`
  where `σ` maps to desired ranges.
- Sanction & predation calculus: expected value adjusted by ToM‑based **catch risk** and
  **retaliation risk**; personality (risk, dominance, deception) tilts thresholds.

---

## 7) Learning Systems

- **RL for MessageHead:** PPO/GRPO against social success + bitrate penalty.
- **Offline BC/DAgger:** caregiving and child curricula from scripted traces.
- **Option value learning:** bandits or fitted Q over option outcomes.
- **Adapter evolution (LoRA):** per‑skill/persona adapters; reproduction does crossover/mutation;
  selection uses multi‑objective fitness. Token budgets inherit from parents with noise.

---

## 8) Interfaces (Schemas)

- `schemas/personality.schema.json` — latent traits + affect.
- `schemas/tom_profile.schema.json` — ToM per counterpart.
- `schemas/memory_record.schema.json` — episodic/social/semantic entries.
- `schemas/agent_config.schema.json` — knobbed parameters and budgets.

Python stubs in `python/agents/` implement the runtime and are testable.

Current scaffolding:

- `python/agents/base.py` — shared profile + policy helpers.
- `python/agents/policies/a1_scripted.py` — baseline scripted (Phase A1) foragers.
- `python/agents/runner.py` — `MultiAgentController` adapter built on `AsyncBatchAgentLoop`.
- Tests live in `python/agents/tests/`; extend per phase (A2+, etc.).

### Near-Term TODO

1. **Bulk observation API integration:** once `/observe_batch` lands (see `docs/01-architecture.md`),
   switch the controller to use it natively and fall back to per-agent requests only when needed.
2. **Richer policies:** implement `A2` memory-aware caregivers and scripted market participants with
   configurable personas. Each new policy should register via the controller factory and ship with
   unit tests plus scenario configs in `configs/agents/`.

---

## 9) Telemetry & Tests

- **Telemetry:** per-tick JSONL with rewards breakdown, option chosen, message, receiver(s),
  ToM deltas, token usage, sanctions.
- **Unit tests:** personality updates, ToM convergence, grammar enforcement, option preconditions,
  reward decomposition.
- **Property tests:** no negative inventories; bounded γ/τ; ToM remains in range; decisions respect budgets.
- **E2E experiments:** referential side‑quest accuracy; dialect islands; governance shock tests.

---

## 10) Phased Implementation (Agents)

1. **A1:** DecisionRouter + OptionLibrary with scripted options; personality modulates γ/τ only.
2. **A2:** MemorySystem + ToM profiles (EMA updates); reputation graph.
3. **A3:** MessageHead (grammar constrained) + side‑quest RL.
4. **A4:** Child/Infant curricula (cry → proto) + BC/DAgger.
5. **A5:** Market/contract reasoning aids + sanction risk model.
6. **A6:** Adapter evolution + lineage logging.

Each A-phase has associated tests under `python/agents/tests/`.

---

## 11) A2 Policy Specs — Caregivers & Traders

The next policy milestone (A2) introduces **caregiver** and **trader** personas that exercise the
memory/ToM scaffolding while remaining deterministic and test-friendly. Both policies must plug into
`MultiAgentController` without additional glue.

### 11.1 Caregiver Policy (`A2-CG`)

- **Goal:** keep assigned dependents (infants/children) above survival thresholds for hunger, thirst,
  and temperature while escorting them toward scheduled training markers.
- **State**
  - `CarePlan`: list of dependents with desired drive bounds, rendezvous tiles, and token budgets.
  - Rolling window of observations per dependent (5 ticks) to derive decay rates.
  - `nearby_agents` observation slice: controller reads the engine-provided neighbor list (≤5 tiles)
    to recover dependent vitals/positions without extra RPCs.
  - Memory hooks: `MemorySystem.fetch(kind="care_log", agent_id=dependent)` for historical deficits.
  - ToM cues: caregiver tracks `trust_j`, `compliance_j`, and `promise_score` to decide when to
    escalate (`REQUEST_HELP`) or issue messages.
- **Decision flow**
  1. Refresh dependent vitals; if any drive < soft threshold, enqueue `RESTORE_RESOURCE` option.
  2. When inventory lacks the required resource, fall back to `PROCURE` macro (gather/craft/trade).
  3. Every 10 ticks, broadcast status via `SPEAK` with canonical grammar:
     `"care:<dependent>:<drive>:<value>"`.
  4. If dependent wandered beyond `escort_radius`, schedule an escort macro (MOVE pathing then SPEAK).
- **Actions emitted**
  - `MOVE`, `GATHER`, `CRAFT`, `TRADE`, and `SPEAK` per DSL.
  - Optional `REQUEST_HELP` macro implemented as `SPEAK` to the caregiver channel.
- **Implementation notes**
  - Lives in `python/agents/policies/a2_caregiver.py` with a `CaregiverPolicy` class conforming to
    `AgentPolicy`.
  - Configured via `configs/agents/caregiver.yaml` (care plans, thresholds, escort radius).
  - Deterministic random seeds per policy to keep e2e replays stable.
- **Tests**
  - Unit: care-plan parsing, drive delta estimation, escort radius math, status message format.
  - Property: no dependent left below hard threshold for more than `care_tolerance` ticks when
    resources exist within range.
  - Scenario/E2E: `tests/e2e/test_caregiver_loop.py` (new) runs caregiver + dependent pair for 20
    ticks using scripted world fixtures.

### 11.2 Trader Policy (`A2-MKT`)

- **Goal:** maintain positive inventory margins by gathering base goods, crafting trade goods, and
  quoting deterministic prices in the posted-offer market.
- **State**
  - `InventoryLedger`: rolling EMA of inputs/outputs per resource plus target reserve levels.
  - `PriceBook`: cached `market_quotes` from observations (resource, stock, estimated price) with HHI
    concentration snapshot to trigger arbitrage vs. rest.
  - `CounterpartyLog`: ToM-lite record of fulfilled vs. defaulted trades to bias offers.
  - Personality hooks: `risk`, `reciprocity`, and `thrift` map to spread width and escrow sizes.
- **Decision flow**
  1. Update price book from latest observation; detect shortages (price spike + low reserves).
  2. Choose between `PRODUCE` option (gather/craft) or `MARKET_MAKE` option (post offer, wait tick).
  3. Publish intentions via `SPEAK` using grammar `"trade:<item>:<qty>:<price>"` for coordination.
  4. When sanctions detected against trader, fall back to internal consumption until resolved.
- **Actions emitted**
  - `GATHER`, `CRAFT`, `TRADE`, `BUILD` (for furnaces/workbenches), occasional `SPEAK`.
- **Implementation notes**
  - Lives in `python/agents/policies/a2_trader.py`.
  - Configs under `configs/agents/trader.yaml` define reserve floors, price caps, and sanction
    tolerances.
  - Provides helper `quote_price(resource)` so other agents can inspect deterministic behavior.
- **Tests**
  - Unit: price book updates, spread calculation, counterparty scoring, sanction fallback.
  - Property: no negative inventory; escrow never exceeds reserves.
  - Scenario/E2E: multi-agent config with two traders + one forager verifying price convergence and
    trade completion counts.

### Deliverables Checklist

1. **Docs** — This section plus references from `ROADMAP.md` and `AGENTS.md`.
2. **Policies** — `python/agents/policies/a2_caregiver.py` and `a2_trader.py` with baseline configs.
3. **Tests**
   - `python/agents/tests/test_caregiver_policy.py`
   - `python/agents/tests/test_trader_policy.py`
   - Scenario configs under `configs/scenarios/a2_*`.
4. **E2E** — Extend `tests/e2e/test_minimal_loop.py` (or dedicated files) to run caregiver/trader
   cohorts via `MultiAgentController` once `/observe_batch` is live on the server.

These policies unlock richer evaluation loops (e.g., dependents surviving only if caregivers respond,
or markets stabilizing when traders quote spreads), establishing the “solid e2e testing” baseline for
Phase A2.

---

## 12) Scenario Harness & Controller Integration

- **Scenario configs:** Store deterministic cohorts under `configs/scenarios/*.yaml`. Each entry maps
  a label → `policy`, optional `config` path, `persona`, and policy-specific params. Config paths are
  resolved relative to the repo root (see `configs/scenarios/a2_caregiver_loop.yaml` and
  `configs/scenarios/a2_trader_loop.yaml`).
- **Loader API:** `python.agents.scenarios.controller_from_scenario(client, path, **kwargs)` spawns the
  requested agents (honoring `use_existing: true` when a spec should reuse the currently observed
  agent) and returns a `MultiAgentController`. Internally it uses `build_policies_for_scenario()` to
  wire profiles, configs, and scripted policies.
- **Testing:** Unit tests live in `python/agents/tests/test_scenarios.py`; e2e smoke coverage extends
  `tests/e2e/test_minimal_loop.py` so the caregiver/trader controllers exercise `/observe_batch`.
- **Extensibility:** Future scenarios can inject custom policy params, personas, or spawn names.
  Always add new configs to `configs/scenarios/` and keep the YAML schema stable so automation
  (replays, dashboards) can template against it.
