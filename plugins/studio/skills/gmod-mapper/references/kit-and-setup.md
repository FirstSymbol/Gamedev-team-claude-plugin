# Map kit: setup, commands, checks

## Setup (once per project)
| Need | Fact |
|---|---|
| Game | Garry's Mod on the Steam beta branch `x86-64`: compilers, `studiomdl` and Hammer++ sit in `bin/win64` |
| Hammer++ | Community editor by ficool2; unpack the build for the x86-64 branch into `bin/win64`. The main-branch build does not run there (seen 2026-12 with build 8873) |
| DirectX June 2010 runtime | `d3dx9_*.dll`. Missing → "Missing shader API" in Hammer++, "missing D3DX9_40.dll" in the game |
| Python 3.12 + Pillow | the kit itself; Blender only for own models |
| Install | `python <scripts>/init_kit.py <project>` copies `tools/`, `maps/`, `tests/`; `--update` refreshes `tools/`. It never overwrites map scripts |
| Paths | found through Steam; else `mapkit.json` in the project root: `{"gmod": "...", "blender": "...", "tmp": "..."}`. Check: `python tools/config.py` |

Installing the editor, the runtime or a gamemode into the human's game → ask first.

## Commands (project root)
| Command | Result |
|---|---|
| `python maps/<map>.py` | writes `maps/<map>.vmf` |
| `python tools/build.py <map>` | draft bsp, copied into the game. `--final`: full vvis and vrad. `--nocopy`: leaves the game's copy alone |
| `python tools/build.py --find <text>` | search materials and models |
| `python tools/vpk.py <text>` | models marked `static` or `dynamic` |
| `python tools/shot.py <map> --test --gamemode=darkrp "x y z pitch yaw" ...` | runs `tests/<map>.lua` in the game, screenshots to `shots/`, median FPS per point. 2-4 min with many doors: run in the background or set the timeout to 5 min. Old shots of the map are replaced |
| `python tools/shot.py <map> --cubemaps`, then `--nav` | reflections, bot navigation. After the final build only: a build erases reflections |
| `python tools/sheet.py <map>` | all screenshots on one sheet: Read this one image |
| `python tools/hammer.py <map>.vmf --check` | Hammer++ "Check for Problems". Own materials and models show as invalid there: they live in `content/`, not in the game. It only opens the `.vmf` and is safe for the human's game |
| `python tools/mdl.py <map> <name> <file> --height <units>` | own 3D model, see models-and-textures |
| `python tools/testgame.py create <folder> --gamemode <folder>/darkrp` | light copy of the game with DarkRP; then `HAMMER_GMOD=<folder>` for build and shot. `remove <folder>` when done |

## Rules of use
- The game and Hammer++ run on a hidden desktop and do not disturb the human. Never both at once, never two games.
- Stop only processes you started, by PID: the human may be playing.
- The human is looking at a map → build with `--nocopy` or under another name.
- `.vmf` newer than its script → somebody edited it in Hammer++. The script would erase that: ask first or save it under another name.
- Delete a test copy of the game only with `testgame.py remove`: a plain recursive delete can follow the links into the real game.
- Screenshots of single windows only, never the whole screen.

## Reading the build
| Message | Meaning |
|---|---|
| `leaked` | the map is not sealed; `out/<map>.lin` is the path from an entity to the void |
| `Skybox vtf files ... same size texture` | harmless for stock skies |
| vrad exit code `0xC0000005` | random crash on exit, the kit retries |
| a prop vanished without a word | vbsp drops a `prop_static` whose model is not allowed: use `m.prop`, it chooses the class |
| `areaportal touches` / does not separate | see performance |
- `-low` for the compilers on a busy PC makes them starve: leave it out. The kit gives them 4 threads.

## Tests
- `tests/<map>.lua` returns `function(T, p, wait)`: `T(name, ok, info)`, `p` the player, `wait(seconds)`.
- The map script writes facts for the test into `out/<map>.data.lua` (`DOORS = {...}`): test every door, not a sample.
- Minimum: every door opens, lets a 32x32x71 hull through and closes; every spawn is free; lifts carry a player both ways;
  stairs can be walked; every room can be reached (`Level.reach`); DarkRP checks from the darkrp reference.
- A check that passes without touching its object is worthless: record what the player really looked at.
- In a test set the view angles right before the action: on the hidden desktop the mouse drifts the view.

## Sources
- https://developer.valvesoftware.com/wiki/Hammer%2B%2B
- https://developer.valvesoftware.com/wiki/Hint_brush
- https://github.com/FPtje/DarkRP
- Own runs of this kit on three maps, 2026-12
