# Learning sources: narrative, dialogue, localization (free)
Checked 2026-11. "Free" = readable/viewable without payment at check time; GDC Vault items
carry the vault's "free content" tag (the vault paywalls most talks; re-check before linking).
Level: B beginner, I intermediate, A advanced. Prefer text/slides over video when both exist.

## Tools and scripting languages
- **Writing with ink** (inkle) - writer's manual, GitHub; MIT; B→A.
  https://github.com/inkle/ink/blob/master/Documentation/WritingWithInk.md
  Take: knots/stitches/diverts, weave (gathers), variables, LIST state, tags for line IDs.
- **ink web tutorial** (inkle) - step-by-step tutorial; free page, ink/Inky MIT; B.
  https://www.inklestudios.com/ink/web-tutorial/
  Take: fastest path from zero to a playable branching prototype for paper-testing a scene.
- **ink + Inky + ink-unity-integration** (inkle) - tools; MIT (paid official guide optional); B-I.
  https://www.inklestudios.com/ink/
  Take: Inky live preview for writer playtests; Unity plugin is the shipping runtime.
- **Yarn Spinner docs** - docs; core MIT (some add-ons paid); B→A.
  https://docs.yarnspinner.dev/ (licence: https://github.com/YarnSpinnerTool/YarnSpinner)
  Take: line tags/IDs, localisation and line providers, commands, storylets/saliency (v3).
- **Yarn Spinner "Storylets and saliency: a primer"** - docs; free; I.
  https://docs.yarnspinner.dev/write-yarn-scripts/advanced-scripting/storylets-and-saliency-a-primer
  Take: node groups with `when:` conditions, saliency strategies for barks and ambient lines.
- **Twine Cookbook** - recipes; CC BY-SA 4.0 (v2.1, 2021); B.
  https://twinery.org/cookbook/
  Take: variables, conditionals, saves in Harlowe/SugarCube/Chapbook for fast structure tests.
- **Twine Reference** - editor docs; free (licence not stated); B.
  https://twinery.org/reference/en/
  Take: what Twine suits (text, branching, web) and does not (world models, heavy media).

## Structure and systemic narrative
- **Ashwell, "Standard Patterns in Choice-Based Games"** (2015) - blog essay; free; B-I.
  https://heterogenoustasks.wordpress.com/2015/01/26/standard-patterns-in-choice-based-games/
  Take: shared names for 8 shapes (time cave, gauntlet, branch-and-bottleneck, quest, open map,
  sorting hat, floating modules, loop-and-grow) to pick and communicate structure.
- **Short, "Beyond Branching"** (2016) - blog; free; I.
  https://emshort.blog/2016/04/12/beyond-branching-quality-based-and-salience-based-narrative-structures/
  Take: quality-based, salience-based and waypoint structures as alternatives to trees.
- **Short, "Storylets: You Want Them"** (2019) - blog; free; I.
  https://emshort.blog/2019/11/29/storylets-you-want-them/
  Take: storylet = content + prerequisites + effects; pitfalls (time caves, explosion, scope).
- **Kennedy, "I've stopped talking about quality-based narrative"** (Weather Factory, 2017) - blog; free; A.
  https://weatherfactory.biz/qbn-to-resource-narratives/
  Take: "resource narrative" - scarce, reproducible, fungible resources drive story events.
- **Short, "Interactive Narrative GDC Talks (Part 1)"** (2015) - talk write-ups; free; I.
  https://emshort.blog/2015/04/02/interactive-narrative-gdc-talks-part-1/
  Take: text summaries of inkle/Choice of Games talks (text length, choice design, ambiguity).

## Talks (GDC Vault, "free content" tag; video)
- **Smith & Worch, "What Happened Here? Environmental Storytelling"** (GDC 2010) - video; I.
  https://gdcvault.com/play/1012647/What-Happened-Here-Environmental
  Take: staged vs systemic environmental story; player inference builds investment.
- **Ruskin, "AI-driven Dynamic Dialog through Fuzzy Pattern Matching"** (Valve, GDC 2012) - slides PDF; free; I-A.
  https://cdn.fastly.steamstatic.com/apps/valve/2012/GDC2012_Ruskin_Elan_DynamicDialog.pdf
  Take: barks as rules (concept + criteria); most-specific match wins; writers own the rules.
- **Patel, "Breaking Design Bottlenecks with Dialogue"** (Obsidian, GDC 2021) - video; I.
  https://www.gdcvault.com/play/1027410/Breaking-Design-Bottlenecks-with-Dialogue
  Take: dialogue stubs - what a stub must contain, too-vague vs too-detailed stubs.
- **Ray & Hepler, "Engineering Better Dialogue"** (GDC 2014) - video; I.
  https://gdcvault.com/play/1020527/Engineering-Better
  Take: shared criteria and templates for critiquing interactive dialogue in a team.
- **Humfrey, "Ink: The Narrative Scripting Language"** (inkle, GDC 2016) - video; I.
  https://gdcvault.com/play/1023221/Ink-The-Narrative-Scripting-Language
  Take: how a writer-first markup scales to near-procedural scenes.
- **Rouse, "Dynamic Stories for Dynamic Games"** (GDC 2016) - video; I-A.
  https://gdcvault.com/play/1023753/Dynamic-Stories-for-Dynamic-Games
  Take: six techniques for stories that adapt to player action, and how to combine them.

## Craft articles
- **Slabinski, "8 key principles of writing effective game dialogue"** (Game Developer, 2013) - article; free; B.
  https://www.gamedeveloper.com/game-platforms/8-key-principles-of-writing-effective-game-dialogue
  Take: concision, character first, optional lore, varied barks, curiosity hooks.
- **Hamilton, "How to do subtitles well"** (Game Developer, 2015) - article; free; B-I.
  https://www.gamedeveloper.com/audio/how-to-do-subtitles-well-basics-and-good-practices
  Take: ≤ ~38 chars/line, 2 lines, display-time rules, speaker naming - constraints for line length.
- **Netflix, English (USA) Timed Text Style Guide** - industry spec; free; I.
  https://partnerhelp.netflixstudios.com/hc/en-us/articles/217350977-English-USA-Timed-Text-Style-Guide
  Take: 42 chars/line, 2 lines, ≤ 20 cps adult / 17 cps children; line-break rules.

## Localization
- **IGDA LocSIG, "Best Practices for Game Localization"** (v22, ed. 2021) - PDF guide; free; I.
  https://igda.org/resources-archive/best-practices-for-game-localization/
  Take: culturalization (history, religion, ethnicity, geopolitics), i18n, VO constraints, LQA.
- **Microsoft, "Pseudolocalization"** (2022) - docs; free; B-I.
  https://learn.microsoft.com/en-us/globalization/methodology/pseudolocalization
  Take: +40% expansion heuristic, accents, delimiters that expose truncation and concatenation.
- **W3C, "Text size in translation"** - article; free (W3C document licence); B.
  https://www.w3.org/International/articles/article-text-size/index.en
  Take: expansion by source length - short labels grow most.
- **Unicode CLDR, Plural Rules** - spec/data; free (Unicode licence); I.
  https://cldr.unicode.org/index/cldr-spec/plural-rules
  Take: plural categories per language; always write the `other` form.

## Not free or community-only
- inkle official ink guide, GDC Vault talks without the free tag, "The Game Narrative Toolbox"
  (book) - paid. IGDA Game Writing SIG (checked 2026-11): site gamewriting.org, Discord,
  mailing list, volunteer script-reading sessions, yearly ArcJam with Arcweave; community
  feedback, not a course.

## Sources
- https://www.inklestudios.com/ink/
- https://heterogenoustasks.wordpress.com/2015/01/26/standard-patterns-in-choice-based-games/
- https://emshort.blog/2019/11/29/storylets-you-want-them/
- https://www.gdcvault.com/play/1027410/Breaking-Design-Bottlenecks-with-Dialogue
- https://igda.org/resources-archive/best-practices-for-game-localization/
- https://learn.microsoft.com/en-us/globalization/methodology/pseudolocalization
- https://partnerhelp.netflixstudios.com/hc/en-us/articles/217350977-English-USA-Timed-Text-Style-Guide
- https://igda.org/?p=9243 (IGDA Game Writing SIG page; links gamewriting.org)
