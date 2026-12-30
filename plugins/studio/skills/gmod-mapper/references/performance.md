# Performance and visibility

## What costs
- The engine draws whole leaves that vvis says are visible. Doors with areaportals and a clean shell matter more than polygon counts.

## Order of work
1. Shell and room walls = plain brushes. Everything small (trims, columns, furniture blocks, stairs, ledges, roofs, terraces) in `m.detail()`.
2. Every door has a `func_areaportal`: the brush fills the opening exactly, `target` = the door name. `doors.py` does it.
   A portal must separate exactly two areas: a way around without a portal → vbsp complains and the portal is useless.
3. `fade` on small props (1000-1500), `lightmap=64` on large outer faces.
4. Open city or tall building: hint brushes. If vvis runs longer than two minutes, cut the sky with horizontal hints: bottom face
   `TOOLS/TOOLSHINT`, the others `TOOLS/TOOLSSKIP`, just above the roofs and at the storeys of a tower.
   Measured on a 27-storey city hall: vvis never finished → 45 s, visible clusters 515 → 139.
5. `-blocksize 8192` for vbsp (in the kit) keeps open sky in large leaves.
6. An own model beats many brushes for complicated shapes: it has LODs and does not cut visibility.

## Measuring
- `shot.py` prints the median FPS of each camera. Measure the worst places: street with the whole building, lobby, roof.
- Compare with `gm_construct` in the same run: the PC may be busy. A strange number → measure 2-3 times before acting.
- Say which build was measured (draft or final) and what else was running.

## DarkRP load
- The players will add hundreds of props, printers and vehicles. Leave them the room: few physics props, few dynamic lights,
  keep the map's own entities low (city hall with 82 doors: 381 edicts after start).
- Every `prop_dynamic`, door and `info_*` is an entity; `prop_static` and func_detail are not.

## Final checklist
- [ ] `--final` build without leaks; vvis time written down.
- [ ] No area visible from the street that should be hidden behind a closed door.
- [ ] FPS table: point, map, `gm_construct` in the same run.
- [ ] Cubemaps after the last build; then `--nav` if bots or NPCs are wanted.

## Sources
- https://developer.valvesoftware.com/wiki/VIS_optimization
- https://developer.valvesoftware.com/wiki/Hint_brush
- https://developer.valvesoftware.com/wiki/Func_areaportal
- Own measurements with this kit, 2026-12
