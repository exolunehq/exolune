# Search: proximity geometry, cornices and relief by the meter

The October study covers proximity LOD. The radial dry beds entered the terrain in November. The folded-bed candidate below reuses the tectonic terrain and its bed phase. [Geometry classification](geometrie.md)

## Folded bed review

- Soft parts of a rock bed retreat into the ground along its inward normal. The floor, ceiling and roof belong to one connected surface. Their orientations distinguish a ledge from a terrace.
- **Beds are irregular by rule, not by site** (`TerrainBedProfile.hlsli`, `CorniceBedAt`):
  - thickness varies from 5 to 15 m along a monotonic bed coordinate;
  - about two beds in five are hard and keep no recess; the others recess by 50 to 100 %, from a top that varies by bed;
  - beds dip about 5° over kilometres and bend a few metres over 200 m;
  - lenses follow 60 m joints broken by 12 m ones, inside patchy outcrops of about 400 m.
- **One profile for every pass:** the fold atlas, its normal, the walking and flight probes, the far pixel relay and the radial lip all call `CorniceBedSoft`. The radial lip is the same recess in phase with the fold. The former sine lip and its 4 m harmonic drew extra bands under each overhang.
- The retreat starts at a local slope of 0.65 m/m (33°) and reaches full weight at 1.20 m/m (50°). Clearance above local water contributes from 2 to 7 m. Wet ground, riverbanks and city earthworks suppress the fold. A dry lowland escarpment is eligible. Gentle plains retain their channels, banks, dry benches and floodplain relief. [Channel geometry](spec-erosion.md)
- A 2 m stencil measures substrate slope and curvature. Travel is bounded by both 2.2 m and 0.35 times the local radius of curvature. A 32 m fold and the joints interrupt the bed along the wall.
- The renderer stores substrate height, layer shift and the available retreat vector on nested grids attached to a cube face. It blends these quantities across grid levels, then evaluates the layer. The base mesh and its tessellated triangles use that field on shared edges.
- Flight and walking sample the physical field at 0.125 m around the body. Oriented crossings identify the floor, ceiling and roof in a tested column.
- Flight sweeps the surface triangles against the camera sphere or hull ellipsoid. During recovery each tile returns the free interval around the last accepted height, the highest exterior contact and the oriented crossing count. The CPU intersects the intervals for an attached eye and hull. A long shell crossing advances only through its verified prefix.
- Walking samples the same triangles at 0.125 m for the 0.25 m capsule. The controller takes foot and head support from the same free interval. A single camera view cannot establish clearance beneath a ledge.
- The nadir display and the three transport gear-pad readings retain scalar elevations. Use the body interval to measure clearance under a roof. Upper-surface landing and plant roots on an undercut edge remain flight-review cases.
- Reproduce the geometry with `tools/tests/check_flight_contact.ps1`, then `python tools/hydro/surplombs.py --cache x64/Release --images x64/etude-surplombs --coast-refinement`. Use native seed-zero tectonics, volcano, climate and erosion caches. The local images draw the same triangles as the contact fixture.
- Run the actual GPU queues with `python tools/tests/contact_columns.py --exe x64/Release/MyPlanetEngine.exe --out x64/etude-surplombs/contacts --run` in a free GPU slot. Use a fresh output directory. The report records both sphere sweeps, the walking clearance and the exact executable and shader hashes.
- The motion route approaches one coastal lip at F1–F4 and one inland lip at F5–F8, from roughly 90 m to 5 m slant range. Each group keeps its sun fixed. F9–F12 cover a dry plain, a lagoon, the coastal cavity and a river. [Motion route](../tools/tests/2026-11-30-corniches-mouvement.txt)
- In the approach and retreat, follow a point on the front and one on the underside while the camera remains clear of the rock. The two-sun route provides complementary close views. [Close views](../tools/tests/2026-11-30-corniches.txt) · [Measured intersections and movement controls](log/recherche-geometrie-proximite-historique.md)

## Continuous terrain in the literature

- **Persistent grid mapping,** Livny et al. 2008: a grid attached to the camera, projected on the ground, moved in height by the ground. It's our slippery slope.
- **Its known defect:** the tops slide, tops and crests sparkle.
- **The remedies published,** Houska 2020: spread the vertexes to choose the right level of filtering, look for edges near the camera, consistency from one frame to another. They reduce the defect without removing it.
- **Our own calculation confirmed this:** no reconstruction stabilizes the waves from 2 to 3 grid cells; only filtering removes them.

## 3. Comparative techniques

### Continuity of level of detail

- **CDLOD,** Strugar 2010.
  - A quadtree of fixed grids. Each vertex blends into the coarser level on the last 15 to 30 % of its range, according to its own distance.
  - The relief is read in fixed points: no slipping.
  - Our POC, `piste/sommets-fixes-etape3`: no slit or seam, but variable cost, calculation 4 to 5 times more expensive near the ground, 34 % of images at-shocks.
- **Geometry clipmaps,** Losasso and Hoppe 2004; on GPU, Asirvatham and Hoppe 2005.
  - Nested grids of fixed size, centered on the observer, each set on its own pitch.
  - A transition strip at the edge of each layer blends the geometry to the coarser layer.
  - Constant cost per construction.
  - Close to the ground, Losasso and Hoppe synthesize the finer levels by a noise fractal: it is exactly an addition of detail.
  - Our test “by notches” caled the whole face by steps, without fade: the steps were visible.
- **Hardware tessellation.**
  - Battlefield 3: moving through the height field in DX11; the factor keeps a constant triangle width on the screen.
  - Ghost of Tsushima: dynamic terrain tessellation; the rocks of the cliffs are models in their own right. Ghost of Yōtei: a terrain tessellation system, for detail and deformable snow.
  - The known trap: a fractional factor slides the new vertices, and the displacement amplifies this slip. An entire factor blows up. Remedies: fixed factors or vertices blending, filtered movement at the cut step.
- **Far Cry 5:** a GPU pipeline for detail selection, sorting, and height field sewing, which hosts generated cliffs and moving geometry. The cliffs come from Houdini tools. Details are not public.
- **Nanite tessellation,** Unreal 5.4; Karis, “Nanite + Reyes”, 2026.
  - Patches are cut down to one pixel step; the displacement is evaluated at each cut vertices.
  - The error measurement of the detail choice ignores displacement; it is scalar, bounded by a given range.
  - The straight discontinuities stretch the triangles beyond 64 pixels and tear the surface.
  - Nothing published on temporal stability.
- **Virtual Heightfield Mesh,** Unreal: a quadtree read in a virtual height texture, with a target size on the screen. Experimental, made for pre-calculated data.
- **Competing binary trees,** Dupuy et al. 2020; Benyoub and Dupuy 2024; Unity 2021.
  - An adaptive bisection on GPU, cut according to the length of the edges on the screen. Update in less than 0,1 ms; planetary scale, double precision.
  - Unity: 256 triangles per sheet, triangles up to 1,5 cm, micro-displacement of materials.
  - Only one cut level per frame: the tree is kept from one frame to the next. Jumps are not processed.
- **Mesh shaders,** DirectX 12: triangle groups generated on the GPU without stored buffer. Another way to amplify the grid cells nearby; assumes a GPU DirectX 12 Ultimate.
- **Star Citizen:** parallax on the ground, objects fade into the ground by depth, detail set in polygons per pixel. Rocks and cliffs are placed objects.
- **Outerra:** a horizontal fractal shift on the slopes, depending on the filtered slope, from 19 to 76 m. The author writes that he does not yet make real cliff walls or canyon.

| Technical | Birth of the retail | Stability | Cost | With our sliding face |
|---|---|---|---|---|
| CDLOD | Continuous melting by vertex | fixed points | variable with the number of tiles | POC closed: at-shocks |
| Geometry clipmaps | faded in one band per level | fixed points | constant | possible in proximity layer; sewing to be done |
| Hardware tessellation | continuous or melted factor | slide if fractional | moderate | possible, fixed factor near camera |
| Nanite tessellation | pixel pitch cut | Not published | high, GPU | the idea alone: cut to pixel, move cheap |
| Concurrent binary trees | pixel cut-out, one level per frame | fixed points, unprocessed jumps | < 0,1 ms update time | maintained: contrary to concept |
| grid cells amplified, proposed | 8 sub-grid cells, 7 to 13 px | slides with base, filtered | constant | direct: a grid by grid cell |
| Fixed proximity grid, folding | faded by distance | fixed points | constant | sewing with sliding mesh |

### Vertical or vector movement

- **A height field does not have a overhang.** On a slope wall m, a horizontal retreat r is equivalent to a height r·m: a hard bed can advance, but not overhang. Our stands did so.
- **The movement along a smoothed normal,** on 32 grid cells at least as `RELIEF_NORMAL_CELLS` of the relief of materials, removed, makes overhangs with respect to the vertical, without folding:
  - as long as the recoil remains below the radius of curvature of the smoothed surface;
  - and as long as the wall has enough vertices in height. The current mesh has only two or three; amplified 8 times, it has 16 to 24.
  - It extinguishes at the edges between wall and plateau, where the curvature is strong.
- **The displacement triplanar,** Weiss et al. 2020: Extruded geometry along steep slopes by tessellation, including overhangs and blocks, without explicit triangulation.
- **Inclusive games pose items:** Ghost of Tsushima Cliff Rocks, Far Cry 5 Procedural Cliffs, Horizon Zero Dawn GPU Placement. This is our option of the sown rocks, `log/spec-parois.md`, to keep for later.
- **Offline tools:** Gaea's `Stratify` breaks the strata into independent plates, not terraces.
- **The materials remain decided on the field only** (`principes.md`), never on the share carried by the mesh.

## 4. Natural cornices

### What geomorphology says

- **The hard beds hold on cliffs, the soft beds on slopes.** Sandstones and limestones make the cliffs; clays, slopes (NPS, Grand Canyon).
- **The soft digs under the hard:** it retreats faster and undermines the benchmark above. The lip advances overhanging, then falls by blocks bounded by diaclases (Wingate sandstone).
- **A hard bed cliff retreats at the pace of its soft base,** and its debris reinforces the slope below (Ward and Anderson; Howard).
- **At the foot, the scree:** a slope at the angle of scree, 34° at our place, the `WALL_REPOSE` of the withdrawn stands. It buries the bottom of the wall and its cornices.
- **Along itself, a cornice varies:**
  - its advance follows the thickness of the hard bed and the contrast of hardness, which change: the lenses;
  - the ravines cut it in a V;
  - the diaclases cut it into blocks, some of which are missing, with their scar;
  - The replants carry debris and vegetation.

### Procedural approaches

- **Paris et al. 2019:** a rock resistance ρ(p) function of altitude, therefore in strata, deformed by folds and faults. Erosion removes from the surface `f_D·(1 − ρ)`: soft rock retreats, hard rock advances. Hence layered cliffs and overhangs. Offline, about one million requests per second.
- **Paris et al. 2020:** implicitly block walls bounded by fractures.
- **Peytavie et al. 2009:** piles of stones, therefore scree, by periodic paving.
- **Cordonnier et al. 2018:** deep layers raised and eroded; strata pleated on the cliffs.
- **Jones et al. 2010:** alteration by curvature: alveoli in the hollows, rounded bumps.

### Other relief of the same kind

Each item is a planetary rule for metre-scale relief that a height field cannot draw. Ordered by visibility in flight.

- **Sea cliffs:** a wave-cut notch at the water line, sea caves, stacks and a boulder beach. The fold is suppressed from 2 to 7 m above water, so the most viewed cliffs lack their most typical overhang. The notch follows the water stage, not the beds.
- **Scree at the foot of walls:** debris at `WALL_REPOSE` buries the lower beds and breaks their continuity. Instanced blocks, as in the rendering study.
- **Fallen blocks under a lip:** where a lens ends, blocks lie below with a pale scar above.
- **Gullies:** ravines cut each cornice in a V and stop it.
- **Geology:** beds belong to sedimentary rock. Volcanic slopes need lava-flow fronts and columnar joints instead. Gate the beds by rock type.
- **Dip slopes:** with dipping beds, a ridge has a gentle slab side and a cliff side (cuesta, hogback).
- **Gentle slopes, 20 to 33°:** outcrop benches and terracettes, below the fold's slope threshold. Hills look moulded without them.
- **River banks:** an undercut outer bend and terraces. Riverbanks suppress the fold today.
- **Ridges under snow:** a snow cornice on the lee side.
- **Airless moons:** no beds. Crater rims, ejecta blocks and regolith.

## 5. How to measure

### What others do

- **Few published protocols:** articles on Nanite and competing binary trees do not cipher temporal stability.
- **Public tools:**
  - ꟻLIP, NVIDIA 2020: the difference perceived when switching between two images;
  - ColorVideoVDP, Mantiuk et al. 2024: the visibility of defects that vary over time;
  - Schwarz and Stamminger 2009: a predictor of detail jumps, validated by a user study.
- **The common practice:** freeze the level of detail, scan it with a fixed camera, compare images. This is the principle of the benchmark arrival.

The current witnesses and flight route are listed in the [folded bed review](#folded-bed-review). The original experiment sequence and retired coordinates are archived with the [October proposal](log/recherche-geometrie-proximite-historique.md#october-research-notes).

### Proposed criteria

- **No visible appearance:**
  - at the finish benchmark, no step more than 2 times the median pitch of the reference, on the six walls;
  - Total mutation not more than +10 % on the reference;
  - both witnesses must exceed these thresholds. Otherwise the benchmark is not sensitive enough, and we review it before judging.
- **A flicker not above today:** at most +5 % with smoothing, the noise measurement, and +10 % without, on all six positions.
- **Appearance:** no p95 of quality benchmark degraded by more than 10 % (`AGENTS.md`); straight segments of rock views at most those of reference.
- **Consistency:** average altitude in descent to 1 % near, rock share to 0,5 point near.
- **The shapes:** the distribution of the lengths of the hollows in the photos; no continuous hollow on more than half the width of a wall.
- **Cost:** less than 1 ms at all near the ground.
- **In flight:** the user judges the cornices "drawn correctly", without mutation at the last moment, beautiful at all approaches.

## 6. Sources

**Continuity of level of detail**
- Strugar 2010, CDLOD, article and code: https://github.com/fstrugar/CDLOD
- Losasso and Hoppe 2004, Geometry clipmaps: https://hhoppe.com/proj/geomclipmap/
- Asirvatham and Hoppe 2005, GPU Gems 2, Chapter 2: https://developer.nvidia.com/gpugems/gpugems2/part-i-geometric-complexity/chapter-2-terrain-rendering-using-gpu-based-geometry
- Livny et al. 2008, persistent grid mapping : https://link.springer.com/article/10.1007/s00371-007-0180-1
- Houska 2020, Improved Persistent Grid Mapping : https://www.cg.tuwien.ac.at/research/publications/2020/houska-2020-IPGM/
- Dupuy et al. 2020, Concurrent Binary Trees : https://diglib.eg.org/handle/10.1145/3406186
- Benyoub and Dupuy 2024, CBT for Large-Scale Game Components: https://arxiv.org/abs/2407.02215
- Deliot et al., Unity, SIGGRAPH 2021, terrain tessellation by CBT: https://www.advances.realtimerendering.com/s2021/Siggraph21%20Terrain%20Tessellation.pdf
- Microsoft, mesh shaders : https://microsoft.github.io/DirectX-Specs/d3d/MeshShader.html

**Engines and games**
- Widmark 2012, Terrain in Battlefield 3 : https://media.contentapi.ea.com/content/dam/eacom/frostbite/files/gdc12-terrain-in-battlefield3.pdf
- Moore 2018, Terrain Rendering in Far Cry 5 : https://gdcvault.com/play/1025261/Terrain-Rendering-in-Far-Cry
- Carrier 2018, Procedural World Generation of Far Cry 5 : https://gdcvault.com/play/1025557/Procedural-World-Generation-of-Far
- Pohlmann 2021, Samurai Landscapes, Ghost of Tsushima : https://gdcvault.com/play/1027352/Samurai-Landscapes-Building-and-Rendering
- PlayStation Blog, Ghost of Tsushima effects, tesselated terrain and cliff rocks: https://blog.playstation.com/?p=345372
- PlayStation Blog 2025, Ghost of Yōtei, terrain tessellation: https://blog.playstation.com/?p=411201
- van Muijden 2017, placement GPU d'Horizon Zero Dawn : https://www.guerrilla-games.com/media/News/Files/GDC2017_VanMuijden_GPUBasedProceduralPlacementInHorizonZeroDawn.pdf
- Karis 2026, Nanite + Reyes : https://graphicrants.blogspot.com/2026/02/nanite-reyes.html
- Epic, Nanite and the landscapes: https://dev.epicgames.com/documentation/unreal-engine/using-nanite-with-landscapes-in-unreal-engine
- Epic, Virtual Heightfield Mesh : https://dev.epicgames.com/documentation/unreal-engine/API/Plugins/VirtualHeightfieldMesh/UVirtualHeightfieldMeshComponent
- Star Citizen, interview with Sean Tracy on parallax: https://gamersnexus.net/gg/2636-citizencon-parallax-occlusion-mapping-sean-tracy-interview
- Star Citizen, Planet Tech v5: https://starcitizen.tools/Planet_Tech_v5
- Kemen 2009, Outland, Horizontal fractal displacement: https://www.gamedeveloper.com/programming/horizontal-fractal-displacement
- US Patent 10229536, fractional tessellation vertices movement and sliding: https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/10229536

**Cliffs, vector shift, filtering**
- Weiss, Bayer and Westermann 2020, Triplanar Displacement Mapping: https://diglib.eg.org/handle/10.2312/egs20201016
- Paris et al. 2019, Terrain Amplification with Implicit 3D Features : https://hal.archives-ouvertes.fr/hal-02273097
- Paris et al. 2020, implied block walls: https://hal.archives-ouvertes.fr/hal-02926218
- Peytavie et al. 2009, pile of stones: https://diglib.eg.org/handle/10.2312/CGF.v28i7pp1801-1809
- Cordonnier et al. 2018, Sculpting Mountains : https://hal.archives-ouvertes.fr/hal-01517343
- Jones et al. 2010, alteration of rocks by curvature: https://scholarsarchive.byu.edu/facpub/110
- Gaea, Stratify : https://docs.quadspinner.com/Reference/Erosion/Stratify.html
- Dupuy et al. 2013, LEADR mapping : https://perso.liris.cnrs.fr/victor.ostromoukhov/publications/pdf/SAsia2013-LEADR.pdf
- Bend Studio, contact shadows on screen: https://www.bendstudio.com/blog/inside-bend-screen-space-shadows/

**Geomorphology**
- NPS, the geology of the Grand Canyon: https://www.nps.gov/grca/planyourvisit/upload/life_geology.pdf
- Ward and Anderson, retreat from the cliffs at bed hard: https://www.colorado.edu/program/hydrosciences/2018/08/23/retreat-rates-and-controls-form-hard-capped-cliffs-plateau-country
- Howard 2004, slopes of Colorado plateau under hard bed: https://gsa.confex.com/gsa/2004AM/webprogram/Paper75355.html
- Wingate Sandstone, sapping and diaclase falls, secondary source: https://moabhappenings.com/Archives/Geology202402-WingateSandstone.htm

**Measure**
- Andersson et al. 2020, ꟻLIP : https://research.nvidia.com/labs/rtr/publication/andersson2020flip
- Mantiuk et al. 2024, ColorVideoVDP : https://arxiv.org/abs/2401.11485
- Schwarz and Stamminger 2009, predict detail jumps: https://cris.fau.de/publications/118172384
