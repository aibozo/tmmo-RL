# 03 — Rewards & Drives

Total reward:
\[ r = w_E r_E + w_H r_H + w_S r_S + r_{shape} \]

- **Homeostatic (r_H):** Huber loss on deviations from set‑points for hunger, thirst, temperature,
  fatigue, social. Deficits also modulate decision style (discount, exploration).
- **External (r_E):** survival milestones, productivity, profits, contracts.
- **Social (r_S):** reputation, reciprocity, norm compliance; sanctions subtract.
- **Shaping (r_shape):** potential‑based only, so it doesn’t change optimal policies.

See `configs/` for defaults. Implemented in `engine/src/rewards.rs`.
