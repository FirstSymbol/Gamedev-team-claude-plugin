# Free learning sources for game audio design
Read when: onboarding to an audio area (middleware, mixing, loudness, adaptive music, procedural),
picking a reference to cite in a review pack, or refreshing this playbook. All checked 2026-11-14; re-check
free status before citing. Prefer text, slides and write-ups over video; watch video only for the "Take".
Distilled rules already live in the topical references; this file says where they came from.

## Study path (shortest route to useful work)
1. Unity "Get started with audio" + Unity manual audio pages → Unity terms (source 8, 9).
2. FMOD Quick Start + FMOD Mixing chapter, or Wwise-101 → middleware concepts (1, 5, 6).
3. Bridgett mixing articles + Game Audio Learning mix/QA → mix process (15, 18).
4. EBU R 128 + Tech 3343 + Sony interview + GDC 2013 loudness talk → loudness (11, 20-22).
5. Overwatch "Play by Sound" → multiplayer legibility (10); Phillips series → adaptive music (16).
6. Farnell practicals → procedural models and placeholders (24).

## Middleware and engine courses
1. **Wwise-101 Fundamentals** (Audiokinetic) - https://www.audiokinetic.com/en/courses/wwise101/
   Video course, 7 lessons + 7 quizzes + exam (pass ≥ 90 %, 2 attempts, half the questions from the
   quizzes; Wwise 2021.1); lessons free, the certification exam is paid. B-I.
   Take: Wwise object model, containers, Switch/State/RTPC, buses, SoundBanks, profiler.
2. **Wwise-201 Interactive Music** (Audiokinetic + CRAS) - https://www.cras.edu/wwise-201-certification-video-games/
   300+ page step-by-step guide with the sample game "Cube" and its music; material free, exam has a fee. I.
   Take: Music Switch/Playlist containers, transition rules, time signatures; prerequisite Wwise-101.
3. **Wwise-251 Performance / Wwise-301 Unity Integration** - https://audiokinetic.com/courses/wwise251 ,
   https://www.audiokinetic.com/courses/wwise301/ - 251: 7 lessons (Wwise 2023.1); 301 uses the Wwise
   Adventure Game sample; 301 exam pass ≥ 90 %. A. Take: voice/memory/CPU optimisation; Unity components
   (AkAmbient, banks). (verify: lesson/exam fees for 251/301 not published in reachable pages)
4. **Wwise Tour / Learn videos** - https://www.audiokinetic.com/learn/videos/eA0a_KYyJd8 - free video lessons per
   course (e.g. "Wwise 251-09 Audio Formats"). Take: watch only lessons matching an open task; prefer the
   course text where it exists.
5. **FMOD Studio Quick Start Tutorial** - https://www.fmod.com/docs/2.03/studio/quick-start-tutorial.html
   (JS page; readable mirror d1s9dnlmdewoh1.cloudfront.net/2.03/...). Free docs, < 30 min. B.
   Take: event → multi instrument → parameter → automation → bank build; assets from the download page.
6. **FMOD Studio manual, Mixing chapter** - https://d1s9dnlmdewoh1.cloudfront.net/2.03/studio/mixing.html
   Free docs. I. Take: group bus vs VCA vs return bus; overriding vs blending snapshots; snapshot priority.
7. **FMOD Skill Tree** - https://skilltree.fmod.com/ - free courses, tutorials and sample games (FMOD sign-in). B-A.
   Take: hands-on practice projects; the public page lists no course titles (sign-in shown; 2026-11-15).
8. **Unity Learn "Get started with audio"** - https://learn.unity.com/tutorial/670fae68edbc2a25a8e72fe5
   Tutorial, 25 min, Unity 6.3 (also 6.0/2022.3/2021.3). Free; Unity ID only for progress tracking
   (Learn Premium made free in 2020). B.
   Take: Listener/Source basics, one listener per scene, diegetic vs non-diegetic, ambient vs event, captions.
9. **Unity Manual: Audio** - https://docs.unity.com/en-us/engine/6000.3/manual/audio/mixer/overview - free docs. I.
   Take: authoritative names and values (mixer, Audio Random Container, import); older Learn audio tutorials
   are removed or 2018-era.

## Talks (free on GDC Vault or GDC YouTube)
10. **Overwatch - The Elusive Goal: Play by Sound** (Lawlor, Neumann, GDC 2016) -
    https://gdcvault.com/play/1023010/Overwatch-The-Elusive-Goal-Play - free tag. I-A.
    Take: pillars (clean mix, pinpoint, gameplay info, descriptive VO); importance by threat to the listener;
    path distance; unique footsteps per hero. Text write-up: PCGamesN (Sources).
11. **Game Loudness, Industry Standards** (Boyd, Durity, Taylor, Yeend, GDC 2013) -
    https://gdcvault.com/play/1018921/Game-Loudness-Industry - free tag. I.
    Take: loudness wars shorten play sessions; how platform holders set and enforce targets.
12. **The 'TUNIC' Audio Talk** (Regamey, GDC 2023) - https://gdcvault.com/play/1029369/The-TUNIC-Audio - free. I.
    Take: set creative direction early; let game design drive audio choices; small-team implementation fixes.
13. **The Sound of 'Hyper Light Drifter'** (Thakkar, GDC Europe 2016) -
    https://gdcvault.com/play/1023778/The-Sound-of-Hyper-Light - free tag. B-I.
    Take: identity through many revisions and unusual sources (wire recorders, stethoscopes).
14. **Designing the audio for Inside** (Andersen, GDC 2016) - write-up
    https://www.gamedeveloper.com/audio/video-designing-the-audio-for-i-inside-i-a-game-that-listens
    (full talk free on GDC YouTube). A. Take: game logic listening to audio; death/respawn inside the music form.

## Articles and blogs (free to read)
15. **Rob Bridgett: "The Game Audio Mixing Revolution" (2009), "Notes from the Mix: Prototype 2" (2012)** -
    https://www.gamedeveloper.com/audio/the-game-audio-mixing-revolution ,
    https://gamedeveloper.com/audio/notes-from-the-mix-i-prototype-2-i- . I-A.
    Take: snapshot architectures, ducking tiers, per-context loudness, loudest/quietest bracket, mix time.
16. **Winifred Phillips: "Horizontal resequencing and dynamic transitions"** (Game Developer, 2021, part 2 of
    6) - https://gamedeveloper.com/audio/horizontal-resequencing-and-dynamic-transitions-for-game-music-composers . I.
    Take: segments + markers, overt vs hidden transitions, randomised order, silence segments.
17. **A Sound Effect: "37 tips for great game audio success"** (2018) - https://asoundeffect.com/game-audio-tips . B-I.
    Take: mix as you go; too loud is noticed more than missing; "beautiful corner"; asset lists miss 100-400 %.
18. **Game Audio Learning Portal: "How To Mix & QA Test Your Game"** (Greg Lester) -
    https://gameaudiolearning.com/knowledgebase/how-to-mix-and-qa-test-your-game . B.
    Take: anchor + pillars, 4-phase mix plan, bug-list fields; the portal also has a learning roadmap.
19. **Elliot Callighan: "Audio implementation practices to ease development stress"** (Game Developer, 2023) -
    https://www.gamedeveloper.com/blogs/audio-implementation-practices-to-ease-development-stress . I.
    Take: conversion presets per category with audio sign-off; descriptive file names; HDR only where it pays.
20. **Designing Sound archive** - https://designingsound.org/ - archived since 2019; CC BY-NC-SA 3.0 (cite,
    never copy text into products). B-A. Take: monthly topics, game audio interviews, e.g. the 2012 Sony
    loudness interview (Sources).

## Standards and guidelines
21. **EBU R 128 v5.0** (2023) - https://tech.ebu.ch/publications/r128 - free PDF. I.
    Take: measurement method and windows (references/audio-build-tool.md); broadcast target is not a game target.
22. **EBU Tech 3343 v4.0** (2023) - https://tech.ebu.ch/publications/tech3343 - practical R 128 guide; §9 covers
    genre and platform issues. I. Take: how to meter, normalise and check programmes in practice.
23. **Game Accessibility Guidelines** - https://gameaccessibilityguidelines.com/ - free. B.
    Take: hearing guidelines, mute test, subtitles; pair with Xbox XAG 104/105 (mix-loudness-accessibility.md).
26. **IASIG Game Audio Curriculum Guideline** (IASIG Education WG, March 2011) - https://igda.org/?p=7481
    (PDF link on the page, re-posted 2023) - free. I. Take: four-year curriculum topics (sound design,
    dialogue, mixing, composition, game music analysis) to spot gaps in a study plan.

## Libraries and procedural audio
24. **Andy Farnell, Designing Sound practicals** -
    https://mitp-content-server.mit.edu/books/content/sectbyfn/books_pres_0/8375/designing_sound.zip/practical01.html
    35 Pure Data practicals viewable free (book is paid; no licence on the pages: study, do not ship patches). A.
    Take: physical models for fire, rain, wind, motors, fans, footsteps, guns, explosions → placeholders and
    runtime-synthesis ADR inputs.
25. **Sonniss GDC Game Audio Bundles** - https://sonniss.com/gameaudiogdc - free; bundles 2015-2024 listed
    (2024: 23.5 GB), GDC 2026 on gdc.sonniss.com. Take: licensed source material; rules in libraries-recording.md.

## Video channels (use for listening, not as citations)
- GDC YouTube - https://www.youtube.com/channel/UC0JB7TSe49lg56u6qH8y_MQ - free versions of many Vault talks.
- Marshall McGee (Waveform) - https://www.youtube.com/@MarshallMcGee - breakdowns of shipped game sounds
  (layers, chains); take: layering structure, not plugin choices.
- Akash Thakkar - short game SFX tutorials (A Sound Effect, 2018); channel URL not found 2026-11-15 and he
  reports moving from YouTube to the podcast "Sound Business" - https://akashthakkar.podbean.com/ (career talk).
- Riot Games Art Education ep. 8 - https://www.riotgames.com/en/artedu/sound-design - terminology, toolbox. B.

## Checked and rejected (2026-11-14)
- thegameaudiotutorial.com - domain now serves unrelated content; the book itself is paid.
- gamessound.com (Karen Collins' papers) - domain parked; Collins' "Game Sound" (MIT Press 2008) is paid.
- learn.unity.com "Audio Setup" / "Audio Mixing" tutorials - removed (404 / "no longer available").

## Sources
- https://gdcvault.com/play/1023010/Overwatch-The-Elusive-Goal-Play (free tag checked)
- https://pcgamesn.com/overwatch/overwatch-devs-on-creating-a-game-you-can-play-by-sound-and-announcing-dolby-atmos-support
- https://designingsound.org/2012/07/30/video-games-and-loudness-standards-interview-with-sonys-garry-taylor/
- https://www.cras.edu/wwise-201-certification-video-games/ (Wwise-201 material free, exam fee)
- https://sonniss.com/gameaudiogdc (bundle list and licence summary)
- https://en.wikipedia.org/wiki/EBU_R_128 (R 128 figures summary; primary: tech.ebu.ch)
- https://www.gamedeveloper.com/audio/watch-your-favorite-gdc-talks-now-on-the-new-gdc-youtube-channel (GDC channel URL)
- https://kilohearts.com/blog/marshall_mcgee_on_game_audio_and_sound_design (channel URL, 2025)
- https://audiokinetic.com/courses/wwise101 + https://www.audiokinetic.com/qa/13838 (101 structure; exam paid; via search 2026-11-15)
- https://gamedeveloper.com/business/unity-s-learn-premium-suite-of-game-dev-courses-is-now-available-for-free (Unity Learn free, 2020)
- https://igda.org/?p=7481 (IASIG curriculum guideline PDF)
