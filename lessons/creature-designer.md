# Lessons: creature-designer
| ID | Date | Sev | Tags | Rule | Evidence | Hits |
|---|---|---|---|---|---|---|
| G-158 | 2026-11-14 | S2 | creature-design,spec,silhouette,emission | Check each spec dimension against mesh resolution and view angle: feature widths >= 1.5 voxels, glow depth vs viewing angle, see-through voids, gaps >= 6 px at read distance. | src: p:18488f2c32d61514:L-072; art check of spec v0.1 found 5 such defects | 1 |
| G-159 | 2026-11-14 | S3 | creature-design,gameplay,spec | Before freezing a creature spec, define each state's behaviour (move, attack, exit) and level constraints (passage height vs agent) with game-designer; no open verify notes. | src: p:18488f2c32d61514:L-073; game-design check found 2 undefined items | 1 |
