# Pro-rig study: hands, thumb, skin weights (Rain, MPFB2 Rigify male/female)

Measured 2026-12-02, Blender 5.2.5 headless. Scripts: tests/rig_bench/study/s*.py (+study_lib.py). Data: Human Template/references/rig-study/{rain,mpfb,human-base-meshes}/ (each with LICENSE.txt).
Sources: Rain Rig v4 CC-BY (c) Blender Foundation | studio.blender.org (direct .blend, no login). MPFB 2.0.18 (GPL add-on; generated humans CC0, no hair/clothes), installed ONLY into mpfb/profile (BLENDER_USER_* env), humans built headless: rigify.human metarig fitted + generated (gen_mpfb.py). Human Base Meshes bundle v1.4.1 CC0 downloaded (hand topology reference only, not analysed numerically here).
Sheets: scratchpad/pro_fists.png (rest | fist palm | fist thumb side | fist back), pro_shoulders.png. All fists/poses are MY poses on the pro controls (neither rig ships a fist action; Rain's action list is face only).
Palm frame used below: origin wrist, +Y wrist->middle knuckle, +X toward index side (across), +Z palmar. cm are real cm of that character (Rain palm 8.0 cm, MPFB male 11.2, female 9.2).

## 1. Thumb (what to copy)
| | Rain (CloudRig) | MPFB Rigify male |
|---|---|---|
| thumb DEF chain | Thumb1(metacarpal 4.4) Thumb2(3.4) Thumb3(2.5) | thumb.01(3.4) .02(4.0) .03(3.0); palm.01 = index metacarpal shares thumb.01 head |
| metacarpal head (CMC) | (1.3, 1.1, 0.3): 1.1 cm distal of wrist, 1.3 cm toward index, on palm plane | (2.7, 4.1, 0.4): 4.1 cm out (37% of palm), 2.7 toward index |
| metacarpal dir | 17 deg palmar of palm plane, 35 deg from hand axis toward index | 42 deg palmar, 60 deg from hand axis |
| thumb MCP (joint 2) | (3.7, 4.5, 1.6) = 1.6 cm ABOVE knuckle plane, 1.7 cm beyond index knuckle x | (4.8, 5.3, 2.7), 2.7 cm above plane, 2.0 beyond index x |
| angle MC vs index bone | 36 deg | 51 deg |
| chain dirs (MC, prox, dist) elevation | 17 / 19 / 18 deg (nearly straight line, one plane) | 42 / 29 / 33 deg |
- Whole thumb sits PALMAR of the finger plane from the CMC joint on (z 1.6 -> 3.4 cm at the tip in Rain). The metacarpal is not in the palm plane; it points 17-42 deg up out of it and 35-60 deg off the hand axis. This is the rest pose that lets it fold across the fingers.
- Bone roll: for all thumb bones local Z ~ the across-palm axis (Rain Z=(-0.84,0.50,0.22), MPFB (-0.73,0.57,0.38) in palm frame = tilted ~30 deg toward distal) and local X ~ the dorsal normal (Rain X z=-0.93). Fingers are rolled 90 deg differently: finger local X = across axis (-1,0,0), Z = palmar normal. So thumb = finger roll rotated ~90 deg about Y, plus the 30 deg tilt.
- Curl axes (probe +30 deg, tip displacement): fingers curl about local +X (index MCP: tip y -2.1, z +3.9 cm). Thumb joints curl about local +Z (Rain Thumb1 +30: (-0.4,-2.9,+4.3); Thumb2 (0.5,-1.8,2.3); Thumb3 (0.1,-0.7,1.0)). Thumb local X is the ADDUCTION axis: Rain Thumb1 +30 about X moves tip (-5.2, 0.7, 0.6) cm = sweeps across the palm toward the pinky in a plane parallel to the palm. Local Y (roll) moves the tip <1 cm.
- Fist search (my optimiser over each rig's own thumb controls, target = 1 cm above index/middle middle phalanges): result Rain thumb1 ~0, thumb2 +45 about X (adduct) + ~0 Z, thumb3 0; MPFB thumb.02 +53..56 about X, -5..-18 about Z, thumb.01/.03 ~0. i.e. a pro fist thumb is ONE adduction sweep at the MCP joint about the palm-normal-like local X (40-55 deg) plus a few degrees of flex; no 3-joint curl loop. Final tip error 1.2-1.5 cm; image: Rain thumb tip rests on the index/middle middle phalanx, nail up, nothing below the fist.
- Rain rotation modes: FK-Thumb1 ZXY, FK-Thumb2/3 YZX (curl axis Z is first/primary), everything else quaternion; no IK limits on thumb. Rigify metarig thumb.01: rig type limbs.super_finger, primary_rotation_axis X, segments 2, rot mode XYZ (its roll sets the generated ctrl axes above), thumb.01_master.L exists; MCH-thumb.0N_drv copies the master (location+rotation) so the master rotates whole thumb; f_index.01_master.L likewise (rotation-driven curl of whole finger).
- Rain thumb helpers (copy the idea): DEF-COR-Thumb_1/2/3 + DEF-COR-HLP-Thumb1/2, all STRETCH_TO a CTR-COR-Thumb target whose TRANSFORM constraint max is driven by Thumb1 rotation ((X+Z)/100) and by the length of a helper bone (max(0, len-0.016*scale)/5). They build the thenar bulge and web as the thumb closes. Plus shape keys Finger_Thumb1-3.L driven by finger rotation.

## 2. Fingers / palm
- Rain: Index1..4 where Index1 = metacarpal (5.2 cm, parent CARP-Index control = carpal "palm" control), FK-Index1/2/3 drive Index2/3/4; Middle/Ring/Pinky same. Curl +X local, all three joints. Palm length wrist->middle MCP = 8.0 cm; metacarpals 5.2/5.5/4.3 cm; knuckle line x: index +2.0, middle 0, pinky -3.6 cm (pinky knuckle 1.4 cm lower in y).
- MPFB Rigify: palm.01-04 (metacarpals, super_palm) + f_*.01-03; palm.01 head = thumb.01 head. Finger curl +X local. Masters: f_*.01_master rotation drives the 3 joints.
- Fist angles I used (identical on both): MCP 80-90, PIP 100, DIP 65 deg about the finger X axis.

## 3. Deformation test (edge-length ratio posed/rest, body mesh only, FK controls, same stats as grade_rig)
Rain FK was snapped to the IK rest (Rain FK rest differs from bind). MPFB rest is an A-pose (arm ~35 deg down) so its "shoulder_up90" is only ~55 deg above horizontal; Rain is a T-pose (true 90).
| pose | Rain p99 / max | MPFB male p99 / max | MPFB female p99 / max |
|---|---|---|---|
| shoulder up 90 (armpit) | 1.08 / 2.61 | 1.04 / 4.17 | 1.04 / 4.48 |
| shoulder up 135 | 1.12 / 2.90 | 1.07 / 5.13 | 1.07 / 5.42 |
| shoulder forward 90 | 1.12 / 2.16 | 1.05 / 1.66 | 1.07 / 1.75 |
| elbow 120 | 1.12 / 2.30 | 1.05 / 1.80 | 1.07 / 1.74 |
| knee 130 | 1.16 / 2.09 | 1.01 / 2.64 | 1.01 / 2.55 |
| hip flex 90 | 1.33 / 17.6 (p99.9 5.8, groin/pelvis seam) | 1.08 / 5.10 | 1.08 / 3.15 |
| hand roll 90 (candy) | 1.02 / 1.13 | 1.00 / 1.12 | 1.00 / 1.09 |
| fist | 1.49 / 3.98 (0.29% edges > 2) | 1.06 / 2.09 | 1.05 / 2.14 |
- Takeaway: pro rigs have p99 <= 1.16 almost everywhere, but a handful of armpit/groin edges still exceed max 2.0 (Rain shoulder 2.61, MPFB 4.2-4.5). Our agent rig (shoulder max 3.35) is inside the pro range; a max<=2.0 gate at shoulder raise is stricter than Rain itself. Use p99 <= 1.2 and p99.9 <= 2 as the main gate, max <= 3 for shoulder/hip (or exclude the armpit apex edge). Fist is the real separator: Rain's own fist already has max 3.98 at knuckles.
- Forearm roll: both stay <= 1.13 stretch, min ratio 0.80-0.92 -> twist chains work.

## 4. Weights
Influences/vertex (w>0.01): Rain mean 2.02 (1:3307 2:4512 3:1771 4:398 5:148 6:70 7:38 8:4; weight sum ~1; very sparse, face verts up to 8-10); MPFB mean 2.71 (1:3308 2:3759 3:2769 4:1570 5:1172 6:646 7:122 8:30). Both far under the 4-influence engine limit for most verts. 
Band between prox/dist deform bone (10%->90% of distal share), cm at 1.75 m, along the limb axis (negative = proximal of the joint), edge loops = band / mean axial edge:
| joint | Rain band (loops) | MPFB male band (loops) | notes |
|---|---|---|---|
| shoulder | 7.0 cm (5.4), 50% at +0.6 | 9.8 (4.9), 50% at +0.9 | 3-way: clavicle/spine3/upperarm + COR-Upperarm_Top 17%; MPFB shoulder-helper 56% |
| elbow | 50% at joint, ~6 cm | 5.6 (2.6); helper 38% | MPFB elbow-helper bone; Rain no helper (twist handoff Upperarm2/Forearm1 49/51 at joint) |
| wrist | 2.4 (2.4) | 4.0 (4.4) | Rain 43% hand/42% forearm2 +9% Thumb1; no palm bones |
| hip | 24 (10) | 11.9 (5.5) | MPFB 3 pelvis-helper bones 66% of zone; Rain pelvis 30%/thigh1 63% + COR-Thigh_Back |
| knee | 14.9 (7.7), 50% at -2 | 4.3 (1.7) | Rain COR-ShinCap 22% + Shin_Top/Bot 17%; MPFB knee-helper 55% |
| neck/head | n/a (head mesh separate) | 10.3 (10) | spine.006 54% of +-3cm |
| knuckle (MCP) | 1.6 (2.3) | 1.9 (2.5) | 2-3 loops only; Index1/Middle1 vs Index2/Middle2 ~ 60/40 shared across neighbours |
- Twist (arm/leg): split into 2 deform bones per segment (Upperarm1/2, Forearm1/2, Thigh1/2) each with 8 B-bone segments (Rain; Shin 15) / 10 B-bones (MPFB). Hand-off weights along the limb (t=0..1): Rain upperarm 0.58/0.02 at t=.2, 0.72/0.20 at .4, 0.23/0.74 at .6, 0.02/0.72 at .8 -> handoff band ~ 25% of limb length centred at t=.5; forearm .79/.13 at .4, .13/.87 at .6. MPFB forearm 0.93/0.01 at .2, 0.50/0.50 at .4, 0.01/0.99 at .6 (sharper); upperarm .86/.08 at .4, .17/.79 at .6.
- Helpers/correctives: Rain 26 DEF-COR bones (Upperarm Top/Bot/Front, Clavicle_Front, Thigh_Back, Shin Top/Bot/Cap, Thumb x5) driven by constraints/drivers; 74 shape-key drivers on the body (FingerBends1-3 and Finger_<f>N.L driven by FK-<f>1 rotation_euler[0]/1.3-1.5; Elbow1/2 = ROT_X/pi*2; XZ_Wrist_Down/Up/Fwd/Back; Spine/Ribcage/Chest Fwd/Back; Thigh_Fwd/Back/Side). Armature modifier preserve_volume False. Corrective Smooth only on head (0.67, 2 it, SIMPLE, rest ORCO, vgroup) and clothes (0.5, 1-4 it). MPFB: 10 helper DEF bones (elbow, knee, shoulder, pelvis x2 per side), NO correctives/drivers, two Armature modifiers (plain + 'Armature PV' with Preserve Volume True).
- Hand zones (share of weight): Rain thenar (palmar side of thumb MC): Thumb1 91%, Thumb2 7%, Hand 1%, Index1 1% (inf 2.2) -> thumb bone owns the mass, nothing from Hand. Rain web (2.5 cm of thumb-MCP->index-MCP line): Index1 44%, Thumb1 27%, Thumb2 14%, Index2 10% (inf 2.1). MPFB thenar: thumb.02 60%, thumb.01 32%, palm.01 5%, hand 2% (inf 2.9); web: f_index.01 34%, thumb.02 27%, palm.01 23%, thumb.01 6%, f_middle.01 5% (inf 3.0). Index/middle knuckle line: 35/20/20/17 (Index1, Middle1, Middle2, Index2) Rain; f_index.01 36, f_middle.01 24, palm.01 15, f_ring.01 11 MPFB. Wrist->knuckle palm: Rain Hand 14%, Forearm2 8%, rest metacarpal/finger bones (inf 2.6); MPFB forearm.001 15%, hand 15%, palm.0N ~30%, f_*.01 ~40% (inf 3.5).
- Jaw (Rain head mesh, 5 cm of jaw bone): Jaw 17%, Head 11%, Neck 9%, rest many small face DEF bones (mean 5.7 influences). MPFB jaw zone is spread over 3 inf average (jaw/jaw.L/R, teeth, tongue, lips).

## 5. To copy into our rigs
1. Thumb rest: metacarpal head ~12-15% palm length distal of wrist (Rain) up to 37% (MPFB); direction 17-40 deg palmar of palm plane and 35-60 deg off hand axis toward the index side; MCP 1.5-2.7 cm above knuckle plane and ~2 cm outside the index knuckle x; chain nearly planar (elevation within 10 deg). Bone roll: thumb local Z across palm (tilt ~30 deg distal), local X dorsal; fingers local X across, Z palmar.
2. Fist thumb = MCP adduction about thumb local X 40-55 deg + 5-20 deg flex about Z, metacarpal and IP ~0; rig controls on exactly these axes, thumb master rotating whole chain.
3. Weights: thumb bones carry the whole thenar (>90% Thumb1/2, <8% hand/palm); web is shared Index metacarpal 44% / Thumb1 27% / Thumb2 14% / Index2 10%; knuckle band 1.6-1.9 cm = 2-3 loops; 2.0-3.0 influences on average, 5+ only at shoulder/hip/face.
4. Arm/leg: 2 twist deform bones per segment with 8-10 B-bone segments; hand-off band 25% of limb length centred mid-limb (Rain) or sharper (MPFB). Shoulder band 7-10 cm (5 loops), elbow helper/handoff, knee 4-15 cm; add helper deform bones at shoulder, elbow, knee, pelvis (MPFB) or COR bones driven by joint rotation (Rain). Preserve Volume as second armature modifier is what MPFB ships.
5. Thenar/web bulges: Rain uses COR-Thumb bones + shape keys driven by thumb/finger rotation; cheap equivalent is 2 helper bones STRETCH_TO'd by the thumb.
6. Test thresholds: p99 <= 1.2 / p99.9 <= 2 across all poses; pros fail max<=2 at armpit (2.6-5.4 depending on pose/rig).

Caveats: MPFB mesh used its default (A-pose) so shoulder numbers are not at true 90; Rain hip_flex outlier 17.6 not investigated; thumb fist search is my pose, not an authored one; MPFB install also wrote log_levels.json to %APPDATA%\Blender Foundation\Blender\5.2\mpfb\config (MPFB's log config path, not Blender prefs).
