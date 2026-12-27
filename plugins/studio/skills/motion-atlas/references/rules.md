# Rules of real movement, with the record behind each

IDs in brackets: open with `show <ID>` or `doc <guide> <section>`. Numbers belong to that recording; `L` = leg length. Times in seconds unless marked.

## Order of building a clip
1. When must the player get the answer? Put that event on the time line first, then contacts, then hips, chest, head, then hands and prop [doc body].
2. Contact poses stepped, then arcs from the side and the front, then breakdowns, then secondary motion. A stop at every key is a pulse: pass poses are not
   holds. Look for unwanted zero speeds in the graph.
3. Name for every span: what is fixed, in which space, what may slide, who leads, when it can be interrupted.
4. One change of intent per take. Variety = another decision, not noise on all axes.

## Weight and steps
- Heel, whole sole, ball, toe tip are separate contacts with their own times. Locking the whole boot for the whole step removes two rollings [gait 1].
- 02_01 walk: one cycle 1.11 s, 1.57 L, a foot carries 63 % of it. 02_03 jog: 0.78 s, 2.41 L, 32 %. 09_01 run: 0.74 s, 3.13 L, 25 % [gait 2].
- A run is not a fast walk: it needs flight, a folded shin and a short contact. A slowed run is not a walk [body].
- The hips drop as the leg takes the weight and are highest over the standing leg in a walk, highest in flight in a run [body, pace].
- In flight the centre of mass follows a parabola whatever the limbs do. Limbs rearrange around it; no second lift [body, 16_05].
- 16_05 jump: deepest knee before take-off about 71 deg, top at 1.50 L, knees bend again 0.1 s after landing [body].
- Stop: the foot is placed ahead before the body slows, hips brake next, head and hands arrive last [127_05, doc body].
- Turn: the head and eyes lead, then chest, hips, feet; the standing foot turns on the ball [16_17, 16_15].
- Zero speed at both ends of a swing freezes the foot for a moment: leave and land with the speed of the rolling foot [pace].
- An in-place cycle and a travelling one differ only by the constant speed: subtract it once, give it to the capsule once [pace].

## Hits, swings, long tools
- The body starts first: hips turn while the arm still rises; pelvis turn peaks early (39.5 of 55 frames at 60 fps in `Beat`), hand and tool tip last (53.5).
  Do not spread all peaks by a formula: direction and speed before and after the hit matter more [impact 4].
- Tip speed exceeds hand speed by the lever: 6.6 against 3.8 m/s with 344 mm of handle [impact 4]. The arc of the tip and of the grip must differ visibly.
- Same wind-up for hit and miss; they part only at the contact. Hit: speed changes at once, a short press, rebound. Miss: the tool travels on and down, the
  trunk leans further, the free hand opens, the return starts later [impact, motion/hit, motion/miss].
- No pause before the contact. A hold belongs after it.
- Glancing hit: change point, normal and exit direction, not only the strength [impact].
- Back foot turns on the ball and its heel lifts with the swing; front toes stay [impact, 124_07].
- Long prop: weight shifts before the heavy end passes; the centre of mass sits between or behind the hands [props 5].

## Balance, falls, tiredness
- Trip: the step comes late, arms answer, the trunk overshoots, then a new base. Without a new base the character must fall [85_07, 85_15].
- Fall: last support, miss, protecting reaction, first large contact, leftover turn, settling, look around. Contacts one after another [doc body].
- Get up: choose a side, bring a knee under, load a palm, take it off before the body is straight. Never raise the lying skeleton in one piece [111_06].
- Limp or fatigue: change two things (width of the base, delay of the trunk; time on the bad leg), keep the rest [77_19, 77_22, 137_xx].
- Breath moves ribs and collarbones with a phase between them; a held aim keeps the hands quiet while the trunk breathes [axial.breath].

## Followers: straps, tails, hair, loose arms
- Each link stops later than the one above and overshoots less; when the root stops, the tip still travels [L05, L27].
- A tail may be a prop, a counterweight or a loose end: decide per phase [creatures, animals.dog_tail, animals.reptile_tail].

## Creatures
- Before posing: which parts are stiff, where the force comes from, where the mass is, what touches the ground, what happens when a contact fails [creatures 1].
- Real species: find that species' gait, speed and surface first; invented: name the analogues and what you changed.
- Twice the size = four times the area, eight times the volume: slower cadence, longer contact, thicker supports.
- Six legs: slow wave (each leg down 79 % of the cycle, 4 to 5 legs carry), fast tripods (64 %, 3 to 6 legs) [creatures 4, motion/six].
- Swing profile for a foot between two still contacts: `10s^3 - 15s^4 + 6s^5` along the ground, `64 s^3 (1-s)^3` up.
- Keep the centre of mass over the feet that carry, or show the fall it causes.

## Acceptance
Silhouette reads without sound and effects; the next step can be guessed from the pose; no unexplained lift-off, elbow flip or drift; contacts hold between
the keys, not only on them; the same after export. Name what you did not check.

## Sources
- Guides of the library: body, gait, pace, impact, props, creatures (read in full for this page), records named in brackets; checked 27 Dec 2026.
- Zeni, Richards, Higginson 2008 (gait events), PMC2384115; UConn segment masses used in `doc pace`; Drosophila coordination, PMID 23038731, 30274987.
