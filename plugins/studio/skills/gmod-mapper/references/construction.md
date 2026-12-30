# Building with brushes and entities

## Numbers (1 unit = 1.9 cm, 1 m = 52.49 units)
| Thing | Units |
|---|---|
| Player | 32x32x72, crouched 36, eyes 64 |
| Step | <= 18; comfortable stairs rise 8, run 12 |
| Single door opening | 48x108 for `door01_left`; double 96x128 |
| Corridor | >= 96, busy public one 128-192 |
| Room height | 128 small, 144-176 office, more for halls |
| Grid | rooms, walls and openings on 16; walls 16 thick |
| Limits | 32768 brushes, 256 areas, 1024 brush models, coordinates +-16384 |

## Sealed shell first
- The map is a closed box of plain brushes (sky brushes on the outside). func_detail, displacements, water and entities do not seal.
- Buildings: `plan.Level`, rooms as rectangles on the 16 grid; everything that is not a room or an opening becomes wall. No leaks, few brushes.
- Convex brushes only. Hidden faces `NODRAW`. `info_player_start` slightly above the floor.
- `L.reach("hall")` lists rooms that cannot be reached: must be empty for each storey (stairs and lifts link storeys).

## Python API in short (docstrings in tools/vmf.py, plan.py, doors.py, darkrp.py)
- `m.box(lo, hi, mat)`; `mat` = name or `{"top": a, "*": b}`; `Tex(name, scale=, fit=(w, h), rot=, lightmap=)`.
- `m.prism`, `m.column`, `m.arch`, `m.dome`, `m.wall(holes=)`, `m.stairs`, `m.terrain`, `m.overlay`, `m.rope`.
- `with m.detail(): ...` everything inside becomes one func_detail.
- `m.prop(model, at, yaw, fade=1500)`; `z=` stands the model on that level.
- `m.ent(cls, origin, solids, outputs, **keys)`; `outputs=[(event, target, input, parameter, delay)]`.
- `rp.window(L, rect, h, sill, bars=)`: glass or bars with an areaportal that is always open. Never leave a bare window: its room
  would join the street and the door portals would stop working.
- `L.room`, `L.door` (bare opening), `L.cut` (outside), `L.build()`, `L.reach()`.

## Two storeys (see templates/example_town.py, the house)
- One `Level` per storey with the same outline. Lower: `Level(m, ..., -32, 8, 144)`, upper: `Level(m, ..., 144, 152, 304)`: z0 of the upper = z1 of the lower.
- `z1` must be above floor + room height, else the room has no ceiling.
- The stairwell is a room in both: lower with `top=True`, upper with `void=True`. Stairs: height 144 = 18 steps of 8x12, 216 long, landing behind.
- The slab edge at the void is NODRAW: cover it with a parapet or trim. `reach()` sees one storey: test the stairs by walking.

## Materials and models that work (searching costs time)
| Use | Name |
|---|---|
| Walls | `plaster/plasterwall003a`, `concrete/concretewall001a`, `brick/brickwall001a` `003a` `009a` `014a` |
| Floors, ground | `wood/woodfloor005a`, `tile/tilefloor001a`, `concrete/concretefloor001a` (tiles), `concrete/concretefloor005a` (pavement), `nature/grassfloor002a` |
| Ceiling, metal, glass | `plaster/plasterceiling003a`, `metal/metalfloor001a`, `glass/offwndwb` (`glass/glasswindow007a` is wire mesh) |
| Asphalt, road paint | none found by name: noise texture through `vtf.save` |
| Static props | `props/cs_office/` sofa, bookshelf1, bookshelf2, light_ceiling; `props/de_inferno/` light_streetlight, tree_small, bench_wood, bed; `props_combine/breendesk` |
| Only dynamic | `furniturefridge001a`, `file_cabinet1`, `prison_bedframe001a` |
- `light_ceiling.mdl`: model at ceiling - 6, light entity 44 below the ceiling, power 55-65.

## Traps already paid for
- `lua_run` code: no double quotes (use `[[text]]`), <= 1020 characters. In output parameters no commas either: put a function into `Code`, call it by name.
- vbsp strips non-Latin text from key values: Cyrillic titles or messages arrive empty. Pass them as `string.char(...)` through `lua_run`, or paint them on a texture (`vtf.sign`).
- An entity name must differ from the names of func_instance.
- `door01_left`: origin on the hinge, centre z = 54; at yaw 0 the leaf goes +Y, at yaw 90 it goes -X.
- Stock models face different ways (`chair_office01a` looks along +Y: to face angle a use yaw a-90). Check one screenshot before placing forty.
- Furniture near a door: sweep the 90 degree leaf in the plan, or the test will find a blocked door.
- `Open` sent to a locked door does nothing: `Unlock` first, `Open` 0.02 s later.
- `func_tracktrain`: `speed` is the initial speed, `startspeed` the maximum.
- `trigger_push` upwards needs more than 600 (gravity).
- `material` of func_breakable is a number, not a word.
- 3D sky: a box aside, `sky_camera`, scale 1:16; grass there without sprites (`..._noprop`).
- Displacements never seal: a plain brush goes below.

## Looks
- Real building → collect photos and plans first, list the parts that make it recognisable, build those before the interior.
- Light by rooms: a lamp model where the light entity is; check glare on a screenshot (office lamps of 230 were too bright, 160 fine).
- `lightmap=64` on huge outer walls, 16 inside. Reflections need `env_cubemap` in each room type and a `--cubemaps` pass.
- Judge from the sheet: one frame per room type, one from the street, one from the far end of the map.

## Sources
- https://developer.valvesoftware.com/wiki/Func_detail
- https://developer.valvesoftware.com/wiki/Prop_static
- https://developer.valvesoftware.com/wiki/BSP_Map_Optimization
- Own runs of this kit, 2026-12
