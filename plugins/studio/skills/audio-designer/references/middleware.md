# Middleware: Unity Audio vs FMOD Studio vs Wwise (spec side)
Read when: a middleware ADR is open, or when writing event tables, bank plans or parameter lists for a
project on FMOD or Wwise. The choice → tech-lead-architect ADR (this file gives the inputs);
integration, bank-loading code and the middleware project file → unity-developer. Check what is
installed first (`Packages/manifest.json`, `Assets/Plugins/FMOD`, `Assets/Wwise`), never recall it.

## Fit per project type (ADR input)
| Option | Pros | Cons | Fit |
|---|---|---|---|
| Unity Audio (AudioMixer, snapshots, Audio Random Container 2023.2+) | built-in, no licence, simple | limited adaptive music authoring, fewer profiling tools | casual mobile, slots, small teams |
| FMOD Studio | timeline + parameters, designer-friendly, Unity package, Live Update | licence tiers (below) | most mid-size games, adaptive music |
| Wwise | deepest feature set (RTPC, states, interactive music, spatial audio), profiler | steeper learning; licence per platform | large/console projects, complex audio |
- Decide early; switching late is expensive (event names stay identical so specs survive a switch).

## Concept mapping (write specs in the project's terms)
| Spec concept | Unity Audio (built-in) | FMOD Studio | Wwise (verify: Wwise docs block fetch; names from Audiokinetic Q&A/courses) |
|---|---|---|---|
| Sound event | AudioSource + clip or Audio Random Container | Event: instanceable unit with tracks, instruments, parameters | Event with actions (Play, Stop, Set State...) |
| Variation pool | Audio Random Container (sequential / shuffle / random) | Multi instrument (playlist); Scatterer (spatial + temporal randomisation) | Random / Sequence Container |
| Surface / material choice | code picks a clip set | labelled parameter driving instruments | Switch Group + Switch Container |
| Continuous control | code sets AudioSource or exposed mixer parameter | local parameter (per instance) or global parameter (shared) | RTPC (Game Parameter) |
| Mix state | AudioMixerSnapshot.TransitionTo; `AudioMixer.TransitionToSnapshots` blends by weights | Snapshot: overriding (replaces scoped values; broad states) or blending (adds to volumes; small dips); later in the browser = higher priority; same group = averaged | States on buses, mixing-level RTPCs |
| Bus / group | AudioMixer group, Send/Receive | group bus (in the signal path; each event → one bus), return bus (sends only; effect dry -∞, wet 0 dB), VCA (beside the path; player sliders) | Audio Bus, Auxiliary Bus |
| Ducking | Send → Duck Volume (side-chain) | sidechain modulator / compressor | bus auto-ducking or meter → RTPC |
| Instance limit | code-side cap per event | Max instances + stealing: oldest, quietest, virtualize, furthest, none | playback limit per object or bus |
| Priority | AudioSource.priority 0 (highest) to 256, default 128 | event priority; Highest is never stolen or culled | priority 0-100 with distance offset |
| Loading unit | clip load type, Addressables groups | banks; a master bank must be loaded before any event plays | SoundBanks (or auto-defined banks) |
| Adaptive music | stems + `PlayScheduled` (code) | timeline, markers, transition regions, quantisation | Music Switch / Playlist Containers + transition rules |
| Live tuning | mixer edits in Play mode | Live Update (changes lost unless banks rebuilt) + Profiler | remote connection + Profiler |

## Licensing (per title; re-check before every ADR)
| Option | Terms (as read 2026-11) |
|---|---|
| Unity Audio | included with the Unity licence |
| FMOD | Indie: free when company revenue < USD 200k; Basic USD 6,000/title (budget < USD 1.8M); Premium USD 18,000/title (above) (fmod.com/studio, per title, no subscription). (verify: Indie dev-budget cap USD 600k and USD 2,000 Indie fee appear only in third-party listings; fmod.com/licensing is JS-only) |
| Wwise | Indie Core: production budget ≤ USD 250k, first platform free; licence per platform; royalty option 1 % of gross after launch, no up-front fee (as of 2026-12, search snippet of the pricing page; verify: audiokinetic.com/pricing/for-games blocks automated fetch); GaaS licence free until launch, then monthly by revenue; DLC licence Pro USD 2,000 / Premium USD 6,000. (verify: Pro budget ceiling USD 2M not found; audiokinetic.com pricing blocks fetch) |
- Both vendors expect project registration before shipping (Wwise: required for royalty and Indie);
  credit/attribution clauses (verify: EULA pages unreadable to fetch); licence questions →
  compliance-advisor; cost → producer.

## What the audio-designer delivers per option
- Unity Audio: event table, clip sets, Audio Random Container settings, mixer plan, 3D table;
  unity-developer builds the mixer asset and code.
- FMOD / Wwise: event tree (folders = categories; e.g. `SFX/Weapons/<Weapon>/Fire`), parameter list
  (name, range, default, seek speed, local/global), switch/state lists, snapshot list, bus tree with
  VCAs = player sliders, instance limits + stealing per event, bank plan.
- Author inside the middleware project only when the ADR gives audio-designer that path; otherwise
  hand tables. Event names stay identical across options so specs survive a late switch.

## Bank and loading plan (middleware or Addressables)
| Bank | Contents | Load | Unload |
|---|---|---|---|
| Master (+ strings if code uses paths) | buses, snapshots, global params | boot | never |
| Global | UI, player, common impacts, footsteps | boot | never |
| Zone / level | ambience, zone emitters, local props | loading screen | zone exit |
| Enemy family | vocals, attacks, motifs | spawn table known | family absent |
| Music per mode | stems (streaming) | mode entry | mode exit |
| VO per language | dialogue, barks | language select | language change |
- Load banks on loading screens, never mid-combat; record size per bank and platform in the budget.
- Streaming flags (music, long beds, VO) are set in the middleware too; each stream is one decoder and
  one disk read. FMOD sets encoding per platform (default in Preferences > Build) with per-asset
  overrides: Vorbis for desktop/music, XMA on Xbox (hardware decoder), FADPCM light codec for
  mobile/Switch; FADPCM/PCM change sample rate only (FMOD 2.03 "Getting Events into Your Game").

## Decision prompts for the ADR (inputs, not the decision)
- Adaptive music with beat-synced transitions or many states → middleware saves custom scheduler work.
- Who authors: an audio person in a tool, or programmers wiring clips?
- Platforms (consoles, mobile, Web) supported by the integration version; FMOD for Unity 2.03.15
  (2026-09) expects FMOD Studio 2.03.xx; check the Unity version matrix.
- Budget tier vs licence; profiler needs; CI build of banks (who builds, where outputs live).

## Sources
- https://d1s9dnlmdewoh1.cloudfront.net/2.03/studio/glossary.html (FMOD event, parameter scope, snapshot, bank, return bus, multi/scatterer instrument)
- https://d1s9dnlmdewoh1.cloudfront.net/2.02/studio/troubleshooting.html (max instances, stealing modes, Highest priority)
- https://d1s9dnlmdewoh1.cloudfront.net/2.03/studio/mixing.html (group bus vs VCA vs return, overriding/blending snapshots, priority)
- https://d1s9dnlmdewoh1.cloudfront.net/2.03/unity/integration-tutorial.html (FMOD for Unity 2.03.15, Live Update, banks)
- https://fmod.com/studio (tiers: revenue < USD 200k, Basic USD 6k < USD 1.8M, Premium USD 18k; via search snippet 2026-11-15)
- https://fmod.com/licensing (JS-only page; full terms)
- https://audiokinetic.com/pricing/for-games (Indie USD 250k, per-platform, royalty 1 %, GaaS, DLC; via search snippet 2026-11-15)
- https://www.fmod.com/docs/2.03/studio/getting-events-into-your-game.html (per-platform encoding)
- https://docs.unity.com/en-us/engine/6000.3/manual/audio/random-container/ui (Audio Random Container, 6.3 LTS)
- https://docs.unity.com/en-us/engine/6000.3/manual/audio/mixer/inspectors (Send, Receive, Duck Volume)
