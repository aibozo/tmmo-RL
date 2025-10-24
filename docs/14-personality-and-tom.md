# 14 — Personality, Affect, and Theory of Mind

## Personality (latent, slow)

- 16D bounded vector with named axes (see `configs/agents.yaml`).
- Initialization: mixture of faction priors + noise; heritable across reproduction.
- Update: slow EMA toward behaviors that improve fitness; optional meta‑gradient.

## Affect (fast)

- Derived from deltas on drives and outcomes: surprise, pain, gain.
- Maps to exploration temperature, risk preference, and message tone.

## ToM (per-counterpart)

- Estimates personality, trust, reputation, capability tags, alliance.
- Updates from observed choices, trade terms, messages and sanctions.
- Maintains covariance (uncertainty); uncertainty increases exploration in interactions.
