# 08 — Geometry & Visualization

**Frames**

- **Tile frame T:** integer `(i, j, k)`
- **World frame W:** `(x, y, z)` in meters or tile units (we use `x=i`, `y=j`, `z=k` by default).
- **Camera frame C:** isometric screen `(u, v)` after projection.
- **Pose:** `p = (x, y, z, yaw, pitch, roll)`; we use yaw in `{0,90,180,270}` for simplicity first.

**Isometric projection (right‑handed):**

```
# tile size (tw, th), elevation scale ez; camera offset (cx, cy)
u = (x - y) * (tw / 2) + cx
v = (x + y) * (th / 2) - z * ez + cy
```

**Anchoring:** each asset has an anchor point in local model space (e.g., bottom‑center).
For a world pose `p`, the anchor is placed at `(u, v)`; rotations snap in 90° increments initially.

**Occlusion:** painter’s algorithm order by `(x+y, z)`; later switch to per‑tile Z‑lists.

**Text↔Visual consistency:** the engine emits per‑object
`{id, kind, pose, bbox, anchor, sprite_id}` so clients can reconstruct the same view.

**TODO[DETAIL]:** animated sprites, continuous rotation, and frustum culling rules.
