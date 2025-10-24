# 07 — Evolution & LoRA

- **Representation:** base model frozen + small adapters (skills/personas).
- **Reproduction:** crossover adapters and memory summaries; mutate ranks/alphas.
- **Selection:** multi‑objective fitness (survival, group benefit, reputation).
- **Serving:** hot‑swap adapters per task/role.

All adapter artifacts are small and versioned; never overwrite base weights.
