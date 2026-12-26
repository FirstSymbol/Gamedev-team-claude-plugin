# Unity mixer, 3D/occlusion, Web limits, voice/radio, import settings, budgets
Read when: writing `mixer-plan.md`, the 3D/priority/voice table, import presets, a Web audio plan or a budget check. You spec;
the mixer asset and code are built by unity-developer (check `git ls-files "*.mixer"` for an existing one).

## Mixer layout
- Groups (typical): Master → Music, Ambient, SFX-Weapons, SFX-World, Threat, Voice-Proximity,
  Voice-Radio, UI; reverb returns per zone type (corridor, room, large hall, outside). Legibility order:
  voice ≥ threat > weapons > world > ambient > music.
- Ducking (starting values): speech → Music -4, Ambient -3, SFX-World -2 dB (attack 80 ms, release
  400 ms); nearby shots → Ambient and Music -3 dB for 250 ms; weapons and threats never duck. Unity way:
  a Send from the trigger group into a Duck Volume effect on the target group; a new Send targets
  nothing at -80 dB, so pick the Duck Volume unit and raise Send Level (Unity Manual, mixer inspectors).
- Snapshots (proposal): Default, Combat, Downed (low-pass on world, voices clear), Stress (radio static
  via code), Device/Menu. `AudioMixerSnapshot.TransitionTo(seconds)`; settings sliders = exposed
  parameters (Master, Music, SFX, Voice, UI).
- No limiter in the stock mixer (6.3 LTS list, as of 2026-12: 13 effects; the Compressor's attack is
  10-200 ms, so short peaks pass). Keep the master ≤ -1 dBTP by headroom in the files, voice caps and ducking.
  A real limiter = plugin, or an own effect on Unity 6.7 → need goes to unity-developer (ADR).
- Set short-term/momentary loudness ceilings for combat with a full squad and a quiet → loud contrast (e.g.
  ≥ 8 LU). Integrated loudness targets and the session method → references/mix-loudness-accessibility.md.
- Convolution reverb: none in the stock mixer, only algorithmic SFX Reverb → offline IR tails baked into
  assets, SFX Reverb approximation per zone, or a plugin (Steam Audio Reverb: convolution/parametric/hybrid).
  Choice → tech-lead-architect ADR; spec zone reverb targets (RT60, pre-delay).
- Middleware (FMOD Studio, Wwise): same tables, mapped per references/middleware.md.
- Built-in Unity mixer facts (6000.3 manual): one Attenuation unit per group (-80 to +20 dB); Duck
  Volume units need ≥ 1 Send feeding them; new Sends start at -80 dB; Receive has no parameters.

## 3D settings table (one row per category; unity-developer applies)
| Field | Guidance |
|---|---|
| Spatial blend | 1 for world sources (mono assets); 0 for UI, music, own-weapon close layer (or 0.8) |
| Rolloff | Logarithmic by default; Custom curve for motifs (audible range from game-designer) and state objects |
| Min/Max distance | per category in m (e.g. footsteps 1/25, weapons 2/120 with far-shot swap ~40 m) |
| Spread / Doppler | spread 0-60° for big sources; Doppler 0 for networked sources (position jitter) |
| Priority | 0 = highest, 256 = lowest; value per category in the voice table (Budgets) |
| Occlusion | raycast → low-pass 22 kHz → ~1.2 kHz and -6…-12 dB for threat/world groups |
- Conflicting rules (e.g. "motif heard through walls without occlusion" vs "motif designed to survive
  occlusion") → game-designer (rule) + audio-designer (sound) decide; spec both variants until then.
- Runtime variation and voice limits → references/runtime-variation-voices.md.

## Spatializer and acoustics options (Unity ships none built in; choice = ADR)
| Plugin | Vendor | Platforms (Unity list) | Use |
|---|---|---|---|
| Steam Audio | Valve | Windows, macOS, Linux, Android | HRTF (custom SOFA), raycast occlusion, frequency-dependent transmission, realtime/baked reflections, baked pathing, physics-based reverb |
| Resonance Audio | Google (open source) | Android, iOS, Web | lightweight HRTF, mobile/Web |
| Meta XR Audio SDK | Meta | Windows, Android | Quest/VR |
| Microsoft Spatializer | Microsoft | Windows, Android | Windows Mixed Reality heritage |
| PHASE | Apple | iOS, macOS | Apple platforms |
| Qualcomm 3D Audio, Vive 3DSP | Qualcomm, HTC | Windows, Android | device-specific XR |
- Steam Audio cost: reflections/reverb are CPU-heavy → bake for mostly static scenes; GPU options
  (Radeon Rays, TrueAudio Next) are Windows 64-bit only. Occlusion is a point-source raycast.
- Check `ProjectSettings/AudioManager.asset` (Spatializer Plugin, Ambisonic Decoder) before proposing.
- Spec per category: HRTF yes/no, occlusion mode, transmission, reflections (baked/realtime/off).

## Web builds: what the plan above cannot do there
- Mixer: group Volume is the only property that changes. No effects, no low-pass snapshots, no reverb, no Duck
  Volume → bake EQ, reverb and room into the files; duck by lowering group or source volume in code.
- Clips become AAC, are held in memory (no streaming) and play with positive pitch only. Sound starts after
  the first click or key press: plan a silent first screen or a "tap to start".
- Loops: the encoder may alter the first 1,024 samples. Use a WAV with a lead-in of ≥ 1,024 samples (silence, or the
  run-up of music-rendering.md, Delivery) and its loop start (`smpl` chunk) behind it; test the seam in the browser build.
- iOS: the silent switch mutes Decompress On Load clips, not Compressed In Memory ones: choose per category
  and tell the human which sounds stay audible.
- Scriptable audio (Unity 6.3+) is not supported on Web.

## Voice and radio
- Radio DSP is code (e.g. `OnAudioFilterRead`): band ~300-3400 Hz, drive, compressor, squelch tail
  ~120 ms, stress-state static/dropouts; proximity voice 3D with a max range from game-designer.
- Audio-designer owns parameter targets, click/carrier assets and bus routing; code → unity-developer.

## Import presets (single source: audio-designer sets the values per category folder)
- Ownership: audio-designer owns the preset values; technical-artist encodes them as Unity Presets and
  import validators (`studio:technical-artist`, tooling); unity-developer wires runtime loading.
| Class | Format | Load type | Notes |
|---|---|---|---|
| Frequent short SFX (< ~1 s: steps, impacts, weapons) | ADPCM (≈ 3.5× smaller than PCM, low CPU) | Decompress On Load | ADPCM decompressed ≈ 3.5× memory |
| Medium SFX, vocals | Vorbis: start high, lower until an A/B vs the source is audible, step back up (typical landing ~50-70, heuristic) | Compressed In Memory | decoded on the mixer thread → DSP CPU |
| Music, beds, long loops | Vorbis | Streaming; on Web Compressed In Memory | ≈ 200 KB overhead per stream; Streaming CPU; cap concurrent streams |
| VO | Vorbis | Compressed In Memory (short barks) or Streaming (long lines) | per-language Addressables groups (references/voice-vo-pipeline.md) |
| Rare large clips | Vorbis | Compressed In Memory, Preload off | load on demand → may delay first play |
- Masters stay 48 kHz/24-bit WAV in source control; the engine compresses on import.
- Decompress On Load with Vorbis ≈ 10× memory - never for long clips. Chromium browsers default to
  Decompress On Load (Web builds: budget memory for it).
- Mono for 3D and for mobile 2D SFX where stereo adds nothing: deliver mono files. Force To Mono has its
  Normalize option on by default, which lifts every clip to full scale and destroys the class loudness;
  if you must use it, switch Normalize off.
- One project sample rate (e.g. 48 kHz); Sample Rate override (e.g. 22-32 kHz where inaudible) applies to
  PCM/ADPCM only; Load In Background for large boot sets.
- A WAV loops from the loop points in its `smpl` chunk; the pack scripts write them for loops. One file with
  intro + loop also uses them (verify in the target build and format).
- Available formats depend on the build target (console codecs differ) - read the Inspector per platform.
- Never accept a project-wide compression or sample-rate change: a bulk 8-bit/24 kHz conversion on a
  Switch port shipped audible quality loss (Callighan, 2023). Per-platform overrides per category folder,
  A/B against the source (level-matched, references/audio-qa.md), audio-designer sign-off with the
  human's listening verdict.

## Budgets
- Take DSP ms, main-thread ms and voice counts from the NFR. Unity defaults: Max Real Voices 32, Max Virtual
  Voices 512; read `ProjectSettings/AudioManager.asset` for the project's values.
- Voice table (the one source for priority, split and caps; start values for 32 real voices):

| Category | Priority | Real voices | Cap per event |
|---|---|---|---|
| Music stems | 0 | 8 = 4 stems, doubled in a crossfade (6 stems need 12) | never virtual, never stolen |
| UI | 0 | 1 | 2 |
| VO, radio, voice chat | 0-16 | 3 | 1 per speaker |
| Threat motifs, creature vocals | 32-64 | 4 | vocals 6 |
| Weapons | 64 | 8 | 10-15 over all shooters |
| World: steps, impacts, props | 128 | 6 | steps 8, impacts and casings 10-15 |
| Ambience | 160 | 2 | 1 bed, emitters by distance |

- More stems, voice chat or emitters than this → take voices from weapons and world, or ask for a raise and
  measure CPU first (`studio:unity-performance`). Multiplayer: cap per source as well as per event.
- Memory proposal for sign-off: resident SFX cap (e.g. ≤ 64 MB mobile), concurrent streams cap (e.g.
  ≤ 12). Reference point: Scars Above capped audio memory at 250 MB on Gen 8 and low-spec PC (Audiokinetic
  blog; verify). Census method → references/runtime-variation-voices.md.

## Sources
- https://docs.unity.com/en-us/engine/6000.3/manual/audio/reference/class-audio-clip (load types, Vorbis memory)
- https://valvesoftware.github.io/steam-audio/doc/unity/guide.html (occlusion, transmission, reflections, reverb types)
- https://docs.unity.com/en-us/engine/6000.3/manual/platform-specific/webgl/develop/audio (Web: volume only, AAC, no streaming, 1,024 samples, iOS)
- https://docs.unity.com/en-us/engine/current/manual/unity-editor/editor-settings-reference/comp-manager-group/class-audio-manager (32 real, 512 virtual voices)
- https://github.com/kraihd/UniWaveLoop (imported WAV loops from its stored loop points)
- https://docs.unity.com/en-us/engine/6000.3/manual/audio/reference/effects (built-in effect list, no convolution, no limiter; 6.3 LTS)
- https://docs.unity.com/en-us/engine/6000.6/manual/xr/audio/spatializer-reference (spatializer plugin list; 6.6 page, no 6.3 copy found 2026-12)
- https://docs.unity.com/en-us/engine/6000.3/manual/audio/mixer/inspectors (Attenuation, Send, Receive, Duck Volume, snapshots)
- https://www.gamedeveloper.com/blogs/audio-implementation-practices-to-ease-development-stress (bulk conversion pitfall, 2023)
