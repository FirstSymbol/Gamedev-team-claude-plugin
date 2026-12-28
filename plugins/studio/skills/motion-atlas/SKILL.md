---
name: motion-atlas
description: "Use for any character, hand or creature motion: find a real recording, measured rule or finished scene first, put mocap on your rig, check contacts."
---

# Motion atlas: look up the real movement before you pose

## Mission
A library of 379 body recordings, 40 animated figures, 120 posing tasks, 394 described first-person shots, hand
statistics, 62 guides, finished Blender scenes and 60 tools. For first-person work also 32 symptoms with cause and
repair, 20 "same move, bad and good" pairs, a mannequin with five props and a measured hand rig. Start from what a body really does, then stylise.

## When
Blocking or fixing a clip, a grip, a reload, a gait, a fall, a creature; choosing timing; a joint, skin or
contact that looks wrong. Pure UI motion and property tweens do not need it.

## Commands
`A=${CLAUDE_PLUGIN_ROOT}/skills/motion-atlas/scripts/atlas.py` · scene scripts in the same folder.

| Step | Command |
|---|---|
| Find | `python $A find <words> [--kind clip,rule] [--limit 12]` (English or Russian, symptoms too) |
| Read one record | `python $A show <ID>` · a guide: `python $A doc <name> [section]` |
| Recording → your character | `blender -b hero.blend -P <scripts>/atlas_clip.py -- --armature Rig --clip <ID> [--first A --last B] [--loop] --save out.blend` |
| Raw BVH | `python $A clip <ID> --out x.bvh` |
| Symptom → repair | `python $A find <symptom> --kind fix`, then `show fix/<name>` |
| Library tool | `python $A run <tool> [--blend F] -- <its arguments>` |
| What is installed | `python $A status [--check]` |

The plugin carries the texts, tables and tools. Recordings, demo scenes and videos (1 GB) come from
`python $A install` (0.5 GB from the plugin's GitHub release; `--from <folder or zip>` for a local copy): once per machine for Claude Code and Codex together, plugin updates keep it. `status` says `core` and a
recording is needed, or it shows `edition` → ask the owner, then run `install`; never take it from anywhere else.

## Work order
1. `find` the action and the symptom (two or three wordings). Read the best clip, rule and practice record with
   `show`. The texts are Russian; quote IDs in your report, translate what you use.
2. Name what the record does NOT cover (`limit`, `coverage`, `evidence`): one person, one try, joint centres
   without skin, no forces. A search hit you did not open is not evidence.
3. Body motion: a recording exists → `atlas_clip.py`, then edit it. None fits → block by hand with the numbers of
   the nearest records (`references/rules.md`). Steady walk or run at a set speed: `gait_clip.py`
   (`studio:blender-mcp`, gait-data).
4. First person: `references/first-person.md`. Hands and props: the prop leads, the hands follow it; contact windows first (`references/hands-props.md`).
5. Style pass: exaggerate, retime, clear the silhouette. Raw mocap is a base, not a finished game clip.
6. `clip_check.py` + `clip_sheet.py` (`studio:blender-mcp`), look at the sheet; contacts with the library's tools.

## Rules
- Units: `L` = hip–knee–ankle length of the recorded person; multiply by your character's. Frames count from 0
  at the recording's own rate (30 or 120): state the rate with every frame number.
- Never edit the installed library and never run its builders on it. Tools write to new files you name.
- One recording is one person's way: take the order of events, contacts and proportions of time, not a "norm".
- A game video is an observation of what was visible. Never claim how that game is built inside.
- Say in the report which record gave what, and what was invented.
- Credits ship with the game: ACCAD recordings (`F1_ M1_ M2_`) and hand statistics are CC BY; CMU recordings are
  free to use, but not to resell as a mocap pack (`library/NOTICE.txt`).

## References
- `references/find.md`: problem → what to search and open, kinds of records, guides by topic.
- `references/clip-from-recording.md`: `atlas_clip.py` in full: loops, travel, feet, fixes, limits.
- `references/rules.md`: distilled rules for weight, steps, hits, falls, creatures with record IDs.
- `references/hands-props.md`: grips, two-handed weapons, reloads, first person: order and checks.
- `references/first-person.md`: first-person arms from brief to review: stages, curves, fist and finger checks, trace.
- `references/tools.md`: library tools worth using on your own scene, with example configs.
