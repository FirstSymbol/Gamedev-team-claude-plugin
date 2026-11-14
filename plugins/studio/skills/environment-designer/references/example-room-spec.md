# Worked example: one room spec (generic, filled from templates/env-spec.md)
Read when: writing a first room spec on a project, or calibrating the level of detail expected.
All values are illustrative and follow the example kit in modular-kit (2 m cell, 4 m floor); replace
every number with the project's kit contract, greybox and budget values.

---
# LAB-02 Sample lab - environment spec | owner: environment-designer | status: draft | 2026-01-15
Inputs: greybox `<level doc> §LAB-02`, kit brief §lab family, style guide §palette, narrative
`<doc> §evacuation`, tech-art budget §interiors-mid tier.

## 1. Locked by level design (copied, not changed)
- Footprint 8 × 12 m (4 × 6 cells), height 4 m; doors: D1 small (west, cell A3), D2 large (east, D4).
- Clear path D1 → D2 width 2.0 m along row 3; interaction slots: terminal T1 (B1), sample fridge
  F1 (C6); low cover: bench line B4-C4 at 1.0 m; spawn S1 behind D2; sightline D1 → F1 open.

## 2. Identity
- Family: lab (tile, stainless, glass). Built for sample analysis by a mid-budget research operator.
- What happened: containment alarm 3 days ago → staff evacuated mid-task → one sample fridge forced
  open from inside. Maintenance level: in use until the event (clean, light wear, no decay).
- References (4): university wet-lab benches (layout), hospital lab signage (labels style), fume
  hoods (fixture forms), evacuated office photos (state of objects). Avoid: sci-fi glow panels.

## 3. Kit fit
| Module / piece | Count | Cells | New? | Notes |
|---|---|---|---|---|
| Lab wall tile 2 m | 14 | perimeter | no | 2 with service-panel variant marker |
| Door frame small / large | 1 / 1 | A3 / D4 | no | contract sockets |
| Fume hood inset | 2 | A5, A6 | yes (used in 4 labs) | ≥ 3 uses rule met |
| Ceiling grid + lamp housing | 24 | all | no | 6 lamp anchors |

## 4. Surfaces
- Walls: tiling ceramic (world-space) + trim strips skirting 0.125 m, panel seam 0.25 m.
- Wear (3 types): foot traffic lane D1 → D2 (R wear mask), splash stains under sinks (B wet), hand
  grime on fridge and terminal at 0.9-1.2 m (decal atlas tile 3). No rust, no moss (3-day age).

## 5. Dressing plan
| Cluster | Cells | Items | Max h | Collider? | Clear-zone check |
|---|---|---|---|---|---|
| K1 bench work | B5-C5 | microscope, rack, 5 tubes, binder, stool | 1.1 m | bench only | outside path row 3 |
| K2 evacuation | A2 | 2 coats on hooks, dropped bag | 1.8 m | no | outside D1 swing |
| K3 vignette | C6-D6 | fridge door open, tray on floor, glass trail to D2 | 0.9 m | fridge only | 1.5 m ring at F1 free |
| K4 storage | D1 | shelving, 3 boxes | 2.0 m | shelf | wall-hugging |

## 6. Story vignette
Cause → action → consequence: alarm (red strobe housing, dead) → sample tray dropped, stool knocked
over → fridge forced from inside, glass trail toward D2. Read at 5 m from D1 without text; note slot
N1 at T1 (narrative-designer text). Fact supported: "something left the fridge".

## 7. Readability
- F1 and T1: neutral indicator light, value contrast ≥ 25 luma vs 1 m ring (style threshold).
- Threat hue only on the fridge interior light; dressing saturation ≤ 0.25; no dark blobs near S1.

## 8. Mood and light intent
- Purpose: tension → reveal at F1. Lighting Mode: Shadowmask (verify tier with technical-artist).
- Anchors: L1-L4 ceiling fluorescents 4500 K, Mixed, no shadows (L3 dead, L4 flicker ≤ 1 Hz,
  Realtime); L5 fridge interior, threat hue, Realtime, soft shadow; L6 emergency 2400 K, Mixed.
- States: normal (L1-L4), alarm (L6 + strobe off by accessibility toggle). APV scenarios: normal, alarm.
- Probes: APV density override over benches; one baked box reflection probe = room bounds.
- Dark pocket: D1 corner only (off path). Emitters: fridge hum (C6), drip (sink A5).

## 9. Budget
| Metric | Budget (source) | Planned | Deviation owner |
|---|---|---|---|
| Tris per cell | ≤ 1,200 (tech-art §interiors) | 1,050 | - |
| Material slots per module | ≤ 2 | 2 | - |
| Props | ≤ 40 per 8 × 8 m → 60 here | 34 | - |
| Decals | ≤ 12 (verify) | 9 | technical-artist |
| Realtime lights | ≤ 2 | 2 (L4, L5) | - |

## 10. Acceptance checks
- A1 all pieces on grid, contract pivots; A2 UV2 authored on new hood; A3 no unique textures.
- T1 Light Overlap clean (≤ 4 Mixed per texel); T2 fridge light reads at C2.
- L1 path row 3 width 2.0 m re-measured; L2 bench cover 1.0 m intact; L3 D1 → F1 sightline open.
- Captures: C1 from the corridor 15 m outside D1 (room is shorter than 15 m), C2 at 5 m inside D1,
  C3 from D2 back to D1, C5 top-down with cell grid, C6 alarm state, C7 dummy at D1 and F1.

## 11. Open questions / deviations
| ID | Item | Owner | State |
|---|---|---|---|
| Q1 | Decal cap for mid tier | technical-artist | open |
| Q2 | Is the glass trail a gameplay clue (needs highlight)? | level-designer | open |
---

## Why this is a good spec (checker notes)
- Every number traces to a source (greybox, contract, budget) or is a named deviation.
- Wear types follow the story age (3 days: no decay); the vignette is cause → action → consequence.
- Light anchors state mode, shadows, temperature and states, so technical-artist needs no guessing.
- Open questions have owners; nothing in §1 was changed.

## Sources
- https://www.gdcvault.com/play/1012647 (Smith, Worch "What Happened Here?", GDC 2010)
- https://book.leveldesignbook.com/process/blockout/metrics (clear widths, door sizes)
- https://www.slideshare.net/JoelBurgess/gdc2013-kit-buildingfinal (kit reuse, footprints)
- https://docs.unity.com/en-us/engine/6000.0/manual/lighting-overview/lighting-light-sources/components/configuring/lighting-mode/lighting-mode (Shadowmask limit)
