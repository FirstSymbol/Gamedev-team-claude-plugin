# Layout file, plan picture and level checks
Read when: planning, changing or reviewing the space of a level (rooms, doors, stairs, cover, spawns, routes), before any greybox.
Not for match-3 boards (casual-puzzle-levels.md).

One `level.json` is the plan. Draw it, get it approved, build the greybox from its numbers. A prose layout cannot be measured.

## Commands
`<scripts>` = `skills/level-designer/scripts`. Host Python with numpy, or Blender's Python (`blender -b -P <script> -- <arguments>`).
- `python <scripts>/layout.py init --out level.json --name lab` writes a small level that passes; change it into yours.
- `python <scripts>/layout.py check level.json` checks the plan only: ids, overlaps, doors in walls, stairs, cover heights, keys, room graph. Run after every edit.
- `python <scripts>/level_metrics.py level.json --out out/` does the same, then walks the level and looks around in it. Writes `metrics.json`, `plan.png`, `analysis.png`.
  `--only routes,sight,spawns,landmarks,cover,pockets,pacing,clutter` picks parts; `--no-pictures` is faster.
- `python <scripts>/layout.py draw level.json --out plan.png` draws without walking: routes are then straight dashes between stops.
- `python <scripts>/layout.py diff old.json new.json` lists what was added, removed, changed, and moves in metres.
Exit code 1 = at least one FAIL. A role without a shell writes `level.json`, lets another agent run these commands, then reads `metrics.json` and the pictures.

## Example that passes
```json
{"schema": "level_layout/1", "name": "pump_room", "units": "m", "mode": "sp",
 "player": {"width": 0.8, "height": 1.8, "eye": 1.65, "crouch_eye": 1.0, "speed": 4, "sprint": 6, "jump": 1.2, "step": 0.3},
 "limits": {"sight_max": 22, "cover_gap": 7},
 "wall": {"thickness": 0.2},
 "floors": [{"id": "F0", "z": 0, "height": 3}],
 "rooms": [{"id": "airlock", "rect": [0, 0, 5, 5], "use": "start"},
           {"id": "pumps", "rect": [5, 0, 17, 10], "use": "combat"},
           {"id": "exit_hall", "rect": [17, 5, 21, 10], "use": "exit"}],
 "doors": [{"id": "d_in", "at": [5, 1.5], "width": 1.2, "height": 2.2},
           {"id": "d_out", "at": [17, 8], "width": 1.2, "height": 2.2}],
 "landmarks": [{"id": "pump", "at": [10.5, 5], "size": [2, 2, 2.6]}],
 "cover": [{"id": "crate_a", "at": [8, 3.5], "size": [0.8, 1.8, 1.1]}, {"id": "crate_b", "at": [14, 6], "size": [0.8, 1.8, 1.1]}],
 "spawns": [{"id": "player_1", "at": [1.5, 3.5], "yaw": 0, "team": "player"}, {"id": "enemy_1", "at": [15.5, 4], "yaw": 180, "team": "enemy"}],
 "goals": [{"id": "way_out", "at": [19.5, 7], "kind": "exit"}],
 "nodes": [{"id": "choice", "at": [6.5, 2], "kind": "decision", "sees": ["pump"]}],
 "paths": [{"id": "main", "kind": "critical", "via": ["player_1", "choice", "way_out"], "time_s": 5}],
 "beats": [{"id": "fight", "room": "pumps", "kind": "combat", "intensity": 6, "time_s": 40}]}
```

All fields: docstring at the top of `layout.py`. Rules that are easy to miss:
- Draw rooms along the middle of the walls. Neighbours share an edge and get one wall; clear width = outline minus wall thickness.
- `at` of a door lies on that shared edge. `at` of everything else is its centre. x right, y up, yaw counter-clockwise from +x.
- Measure the real controller for `player`. All widths and times follow from it.
- `limits` are promises of this level (`sight_max`, `cover_gap`, `route_width`, `see_share_max`, for `"mode": "mp"` also `team_gap_s`, `contact_s` as [from, to]).
  A clearly broken promise is a FAIL, a broken default only a WARN. Set them from weapon ranges and sprint speed, not after the result.
- Give every fight room `"use": "combat"`, every place of choice a node with `sees`, every route a path. Without them the part is not checked.

## Read the output
1. `NOT CHECKED` lines first (`not_checked` in the JSON). A PASS says nothing about those parts.
2. Findings, worst first: place, measured value, limit with its source, a fix with a number. Same numbers as markers on `plan.png`.
3. `plan.png`: walls are where you meant them, routes run where players should go, the longest view is one you want.
4. `analysis.png`: red spots see most of the floor. A red spot next to cover is a power position: open a second way to it.
5. Facts without a verdict: path length and seconds, narrowest width, loops, single connections, share of floor seen, first contact, team times.

## Finding -> cause -> fix
| Code | Cause | Fix |
|---|---|---|
| `ROOM_NO_DOOR`, `UNREACHABLE`, `CUT_OFF` | no opening, or props close the way | add a door on a shared edge; clear the way in |
| `KEY_LOCKED`, `SOFT_LOCK`, `NO_WAY_OUT` | key behind its own door; one-way drop into a trap | move the key to the near side; add a way back |
| `DOOR_NARROW`, `ROUTE_NARROW`, `ROUTE_BLOCKED` | furniture or door against the player width | move the two things the message names; do not shrink the player |
| `STAIR_STEEP`, `STAIR_LAND`, `STAIR_BLOCKED` | run too short, no floor to stand on at an end | use the length in the fix, or a landing and a turn |
| `COVER_HEIGHT` | between crouch cover and full cover, or below both | 0.90-1.25 m or at least 1.75 m; props that are no cover stay at 0.50 m or lower |
| `COVER_FAR` | open run longer than the promise or 2 s of sprint | one piece at the given point, not a row of boxes |
| `COVER_IDLE` | shields from no enemy spawn | turn it across the line to the enemy, or call it dressing |
| `SIGHT_LONG`, `SEES_ALL` | doors in one line, open middle | offset one door; place a block taller than eye height at the given point |
| `SPAWN_SEEN`, `SPAWN_ONE_STEP` | enemy has a line to the spawn or one step beside it | full-height screen, or move the enemy |
| `LANDMARK_HIDDEN`, `NO_PULL` | wall before the landmark; long blind stretch | raise or move it; add a lit door or a view |
| `DEAD_END` | room or alcove with one way in and nothing inside | reward, story, hiding place, second way out, or remove it |
| `ONE_ROUTE` | every fight goes through one opening | add a flank |
| `PATH_TIME` | plan and geometry disagree by more than 20 % | correct the wrong one; then check the beats again |
| `CONTACT_TIME`, `TEAM_TIME` | spawns too near, too far, or uneven | move spawns by the distance in the fix |
| `PACE_EMPTY`, `PACE_SAME` | over 45 s of walking without a beat; three equal beats | add a view, choice or threat; put a rest between |
| `CLUTTER_EVEN` | props sprinkled at equal distances | groups of 3-7 at walls and work places, open floor between |

## Numbers behind it (player 1.8 m; the checks scale them to your player)
- Doors 1.10-1.25 x 2.20-2.40 m. Passages at least 2 player widths; side ways 2-3 m, main ways 4-5 m. Ceilings 2.7-3.3 m.
- Stairs 30-35 degrees, riser 0.15-0.18 m, tread 0.28-0.30 m. Ramps up to 30 degrees; from 30 to 45 degrees nobody can tell whether it is walkable.
- Cover gap 2-3 m at least; at most sprint speed x 1.5-2.5 s. Cover on more than 25 % of the floor crowds the fight (start value).
- First contact 5-12 s in arenas, 8-14 s in tactical maps. Both teams at a neutral goal within 0.5 s (start value).
- In six shipped tactical maps the longest view per point ends at 41-78 m (90 %); a usual point sees 7-10 % of the map, the best one 17-24 %.
- At least one loop per arena. Greybox grid = player width or twice that. Floors and walls have real thickness from the first day.
- Start values are guesses to replace after 5-10 playtests: write yours into `limits`.

## Limits of the checks
- They cannot judge fun, fear, beauty, fairness or whether players notice the landmark. Report "no defects found", never "good level"; then playtest.
- Stairs and ramps count as solid down to the floor: a spawn or a way under them is reported as stuck or blocked.
- An empty corner of a large open area may pass, and a harmless alcove may get a `DEAD_END` warning: look at the plan.
- Flat floors joined by links. No terrain, no jumping or climbing routes, no crouch-only passages, no moving parts; lights and cameras are not judged for looks.
- First contact = both teams run straight to one spot; it ignores seeing or shooting each other earlier.
- Widths come from a raster of 1/8 player width (narrow spots are measured exactly). Very large levels get `GRID_COARSE`: split the file.
- The plan is checked, not the built scene. After building, compare sizes in the editor with the file, and keep the file current.

## Sources
- https://book.leveldesignbook.com/process/blockout/metrics (doors, passages, stairs), https://book.leveldesignbook.com/process/combat/cover (cover classes)
- https://80.lv/articles/defining-environment-language-for-video-games/ (cover heights, slopes that confuse)
- https://community.bistudio.com/wiki/Arma_Reforger:Environment_Metrics (doors, ceilings, stairs)
- https://www.seattle.gov/documents/Departments/SDCI/Codes/SeattleBuildingCode/2021SBCChapter10.pdf (stairs, headroom)
- https://docs.google.com/document/d/1fAlf2MwEFTwePwzbP3try1H0aYa9kpVBHPBkyIq-caY (cover gap, contact times)
- https://github.com/pnxenopoulos/awpy-data (maps measured for views and contact times), https://book.leveldesignbook.com/process/layout (plan drawing)
- https://gamedeveloper.com/design/skyrim-s-modular-approach-to-level-design (two agents pass), https://book.leveldesignbook.com/process/blockout (grid)
