# Creative bench

Measures how creative the studio's design roles are on a short prompt, and which model does it best.
Text only (no Blender, no images): fast, cheap and repeatable. Run it before and after a playbook change.

## Run
1. For each case in `cases.json` × each model (haiku, sonnet, opus): spawn the case's `role` agent
   with `model` and the prompt from `prompt_for(case)` below. Agents answer from knowledge; no tools,
   no files. Save each answer to `results/<date>-<tag>/<case>__<model>.md`.
2. Build the blind pack: `python tests/creative_bench/blind.py results/<date>-<tag>` → `blind.md`
   (answers shuffled, labelled A..), plus `key.json` (label → model). The judge never sees key.json.
3. Two judges (opus and sonnet, general-purpose) each score `blind.md` with `rubric.md` and return
   JSON. Save it as `judge_<model>.json` next to the pack.
4. `python tests/creative_bench/score.py results/<date>-<tag>` → `scores.md`: mean of both judges per
   answer, per model and per case, plus the per-criterion table.

## Prompt sent to every agent
```
CREATIVE BENCH. Owner's short request (verbatim): "<case.request>".
Answer from your own knowledge: no tools, no files, no questions. Follow your playbook's creative
process. Output in English, at most 70 lines, exactly this shape:
# Directions
## A <name> - <one-line pitch>
- References (3 real works/artists, what to take from each):
- Shape language:
- Palette (5 hex + area %):
- Materials / rendering recipe:
- Motion personality:
- Signature detail (the one thing people remember):
- Risk:
## B ... ## C ... (same fields)
# Pick
<which one and why, 2-3 lines>
```
