# Sound recipes, build/check tools, sources and licences
Read when: before editing a recipe, building/checking sounds, adding a category, or registering a source.
If the project has an audio build tool (recipe files → rendered WAVs + manifest), read its README section
you need; do not copy it into specs. No tool → the same rules apply to sourcing lists and a loudness meter.

## Ownership split
- audio-designer: recipe files, built outputs (written by the tool, never hand-edited), manifest,
  source register rows (licence, vendor, title, date, hash).
- audio-designer also owns the loudness targets and the audio bible (references/audio-direction.md);
  art-director approves mood/style only.
- unity-developer: tool engine code, analysis code and its version, editor windows, runtime catalogue.

## Recipe workflow
1. Copy the closest recipe in the same category; keep the seed; set count ≥ 6 for repeated sounds;
   per-variant colour via parameters/variants with predictable file names. Before reusing an older
   recipe as a base, check its sources against the current licence policy; list every source ID per recipe (G-324).
2. Layers: transient / body / mechanics / room; recorded material for realism, synthesis only where
   direction allows (motifs, devices, radio, UI); room via convolution with a real impulse response.
3. Build only the recipes you changed, by name; a bare build rebuilds every stale recipe and overwrote
   human-approved takes (diff manifest hashes vs committed files first, `git status` the output folder
   after) (G-321). Then check (loudness, true peak, clipping, DC, format, loop seams, distinctness); fix
   and repeat. Run the tool's tests before any commit (determinism, ±1 LU, seams).
4. Loops: LFO rates as whole periods per loop length; check the seam metric.
5. Commit (only when asked): recipe + built file (LFS if large) + manifest with explicit pathspecs; never
   `.meta`. Never a changed shipped recipe without its rebuild (else keep it as a candidate); before
   judging a shipped sound, compare its hash/duration with recipe and manifest - stale files hide (G-322). Deleting a built file that Unity references breaks GUIDs - that is a unity-developer decision.
6. Unity import presets apply by folder; a new category folder needs preset values from you
   (references/unity-mixer-spatial.md) and a Preset/validator from technical-artist.

## Loudness measurement
- Integrated loudness per ITU-R BS.1770 / EBU R 128 (LUFS, true peak dBTP); short one-shots: use
  momentary/short-term or a per-class window, not whole-file integrated alone.
- Windows and gates (EBU R 128 v5.0, 2023): momentary = 400 ms sliding, short-term = 3 s sliding,
  integrated gated at -70 LUFS absolute and -10 LU relative; a clip shorter than one 400 ms block gives
  a meter-dependent LUFS-I - report LUFS-M max plus true peak for it. R 128 sets no maximum LRA.
- Record scalars per sound (LUFS-I, LUFS-S max, dBTP, duration, centroid in the class window) in the
  check report; never paste waveforms.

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

## What metrics prove and what they do not
- Prove: loudness/true peak/clipping/DC, format, structure rules, loop seams/periodicity, motif
  distinctness, radio band, licence fields present.
- Do not prove: realism or emotion. A/B against references and the human's listening decide; say so in
  every review pack.

## Sources
- https://www.itu.int/rec/R-REC-BS.1770 (loudness and true-peak algorithm)
- https://tech.ebu.ch/loudness (EBU R 128 and Tech 3341/3342)
- https://tech.ebu.ch/publications/r128 (R 128 v5.0, 2023) and https://en.wikipedia.org/wiki/EBU_R_128 (windows, gates summary)
- https://sonniss.com/gdc-bundle-license/ (example library licence; verify current version)
- https://partner.steamgames.com/doc/gettingstarted/contentsurvey (Steam AI disclosure: pre-generated and live-generated content, "sound" named; checked 2026-11)
- Pack lessons G-320, G-321, G-322, G-324 (`lessons/audio-designer.md`)
