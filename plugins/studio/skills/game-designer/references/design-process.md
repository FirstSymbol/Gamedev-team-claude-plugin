# Design process: iterate, prototype, analyse, playtest

## Iteration loop (Schreiber, Game Design Concepts L2, 2009)
1. Design rules → 2. implement (paper first, code later) → 3. playtest → 4. evaluate →
   5. done or back to 1. Treat each pass as an experiment with a stated hypothesis.
- More iterations beat a better first draft; first versions are usually weak. Cheapest
  medium that answers the question wins: a ~15-min paper build + 1 h test can save months
  of code (Schreiber's example).
- Shorter test loops give more iterations: test a 5-min slice, not a 10-h campaign.
- Change one rule per pass, replay, compare. Log rule changes in the spec Changelog.

## Prototype rules (Gabler, Gray, Kucic, Shodhan, Experimental Gameplay Project, 2005)
| Rule | Apply as |
|---|---|
| Timebox | ≤ 1 week per prototype; more time did not predict better results |
| Build the toy first | core verb fun with no goals/score before adding win/fail |
| Fake it | cheapest hack that looks/feels right; no reusable architecture |
| Cut losses | kill a dead end at the timebox; record the lesson, not the code |
| Theme ≠ fix | art/story cannot rescue a weak core; aesthetics only amplify a good one |
| Simulate in head | walk through a player's first minute before building |
| Goal in the mechanic | the objective should come out of the verb, not be bolted on |
- Prototype question template: "Can a player <verb> to <goal> and want to repeat it within
  <N> min without explanation?" Pass bar written before the test.
- Formal brainstorms produced no shippable ideas in their project; discuss concrete
  prototypes instead (their finding, one team; treat as heuristic).

## Analyse with formal elements (Schreiber L3)
Checklist for any design or competitor teardown; undefined element = design not finished.
| Element | Define |
|---|---|
| Players | count, fixed/variable, structure (solo, 1v1, FFA, teams, co-op) |
| Objectives | capture, control, collect, solve, race, build, survive |
| Rules | setup, progression of play, resolution; operational vs implied rules |
| Resources | what each player controls (currency, units, time, information) |
| Game state | everything in play now, incl. unowned elements |
| Information | perfect / hidden / privileged; fog of war |
| Sequencing | turn-based, simultaneous, real-time; turn order |
| Interaction | direct conflict, trade, negotiation, info sharing |
| Theme | setting that aids learning and emotion, not rules |
- Three-step teardown: describe elements → describe how they play out (dynamics) → ask why
  the designer chose them (intent). Play the game before analysing it.

## Skill atoms and chains (Cook, "The Chemistry of Game Design", 2007)
- Atom = player **action** → game **simulation** → **feedback** → player **model** update.
  Mastery is the reward; wasted effort reads as boredom or frustration.
- Chain = directed graph of atoms; mastery flows downstream; players see only ~2 atoms ahead,
  so each atom needs a short-term payoff.
- Atom states: unexercised, partial, mastered, active (used as a tool), burned out.
- Diagnose a mechanic:
  1. List skills the target audience already has; first atoms must be reachable with them.
  2. Map atoms + links + required feedback per atom for the new mechanic.
  3. Check every mastered atom feeds a later use (else burnout: players stop using it).
  4. Instrument playtests per atom (first use, success rate, last use).
  5. Unexercised/failed atom → missing prerequisite or unclear action/feedback.
     Burnout → no downstream use; add a combination, a new context, or cut.
- Koster's "game grammar" (GDC 2005) says the same loop nests: every intermediate goal is its
  own input → model → feedback loop. Use it to compare mechanics across genres.

## Loops vs arcs (Cook, 2012)
- Loop: repeats, builds transferable mastery, cheap content per hour. Arc: consumed once
  (story beat, scripted set piece), value is the payoff, needs a steady stream of new content.
- Ask per feature: "what repeats and what does not?" Long-tail/live games need loops at the
  centre; content-heavy arcs → producer cost check. Narrative arcs → narrative-designer.

## Review vocabulary (Church, "Formal Abstract Design Tools", 1999)
- **Intention**: player can form and execute own plan from understood options.
- **Perceivable consequence**: the world reacts visibly and the player sees why.
- **Story**: thread binding events (authored or emergent).
- Tools conflict: scripted sequences cut intention; random punishments cut perceivable
  consequence. State which tool a mechanic serves and which it trades away.

## The door problem (England, 2014)
- Before calling a spec done, list every discipline the feature touches (art, anim, audio,
  UI, AI, network, level, writing, QA, loc, tools) and the question each will ask.
  Missing owners = open questions in the spec. Good work often goes unnoticed by players.

## Playtesting as the feature's designer (Schreiber L12-15; Valve via GMTK 2023)
| Stage | Who | Goal |
|---|---|---|
| Solo | you | rules work end to end; obvious exploits |
| Designers | peers | fast structural critique; expect solutions, mine them for problems |
| Non-designers | target players | real comprehension and behaviour |
| Blind | target players, rules only, no designer | rules readable "in the wild" |
- Say "I'm only observing; play as if I'm not here." Don't help, don't explain, don't defend.
- Rules question → first ask "If I weren't here, what would you decide?" then answer.
- Let wrong play continue; it shows how the shipped game will be played (and sometimes a
  better rule).
- Watch posture, gaze, hesitations, retries, quits; behaviour beats stated opinion.
- Testers are good at finding problems and bad at fixing them: log the problem, discard the
  proposed fix unless it confirms your own hypothesis.
- Fix the game, not the player: if many testers miss the box, change the room (Valve, Portal).
- Program-level plans, sample sizes, RITE, tester ethics (consent for recording/data, NDA,
  minors, incentives) → `studio:lead-game-designer` (design-review-and-playtesting).

## Lessons from long-running designs (Rosewater, GDC 2016)
- Don't fight human nature: if players expect X, give X or change the cue.
- Interesting is not fun: intellectual elegance must survive a playtest.
- Piggyback on known concepts (flying flies, zombies are slow) to cut learning cost.
- Name the target emotion; cut parts that work against it.
- Restrictions breed creativity: constrain the design space on purpose.
- Liked by all, loved by none = failure; design for a primary audience that loves it.

## Common beginner mistakes → fix
| Mistake | Fix |
|---|---|
| Writing a 50-page doc before anything is playable | paper/greybox the core verb in week 1 |
| Polishing art on an unproven loop | toy first, theme later (Gabler et al.) |
| Asking "was it fun?" | observe behaviour; ask what they thought would happen |
| Defending the design during a test | silence; note it; decide after |
| Adding features to fix a boring core | remove until the core is fun, then add |
| Feature copied from genre peers "because they have it" | pillar test; "does our game need this?" |
| Mechanic with no downstream use | skill-chain check; give mastered skills new contexts |
| Numbers typed by hand into rows | formula + data table (balancing.md) |
| Many options, one dominant | viable-options audit (balancing.md, Sirlin) |
| Hidden randomness that feels rigged | show odds/results, cap single-roll impact (balancing.md) |
| Testing only with friends/devs | recruit target players; judge by behaviour, not praise |

## Sources
- Schreiber, Game Design Concepts L2 Iteration https://gamedesignconcepts.wordpress.com/2009/07/02/level-2-game-design-iteration-and-rapid-prototyping/
- Schreiber, L3 Formal Elements https://gamedesignconcepts.wordpress.com/2009/07/06/level-3-formal-elements/
- Schreiber, L14 Non-Designers https://gamedesignconcepts.wordpress.com/2009/08/13/level-14-playing-with-non-designers/ ; L15 Blindtesting https://gamedesignconcepts.wordpress.com/2009/08/17/level-15-blindtesting/
- Gabler et al., "How to Prototype a Game in Under 7 Days" (2005) https://www.gamedeveloper.com/game-platforms/how-to-prototype-a-game-in-under-7-days
- Cook, "The Chemistry of Game Design" (2007) https://www.gamedeveloper.com/design/the-chemistry-of-game-design
- Cook, "Loops and Arcs" (2012) https://lostgarden.com/2012/04/30/loops-and-arcs/
- Church, "Formal Abstract Design Tools" (1999) https://www.gamedeveloper.com/design/formal-abstract-design-tools
- England, "The Door Problem" (2014) https://lizengland.com/blog/the-door-problem/
- Brown, "Valve's Secret Weapon" (GMTK, 2023) https://gmtk.substack.com/p/valves-secret-weapon
- Rosewater, "Twenty Years, Twenty Lessons, Part 1" (2016) https://magic.wizards.com/en/news/making-magic/twenty-years-twenty-lessons-part-1-2016-05-30
