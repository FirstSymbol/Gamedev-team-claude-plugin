# Free learning sources (game design)

Checked 2026-11 (URL reachable; free status as shown on the page). Licence "not stated" = free
to read, all rights reserved: cite and paraphrase, never copy blocks. Level: B beginner,
I intermediate, A advanced. Distilled notes live in the files named in "Used in".

## Courses and long-form
| # | Source | Type / licence | Lvl | What to take | Used in |
|---|---|---|---|---|---|
| 1 | Schreiber, "Game Design Concepts" (2009, 20 levels) gamedesignconcepts.wordpress.com | blog course; Creative Commons, credit author (variant not named, verify) | B | Iteration loop and paper prototyping (L2), formal elements as an analysis checklist (L3), playtest ladder solo → designers → non-designers → blind (L12-15). | design-process.md |
| 2 | Schreiber, "Game Balance Concepts" (2010, 10 levels) gamebalanceconcepts.wordpress.com | blog course; licence not stated | I | Cost curves (L3), randomness perception and PRNG pitfalls (L5), progression and pacing (L7), metrics pitfalls (L8), intransitive mechanics (L9). | balancing.md, systems-and-progression.md |
| 3 | MIT OCW CMS.608 Game Design (Tan, Eberhardt, 2014) ocw.mit.edu/courses/cms-608-game-design-spring-2014/ | course: readings, audio lectures, assignments; CC BY-NC-SA 4.0 | B | Non-digital design drills: build, test and revise small rule systems; rule-interaction analysis of existing genres. | design-process.md |
| 4 | Dormans, "Engineering Emergence" (PhD, UvA, 2012) eprints.illc.uva.nl/id/eprint/2118/ | thesis PDF; licence not stated | A | Internal-economy diagrams, feedback-loop taxonomy, Mission/Space split for progression. | systems-and-progression.md |
| 5 | Machinations docs machinations.io/docs/ | tool docs; free to read, tool has paid credits (verify plan) | I | Node vocabulary (source, pool, drain, converter, trader, gate, register), resource vs state connections, Monte Carlo runs. | systems-and-progression.md |

## Papers and essays
| # | Source | Type / licence | Lvl | What to take | Used in |
|---|---|---|---|---|---|
| 6 | Hunicke, LeBlanc, Zubek, "MDA" (2004) users.cs.northwestern.edu/~hunicke/MDA.pdf | paper PDF; not stated | B | Design from target aesthetics back to mechanics; eight-aesthetics vocabulary. | frameworks.md |
| 7 | Cook, "The Chemistry of Game Design" (2007) lostgarden.com/2007/07/19/the-chemistry-of-game-design/ | essay; not stated | I | Skill atom = action → simulation → feedback → model update; skill chains; burnout diagnosis. | design-process.md |
| 8 | Cook, "Loops and Arcs" (2012) lostgarden.com/2012/04/30/loops-and-arcs/ | essay; not stated | I | Ask "what repeats and what does not"; loops build mastery, arcs are consumed once and need content. | design-process.md |
| 9 | Koster, "A Grammar of Gameplay" (GDC 2005) raphkoster.com/gaming/atof/grammarofgameplay.pdf | slides PDF (large); not stated | A | Game atoms nest; every goal repeats the input → model → feedback loop; diagram mechanics to compare them. | design-process.md |
| 10 | Church, "Formal Abstract Design Tools" (1999) gamedeveloper.com/design/formal-abstract-design-tools | article; not stated | I | Intention, perceivable consequence, story as review vocabulary; tools conflict (scripting vs intention). | design-process.md |
| 11 | Sirlin, "Balancing Multiplayer Games" parts 1-4 (2014) sirlin.net/articles/balancing-multiplayer-games-part-1-definitions | essay series; not stated | I-A | Viable options vs fairness, yomi layer 3, tier lists, raise the bottom to the top tier, overbuff new options. | balancing.md |
| 12 | England, "The Door Problem" (2014) lizengland.com/blog/the-door-problem/ | essay; not stated | B | A trivial feature touches every discipline: list them before calling a spec done. | design-process.md |
| 13 | Gabler, Gray, Kucic, Shodhan, "How to Prototype a Game in Under 7 Days" (2005) gamedeveloper.com/game-platforms/how-to-prototype-a-game-in-under-7-days | article; not stated | B | Timebox ≤ 1 week, build the toy first, fake it, cut losses fast, theme cannot save a weak core. | design-process.md |
| 14 | Telfer, "Crafting a Strong Core Loop" mobilefreetoplay.com/bible/crafting-strong-core-loop/ | essay; not stated | I | Test the core loop alone, before meta, with placeholder art. | frameworks.md |
| 15 | Hunicke & Chapman, "AI for DDA" (Hamlet) users.cs.northwestern.edu/~hunicke/pubs/Hamlet.pdf | paper PDF; not stated | A | Supply-side DDA, bounded and logged. | systems-and-progression.md |

## Talks (free on GDC Vault / YouTube)
| # | Source | Type / licence | Lvl | What to take | Used in |
|---|---|---|---|---|---|
| 16 | Meier, "Interesting Decisions" (GDC 2012) gdcvault.com/play/1015756/Interesting | video; free content | B | Decision quality, information the player needs, pacing of decisions. | frameworks.md |
| 17 | Griesemer, "Design in Detail: sniper rifle 0.5 → 0.7 s" (GDC 2010) gdcvault.com/play/1012211 | video; free content | I | One parameter changes a whole sandbox: state intent, test, measure, explain to community. | balancing.md |
| 18 | Rosewater, "Twenty Years, Twenty Lessons" (GDC 2016) gdcvault.com/play/1022941/Twenty-Years-Twenty + written series on magic.wizards.com (2016-05-30 onward) | video + articles; free | B-I | Don't fight human nature, "interesting" is not "fun", piggyback on known concepts, serve one target emotion. | design-process.md |
| 19 | Jonasson & Purho, "Juice It or Lose It" (GDC Europe 2012) gdcvault.com/play/1016487/Juice-It-or-Lose | video; free content (verify) | B | Feedback layering: tweens, particles, sound, camera on a fixed core. | frameworks.md |
| 20 | Game Maker's Toolkit (Mark Brown) youtube.com/@GMTK + gmtk.substack.com | video essays + text write-ups; free | B | Prefer the Substack text; watch for feel, difficulty, tutorials, Valve playtesting ("Valve's Secret Weapon", 2023). Treat as analysis, not primary data. | design-process.md |

## How to use
- New designer path: 1 (L1-L5) → 13 → 7 → 6 → 2 (L1-L3) → 11 part 1 → 12.
- Before a balance pass: 2 (L3, L5, L8) + 11 parts 2-3. Before a systems doc: 4 or 5 + 2 (L7).
- Cite in specs by source + year; never paste text. Paid books (Schell, Swink, Fullerton,
  Schreiber & Romero) stay in frameworks.md / balancing.md Sources as background.

## Sources
- https://gamedesignconcepts.wordpress.com/2009/09/03/level-20-course-summary-and-next-steps/
- https://gamebalanceconcepts.wordpress.com/2010/07/07/level-1-intro-to-game-balance/
- https://ocw.mit.edu/courses/cms-608-game-design-spring-2014/
- https://lostgarden.com/2007/07/19/the-chemistry-of-game-design/
- https://www.sirlin.net/articles/balancing-multiplayer-games-part-1-definitions
- https://www.gamedeveloper.com/design/formal-abstract-design-tools
- https://lizengland.com/blog/the-door-problem/
- https://gdcvault.com/play/1012211
- https://eprints.illc.uva.nl/id/eprint/2118/
- https://machinations.io/docs/
