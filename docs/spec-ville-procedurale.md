**Generated architecture and solarpunk settlements**

## Pedestrian contact and gardens

- The [city review recipe](../tools/city/README.md#pedestrian-review-bank) starts from a cooked parent. It preserves building geometry, support surfaces, all LODs, material slots and source hashes.
- Fit the last apron under the sampled lip of the first opaque tread. Keep the curb off that lip. Leave the facade on its normal before turning toward the network. A terminal has separate flight and public gates.
- Vary access width by use. Reserve a place to wait beside busier doors. Keep benches and planting islands outside through routes.
- Rasterize the union of actual walking triangles and occupied footprints. Sample continuous clearance, mowing, beds and tree allowance across shared page borders. The renderer falls back to the original mask on banks without `gardens.bin`.
- Group public waiting seats separately from private lounges. Reject unsupported seats or placements that exceed the space reserved for the original group. Move the setting with its table when clearing a double lounge.
- Resolve walls, moving leaves and solid furnishings in their actual storey. Derive local vertical contact spans at 7 cm spacing from the first mesh level. Query the placed transform independently of visual LOD.
- Check both directions after furnishing. A door that swings across a corridor must be closed to use the space behind it.

**Scope and status**

- The [default bank](../assets/banques.json) includes the furnished series, walkable interiors, two open planted benches, the connected path network and a matched garden field.
- The settlement is finite. Global streaming is separate work. The [city history](log/ville-procedurale-historique.md) records the original neutral kit and exterior review.
- Keep the original building geometry and authored contact proxies. For large structures without proxies, split LOD0 into reachable upper faces and barriers within the collision budget. Use the same finishing faces for [footsteps](spec-marche-ambiances.md#foot-contacts).
- Fit the seat surface from the median top of a 21 cm patch. The visible cushion scales with the prop. Eye clearance follows the player.
- Keep the authored front on a single chair or straight row. For a curved row, sample both shin corridors on the LOD0 contact grid towards the opening. Use the fitted front for reach, posed knees and seated view.
- Static crowd waypoints are neighbourhood hints. Reserve the nearest free public place with leg clearance before fitting other standing positions and walking loops. Omit a seated pose when no place remains. Ship sequences keep their own moving coordinate frame.
- Art and performance acceptance remain false until reviewed for the exact bank.
- The approved braided-archipelago plan has 23 sectors and three stations. Exact model and placement counts belong to the current external production report.
- Release x64 builds; CPU placement checks cover four seeds; hidden native views cover dense housing, paths, common gardens, transport and distance.
- No downloaded architectural mesh is used.
- Since 2026-11-10 a building's form comes from a generated first draft; see [generated first-draft buildings](#generated-first-draft-buildings). Since 2026-11-11 every city asset follows it, furniture and transport included.
- Main integration initializes erosion before city terrain exports and preserves the separate lunar contact frame. The integration route is `tools/tests/2026-11-09-ville-main.txt`.
- Native evidence certifies its recorded executable and terrain snapshot. Re-export support and repeat placement/review when the terrain field changes; merging renderer code does not update an existing bank.
- This extends the [local production contract](spec-pipeline-creation3d.md); it does not route buildings through botanical leaf, root or wind processing.

**Authoring acceptance and retained control**

- No faithful production house has passed the artistic gate yet. The user rejects the continuous-domain pair for drift from the original design.
- `E:/ExoluneAssets/house-finish-2026-11-08/candidate-17/bank` remains a reproducible technical control. Its topology, LOD/contact checks and native captures do not establish design acceptance.
- Counts, twenty capture judgements and prior review status are retained in [architecture history](log/generation-architecture-historique.md) and the external delivery reports.
- Follow the revised [method decision](recherche-generation-architecture.md): review source fidelity before reduction and production promotion. The user now requests exploratory house and public-building series; that authorization does not close their artistic gate.
- The shared cooker, material pipeline, terrain placement and native-review tools remain reusable.
- The user now requests native integration and a test launch. This authorizes a new review bank, while art and performance acceptance remain false.

**Original-reference neutral master**

- `assets/city/shell-house-reference-master.json` pins the original board, metre-scale profiles and five review cameras.
- `reference_house_domain.py` extends independent outline controls across the structural ribbons. Shared analytic depth surfaces preserve the living/upper-wing setback and avoid ripples from inconsistent boundary depth.
- `reference_house_master.py` joins those ribbons with curved spans and explicitly modelled lips. Transverse apertures open the right support and upper side.
- One structural mesh owns the shell junctions. Vertical glazing, sun blades and the living-room return intersect the actual support surface; entry steps follow the terrace boundary.
- Closed Boolean operands and bounded subtraction volumes are checked before fittings. Reject disconnected parts, nonmanifold edges and degenerate triangles before source export. Preserve smooth structural normals through triangulation, then verify the reimported object rather than its individual material primitives.
- The generated mesh is an unreduced shape master, not the 60,000-triangle game LOD0. No production-budget or performance pass is claimed.
- Front, side, rear, oblique and entry views use constant grayscale materials and Cycles on the CPU. Opaque glazing is a neutral study convention, not the proposed final glass material.
- Source snapshots, original/recipe/tool/mesh hashes and captures remain under `E:/ExoluneAssets/house-master-2026-11-08`.
- The rear and lateral construction are inferred where the concept panels do not specify consistent depth. Artistic acceptance remains pending.
- See the [isolated command](../tools/city/README.md#original-reference-neutral-master). This stage cannot cook a bank or generate variants.

**Neutral architecture series**

- `assets/city/neutral-series.json` pins three original boards and the exact retained house GLB.
- `produce_series.py` authors, reimports, renders and inventories eight neutral sources through a repeatable CPU command.
- These immutable neutral sources are independent of their reduced runtime derivatives.

| Family | Master/control | Variants | Total |
|---|---:|---:|---:|
| Shell houses | 1 retained house | 3 new | 4 |
| Civic forum / shared garden | 1 new master | 1 new | 2 |
| Collective greenhouse | 1 new master | 1 new | 2 |
| Total | 3 | 5 | 8 |

- Houses vary horizontal proportions, upper-storey height and fitted sun-fin count. A shared invertible mapping carries the shell, openings and fittings together.
- The transition lies outside inhabited panes. Each glazing region remains affine and planar; normals use the inverse-transpose Jacobian.
- Reject a non-positive Jacobian or sampled junction shear above 1.25. Large wing translations need a reconstructed junction, not more stretching.
- Civic buildings use a new three-aperture structural domain, independent front/rear depth, side openings, fitted facades and a guarded forum stair/gallery.
- Fit facade heads and end bays to the actual aperture. A central pane group with open wedges at its jambs is not a completed facade.
- Greenhouses use one connected curved frame with real pane apertures, conforming roof glazing and formed cultivation troughs. Width, height, length and bay count vary independently.
- Approach steps follow the actual chamfered terrace contour. Do not hide a mismatched straight stair inside the foundation.
- Recover glTF seam vertices before cleanup. Rotate a near-coplanar sliver diagonal without moving endpoints when edge collapse would exceed the 0.1 mm bound.
- Source export and exact GLB reimport independently check component count, closure and collapsed faces. Render front oblique, rear oblique and entrance views for every source.
- Keep one judgement per exact capture. A parameter-valid model can still have an unacceptable fold or a weak silhouette.
- `series.json` records source dimensions, triangle counts and review hashes. `index.html` presents the real renders and source downloads.
- The 180,000-triangle master ceiling bounds authoring only. The existing 60,000-triangle building LOD0 gate still applies at cooking.
- Hidden-side design remains inferred. Neutral review and topology do not establish production art or performance acceptance.
- Evidence: `E:/ExoluneAssets/architecture-series-2026-11-08/series-v3`; rejected intermediate studies remain in the parent directory.
- Reproduction: [neutral series command](../tools/city/README.md#neutral-architecture-series).

**Native series integration**

- `integrate_series.py` maps the eight exact sources through `assets/city/series-runtime.json`.
- `prepare_series_runtime.py` reduces only dense structural surfaces to a 54,000-triangle target, below the shared 60,000-triangle ceiling.
- The four houses and two civic models retain 54,000 triangles each; the two greenhouses retain 21,288 and 23,944 triangles.
- Fitted panes, door leaves, opening controls and entry steps remain intact at LOD0.
- Transfer source normals, recover glTF seams and check manufactured topology and sampled surface error before cooking.
- The six structural reductions have sampled surface p95 below 0.14 mm; this is a geometric check, not a visual or performance verdict.
- Assign the shared material palette and metric texture coordinates. Common normal/roughness detail and indirect-only source visibility add shading without more geometry.
- The standing approach datum is in front of the actual closed leaf and projecting frame. Access is independently ray-tested before the planner uses that datum.
- The bank retains all unchanged generated sources; copied caches are accepted only when common cooker signatures match.
- Five source-derived LODs and the common four-seed placement checks apply to the complete bank.
- House selection uses the available house/courtyard families. Every mapped variant must occur in the final review layout.
- `review_native.py --series` frames all eight new models, two entries and two city-scale views from actual placement and source dimensions.
- GPU review and the visible launch wait for other active rendering jobs. CPU preparation does not reserve the GPU.
- Current candidate: `E:/ExoluneAssets/city-series-2026-11-08/candidate-02`. Native evidence and final delivery status belong to its external reports.
- The selected review bank contains 127 buildings and 359 total instances. The eight mapped sources occupy 32 building placements.
- `native-selected` retains twelve inspected native views and their original capture protocols. `tools/tests/2026-11-08-ville-serie.txt` reproduces the selected user route.
- Reject foliage-obstructed review cameras and inspect another existing placement. Capture selection preserves native pixels and the same engine, bank, shader and texture hashes.
- The first material pass has opaque exterior glazing. Service-wall faceting, bright marks on the timber return, heavy civic arches and high-contrast distant collective outlines remain observed finish limitations. This is not an AAA or final art acceptance.
- Art acceptance, requested performance measurement, city impostors and planetwide streaming remain separate gates.
- Reproduction: [integration command](../tools/city/README.md#integrate-a-neutral-series-into-the-city).

<a id="generated-first-draft-buildings"></a>

**Generated first-draft buildings**

- The user requires this route since 2026-11-10. A generative 3D model supplies the form; local passes only clean, scale, reduce and fit it.
- Directed and procedural Blender authoring is no longer a source of form. The neutral series stays in the bank until generated sources replace it.
- `assets/city/generated-buildings.json` pins each board or variant reference, edited input image and draft with their hashes; the first batch also pins its retopology.
- Clean the board view first. An image edit removes plants and outdoor props and keeps shapes, proportions and camera. It keeps the furnished interior visible behind the glazing, for [baked interiors](#baked-interiors); the current house predates this and used closed glazing.
- Generate with Tripo H3.1 and detailed geometry. Keep the dense draft, about 1.95 M triangles, as the immutable form master.
- Since 2026-11-11 `generated_source.py` reduces the draft itself in Blender: 56,000 triangles for a building, 11,000 for furniture. The draft keeps its 2,048-pixel colour, normal and metal-roughness maps.
- Tripo retopology v3.0 is no longer used: its limit is 20,000 triangles, and it bakes normal and metal-roughness at 1,024 pixels. The first batch's eight families were rebuilt from their drafts. The user validated this change on 2026-11-11.
- Reserve: on 2026-11-10 a plain collapse of the closed-glazing house draft to 60,000 triangles dented panes and shells. On the interior-visible families at 56,000, street-distance captures show no dent; review grazing light up close.
- `generated_source.py` turns that mesh into a city source: entrance towards local −Y, metric height, ground datum, separated door leaf, fitted threshold and pull.
- Furniture, canopies and transport structures carry no entrance. `length_m` scales a beam segment by its length; `anchor` `top` hangs a cabin from its beam datum, `centre` centres a beam on it.
- Set the metric height from a human-scale feature. The house uses a 2.2 m door, giving 8.1 m overall. The service's own size estimate ranged from 3.5 m to 7 m.
- A generated wall is rarely square to the facade. Put the standing datum in front of its nearest point, then run the common nine-ray approach audit.
- `integrate_generated.py` pins every other source, reuses verified caches and runs the common producer.
- The source enters the common cooker unchanged: five LODs and ambient visibility.
- A displayed draft atlas is block compressed (`bc.py`): 2,048-pixel BC1 colour and BC5 normal, 1,024-pixel BC1 metal-roughness, about 9 MB per building with mips. The 1,024-pixel RGBA8 layers it used took 16.8 MB.
- These atlases sit in their own arrays (`atlas0-2.bin`, `CITYATL1`); a material names them with `texture.w` −1. Class masks, interiors and depth stay uncompressed: block compression would break their signed distances and 16-bit depth.
- Rejected on the house board: P2 native low-poly, a hollow shell with an open rear; and a plain local collapse of the dense draft, which dents the panes.
- Current witness: `shell_house` at 17,546 / 10,545 / 5,296 / 2,147 / 798 triangles. Its source is unchanged since `candidate-01`.
- In game the house matches the board at street distance, from the board's own angle and from the rear.
- Variation rule, decided 2026-11-11:
  - Form variety comes from families. Each family starts from its own generated image, made ready for reconstruction: the isolated building without plants or outdoor props, its furnished interior visible behind the glazing.
  - The user makes these images with ChatGPT. Spend no Tripo credits on images.
  - Draw one draft per family. Draw again only after a failed review; do not buy several candidates up front.
  - Families need not share an architectural language.
  - Instances vary procedurally and never change a generated form: orientation and mirror, garden and vegetation, colour within the material classes, solar panels, lighting and terrain fit.
  - Neighbouring placements never share a family.
- New families use H3.1 with detailed geometry and image autofix. Standard texture suffices: the city reads the atlas as material classes.
- The user validated the generated route on 2026-11-11, including clean views and variants made in ChatGPT by the agent ([procedure](../tools/city/README.md#clean-views-and-variants-with-chatgpt)). Open: close-range detail, too soft on every generated family.
- First family batch, 2026-11-11: four houses and four collectives replace neutral sources. Houses: `patio_house` (patio central), `shell_tall` (tour panoramique), `shell_duplex` (maison en terrasses), `shell_crescent` (maison en aile). Collectives: `ribbon_apartments`, `ribbon_tall`, `ribbon_garden_steps`, `ribbon_crown`.
- Each family had one clean view made in ChatGPT, one H3.1 draft and one retopology: 680 credits for the batch.
- Tripo returns these drafts with the image's facade towards +X: `yaw_degrees` −90 turns it towards −Y.
- Retopology at 20,000 triangles keeps a four-storey collective's ribbons, balconies and glazing at street distance. The texture carries railings and mullions.
- An entrance without a separable leaf, such as a patio or a glazed lobby, sets `"open": true`. The source fits a glazed leaf, a pull and a threshold at the nearest facade point: the detail contract requires a door on every accessible entrance.
- The entrance probe ignores rays that pass through small holes in a reduced glazed front; it needs three hits of fifteen.
- The class reading assumes closed, opaque glazing. A draft made from a view with visible interiors paints rooms on its glazing, and those texels read as timber or shell: 59 % timber on `shell_tall`. These sources set `"surface": false` and display their atlas until their windows are found and their rooms baked.
- Still open: the user's judgement. Art and performance acceptance stay false.
- Routes: `tools/tests/2026-11-10-maison-generee.txt` and `tools/tests/2026-11-10-maison-de-pres.txt`. Method and pilot results: [architecture method decision](recherche-generation-architecture.md).
- Second batch, 2026-11-11: every remaining recipe asset is generated. 33 clean views made in ChatGPT, 18 from board panels and 15 as family variants, then one H3.1 draft each: 1,650 credits.
  - Public: `civic_petals`, `civic_workshop`, `community_market`, `nested_greenhouse`, `greenhouse_long`, `space_terminal`, `asymmetric_hangar`, `water_tower`.
  - Housing: `shell_courtyard` and seven collectives, `ribbon_cascade`, `ribbon_compact`, `ribbon_fan`, `ribbon_low`, `ribbon_helix`, `ribbon_lantern`, `ribbon_twin_loft`.
  - Transport: `interlaced_station`, `garden_station`, `panoramic_train`, `viaduct_ring`, `canopy_guideway`.
  - Furniture: `solar_canopy`, `agri_canopy`, `planted_bench`, `planted_bench_wild`, `petal_lamp`, `wayfinding_leaf`, `drinking_fountain`, `rain_garden`, `rain_garden_long`, `growing_bed`, `irrigation_node`, `service_cabinet`.
- Furniture sets `align`: a three-quarter draft can come out turned, so the source squares it to its smallest rectangle, long side along X.
- The viaduct ring keeps yaw 0: its plane must face along the beam. `canopy_guideway` is now a 13.5 m segment; the planner repeats it along the rail, one length of arc apart. A continuous guideway model, longer than 200 m, is still placed once.
- The procedural kit stays the reproducible control; no city asset in the bank comes from it any more.
- Banks: `delivery-04` on the hill site, 127 buildings; `delivery-04-plat` on the flat site, 134 buildings, three stations, 69 beam segments, 14 rings, 4 cabins. Routes: `tools/tests/2026-11-11-ville-generee.txt`, `tools/tests/2026-11-11-metro-aeroport.txt`.
- Limits: station platforms are not yet fitted to the beam datum; the beam passes over their roofs. The 65 m terminal, the long greenhouse and the stations find no place on the hill site. Glazing still displays the draft's painted rooms.

<a id="baked-interiors"></a>

**Baked interiors**

- For an exterior-only draft, bake the room behind its glazing. The tested living room alone holds 313,000 triangles, 17 % of its draft.
- `tools/city/interior_bake.py` looks into one room orthogonally from its window plane, inside an oriented box. The layer's RGB holds the draft's colour; A holds the first-hit depth over the box depth.
- The cooker also packs that depth on 16 bits into the normal layer: high byte in R, low byte in G. Eight bits step by 2.7 cm over a 7 m room, and a grazing ray turns those steps into rings.
- Crop the box inside the room. A curved shell surface grazing the window plane leaves rings too: the current bake skips the sibling draft's curved end and stretches by 1.18 into the window.
- `assets/city/generated-buildings.json` pins each bake under `interiors`: image hash, draft box, and window box in the source's metric model space.
- The cooker stores each bake as one texture layer and one record after the shell's class materials. The shell names its first record and their count.
- On a glazing pixel inside a window, the shader marches the room's height field: 12 to 96 steps by incidence, 4 bisections and a linear intersection, filtered by the window's screen gradients. Panes outside every window keep the procedural rooms.
- A ray leaving through a side, the floor or the ceiling meets the shaded mean colour of the bake's edge.
- Daylight through the tinted pane scales the draft's painted room. A lit room adds a warm lamp at dusk.
- Current witness: `shell_house`, living room, bank `candidate-03`. Prototype only: the bake comes from a sibling draft of the same board, task `3fb50153`, because the house in game was drafted from a view with closed glazing.
- Still open: automatic window detection, removing the interior from the shell before retopology, the bedroom, and the user's review in game.

<a id="generated-shell-surfaces"></a>

**Generated shell surfaces**

- A displayed atlas is blurred at walking distance: the house has about 4 cm per packed texel. Its glazing was paint and its light lines were dark.
- The atlas now names materials and is not displayed. `surface_classes.py` reads one class per texel: shell, timber, glazing, light, solar and cladding.
- `assets/city/generated-buildings.json` holds the shared rule under `surface`: a reference colour and an allowed orientation per class. A building may override it.
- A rule may leave a class out: it is never read. A rule may override the class kit under `kit`: roughness, metal, detail tile and atlas normal strength ([lunar spaceport](#lunar-spaceport)).
- A light is a lamp. With `bar` on the light class, a lit region stays a light if it is at least `bar` times longer than wide, or if `core` of its texels pass the lightness `core_lightness`: a beacon. A flat, compact lit region is painted glow and takes the classes around it. Shape decides, not thickness.
- Hazard paint is a pattern. With `stripes` on the timber class, a window of `texels` holding a warm colour and a dark one, each over `share` of it, with their soft borders over `edges` of it, is paint. A class whose kit sets `paint` shows the draft's own colours.
- Regolith is one coat. With `islands` and `bevel` on the cladding class, shell is first cut along the edges of the draft's normal map (`bevel`, the turn of its normal). A compact shell patch whose free border is cladding is then a highlight and becomes cladding, where cladding may lie, even where it touches a strap. A patch bevelled on more than `bevel_share` (60 %) of its border is a part of its own, a strap, and stays. The same holds the other way for a patch of cladding on the shell under `stains` texels: a stain painted on steel. Stains stay small: a chart's piece of the coat can be large and bordered by steel paint. Without a normal map, nothing changes.
- Read hue first: lightness weighs a quarter. A draft paints light and shadow into its colour.
- A painted region has a painted border. A region that fades on more than 60 % of its border is a highlight or a shadow and returns to the unread set.
- A wide unread zone continues the readable surface it touches most. Strokes thinner than 8 texels are shared out from both sides.
- Orientation decides last. Glazing needs a wall; the glazing colour on a soffit or a reveal is cladding. Solar skin faces the sky. No class is asserted as a second choice.
- Borders are then smoothed by a majority window. Light lines keep their width.
- `integrate_generated.py` copies the rule into the recipe entry. The source and its hash do not change; the cook stamp includes `surface_classes.py`.
- `materials.py` packs one signed-distance mask per class over ±4 texels: four in the third map of the building's layer, cladding in the alpha of its colour map.
- The building's material has role 24. Its class materials follow the kit, so existing material slots keep their numbers.
- Each class keeps the draft's median colour, bounded as an albedo. Two shared 2 m detail tiles modulate it: `plank_timber` and `shell_plaster`, generated with matching height, normal and roughness.
- `CityGenerated.hlsli` thresholds the masks with one pixel of antialiasing, so borders stay sharp at any magnification.
- Detail is projected in model space on three axes. Boards stand upright on walls and run along X on floors and soffits.
- Glazing reflects as an insulated unit and shows rooms by interior mapping in model space. Rooms are three bays wide and one storey high.
- Glazing frames are metric: a 6 cm border from the mask's slope, 5 cm mullions on a 1.4 m structural grid and a floor edge at each storey.
- Light lines emit; they stay lit in the shade of their own shell. Solar skin draws cells and module frames in plan.
- The atlas normal map is kept at reduced strength: 0.6 on timber, 0.2 to 0.3 on shell and solar, none on glass.
- Witness: `E:/ExoluneAssets/city-tripo-2026-11-10/candidate-02`, captures under `native-final`, `native-dusk-final` and `before-after.png`.
- Cost: two more 1,024-pixel layers, 33.6 MB. Single captures show no frame-time change; this is not a benchmark.
- Limits: a border follows the painted outline and still wavers by a few centimetres. The draft's dark soffits become cladding where the board shows lit timber.
- Limits: the small basin of the board is lost, since the glazing colour is refused on floors. Rooms are generic. Reflections use the analytic sky, not the scene.
- Limits: the detail tiles are generated, not scanned. Reduced LODs carry the class borders through their own reduced UVs.

**Composition**

- The user selected the braided archipelago after comparing three explicit planning diagrams.
- `masterplan.py` produces braided, island and delta proposals before footprint placement.
- `settlement.py` implements the approved braided plan.
- Plan 23 shared sectors and three transport stations across a 1,024 m site. On a hill site, sectors on wet or steep ground drop out and the guideway stays off sloping ground.
- Six dense cores use collective buildings of three to nine floors.
- Mixed sectors and lower inhabited garden edges surround them.
- Productive gardens, civic workshops and arrival facilities occupy distinct outer commons.
- Two continuous habitat corridors are reserved before buildings are placed.
- Building access, shared paths and foundation relief constrain each seeded candidate.
- Every building retains its own access to the connected pedestrian graph.
- Curved paths are 2.2–2.9 m wide; selected outer connections remain grass.
- Union all path and common surfaces before assigning materials.
- Separate compacted aggregate, paved common spaces and a low 0.18 m stone border.
- Partitioned surfaces do not overlap at junctions.
- Planted islands interrupt common surfaces without becoming private gardens.
- The natural-object exclusion mask is 256 × 256, at 4 m per cell on this site.
- Trees keep 8 m from every building: its garden.
- Inside a district, three cells in four refuse natural objects: an open garden with scattered trees. Corridors and the land between districts keep their forest.
- The mask never defines geometry, collision or terrain height.
- No private cadastral plots, parking grids, vehicle roads or detached-house frontage rows are generated.
- This is a bounded composition grammar, not a social growth or hydrology simulation.

**Models**

| Family | Recipes | Variation mechanism |
|---|---:|---|
| Inhabited shells and courtyard groups | 6 | Four directed house proportions and two courtyard groups |
| Collective ribbon habitats | 11 | Three to nine floors, one to three wings, asymmetric setbacks, stagger, twist and terrace sweeps |
| Civic buildings, market, greenhouses | 5 | Separate assemblies and service functions |
| Terminal, hangar, water tower | 3 | Exterior infrastructure |
| Garden and street furniture | 12 | Seating, shade, lamps, water, signs, service cabinets, planting and irrigation |
| Stations, rings, guideway and panoramic train | 5 | Two station forms and shared transport datums |
| Total | 42 | Series review bank; exact generated-source lineage in the production report |

- The thirteen user boards define the ivory shells, teal reveals, timber, solar roofs and warm shared spaces.
- Bedroom and living-room boards inform the palette only in this exterior milestone.
- Structural variants change topology, floor count, wing arrangement and terrace connections; they are not uniformly scaled copies.
- LOD0 limits are 60,000 triangles per building/infrastructure model and 12,000 per furniture model. CPU validation enforces them.
- Curved glazing and reservoirs use analytic wall normals and separate planar cap normals.
- Source dimensions are metres; Blender masters use Z up and GLB exports use Y up.
- The model front points toward local negative Y after Blender import.
- Every override needs its own immutable GLB and `source.json` fingerprint.
- A successful isolated 2D reference is not evidence of a successful 3D reconstruction.
- Reject broken architectural shells before adding them to the active bank.

**Authoring and cooking**

1. Retain the brief, user reference filename/hash, method, model hashes and seed.
2. Select a route using [the architecture method decision](recherche-generation-architecture.md). Use `neural.py` for FLUX isolation and TRELLIS/Pixal reconstruction through ComfyUI.
3. Use `tools/city/author.py` for metric, editable structural assemblies and furniture.
4. Normalize a neural candidate with `normalize.py` and inspect front, back and street views with `review.py`.
5. Preserve the source GLB and provenance before native cooking.
6. Pack base colour, normal and metal/roughness maps into shared mipmapped arrays with `materials.py`.
7. Cook five geometry levels and short-range ambient visibility with `cook.py`.
8. Compare sampled surfaces in both directions against the master at every level.
9. Retain the preceding geometry if a proposed reduction fails its error bound.
10. Check the final source and all LODs in Exolune before artistic promotion.

<a id="directed-shell-house-finishing"></a>

**Directed shell-house finishing: retained technical control**

- This authoring recipe is rejected for design fidelity. The following mechanics explain the reproducible control; they do not prescribe the next production master.

- `finish_house_pair.py` reproduces the two sources and invokes the common city producer.
- `assets/city/shell-house-continuous.json` pins the neural/image hashes, metric profile controls and a 40,000-triangle source ceiling.
- `profile_domain.py` triangulates one structural region with four actual apertures. Grid cuts and aperture boundaries share exact vertices.
- `continuous_house.py` gives that region depth, roof camber, a rear taper and 55 mm edge radii.
- The inhabited wings, entrance surround and supporting arch are one connected structural surface. No separate entry capsule or support torus intersects the facade.
- Equal-angle offsets preserve short boundary edges. Length-weighted corner tangents can fold a lip and create invalid exported normals.
- Glazing, seals, fins, sliding leaves and thresholds inherit their aperture coordinates.
- Front and rear doors have fitted drives and controls. A nine-ray standing probe checks the primary approach.
- Closed PV laminates clip the actual roof triangles, offset by 4–16 mm. They do not approximate the roof with a separate grid.
- Source metadata declares the roof/laminate contact. The cooker checks minimum vertical clearance over every projected triangle intersection at each LOD.
- LOD0 remains unchanged. Reduced laminates may translate outward by at most 0.15 m and 0.4 pixels at their nominal projected-size threshold, whichever is smaller, to retain 4 mm minimum clearance.
- This compensation prevents penetration; it does not claim exact contact everywhere on independently simplified surfaces. Exceeding the bound retains the preceding accepted geometry.
- Source metadata and contact-tool hashes participate in cook invalidation and delivery verification.
- Resample narrow light channels by physical arc length before sweeping their profile.
- A four-ring formed slab keeps a bevelled silhouette without beveling every triangle of a planar cap.
- Metric face and perimeter/depth UVs carry cladding detail. Lip UVs do not collapse to a line.
- Shared normal and roughness sheets provide fine material detail. This is not a claimed dense-source normal projection bake.
- One virtual room spans each house wing, across its glazing mullions. Collective facade cells retain their authored room layout.
- Derive room width and height from metric UV derivatives before normalizing their tangent basis.
- Stored texture V runs downwards; the room-intersection coordinates explicitly restore floor-to-ceiling orientation.
- Stable `city_material` semantics survive Blender display-name suffixes such as `.001`. Identical materials share the same PBR layers across variants.
- Timber uses one coherent PBR grain field with submillimetre relief. No unrelated shader stripe crosses it.
- The variant changes upper-wing extent, crown height, overhang, bay rhythm and fins. Its openings and outer boundary share the same deformation.
- Source reconstruction is directed work with zero retained neural vertices. The command is repeatable; native review still decides whether its architectural result is useful.
- This does not establish autonomous AAA architecture generation from arbitrary images.
- Historical candidates and rejected iterations are in [the architecture history](log/generation-architecture-historique.md).

- Foundation, plinth, podium, apron and entry-step parts retain their original geometry.
- Overlapping wings use small explicit floor offsets to avoid coplanar faces. Station ramps have structural thickness.
- Recover per-part geometric adjacency across GLB texture/normal seams before simplification; the weld tolerance is 1 micrometre.
- A reduced closed part must remain closed; otherwise retain its source part.
- Missing reduced corner normals use the valid geometric face normal; source normals remain unchanged.
- The nominal reduction ratios are 1, 0.60, 0.30, 0.12 and 0.045.
- The report records actual counts and any retained preceding level.
- The sampled p95 limits are 0.1%, 0.3%, 0.8%, 2.5% and 6.5% of the source diagonal, with a 15 mm minimum.
- Those samples protect surface position; they do not prove manifoldness, valid openings or absence of all thin triangles.
- The near neural reconstruction has its own upstream simplification risk, before the native LOD audit.
- GLB texture coordinates are converted back from Blender's UV convention before native sampling.
- Base colour mipmaps are filtered in linear light.
- Ceramic, timber, stone and path materials share generated periodic colour, normal and roughness layers.
- Shader stripes converge to their exact area coverage when they become subpixel.
- Eight cosine-weighted rays bake ambient visibility against the immutable master over 2.5 m.
- A 0.1 m cache reuses that visibility across nearby vertices and LODs.
- Only indirect light is modulated; the ambient floor is 40%, and direct sunlight stays separate.
- Zero-area triangles are removed before validating normals on the remaining surfaces.
- Per-model fingerprinted geometry caches allow recooking one new variant without reducing every other model again.
- The current native material array uses 1024-pixel layers with a complete mip chain.
- Procedural materials add filtered solar cells, wood grain, ceramic joints and paving detail.
- Room and cabin glazing combine exterior reflections with virtual room radiance; exterior depth stays opaque.

**Functional detail and art review**

- Entrances use deep reveals, a canopy or porch, a threshold and an opening system appropriate to their role.
- Collective entrances use sliding actuation and presence/read controls; small service openings can use pulls and hinges.
- This milestone models those systems but does not animate doors or enable interior traversal.
- The source records its primary entrance; placement connects the pedestrian access to that point.
- Source zero is the ground datum. Negative footing geometry stays buried instead of lifting the entire building.
- Functional parts retain semantic provenance, and a source with a door but no opening system fails the source audit.
- A separate nine-ray spatial gate checks a 1.1 m wide standing approach at three heights. A valid doorway mesh does not excuse a planter, reveal or rib blocking its approach.
- Façade attachment samples the entrance width and standing height. Greenhouse vestibules extend continuously to the service spine; their clearance is cut from crossing ribs and glazing.
- Mechanical details include inspection covers, captive fasteners, seals, pipe couplings, suspension pivots, wheel pairs and rail bearings.
- `manufacturing.py` authors continuous portal solids, hollow planter mouldings, seating cradles, forged yokes and saddles fitted to the cabin roof.
- `audit_manufacturing.py` welds import seams within 1 micrometre and rejects disconnected, open, inconsistently oriented or collapsed tagged parts before cooking.
- Independent moving or replaceable parts retain intentional gaps; the topology check does not claim every assembly is one solid.
- Shared 0..1 panel UVs carry shallow seals, vents, captive sockets and control markings in generated colour, normal and roughness maps.
- This is deterministic surface-map generation, not a claimed high-poly projection bake.
- Room and cabin glazing use virtual room intersections in the pixel shader, with filtered contents and view-dependent parallax.
- These virtual rooms change radiance only; they do not create collision, exterior depth or interior geometry.
- Shared material maps keep colour, surface slopes and roughness related without baked sunlight.
- Emission uses Exolune's normalized radiance units: trim 0.055 in daylight and 0.30 at night, panel light 0.065 and virtual-room contribution 0.055. Solar illuminance is PI, not a value in lux.
- Capture cameras account for the source entrance datum and pinned terrain sample; an elevated station foundation must not put the review below its floor.
- Near-field review covers thresholds, openings, furniture and transport mechanisms independently from the city-wide route.
- Record each capture's judgement, its remaining defect and the subsequent correction against exact source/bank/shader hashes.
- AAA is the art target; triangle counts and successful automated checks do not establish that target has been met.

**Ground and access**

- `MYPLANETENGINE_CITY_PROBE` exports the existing `ReliefElevation` in a hidden compute pass.
- Its request is `latitude longitude odd-grid-side cell-metres`.
- The output appends `.bin` and includes the planet seed and anchor.
- The city site samples 513 × 513 points at 2 m spacing.
- Paths ramp up to 8 %, then climb by steps up to 30 %. Lots and furniture keep 10 m from water, paths 6 m.
- Every building, plaza, field terrace and transport footing stands on an earthwork pad. See [earthworks](#earthworks).
- A building's pad is its bounding rectangle plus a 1.5 m level apron, with 3 m rounded corners. It is ground, in the terrain's own materials, not a paved apron.
- A path is built, not draped: level across, 0.15 m above the highest graded ground across it, at its station on its centre line (`layout.py`). The relief never shows through it.
- A 0.06 m stone curb runs along every path and common edge; a stone side runs from the curb down 0.35 m into the ground. Across a slope, that side becomes a low retaining wall.
- Steps stand at the same level, level across their width.
- Path and step triangles supply walking height; curbs' steps and sides are structure.
- Segment polygon boundaries before triangulation; split only long edges, with a maximum 4.5 m span.
- Thin stone borders must not trigger uniform four-way triangle subdivision.
- Buildings taller than 6 m without explicit collision use conservative exterior bounding hulls for walking collision.
- Those hulls deliberately do not model interior openings, porches or accessible hangar interiors.
- Small furniture currently has no detailed collision hull.
- Terrain frequency changes can invalidate a cooked site; regenerate the probe and scene.
- Erosion routes a 36 m river through the former site at −11.04, 49.784. The flat review bank of 2026-11-10 uses the anchor −11.04, 49.7776, about 700 m west.
- The engine does not export river water yet. Without a stated water level, the planner sees only the sea.
- The present scene header enforces the planet seed, but does not enforce a complete runtime terrain-shader hash.

<a id="walkable-interiors"></a>

**Walkable interiors**

- [Check residential access](../tools/city/check_home_access.py) against the shipping bank. It reads placement order from the binary scene. It opens, crosses and closes each door in both directions. Three separate plots exercise the stairs, landing guard, spindle, porch and bedroom.
- [The native fitting](../MyPlanetEngine/CityHome.inl) separates the generated V10 cedar panel, pulls, diffuser and inlays at all five levels before uploading the mesh. It applies only to the fitted V10 profile without authored door records. An authored door stream takes precedence. The shared generated parent is `282e4439cf66a3c1664cbe07861553d67ca75e18efcd21951c70529b668832cd`. The fitted master is `505247e3f2c84882549c35df52a7ec64c970f675b20bd9d882f6fb6890382e8c`. Source contacts are `a9eb8fcf7fd5cf472d72f62f9622f26dafefc30a739969ad265f3424942c6296`.
- [The furnished route](../tools/city/README.md#furnished-house) requires an actual hollow draft derivative, fitted openings, explicit floor and wall triangles and a hashed furniture layout. The exterior room approximation remains available to other sources.
- Keep the support datum, walkable threshold and open terrace connected. A fixed door remains a wall. Test closed glass, stair guards and kitchen fittings as barriers.
- Resolve each foot position against reachable floors at the current height. A coarse terrain patch crossing a stair opening cannot choose the storey.
- The building has five visual levels. Its instanced furniture has three. Enforce the 12,000 triangle furniture ceiling even when a prop is referenced only inside another model.
- The second UV set carries ambient visibility, sky irradiance, encoded warm irradiance and furniture visibility in RGBA. Recompute furniture contacts whenever the layout changes.
- Keep the exterior valley continuous before hollowing. Fair both window lips before fitting the blades. Seat both ends on the reveal and check the full blade against the outer skin.
- Each photovoltaic field uses one connected exposed region of the painted draft. The glazing, rolled edge and flashing share a perimeter. Refit on every reduced roof. Solve clearance at all vertices of the projected triangle intersections and audit the packed index ranges separately.
- Trace the rear window returns against the inner and outer skin. Check overlap between stations and measure the distance of each glazing vertex to its pane plane.
- Fit the ceramic normals on adjacent smooth edges after simplification. Keep the floor and sharp edges fixed. Test the porch for flips and intersections.
- Reject conflicting second-UV samples on the lighting grid before baking and after assembly. Propagate measured lighting across paired smooth edges to fill unsupported filter footprints. Match bilinear values after baking furniture contacts. Record coverage and residuals in the source metadata.
- For lightmapped ceramic, read sky and visibility from the continuous bake. A vertex visibility probe below an overhanging laminate can shade a whole exposed triangle. Props retain their independent probes.
- Keep the native view set and the Cycles photographs separate. Review each exact library before promotion. Art and performance approval remain independent.
- Multi-house delivery (`deliver_furnished_batch.py`, `check_batch_lods.py`, `check_batch_walk.py`) packs `shell_house` V10 together with `patio_house`, `shell_duplex` and `shell_tall` into one local review bank, auditing every photovoltaic field across all five LODs and every bidirectional walking route on the CPU.

**Hill sites**

- The user asked for a city on hills, with a river, terraces, stilts and verticality (2026-11-11). They then asked for much more scale, denser places, the elevated metro, visible fields, built paths and more furniture (2026-11-11).
- The extended hill site spans 2 km, centred on −10.999018, 63.684025, 400 m south of the first one: 1,025 × 2 m from 311 to 569 m, the river along its north edge (`city-hills-2km-2026-11-11`).
- A site wider than 1 km, or whose 1 km spine is not level, lays its braid along a contour (`contour_spine`, `masterplan.braid_along`): the longest contour of the dry ground between its 35th and 65th percentiles, smoothed over 160 m, cut where it turns back, with its ground within 12 m.
- Along that spine: stations at a sixth, a half and five sixths; crowns every 120 m, on both sides in the middle third, overlapping by a quarter; garden rows at 275 and 430 m; fields, workshops and the spaceport first, at the edges, wherever the terrain accepts them (fields 25 % at most, the spaceport 12 %).
- Districts hold up to 15 stacked habitats in a crown, 11 in a mixed one, 8 houses in a garden edge.
- The 3 km hill site, 2.9 m cells, centred on −10.996997, 63.681051, keeps the 2 km city and adds the escarpment north-west of it and a meadow south-west (`city-hills-3km-2026-11-11`).
- A site states its places beside its export, in `<export>.bin.json`: `spine_region` keeps the contour spine and the braid in a box; `farmland` lists meadows for farms; `cliff` gives a foot and a top. These are the user's choices (2026-11-11), not terrain rules.
- `regional_export` names a wider, coarser export of the same anchor: 16.4 km at 16 m (`city-hills-16km-2026-11-11`). The guideway's branches read it beyond the site.
- E: is full since 2026-11-11: this site, its regional export and `delivery-08` live under `G:/ExoluneAssets`.

**Cliff and farms**

- The user asked for houses on the face itself, higher up, and for no large earthworks on the cliff: grading only at the scale of a house or a pylon (2026-11-11).
- At the cliff's foot, a district 45 m off the face: the cable car's lower station and up to four habitats on its gentle ground.
- A stair path climbs the face in switchbacks, from the foot's court to the top's (`settlement.switchback`). Its legs cross the slope at 25 % and turn back 30 to 210 m from the cable car's line, on the side whose face is gentler, so the line stays free for pylons.
- Houses stand above its legs, each on its own small terrace: long side along the contour, front and terrace to the valley, the door a short flight above the leg, at most 1:1. Up to 22; they settle where the face allows, mostly on its upper half.
- On its top, a district 70 m back from the edge: up to twelve houses and low habitats, fronts to the valley.
- The cable car runs from the foot to the top. A district reached by cable alone keeps its own paths: four spokes from its court.
- A meadow's farms: greenhouses, water towers and hangars round a court, its fields around them. A farm's fields lie on its meadow up to 35 %, as hillside fields do; the meadow chosen here has a median slope of 29 %. The same day, earthworks replaced the stilts and terraces at the user's request; see [earthworks](#earthworks) and [the history](log/ville-procedurale-historique.md).
- The hill review site lies on the south bank of a river valley, centred on −10.995425, 63.684025.
- Its ground spans 318–489 m. The median slope is 15–17 %; no cell exceeds 35 %.
- `tools/city/site_search.py` ranks 1 km windows of a 20 km survey by relief, buildable slope and river channel.
- A site states its river surface beside its export, in `<export>.bin.json` as `water_level_m`. Here 324 m, read from the channel bed at 318.5 m.
- A district survives on dry ground with a median slope of at most 30 %. A site needs three.
- Foot links join districts along dry chords no steeper than 30 %. A curve that would leave that envelope falls back to its chord.
- Each lot is tried in four quarter turns. The least earthwork wins; facing the shared court breaks ties.
- A lot's natural relief may span 10 m at most; 14 m for a house or a pylon on a face steeper than 1:2, whose bank keeps the earthworks local.
- A path run steeper than 8 %, on the finished graded ground, becomes solid steps of about 0.17 m, flush with the ground at each upper edge. Grass links stay trails; plazas keep their paving.
- An access leaves the door on its pad and steps down or up the bank to the shared path.
- Treads are paved; risers are coursed stone drawn in the shader (role 26), on box-projected UVs. The ground roles project from above, so a wall in them streaks.
- Only tread tops are walkable: `CITYSCN1` version 4 stores risers and cables after the walkable triangles.
- The guideway stands on fixed 27 m rings. It needs a dry line whose ground varies by at most 12 m; otherwise the site has no stations, rings or cabins, and a [cable car](#cable-car) serves it.
- A city needs at least 20 buildings on stable ground.
- The city's vertical bounds follow its placements. The local shadow volume centres on the viewer, clamped to them.
- The city's frame bends onto the planet (`City.hlsli`, `CityBend`): a point r m from the anchor stands r²/2R lower than the tangent plane, as the terrain export samples it; 18 cm at 1.5 km, 5 m at 8 km. The flat frame lifted the outer districts' furniture off the ground.
- Placements reach 12 km from the anchor, up to 8,192 of them; culling and level of detail go by model.
- Limits: steps are solid blocks, without handrails or collision.

**Earthworks**

- The user asked for earthworks in place of stilts and plinths, in the texture of the ground they stand on, harmonious, not cubic, following the ground (2026-11-11).
- A pad is a rounded rectangle at one level (`tools/city/grading.py`).
- Around it, the ground departs from that level by at most its bank slope. A cut rises uphill; a fill falls downhill.
- Earthworks stay local. On gentle ground a bank keeps 1:2; on steeper ground it is twice as steep as the ground, up to 2:1, so it meets the natural ground within about half the pad's depth (`grading.bank`). No earthwork shows more than 24 m beyond its pad.
- A bank no steeper than its ground never meets it: it regrades the whole slope. On 2026-11-11 two towers at the cliff's foot regraded 88 m of the face that way.
- Where a close neighbour stands at another level, a bank steepens as a terrace's retaining bank would, up to 2:1; so does a bank that would run along a neighbour's bank.
- The bank leaves the pad level and reaches its slope over 2 m. Its crest and toe round over 1.5 m of height. No crease marks the pad's edge.
- Beyond the bank, the natural relief is untouched.
- A pad takes the median ground under it, at least 1 m above water.
- Pads apply in plan order. A new pad's level stays within what its bank allows at its distance from each earlier pad: a later bank never enters an earlier level.
- A neighbour may hold a pad at most 5 m from its median ground, 1.5 m for a field terrace; beyond, that orientation fails.
- Order: guideway footings at their datum, the spaceport, plazas, the cable car, buildings, field terraces.
- The engine grades its relief with the same function: `CityGrade.hlsli` for the terrain mesh, pixels, screen relief, vegetation and horizons; `City::Grade` for walking.
- Erosion, the planet map and the city probe read the natural relief (`CITY_NATURAL_RELIEF`).
- `grading.bin` (`CITYPAD2`) carries up to 900 pads, each with its yaw and its own bank slope, and 6,144 index entries, a 32 × 32 cell index over the land grid. A `CITYPAD1` bank loads with one slope for all.
- Validation re-grades the natural relief point by point, as the engine does, and checks that every building's footprint is level on its pad.
- A bank keeps the ground it was cut from: the terrain classifies it at 40 % of its slope, so a 1:2 bank is soil and grass, not scree. Its light takes its whole slope (`CityBank`, `Materials.hlsli`).
- A point is on a bank where its graded elevation stands within the knee of the bank's envelope, less 0.4 m for the pixel's interpolation.
- Steps are the only masonry left.
- The flight contact meets the graded ground too: its constants carry the same earthworks after its probe (`FlightGround.hlsl`). A free camera descends into a cut and stops on a fill.
- The batch cameras' ground (`MYPLANETENGINE_BATCH`) stays the natural relief: a capture states its height above it.

**Spaceport**

- One 170 × 90 m platform around the arrival court, at the position and heading that move the least earth.
- The terminal stands at one end, its entrance toward two 30 m landing pads. A shuttle rests on each deck.
- Runway beacons line both long edges every 16 m, off paths and the court.
- Hangars line the platform, beyond it.

<a id="lunar-spaceport"></a>

**Lunar spaceport**

- The user asked for a spaceport on a moon, inspired by the planet's, adapted to an airless body (2026-11-14).
- Three directions were drawn on the terminal: printed regolith, steel and armour, cast basalt and copper. The user chose steel and armour as a trial, for a small spaceport: a few pieces, each repeated.
- Its identity: ribbed gunmetal vaults on a riveted frame, regolith shielding held by broad steel straps, yellow-and-black airlocks, amber beacons. No rust, wire mesh, hanging cables or fine corrugation: none survives reduction, and an airless body has no rust.
- **Site:** moon 1, site D, −50.2545 / −69.1579.
  - A moon's surface does not rotate: Exolune stays at one place in a site's sky, drifting 0.9° per hour of weather time.
  - At weather 0 Exolune stands at 45°, azimuth 16°; the default Sun at 8°, azimuth 64°.
  - The film's take-off site, 66.61 / −132.31, was rejected: Exolune sits 0.3° above its horizon.
  - Relief: `tools/city/moon_probe.ps1` samples the CPU field that the terrain mesh and contact compile, in the city probe's CITYGRD1 layout.
- **Pieces:** five generated families in `assets/city/lunar-spaceport.json`, through the [generated route](#generated-first-draft-buildings): terminal, landing pad, hangar, habitat, pressurized tube.
  - One H3.1 draft each, 250 credits. The civil shuttle is the city's, unchanged.
  - The landing pad keeps a vertical fit of 0.62: its draft raised the deck to 5.4 m with a 52 % ramp, against a berm about 3.4 m high in the validated view.
  - The tube is reduced to 40,000 triangles. At 20,000 the reduction folded its curved panels into diagonal facets; no normal weighting hid them.
  - The tube's draft modelled its ten portholes as open tunnels through the wall. `generated_source.py` sets a cabin-glass pane mid-wall in each (`"glaze": "portholes"`).
  - The terminal, habitat and hangar drafts modelled each window as an open niche with a lit room inside. `generated_source.py` closes it with a room-glass pane (`"glaze": "niches"`): all 10 of the terminal's windows, 18 of the habitat's, 9 of the hangar's.
  - A window is found in the facade's depth map along ±Y. It is a pit under a grey closing of 1.6 m, painted warm inside, 0.5 m each way and filling 60 % of its bounds. Its room is deep: a core at least 0.42 m deep grows back three cells into its shallow rim, so a strap or a lit strip beside it stays apart.
  - Lit strips, eaves and airlock collars seen from aside are warm too, but shallow, narrow, curved or turned sideways: they stay open. The entrance keeps its door, and a collar shut by a hatch takes no pane.
  - The pane lies on the frame's plane, 2 cm in, over everything behind the frame that is pit or room paint, and one 4 cm cell beyond.
  - The frame's plane comes from the unlit surface around the room, without the cells 15 cm in front of the others: a strap or an eave passing before the frame. An eave over the frame tilts it backwards: the frame below the room's middle then sets a vertical plane.
  - A room without a clean frame, all recess or strap around it, or whose frame leans more than 0.6 m per metre, takes a plane facing the facade, at the 20th percentile of its own border's depth.
  - `"hatch": true` closes each round opening on the piece's ends (±X) with a steel hatch, on the plane of its ring, 2 cm in: a collar, blind, or a bore open through. The habitat has 6, the terminal 4, the tube 2, one per end.
- **Materials:** each atlas is read as material classes under the spaceport's own rule, in `assets/city/lunar-spaceport.json`.
  - Shell is steel, cladding is regolith, light the amber lines. The tube has no regolith class.
  - Glazing takes the window colour, but each window is now a pane, not atlas paint: the class keeps only a few orange patches.
  - Steel and regolith are both neutral grey: lightness weighs 0.6, and regolith lies on any face that does not overhang (up ≥ 0). At 0.2 the domes' steep lower flanks read as steel under a ragged border; the validated views carry regolith down to the lips and in berms at the habitat's ends. The orange of a window on a soffit or a reveal is steel.
  - Hazard yellow shares the amber lines' hue and lightness in these atlases. Lamps are told by shape (`bar` 3, `core` 5 % over lightness 0.9): bars under the tube and on its cradles, beside the doors, and the beacons stay lit; painted glow does not.
  - The yellow-and-black door frames are paint: the timber class reads the stripe pattern (`stripes`, a 12-texel window) and its kit shows the draft's colours (`paint`).
  - Regolith is one coat: a compact steel highlight on it is regolith (`islands` 30,000 texels), even against a strap; a strap, bevelled along its border in the normal map (`bevel` 0.15), stays steel. A small dark stain on a steel wall is steel (`stains` 3,000 texels). Two tests were rejected: a height test (the reduced shell keeps straps nearly flush, and atlas neighbours lie on other charts) and a grain test (it turned textured steel, the terminal's truss and lips, into regolith).
  - The rule overrides the kit: steel is matte (roughness 0.6, metal 0.2, no detail tile), regolith rough (0.95). The draft's metal-roughness map, 0.26 to 0.42 roughness and up to 0.6 metal, made the steel chrome and the regolith black under a black sky.
- **Site D.** The current port uses the full 19-model kit. Eight occupied buildings share a pressurised street. The terminal serves three covered landing decks. See the [earlier six-model plan](log/ville-procedurale-historique.md).
- **Districts.** [The planner](../tools/city/lunar_districts.py) closes a northern loop between two sockets on that street. It derives the shoulder bearings from the available span and the actual collar lengths. Two segments overlap by 1.16 m. A tube seats 5 cm past a collar face.
  - Five LODs, glass and contact surfaces share the same angled or three-way cut. Keep the two passenger rover starts. The other two rovers follow the workshops and supply depot.
  - Fold the landing decks into the terminal forecourt. Two angled side gates branch from separate sockets on the main gallery. Three modules serve the centre. The gate frame also determines the dome axis, the console and the parked V9. Legacy banks retain automatic remote piers.
  - Resolve the mission's assigned deck from the loaded landing surfaces. Explicit test coordinates have priority. The voice port directory, guidance and the boarding checks use the same point.
  - Eleven branches terminate in biodomes. The three inward EVA ramps and the terminal face a shared outdoor walk. Grade the support under each link and keep the centre open.
  - Group solar collectors in three banks beyond the gardens. Keep the two working aprons on the terminal's flight side. Reserve the +X portal and loading area of every hangar.
  - Check each support within 5 cm and keep the lunar boulder mask local to the occupied ground.
- **Engine:** a second bank, `MYPLANETENGINE_CITY_MOON_ASSETS` (`tools/lance.ps1 -VilleLune`), loaded with Exolune's.
  - It draws in moon 1's frame: `CityBend` takes the body's radius from `cityCamera.w`.
  - Near moon 1 it owns what Exolune's bank owns elsewhere: the earthworks in the relief (`CityGrade` in `AirlessRelief.hlsli`; `Airless::MoonGrades` for contact, walking and the camera's ground), the land mask, the terrain's shadow map and walking collision.
  - Cost: one more 4096-pixel shadow map, 64 MB. Not a measurement; no benchmark was run.
  - A room has its own light (`CityRoomLight`, `CityInteriors.hlsli`). Under a black sky in sunshine its lamps take the sky's place: 2.5 times the Sun's illuminance on the ground, warm, so a lit room reads about as bright as the sunlit steel around it. A sky giving 2 % of the sunlight is a sky: rooms under Exolune's are unchanged, by day and at night.
  - A bank's ambient, ground bounce and reflections follow its own vertical (`cityModel`), not the camera's vertical over Exolune. Over Exolune the two agree.
- **Review.** The [district route](../tools/tests/2026-12-21-quartiers-lunaires.txt) uses the [distributed bank](../assets/banques.json) by default. See [production and checks](../tools/city/README.md#lunar-district-review).
- **Named defects** (written inventory beside the bank, `revue/inventaire-2026-11-14.md`):
  - A pane facing between the Sun and the camera turns flat white: the Sun's reflection on room glass, 0.23 rough, covers the whole pane. A smoother glass would give a small glint, but it is shared with Exolune's city; left to the user.
  - The lower flanks of two of the hangar's domes stay partly steel under a ragged border: the atlas paints smooth steel there, in chart pieces bordered by steel.
  - Hatches are flat dark steel discs, without hinge or rivets.
  - Soft doors at close range; front facades mirrored onto the back; an orange mat crossed by the fitted threshold under the hangar's office door.
  - Panes follow a 4 cm staircase at their edge; a few spill a few centimetres past a curved frame.
  - No flight collision with buildings, as on Exolune.
- Review captures use the free camera: without a ship, the camera keeps the hidden ship's hull and stays about 19 m above the ground.
- Art and performance acceptance stay false.

**Field terraces**

- Food districts on slopes up to 25 % carry terraces of 24 × 8 m along the contours.
- The gap between rows grows with the slope, so the 1:2 bank between two terraces takes their difference in height.
- Each row packs its terraces into free ground, sliding 3 m at a time.
- Crops cover each terrace: rows 0.75 m apart along it, drawn in the shader (role 27). Each 40 m of field ripens on its own.
- An agrivoltaic canopy covers every third terrace; growing benches and irrigation stand on the others.
- The terraces make one open farmland: no forest between or around them, 10 m beyond their outline.
- Ground gentler than 6 % needs no terrace: fields of 48 × 10 m lie on it, with 3 m grass strips between them.

**Furniture and density**

- Each court: two shades, eight benches round it, six rain gardens beyond, four lamps, a fountain, a sign and a cabinet.
- Along every path, every 21 m: a lamp, then a bench facing the path with a planter beside it.
- Each building's pad keeps a 2.5 m level apron: a bench and a planter stand on it, either side of the door.
- Nothing floats. A building sits 1 cm above its pad. Furniture is set 3 cm into its lowest ground, with at most 20 cm of relief under it; on a court's paving it stands on the paving; across the paving's edge it is refused. On a field lying on the meadow, each canopy and bed is set into its own lowest ground.
- That ground is measured every metre under the piece as the engine grades it (`Grading.exact`): the planner's 2.9 m grid smooths a steep bank's crest and toe by up to 0.8 m.
- Pieces on their own pads are placed before the small furniture, so no later bank cuts the ground from under a bench.
- Validation checks every piece of furniture against its lowest graded ground, plus its 3 cm.
- Garden districts share growing beds and rain gardens between their houses.
- Six generated pieces join the kit (2026-11-11, 300 credits): a bicycle shelter, a kiosk, a pergola, a play sculpture, a sorting and compost station, an insect hotel.
- The four larger pieces stand on their own small level pads beside each court: kiosks and shelters in crowns, pergolas and play sculptures in gardens, a shelter beside every station.
- A sorting station stands by every court; insect hotels in gardens, farms, fields and on the cliff's top.
- No tree crown crosses a transport line: the forest keeps 16 m from the guideway's line and 12 m beyond the outer cable.

**Cable car**

- A hill site without the guideway gets a cable car through its lowest, a middle and its highest district.
- Each station stands beside its court, 30 to 62 m away, on its own pad, with its own access. Stations stand 250 m apart at least.
- A stated cliff takes the cable car: from its foot district to its top district.
- A guideway station below the farms takes one up to their court: there the lower station has no court and no path, reached by the guideway.
- With the guideway on the site, the cable line keeps to one side of it, the side whose districts span the most height; it never crosses the guideway.
- Each pylon stands as far along as its span from the last support still clears the graded ground by 7 m, 20 m from every support, and at most 150 m on: the fewest pylons, each where a rim or a bulge needs one.
- A pylon stands on its own small pad, off paths and commons, its bank as steep as the face needs. Its pad may stand in a nature corridor; buildings never do.
- Two cables sag 1/60 of each span. Their gauge is the pylon's sheave spacing, 21 m; they narrow to the station's bullwheel.
- Cabins hang by their grip every 55 m, each cable travelling its own way. They are static.
- A corridor of the gauge plus 6 m stays free of buildings and trees under the cables.
- Sheaves, bullwheel and landing deck are measured once on their generated sources (`settlement.py`).

**Earthwork banks**

- `delivery-05` (hills): 133 buildings on 161 pads; a 797 m cable car with 3 stations, 10 pylons and 27 cabins, 7.5 m of least clearance; the spaceport; 9 field terraces. Route: `tools/tests/2026-11-11-terrassements.txt`.
- `delivery-05-plat` (flat site): 134 buildings on 208 pads, the guideway's 14 rings and 3 stations on their footings, the spaceport, 35 field terraces. Route: `tools/tests/2026-11-11-astroport-plat.txt`.
- Both pass validation on four seeds. Art and performance remain open.
- `delivery-08` (3 km, on G:): 428 buildings on 677 pads, banks up to 2:1, none showing beyond 24 m; 13 houses on the cliff's face along its stair path; the cliff's cable car (639 m, 4 pylons on small pads, 11 m of least clearance) and the farms' (276 m, 1 pylon) from their station on the guideway; the guideway's branches, 8.8 km west and 7.8 km south on 366 piers, in a 27 m tree-free corridor; 228 fields. Validation passes four seeds (393 to 428 buildings). Route: `tools/tests/2026-11-11-paroi-ligne.txt`.
- `delivery-07` (3 km): 377 buildings on 730 pads in 49 districts, the cliff's foot and top joined by a 637 m cable car (8 pylons, 22 cabins), farms with 183 fields, 184 new pieces of furniture, the metro and the spaceport. Validation passes four seeds (347 to 377 buildings). Route: `tools/tests/2026-11-11-falaise-fermes.txt`.
- `delivery-06` (2 km): 353 buildings on 486 pads in 44 districts; a 2.3 km elevated metro along a contour, with 3 stations, 40 rings and 4 trains; a 1.1 km cable car with 10 pylons and 40 cabins; the spaceport; 45 field terraces; over 500 benches, planters and lamps. Validation passes four seeds (315 to 353 buildings). Route: `tools/tests/2026-11-11-ville-etendue.txt`.

**Runtime**

- `City` loads one shared mesh/material library and a separate placement scene.
- `D3DAppCity.cpp` establishes the double-precision planetary anchor and camera-relative frame.
- Instances batch by model and LOD after CPU frustum and projected-size selection.
- The projected-size thresholds are 520, 260, 115 and 42 pixels with a 20% complementary dither relay.
- Transitions use the existing 64-frame coverage sequence and freeze when temporal antialiasing is disabled.
- D3D vertex pulling offsets the instance SRV explicitly; `SV_InstanceID` starts at zero.
- Buildings share the game's depth, atmosphere, temporal antialiasing and solar-light output.
- A 4096-pixel, 760 m local shadow map follows the camera and illuminates buildings and existing ground consistently.
- Snap the light projection to shadow texels and fade its outer boundary.
- Group shadow casters by model, cull outside the local volume, and omit small distant casters.
- Split manufactured ground into 64 m chunks for frustum culling; walking still uses the full exact surface.
- Architecture shadows currently use geometry level 2.
- Optional `doors.bin` (`CITYDOR1`) defines per-model hinged and sliding leaves stored as separate models in `library.bin`; `City` tracks per-placement open state, animates leaves smoothly in opaque, glass and shadow passes, updates dynamic wall barriers in `City::ResolveMovement`, and exposes `E` interaction from both sides with spatialized latch and glide audio.
- Optional resources are initialized even when the district starts outside the visible range.
- The coarsest mesh is the distant representation in this version.
- City impostors, hierarchical proxies, multiple resident districts and planet-wide streaming are not implemented.
- GPU residency, shadow cost and combined vegetation cost require requested measurements before production acceptance.

**Suspended transport**

- The masterplan owns a 919 m continuous, gently curved pair of guidebeams.
- Three station placements, independent carrying rings and four cabin placements use the same vertical datum.
- Station recipes include load rings, solar shells, waiting pods, a platform, lift enclosure and spiral access structure.
- Ramps and interiors are exterior modelling only; conservative building collision does not make them traversable.
- Cabins are static review instances; timetables, motion, boarding and passenger simulation are not implemented.
- Neural vehicle generation can decode the native 512-resolution first shape stage before bounded reduction.
- Its graph bypasses the 1,024-resolution upsampling stage, including texture conditioning links.
- A top-anchored normalized master aligns the suspension with the guideway datum.
- Align the horizontal principal axis before checking vehicle width against lane spacing.
- The neural train candidate remains outside the bank because its rear and suspension are malformed.
- The active train is a generated procedural assembly.
- Station and ring footings are earthwork pads at the common guideway datum: fills where the ground lies lower.
- The user asked for the guideway to reach the farms and to go on far beyond the city on both sides, as if towards other cities (2026-11-11).
- Beyond the city's last ring the guideway goes on from both ends, level at the city's beam, on steel piers every 45 m beside the line: a column on the higher side, set 1.5 m into the ground, an arm over the beam, a hanger and a brace. The train passes between column and line.
- Each 10 m the line turns at most 1.2 degrees: the turn whose next 120 m keep the ground nearest its target, 23 m below the beam on the site and 42 m beyond it, never within 12 m of the beam (`settlement.intercity`). It ends at the regional export's edge.
- A station stands where a branch passes nearest a farm, within 600 m, on its pad at the datum.
- No tree stands within the corridor's half width of a branch, 24 m plus the line's simplification: `corridor.bin` (`CITYCOR1`) carries up to 192 segments, which the vegetation tests in boxes of 8 (`CityLand.hlsli`). Plants over 3 m give way; ground flora and stones stay. The land grid's mask keeps the city's own clearings.
- A beautiful reference image is still only an intermediate image, not a validated mesh.

**Operator procedure**

- See [the tool commands](../tools/city/README.md).
- Run `produce.py` to verify sources, author missing parts, cook materials/LODs, generate the plan and check CPU invariants.
- `--review` builds Release x64 and writes hidden functional captures.
- It does not run a performance or quality benchmark.
- Keep assets, model weights, workflow histories and captures on E:.
- Current house-finishing evidence: `E:/ExoluneAssets/house-finish-2026-11-08`.
- `planboard.py` draws the actual supported footprints; `masterplan.py` draws proposals.
- Keep both proposal and implementation diagrams separate from rendered evidence.
- Use the dated route with `tools/lance.ps1 -Ville <bank> -Parcours <route> -Resolution fenetre` for review.
- Keep `art_accepted` and `performance_accepted` false until the corresponding explicit gates pass.
- Rejected reductions and superseded composition experiments are described in [the history](log/ville-procedurale-historique.md).

**Research informing this implementation**

- [WOHA, Kampung Admiralty](https://woha.net/project/kampung-admiralty/): shared civic functions, housing and planted common spaces inform the habitat hierarchy.
- [Ramboll, landscape at Kampung Admiralty](https://computationaldesign.ramboll.co.uk/lets-close-the-gap/kampung-admiralty-working-with-nature-to-transform-the-ecological-value-of-a-neighbourhood): productive gardens and water management inform shared planted spaces; this implementation does not simulate their hydrology.
- [URA, Marina South urban design guide](https://www.ura.gov.sg/-/media/Corporate/Guidelines/Urban-Design/Marina-South/Marina-South-Urban-Design-Guide.pdf): reduced vehicular land use informs the pedestrian priority.
- [Parish and Müller, Procedural Modeling of Cities](https://cgl.ethz.ch/Downloads/Publications/Papers/2001/p_Par01.pdf): separate circulation, placement constraints and generated geometry; its street/subdivision grammar is not the chosen art direction.
- [Epic, World Partition HLOD](https://dev.epicgames.com/documentation/unreal-engine/world-partition---hierarchical-level-of-detail-in-unreal-engine?lang=en-US): reference for later district aggregation, not a feature implemented here.
- [Microsoft, extended draw command information](https://microsoft.github.io/hlsl-specs/proposals/0015-extended-command-info/): system instance IDs do not include the input-assembler start-instance offset.

- [WOHA, Self-Sufficient City](https://woha.net/project/self-sufficient-city/): layered density, shared productive space and mobility separated from planted ground inform this composition; its building forms are not copied.
- [NVIDIA, GPU Gems ambient occlusion](https://developer.nvidia.com/gpugems/gpugems/part-iii-materials/chapter-17-ambient-occlusion): offline surface visibility informs the bounded indirect-light term.
- [Joost van Dongen, Interior Mapping](https://www.proun-game.com/Oogst3D/CODING/InteriorMapping/InteriorMapping.pdf): analytic virtual rooms behind windows.
- [Epic, physically based materials](https://dev.epicgames.com/documentation/unreal-engine/physically-based-materials?application_version=4.27&lang=en-US): coherent roughness, reflectance and surface detail.
