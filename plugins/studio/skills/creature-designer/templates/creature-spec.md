# Creature spec <asset-id> <name> | creature-designer | v0.1 | <YYYY-MM-DD>
Sources: brief <path>, behaviours <path#IDs>, style guide <§>, content notes <path>.
Status: draft → reviewed (art-director, game-designer) → frozen.

## 1. Intent and references
Role in play (1-2 lines), threat class/level, encounter range. Refs: 3-6 (path/URL + what is taken).

## 2. Structure diagram
ASCII side + front views with heights (m) and part names; mermaid part hierarchy if useful.
Annotated reference images: `.team/reports/art/<asset>/refs/*.png` (part → function).

## 3. Proportions and metrics (m)
| Part | Size (w × d × h) | Centre z | Rigid/soft, attaches to |
Totals: height, width, footprint, COG, support points/rule, ratio to player height.

## 4. Skeleton plan
Type: Generic | Humanoid (reason). Root at <pivot>. Facing: <DCC axis> → Unity +Z (verify on import).
| Bone | Parent | Deform | ROM (axis: min..max°) | Purpose / clips |
IK chains <chain, target, pole>; spline IK <chain, bones>; physics bones <list | none>.
Counts: deform <N> / control <M> (budget ≤ <X>). Influences ≤ 4.

## 5. Deformation and topology (for the modeler)
Bend zones (loops), rigid zones, shape keys (name → purpose), parts separable for LOD, collider set.

## 6. UV / texture zones
| Zone | Unique or tiling | Texel density / size | Maps | Glow mask rules |

## 7. Moveset (<fps> fps)
| Clip | Behaviour ID | Loop/one-shot | s / frames | Root motion | Telegraph frames | Hit frames | Events |

## 8. Game constraints
Capsule r/h, NavMesh agent class, hitbox zones + weak point, door classes it passes, LOD distances,
max on screen.

## 9. Unity export constraints
Generic/Humanoid, root node, ≤ 4 influences, bone limit, blend shapes, clip split (one FBX or model + anims).

## 10. Acceptance checks
Artist A1..An (numeric: heights ± 2 %, tris per LOD, readability tests, forbidden readings absent,
open edges 0). Animator B1..Bn (bone count, ROM kept, loop seam delta < 1e-4, telegraph/hit frames as
table, ≤ 4 weights, Unity import with expected clips and bounds).

## 11. Open questions / deviations log
| # | Question/deviation | Owner | Date | State |

Rules: one page per section; every number with a unit; every clip has a behaviour ID or "ambient";
freeze before makers start; changes after freeze go to §11 with a date. Identifiers in English.
