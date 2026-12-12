# Body-shape atlas: adult female torso, bust and glutes

Numbers for artists and checkers. Machine-readable twin: `body-shape-targets.json` (same keys, plus sagittal profile polylines). All lengths are fractions of stature H (feet z=0, crown z=1); H 1.63 m = 163 cm for cm conversions. Values marked (derived) are computed here; `(verify: ...)` is unconfirmed. No photos of people are stored; profiles are built from numbers.

## 1. Plain-language anatomy
- The breast is a soft cap resting on the chest wall (pectoralis, ribs). It has a base (a rounded footprint on the chest, not a ring), a lower pole (convex, ends in the inframammary fold, IMF, a soft line where the breast meets the ribs) and an upper pole (blends into the chest in a straight or slightly concave slope; there is no rim). The nipple sits near the apex, pointing slightly up.
- A firm large bust is larger in base width AND projection AND lower-pole height together. It is never just a bigger ball: the base spreads over the chest, the upper pole fills the collarbone slope.
- The buttock is the gluteus maximus muscle plus fat. In side view it is a rounded mass that begins to bulge at the lumbar dimple, peaks in the upper-middle part, and ends in a shallow fold (gluteal fold) where it meets the thigh. From the back, a shallow lateral depression sits beside the greater trochanter, which makes the hips look like a heart or round shape rather than a box.
- Female S-curve: lumbar hollow, then gluteal bulge, then straight thigh. Chest bulge sits about 0.2H above the glute apex.

## 2. Landmarks (all measured on the mesh, not by eye)
- bust_apex: most anterior point of the bust (ANSUR "chest point, females"). Nipple within 0.01H of it.
- underbust_fold: lowest point where the bust surface meets the chest wall in the sagittal plane.
- sternum_plane_y: sagittal depth of the sternum/rib plane directly above and below the bust. Bust projection is measured from it.
- waist: narrowest front-view width in z/H 0.58-0.68. hip: widest front width in z/H 0.44-0.54.
- glute_apex: posterior-most point of the buttock. gluteal_fold: local back-silhouette minimum or crease below the apex.
- sacrum_plane_y: back tangent plane at the lumbar hollow (z/H 0.62-0.66). Glute projection is measured from it (calibrated on shape_card v1.1: the most posterior midline point over that z range; base female_high = 0.044H).
Heights from ANSUR II female (n=1986, p5/50/95 of /H): bust point 0.695/0.719/0.743; buttock point 0.488/0.511/0.538; trochanter 0.496/0.519/0.543; crotch 0.456/0.480/0.505; navel 0.580/0.602/0.619; iliac crest 0.590/0.611/0.628; suprasternale 0.804/0.816/0.828.

## 3. ANSUR II anthropometry (female, /H, p5 / p50 / p90 / p95)
| Dimension | p5 | p50 | p90 | p95 |
|---|---|---|---|---|
| chest depth at bust (apex to back, includes bust) | .127 | .151 | .174 | .181 |
| chest breadth | .148 | .165 | .180 | .185 |
| waist breadth | .155 | .183 | .210 | .219 |
| waist depth | .104 | .128 | .157 | .167 |
| hip breadth | .193 | .217 | .237 | .243 |
| buttock depth (posterior point to front, includes abdomen) | .121 | .142 | .162 | .171 |
| waist/hip breadth | .76 | .84 | .93 | .95 |
| waist/buttock circumference | .75 | .84 | .92 | .95 |
| (chest depth - waist depth) | .001 | .021 | .037 | .041 |
Fat raises everything: median chest depth /H by BMI band <20 / 20-25 / 25-30 / 30+ = .128 / .142 / .158 / .177; waist/hip breadth .79 / .83 / .86 / .90. ANSUR is a mostly US military sample; a young slim "mannequin" sits at BMI <22, so use p5-p50 for body mass and the bust/glute bands in section 4 for the shape.

## 4. Target bands (/H unless noted). Full list with sources in the JSON.
| Metric | natural | large | very large |
|---|---|---|---|
| bust_projection | .028-.038 | .040-.048 | .048-.058 (derived) |
| glute_projection (proposed) | .025-.036 | .037-.048 | .048-.060 (derived) |
| waist_hip_width_ratio | .76-.86 | .66-.76 | .60-.68 |
| upper_pole share | .40-.46 | .45-.55 | .45-.55 |
| pole_ratio (upper/lower) | .67-.85 | .80-1.22 | .80-1.22 |
| bust_apex z/H | .705-.740 | .695-.725 | .685-.715 |
| glute_apex z/H | .495-.530 | .500-.535 | .500-.540 |
| bust_apex_radius (proposed) | .032-.050 | .040-.060 | .045-.070 |
| glute_apex_radius (proposed) | .060-.100 | .055-.085 | .050-.080 |
| glute apex position in glute height (proposed) | .45-.70 | .45-.70 | .40-.70 |
| breast base width (proposed) | .075-.092 | .092-.120 | .115-.140 |
| nipple to fold (proposed) | .038-.046 | .042-.055 | .048-.062 |
| bust_medial_slope_max (proposed gate) | <= 1.3 x base | <= 1.3 x base | <= 1.3 x base |
| bust_medial_curvature_max (proposed gate) | <= 1.3 x base | <= 1.3 x base | <= 1.3 x base |
| apex residual RMS mm (proposed gate) | <= 1.2 x base off-areola | same | same |
| apex rim-ridge height mm (proposed gate) | <= 0.3 | <= 0.3 | <= 0.3 |
Fixed numbers: nipple points up about 20 deg (Mallucci); sternal notch to nipple 20-21 cm = .123-.129H; internipple 19-23 cm; nipple at or above the IMF for a firm bust (Regnault degree 0).
Rule for choosing: the brief says "large but realistic, firm" so use the large column for bust and glute; use natural only if the brief says "slim/athletic"; use very large only if the brief names it. Choose bust and glute independently; waist_hip_width_ratio follows the larger. If a mesh value falls between columns, interpolate the rest (do not mix a very-large projection with a natural base width: see check B3).

## 5. Why these numbers (evidence)
- Bust projection by volume (3D scans, 156 women 26-35, H 162.9 cm): clusters 325 / 458 / 470 / 726 cm3 give projection 50.3 / 60.3 / 63.2 / 71.0 mm and outer width 73 / 72 / 74 / 94 mm (Suh & Park 2022). Projection scales roughly with volume^(1/3) (derived); projection vs volume r = 0.963 (3D study, verify citation).
- Shape ideal: upper:lower pole volume 45:55 (Mallucci & Branford 2012); 55:45 frontal and 65:35 footprint in a survey (Lee & Ock 2019); 3D ideal group 55:45, composite 60:40, base 13.2 +- 1.1 cm, sternal notch to nipple 20.7 +- 1.8 cm, nipple to IMF 7.2 +- 0.8 cm, volume 299 cm3 (Bekisz 2023, n=5, small).
- Slope: upper pole straight or slightly concave, lower pole convex (Mallucci; Lee & Ock). Concave is what makes a bust look natural, not stuck on.
- Glutes (surgical aesthetic literature, Cuenca-Guerra & Lugo-Beltran 2006; PMC2884922): peak projection in upper and middle thirds of the buttock, shallow lateral depression at the medial/central third junction, minimal infragluteal crease, no ptosis; waist/hip circumference about 0.7. Lumbogluteal angle about 115 deg (one group, not validated) (verify: independent source).
- ANSUR gives only whole-torso depths, so pure bust and glute projections are derived from the 3D breast studies and from the owner base body. Treat bust_projection natural/large as sourced, glute projection as proposed.

## 6. Failure modes as numeric checks (run on silhouette plus 3 sections)
A1 cone/pyramid apex: fit a circle on the sagittal bust profile +-0.02H around the apex. FAIL if radius < 0.020H (target >= 0.032H) or tangent changes > 25 deg within 0.01H.
A2 glute pyramid: same test on the back profile, FAIL if radius < 0.040H.
B1 stuck-on ball / rim crease: upper-pole take-off (point where slope drops below 12 deg from vertical) must be 0.04-0.09H above the apex; FAIL if the upper pole has a tangent discontinuity > 20 deg or a concave arc with radius < 0.01H anywhere other than the IMF.
B2 floating dome: the bust base must lie on the chest. FAIL if base width / chest breadth < 0.45 or if the skin normal angle between chest wall and the bust base edge exceeds 35 deg at the lateral edge (it must blend, not step).
B3 inconsistency: bust_projection / breast_base_width must be 0.35-0.55 (Bekisz 5.0/13.2 = 0.38; Suh 71/94 = 0.76 only for cluster 4 width measured differently, so use 0.35-0.55 on frontal width); FAIL outside it.
B4 sag/shelf: nipple z must be >= underbust_fold z (firm). Lower pole height / total breast height 0.38-0.60. FAIL if the lowest bust contour is more than 0.01H below the fold line.
C1 shelf glute: apex must not be in the lower third of the glute (see glute_lower_third_peak, FAIL < 0.33), and the gluteal fold crease depth (side view) must be < 0.012H.
C2 box hips: waist_hip_width_ratio in band; lateral depression depth (back view, trochanter indent) 0.005-0.015H.
C3 mid-torso: chest_depth at bust minus waist depth stays 0.001-0.041H natural; large bands add the bust projection, so waist depth must not exceed 0.13H for a slim body.
D1 symmetry: left/right landmark mirrors within 0.003H.
D2 height gaps: bust_apex z minus glute_apex z must be 0.19-0.23H (ANSUR medians 0.719 - 0.511 = 0.208).

## 7. Visual study (normalised sagittal profiles)
Polylines in the JSON `profiles` (z/H, y/H). Bust: y=0 at the chest-wall plane, positive forward; z is absolute. Glute: y=0 at sacrum plane, negative backward.
- bust_natural: fold 0.677, apex 0.719 (y .032), take-off 0.790. Lower pole bulges fast (0.017 at 8 mm of height above the fold), upper slope about 26 deg from vertical, nearly straight.
- bust_large: fold 0.662, apex 0.712 (y .044), take-off 0.805. Fuller lower pole, gentle concave upper slope, base about 0.14H tall.
- glute_natural: lumbar plane 0.640, apex 0.511 (y -.030), fold 0.455. Smooth round shape, peak in the upper-middle third.
- glute_large: lumbar plane 0.660, apex 0.513 (y -.042), fold 0.455-0.462. Slightly higher and fuller, still a single round arc.
Front profile (descriptions): chest silhouette widens at the armpit, narrows at the waist; the bust does not widen the silhouette much beyond the lateral rib line (0.00-0.01H). Hip line is a smooth convex arc from waist to trochanter with the maximum at z 0.50-0.52; a shallow indentation (0.005-0.015H) sits above the greater trochanter at z about 0.55 on the back view; inner thigh gap starts at crotch height 0.48. Breast base from the front is slightly oval (taller than wide by 1.0-1.2), inner edges 0.10-0.15H apart at the apex line, cleavage comes from projection plus spacing, not from touching bases.

## 8. Owner base body (sheet_female_final.png, smooth-row silhouette, my pixel estimate)
| Item | Sheet | Band | Reading |
|---|---|---|---|
| waist/hip width | .66 | .66-.76 large | at the strong-hourglass end; below ANSUR p5 .76 |
| bust projection | .033 (vs lower plane .454) | .028-.038 natural | low natural, bust is moderate not large; the owner wants large |
| bust apex z | .690 | .705-.740 | below ANSUR p5 .695 (slightly low, gravity look) (verify: arm overlap) |
| bust radius at apex | .031-.040 | .032-.050 | inside |
| fold z | .650 | .655-.690 | slightly low; lower pole height .040 inside |
| glute projection | .042 | .037-.048 large | inside large |
| glute apex z | .513 | .500-.535 | inside |
| glute radius | .067-.071 | .055-.085 | inside |
| glute fold z | about .44-.46 | .44-.47 | inside |
Reading: the sheet's glutes are in the large band; the bust is natural by projection (0.033H = 5.4 cm) and low by height. To reach "large and firm", raise projection to .040-.048, move the apex up toward z .705-.715, move the fold up to .660-.670, keep radius >= .040, keep the upper slope concave not convex. Upper-pole numbers from the sheet are contaminated by the T-pose arms and not reported.

## 9. Uncertainties
- Glute projection from a sacral plane has no published norm (proposed). Cuenca-Guerra's projection ratio (trochanter-mons vs trochanter-max projection about 2:1) is garbled in my fetch (verify).
- Regnault ptosis degrees come from secondary sources only (verify: original Clin Plast Surg 1976;3:193-203).
- Aesthetic ideals come from small or survey samples (n=5 3D, Asian preference survey) and vary by ethnicity; very-large bands are extrapolations.
- Sheet numbers are image silhouette estimates, T-pose arms may bias them.

## Sources
- ANSUR II female public data and report: https://tools.openlab.psu.edu/publicData/ANSUR_II_FEMALE_Public.csv ; https://tools.openlab.psu.edu/publicData/ANSURII-TR15-007.pdf (Gordon et al. 2012, NATICK/TR-15/007)
- Mallucci P, Branford OA. Concepts in aesthetic breast dimensions. J Plast Reconstr Aesthet Surg 2012;65:8-16.
- Lee & Ock 2019, Asian breast aesthetic preference, PRS Global Open: https://pmc.ncbi.nlm.nih.gov/articles/PMC6908378/
- Bekisz et al. 2023, 3D breast measurement, PRS Global Open: https://pmc.ncbi.nlm.nih.gov/articles/PMC9857454/
- Suh & Park 2022, breast shape clusters, Applied Sciences 12(17):8578: https://www.mdpi.com/2076-3417/12/17/8578
- Cuenca-Guerra R, Lugo-Beltran I. Beautiful buttocks. Clin Plast Surg 2006;33:321-332; review in https://pmc.ncbi.nlm.nih.gov/articles/PMC2884922/
- Regnault P. Breast ptosis. Clin Plast Surg 1976;3:193-203 (secondary sources).
