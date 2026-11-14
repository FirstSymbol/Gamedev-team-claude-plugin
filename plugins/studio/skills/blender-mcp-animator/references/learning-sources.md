# Free learning sources for a Blender game rigger-animator (verified 2026-11-14)
Read when: a technique is new to you, a reference file lacks depth for the task, or the human asks
what to study. Distilled rules already live in the topical references; read the source for detail.
Free = no payment needed for the parts listed. Levels: B beginner, I intermediate, A advanced.

## Official documentation
| Source | Free / licence | Level | What to take |
|---|---|---|---|
| Blender Manual 5.3 - https://docs.blender.org/manual/en/latest/ | free, CC-BY-SA 4.0 | B-A | armatures, constraints (IK, Spline IK, Damped Track), shape keys panel, drivers, Graph Editor Clean/Decimate, physics cache and baking, Rigify |
| Blender Python API - https://docs.blender.org/api/current/ | free | I-A | `Action` (slotted, 4.4+), `bpy_extras.anim_utils`, `keyframe_points.foreach_set`, driver API |
| Unity Manual, Animation tab - https://docs.unity3d.com/Manual/class-AnimationClip.html | free docs | B-I | Anim. Compression modes and errors, Loop Time/Pose, Root Transform Bake Into Pose, Mirror, Events, Additive Reference Pose |
| Unity Manual, Humanoid retargeting + muscle definitions - https://docs.unity.com/en-us/engine/current/manual/animation-section/animation-mecanim/avatar-creationand-setup/retargeting | free docs | I | T-stance, Avatar mapping, Translate DoF bones, muscle ranges |
| Unity Manual, modeling optimized characters - https://docs.unity3d.com/Manual/ModelingOptimizedCharacters.html | free docs | B | one skinned mesh, bone cost (+15 bones on 30 = +50 % Generic solve), IK baked to FK |
| Apple ARKit BlendShapeLocation - https://developer.apple.com/documentation/arkit/arfaceanchor/blendshapelocation | free docs | I | the 52 face shape names used by capture tools |

## Free courses and book excerpts
| Source | Free / licence | Level | What to take |
|---|---|---|---|
| Blender Studio "Character Animation", chapter Blender Animation Workflow (Nacho Conesa) - https://studio.blender.org/training/character-animation/ | partial: all 13 workflow lessons + 2 feedback videos free; rest needs membership | B | animation UI, basics, constraints for animators, Graph Editor basics/tools, import/export; Hjalti's feedback videos for polish judgement |
| Unity Learn "Introduction to 3D Animation Systems" - https://learn.unity.com/course/introduction-to-3d-animation-systems | free Unity Learn course (Unity ID only for progress; Learn Premium made free 2020), 745 min, Unity 2019.4 | B-I | import settings, cutting clips, root motion, events, Generic vs Humanoid, blend trees, layers - how Unity consumes your clips |
| Jonathan Cooper, "The 12 principles of animation in video games" (Game Anim excerpt) - https://www.gamedeveloper.com/production/the-12-principles-of-animation-in-video-games | free article (2019) | B-I | anticipation vs responsiveness, follow-through without blocking input, timing, plusing for gameplay cameras |
| Rune Skovbo Johansen, "Automated Semi-Procedural Animation for Character Locomotion" (thesis, 2009) - https://runevision.com/tech/locomotion/ | free PDF download | A | cycle analysis (speed, footfall timing), foot placement on terrain |

## Talk recordings (GDC Vault "free content" tag checked)
| Talk | Level | What to take |
|---|---|---|
| David Rosen, "An Indie Approach to Procedural Animation" (GDC 2014) - https://gdcvault.com/play/1020049/Animation-Bootcamp-An-Indie-Approach | I | fluid interactive motion from very few key poses plus procedural blending |
| Simon Clavet, "Motion Matching and The Road to Next-Gen Animation" (GDC 2016) - https://www.gdcvault.com/play/1023280/Motion-Matching-and-The-Road | A | starts/stops/turns from long markup'd takes; what data a motion-matching system needs |
| Anguelov, Harris, Leblanc, "Animation-Driven Locomotion for Smoother Navigation" (GDC 2012) - https://www.gdcvault.com/play/1015614/Animation-Driven-Locomotion-for-Smoother | I-A | locomotion clip limits must shape pathing; turn/start coverage |
| Ryan Duffin, "Giving Purpose to First-Person Animation" (GDC 2013) - https://gdcvault.com/play/1017633/Animation-Bootcamp-Giving-Purpose-to | I | FP hands/weapon presence, responsiveness, avoiding motion sickness |
| Hoang, Nordlander, "Rocket Man: Creating Traversal in Anthem" (GDC 2019) - https://gdcvault.com/play/1025840/Animation-Bootcamp-Rocket-Man-Creating | I | animating to physics-driven movement, design-animation collaboration |
| "Animation Isn't the Answer" panel (GDC 2018) - https://gdcvault.com/play/1025038/Animation-Bootcamp-Animation-Isn-t | I | when tech/procedural solutions beat more clips |
| Mike Bithell, "Refining A Mechanic's Personality" (GDC 2015) - https://gdcvault.com/play/1021790/Animation-Bootcamp-Refining-A-Mechanic | B | personality from mechanics, design and code on a small budget |

## Technical articles
| Source | Free | Level | What to take |
|---|---|---|---|
| Daniel Holden, "Code vs Data Driven Displacement" (2021) - https://theorangeduck.com/page/code-vs-data-driven-displacement | free | I-A | root motion vs code movement trade-offs, adjustment, clamping, foot locking last |
| Nicholas Frechette, "Animation Compression: Unity 5" (2017) - https://nfrechette.github.io/2017/01/30/anim_compression_unity5 | free | A | what Keyframe Reduction/Optimal do, why feet slide, threshold strategy |

## Free tools (licence gate before use; the human installs add-ons)
| Tool | Licence | Take |
|---|---|---|
| UnityRig - https://github.com/nixkuroi/UnityRig | MIT, Blender 4.0+ | Rigify → Unity Humanoid naming/hierarchy |
| CGDive Game Rig Tools - https://cgdive.itch.io/game-rig-tools | pay what you want (free allowed), licence not stated | deform-rig extraction, Action Bakery; versions listed to 4.1 |

## YouTube (no transcripts; watch for these points)
| Channel | Level | What to take |
|---|---|---|
| CGDive - https://www.youtube.com/@CGDive | I | Rigify internals, game-rig export, weight painting fixes |
| AlanBeckerTutorials - https://www.youtube.com/@alanbeckertutorials | B | 12 principles series (2D but timing/spacing transfer directly) |
| Blender (official) - https://www.youtube.com/@BlenderOfficial | B-I | animation/rigging features per release; check the pinned version |

## How to use
- Check the Blender/Unity version of any source against the project's pins before applying it.
- Record a verified rule in the topical reference with source + year; never paste source text.

## Sources
- https://gdcvault.com/play/1020049/Animation-Bootcamp-An-Indie-Approach (free content tag checked 2026-11-14)
- https://studio.blender.org/training/character-animation/ (free lesson list checked)
- https://learn.unity.com/course/introduction-to-3d-animation-systems (duration, version, topics)
- https://cgdive.itch.io/game-rig-tools (pricing model)
- https://github.com/nixkuroi/UnityRig (MIT licence)
- https://gamedeveloper.com/business/unity-s-learn-premium-suite-of-game-dev-courses-is-now-available-for-free (Unity Learn free, 2020)
