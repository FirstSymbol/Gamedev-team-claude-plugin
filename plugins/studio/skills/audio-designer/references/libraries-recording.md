# Sound libraries, licences and recording basics
Read when: choosing a source for a sound, checking a licence before download/purchase, filling the
source register, or planning a recording/foley session. Raw-file handling rules (scalars only, no
uploads, no ML) → references/audio-build-tool.md; licence doubts → compliance-advisor (never guess).

## Where sounds come from
| Source | Model | Licence notes (re-read the text at download/purchase) |
|---|---|---|
| Sonniss GDC Game Audio Bundle | free yearly bundle | v2.0 effective 2026-08-27: commercial use, no attribution, unlimited projects; no resale or redistribution as sound effects (also not in asset packs/SDKs); no AI training; files are governed by the version live on their download day |
| Freesound | community uploads | per sound: CC0, CC BY 4.0, CC BY-NC 4.0, legacy Sampling+; NC and Sampling+ are unfit for commercial games; CC BY needs a credit line |
| Commercial libraries (e.g. BOOM Library, Pro Sound Effects, A Sound Effect marketplace vendors) | one-time purchase, royalty-free EULA | seats per user/team, no redistribution as raw SFX; terms differ per vendor: read each EULA before purchase and log it in the source register |
| Subscriptions (e.g. Soundly, Splice) | monthly | per service, read whether use survives cancellation and whether games are covered; log the answer |
| Own recordings / commissioned | work-for-hire or licence | written agreement: ownership, exclusivity, credits |
| Music (stock or commissioned) | sync licence / buyout | streaming and Content ID claims, territory, term → compliance-advisor |

## Licence red flags (stop and escalate)
- NC (non-commercial), ND (no derivatives), "personal use only", "editorial only".
- No licence text, mirrored/re-uploaded packs, "free" packs of commercial sounds (provenance unverified).
- Attribution required but no credits plan; per-seat licence for a team larger than the seat count.
- AI/ML training bans: respect for any analysis tool; generative tools never see licensed material.
- Asset-store resale: game use is fine, selling the sounds inside a template/kit usually is not.

## Source register row (append to the register; one row per pack or file)
`ID | file/pack | vendor | licence name + version | URL | download/purchase date | seats |
attribution text | restrictions | hash | used by (event IDs)`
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
- https://partner.steamgames.com/doc/gettingstarted/contentsurvey (AI-generated sound disclosure)
