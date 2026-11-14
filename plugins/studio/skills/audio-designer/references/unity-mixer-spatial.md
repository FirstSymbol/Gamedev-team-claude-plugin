# Unity mixer, 3D/occlusion, voice/radio, import settings, budgets
Read when: writing `mixer-plan.md`, the 3D/priority table, import presets or a budget check. You spec;
the mixer asset and code are built by unity-developer (check `git ls-files "*.mixer"` for an existing one).

## Mixer layout
- Groups (typical): Master → Music, Ambient, SFX-Weapons, SFX-World, Threat, Voice-Proximity,
  Voice-Radio, UI; reverb returns per zone type (corridor, room, large hall, outside). Legibility order:
  voice ≥ threat > weapons > world > ambient > music.
- Ducking (starting values): speech → Music -4, Ambient -3, SFX-World -2 dB (attack 80 ms, release
  400 ms); nearby shots → Ambient and Music -3 dB for 250 ms; weapons and threats never duck. Unity way:
  a Send from the trigger group into a Duck Volume effect on the target group (verify names in the
  installed Unity manual).
- Snapshots (proposal): Default, Combat, Downed (low-pass on world, voices clear), Stress (radio static
  via code), Device/Menu. `AudioMixerSnapshot.TransitionTo(seconds)`; settings sliders = exposed
  parameters (Master, Music, SFX, Voice, UI).
- Master limiter -1 dBTP; set short-term/momentary loudness ceilings for combat with a full squad and a
  quiet → loud contrast (e.g. ≥ 8 LU). Console reference for integrated loudness: Sony ASWG-R001
  -24 LUFS ±2 (verify current revision); PC has no standard.
- Convolution reverb: Unity's built-in mixer has no convolution effect (verify for the installed
  version) → offline IR tails baked into assets, SFX Reverb approximation per zone, or a plugin (Steam
  Audio). Choice → tech-lead-architect ADR; spec zone reverb targets (RT60, pre-delay).
- Middleware (FMOD Studio, Wwise): the same tables map to buses, snapshots/states, events and
  parameters/RTPCs; middleware choice is an ADR, the project and integration belong to unity-developer.

## 3D settings table (one row per category; unity-developer applies)
| Field | Guidance |
|---|---|
| Spatial blend | 1 for world sources (mono assets); 0 for UI, music, own-weapon close layer (or 0.8) |
| Rolloff | Logarithmic by default; Custom curve for motifs (audible range from game-designer) and state objects |
| Min/Max distance | per category in m (e.g. footsteps 1/25, weapons 2/120 with far-shot swap ~40 m) |
| Spread / Doppler | spread 0-60° for big sources; Doppler 0 for networked sources (position jitter) |
| Priority | 0 = highest: voices 0-16, threats 32-64, weapons 64, world 128, ambience 160, UI 2D 0 |
| Occlusion | raycast → low-pass 22 kHz → ~1.2 kHz and -6…-12 dB for threat/world groups |
- Conflicting rules (e.g. "motif heard through walls without occlusion" vs "motif designed to survive
  occlusion") → game-designer + art-director decide; spec both variants until then.
- Spatializer/HRTF plugins (Steam Audio) need an ADR; check `ProjectSettings/AudioManager.asset` first.
- Runtime variation: Audio Random Container (Unity 2023.2+): shuffle/avoid-repeat, pitch randomisation;
  bake small gain jitter into variants if volume randomisation is missing (verify).

## Voice and radio
- Radio DSP is code (e.g. `OnAudioFilterRead`): band ~300-3400 Hz, drive, compressor, squelch tail
  ~120 ms, stress-state static/dropouts; proximity voice 3D with a max range from game-designer.
- Audio-designer owns parameter targets, click/carrier assets and bus routing; code → unity-developer.

## Import settings (Unity manual)
- SFX Vorbis quality ~0.5; Decompress On Load for short clips (< 1 s; decompressed Vorbis ≈ 10× memory);
  Compressed In Memory for medium; Streaming for music, beds, long loops (≈ 200 KB overhead per stream);
  mono for 3D; one sample rate project-wide (e.g. 48 kHz); Preload Audio Data off for rare large clips.
  Presets per folder, validated.

## Budgets
- Take DSP ms, main-thread ms and voice counts from the NFR; Unity defaults: 32 real voices, 512 virtual
  (verify in `AudioManager.asset`). Voice chat and music stems also use real voices - if SFX + voice +
  stems exceed the real-voice count, request a raise and measure CPU first (`studio:unity-performance`).
- Per-category voice split proposal (e.g. weapons 10, world 10, threats 4, ambient 3, music 4, UI 1);
  per-event instance caps (footsteps 8, creature vocals 6).
- Memory proposal for sign-off: resident SFX cap (e.g. ≤ 64 MB), concurrent streams cap (e.g. ≤ 12).

## Sources
- https://docs.unity.com/en-us/engine/6000.3/manual/audio/mixer/overview (snapshots, ducking, sends)
- https://docs.unity.com/en-us/engine/6000.3/manual/audio/reference/class-audio-clip (load types, Vorbis memory)
- https://docs.unity.com/en-us/engine/current/manual/audio/random-container (Audio Random Container)
- https://valvesoftware.github.io/steam-audio/doc/unity/guide.html (occlusion, transmission, reflections)
- https://audiokinetic.com/en/blog/mastering-a-game-with-wwise-part1 (Sony ASWG-R001 -24 LUFS; verify current R001)
