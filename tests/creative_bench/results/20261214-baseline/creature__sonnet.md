# Directions
## A Cinder Stalker - digitigrade quadruped scout, hunched and blade-limbed, hunts by thermal sweep
- References (3 real works/artists, what to take from each):
  - Boston Dynamics Spot / Big Dog: real quadruped joint layout, hydraulic-actuator readability, believable gait.
  - Alien (H.R. Giger, 1979): biomechanical ribbed spine, long tapering skull, "machine that looks grown".
  - Horizon Zero Dawn Watchers/Stalkers (Guerrilla): animal-silhouette machines with glowing cue zones and exposed weak-point cores.
- Shape language: sharp wedges and long triangles; low forward-leaning torso, reverse-knee rear legs, 4:1 leg-to-body taper; no circles except the sensor lens.
- Palette (5 hex + area %): #14171C gunmetal black 55%; #2B3038 dark steel 25%; #5A4A3C scorched bronze wear 10%; #FF4A1C thermal orange emitters 6%; #9FB4C2 cold bone-grey highlights 4%.
- Materials / rendering recipe: dark metal PBR (metallic 0.9, roughness 0.45 to 0.65), edge-wear mask on bronze, emissive orange only on sensor lens and 4 vent slits; baked AO plus soot grime; URP Lit, one emissive map, no transparency.
- Motion personality: stop-and-go predator. Slow low creep (Froude about 0.3), head scans on a separate neck chain, freeze, then a 6-frame coiled lunge. Legs ratchet in servo steps rather than flow.
- Signature detail (the one thing people remember): a single vertical orange slit-lens that narrows to a dot while it locks on, visible in black fill as a bright notch in the head wedge.
- Risk: the Horizon Zero Dawn lineage is close, so it needs its own silhouette (reverse-knee blades, no tail). A 4-leg IK rig plus neck chain costs bones, so cap at about 45 and use rigid parts.

## B Hover Mantis - bipedal, reverse-jointed, scythe-armed ambusher that crouches in vents and ceilings
- References (3 real works/artists, what to take from each):
  - Praying mantis anatomy and Ian McQue's concept work: raptorial forelimbs folded at rest, triangular head, tall thin thorax.
  - Necromorph Lurker/Slasher design (Dead Space, Visceral): dark-corridor threat cues, limb-blade attacks with clear telegraph.
  - Strandbeest (Theo Jansen): linkage-driven walking that reads as mechanical and is easy to animate as rigid parts.
- Shape language: vertical thin triangle with a large head, long scythe arms (3 segments), a pinched waist; a strict "Y" silhouette when the arms spread.
- Palette (5 hex + area %): #0F1115 void black 50%; #3A3F47 graphite 25%; #7B8794 worn aluminium 12%; #C8F03C acid-lime emitters 7%; #E8E4DA ceramic-white head plates 6%.
- Materials / rendering recipe: matte black composite with brushed aluminium joints and ceramic head plates (roughness 0.3); lime emissive on two eye bars and the blade edges; rim-light friendly, flat shading on the blades for read at 25 m.
- Motion personality: patient and twitchy. It holds still for seconds, snaps the head 30 degrees in 3 frames, and strikes with a double scythe cross-slash. The walk is stilted, with pauses between steps.
- Signature detail (the one thing people remember): two lime blades that light up only during the telegraph (12-frame windup), so the attack warning is the glow.
- Risk: a biped with thin legs under a tall mass looks fragile and may fail the balance check. Needs a wide stance, a counterweight tail or a hover thruster. Humanoid rig mismatch, so use Generic.

## C Carrion Drone-Walker - six-legged crab-like crawler with a sensor mast, scavenger-hunter
- References (3 real works/artists, what to take from each):
  - Syd Mead and the Aliens APC / sentry-gun era hardware: chunky pragmatic industrial forms, readable panels.
  - Tachikoma (Ghost in the Shell: SAC): round-bodied multi-leg walker, personality through small head and limb motions.
  - Hexapod robots (Hexapod "PhantomX", insect tripod gait): proven 3+3 tripod gait, simple 3-DoF legs, stable.
- Shape language: low wide trapezoid body, six segmented legs with a flat-pad foot, a tall thin mast with a head cluster; mostly horizontal masses, with the mast as the single vertical.
- Palette (5 hex + area %): #1A1C1E carbon 45%; #4B5240 olive-drab armour 25%; #8C7A55 dust-tan 15%; #E23B2E warning red 8%; #D9D9D2 hazard-white stencil 7%.
- Materials / rendering recipe: painted military metal with chipped paint, dust and oil streak decals; red emissive on the mast lens and 2 rear pods; stencil text via a decal atlas; rough 0.7.
- Motion personality: skittering and insectile at rest, then a heavy braced charge. Tripod gait at 1.2 Hz, stops hard with body dip and mast sway.
- Signature detail (the one thing people remember): the sensor mast sways above the body like a periscope and snaps toward the player, with a red lens that blinks in a count-down rhythm before a detonation or spit attack.
- Risk: the tallest read is the mast, so crowds of them look like a forest. A hexapod needs 18+ leg bones plus IK, which is the highest rig cost. Reads as "cute bot" without grime.

# Pick
A Cinder Stalker. It has the strongest silhouette in black fill, one memorable cue (the narrowing lens), and a quadruped rig with a clear, proven gait that stays cheap and animatable. Its stop-and-go motion also gives the shooter fair telegraphs and a clear weak point at the lens.
