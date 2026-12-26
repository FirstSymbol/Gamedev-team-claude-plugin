# Sound libraries, licences and recording basics
Read when: choosing a source for a sound, checking a licence before download/purchase, filling the
source register, or planning a recording/foley session. Which source a sound should use → source ladder in
references/sound-design.md; raw-file handling (scalars only, no uploads, no ML) → references/audio-build-tool.md;
licence doubts → compliance-advisor (never guess).

## Provenance classes (one word per source, the scripts use the same words)
| Class | Covers | What follows for a render that contains it |
|---|---|---|
| `synth` | our own synthesis | free use |
| `own` | recorded by or for the project, rights in writing | free use |
| `cc0` | CC0 1.0 or public domain, read on the page of that one file | free use; prints and pictures allowed; no credit needed, but still a register row |
| `licensed` | every other licence: library EULA, Sonniss, CC BY, MIT banks | the render counts as licensed: scalars only, credits and notices kept, never sold as sounds |
| `ai`, `unknown` | output of a generative model; no licence text | `PLACEHOLDER - NOT FOR RELEASE` (G-320) |
- An `ai` take gets a log row: model and commit, or service, plan and terms date; prompt, seed; sha256 of the
  untouched file; who listened. ElevenLabs output never goes into a real-money game (its use policy).
- The strictest layer decides for the whole render: ai and unknown > licensed > cc0, own, synth. Write the class into
  every recorded layer of a recipe; `sfx_make.py` refuses pictures and marks placeholders by it.
- CC0 says what the uploader allowed, not that the uploader owned it: skip titles that name films, games, radio,
  brands or people, and clips with a recognisable voice.

## Where sounds come from
| Source | Class | Licence notes (re-read the text at download/purchase) | Fetched by |
|---|---|---|---|
| FSD50K, only clips whose own licence is CC0 (19,873 of 51,197) | cc0 | the licence of the clip counts; the collection itself is CC BY 4.0 | `sound_fetch.py clips` |
| VSCO 2 CE, VCSL (orchestra, percussion, keys) | cc0 | no credit needed | `sound_fetch.py bank` |
| MuseScore_General (General MIDI bank) | licensed (MIT) | its notice goes into the third-party notices of the game | human |
| Sonniss GDC Game Audio Bundle | licensed | v2.0 effective 2026-08-27: commercial use, no attribution, unlimited projects; not to be passed on as sound effects, also not modified ("Re-designed and manipulated sounds remain licensed material"); not "for purposes of developing, training, or enhancing artificial intelligence technologies"; files are governed by the version live on their download day | human, single files |
| Freesound | per sound: CC0 = cc0, CC BY 4.0 = licensed with a credit line | CC BY-NC and legacy Sampling+ are unfit for commercial games; account needed, no scraping | human |
| Kenney, OpenGameArt (CC0 items), BigSoundBank | cc0 or per item | free for games, but the sites ban automated agents | human, never a script |
| Commercial libraries (e.g. BOOM Library, Pro Sound Effects, A Sound Effect marketplace vendors) | licensed | seats per user/team, no redistribution as raw SFX; terms differ per vendor: read each EULA before purchase and log it in the source register | human |
| Subscriptions (e.g. Soundly, Splice) | licensed | per service, read whether use survives cancellation and whether games are covered; log the answer | human |
| Impulse responses: Voxengo IM Reverbs; OpenAIR | licensed | Voxengo: any use, not sold on; OpenAIR: per item, often CC BY 4.0 with a credit line. A synthetic tail needs no licence | human |
| Own recordings / commissioned | own | written agreement: ownership, exclusivity, credits | - |
| Music (stock or commissioned) | licensed | streaming and Content ID claims, territory, term → compliance-advisor | human |
- Not in a commercial game: BBC Sound Effects archive (personal or educational use, or a paid licence), Mixkit
  music (its licence excludes video games), EchoThief impulse responses (commercial licence on request only).
- Never use: Sonatina Symphonic Orchestra and Virtual Playing Orchestra (contain Sampling+ material), GeneralUser GS
  (its author is not sure where all samples come from).
- CC BY 4.0 forbids technical protection that restricts the licensed rights: for iOS and console builds take CC0
  or MIT sources. Real-money games: look for a gambling or "immoral use" clause (Pixabay has one).

## Licence red flags (stop and escalate)
- NC (non-commercial), ND (no derivatives), SA (share alike), Sampling+, "personal use only", "editorial only".
- No licence text, mirrored/re-uploaded packs, "free" packs of commercial sounds (provenance unverified).
- Attribution required but no credits plan; per-seat licence for a team larger than the seat count.
- AI/ML training bans: respect for any analysis tool; generative tools never see licensed material.
- Asset-store resale: game use is fine, selling the sounds inside a template/kit usually is not.

## Source register row (append to the register; one row per pack or file)
`ID | file/pack | vendor or author | title | licence name + version | class | URL + id | download/purchase date |
seats | attribution text | restrictions | sha256 | used by (event IDs)`
- `sound_fetch.py` writes these facts into SOURCES.csv beside the clips: copy the rows of the used files.
- Credits: collect attribution texts into the credits list at content lock.

## Recording basics
- Format: 48 kHz minimum; 96 kHz for material that will be pitched down; 24-bit or 32-bit float.
- 32-bit float: headroom above 0 dBFS in the recorder, but the mic and preamp can still clip; files
  ~1/3 larger, ~10-20 % more power; converter switching can add ultrasonic noise bursts.
- Mics: dynamic for loud sources and room rejection; condenser for detail; cardioid for isolated
  effects; omni for ambience and room tone; stereo for moving sources and beds; mono for single impacts.
- Get close and record dry (reverb, EQ, pitch are added later, not removed); quietest space possible;
  windshield outdoors; switch off fans/fridges indoors.
- Gain: loudest moment below clipping, aim lower for unpredictable sources; use a dual-record safety
  track when available.
- Per take: slate it aloud, leave silence before and after, let tails ring out; many takes; close and
  room perspectives; record room tone at each location.
- Foley: footsteps per surface (pits or real floors) × gaits, cloth per costume, prop handling at the
  game's tempos.
- Naming: Universal Category System (UCS, public domain, v8.2.1 2024) categories for library files;
  game files keep the project naming (`SFX_`, `MUS_`, `VO_`).
- Safety and privacy: permissions on location; firearms only at licensed ranges with their staff;
  no identifiable bystander speech in ambience (privacy → compliance-advisor).

## Sources
- https://sonniss.com/gdc-bundle-license/ (Sonniss licence v2.0, 2026)
- https://freesound.org/help/faq/ (Freesound licences, attribution format)
- https://violetrecording.com/how-to-record-sound-effects/ (mics, distance, dry, slate, room tone)
- https://earth.fm/recording-advice/32-bit-float-in-field-recording/ (32-bit float trade-offs)
- https://universalcategorysystem.com/ (UCS 8.2.1)
- https://zenodo.org/records/4060432 (FSD50K, licence per clip)
- https://github.com/sgossner/VSCO-2-CE and https://github.com/sgossner/VCSL (CC0 instruments)
- https://ftp.osuosl.org/pub/musescore/soundfont/MuseScore_General/ (MIT licence file)
- https://partner.steamgames.com/doc/gettingstarted/contentsurvey (AI-generated sound disclosure)
