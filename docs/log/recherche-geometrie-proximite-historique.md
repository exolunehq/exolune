# Proximity geometry experiments

**2026-11-30 · Moving camera controls**

- The first renderer evaluated the fold on vertices that moved with the camera. It applied full displacement through a 0.125 m cell and faded it out by 0.32 m. A proximity signal narrowed the face towards 2–4 cm pitch between 16 and 7 m. Fixed close views showed a roof while the inland approach still changed silhouette between 16 and 13 m.
- The first coastal camera crossed a foreground ridge. Sampling the path at quarter-frame intervals put one eye 6.42 m below the radial ground. A clear approach from the southeast retains the same final eye and sun.
- The retained paths contain 121 distinct eye positions and retrace them on departure. At each position the CPU mesh exposed three points on the ledge front and three on its underside. The continuous lower bounds on eye-to-triangle distance were 1.17 m inland and 1.58 m on the coast.
- These checks establish camera clearance and target visibility in the physical model. The rendered silhouette is assessed separately on the same recorded poses. [Interactive poses](../../tools/tests/2026-11-30-corniches-mouvement.txt)

**2026-11-30 · Folded bed on two seed-zero rock faces**

| Witness | Latitude, longitude | Physical floor / ceiling / roof (m) | Free range for a 0.25 m sphere centre (m) | Largest crossing change after grid refinement |
| --- | --- | --- | --- | --- |
| Inland rock | −8.150816901, 126.173076547 | 4028.691 / 4029.913 / 4031.187 | 4028.988–4029.381 | 0.018 m |
| Cold coast | −46.984941962, −32.983123003 | 11.435 / 14.493 / 18.171 | 11.727–14.129 | 0.136 m |

- Each radial ray crossed the uncut surface once and the folded surface three times. The floor and roof faced outward. The ceiling faced inward. Refinement changed pitch from 0.25 to 0.125 m and shifted the grid origin. Reversing the fine triangle diagonal changed the crossings by at most 0.001 m inland and 0.054 m on the coast.
- Native sphere sweeps stopped at the floor, ceiling and roof on both triangulations. The GPU reduction compiled as C++ returned the same accessible interval as sorting every triangle. A radius greater than half the aperture excluded the lower chamber. A 4 m dry low-slope patch and a wet shore patch had zero displacement.
- A 0.25 m sphere travelled 3 m from a single-layer exterior column into each recess and returned along the same complete segment. Both directions cleared the folded triangles.
- The CPU terrain port places the four close review eyes 2.84–9.27 m above the uncut terrain. Each has an unobstructed CPU sight line to the underside of its site. The native route uses absolute altitudes and `sol-fixe` at each witness so weather advection leaves its longitude fixed.
- On the fixed coastal front view, doubling resolution from 0.125 m to 0.0625 m reduced the sawtooth edge without eliminating it. The RMS excursion of the upper negative-normal boundary about its 31-pixel running mean fell from 17.07 to 9.86 pixels across the same 360 columns. The median camera-depth change between adjacent pixels across that boundary was 1 mm at both resolutions. Its 95th percentile fell from 0.126 to 0.059 m. This diagnoses a faceted normal boundary with local depth changes. Native shaded silhouettes and movement remain separate review observations.
- In the 6 m coastal patch, a 0.125 m horizontal step changed the retreat by 0.61 m at the 95th percentile of displaced edges and by 1.62 m at the worst edge. At that edge the source climbed from 14.14 to 14.75 m and the retreat fell from 1.86 to 0.23 m through the bed phase. The mesh footprint changed the candidate heights by at most 5 mm at the 8.75 and 16.56 cm pitches of the first native coastal views. [Reproduce with `--coast-refinement`](../../tools/hydro/surplombs.py)
- The first native terrain-only views showed a shaded inland recess and a jagged coastal lip under both suns. The dry and wet reference images matched pixel for pixel. Testing a fourfold reduction in face pitch reduced the coastal teeth. Removing the radial height correction produced no visible difference.
- The adaptive Release repeated eight terrain-only views at matching reported camera positions. F8 reduced the face half-width from 8.4 to 2.1 m and F9 from 15.9 to 3.8 m. The coastal rim retains small facets and a lightly serrated edge. A shadow outlines the inland lip from both views. The dry low-slope and lagoon controls still match their reference pixels exactly.
- Independently shifted grids at 0.125 and 0.04 m retained all three radial crossings in both recesses. The coastal sphere ceiling and floor differed by 0.044 and 0.049 m. Inland they differed by 0.010 m and less than 1 mm. The largest point-ray difference was 0.126 m on the coastal roof. [Reproduce with `--render-contact`](../../tools/hydro/surplombs.py)
- The first native build embedded several full terrain evaluations in a single program. The initial capture was stopped after five minutes without a frame. The process used about 10 GiB of RAM and system commit headroom had fallen to 1.2 GiB.
- Fusing the centre and neighbours into a scalar loop reduced the terrain shader from 1,109,068 to 760,764 bytes. The cooperative revision instead gives each lane one terrain sample. Its near terrain program is 314,540 bytes. Flight source and triangle reduction compile to 293,188 and 38,040 bytes. Walking source and reduction compile to 294,012 and 27,032 bytes. These sizes measure compiled DXIL only.
- The cooperative contact executable completed both sites and the dry control from a cold start in 52 s with at least 9.44 GiB of system commit headroom. A full scene with the first changed shader set reached 8.75 GiB in 18 s and the guard stopped that capture. Restricting the alternate relief finish and bed functions to their three consumers restored 14 shader binaries to their exact `main` SHA-256, including terrain, foliage placement and screen relief. The final Release matches 128 of the 139 common shader files. The near terrain program with the proximity readback is 316,784 bytes.

**Native contact readback**

| Native witness | Camera start / accepted after climbing / accepted after descending (m) | Walking clearance between foot floor and head ceiling |
| --- | --- | --- |
| Inland, −8.15081240933, 126.173076547 | 4029.185 / 4030.048 / 4028.821 | 1.479 m, crouching |
| Cold coast, −46.984941962, −32.983123003 | 12.928 / 13.907 / 11.728 | 2.344 m, standing |
| Dry control, −11.04542, 50.06777 | 28.500 / 29.000 / 26.896 | Open sky, foot floor 26.644 m |

- At the CPU inland direction, a native camera starting at 4029.185 m overlapped rock and recovered to 4032.037 m. The confirmed native hollow lies 0.50 m north. The coastal witness uses the same radial direction in both implementations.
- The native walking probe returned 25 finite ceilings in 405 inland column queries, 58 in 486 coastal queries and zero in 81 dry control queries. The native flight camera reached both bounds in five inland and three coastal sweeps. These counts include several starting altitudes at each radial site.
- On the coast, moving 0.50 m north reduced walking clearance to 1.308 m. A neighbouring 0.863 m opening excluded the crouched character. Script, coordinate list, four shader hashes, executable hash and both readbacks identify the run. [Native probe](../../tools/tests/contact_columns.py)
- The walking controller replayed a standing jump against the 81 measured GPU columns. Coastal foot rise stopped at 0.664 m with the head at 13.871 m and the character landed on the same floor. The flat control reached 0.799 m. Releasing crouch inside raised the eye to 1.47936 m within the 1.47949 m clearance.

## October research notes

## 1. The conclusion and the plan

**In brief:**
- **A relief can only happen without being seen if it happens small on the screen.** Engines that add relief without jumping make it come into being at a few pixels: constant width triangles on the screen in Battlefield 3, pixel-fixed cut-outs in Nanite.
- **In our case, it is born at 56 to 100 pixels.** The mesh bears a shape only from 8 to grid cells, and a grid cell bears 7 to 13 pixels. Hence the cornice that arises in the last meters.
- **Our mesh cannot wear it earlier:** its tops slide, and a relief shorter than 8 grid cells shakes (measured, `log/spec-relief-reel.md`).
- **The recommended way: amplify the nearby grid cells.** Each nearby grid cell is re-cut into 8 × 8, in constant numbers. Only the cheap detail is evaluated there; complexplanet is not evaluated either. The relief is born at 8 under-grid cells, or 7 to 13 pixels.
- **The shape first:** a cornice is not a level line. It is a hard bed that advances above a soft bed dug, uneven along itself, cut by diaclases and ravines, buried under its scree. The section 4 gives the field, linked to the stratigraphic column.
- **Overlay family:** detail addition, the beds from 1 to 13 m, of zero average. The seats of the formations of 20 to 60 m remain a replacement, on `piste/parois-gradins`.

**Dismissed:**
- **The fixed-vertices quadtree, CDLOD:** stable, but variable cost; POC closed, 34 % of snapshots.
- **Competing binary trees, CBT:** a state kept from one frame to another, contrary to integral calculation at each frame.
- **Parallax only:** no silhouette, 0,8 to 1 ms.
- **The cornices drawn in light alone:** the felt effect.

**The plan, by stages:**
1. **The benchmark arrival, without touching the rendering.**
   - The same view, fixed camera, rendered with a mesh increasingly thin: `MYPLANETENGINE_FACE_FACTOR` from 2 to 0,125, by octaves, 33 rendered in a `MYPLANETENGINE_BATCH` launch.
   - Measurements: the change from one rendering to the next, its peak and its total, on six walls.
   - Witnesses: the build of the tag `piste/parois-gradins`, where relief of materials and grades were active and appeared; and the last tag that keeps them in the code, `jalon/28-vaisseau-habitacle`, with `MATERIAL_RELIEF` = 1 and `WALL_RELIEF` = 1; they are removed since the 2026-10-30. The benchmark must detect them clearly; otherwise it is not sensitive enough.
   - Done when: the today's reference and the two witnesses are encrypted, and the thresholds of the section 5 set. A Python script, no engine changes.
2. **The cornice field, for diagnosis.**
   - `MYPLANETENGINE_VIEW` = `ledge`: the retreat in gray, without geometry.
   - Judged by the photos `cible-*.jpg` and measured by the right segments of the quality benchmark.
   - Done when: no cornice crosses a wall of a line, and the user validates the shapes.
3. **The grid cells amplified, without relief.**
   - An instanced draw of a grid of 9 × 9 vertices by grid cell near, calculated in the vertex shader, on the current triangle. Nothing in memory.
   - A fixed range of grid cells around the nadir, the face and the first rings: a constant cost. The mesh slider no longer draws these grid cellss.
   - At the edge of the beach, the relief is extinguished and the sub-summits remain on the ridge of the neighboring grid cell: no slit.
   - Two cost settings: the range width, and the cut, 8 × 8 or 4 × 4. All the face in 8 × 8 would make 3 millions of vertices.
   - Made when: image identical to 1/255 near, cost measured at 3, 30 and 300 m.
4. **The vertical relief of the cornices** in the amplified grid cells, filtered to 8 sub-grid cells; light carries the rest, as did `Texture.carried` of the relief of the materials, removed.
   - Entered in `geometrie.md`; shut down by a setting, `CORNICE_RELIEF` = 0; camera floor raised from maximum amplitude.
   - Arrival, jitter, Quality and Downhill benchmarks.
5. **Retreat along the wall and overhangs:** the movement follows the smoothed normal of the wall, and extinguishes where it would fold the surface.
6. **The shadows:** contact shadows on the screen under the lips; from afar, the average darkening of the hollows, taken from the same field.
7. **Only if the jitter exceeds the criteria:** a proximity grid fixed on the planet, in nested and blended rings, in the manner of geometry clipmaps. The detail is captured in fixed points and does not shake at all.

## 2. Why our trials failed

**Three distinct problems, mixed in each test:** shape, filtering and arrival with stability. The plan separates them and measures each.

### The relief of materials in the mesh, disabled the 2026-10-23, removed the 2026-10-30

- **He was shaking.** A relief taken at the sliding vertices is re-sampled at each frame. The triangle error is about 5·A/n² for a wave of n grid cells (`log/pistes-glissement.md`).
  - Filtered to 2 grid cells: 0,17 with smoothing, against 0,04 without relief.
  - Filtered to 8 grid cells: 0,06. Again +50 %.
- **Non-linear decisions taken by vertex** made the relief jump from one neighbor to another: mixing by height, projection to the power 8, snow decided on the relief. Hence blades and needles.
- **He was coming up.** Filtered to 8 grid cells, it only carries the waves of more than 8 grid cells.
  - On the face, a grid cell is equal to altitude / 48; the shortest wave-bearing, altitude / 6.
  - A shape of 2 m wavelength is therefore born towards 12 m altitude: this is the cornice seen from 11 to 5 m.
  - On the screen, 8 grid cells make 56 to 100 pixels. It comes big.
- **The state of the art is the opposite:** CDLOD, clipmaps and Nanite take the detail in fixed points of the terrain, and make it come to a few pixels.

### The walls in steps, disabled on 2026-10-23, removed on 2026-10-30

- **The gradient is a non-linear function of `s`,** the altitude minus the offset of strata. Taken on the altitude interpolated between summits that slide, it amplifies their error of the slope of the cliff, three times that of the wall.
  - Net stands: 2,5 times more than jitter. Rounded on 16 grid cells: almost invisible.
- **A wall has only two or three vertices in height:** horizontal displacement in Outerra's way folded the surface, into black holes and saw tooth.
- **The noise of the ravines stretched from the anchor** (`WallRelief`), which jumps from 64 m: the pattern was re-cut in flight. `principes.md` keeps the rule.
- **The scale:** from beds of 10 to 60 m, above 13,5 m. This is a replacement for complexplanet, not an addition of detail.

### The cornices in the light, removed the 2026-10-24

- **Shape:** a `s` function alone draws level lines. Each counterstep becomes a stroke on the whole face, of equal strength. This is the rule "no structure of a uniform stroke" broken.
- **Filtering:** a counterstep thinner than the pixel, drawn in normal, gives a constant stroke width to the screen, at any distance: the felt.
  - From afar, a walk should not be seen as a line but as a statistic: average slope, roughness, shaded part. This is the principle of LEAN and LEADR, which filter relief into light without losing it.
- **Erasing by pixel size:** steps were erased according to `ds`, the step of `s` from one pixel to the next. They appeared and disappeared with distance, against the rule "a noise never fades according to the size of the pixel".
- **The parallax was the right transition technique:** the cornice had its depth as early as 11 m. But it cost 0,8 to 1 ms and drew the same bad shape.

### Our cornice field

**A backlash R(p), along the smoothed normal of the wall,** fixed on the planet grid, never relative to the anchor.

- **The stratum:** `s` = smoothed altitude − `StrataShift`, like the colors. Smoothed on some grid cells, like the height of the stands, not to amplify the jitter of the base.
- **Hardness ρ(s):** the hard and soft beds of the column, those of `PlaneDrop`. So the cornices fall on the color strips.
- **The profile of a benchmark:**
  - the hard one advances in almost vertical face, its lip rounded on 10 to 50 cm;
  - tender retreats into concave hollow, the deepest in the upper third, under the lip;
  - zero average on each benchmark: the average wall remains that of complexplanet, and the relief keeps its average height.
- **The presence along the wall,** a factor w(p) between 0 and 1, product of:
  - the lenses, `BedLenses`, already in place;
  - a noise along the layers, from 8 to 64 m: the strong cornice here, erased there;
  - blocks of diaclases, a Voronoi in the wall plane, from 2 to 8 m: some fallen blocks;
  - ravines: vertical stripes where w falls to 0, in V;
  - the burial under the scree, at the foot of the wall.
- **Amplitude:** a portion of the thickness of the hard bed, 0,2 to 0,4, capped at 2 or 3 m. Zero on slopes softer than the angle of scree.
- **The scale:** the beds from 1 to 13 m. The formations of 20 to 60 m remain color, or replacement on their experiment.
- **Colour follows the same field:** darker hollows, varnish runs under the lips, debris on the replat.
- **The rules of irregularity,** verifiable:
  - no cornice keeps the same advance on more than 5 to 10 times its thickness;
  - it thins on a few times its width, never net;
  - none of them crosses a wall with a stroke.
- **From far, the same field in statistics:** mean slope zero, its variance in roughness, its shaded part in darkening. Never a stroke, never erased by pixel.

### No benchmarks

1. **The benchmark of arrival, new.**
   - Fixed camera; `MYPLANETENGINE_FACE_FACTOR` = 2 × 2^(−k/8), k from 0 to 32: four octaves of mesh.
   - For each step, the relative change of the ground light, after a blur of 8 pixels, as the mutation of the quality benchmark.
   - **The jump:** the largest step on the middle step. **The mutation:** the sum of the steps. And a heat map.
2. **The benchmark of jitter,** with and without smoothing, on six positions:
   - cornice, `2182.0 31.16045 8.58814 1.9 -17.1` and `2181.5 31.16051 8.58812 2.3 -11.8`;
   - Very steep wall, `1391.1 -11.04542 50.06777 2.6 55.3`;
   - red rock, `586.6 -25.21899 135.73187 -0.2 92.0`;
   - mountain at 45°, `3756.3 -39.55694 12.77814 -13.1 -141.1`;
   - wall of wallpaper, `2828.4 -0.03727 118.14886 -9.7 176.8`;
   - wall level, `1758.2 0.00182 118.14986 -10.9 81.8`.
   - Climates have changed the 2026-10-24, not the relief: check that these walls are still rock.
3. **The quality benchmark:** mutation, straight segments, scale holes, spreading.
4. **The benchmark of descent:** the average altitude and the part of rock, from 800 to 8 km.
5. **The shape against the photos,** new in the quality benchmark:
   - on wall crops at 30, 100 and 300 m, the length of the dark almost horizontal segments, the hollows, in relation to the wall height;
   - the same measure on `cible-falaise-alcoves.jpg`, `cible-gres-zion.jpg`, `cible-basalte.jpg`.
6. **The cost,** calculation and rendering, at 3, 30 and 300 m.
7. **Flight:** `MYPLANETENGINE_FLIGHT` along one wall, for the bumps, and a `tools/tests/<date>.txt` file of approaches to 300, 100, 30, 10 and 3 m on five walls.
