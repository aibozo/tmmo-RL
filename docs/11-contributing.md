# 11 — Contributing & Dev Workflow

- Use **Rust** for engine/server, **Python** for agents/training.
- Run `make dev` before opening a PR.
- Add/adjust docs in `docs/` for any new module or change.
- Keep functions pure where possible; determinism matters.
- Prefer property tests for invariants (regen, conservation, geometry).
