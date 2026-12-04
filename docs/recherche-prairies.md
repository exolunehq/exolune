# Procedural meadows and sparse grass

**Research and flight prototype · 3 December 2026**

In a full meadow, many small groups of shoots overlap in the view from walking height. In tussock grassland, the gaps between plants are part of the landscape. The flight prototype combines supported shoots with a filtered terrain material.

## **In-engine comparison**

**Grass colour under sunlight and canopy shade**

- F3 opens on the reported sparse slope. F2, F4 and F5 show the same wet meadow under three sun angles. F1 visits the boreal clearing, F6 the open steppe, and F7–F8 the altitude transition. [Colour route](../tools/tests/2026-12-03-prairies-couleur.txt)
- F12 cycles A (the previous surface), B (pigment) and C (the same pigment with revised leaf lighting) at the current pose. All three use the same blades, habitat and draw distances.
- The pigment mix preserves linear luminance while bringing mature greens closer to neutral. On sparse ground, leaves whose biome-derived reflectance is very low recover a grass, dry tussock or understory pigment. C lets the back of a blade transmit direct sun and receive part of the diffuse sky available below crowns.
- The photo comparison uses grass and tree patches from the same exposure. Snowmelt growth, the drying meadow and morning shade give different colour relationships. [Tuolumne meadow photo series](https://www.nps.gov/yose/learn/nature/meadow-series.htm) · [Tuolumne River meadow](https://www.nps.gov/places/000/tuolumne-meadows.htm) · [Cook’s Meadow in morning shade](https://www.nps.gov/yose/planyourvisit/cooksmeadowtrail.htm)
- On the sparse slope, median blade lightness went from 0.3 to 14.3 over soil at 16.6–16.7. The three versions submitted the same grass triangles. [Native material and light comparisons](log/spec-objets-proximite-historique.md#grass-colour-in-sunlight-and-on-a-sparse-slope)

**Altitude and density control**

- The altitude route opens over the reported southern meadow in F2. F7, F10 and F11 reach 9, 35 and 120 m on the same heading. F12 switches between the previous distributed grass and the new surface at the current position. F1 retains the original clearing and F3 visits the steppe. [Altitude route](../tools/tests/2026-12-03-prairies-altitude.txt)
- Both versions submit 448 triangles per accepted batch. In a fully distributed batch, sixteen shoots keep a four-segment blade and forty-eight shoots carry two leaves joined at their base. This raises the leaf count from 64 to 112 with the same indices and vertex count. The title reports the draw's triangles and blades.
- Near leaves and distant turf share a linear green-to-cured pigment and a planet-fixed 16 m field. Short grass already covers suitable soil between the near shoots. As screen size, mesh spacing and distance retire each tuft octave, the terrain carries its unresolved cover. The reflection uses the same turf pigment. [Shared material](../MyPlanetEngine/Meadow.hlsli)
- Soil, grass, moisture, slope and tree cover select the turf. Water, beaches, snow, extensive exposed rock and occupied ground constrain its footprint. The steppe can retain isolated tussocks alongside vegetated patches.
- In the vertical wet-meadow view, projected blade cover rose from 45.59% to 68.17% at equal triangle counts. The terrain carries the meadow alone at the 120 m stop. [Paired flight captures](log/spec-objets-proximite-historique.md#meadow-density-and-altitude)

**Previous distribution control**

- F1 returns to the original boreal clearing. F2 and F3 start in low flight over the southern meadow and steppe. F4–F6 repeat those three views with the original tufts. F7–F9 show each site from nine metres up. F12 switches the distribution at the current position. Free flight starts at 4 m/s and the mouse wheel adjusts the speed. [Flight route](../tools/tests/2026-12-03-prairies.txt)
- Both modes use the same accepted anchors, blade shapes, draw arguments and fade distances. Each accepted batch submits 64 blades and 448 triangles. The title reports the submitted triangle count and the number of four-blade groups moved onto the terrain.
- Four grass variants can spread. Humidity, grass cover, soil, tree cover and slope determine the fraction of eligible batches. Reeds, dry tussocks, ferns, flowering accents and boreal undergrowth retain their original habit.
- Each eligible planet-fixed cell distributes sixteen jittered groups on a four-by-four grid. Neighbouring footprints overlap. Placement samples the rendered terrain once per group. A missing triangle, steep face, water or occupied city ground keeps the group at its original roots. Each supported group samples the wind at its new position.
- The comparison keeps the existing candidate gate and distant ground material. Changing either would confound the effect of root spacing. The extra support storage is allocated only for routes that request this comparison. [Placement](../MyPlanetEngine/ObjectPlacement.hlsl) · [Blade rendering](../MyPlanetEngine/ObjectVertex.hlsl)
- Matched native captures show fewer uninterrupted gaps in the wet meadow. The steppe retains mixed spacing and the original boreal clearing retains its tufts. [Capture counts and footprint](log/spec-objets-proximite-historique.md#matched-meadow-captures)

**Why the tuft control shows gaps**

- Each accepted tuft draws 64 curved blades. The meadow variants distribute the blade bases over a disc around one anchor. The GPU admits or rejects that entire disc. At eye level the F1 boreal clearing draws 4,307 tufts, recorded in `E:/ExoluneAssets/forets-2026-12-03/valide/F1.bmp.txt`. Seven triangles per blade give 275,648 blades and 1,929,536 submitted triangles for the tuft draw. [Shape builder](../MyPlanetEngine/D3DApp.cpp) · [Shape counts](../MyPlanetEngine/GroundObjectLayout.h) · [F1 flight pose](../tools/tests/2026-12-03-forets.txt)
- The early candidate pass can discard sites the habitat pass would accept. For a smaller size class at minimum clumping (0.4), the early coefficient is 0.4 × 0.52 = 0.208. On fully grassy, open, moist soil the later meadow coefficient can reach 0.84 × 0.60 = 0.504. Both multiply the same candidate factor. Only surviving sites reach the final density test. [Placement passes](../MyPlanetEngine/ObjectPlacement.hlsl) · [Clumping and cover settings](../MyPlanetEngine/PlanetSettings.hlsli)
- The ground material already supplies fine grass colour, relief and slope. Its centimetre-scale tuft pattern uses a different field from the placement pass. Extra blades inside the same disc enrich its silhouette while the spaces between discs remain easy to see. Generated upright grasses and flowering plants add a further layer of individual accents. [Ground material](../MyPlanetEngine/Materials.hlsli) · [Plant communities](../MyPlanetEngine/PlantCommunity.hlsli)

![Plan views of the same four-metre square with 1,024 blade bases grouped into 16 tufts or 256 smaller groups.](images/prairies-repartition.png)

Each dot represents one blade base. A groups them into 16 tufts of 64. B spreads 256 groups of four across the same ground. Both exclude the hatched rock. On a 1 cm grid over eligible soil, 90% of the samples are within 46 cm of a blade base in A and 15 cm in B. These distances describe the schematic. A GPU batch can contain many groups.

**Methods worth comparing**

| Method | Fit for Exolune |
|---|---|
| Terrain-distributed blade ribbons | Best first candidate for walking through a meadow. Sucker Punch generates individual blades on the GPU. AMD shows how to batch blades by patch and thin them gradually while widening the survivors. Exolune already has an indirect indexed draw. [Sucker Punch, GDC](https://www.gdcvault.com/play/1027033/Advanced-Graphics-Summit-Procedural-Grass) · [AMD GPUOpen](https://gpuopen.com/learn/mesh_shaders/mesh_shaders-procedural_grass_rendering/) |
| Crossed textured cards | A useful low-triangle option for tall seed heads and distinct clumps. Repeated planes become visible at grazing angles. Overlapping masked pixels can dominate the cost in a dense near field. [Kurt Pelzer, GPU Gems](https://developer.nvidia.com/gpugems/gpugems/part-i-natural-effects/chapter-7-rendering-countless-blades-waving-grass) |
| Geometry and lit volume slices | A candidate for tall grass in the middle distance if a flat material loses too much parallax. It adds slice sampling and another transition to validate. [Boulanger, Pattanaik and Bouatouch](https://pubmed.ncbi.nlm.nih.gov/19363956/) |

**Where a continuous sward belongs**

| Terrain | Proposed appearance |
|---|---|
| Open, rootable soil with enough growing-season moisture | A base of short, interleaved blades. Vary height, direction and seed heads over several metres. Mature dry blades can make a dense meadow straw-coloured. |
| Dry or exposed ground with little rootable soil | Separated tussocks and connected patches of bare earth or stone. Let a sheltered hollow fill in where its local conditions permit. |
| Woodland, river margins and transitions | Grade the meadow into litter and ferns as tree cover closes. Let sedges or reeds dominate suitable banks. Water, bare rock, persistent snow and built surfaces exclude the meadow layer. |

Use growing conditions to drive cover, grouping and colour separately. Copernicus documents dry and moderately moist grasslands with field photographs. [Copernicus habitat guide, grasslands](https://eea.github.io/CLMS_documents/main/products/Riparian_Zones_2012-2018_Nomenclature_Guideline_v1.html)

The November route calls the boreal clearing a steppe. The December route calls the same coordinates a prairie. The open southern meadow supplies a separate witness for continuous cover. [November labels](../tools/tests/2026-11-02-vegetation.txt) · [December clearing](../tools/tests/2026-12-03-forets.txt) · [Southern meadow](../tools/tests/2026-12-01-vegetation.txt)

**A prototype at a fixed budget**

1. Compare today's placement, the same tuft mesh with a conservative early bound, and terrain-distributed blade bases. Share the same seed, wind, sun and camera path. Match blade and triangle counts for the shape comparison. This distinguishes lost candidate sites from the repeated tuft outline.
2. Use seeded, planet-fixed cells as batches. Cull empty cells before expanding any blades. Share terrain support samples across each cell and fit each root to the local terrain triangle. Refine mixed cells at rock or water boundaries. A progressively ranked point pattern allows density to change while surviving roots stay put. Preserve spacing across cell and planetary face boundaries. [Kopf et al., progressive blue-noise sampling](https://johanneskopf.de/publications/blue_noise/)
3. Share one filtered cover field between placement and the terrain material. Transfer the meadow share of the existing tufts into this layer. Preserve the existing wind field, light transmission and the distinct flower, reed and fern forms. As blades become small on screen, reduce their count and curvature segments, cap width compensation, and give the unresolved cover back to the ground material. Keep individual silhouettes longer at grazing angles. [Existing wind](../MyPlanetEngine/FoliageWind.hlsli) · [Existing indirect draw](../MyPlanetEngine/D3DApp.cpp)
4. Treat geometry counts as a budget, then measure frame cost independently. For scale, 64 close blades at seven triangles cost 448 triangles per batch. A trial middle-distance batch with 24 blades at three triangles costs 72. Root support queries, pixel coverage, wind and shading still require GPU time.

**What would justify adoption**

- Use the wet southern meadow and nearby dry steppe as the positive and sparse controls. Compare the boreal clearing facing into and away from the same sun. Add the forest floor, a sandy shore and the snow plateau as exclusion controls. [Meadow and steppe poses](../tools/tests/2026-12-01-vegetation.txt) · [Two sun directions](../tools/tests/2026-12-03-forets.txt) · [Shore and snow poses](../tools/tests/2026-11-02-vegetation.txt)
- In a fixed top-down crop of meadow habitat, compare exposed soil fraction and the size of connected bare patches. Exclude rock and water from that statistic. In the sparse controls, retain the gaps that define the habitat.
- Walk at 1.7 m, cross a tile boundary, then climb and descend along the same route. Check for grounded stems, continuous wind, flicker, a moving band of thinned grass and visible changes in ground colour. Compare placement and grass draw time separately alongside triangle count, pixel overdraw and whole-frame p95 on identical motion. The existing objects timer covers several classes.

The archived grass proposal describes earlier strand and shell options. The current near-object specification documents the shipping tuft path. [Earlier proposal](log/spec-herbe.md) · [Near-object specification](spec-objets-proximite.md)
