# Proximity object experiments

The October 2026 trials below record the original plans, photo references, counts and timings for `jalon/19-detail-sol`. See the [current placement and visibility rules](../spec-objets-proximite.md).

## **Grass colour in sunlight and on a sparse slope**

- 3 December 2026. Eleven native 1280 × 720 poses used seed 0, fixed weather, 12 settling frames and 63 further frames. A preserves the preceding surface. B changes pigment alone. C also changes grass lighting. [Colour route](../../tools/tests/2026-12-03-prairies-couleur.txt)
- At the reported slope (−41.865460°, −75.419501°), a separate native pass encoded blade luminance before illumination. Across 62,157 foreground blade pixels, the median rose from 0.0060 to 0.1274 in linear RGB. The sparse groups had inherited the aggregate biome colour. The earlier meadow pigment blended out with the slope and habitat.
- A second native pass suppressed the grass fragments to expose the substrate behind those same pixels. Median blade lightness was 0.3 in A, 11.3 in B and 14.3 in C on the 0–100 CIELAB scale. Ground lightness was 16.6–16.7. The three beauty frames each submitted 9,759,680 grass triangles on this slope.

| Solar elevation at the wet meadow | A · L* / C* | B · L* / C* | C · L* / C* |
|---|---:|---:|---:|
| 16.1° | 38.0 / 29.8 | 37.9 / 25.0 | 34.3 / 18.8 |
| 48.9° | 45.3 / 31.7 | 45.0 / 25.2 | 43.5 / 20.5 |
| 85.9° | 50.3 / 34.2 | 50.1 / 26.9 | 49.0 / 22.5 |

- These are per-pixel medians from the same foreground rectangle in display sRGB, converted to CIELAB D65. The first C trial lowered grazing backlight to L* 32.7 at 16.1°. Retaining neutral forward-scattered light recovered L* 34.3 and preserved the overhead result.
- Grass chroma in the daylight photo samples was 21.9 beside the Tuolumne River and 29.5 in the growing meadow. The lush Leidig sample reached 55.0. Morning shade at Cook’s Meadow gave 12.1. Each image also has a separately sampled crown region. Exposure, season and white balance vary across the photographs. [Tuolumne River](https://www.nps.gov/places/000/tuolumne-meadows.htm) · [Steven Loheide’s growing and drying meadow sequence](https://www.nps.gov/yose/learn/nature/meadow-series.htm) · [Leidig Meadow](https://www.nps.gov/yose/learn/nature/meadows.htm) · [Cook’s Meadow](https://www.nps.gov/yose/planyourvisit/cooksmeadowtrail.htm)
- The native images, marked-pixel diagnostic, source fingerprints, sample rectangles and comparison viewer are in `E:/ExoluneAssets/prairies-couleur-2026-12-03/`.

## **Meadow density and altitude**

- 3 December 2026. Release x64, seed 0, 1280 × 720, frame 75. Each pair uses the same camera, sun and accepted grass batches. The control is the previous distributed prototype. [Altitude route](../../tools/tests/2026-12-03-prairies-altitude.txt)

| Site | Grass triangles in each version | Previous leaves | New leaves |
|---|---:|---:|---:|
| Wet meadow at 3.5 m, reported heading | 11,980,864 | 1,711,552 | 2,995,216 |
| Wet meadow at 35 m | 5,930,624 | 847,232 | 1,482,656 |
| Wet meadow at 120 m | 0 | 0 | 0 |
| Steppe at 3.5 m | 8,479,296 | 1,211,328 | 1,550,847 |
| Boreal clearing at eye level | 1,929,536 | 275,648 | 275,648 |

- In the vertical view from 6 m, each version submitted 648,704 triangles and zero stones. Grass covered 45.59% of the central 896 × 448 object-mask pixels with the previous blades and 68.17% with the new leaves. The number of all-ground 5 × 5 windows fell from 1,142 to 79.
- At the reported pose, the median foreground pixel changed from RGB (39, 38, 33) to (94, 113, 63). In the 35 m view, median green-channel values in successive ten-metre distance bands from 65 to 95 m were 130, 129 and 129. The bands cross the 84 m grass draw limit.
- With the camera pitched down 68° on the same heading, rising from 75 to 85 m took the grass draw from 1,330,560 triangles to zero. The median RGB of the central 280 × 220 pixels went from (111, 128, 89) to (112, 129, 90).
- The steppe redistributed 113,173 of 302,832 groups. The clearing redistributed zero of 68,912 and its two eye-level frames matched pixel for pixel. Wind and daylight are fixed in the captures.
- Native frames, paired measurements and the source and shader hashes are in `E:/ExoluneAssets/prairies-raccord-2026-12-03/apres/`. [Material and habitat](../recherche-prairies.md#in-engine-comparison)

## **Matched meadow captures**

- 3 December 2026, seed 0, Release x64, 1280 × 720, frame 82. The two captures at each stop use the same camera and sun. Counts come from the indirect grass draw. [Flight route](../../tools/tests/2026-12-03-prairies.txt)

| Site | Triangles in each mode | Four-blade groups redistributed |
|---|---:|---:|
| Wet meadow at 3.5 m | 11,996,992 | 428,384 of 428,464 |
| Steppe at 3.5 m | 8,479,296 | 113,173 of 302,832 |
| Boreal clearing at eye level | 1,929,536 | 0 of 68,912 |

- The clearing's RGB captures match pixel for pixel in the two grass modes, on its ordinary route, and in the pre-prototype executable.
- A near-vertical view from 6 m over the wet meadow used 648,704 triangles in each mode. The native object diagnostic showed the grass in white. The draw reported zero stones.
- Across the central 896 × 448 pixels, the share covered by blades rose from 44.96% to 45.59%. Of 401,408 overlapping five-by-five windows centred in the crop, 5,018 contained only ground with tufts and 1,142 with distributed roots.
- Native frames, the paired colour crops and the source and binary hashes are in `E:/ExoluneAssets/prairies-2026-12-03/validation/`. [Current prototype](../recherche-prairies.md#in-engine-comparison)

## October 2026 snapshot

Status: in place, `jalon/19-detail-sol`. experiment opened the 2026-10-24, tag `piste/objets-proximite`. Step 3 made the 2026-10-25: a field of stonyness decides where there are debris; smaller pebbles, less numerous.

**In brief:**
- **The detail of the ground, not the rock:** what we see standing at his feet, pebbles and tufts placed on the ground; never the bedrock or its relief, which fall under geometry.
- **Debris follows rocky regions.** The 0.5–32 km stoniness field rises on scree, dry bare ground and slopes. A separate sparse woodland term adds partly buried boulders to damp, sheltered soil and shares the existing stone queue. See [spec-diversite-vegetale.md](../spec-diversite-vegetale.md).
- **A recipe per soil, where it is stony:**
  - sand and bare soil: mostly small pebbles of 3 to 6 cm, less of 6 to 12 cm, few larger; the finer gravel is the texture of the soil; some tufts dry;
  - grass: tufts everywhere, pebble or not; rocks half buried, rare, by spots;
  - scree: their stones;
  - blocks accumulated only at the foot of the real walls, more at the bottom of each ravine.
- **Called on two photos taken standing,** counted on a spot of the foreground; laws published in safeguard.
- **Every object has its fixed place on the planet:** a cell of the planet's Cartesian grid, never the mesh sliding nor the 64 anchor m.
- **The camera only decides if it sees itself:** it comes out of the ground when it covers 6 pixels, whole to 9; never where the mesh can not carry its foot.
- **By spots and clusters, never sown everywhere:** rocks by spots, pebbles and tufts by softer clusters.
- **Slopes follow gravity:** nothing beyond the angle of repose, the larger ones first.
- **His foot is on the exact ground,** complexplanet without filtering, buried in loose ground, barely sitting on the rock. The ground clearance of the mesh, measured, remains under the burial.
- **Measured:** on the gravelly sand, 5,2, 1,0, 0,14 and 0,008 pebbles per m² from 3 to 50 cm, the bottom of the photo, which has 16, 6 and 0,5; in the grass, 9 tufts per m² on 34 % of the ground, the photo 6 to 15 on 30 to 60 %; no floating objects; no rising.

## The detail of the ground and rocks: the line

**This experiment makes the detail of the floor:** objects placed, detached, on the scale of a photo taken standing.
- **Pebbles and gravel,** wherever the soil allows: sand, bare ground, scree, grass.
- **Grass tufts,** all over the grass; some dry tufts on sand and bare ground.
- **The medium and large rocks, only where they really accumulate:** the scree, the foot of the real walls, rocks half buried in the grass in places.
- **Laid or buried depending on the ground:** half in the earth, sand or fines of a scree; barely sitting on the rock.

**The rocks in place are the experiment of geometry** ([recherche-geometrie-proximite.md](../recherche-geometrie-proximite.md), on its branch): the bare rock, its walls, its protrusions, its blocks that exceed it. A block half buried in a wall is relief, not an object; placed as an object, it reads as a bad integration.

## What the industry is doing

Search for 2026-10-24, primary sources.

- **Horizon Zero Dawn, procedural placement on GPU** ([van Muijden, GDC 2017](https://www.guerrilla-games.com/media/News/Files/GDC2017_VanMuijden_GPUBasedProceduralPlacementInHorizonZeroDawn.pdf)):
  - the world is built around the player, on the fly, by calculating passes;
  - each type of object has a density map, calculated by a rule graph on the field data;
  - density is compared to a fixed threshold pattern, placed on the world: the placement is deterministic and locally stable, changing a density only moves neighboring objects;
  - each type has its radius of placement around the player.
- **Ghost of Tsushima, the procedural grass** ([Wohllaib, GDC 2021](https://gdcvault.com/play/1027214/Advanced-Graphics-Summit-Procedural-Grass)): each strand is generated on GPU, with its own look and animation, hectares of grass within memory and time limits.
- **Far Cry 5** ([Carrier, GDC 2018](https://gdcvault.com/play/1025557/Procedural-World-Generation-of-Far)): biomes, vegetation and cliff rocks generated by Houdini tools, but offline, to build the world. Not transposable to a whole planet.
- **Unreal Engine 5, PCG** ([generation modes](https://dev.epicgames.com/documentation/en-us/unreal-engine/using-pcg-generation-modes-in-unreal-engine), [hierarchical generation to execution](https://dev.epicgames.com/documentation/unreal-engine/runtime-hierarchical-generation)):
  - the field is cut into grids, a cell size per class of objects: large for trees and rocks, small for grass and stones;
  - at execution, cells are generated in a radius proper to each grid size, around the camera.
- **DirectX 12, indirect drawing** ([Microsoft](https://learn.microsoft.com/en-us/windows/win32/direct3d12/indirect-drawing-and-gpu-culling-)): a calculation pass sorts the instances and writes the drawing arguments; `ExecuteIndirect` reads them, the count comes from GPU.
- **Popless fade:** the tramed fade is the defect of Unreal foliage, with its known defects, a pop step at the end of fade ([UE-40065](https://issues.unrealengine.com/issue/UE-40065)) and the cost of drawing the two levels; Cesium raises a threshold of traming in time ([Cesium](https://cesium.com/blog/2022/10/20/smoother-lod-transitions-in-cesium-for-unreal/)).
- **Grid and Draw** ([Red Blob Games](https://redblobgames.com/x/1830-jittered-grid), [Bridson 2007](https://www.cs.ubc.ca/~rbridson/docs/bridson-siggraph07-poissondisk.pdf)): the randomly offset grid is the cheap substitute for the Poisson draw, with a little more clusters and holes; the Poisson draw is global and sequential, impossible on an endless planet.

**Actual debris, sizes and slopes:**
- **The sizes of the stone fields** ([Golombek and Rapp 1997](https://doi.org/10.1029/96JE03319), [Golombek et al. 2003](https://ntrs.nasa.gov/citations/20030111177), [InSight 2021](https://authors.library.caltech.edu/records/d1t32-akr32)):
  - on Viking sites and on terrestrial sites of all origins, the proportion of soil covered by stones of width D or greater follows an exponential, k exp(−q D);
  - k is the abundance, the share covered by all stones; q = 1,79 + 0,152 / k;
  - the sites measured go from a few percent to a few tens of percent; InSight finds the law in 2021.
- **Fragmentation** ([Turcotte 1986](https://doi.org/10.1029/JB091iB02p01921)): rock fragments often follow a law of power of number according to size, over a wide range of scales. Many small, few big.
- **Slopes and scree** ([Kirkby and Statham 1975](https://doi.org/10.1086/628097), [scree, summary](https://en.wikipedia.org/wiki/Scree), [JNCC, mass movements](https://data.jncc.gov.uk/data/c9bdfe0b-ca6f-4a90-87a6-d03f64e8124c/gcr-v33-mass-movements-c4.pdf)):
  - a dry slope stands at its angle of repose, from 33 to 37° approximately; beyond this, nothing movable stands;
  - sorting by drop: the largest fragments go farther, at the foot, where the slope softens;
  - debris accumulates at the foot of the walls that supply it.
- **Rock fragments from soils** ([Poesen and Lavee 1994](https://doi.org/10.1016/0341-8162(94)90050-7), [semi-arid slopes of Spain](https://bibliotecadigital.ipb.pt/entities/publication/db20b92a-6dc6-440f-851a-fa51859fdec0)):
  - their coverage and size are the result of process, sorting and selective erosion of the fines, not uniform drawing;
  - on semi-arid slopes, the cover increases with the slope, the thin ones leaving first.
- **Blocks in the channels** ([Shobe, Tucker and Anderson 2016](https://doi.org/10.1002/2016GL069262)): large blocks of mountain streams come from nearby slopes and accumulate at the bottom of the channels.
- **Regs** ([Wood, Graham and Wells 2005](https://www.resolutionmineeis.us/sites/default/files/references/wood-graham-wells-2005.pdf)): a desert paving covers more than 65 % of the soil with clasts, mainly gravel; it forms a mosaic of units distinct by size, cover and sorting. Gravel is the texture of bare ground; our objects, 6 cm and more, remain rare.
- **The stone seedlings are aggregated, not random** ([Hickory Run, GSA 2010](https://gsa.confex.com/gsa/2010AM/webprogram/Paper178867.html), [March, Northern Plains](https://ri.cmu.edu/?p=9666), [Ryugu and Itokawa](https://cosmochemistry-papers.com/2025/06/13/statistical-evaluation-of-boulder-spatial-patterns-on-asteroids-and-application-to-eros-itokawa-and-ryugu/)): 12 000 blocks in a Pennsylvania field form clusters and alignments of 3 to 7 m; on Mars, varying degrees of aggregation; on asteroids, small blocks are grouped. The landslides of a cliff in Catalonia too.
- **The photos of `docs/images/cible-*.jpg`, to the eye, without known scale:** the desert carries stones of a few centimeters to a few decimeters, scattered, a few percent of the ground; at the foot of the badlands, scattered blocks on the prairie; the canyons of basalt, slopes of blocks under the cliffs.

**What we learned:**
- **the placement is a pure function of the cell,** evaluated on GPU, without state: HZD, PCG;
- **one grid per size class,** each with its radius: PCG;
- **a density read on the field,** compared to a fixed draw: HZD;
- **an indirect drawing of which the GPU writes the account:** DX12;
- **a fade that depends only on the distance,** without noise temporal.

## The rules

**A fixed place, on the planet grid** ([principes.md](../principes.md), any pattern is calculated on the planet grid).
- **The grid:** the Cartesian grid of the planet's reference frame. Where the largest component of the vertical is according to the axis a, the objects come from the grid of the other two axes, projected according to a on the sphere: no moving seam, a cell covers s² / |up.a| of the ground.
- **One octave of sizes per grid level and per class:** octave k carries objects from 2^k to 2^(k+1) m, randomly displaced in their cell. The pebbles, from 3 cm to 2 m, one candidate per cell of 4 × 2^k m; the tufts, from 12 to 50 cm, more dense, one per cell of 2 × 2^k m.
- **Everything comes from the hash of the cell:** place, size, shape, rotation, hue, drawing. Nothing of the mesh, nothing of the camera.
- **Double precision calculations** for the square on the sphere; sums and products only, the GPU does not have double division.

**A recipe per floor, on the scale of a photo taken standing.**
- **The soil portions, read in its place** by `GroundMaterials`, filtered to its cell, as the pixels superimpose them: grass, sand, bare soil, scree, rock, beach sand, snow. Nothing on the bare rock or under the snow.
- **The debris first, if there is any** (`OBJECT_STONY`): the field of stonyness, a noise gradient of the planet of 0,5 to 32 km, of 0,29 type of deviation, specific to the debris; 0,22 times what removes the ground its fines or brings him debris: three times the part of scree, the bare ground especially as the air is dry, the tangent of the slope. Debris beyond 0,27, entirely beyond 0,42, by the limit rule. The tufts do not depend on it.
- **The gravel under 3 cm is the texture of the soil:** the fine tile bears the wavelengths under 3 cm, the sand and gravel scan those of 3 to 50 cm. Items start at 3 cm.
- **Sand and bare ground, including beach:**
  - pebbles, 2 % of the soil at 3 cm, the share fading beyond 8 cm (`PEBBLES`): mostly small, five times less every octave above, rare pebbles, almost no blocks;
  - some dry tufts, 1 % of the ground per octave (`TUFT_COVER`).
- **Grass:**
  - tufts everywhere, 20 % of the ground per octave from 12 to 50 cm (`TUFT_COVER`);
  - of rocks to half buried, by spots, the law of Golombek and Rapp to abundance 0,03 (`GRASS_ROCKS`), the bottom of the sites measured.
- **scree:** their stones, the law of Golombek and Rapp to 0,05 (`DEBRIS_ABUNDANCE`).
- **Slides, at the foot of the real walls only:** where the soil softens under 10 to 20° (`OBJECT_GATHER`) under an average slope of more than 35 to 45° on the 16 m above (`OBJECT_LANDFORM`), the law at 0,25. More at the bottom of each hollow: a ravine is not a landslide.
- **Ridges and cliff tops,** negative curvature on 16 m (`OBJECT_CREST`): 10 % of scree and landslide stones.
- **By spots and clusters,** a field of noise of gradient of the planet, from 8 to 64 m, of average 1: rocks by spots, zero on 58 % of the ground (`OBJECT_PATCHES`); pebbles and tufts by cluster, from 0,4 to 1,6 times their average (`OBJECT_CLUMPS`). They change the number, not the sizes.
- **The angle of repose** (`OBJECT_REPOSE`): nothing beyond 38° for the smallest octave, one degree less at each octave, like the sorting of a slope; the part is erased on 3°.
- **The candidate is kept** if his draw is below the probability that gives this share.
- **The ground in its place is the exact ground:** complexplanet without filtering, its slope on 1 m. Never the mesh, which slides: an object at the threshold would appear and disappear.

**The camera only decides if it sees itself.**
- **By its size on the screen:** it comes out of the ground at 6 pixels, whole at 9 (`OBJECT_PIXELS`). The same rule as the octaves of the noise functions, which are erased according to the pixel.
- **By the mesh below it:** it appears only where the grid cells are less than one and a half times its width, whole under one time (`OBJECT_CELLS`). More coarse, the mesh draws the ground too far from the exact ground.
- **The melt is a growth:** the object grows from its foot, buried; it comes out of the ground. No dithering, no transparency, nothing that depends on the previous image.

**His foot is on the exact ground, buried according to the ground** (`OBJECT_BURIAL`).
- **In loose soil,** earth, sand, grass, fines of a scree: 40 % of its height. A tuft, his foot.
- **On the rock,** barely sitting: 8 %.
- **Never less than 3 mm,** more than the mesh's ground clearance measured near the camera, at man's height.

## Floating: the foot on the exact ground

**The problem:** the ground is drawn by the mesh sliding, whose vertices sample complexplanet, filtered to their grid cell. Between its vertices, the drawn ground deviates from the exact ground; the gap changes when the mesh slides.

**Both options:**
- **the height of the mesh under the object:** zero deviation, but the object rises and falls at each frame with the mesh. Refused: this is the slip we want to avoid;
- **exact ground, plus a burial:** retained. The object never moves; the gap must remain under the burial, which the benchmark measures.

**Why the exact floor holds.** Under grid cells of 3,4 m, the mesh carries all the octaves of complexplanet; under 2 m, the rounding of the peaks is that of `CREASE_MIN_CELL`; under 4 m, the grid of the noise is in double precision precision. The exact ground is therefore the limit of the mesh when its grid cells shrink: the difference is only the error of interpolation between vertices, of the order of mesh² × curvature / 8.

**The floor: complexplanet precision.** Near the ground, the gap does not decrease anymore with the grid cell: average 3,3 mm at 1,5 m as at 6 m, with grid cells four times thinner or larger. Moving the point from 1 mm changes the calculated altitude up to 16 mm to 2,6 km altitude, 1,2 mm to 1 km: rounding of floats in the sum of octaves. This noise is the mesh itself; it remains under 2 pixels.

**What bounded it:** blocks of 2 m seen from 200 m, in grid cells of 4 m, floated from 84 cm. Hence the rule of grid cells: an object appears only if the mesh below it is thin enough to carry its foot.

## The plan

1. **Laid pebbles, stones and blocks:** made, below. Choose first: static, windless, they extend materials that exist, and `GroundMaterials` gives their share everywhere. The scree first, then the foot of the slopes and rocky soils, with the law of sizes and the angle of rest.
2. **The cast shadows:** without them, a stone in the sun remains on the ground rather than in it. A near-field shadow map will also serve grass and trees.
3. **All terrains:** blocks under the snow, which exceed according to their size; block fields far from the slopes, granite chaos, which require a geological data. Bare ground and deserts are made. One more source of debris, the same system.
4. **The tufts grass:** started at the step 2, the same grid and the same pixel rule, strands generated; remains the wind.
5. **The strands:** one octave down, generated on GPU as in Ghost of Tsushima.
6. **Trees:** started the 2026-10-25, [recherche-vegetation.md](../recherche-vegetation.md): three species according to the climate, one more class on the same grid, from 0,5 to 64 m; beyond their scope, the canopy in the matter of the soil, what the objects draw removed.

**What remains open:**
- **a cache per cell,** if the cost increases with classes: today everything is recalculated at each frame;
- **detail levels of shapes:** a single shape of 1 280 triangles, drawn in 0,01 to 0,08 ms;
- **the complexplanet precision floor,** to be reported to the noise: from 1 mm to 1,6 cm depending on the altitude.

## Step 1: measurements

**The benchmark:** `tools/banc_objets.py`, on three sunny places "10 70": scree (1,09° N, 110,67° E), a rock slope (14,96° S, 119,99° E), a wall (0,23° S, 118,42° E). Float measurements come from the engine itself: each object placed compares its foot to the triangle of the mesh below it, and the title bar gives the balance. Flight tests: `tools/tests/2026-10-24-objets.txt`.

**Floating, along an approach from 200 to 1,5 m:**

| Location | Objects | Average variance | Floor under one foot, at most | Share of landfill, at most | Floating | On screen, at most |
|---|---|---|---|---|---|---|
| scree | 0 to 415 | 3,3 mm near the ground, 32 mm to 100 m | 46 mm | 87 % | 0 | 1,75 px |
| Rock | 0 to 805 | 2,7 mm, 39 mm to 100 m | 114 mm | 24 % | 0 | 0,52 px |
| Paroi | 0 to 399 | 0,3 mm, 42 mm to 100 m | 127 mm | 30 % | 0 | 0,60 px |

- **No object floats,** at no height; ground rises to no more than 30% of the visible height of an object.
- **Without the rule of grid cells,** on the wall: at 200 m, blocks of 2 m in grid cells of 4 m, 84 cm under a foot, 3 objects on 6 float, 2,9 px; at 100 m, a float.
- **The pixel and a half of the scree near the ground** is the complexplanet precision floor, not the interpolation: at 1,5 m as at 6 m, the average deviation remains from 3,3 to 3,8 mm with grid cells four times thinner or larger.

**The pop, along a descent from 40 to 3 m by step of 1,5 %, 174 step:** the engine lists the objects in each frame, named by their seed; an object that arrives far from the edges of the screen is measured at its arrival.

| Location | Arrivals | Width at arrival, median / maximum | Reference: whole objects from 7,5 px |
|---|---|---|---|
| scree | 684 | 0,00 / 0,05 px | 8,6 / 12,0 px |
| Rock | 421 | 0,00 / 0,04 px | 7,5 / 10,3 px |
| Paroi | 565 | 0,00 / 0,06 px | 8,5 / 15,6 px |

- **An object grows at most 0,75 px from one step to the next;** 2,5 px on the wall, a near block that grows as it gets closer.

**The jitter,** `tools/banc_tremblement.py`, before and after, with and without time smoothing:

| View | Before | With the objects |
|---|---|---|
| scree to 1,6 m | 3,59 / 8,64 | 3,49 / 8,39 |
| scree to 10 m | 0,64 / 2,71 | 0,61 / 2,63 |
| Rock at 3 m | 0,04 / 0,23 | 0,04 / 0,23 |
| Wall at 12 m | 0,02 / 0,19 | 0,02 / 0,18 |
| Blocks at 3 m | 0,03 / 0,24 | 0,02 / 0,23 |

- **Never more than before,** a little less where the stones cover the shaking ground: they do not move.

**The quality benchmark,** 30 places, seed 1, against `tools/banc_qualite_reference.json`:
- **the rock wins:** scale holes at p95 from −0,8 to −2,7 dB from 12 to 800 m, repeat −0,1 from 50 to 800 m;
- **fine detail relative to the average decreases to 12 m,** −4,6 dB in median, including −1,0 dB from rock cleaning before this experiment: blocks add contrast to the average scales;
- **the other materials move less than 0,4 dB;** the only p95 beyond 10 %, the sand hole at 3 km, +0,4 dB, is at a height where no object is drawn: the noise of the benchmark.

**The cost,** GPU at rest, RTX 4070 Ti, nine views of three locations, from 3 to 60 m:
- **placement:** 0,31 to 0,43 ms, for 50 to 800 objects kept on 400 to 3 200 evaluated candidates; the calculation of the field takes 2,1 to 5,0 ms;
- **drawing:** 0,01 to 0,08 ms, a single shape of 1 280 triangles;
- **under the load of other instances,** the times all inflate: placement of 0,6 to 4,9 ms, for a calculation of the terrain of 6 to 20 ms.

**The path to this cost,** part of the calculation of the terrain, the same objects every time:
- **one single pass,** one cell per wire: 40 to 80 %. The candidates seen are scattered among the cells: each wave rolled the exact ground for a few wires only;
- **the view taken from mesh, to a margin,** instead of any sea level height at the summits: 17 to 30 %;
- **two passes,** one light on the cells, one heavy on the compact list of candidates, launched indirectly: 7 to 15 %.

## Step 1 bis: Pebbles, their sizes and slopes

The 2026-10-24, after the user's flight: "a lot on steep slopes, when they would not hold"; "a lot of medium-sized rocks"; "half buried in rock walls, it just makes poor integration".

**The benchmark:** `tools/banc_objets.py recensement`. On 23 places, those of rock, scree, bare ground and sand of the quality benchmark and ours, the engine records each cell of the windows, guarded or not, without the notice of the camera (`MYPLANETENGINE_OBJECT_CENSUS`): its ground, its slope, the slope above, the shares of materials, the width of the object. 22 400 m² for the thinnest octave, 6 km² for the thickest.

**What has changed:**
- **the blocks half buried in the bare rock are removed:** it is relief, the experiment of geometry;
- **one more source of debris, the foot of the slopes;** another, the bare ground and the stony desert;
- **the sizes follow Golombek and Rapp,** instead of one part per octave;
- **the angle of rest according to the size;**
- **burial according to the soil;**
- **the light that the ground reflects** on the sides and underneath the stones, `GROUND_ALBEDO`: without it, their faces in the shadow were black.

**Per slope, all ground,** objects per m² and part of ground covered:

| Slope | Share of land | Before | After | Of which 50 cm to 2 m, before / after |
|---|---|---|---|---|
| 0 to 10° | 53 % | 0,001 ; 0,02 % | 1,09 ; 1,59 % | 65 / 9 % |
| 10 to 20° | 13 % | 1,23 ; 1,82 % | 1,20 ; 1,80 % | 18 / 12 % |
| 20 to 30° | 11 % | 1,10 ; 2,96 % | 1,06 ; 2,20 % | 35 / 22 % |
| 30 to 35° | 5 % | 4,57 ; 8,32 % | 2,95 ; 4,80 % | 28 / 14 % |
| 35 to 40° | 4 % | 4,74 ; 9,85 % | 0,76 ; 0,65 % | 30 / 0 % |
| 40 to 50° | 7 % | 3,11 ; 9,35 % | 0 | 38 / 0 % |
| 50 to 90° | 8 % | 2,42 ; 11,24 % | 0 | 45 / 0 % |

- **Before, the cover went up with the slope,** up to 11 % on the walls, blocks for almost half. **After that, nothing beyond 40°,** the maximum on the slopes of 30 to 35°.

**At the foot of slopes,** the soil of less than 20° according to the average slope of the 24 m above: under more than 40°, before 0,42 object per m² and 1,7 % of the soil, **after 6,4 per m² and 15 %, of which 29 % of blocks.** Elsewhere on soft ground, 1,6 %.

**By size, on the scree,** share of more than 0,5:

| Width | Front, per m²; covered | After, per m²; covered | Golombek and Rapp to the abundance of places |
|---|---|---|---|
| 6 to 12 cm | 6,3 ; 3,65 % | 2,1 ; 1,20 % | 1,93 % |
| 12 to 25 cm | 1,67 ; 3,85 % | 0,69 ; 1,61 % | 2,93 % |
| 25 to 50 cm | 0,42 ; 3,87 % | 0,18 ; 1,69 % | 3,33 % |
| 50 cm to 1 m | 0,107 ; 3,90 % | 0,028 ; 1,01 % | 2,24 % |
| 1 to 2 m | 0,001 ; 0,20 % | 0,002 ; 0,27 % | 0,74 % |

- **Before, average sizes, from 25 cm to 1 m, covered 7,8 % of scree,** more than the law; after, 2,7 %. By number, small pebbles dominate: 2,1 per m² against 0,03 for stones of more than 50 cm.
- **The deviation from the law is the angle of repose:** the scree go up to 40°, where only the small ones hold.

**On bare ground and desert,** starts from more than 0,5: nothing before; after 1,5 object per m², 3 % of the ground, to the law just for each octave.

**Floating, the same approach from 200 to 1,5 m:** no object floats; the ground descends at most 73 % of burial, 1,3 px on screen.

**The jitter,** three of the test views, before the objects then with, with and without smoothing: slope 0,05 / 0,34 then 0,04 / 0,31; reg 0,02 / 0,21 then 0,02 / 0,20; scree 0,18 / 1,17 then 0,16 / 1,07.

**Pop and appearance do not change:** Pixel rule and grid cells rule are the same.

**The cost:** one exact floor more per candidate, the slope above. Under the load of other instances, the placement takes 13 to 24 % of the calculation of the terrain, against 7 to 27 % before in the same conditions; the drawing, 0,06 to 0,6 ms, the most on a reg sown small pebbles: a form of 1 280 triangles for a few pixels, the levels of detail of the forms become useful.

## Step 1 ter: soil shape and spots

The 2026-10-24, in flight: "too much uniformly"; "at the bottom of the ravines, logical that there are a lot of big stones; but in the slopes, even small"; "at the top of the cliffs, it is not logical; sporadically"; "the plains, you put them everywhere; small pebbles more common, the medium a little less, the rocks much less".

**benchmark** adds to the census the soil shape, the curve measured by the engine, and the spots: in cells of 20 m, the share of cells that hold half of the stones of 25 cm and more, 50 % for a uniform sowing, and the dispersion index, 1 for a random sowing. `--avant` measures another version on the same cells.

**By ground shape,** objects per m²; covered part; share of 50 cm and more, before and after:

| Forme | Share of land | Before | After |
|---|---|---|---|
| Hollow, curvature of more than 0,008 /m | 20 % | 0,82 ; 1,65 % ; 18 % | 0,37 ; 1,09 % ; 40 % |
| Flat | 56 % | 1,14 ; 1,63 % ; 10 % | 0,23 ; 0,19 % ; 1 % |
| Bombed, ridges | 24 % | 0,78 ; 1,27 % ; 15 % | 0,06 ; 0,06 % ; 4 % |
| Foot of slope, under more than 40° | 0,1 % | 6,4 ; 15,3 % ; 29 % | 0,18 ; 2,4 % ; 64 % |

- **The lows, 18 times more covered than the ridges,** against 1,3 times before; the blocks make 40 % of the cover, 64 % at the foot of the slopes.
- **The plains, 0,19 % of the ground,** pebbles by spots, almost no block.

**By slope,** objects per m²; covered part; share of 50 cm and more:

| Slope | Before | After |
|---|---|---|
| 0 to 10° | 1,09 ; 1,59 % ; 9 % | 0,16 ; 0,25 % ; 31 % |
| 10 to 20° | 1,20 ; 1,80 % ; 12 % | 0,56 ; 1,20 % ; 33 % |
| 20 to 30° | 1,06 ; 2,20 % ; 22 % | 0,11 ; 0,14 % ; 8 % |
| 30 to 35° | 2,95 ; 4,80 % ; 14 % | 0,56 ; 0,68 % ; 4 % |
| 35 to 40° | 0,76 ; 0,65 % ; 0 % | 0,22 ; 0,17 % ; 0 % |
| beyond | 0 | 0 |

- **In the slopes, small stones:** 4 to 8 % of blocks from 20 to 35°. The blocks remain where the soil softens.

**By size,** items per m², from 6 cm to 1 m:
- **all ground:** before 0,72; 0,22; 0,047; 0,005; after 0,165; 0,023; 0,010; 0,002. Blocks of 1 to 2 m, under 0,001 per sq.m in both;
- **the law is steeper where debris passes,** plains and slopes, where blocks make 1 to 8 % of cover against 9 to 22 % before;
- **blocks remain where debris accumulates,** so that on the whole floor their share does not decrease as much as their number: 0,005 → 0,002 per m² from 50 cm to 1 m;
- **the gravel is the texture of the ground,** under 6 cm; the objects take only the top.

**Spots,** stones of 25 cm and more: before, half in 25 % of cells of 20 m, dispersion index 13; after, half in 9 %, index 39. On soft ground, from 38 % to 11 %. Aggregated as published surveys, without published value on our scale to fit better.

**Floating,** the same approach: no object floats, 1,1 px at most.

**The jitter,** three test views, without objects then with, with and without smoothing: ravine 0,03 / 0,19 then 0,02 / 0,18; plain 0,02 / 0,14 then 0,02 / 0,14; scree 0,12 / 0,76 then 0,12 / 0,73.

**The cost:** four exact floors more per candidate, the shape of the floor, but the spots discard from the first pass 58 % of cells. Under the load of the other instances, on three test views: placement 1,5 to 1,7 ms, 14 to 17 % of the field calculation, against 1,3 ms and 12 to 14 % for the previous version; drawing 0,02 to 0,3 ms.

## Step 2: the detail of the floor, one recipe per floor

The 2026-10-25, in flight, two photos to support ([images/cible-sol-sable-cailloux.jpg](../images/cible-sol-sable-cailloux.jpg), [images/cible-sol-herbe-rochers.jpg](../images/cible-sol-herbe-rochers.jpg)): "more rendering of rocks on a scree theme than actually details of the ground"; "pebbles at the bottom of each ravine, as if there were systematic landslides"; "laid in the middle of nowhere".

**What has changed:**
- **one recipe per soil,** instead of three sources of debris: pebbles and gravel on sand and bare soil; tufts and rocks in grass; stones of scree;
- **the tufts grass,** a new class on the same grid: four shapes of 40 strands generated at start; the color of the grass on the ground in their place, `ClimateColor`, shared with pixels, darker at the base, paler at the tip; a second indirect drawing;
- **an octave of 1,5 to 3 cm,** and a minimum burial of 3 mm instead of 1 cm, which buried gravel;
- **more hollows that accumulate:** landslides at the foot of the only slopes of more than 35 to 45°;
- **the clusters softer than the spots** for the pebbles and the tufts: a sand sown everywhere, more or less.

**Count photos:**
- **The sand,** 1 376 × 768 pixels. A camera supposed to 1,6 m and 70° field, or a focal length of 983 pixels; the horizon of the sea at 268 pixels gives 6,7° inclination. The foreground spot, x from 400 to 1 000, y from 600 to 768, ranges from 3,1 to 4,7 m of the device: approximately 2,3 × 1,6 m, 3,7 m², 3,2 to 4,8 mm per pixel. Counted to the eye on the enlarged image: 12 pebbles of 8 cm and more, 35 of 4 to 8 cm, about 150 of 1,5 to 4 cm, those undercounted, 3 to 8 pixels wide.
- **Is, per m² and per octave:** 30 and more of 1,5 to 3 cm, 16 of 3 to 6 cm, 6 of 6 to 12 cm, 0,5 of 12 to 25 cm; 6 to 8 % of land covered.
- **The grass,** a panorama of 884 × 316 pixels, without near horizon: the scale comes from tufts, 20 to 40 cm. In the foreground, 6 to 15 tufts per m², 30 to 60 % of the soil; in the rocky spot, about 2 rocks of 20 cm to 1 m per m², 15 to 20 % of the soil; elsewhere, rare; some gravel between them.
- **A photo is a place, not an average:** the engine counts on 23 places, its clusters range from 0,4 to 1,6 times the average, its rock spots from 0 to 3,8 times. The target: the 2 factor.
- **The laws published in safeguard:** the share of the soil about equal to each octave of the rock fragments of the soils, Turcotte, Poesen and Lavee; Golombek and Rapp for rocks and scree.

**The benchmark,** `tools/banc_objets.py recensement`, per m², on the land whose share exceeds 0,5:

| width | sand and bare soil | Grass | scree | photo of sand |
|---|---|---|---|---|
| 1,5 to 3 cm | 54 | 8,6 | 40 | 30 and more |
| 3 to 6 cm | 12 | 5,3 | 7,2 | 16 |
| 6 to 12 cm | 2,6 | 2,1 | 1,5 | 6 |
| 12 to 25 cm | 0,45 | 0,45 | 0,23 | 0,5 |
| 25 to 50 cm | 0,05 | 0,19 | 0,03 | 0 |
| 50 cm to 1 m | 0,002 | 0,02 | 0,002 | 0 |

- **Sand and bare soil:** 6,7 % of the covered soil, photo 6 to 8 %. The factor 2 everywhere, except from 6 to 12 cm, 2,6 against 6: the photo has a little more pebbles towards 10 cm than the law, which keeps the same part at each octave. One place alone does not justify a bumpy law.
- **Grass:** 9,0 tufts per m² on 34 % of the ground, photo 6 to 15 on 30 to 60 %; rocks from 20 cm to 1 m in spots, 1,1 per m², photo 2 in a rocky spot.
- **The hollows:** 2,8 % of the covered soil, of which 10 % of 50 cm and more, against 40 % at the stage 1 ter; the flat 6,6 %, of pebbles; the foot of the real slopes 3,7 %, of which 44 % of blocks.
- **The slopes:** nothing beyond 40°, as before.

**Man-height,** `tools/banc_objets.py photos`: 1,7 m, look forward, sun high on each location, four views found by census, the same as flight tests. Board: [journal/2026-10-25-objets-sol.jpg](../journal/2026-10-25-objets-sol.jpg), photos on the left.
- **What brings you closer:** the sand sown with scattered pebbles and dry tufts; the grass heirloom of tufts; a spot of rocks in the grass; more blocks at the bottom of the ravines.
- **What remains far away:**
  - the color of the pebbles and rocks, that of the rock of the place, sometimes much lighter than in the photos;
  - the tufts green and fine of a humid climate, where the photo has dry and golden grass, high and dense;
  - at 720 pixels high, a gravel of 1,5 cm rises from the ground only at less than 2 m: beyond that, the gravel is the texture of the ground;
  - no cast shadows: the stage of proximity shadows.

**The floating:** the approach of 200 to 1,5 m, on the scree, at the foot of a wall, and on the sand, grass and bare ground views: no object floats; the ground descends under a foot of 25 % of burial at most, 0,4 px on the screen. At man's height, on the sand, 1 mm at most: the gravel buried of 3 mm hold. The tufts, planted by their foot, are not measured.

**The pop:** the descent of 40 to 3 m on the five same places, pebbles and tufts: 8 800 arrived, at 0,07 px at most; whole, they would arrive at 7,5 to 15,6 px. The strongest growth of a step, 2,1 px, is that of a tuft in grass.

**The jitter,** two of the views, without objects then with, with and without smoothing: grassy ridge 0,01 / 0,07 then 0,01 / 0,05; sand 0,04 / 0,26 then 0,03 / 0,25.

**The cost:** under the load of three other instances, on all four views and one meadow: placement 0,4 to 0,75 ms, 14 to 28 % of land calculation; drawing 0,04 to 0,23 ms, up to 3 700 tufts and 1 500 stones. The tufts, two octaves, add only two slices of the grid; the ground shape is read only for the pebbles.

## Step 3: where there are pebbles, and which ones

The 2026-10-25, in flight: “globally, there are too many pebbles everywhere. Size a little too large "; "it is really gravel that will be found commonly. The larger stones will be less commonly found"; "large areas of grassland, there will be only grass, or large areas of sand". The picture of sand itself seems to him more dense than ordinary soil.

**What determined the presence, before:**
- **the share of each soil in place of the object,** read by `GroundMaterials`: all sand, all bare soil carried pebbles, all grass rocks;
- **spots of 8 to 64 m,** zero on 58 % of soil, for rocks, and clusters of 0,4 to 1,6 times the average for pebbles;
- **no regional field:** nothing complexplanet, except the slope and the shape of the soil; hence pebbles everywhere, barely less in places.

**After, a field of stony debris** (`OBJECT_STONY`):
- **a noise gradient of the planet, from 0,5 to 32 km,** of 0,29 type deviation, the same for any camera; its thin octaves cut the edges of the regions;
- **raised by what removes the ground its fines or brings him debris:** three times the share of scree, the bare ground all the more as the air is dry, the tangent of the slope; 0,22 times their sum;
- **threshold by the limit rule,** `SpreadStep`: debris beyond 0,27, entirely beyond 0,42;
- **it decides if debris exists,** spots and clusters decide where, in; the tufts do not depend on it;
- **in the first pass,** as high as the soils can lift it: regions without debris do not cost exact soil.

**Sizes, offset down:**
- **the gravel under 3 cm is the texture:** the fine tile bears the wavelengths under 3 cm, the sand and gravel scan those of 3 to 50 cm. The octave of 1,5 to 3 cm is removed;
- **sand and bare ground pebbles,** 2 % of the ground at 3 cm, the share fading beyond 8 cm: five times less pebbles at every octave above;
- **grass rocks,** the law of Golombek and Rapp at 0,03, the bottom of the measured sites, instead of 0,08.

**The benchmark,** `tools/banc_objets.py recensement`:
- **the share of debris-free soil,** on the lands of 120 points drawn on the planet, 67 places: 68 % of all soil, 74 % of grasslands, 70 % of sands and bare soils, 11 % of scree;
- **where applicable,** per m² on the ground where the share exceeds 0,5:

| width | sand and bare soil | Grass | scree | photo of sand |
|---|---|---|---|---|
| 3 to 6 cm | 5,2 | 0,25 | 0,84 | 16 |
| 6 to 12 cm | 1,0 | 0,53 | 0,65 | 6 |
| 12 to 25 cm | 0,14 | 0,16 | 0,12 | 0,5 |
| 25 to 50 cm | 0,008 | 0,019 | 0,020 | 0 |
| 50 cm to 1 m | 0,0001 | 0,002 | 0,001 | 0 |

- **In view of the photos:** the rocky sand at the third of the photo for small pebbles, at the sixth of 6 to 12 cm, at the quarter of 12 to 25 cm, 1,7 % of the ground covered against 6 to 8 %; the bottom of the photo, wanted. The rocks of grass, 0,22 per m² from 20 cm to 1 m in spots, against 2 on the photo of a rocky ridge.
- **In view of published laws:** soil fragments have a share about equal to every octave, a desert paving covers up to 65 % of the soil; our rocky soils, 1,7 %, are at the lowest of what is measured, as requested.
- **On all ground,** missing debris including: from 0 to 10°, 2,2 objects per m² and 0,6 % of ground, compared to 71 and 7,3 % at step 2.
- **The hollows:** 6 % of blocks of 50 cm and more; the foot of the real slopes, 58 %.

**At man's height,** `tools/banc_objets.py photos`, six views found by the census, the same as the flight tests: rocky sand, sand without debris near the coast, grass and rocks, dry grassland without debris, bare rocky ground, slope of scree. Board: [journal/2026-10-25-objets-pierrosite.jpg](../journal/2026-10-25-objets-pierrosite.jpg), photos on the left.

**The floating:** the approach of 200 to 1,5 m, on the scree, at the foot of a wall, and on the sand, grass and bare rocky ground of the views: no object floats; the ground descends under a foot of 11 % of burial at most, 0,85 px on the screen.

**The pop:** the descent of 40 to 3 m on the five same places: 8 450 arrived, at 0,06 px at most; whole, they would arrive at 7,5 to 15,6 px. The jitter of the rocky sand, without objects then with, with and without smoothing: 0,02 / 0,16 then 0,02 / 0,13.

**The cost:** under heavy load of two other instances, the calculation of the terrain at 20 to 32 ms: placement 1,5 to 4,6 ms, 6 to 19 % of this calculation, against 14 to 28 % at the 2 step; drawing 0,06 to 0,15 ms. The stone field removes debris-free areas from the first pass.
