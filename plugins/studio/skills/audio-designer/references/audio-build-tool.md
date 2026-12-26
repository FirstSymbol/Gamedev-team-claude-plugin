# A project's own audio build tool: recipes, builds, source register
Read when: the project has its own recipe files and build tool, or you register a source or commit built
audio. The pack scripts (SFX, music, checker, machine ear) → references/sound-scripts.md; they need no other tool.

## Ownership split
- audio-designer: recipe files, built outputs (written by the tool, never hand-edited), manifest,
  source register rows (licence, vendor, title, date, hash), loudness targets, the audio bible.
- unity-developer: engine code of the project's tool, its analysis code and version, editor windows,
  runtime catalogue. Pack scripts are used as they are; a fault in one goes into your report.
- art-director approves mood/style only.

## Recipe workflow (project tool; the safety rules hold for the pack scripts too)
1. Read the README section you need; do not copy it into specs. Copy the closest recipe in the same category;
   keep the seed; set count ≥ 6 for repeated sounds; per-variant colour via parameters/variants with
   predictable file names. Before reusing an older recipe as a base, check its sources against the current
   licence policy; list every source ID per recipe (G-324).
2. Layers: transient / body / mechanics / room; source of each layer by the ladder (references/sound-design.md);
   room via convolution with a real impulse response.
3. Build only the recipes you changed, by name; a bare build rebuilds every stale recipe and overwrote
   human-approved takes (diff manifest hashes vs committed files first, `git status` the output folder
   after) (G-321). Then check (references/audio-qa.md, metric definitions); fix and repeat. Run the tool's
   tests before any commit (determinism, ±1 LU, seams).
4. Loops: LFO rates as whole periods per loop length; seam value within the limit of audio-qa.md.
5. Commit (only when asked): recipe + built file (LFS if large) + manifest with explicit pathspecs; never
   `.meta`. Never a changed shipped recipe without its rebuild (else keep it as a candidate); before
   judging a shipped sound, compare its hash/duration with recipe and manifest - stale files hide (G-322).
   Deleting a built file that Unity references breaks GUIDs: that is a unity-developer decision.
6. Unity import presets apply by folder; a new category folder needs preset values from you
   (references/unity-mixer-spatial.md) and a Preset/validator from technical-artist.

## Report
- Per sound: loudness with its metric (audio-qa.md), dBTP, duration, centroid in the class window, sources.
- Scalars only. A picture (waveform, spectrogram) is allowed only when every layer is synth, own or CC0.

## Recorded sources and licences
- Royalty-free libraries (e.g. Sonniss GDC bundles) have their own licence text and version: check
  commercial use, no NC/ND, attribution/credits needs, redistribution limits; log the licence version and
  date (verify the current text before each new bundle).
- Raw files live outside git/LFS (local path from an env variable or gitignored config), verified by
  hash; provenance of mirrored files stays "unverified" until hashes match an official source.
- Binding agent rules: only scalars/tables about raw files in context; no waveform/spectrogram images,
  arrays, hex/base64; no ML or auto-tuning on raw data; generative models never see sources or game
  audio; raw files never in builds, repos, cloud backups or shares (unless the licence allows).
- Generative audio output = AI content: store disclosure (e.g. Steam) + the project's AI usage log
  (`studio:art-director` ai-assisted-art) via compliance-advisor; run generators without the raw-source path.
- Scope of the binding rules: licensed files. CC0 and own recordings may be measured, shown and turned
  into prints (`sfx_learn.py` accepts only these two).
- Machine ear: local models only, never on raw licensed files; on a render with a licensed layer only after
  compliance-advisor has cleared it; on renders from synth, own and CC0 layers freely.

## What metrics prove and what they do not
- Prove: loudness/true peak/clipping/DC, format, structure rules, loop seams/periodicity, motif
  distinctness, radio band, licence fields present.
- Do not prove: realism or emotion. A/B against references and the human's listening decide; say so in
  every review pack.

## Sources
- https://sonniss.com/gdc-bundle-license/ (example library licence; verify current version)
- https://partner.steamgames.com/doc/gettingstarted/contentsurvey (Steam AI disclosure: pre-generated and live-generated content, "sound" named; checked 2026-11)
- https://www.itu.int/rec/R-REC-BS.1770 (loudness and true-peak algorithm)
- https://tech.ebu.ch/publications/r128 (R 128 v5.0, 2023)
- Pack lessons G-320, G-321, G-322, G-324 (`lessons/audio-designer.md`)
