# Testing Quick Reference

This guide summarizes the expected test surface so every task lands with the Definition of Done in
`AGENTS.md`.

## 1. Environment Prep

1. Create/activate the project virtualenv (Python 3.12+ recommended):
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -U pip && pip install -r requirements.txt
   ```
2. Export `PYTHONPATH=.` when running pytest so the in-tree `python/` packages resolve.
3. For e2e tests, run the server in a separate shell:
   ```bash
   cargo run -p server
   ```

## 2. Rust Workspace

- **All crates:** `cargo test --workspace`
- **Engine only:** `cargo test -p engine`
- **Server only:** `cargo test -p server`
- Run `cargo fmt -- --check` / `cargo clippy --workspace --all-targets` before pushing CI-heavy
  changes.

## 3. Python Unit / Integration

- Router + client stack: `PYTHONPATH=. pytest python/router/tests`
- Agent policies/controllers: `PYTHONPATH=. pytest python/agents/tests`
- Training utilities or other packages follow the same pattern; keep tests colocated with modules.
- Linting/formatting hook: `ruff check python/` (mirrors CI).

## 4. End-to-End Loops

- Minimal smoke (single agent + multi-agent controller + `/observe_batch` contract):
  ```bash
  PYTHONPATH=. pytest tests/e2e/test_minimal_loop.py
  ```
  The suite skips automatically when the server is not running; CI jobs should start the server first.
- Future caregiver/trader scenarios (Phase A2) live under `tests/e2e/` as well; reuse
  `MultiAgentController` so `/observe_batch` coverage stays exercised.

## 5. Debug Tips

- Router log issues? Run `python -m python.router.tools.tail_logs --kinds move.succeeded` after
  starting the follower to visualize hashes (tool TODO lives in backlog).
- When e2e tests fail, capture the latest `LogFollower` hashes and attach them to the bug report so
  deterministic replays are reproducible.

Keeping this checklist close (and updating it when workflows change) makes “docs-first, tests-always”
practical for every contributor.
