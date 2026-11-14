# Player cognition, affordances, onboarding

## Brain limits → design rules (Hodent, GDC 2015/2016)
| Limit | Typical symptom | Design rule |
|---|---|---|
| Perception is subjective | icons misread, false affordances | test icons with 5 players; icon + label |
| Attention is scarce (inattentional blindness) | alert missed while fighting | no teaching during high-load moments; critical alerts in focus area + sound + haptic |
| Working memory is small | forgets costs, objectives, controls | pin objectives on HUD; show costs/requirements inline (recognition over recall) |
| Cognitive load | stress, quitting, blaming the game | ~3 new items at a time while learning |
| Memory decays | returning players lost | re-teach after breaks; spaced practice in varied contexts |

## Memory failures and fixes (Hodent 2016)
- Encoding deficit → draw attention, make the player act, attach emotion. Pop-ups and VO
  alone are shallow inputs and often not encoded; pair them with an action.
- Storage deficit → repeat in varied contexts (spacing beats fixed repetition), e.g. static
  target → moving target → partly hidden → moving while dodging.
- Recall deficit → reminders: objective tracker, hint after idle or repeated failure.

## Affordances, signifiers, feedback
- Affordance types: physical (size, spacing), cognitive (labels, meaning), sensory
  (perceivable feedback), functional (useful features such as sort/filter).
- Remove false affordances: anything that looks usable but isn't, or a tool players keep
  using for the wrong job (Fortnite removed the axe for that reason).
- Feedback must be noticed, not just present: playtest whether players see the state change;
  small indicators in the periphery fail.
- Tease before rewarding: show empty slots and locked items so new tools get noticed and used
  ("locks before keys"; Fortnite's segmented HUD).

## Onboarding rules (complements the FTUE table in ux-process.md)
- Teach when the player can act on it, in context; loading-screen tips are weakly retained -
  at most ~3 points, explaining the why (goal) over the how.
- Don't punish while players are still learning; save harsh failure for later challenge.
- Show short-, mid- and long-term goals without flooding the screen; mix extrinsic rewards
  with competence, autonomy, relatedness.
- Waits feel shorter with a moving (accelerating) progress bar and something to do.
- Validate comprehension by asking testers *why* an element matters, not "was it clear?".
- Social learning (co-op, mentors, community content) supplements tutorials for depth.

## Interaction laws (summaries via lawsofux.com; check the primary research for exact numbers)
| Law | Rule for game/app UI |
|---|---|
| Hick's law | decision time grows with number of choices: limit primary options, group the rest |
| Fitts's law | farther and smaller targets are slower: large, near targets for frequent actions |
| Miller / chunking | chunk long numbers and lists; don't treat "7 ± 2" as a layout rule |
| Jakob's law | players bring conventions from other games: Esc/Start = pause, B/Circle = back |
| Doherty threshold | keep system response under ~400 ms to preserve flow |
| Peak-end rule | sessions are judged by peak and end: end purchase/match flows on a clear, positive state |
| Von Restorff effect | the odd one out is remembered: reserve it for the single primary CTA |
| Goal-gradient effect | effort rises near a goal: show progress near completion |
| Zeigarnik effect | unfinished tasks stick: mission lists work; never weaponize with guilt |

## Progressive disclosure (NN/g, Nielsen 2006)
- First screen: the few most-used options; advanced options behind one clearly labelled control.
- Keep it to 2 levels; deeper → simplify or regroup (card sort).
- Choose primary items by task analysis and usage data, validated by observation.
- Don't stage interdependent settings across screens (users bounce back and forth).
- Game uses: settings Basic/Advanced, crafting details, loadout stats, admin filters.

## Beginner mistakes → fix
| Mistake | Fix |
|---|---|
| Text wall tutorial at launch | teach by doing, one concept per step, in context |
| Icon-only buttons "because it's obvious" | icon test with players; add labels |
| Info by colour alone (red/green) | colour + shape + text |
| Mouse-only thinking on PC/console | focus map and glyphs from the first wireframe |
| Happy-path-only screens | state table incl. loading/empty/error/offline |
| Feedback too small to notice | perceptible feedback; test that players notice |
| Popup stack at launch | queue with priority and per-session cap |
| More than 2 disclosure levels | flatten or regroup |
| Asking testers "is it clear?" | ask them to explain what and why |
| Contrast checked on a flat swatch | measure against the lowest-contrast part of the real background |
| Text baked into images | live text layer over the image (loc, contrast, narration) |

## Sources
- Hodent, "The Gamer's Brain, Part 2: UX of Onboarding and Player Engagement", GDC 2016 https://celiahodent.com/gamers-brain-ux-onboarding/
- Hodent, "The Gamer's Brain: How Neuroscience and UX Can Impact Design", GDC 2015 https://celiahodent.com/video-game-ux-psychology/
- Laws of UX https://lawsofux.com/
- NN/g, "Progressive Disclosure" (2006) https://www.nngroup.com/articles/progressive-disclosure/
- NN/g, "Response Times: The 3 Important Limits" https://www.nngroup.com/articles/response-times-3-important-limits/
- Xbox Accessibility Guideline 102 (contrast) https://learn.microsoft.com/en-us/gaming/accessibility/xbox-accessibility-guidelines/102
