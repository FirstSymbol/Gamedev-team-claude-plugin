# Maps for DarkRP (the default target)

Facts below are from the DarkRP source (`master`, 2026-12-22, commit b73f60e). A server changes them in the `darkrpmodification` addon:
ask for its `jobs.lua`, `doorgroups.lua`, `settings.lua`.

## What the gamemode takes from the map
| Thing | Rule |
|---|---|
| Doors players can buy | `prop_door_rotating`, `func_door`, `func_door_rotating` only. `func_movelinear` and `prop_dynamic` count as doors for the lockpick and ram, but cannot be sold |
| Keys read from the map | `DarkRPNonOwnable 1`, `DarkRPDoorGroup <exact name>`, `DarkRPCanLockpick 0`, `DarkRPTitle <Latin text>` |
| Unknown door group | ignored silently: the door stays for sale. The kit prints `[map] this server has no door group` in the server console |
| Default groups | `Cops and Mayor only`, `Gundealer only` |
| Default job commands | citizen cp gangster mobboss gundealer medic chief mayor hobo (cook with hungermod) |
| Jail | positions live in the server database per map name. None → **police cannot arrest at all** |
| Job spawns | also in the database; none → the job uses `info_player_start` |
| Occupied spawn | the gamemode searches up to 600 units in steps of 30: a small closed room with too few places lets players appear outside it |

## Do it with the kit
```python
from darkrp import DarkRP
rp = DarkRP(m)
rp.single(L, rect, "shop1")                                          # for sale
rp.single(L, rect, "cell1", rp=dict(group="Cops and Mayor only"))    # starts locked, because it has a group
rp.double(L, rect, "front", face, edge, rp=dict(own=False, title="City Hall"))
rp.jail(x, y, 0); rp.spawn("cp", x, y, 0)
rp.window(L, rect, h=112, sill=32)                                   # shop window; bars=True for a cell
rp.finish(); rp.write_data(N)                                        # once, at the end
```
- The map itself writes jail and spawns: when the server has none, and after a build with other positions (this replaces admin changes).
- A double door is one purchase: the second leaf `<name>_b` is locked, not for sale, closed to lockpick and ram, and obeys the main leaf.
- Doors are open to everyone until somebody locks them. A group only gives keys, so the kit locks group doors at map start (`locked=False` turns it off).
- Titles in any language work: `finish()` sets them through `lua_run`.

## Layout for roleplay
- Police: front desk open to the public, group doors behind it, cells whose doors only the police open, 1 jail position per
  place and at least 3; room to stand 40 units apart. Released players respawn at the normal spawn (`telefromjail`).
- City hall: mayor's office behind a group door, a wall for law boards (at most 2 per mayor).
- Shops: buyable door, a counter, a window or wide opening to the street, a back room.
- Homes and bases: buyable doors, one or two rooms, 128+ units free on a side for printers and props; two ways to be raided, not five.
- One property = as few doors as possible: a player owns at most 20 doors, each costs 30 by default.
- Public places never get buyable doors: `own=False`, or somebody buys the street, the stairs or the lift lobby.
- No spot that can be reached and locked for good: jump into every shaft and roof in the test.
- Voice is local: 550 units and no wall of the map in between. Meeting places fit inside that.
- Hobo job cannot buy doors: leave alleys, a park, underpasses.
- Spawn area: at least 16 free `info_player_start`, better as many as slots, away from the police.
- Roads for vehicles: lanes 192+, turns without steps; parking next to shops.

## Map props under prop protection (default settings)
- Players cannot physgun or toolgun map props, but they can use them, throw them with the gravity gun and damage them.
- So loose furniture gets scattered: furniture = `prop_static`; `prop_physics` only where play needs it.

## Updating a live server
- Settings made with chat commands (F2 menu, `/toggleownable`, `/togglegroupownable`, `/title`) are stored by map name and door number.
  After a rebuild numbers may shift and land on other doors. Keep permanent settings in the map.
- Big change → release under a new name (`rp_city_v2`): clean database rows, and clients do not get "map differs".
- Admin commands: `/jailpos` (reset + set), `/addjailpos`, `/setspawn <job>`, `/addspawn <job>`, `/removespawn <job>`.
- Map name: Latin lowercase, `rp_` prefix.
- `lua_run` in the map runs on the server: tell the server owner what it does (titles, ram rule, jail, spawns).

## Tests (all in the real gamemode)
1. `tools/testgame.py create <folder> --gamemode <folder>/darkrp` (download DarkRP into a folder named `darkrp`; never into the human's game without a yes).
2. `HAMMER_GMOD=<folder>`, build, `shot.py <map> --test --gamemode=darkrp`.
3. Checks: DarkRP runs; a buyable door is bought with `/toggleown` and money goes down; a closed one is refused; group keys work for the
   police and not for a citizen; an arrested player stands in the cell and cannot walk out; released player gets out; each job spawns at its place.
   `templates/example_test.lua` does all this for any map of the kit; add only what is special (stairs, lifts).
4. Read the `[map]` lines `shot.py` prints: missing jobs or groups.

## Sources
- https://github.com/FPtje/DarkRP (gamemode/modules/doorsystem, positions, police, fpp; gamemode/config)
- Own tests in DarkRP with this kit, 2026-12
