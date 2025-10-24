# 04 — Communication (Cry → Proto → Adult)

- **Channels:** action (structured) and message (English tokens).
- **Infant:** cry tokens (e.g., HUNGER/COLD/PAIN/LONELY + intensity).
- **Child:** whitelist vocabulary; grammar‑constrained decoding.
- **Adult:** full emergent head (or VQ/Gumbel bottleneck) that maps hidden state → English tokens,
  with meanings learned via social rewards.

**Guarantee:** listener embeddings for messages are **separate** from base input embeddings to avoid
leakage of pretrained semantics. Grammar constraints are enforced server‑side.

Metrics: referential accuracy, topographic similarity, pragmatic informativeness.
