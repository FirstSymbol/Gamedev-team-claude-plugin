# Free texts on game audio that an agent can open
Read when: a question goes deeper than the references of this role, or a listening page or ADR needs a source to
cite. Only pages and PDFs that open as text (state 2026-12; re-check before citing). The rules taken from
them already live in the references: read those first.

## Sound effects: how real sounds are built
| Text | Take from it | Use it for |
|---|---|---|
| Farnell's models as short code: https://en.wikibooks.org/wiki/Designing_Sound_in_SuperCollider | the parts of a sound and their filter values: fire, rain, wind, creaking door, motor, steps, guns, bouncing | rung 3 of the source ladder; sounds that no generator covers |
| Euphonics: https://euphonics.org/ | how size, material and damping set pitch and ring time | choosing `material`, `size`, `damp` |
| FoleyAutomatic: https://www.cs.mcgill.ca/~kry/pubs/foleyautomatic/foleyautomatic.pdf | a hard hit is brighter, not only louder; one clean hit reads as fake; scrape = noise through a resonator that follows the speed | hits, scrapes, rolling |
| Sound synthesis for impact sounds (Crackdown 2): https://www.microsoft.com/en-us/research/wp-content/uploads/2016/10/5.pdf | many takes from one recording; equal timing sounds unnatural | prints, takes |
| Sound textures: https://mcdermottlab.mit.edu/papers/McDermott_Simoncelli_2011_sound_texture_synthesis.pdf | what separates rain, fire and applause from plain noise | ambience beds |
| Fire: https://research.cs.cornell.edu/Sound/fire/FireSound2011.pdf , cloth: https://research.cs.cornell.edu/Sound/cloth/cloth2012.pdf | which layer drives which | fire, fabric |
| Rooms: https://mcdermottlab.mit.edu/papers/Traer_McDermott_2016_reverberation.pdf | decay time per band in real rooms | reverb tails |

## Music
| Text | Take from it | Use it for |
|---|---|---|
| Open Music Theory v2: https://viva.pressbooks.pub/openmusictheory/ | phrase forms, chord schemas, voice leading, drum patterns, orchestration | writing a score |
| Rimsky-Korsakov, Principles of Orchestration: https://www.gutenberg.org/files/33900/33900-h/33900-h.htm | spacing, doubling, balance between groups (public domain) | orchestral parts |
| Eerola, Friberg, Bresin 2013: https://www.frontiersin.org/articles/10.3389/fpsyg.2013.00487 | how mode, tempo, register, loudness and articulation move the mood | brief to key and tempo |
| Martins 2012: https://www.gamedeveloper.com/audio/rethinking-the-audio-loop-in-games | why short loops tire and how to break them up | loop length |
| Phillips 2021: https://gamedeveloper.com/audio/horizontal-resequencing-and-dynamic-transitions-for-game-music-composers | segments and markers, open and hidden transitions, silence segments | adaptive music |
| Compression made easy: https://www.soundonsound.com/techniques/compression-made-easy | attack, release and ratio by instrument | mixing stems |

## Mix, loudness, accessibility
| Text | Take from it |
|---|---|
| Bridgett 2009: https://www.gamedeveloper.com/audio/the-game-audio-mixing-revolution , 2012: https://gamedeveloper.com/audio/notes-from-the-mix-i-prototype-2-i- | snapshot plans, ducking tiers, loudness per context, time for the final mix |
| How to mix and QA test your game: https://gameaudiolearning.com/knowledgebase/how-to-mix-and-qa-test-your-game | anchor and pillars, mix phases, fields of an audio bug |
| ASWG-R001: https://www.gameaudiopodcast.com/ASWG-R001.pdf ; EBU Tech 3343: https://tech.ebu.ch/publications/tech3343 | targets for games; how to meter in practice |
| Sony interview 2012: https://designingsound.org/2012/07/30/video-games-and-loudness-standards-interview-with-sonys-garry-taylor/ | why platforms set targets, how to measure a whole title |
| Game Accessibility Guidelines: https://gameaccessibilityguidelines.com/ | hearing guidelines, mute test, subtitles |

## Engine, middleware, practice
| Text | Take from it |
|---|---|
| Unity manual, audio: https://docs.unity.com/en-us/engine/6000.3/manual/audio/mixer/overview | names and values of mixer, import, random container |
| FMOD Studio manual, mixing: https://d1s9dnlmdewoh1.cloudfront.net/2.03/studio/mixing.html | group bus, VCA, return bus; overriding and blending snapshots |
| 37 tips for game audio: https://asoundeffect.com/game-audio-tips | too loud is noticed more than missing; asset lists miss 100-400 % |
| Audio implementation practices: https://www.gamedeveloper.com/blogs/audio-implementation-practices-to-ease-development-stress | import presets per category, file names that explain themselves |

## For a human colleague (video, course or sign-in: an agent cannot use these)
- Wwise-101: https://www.audiokinetic.com/en/courses/wwise101/ ; FMOD Skill Tree: https://skilltree.fmod.com/ ;
  Unity "Get started with audio": https://learn.unity.com/tutorial/670fae68edbc2a25a8e72fe5
- Overwatch, "Play by Sound" (GDC 2016): https://gdcvault.com/play/1023010/Overwatch-The-Elusive-Goal-Play

## Rules for using them
- Take facts and numbers, write your own code and words. No licence is stated for Farnell's patches; the Designing
  Sound site is CC BY-NC-SA; research PDFs keep their copyright: never copy code, tables or text into a product.
- A page that needs JavaScript, a login or a video is not a source for an agent: say "not read".

## Sources
- https://en.wikibooks.org/wiki/Designing_Sound_in_SuperCollider (physical models)
- https://viva.pressbooks.pub/openmusictheory/ (music theory)
- https://www.gamedeveloper.com/audio/the-game-audio-mixing-revolution (mixing)
- https://tech.ebu.ch/publications/tech3343 (metering)
