---
name: bugfix
description: Run the studio bug pipeline - reproduce, root-cause, fix with regression test, review.
disable-model-invocation: true
argument-hint: <bug description, log, or issue link>
---
# /studio:bugfix — bug pipeline
Bug: $ARGUMENTS

Follow `studio:team-protocol`. Reply in the user's language.

1. **Triage (main thread)**: severity S1-S4 (team-protocol §Severity map), area
   (Unity client / .NET server / admin web / build / infra), owner role. S1 involving money,
   wallet, RNG or personal data → also `security-engineer`; production incident →
   `devops-sre-engineer` first (mitigate, then fix).
2. **Reproduce** → `qa-engineer` ONLY when there is no repro (no steps, trace or log pointing at
   code); else go straight to step 3.
3. **Root cause + fix** → owning engineer (`unity-developer`, `dotnet-backend-developer`,
   `frontend-developer`, `rust-engine-developer`, `multiplayer-network-engineer`, `devops-sre-engineer`).
   Non-code bugs: Garry's Mod map → `gmod-mapper`; shader/import/VFX → `technical-artist`; mesh/rig/FBX →
   `blender-mcp-artist` / `blender-mcp-animator`; sound → `audio-designer`; live event/config →
   `liveops-manager` (+ `dotnet-backend-developer`); Unity UI layout → `unity-ui-developer`.
   Fix rule:
   fix the cause (not the symptom); checks by level (team-protocol §Checks). V0/V1: fix, one check,
   done. V2/V3: failing regression test first, root cause and blast radius in the bug report.
   The engineer runs the repro itself; no separate QA rerun.
4. **Review** → `code-reviewer` (sonnet) only for money/auth/concurrency/data fixes or > ~50 changed lines.
5. **Close**: a lesson for the role that introduced it (team-protocol §Lessons). Changelog only if asked.
Report: root cause (1–2 lines), fix (paths), test added, residual risk.
