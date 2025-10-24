# 10 — Asset Pipeline (Plan)

- **Goal:** keep visualizer decoupled; assets are optional and pluggable.
- **Format:** start with 2D isometric spritesheets; plan migration to 3D later.
- **Anchors:** define per‑asset anchor points and bounding boxes in a manifest.

**Pipeline Steps**
1. Draft placeholder sprites (procedural or OSS packs).
2. Define `assets/manifest.json` with `sprite_id → file, anchor, bbox`.
3. Implement loader in visualizer; verify anchors with golden‑image tests.

**TODO[DETAIL]:** choose an OSS 3D generator; define export format & scale conventions.
