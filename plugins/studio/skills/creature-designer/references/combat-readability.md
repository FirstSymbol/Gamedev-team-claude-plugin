# Combat readability: roles, telegraphs, hit reactions, hit volumes, weak points, boss phases
Read when: the creature fights - writing attack rows of the moveset, hitbox/hurtbox layout, weak
points, hit reactions or boss phases. Behaviour, damage and HP numbers stay with game-designer
(see `studio:game-designer` (balancing)); this file is about making them readable in the body.

## Encounter role → silhouette class (starting values; brief overrides)
| Role | Size vs player | Silhouette rule | Telegraph (melee) | Reaction set |
|---|---|---|---|---|
| Fodder / swarm | 0.3-0.9x | one simple mass, same read in groups of 10+ | 0.4-0.6 s | flinch → die, no stagger clip |
| Grunt / soldier | 0.9-1.2x | humanoid-ish + one role cue (weapon, crest) | 0.4-0.7 s | flinch, stagger, death |
| Ranged / sniper | 0.8-1.1x | readable aim line (barrel, spine, eye stalk) | wind-up + aim glow ≥ 0.6 s | flinch, stagger, death |
| Tank / brute | 1.4-2.5x | wide base, low head, armour plates | 0.8-1.2 s | stagger only on weak point |
| Elite / challenger | 1.1-1.8x | grunt base + 2 extra contour features + accent | 0.5-1.0 s, mixups allowed | poise, stagger, parry |
| Boss | 2-10x | unique outline at the arena's max distance | 1.0-1.5 s heavy; never > 2 s | phase-specific |
- Each role must be identifiable at mid range (~10+ m) by silhouette alone (Level Design Book);
  verify in black fill (`references/readability.md`).
- Threat by shape (shape-language convention; verify: against the style guide): round/compact = low,
  angular/tall = high. Size is a cue, not a law: small enemies can be the nastiest if their tell is
  clear (Argüello 2019). Spikes repel players: never put them on a weak point the player must hit.
- One role per silhouette across the roster: a new creature that reads like an existing role must
  play like it, or change its outline.

## Attack timeline (startup → active → recovery)
- Startup (telegraph) = until the hit volume exists; active = hit volume live; recovery = until the
  creature can act again (the punish window). Fighting-game convention counts the first active
  frame inside startup; write which convention the spec uses.
- Convert: frames = ms × fps / 1000. 400 ms = 12 f @30 / 24 f @60; 1000 ms = 30 / 60; 100 ms = 3 / 6.
- Floor: simple visual reaction ~190 ms, auditory ~160 ms (college-age means); choice reactions are
  longer. Telegraph ≥ reaction + the player's answer startup (dodge/block) + margin → default
  ≥ 400 ms melee (`references/game-constraints.md`).
- Boss heavies: sweet spot 1.0-1.5 s, beyond ~2 s reads as sluggish (Birkhead 2011).
- Active: short and honest, typically 2-6 f @30 (67-200 ms) for strikes (starting value); sweeps
  and beams list start/end frames per hit volume.
- Recovery (punish window) ≥ time for the player to reach the creature + one full player combo
  (Birkhead 2011: "anything less than one full combo is not enough").
- Multi-hit notation: `2(3)2` = 2 active, 3 gap, 2 active frames.

## Telegraph design (each attack its own read)
- Layer cues: pose change (≥ 15 % of silhouette height or width shifts) + glow/VFX + audio cue
  (list the event for audio-designer) + optional voice; ranged = gather → rising sound → flash → fire.
- Reads must not overlap: two attacks with similar wind-ups muddy each other (Birkhead 2011);
  make wind-ups differ in direction (high/low/left/right) or limb.
- Telegraph points at the danger: the wind-up limb or glow shows where the hit volume will be.
- Delays and feints only after the base read is taught; mark them `mixup` in the moveset table.
- Off-screen attacks: tells must be audible; attack cadence and slot rules (who attacks when, ~every
  2-3 s per enemy in melee action games, Vossen 2015) are game-designer behaviour; ask for them.

## Hit reactions (body side; damage and poise numbers from game-designer)
| Reaction | Interrupts attack? | Clip type | Typical length @30 |
|---|---|---|---|
| Flinch | no | additive layer on any state, 1-2 directions | 6-10 f |
| Stagger | yes | full-body one-shot, 4 directions (F/B/L/R) | 20-40 f |
| Knockdown / getup | yes | one-shot pair, root motion | 30-60 f + 30-45 f |
| Weak-point break | yes | one-shot + damage-state swap | 30-60 f |
| Death | yes | 1-3 variants or ragdoll blend | 30-90 f |
- Hitstop (impact freeze) sells weight: frames scale with hit weight; light hits a few frames, heavy
  hits ~8-12 f @60 (starting values; verify: tune on capture with game-designer).
- Lengths above are starting values; the moveset table states the final frames per clip.

## Hitboxes and hurtboxes
- Hurtbox = where the creature can be hit: capsules/spheres on deform bones, following the mesh within
  ~±10 % (starting value); named `Hurt_<Zone>`. Hitbox = attack volume on the striking bone, live only
  in active frames; named `Hit_<Attack>`.
- Fairness bias (starting rule): creature hurtboxes may be slightly larger than the mesh; its hitboxes
  slightly smaller than the visual striking part. Never a hitbox where nothing visible moves.
- Weak point = its own hurtbox zone with a multiplier (game-designer), a visual cue (glow, colour,
  exposed tissue) readable at the attack range, and an exposure rule (always / during recovery /
  after armour break). Display it obviously (Birkhead 2011).
- Hit volumes are listed per clip in the moveset table (bone, shape, size m, active frames).

## Boss phases (structure the body supports)
- Phase thresholds (HP %) and behaviour come from game-designer; the spec owns what changes visibly:
  armour pieces lost, new glow, exposed core, posture change, new limb deployed.
- Each phase adds at most 1-2 new moves and reuses learned reads; the transition clip is a safe
  window (invulnerable, readable, 2-4 s; starting value).
- Damage states: separate meshes or shape keys toggled on bones, listed in §5 of the spec; budget the
  extra tris and materials with technical-artist.
- Arena: every interactive element looks clearly usable or clearly unusable (level-designer).

## Moveset row for an attack (copy into the spec)
`| Claw_Swipe | B-ATK-02 | one-shot | 1.27 s / 38 f | yes 0.6 m | 15 f (500 ms) | 16-19 | Recov 19 f | Hit_ClawR capsule r 0.25 m | evt: whoosh@8, impact@16 |`

## Sources
- https://www.gamedeveloper.com/design/enemy-attacks-and-telegraphing (Stout 2015)
- https://www.gamedeveloper.com/design/opinion-boss-design---tips-from-a-combat-designer (Birkhead 2011: 1-1.5 s, holds ≥ one combo, weak points)
- https://www.gamedeveloper.com/design/enemy-design-and-enemy-ai-for-melee-combat-systems (Vossen 2015: roles, tells, attack slots)
- https://book.leveldesignbook.com/process/combat/enemy (silhouette at ~10+ m, enemy roles)
- https://www.gamedeveloper.com/art/creating-terrifying-memorable-2d-monsters (Argüello 2019: silhouettes, scale vs danger)
- https://critpoints.net/2023/02/20/frame-data-patterns-that-game-designers-should-know (startup/active/recovery; Wagar 2023)
- https://critpoints.net/2017/05/17/hitstophitfreezehitlaghitpausehitshit/ (hitstop purpose; Wagar 2017)
- https://en.wikipedia.org/wiki/Mental_chronometry (simple RT ~160 ms auditory, ~190 ms visual)
