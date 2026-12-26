# <module/room id | area id> - environment spec | owner: environment-designer | status: <draft or draft-assumptions> | <YYYY-MM-DD>
Inputs: greybox <path §>, kit brief <§>, style guide <§>, narrative <path §>, tech-art budget <§>
(missing input → "MISSING, assumed: see A#" and status draft-assumptions)

## 1. Locked by level design (copied, not changed)
Footprint, doors/sockets, clear widths, cover (positions, heights), interaction slots, spawns, sightlines, routes.
## 2. Identity
Family, original purpose, what happened here (1-2 lines), 3-6 references (what to take / avoid).
## 3. Kit fit
| Module / kit piece | Count | Grid cells | New? (≥ 3 uses) | Notes |
## 4. Surfaces
Material family; tiling vs trim strips per element; wear types (≥ 3 of 5) with vertex-colour channel; decals (if allowed).
## 5. Dressing plan
One line per object, also pipes, brackets, switches, lamps (how: photoreal-lowpoly.md §Rooms); no line = not built:
| Object | Made of, how | Parts it needs to work | Held by | Used, aged by | So it shows |
Layers 2-5 as clusters: | Cluster | Cells | Items | Height max | Collider? | Clear-zone check |
## 6. Story vignette
Cause → action → consequence; props; read distance (≤ 5 m without text); narrative fact; note slot (if any).
## 7. Readability
Gameplay objects in the room and their contrast plan (value, saturation, shape, light); what is forbidden near them.
Reserved hues (style guide § or assumption A#): | Hue (name / hex) | Reserved for | Allowed in dressing? (default no) |
## 8. Mood and light intent
Purpose; light-anchor plan (count, cells, type, temperature, dead/flicker %); emergency and objective
states; fog; dark pockets; audio-emitter intents.
## 9. Budget
| Metric | Budget (source) | Planned | Deviation owner |  (tris, slots, colliders, props, glass, lights, textures)
## 10. Acceptance checks
Artist A1..An; technical-artist T1..Tn (light/fog values); level-designer L1..Ln (paths, cover,
sightlines intact); captures C1..C3 with positions and FOV.
## 11. Open questions / assumptions / deviations
| ID (Q# / A# / D#) | Item (A#: missing input + assumed value + why) | Owner | State |

## Checker list
1. Greybox numbers re-measured on the built room (clear widths, cover heights, steps), not taken from the maker.
2. Captures per readability-mood rules; Luma contrast and saturation measured by script; greyscale pass.
3. Wear types counted; vignette readable at 5 m (blind read by a fresh agent: "what happened here?").
4. Budgets vs table; kit reuse; no unique textures. Verdict PASS/FAIL with numbered defects.
