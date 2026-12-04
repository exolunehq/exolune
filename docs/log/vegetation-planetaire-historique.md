# History of planetary vegetation tests

## 2026-12-04 · Wet tundra and opposite flanks

- Release x64 captured nine matched camera pairs per seed at 1,000 m, 150 m and 1.7 m above the surveyed ground. Each pair used the same date, solar direction and clear sky.
- GPU flight contacts along the prevailing wind place the two seed 0 stops at 3,109 m and 3,118 m on a 3,203 m ridge. The seed 1 stops are at 1,760 m and 1,762 m on a 1,894 m ridge. Ground elevations are metres above sea level.
- The northern wetland receives 1,123 mm of annual precipitation at 166 m. The southern wetland receives 1,388 mm at 79 m.
- Within 350 m of the windward ground cameras, the mean height of the existing woody plants was 68% of its original value on seed 0 and 56% on seed 1. The corresponding leeward samples retained 91% and 100% of their original height.
- Seventeen A frames matched the baseline executable pixel for pixel. Two pixels in the remaining frame differed by one 8-bit channel level.
- The source plant roots, ground-object IDs, model counts and counts at every mesh level matched across all 18 pairs. Both draw paths reported zero lost plant tiles or instances. A tuft submits 448 triangles. A woody or herb impostor submits two.

| Seed | Habitat | 1 km | 150 m | 1.7 m |
| --- | --- | ---: | ---: | ---: |
| 0 | Wet tundra | 2 | 0 | 3,526,208 |
| 0 | Leeward flank | 1,164 | 4,374 | 10,686,634 |
| 0 | Windward flank | 1,260 | 9,501 | 8,151,530 |
| 1 | Wet tundra | 0 | 2 | 10,633,730 |
| 1 | Leeward flank | 100 | 64 | 3,449,670 |
| 1 | Windward flank | 76 | 358 | 6,998,760 |

The table gives submitted vegetation triangles in either state. [Flight routes and controls](../recherche-biomes-et-rives.md#wet-tundra-and-opposite-mountain-flanks)

**2026-12-04 · Woodland violet flowering**

- The installed `flower_wood_violet/mesh.bin` has SHA-256 `9508e80026f5eba9bbe26523a07cc4fe42a236d2961ac0affe4cc0343e6c699e`. Its 738 triangles include 120 stem, 216 leaf, 360 petal and 42 flower-centre triangles. Every triangle belongs to a single organ band.
- The runtime rosette and the common cooker agreed on all 27,648 coverage samples across twelve independent views of the installed mesh. A separate occlusion test recovered a green leaf entirely behind an open flower and checked its depth and lighting.
- All 40 before/after pairs matched sorted placement records, mesh and distant instance counts, triangle counts per model and LOD, and tuft counts. All queues reported zero overflow. The two close sites submitted 294,790 and 369,865 plant triangles in both June and December.
- The northern December crop lost all 3,460 violet-coloured pixels. The southern June crop lost all 1,197. The summer images at both sites and the 125 m overflight in both months matched the preceding renderer pixel for pixel. Only the violet source gained texture storage, 31,456,800 bytes for its dormant projection.
- Native frames, the preceding release and the comparison are in `G:/ExoluneAssets/floraison-sous-bois-2026-12-04/`. [Flight route](../../tools/tests/2026-12-04-floraison-violettes.txt)

**2026-12-04 · Winter understory**

- Compared the ordinary Release renderer with the preceding executable on seed 1 at fixed camera and sun positions. The 28 pairs include six plant-albedo views.
- Sorted source records, per-model instance counts, mesh LOD counts, submitted plant triangles and tuft counts matched in every pair. All queues reported zero overflow.
- In the northern hazel clearing, green pixels occupied 46.9% of the foreground window before the change and 5.5% afterwards in December. In the southern understory they occupied 28.1% and 20.2% in June. The window covers 11–89% of image width and 32–93% of height. The screen-space green test uses G > 1.065 R, G > 1.21 B and R + G + B > 45 in 8-bit RGB.
- Thirteen of fourteen local-summer pairs matched exactly. The 125 m summer view differed at two of 518,400 pixels. The winter view above the northern heath contained 36 willow and 15 juniper impostors, with zero trees.
- The release captures and measurements are in `E:/ExoluneAssets/arbustes-hiver-2026-12-04`. [Flight route](../../tools/tests/2026-12-04-arbustes-hiver.txt)

**2026-12-04 · Aligned marks in the dryland canopy**

- The seed 1 witness is at −24.035635°, 84.755126°, looking north from 2,317.9 m above sea level on 16 April. Disabling the former stand transport removed the rows at the same camera and sun.
- The previous map placed one opening inside every 128 m maquis cell and one grove inside every 256 m monsoon cell. Their supports repeatedly stopped at the cell edges.
- Two independent oblique spline fields redistribute the existing roots. The grove uses their forward compression. The inverse opens gaps in maquis. Each field fades over its own projected scale.
- A shader check sampled 2,097,152 positions over three chart orientations and two pixel footprints. The old 128 m row phase explained 7.53–7.72% of dryland density variance at full resolution. It explained less than 0.01% with the new distribution. The maximum measured forward/inverse closure error was 0.57 mm.
- Eighteen paired native captures covered fourteen camera poses on seeds 0 and 1, including four comparisons in ordinary gameplay. Every pair matched the root identifiers, source models, counts per LOD and vegetation triangle totals. Both humid forest controls matched pixel for pixel.
- At 12 m the maquis retained 74,237 woody and ground-plant triangles and 11,471,488 grass triangles. The monsoon stand retained 171,924 and 10,751,552 respectively. All eighteen pairs recorded zero floating plants and zero queue overflow.
- At the high-altitude witness, mean RGB in the same foreground window changed by less than 0.2 of one 8-bit level per channel. Native frames, the original shader and the comparison are in `E:/ExoluneAssets/maquis-sans-quadrillage-2026-12-04`. [Flight route](../../tools/tests/2026-12-04-trouees-sans-trame.txt)

**2026-12-04 · Vegetation across viewing distances**

- Seed 1 repeats the reported April massif at 1,950, 1,334 and 740 m above terrain, then continues to 240 m. The date, camera and sun are fixed within each A/B pair.
- The first optical pass underlit the canopy. Its light reader assumed interleaved file channels. The final implementation consumes the same decoded, premultiplied RGBA light planes as the rendered impostors.
- An intermediate capture flattened the distant hills. The final shader keeps slope exposure and filtered crown relief around the bank-derived mean.
- Vegetation-only tests substitute terrain for explicit trees, shrubs and ground plants while leaving grass ribbons available. The colour measurement filters in linear light with a 12-pixel Gaussian at 960 × 540 and reports mean CIE76 difference inside a fixed 760 × 330 ground window.
- Mean filtered differences for the April massif at 1,950, 1,334, 740 and 240 m were 0.10, 0.40, 2.63 and 15.75 in A. B measured 0.06, 0.15, 0.66 and 4.86 at the same poses.
- Winter forest at 210 m measured 4.65 in A and 2.80 in B. The maquis at 80 m measured 4.45 and 1.74. The June clearing at 12 m measured 6.77 and 6.23.
- Grassland tests follow the same 8 × 8 m ground patch at 12, 25, 55 and 120 m on seed 0. The 12–120 m colour difference fell from 10.25 to 5.79 in the wet meadow and from 11.48 to 5.56 in the steppe. At 120 m the ribbon counters were zero.
- Sixteen paired views on seeds 0 and 1 matched root positions, root identifiers, per-model draw counts, per-LOD triangles and tuft triangle counts. All foliage queues recorded zero overflow.
- On the RTX 4070 Ti the median increase across the eleven seed 1 capture poses was 0.53 ms per GPU frame at 960 × 540. The three capture samples per pose give a local timing indication.
- Native frames and the dated source snapshot are under `E:/ExoluneAssets/raccord-vegetation-2026-12-04`.

**2026-12-04 · Seasonal tree foliage**

- Five seed 1 cameras were rendered in June and December at fixed sunlight. Each date was rendered twice with annual or seasonal crowns and the same seasonal grass. The selected source identities, model and LOD counts, proxy counts and grass triangles matched in all ten A/B pairs. Detailed vegetation submitted 108,941 triangles in the northern savanna, 211,970 in the temperate stand, 91,437 in the southern savanna, 43,510 in the maquis and 134,281 over the forest. Counts include both triangles of each visible proxy.
- Root identities and source models also matched across the dates. Four stored root positions differed by at most 0.062 mm across months in both A and B. These rounding differences predate seasonal crowns.
- In the 960 × 540 material images, the upper birch silhouette occupied 4,666 pixels in June and 786 in December inside the sky crop (403,145)–(566,286). The southern acacia occupied 11,520 pixels in June and 47,610 in December inside (316,54)–(672,286). These are projected branch and leaf pixels above RGB channel value 12. The olive crown crop had no pixels with a greater than five-code A/B difference at either date. The exposed dry acacia still shows the blunt ends of a few existing branches.
- Native captures, crops, per-model triangle counts and the interactive flight log are in `E:/ExoluneAssets/feuillage-saisonnier-2026-12-04/`. The public route uses orbital sunlight. [Flight route](../../tools/tests/2026-12-04-feuillage-juin-decembre.txt)

**2026-12-04 · Formation boundaries and the grass year**

- The first structural trial used the magnitude of the warm-half rainfall anomaly. It shortened an established summer-dry maquis as if its trees were growing in open savanna. The median height ratio at the second maquis was 0.772. The revised tropical recruitment requires rain in the warm half-year.
- Matching native seed 1 views isolate tree structure at 95–100 m and grass pigment at 8 m. The date comparison uses a fixed solar direction in each hemisphere. A second set uses the actual solar declination for the flight.
- In the USGS pair, the foreground green-minus-red channel difference has the opposite sign in wet and dry grass. The seed 1 grass views reproduce this reversal under constant light. The photographs serve as a qualitative hue reference because the exposures differ. [USGS Senegal field photographs](https://www.usgs.gov/media/images/dry-versus-wet-season-a-tree-savanna-area-north-central-senegal)
- The calendar test covers all 365 dates, month-end clamping and 25 combinations of hemisphere and rain concentration. Integrated rain matches the annual total in every combination. The orbital solar latitudes on June 15 and December 16 are +23.36° and −23.39°.
- In the two savannas, the projected crown areas summed over nearby trees fell by 13.1% and 25.8%. The seasonal forest retained its 90% median cover. The lowest third of its nearby trees measured 58% of their original height in the median. In the two temperate basins, birch reached 75.2% of the tree population at one stop and oaks reached 79.5% at the other.
- The two maquis stops retain the model, height and identity of all 5,437 and 3,052 plants. The density of the most crowded tenth fell by 19% and 9%. Over exposed ground, the fixed edge contrast changed from −15.0 to +2.0 and from −8.0 to −3.6 levels on the 0–255 scale. The full view of the second site still shows its shrub border.
- At 8 m, each matched date and lighting control emitted 2,307,776 grass blades in the northern savanna and 2,407,383 in the southern one. The corresponding grass geometry had 9,755,648 and 10,172,736 triangles.
- Native frames, the original source and release snapshot, model budget checks and camera coordinates are held in `E:/ExoluneAssets/diversite-formations-2026-12-04/`. [Flight route](../../tools/tests/2026-12-04-formations-et-saisons.txt)

**2026-12-04 · Shingle seen from the coastal path**

- The reported seed 0 cove was reproduced at 1.7 m above the path and 18.0 m above sea level. The route also visits the deposit at walking height, a wooded coast, a 65 m flyover, light sand, volcanic sand and a river bar.
- At 1280 × 720, the cove contains 79,485 interior pixels in the original dry shingle mask. The fine luminance contrast was 11.65/255 in the previous relief. The first sorting pass reached 5.33/255 and made part of the beach look smooth. Retaining metre-scale gravel and more of the larger stones gave 8.29/255 in the final build. The broader contrast rose from 3.71 to 3.96/255.
- Fine contrast is the RMS difference from a 1.35-pixel Gaussian mean. The broader measure uses the 3–12 pixel band. Both means use only the shingle mask. At walking height, the fine contrast was 13.31/255 before and 12.34/255 after. Retaining scanned grain in the fill reduced nearly flat foreground patches from 1.04% in the intermediate pass to 0.03% in the final pass (5 × 5 pixel standard deviation below 2/255). Native vertex heights ranged from −2.55 to +4.90 cm in the foreground on the first coast and −0.63 to +1.41 cm on the wooded coast.
- All nine paired views retained identical terrain and grass triangle counts, woody draw counts by model and LOD, stone and tuft records and woody roots. The two sand controls and the river matched pixel for pixel. In the 1280 × 720 cove view, median terrain draw time from the three captured frames was 10.91 ms before and 11.36 ms after.
- The paired frames, comparison sheet and shader fingerprints are in `E:/ExoluneAssets/galets-tri-2026-12-04/`. [Flight route](../../tools/tests/2026-12-04-tri-galets.txt)

**2026-12-04 · Maquis openings and monsoon groves**

- Seed 1 has two independent maquis sites at 682 and 698 mm annual rain. They receive 2.9% and 5.3% in the warm half-year. The monsoon sites receive 742 and 759 mm, with 98.7% and 98.4% falling in that half-year.
- Four 100 × 200 m ground plots were fixed in the native reference views at 100 m clearance. For trees at least 7 m tall, the largest empty radius in the two maquis plots grew from 19.0 to 23.7 m and from 20.5 to 24.7 m.
- Across 13.8 ha at each monsoon site, the same trees averaged 1.28 to 1.75 and 1.87 to 2.06 neighbours within 15 m. The smaller second plot showed the opposite local tendency. A grove occupies only part of a landscape.
- The eight seed 1 views supplied 31,269 plant records across the captures. The compared layouts submitted the same species roles, counts and mesh LODs in every view. The humid and cool control scenes kept every root. The two seed 0 views also matched their original triangle budgets.
- The initial optical treatment made a dark band visible around clearings in the first maquis view. Three fixed foreground ground patches measured a 60.5/255 difference in the diffuse forest-light diagnostic. The unresolved-share correction reduced it to 2.0/255. In the colour image the same edge darkened its surroundings by 15.4/255 after correction, compared with 22.7/255 initially. Some clearing edges remain regular in flight.
- Source frames, root lists and comparison scripts are in `E:/ExoluneAssets/trouees-bosquets-2026-12-04/`. [Flight route](../../tools/tests/2026-12-04-trouees-bosquets.txt)

**2026-12-04 · Shingle material control**

- The first coastal sediment trial used the installed cobble scan for colour, roughness and lighting normals. Its foreground bank had a smooth geometric silhouette. The `galets-a` review pose retains this surface for comparison with the resolved stone bed.
- At 960 × 540 the signed vertex-height diagnostic measured −4.08 to +3.96 cm in the foreground on the first coast. The independent coast measured −1.45 to +1.61 cm. The two sands, river control and 65 m flight matched pixel for pixel in the paired normal views.
- The first mesh-only pass produced a mean absolute foreground channel difference of 0.17/255 at 9 m. Reprojecting the residual height raised it to 3.86/255 at the same pose. The paired captures retained the terrain index counts, stone and tuft records, plant roots and LOD budgets at all nine stops. [Review route](../../tools/tests/2026-12-04-galets-en-relief.txt)

**2026-12-03 · Active beach on a two-sided sandy point**

- The original habitat admitted 3,017 tufts, 117 shrubs and ten other grass plants on the foreground point at 18.5 m. The 960 × 540 region contains the sand and surrounding water below row 190. Native instance centres were projected into the fixed frame. Gravel, wrack and foam are outside the plant counts.
- On the first revision the lagoon side had zero roots. The seaward sample still had 61 tufts, and the central sample had 28. A fixed shoreline-scale terrain transect removed the remaining candidates on the low sand scarp.
- The final paired captures have zero roots in the whole foreground at 18.5 m. At 62 m the cropped point falls from 337 tufts and 33 shrubs to zero. On the independent upper dune, 366 of 385 tufts use the dry pioneer shapes. The stable backdune sample retains 101 woody plants.
- At the same screen size the gravel bar, wooded bank and inland meadow match pixel for pixel. Each tuft still uses 448 triangles. All eight normal stops retain the same 91 model roles, LOD triangle tables and queue capacities.
- At the original 1280 × 720 resolution A reproduces the former release capture pixel for pixel. The foreground falls from 4,008 tufts, 118 shrubs and ten other grass plants to zero. The same point stays bare at 62 m. On the separate dune the upper sand band retains 395 dry tussocks and the stable backdune retains 214 woody roots.
- Raw native views, projected-root polygons and the compared frames are under `E:/ExoluneAssets/plage-active-2026-12-03/`. [Flight route](../../tools/tests/2026-12-03-plage-active.txt)

## **First beach and riverbank prototype**


- The sea's existing wave exposure and width-limited swash and berm heights govern the sandy shore. Open offshore water retains a minimum swash height on nearly level sand. Ordinary tuft candidates give way to dry tussocks in discontinuous pioneer patches. Woody roots recover farther up the beach.
- Each river reach measures its bank surface above its own stage and the lateral distance beyond the wet channel. Its existing displacement across the valley biases the deposit towards the valley-facing side of a bend. A low slope and a mobile surface expose sediment. Raised or steep banks retain rooted vegetation and overhanging crowns.
- The ground material, canopy, forest tiles and water reflections read the same habitat. Rock, fallen wood, submerged beds, waves and terrain retain their own placement or shape.
- On a fully exposed level beach the prototype uses a 0.85 m wash height and a 2.25 m berm height. Established cover recovers between 1.15 and 2.7 local berm heights. The existing patch field selects a 7–36% share of the old tuft candidates on the pioneer sand before the wash taper.
- The mobile belt reaches 2–40 m beyond the wet channel, scaled by the reach's half-width and bend. Relative bank height, slope and rock cover narrow the exposed sediment. These settings approximate disturbance for the flight review.
- The terrain vertex and screen-relief work record each carry one additional float. The plant ground cache uses a spare word per entry. Inland tiles reuse their three existing terrain probes. Gentle, low woody tiles test for actual salt water in up to four directions at the beach's 120 m width limit. Each tile caches that evidence for all its candidate roots. Near gravel samples the existing scree material in the ground pass.
- Both flight modes use the current plant bank, grass meshes and LOD budgets. F12 switches the rule at the current pose. [Flight route](../../tools/tests/2026-12-03-plages-et-berges.txt)

**Seed 0 flight review**

| Stop | Grass triangles before | Grass triangles with habitats |
|---|---:|---:|
| F1, exposed beach | 8,792,896 | 3,355,520 |
| F3, gravel bar | 6,559,616 | 1,646,848 |
| F4, wooded bank | 6,698,944 | 6,043,520 |
| F6, flat sandy coast | 5,107,648 | 158,144 |
| F7, inland meadow | 11,157,440 | 11,157,440 |

- The paired 1024 × 576 native captures share camera pose, sun and weather. Each tuft uses 448 triangles. All seven flight stops report the same model LOD triangle tables and queue capacities across A/B.
- At F3 the camera stands above dry gravel 4.7 m from the channel edge, with a modelled sediment mobility of 0.960. The dry wooded ground at F4 lies 11.5 m from its channel edge, with mobility 0.005. Both are sampled from the native terrain under the camera.
- The F7 image matches pixel for pixel. The live F12 round trip returns to B at the same camera pose. Paired captures, counts and the flight control record are in `E:/ExoluneAssets/rives-2026-12-03/`.

**2026-12-03 · Forest light and stand-cache review**

- Compared four native poses against `piste/2026-12-03-forets-base` with the same 91-role bank, sun, 1280 × 720 resolution and capture frame 82 on an RTX 4070 Ti.

| Flight view | Individual impostors, before → after | Foliage draw, ms | Whole frame, ms |
|---|---:|---:|---:|
| F1 grass at eye level | 29,848 → 29,848 | 0.75 → 0.75 | 10.77 → 11.76 |
| F4 temperate forest edge | 108,285 → 78,898 | 3.71 → 3.08 | 12.37 → 11.52 |
| F5 open boreal overflight | 14,580 → 14,580 | 0.32 → 0.54 | 14.70 → 15.21 |
| F7 open savanna | 208 → 208 | 0.12 → 0.10 | 16.04 → 15.73 |

- Each timing comes from a single stationary frame. The forest-edge view kept 1,071 mesh instances. Each of its two Hi-Z passes launched 1,234 groups, down from a fixed 24,576.
- The two diagnostic captures use the same horizontal position at 120 m and 362 m above terrain, with different suns. All 16,384 ground elevations and four-layer records match bit for bit. Both include 13,189 occupied columns.
- Independent readback caught an uninitialized shared relief-gradient table in the first cache shader. The paired-capture test now rejects that version.
- The raw images, GPU counts and column dumps are under `E:/ExoluneAssets/forets-2026-12-03/` in `avant`, `valide` and `diagnostic-valide`. [Flight route](../../tools/tests/2026-12-03-forets.txt)

**2026-11-20 · Sliding terrain and the placement prefilter**

- The former light pass estimated a tile's habitat from the drawn terrain. It dropped tiles and capped individual plant admission with that estimate. Turning in place changed the estimate and made otherwise visible trees disappear.
- Removing the estimated cap recovered the tracked trees in the tropical and steep forests. Replacing only the terrain estimate with exact ground still left the loose bound expensive on steep ground. The current placement caches only confirmed empty tiles. [Placement stability](../vegetation-planetaire.md#placement-stability-2026-11-20)

**2026-11-03 · Superseded impostor-light investigation**

**The lighting of the impostors (2026-10-29):**
- **The defect seen in flight:** at the relay, a dark tree lit up by becoming mesh. Pre-optimization: `242d0f7` and the 8 round give the same still image.
- **The cause, the normal:** the impostor mixes four cooked views and its mips. The average of the normals of different sheets, renormalized, turns to the camera. The impostor lit up like a card facing the eye: dark in backlight and under a high sun in front, clear sun in the back.
- **What is not for nothing,** tested one term at a time: specular, occlusion, normal maps, transmission, pre-calculated visibilities, covered by the canopy.
- **Light correction:** the length of the mean normal is the consistency k of the leaves. The direct, the backlight and the term sol/ciel take the hope on these leaves: E[max(0, x)] = E[x]/2 + E|x|/2; E[x] follows the normal mean, E|x| goes from 1/2, scattered leaves, to |x|, a single leaf.
- **Where:** `OutputVolume`, and `Light` for pins without pre-calculated visibilities, under `PLANET_FOLIAGE_IMPOSTOR`. The shaders of the meshes compile to the bit as before.
- **Color correction:** `tools/foliage/bake.py` averaged its four sub-sample in sRGB; it averages them linearly. luminance of impostors: hardwood +8,6 %, pine +1,9 %, shrubs +1 %.
- **Recurated** by `python tools/foliage/bake.py --impostor-only --out assets/foliage/climate_shrubs_v2 <modèles>`, the complete list in `lancement.md`: normal, alpha and bit-identical headers. The `.bin` are not versioned; the previous ones are in `x64/vegetation_eclairage/imposteurs_avant/`.
- **Measurement:** luminance of the same plants, mesh against impostor alone. On the ground, plants more 300 pixels, 4 places, 5 suns and a place under the cumulus. At the relay, at 25 m from the ground, the farthest quarter of the meshes.

| Report mesh / impostor | Before | Colour only | color and light |
|---|---|---|---|
| On the ground, whole image | 0,82 to 1,30; 13 % on average | 0,79 to 1,24; 11 % | 0,87 to 1,15; 7 % |
| On the ground, crowns | 0,89 to 1,47; 18 % | 0,80 to 1,33; 12 % | 0,88 to 1,21; 9 % |
| On the relay | 0,86 to 2,05; 21 % | 0,77 to 1,90; 16 % | 0,86 to 1,74; 13 % |

- **What remains:** the mesh remains lighter from 4 to 26 % under a high front or rasing sun, darker from 10 to 14 % sun in the back. The worst at the relay, 1,74, is the backlit edge, where a large nearby tree dominates the measure. Cause not found.
- **Cost:** few operations per pixel of impostor, not measured at benchmark.
- **In flight:** `tools/tests/2026-10-29-imposteurs-eclairage.txt`, to be judged. Images and measurements: `x64/vegetation_eclairage/`.


**2026-11-02 · Replaced catalogue limits**
- The runtime exposed one conifer and one broadleaf model across all tree climates.
- Twelve shrubs supplied two randomly interleaved architectures per climatic family.
- Fourteen models shared six queues, seven SRV per model and a 1,056-byte command/count buffer.
- Foliage was static; no tall-grass or flower catalogue complemented the ground tufts.
- The diverse catalogue replaces those limits with twenty-nine models, spatial communities and near-ground wind.
- The original catalogue remains a supported fallback; current scope and checks are in `../spec-diversite-vegetale.md`.

**2026-10-27: first variants in flight.**
- The volume hybrid is considered too expensive and unconvincing at intermediate distance by the user.
- Pure impostors remain images at any distance; their enlargement becomes visible when approaching.
- The `hybrid-impostor` variant adds the close mesh with the same relay as the volume hybrid.
- No benchmark or automatic capture is launched before these flights, at the user's request.

**2026-10-27: flashing with a still camera.**
- The first placement retained first-come first-served per atomic append up to 65 536 plants per list.
- The renderer still imposed a limit of 65 536 per species and representation, after gathering the lists.
- In the title of the application during the flight, the placement announces 87 395 distant plants, beyond its capacity.
- The render also announces 1 134 overruns in the queue of hardwoods impostors.
- These truncations can change the plants retained according to the order of the waves GPU, even without camera movement.
- The opacity mask already uses the pixel and the stable seed of the plant; no frame number is involved.
- The correction replaces saturating selections with deterministic compaction and sizes downstream queues for source list union.
- The values are from the existing title of the application; they do not constitute a performance benchmark.

**2026-10-27: photo models, rectangles and material filtering.**
- The first fitting uses the young spruce and Poly Haven jacaranda, even in adult forests.
- The user finds the connection and range satisfactory, but the models are too photorealistic and detailed.
- A first optimization keeps these models to isolate the projected rectangles and textures filtered by the hardware.
- The direction chosen then is semi-realistic stylized: natural forms, foliage in masses and simplified details.
- Photo models remain selectable by `-Models photo`; they are no longer the default of the launcher.

**2026-10-27: full bundles test, rejected.**
- `tools/foliage/stylise.py` builds a hardwood of 9 720 triangles and a conifer of 8 174 triangles.
- The foliage uses lobed opaque volumes, soft colors and smoothed normals, without individual leaves.
- The user sees balls and judges this simplification excessive.
- The target is specified: realistic AAA game trees, credible leaves and twigs; the masses consist of detailed foliage.
- `-Models stylized` retains this try; it is no longer the launcher's default.
- The decrease in the number of triangles is not a visual validation or a measure of gain of FPS.

**Current condition:** `../vegetation-planetaire.md`.

**2026-10-27: pointillism on the ground and full bushes.**
- The user's screenshot shows a deciduous tree with trunk and contours disintegrating in spots, in front of the old bushes in masses.
- View: `364.2 10.37168 -119.46971 1.1 89.2`; the title of the capture announces 56 FPS, without constituting a benchmark.
- The impostors 128² participated up to 512 pixels of theoretical height, with opacity and stochastic relays.
- The nearby meshes read atlases to the buffer, without mipmaps; bushes remained in the old renderer.
- The fix adds an earlier relay per plant, a stable alpha test, the mipmaps and a real bush model.
- No automatic measurement or capture preceded this new flight, at the request of the user.

**2026-10-27: volume of deciduous trees and shrubs.**
- The following application allows off-screen iterations compared to forest photos, without aiming at their photographic reproduction.
- The boreal serves as a witness; the lack of leaves and wire patterns are mainly found in deciduous trees and shrubs.
- Two structure and light references were examined: [Parkhill, Jim Champion](https://commons.wikimedia.org/wiki/File:Broadleafed_woodland_in_summer,_Parkhill,_New_Forest_-_geograph.org.uk_-_210761.jpg) and [A woodland edge, Evelyn Simak](https://commons.wikimedia.org/wiki/File:A_woodland_edge_-_geograph.org.uk_-_1348876.jpg), under [CC BY-SA 2.0](https://creativecommons.org/licenses/by-sa/2.0/). The local originals and their footprints are under `x64/ForetVolumeComparaisons/references/`.
- Criteria used: hierarchical bouquets, foliage oriented in several planes, shaded hearts, illuminated ends, irregular piercings; small details alone do not give volume.
- The pre-calculated occlusion approach is based on [Unity, Book of Dead](https://unity.com/blog/industry/book-of-the-dead-quixel-wind-scene-building-and-content-optimization-tricks); the local orientation of normals on [SpeedTree, Card generator](https://docs9.speedtree.com/modeler/doku.php?id=card_generator). This project does not use Unity or SpeedTree.
- series 1: source models and original lighting, then more bundles supplied to identical lighting (`volume_0`). The crowns fill up, but the plans remain legible.
- series 2: same geometry with self-shading forces 0,65 and 1. Maximum strength darkens the hearts further; 0,65 keeps more readability.
- series 3: foliar normals with local anchorage, 0,65 strength. Geometry and visibility identical to series 2; modeling progresses without additional triangles.
- These series cover eight views on four biomes and two suns; all six accounts are identical and zero overruns in each view.
- The first measurements GPU share the map with another application: they do not allow to conclude a gain or a regression of FPS.
- The black undergrowth also reveals a pre-existing error: the luminous cover adds trees and shrubs, sometimes beyond 1. Transmission composition corrects this rule for the ground and its objects.
- The benchmark quality then triggers a GPU block on its first site. The compiled shader reads the visibility buffer even without sidecar; its neutral buffer of 24 bytes does not cover the vertexes. A full buffer corrects access; the target view is captured again.
- Intermediate steps, their executables and assets are frozen and hashed in `x64/ForetVolumeComparaisons/`.
- The 60 orthographic views of the bake gain on average 24,7 % of coverage for the deciduous and 33,0 % for the shrub, at the same radius and at the 0,5 alpha threshold. It measures the silhouettes of the models, not the planetary cover or performance.
- The final version composes the soil cover by union; the undergrowth soil becomes readable again in the comparative views.
- Optimisation retained: normal color and alpha rejection readings, depth and visibility. Eight identical captures bit-by-bit avant/après; median of the vegetation pattern 9,34 → 7,43 ms and p95 30,26 → 26,73 ms on this series of 192 images, without independent repetitions. Overall times remain variable; no FPS gain guaranteed.
- Rejected variant: ignore views of exactly zero weight. All eight images remain identical, but six views out of eight slow down slightly; overall benefit not established. The retained shader only keeps the early transparent rejection.
- The repaired quality reference ends the 24 sites without blocking GPU. It already exceeds fourteen p95 thresholds of the canon condensed at 30 sites; these deviations cannot be attributed to the final variant. The matched comparison uses these same 24 sites.
- The candidate V1 also completes the 24 sites without loss GPU, but fails at three thresholds: éboulis/50 m, gap +53,48 % and repeat +14,67 % on four crops; sol/200 m, gap +19,68 % on 125 crops. Report: `x64/ForetVolumeComparaisons/qualite_finale/comparaison_p95.json`.
- The coordinates of the crops are matched exactly. Images labeled scree contain a canopy; those on the ground at 200 m contain tiny plant silhouettes. The CPU analysis shows that foliage dominates the differences, without proving a zero contribution of shadows.
- Diagnostic views reject planetary vegetation, while color draws it; the crop label does not mean that all of its visible pixels are from the ground. The benchmark and its threshold remain unchanged; the candidate is not declared validated.
- Targeted assignment: source models, force 0, ground and objects with corrected union. The four scree crops maintain the p95 gap at 1,49814, against 1,49811 in reference and 2,29934 with the candidate. On the 60 soil crops of the only 23–24 sites: 2,11036, against 2,10876 and 2,75590. The union alone explains very little of these differences; the new models and their lighting remain associated in this diagnosis. Report: `x64/ForetVolumeComparaisons/attribution_union/rapport.json`.

**2026-10-27: comparisons of the milestone 24, released from the spec 2026-10-30.**
- `tools/banc_foret_volume.py` and `tools/foliage/foret_volume_vues.json` fixed eight views of four biomes and two suns. Removed the 2026-10-30: they targeted the single bush `game_shrub` and adjustable self-shading force.
- Hidden captures, same cameras, shaders and hashed assets; 8 heat images then 24 measures GPU per view.
- The photos serve as references of structure and light; they are not scenes set for a pixel-by-pixel metric.
- Reports, captures, and logs are kept in `x64/ForetVolumeComparaisons/`.
- The first series share the GPU with another application; their times show no gain from FPS.
- On the matched series after repair, optimization alone gives a median vegetation pattern of 9,34 to 7,43 ms, with eight identical images bit by bit; the overall times remain variable.
- Compared to the source models, the final cost increases especially in the middle of temperate and tropical forests; this work does not constitute a validation at 60 FPS.
- Rendering buffers are changed from 229,49 to 250,62 MiB on this comparison; instance queues and temporary memory excluded.
- The benchmark quality accepts `--batch-suns --from-sites <rapport détaillé>` to reproduce the sites and their sun in a single hidden process.
- The condensed report `tools/banc_qualite_reference.json` is used for `--before`, not `--from-sites`.
- The two paired passes end the same 24 sites without GPU loss; the binaries and assets remain identical to their starting footprints.
- The quality criterion fails on 3 p95 on 59: scale hole of scree at 50 m (+53,48 %, 4 crops), repetition of the same crops (+14,67 %) and scale hole of the ground at 200 m (+19,68 %, 125 crops).
- These crops contain vegetation in the color view, while diagnostic views reject it; therefore, their material name does not isolate the actual visible soil. Measurements are retained, without changing the metric.
- The canonical at 30 sites has fourteen overruns in the reference to 24 sites as in the candidate; the different locations do not allow attributing the cause to this iteration.
- The version is accepted as is by user decision, with these known deviations; the automatic threshold remains unmet. Details: `x64/ForetVolumeComparaisons/qualite_finale/comparaison_p95.json`.

**2026-10-30: the modes, models and launcher removed from the engine.**
- **Removed by commit `3a4508a`;** they remain in the `piste/vegetation-relais-fondu` tag. The game foliage remains alone, active by default.
- **Removed representations:** `hybrid`, volume 64³ at a distance and mesh at a close; `volume`, volumes alone, to isolate their behavior; `impostor`, impostors alone, to compare cost. The volumes used the projection of the eight corners of their box. Both hybrid variants shared the same per plant choice.
- **Retired models:** `-Models photo` kept the imported young fir and jacaranda for comparison; `-Models stylized`, the full crown test. Their trees kept the historical complementary mask at 384–512 pixels, and their impostors stochastic alpha. The bush used the same renderer in all three model sets.
- **Without a catalog,** the Searsia Lucida remained the unique shrub; `-Assets assets/foliage/volume_look_normals` found it. The catalog is now required.
- **The meshes** bilinear folding read raw atlases, loaded on GPU for itself; the active path was already filtering through the hardware.
- **The self-shading force** was set by `MYPLANETENGINE_FOLIAGE_VOLUME`, from 0 to 1; 0 returned the historical lighting for the same geometry.
- **The withdrawn launch:**

```powershell
./tools/lance_planet_foliage.ps1 -Mode hybrid-impostor -Models game
```

- Current executable: `x64/FoliageShrubs/MyPlanetEngine.exe`; previous one remains under `x64/FoliagePlanet/`.
- The launcher uses `tools/lance.ps1` and starts near the reported view, at 1,6 m from the ground; the truncated capture course is assumed to be −115°.
- `-Position` accepts five values: absolute altitude, latitude, longitude, inclination and heading, to resume a flight.
- `-Sun` accepts the latitude and longitude of the sun; default is `20 120`.
- `MYPLANETENGINE_PLANET_FOLIAGE` activates the connection; without this variable, the usual vegetation remains used.
- Isolated prototype and planetary mode cannot be activated together.
- `-Mode hybrid-impostor` is the default launcher; `-Mode hybrid` keeps the relay to volumes.
- `-Mode volume` and `-Mode impostor` remain pure representations, including close-up.
- `-Models game` is the launcher's default; `-Models photo` retrieves the shafts from the previous prototype.
- `-Assets` explicitly chooses the folder of the three species; the engine does not look for a variant in its subfolders.
- `-Volume` chooses the auto-shading strength; it is also shown in the title and statistics.
- `MYPLANETENGINE_PLANET_FOLIAGE_MODELS=game` chooses new models; absent, this variable keeps photo models.
- The pallets `2026-10-27-vegetation-volume.txt` and `2026-10-27-vegetation-planetaire.txt` remain available by `-Tests`.
- The title indicates the set of models, the FPS, the GPU times and the meshes accounts and proxies.
- **The tools removed with them:** `tools/foliage/telecharge.ps1` and `sources.json`, which downloaded the photo models; `tools/foliage/stylise.py`, which built the stylized; the import of the photo models of `tools/foliage/importe.py`.

## **2026-12-03 · Dryland crown baseline**

- **Regional composition.** At a community field value of zero, the branch used for 88% of local selections draws from the third and fourth of the five ordered slots. The field spans 512–2,048 m and every region uses the same slot order. Give each climate-compatible region a persistent choice of dominant folders, then let the existing stand field mix neighbouring stands. Test two distant basins of comparable climate before broadening that change. [Current selector](../MyPlanetEngine/PlantCommunity.hlsli)
- **Tree composition still repeats.** At 100 m in the annual-cover control, acacia and the two bushwillow forms account for 2,187 of 2,433 classified tree instances in the winter-rain view and 659 of 660 in the monsoon view. The humid forest instead selects 30,975 kapoks and 10,369 palms. These are native mesh and impostor counts over each view. The next woody trial should select from distinct source folders, separate mild winter-rain woodland from summer-rain savanna, and compare the seven mesh LOD costs before reassigning a crown. For example, L0 contains 17,574 triangles for acacia, 22,262 for dryland olive and 15,552 for birch in the installed bank. [Installed model selection](../MyPlanetEngine/PlantCommunity.hlsli) · [LOD count export](../MyPlanetEngine/PlanetFoliage.cpp)

## **2026-12-04 · In-flight crowns, river sections and marine sediment**

- The crown comparison uses ten paired seed-zero views. It retains all 68,679 source placements across the views and the exact grass triangle counts at every stop. Each pair uses the same camera, sun, weather and installed bank.
- At 100 m the winter-rain site has 2,167 olive forms among 2,178 dryland trees. The summer-rain savanna has 321 acacias and 337 bushwillows among 658 dryland trees. Submitted plant mesh and impostor triangles change from 24,877 to 24,463 and from 3,806 to 3,738 respectively. The humid forest and cool meadow controls match pixel for pixel.
- The independent river survey sampled 192 seed-zero drainage links with discharge between 300 and 880 m³/s and stage between 20 and 2,800 m. Transverse sections used the same conditioned terrain and river network as the engine. A wet section with two measurable banks was found on 171 links. Their wet widths span 3–258 m on the 3 m survey grid.
- A second profile sampled each of the 342 dry sides at 0.5 m intervals, starting at the wet edge. Over the first 3 m the median rise/run was 20.0% and the maximum was 35.6% (11.3° and 19.6°). Over the first 27 m the median was 3.7% and the maximum was 7.4%. This sample covers a bounded discharge range and a single seed. It supports grass-covered and wooded banks but shows limited variety in steep cut banks.
- The low flight shows a mobile gravel bar, a wooded bank and a grass-fringed 30 m channel in a separate basin. A second 27 m channel has 35 projected tuft roots within one metre of the half-coverage water edge in its near-vertical view. The distribution and cross-section were retained for this pass.
- The 30 m flight stop has 39 projected tuft roots within one metre on its stable side. On opposing sides of a separate 45 m channel, the native centre samples have mobility values of 0.000 and 0.807. The closest dry-side tuft in each near-vertical view is within 0.5 m and about 5.7 m respectively. The metre estimates use the half-coverage water contour, a smoothed diagnostic and the local pixel scale.
- On the three coastal stops the same roots, tufts and stones are present in both modes. Within the centres of the dry beach masks, the three sediments resolve to light sand, shingle and volcanic sand respectively. Native captures, signed sections and source/build hashes are held in `E:/ExoluneAssets/couronnes-et-rives-2026-12-04/`. [Flight route](../../tools/tests/2026-12-04-couronnes-et-rives.txt)
- Each approach uses 61 matched native frames at 1280 × 720. The comparison registers consecutive frames to the ground and measures both modes over the union of their bank masks. At the reported 20.9 km camera pose, the rendered image residual falls from 0.337 to 0.230 on a 0–255 scale. The maximum solid patch thickness on a typical frame falls from 10.0 to 2.8 pixels. All 6566 wet pixels in the central frame are identical in both modes.
- At the second confluence, the registered mask residual falls from 5.38 to 2.23. At the marine control it falls from 4.49 to 4.12, and the normal image changes from 0.530 to 0.524. The sea control shows a modest visible gain. At the reported river the thinned mask still varies relative to its own lower intensity (21.1% to 23.9%).
