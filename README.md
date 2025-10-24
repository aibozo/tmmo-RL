# OSRS-Style Multi‑Agent LLM Sandbox (Starter Repo)

**Codename:** `osrlmmo` — a text‑first survival MMO with a lightweight visualizer, built for studying
emergent communication, scarcity economics, institutions, and adapter‑level evolution.

> World state is authoritative and text‑structured; agents act via a strict JSON Action DSL.
> A visualizer renders state for humans; agents “see” compact text observations.
> Communication is English‑token output with learned **meaning** (social RL), not inherited semantics.

---

## Quickstart

### Requirements
- **Rust** (stable, 2021 edition) – install via `rustup`
- **Python** 3.10–3.12
- (Optional) **Node** or **Godot/Unity** for custom visualizers, later

```bash
# 1) Python venv
python3 -m venv .venv
source .venv/bin/activate
pip install -U pip
pip install -r requirements.txt

# 2) Rust workspace build
cargo build --workspace

# 3) Run the server (text engine API)
cargo run -p server

# 4) Run a minimal Python e2e smoke test (in another terminal)
source .venv/bin/activate
pytest -q
```

### Make targets
```bash
make dev        # fmt + lint (Rust & Python) + unit tests
make test       # run Rust + Python tests
make run        # start the Rust server with default config
make docs       # quick links and doc index (prints paths)
```

### Where to start
- Read **[AGENTS.md](AGENTS.md)** if you’re an agentic coding assistant (pinned context & rules).
- See **[docs/01-architecture.md](docs/01-architecture.md)** for the big picture.
- The action language is in **[schemas/action.schema.json](schemas/action.schema.json)** and mirrored in `engine/src/actions.rs`.

---

## Project Mission

1. **Text‑first world** with deterministic rules and strict action validation.
2. **Real scarcity:** renewable vs non‑renewable resources, regeneration, externalities.
3. **Institutions:** markets, norms, sanctions, governance proposals and enforcement.
4. **Emergent language:** English‑token messages with meanings learned via social RL
   (cry → proto‑language → adult language), see **docs/04-communication.md**.
5. **Homeostatic drives:** physiology coupling to decision style and reward, see **docs/03-rewards-and-drives.md**.
6. **Evolution:** reproduction and adapter‑level evolution (LoRA), see **docs/07-evolution-and-lora.md**.
7. **Visualizer:** a camera‑driven view that stays consistent with text state; geometry spec in **docs/08-geometry-and-visualization.md**.

---

## Repository Layout

```
.
├── AGENTS.md                 # Pinned context for coding agents
├── ROADMAP.md                # Phased plan, deliverables, exit criteria
├── docs/                     # Detailed specs
├── engine/                   # Rust crate: authoritative world engine
├── server/                   # Rust crate: HTTP API facade over engine
├── python/                   # Client router, PettingZoo adapter, training stubs
├── schemas/                  # JSON Schemas for DSL & observations
├── configs/                  # YAML configs (drives, rewards, worldgen, grammar)
├── tools/                    # OpenAPI, scripts
├── .github/workflows/        # CI
└── tests/                    # E2E smoke tests & transcripts
```

---

## Language choices

- **Rust** for the world engine & server: safety + performance + deterministic control.
- **Python** for agent routing, evaluation, and (later) training loops.
- Visualizer is pluggable: start with a simple web canvas; upgrade to Godot/Unity later.

If you want to swap Rust with Go or C++, keep the API (OpenAPI) and JSON Schemas stable;
agent and training code won’t change.

---

## License

MIT (see `LICENSE`).
