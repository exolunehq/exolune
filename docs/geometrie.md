# Geometry: relief and its overlays

Status: reference, since 2026-10-23. Complete `principes.md`, which refers to it.

**Rocky shore step, 2026-12-31**

- **Erosion of the existing relief.** Between beaches and cliffs, `ErosionShoreStep` (`Erosion.hlsli`) cuts a broken step of 1.2 to 6 m, with ribs and small coves. It reads the shore's own slope and acts from 8 m under the sea to 14 m above it. Beaches, gentler than `SHORE_STEP_SLOPE`, keep their profile.
- **Existing blocks, placed denser.** The step's foot gathers more of the stones already scattered, some standing in the water. No new mesh.

**Surf, 2026-12-30**

- **Dynamic water surface.** The [surf](spec-rivages.md) displaces the existing sea vertices and covers or bares the shore's own. The bed is Exolune's terrain, read at 1 m; the relief is unchanged.

**Residential access, 2026-12-21**

- **Manufactured overlay.** [The V10 fitting](../MyPlanetEngine/CityHome.inl) follows the generated shell in local coordinates. It lifts the loft roof, lining and solar skin together over the well. It brings the lower vault below the finish floor. The original ground, terrace, storey and threshold elevations stay fixed.
- **Walkable geometry.** Twenty oak steps follow the original continuous walking helix. The spindle and upper return use body-height barriers. The moving cedar panel replaces its fixed wall contact. Door queries use radial eye altitude and the full opening.
- **Furnishings.** A bedside table and lamp move together. The patio study table, seating and tabletop objects share an offset away from the door. Contact volumes follow each assembly.

**Lunar districts, 2026-12-21**

- **Manufactured overlay.** [The route solver](../tools/city/lunar_districts.py) seats existing modules on connected terraces of the Moon 1 field. Earthworks and the local rock mask follow the footprint. The natural elevation function is unchanged.
- **Walkable geometry.** [Gallery joints](../MyPlanetEngine/CityPier.inl) trim the tube and its contact triangles against the same bisectors. EVA decking, the shared three-bay forecourt and four hangar aprons sit 45 mm above their graded supports. Flush inlays share the surface mesh.
- **Landing support.** The active bank supplies each mission deck by index, independently of the visible V9. The original catalogue coordinates remain a fallback when a deck is absent.

**Lunar landing support, 2026-12-21**

- **Manufactured contact overlay.** Fit a [landing disk](../MyPlanetEngine/LandingDeck.h) inside the centre triangles of each pad's walkable deck. The disk stays with the pad when the parked shuttle leaves.
- **Shared physical queries.** [The lunar contact field](../MyPlanetEngine/D3DAppCity.cpp) supplies the deck height to mission placement, guidance, hull sweeps and the three landing shoes. Match the city shader's angular bounds. Join the graded apron beneath the rim, clear of the steps and docking collar.
- **Unchanged geometry.** Keep the relief generator, grading bank, walk triangles, visible surfaces and landing tolerances intact. [CPU checks](../tools/tests/check_airless.cpp) cover a raised deck, incomplete support, gear contact and the swept hull.

**Port access and flight contact, 2026-12-20**

- **Terrain sampling.** After consecutive paired rebuilds, a compatible anchor triggers a fresh exact grid. Later frames can reuse it within the existing displacement, orientation, coverage and scale limits. This changes where the rendered lattice samples the same field. Contact queries and terrain generation are unchanged.

- **Rendering only.** Batch the existing V9 shadow triangles in source order. The vegetation depth table references the same plant slots. The diagnostic hull controls affect drawing alone.

- **Rendering only.** City visibility uses bounds on the bent placements. The shadow stream can share identical positions within an articulated part. Keep triangle order, all surface meshes, all collision volumes and the planetary field unchanged. Camera and light volumes select skinned actors independently.

- **Rendering only.** Project both old and current ship shadows into the terrain history test. This changes shading reuse alone. Preserve terrain topology, depth, contact tests and water.

- **Mobile overlay.** [V9 recall](../MyPlanetEngine/D3DAppRecall.cpp) moves the existing hull, rig and light sources between body-relative poses. Reserve the destination in both the city draw list and its collision list. Keep the vacated berth empty in view. The exterior pilot uses the existing articulated body. No terrain field or bank mesh changes.

- **Read-only terrain queries.** [Shore profiles](../MyPlanetEngine/AtlasSurvey.hlsl), route lookahead and pickup probes sample existing ground. Keep generation, grading, erosion and bank sources unchanged.
- **Manufactured overlay.** [Lunar piers](../MyPlanetEngine/CityPier.inl) reuse protected port sections and branch from the terminal path. Test continuous support, headroom and both doors on every path to the rear stair.
- **Collision and occupants.** Fit [three dry contacts](../MyPlanetEngine/TransportLanding.h) independently of the swept hull. Apply the same frame to the V9 deck, feet, camera, door and passenger seats. The mobile cabin adds no landscape geometry.

**Lunar port and surface transport, 2026-12-20**

- **Parked craft.** Fit a [closed transport](../MyPlanetEngine/ParkedV9.h) to each existing shuttle berth. Use the approved VSX4 packet, gear pose, support plane and five city LODs. Release the static hull and all draw passes together when a live ship occupies the berth.
- **Walkable deck.** Bridge a free docking collar to its graded apron at the collar width. Two unconnected entrances add 28 walkable triangles and four side faces. Preserve the existing tunnel and bank hashes.

- **Manufactured overlay.** Four bays alternate the [LVR fleet](../assets/rover/README.md). Two section grids share the port sill and control anchors across four LODs. Thirty-two slots bind wheel pairs, rods, barrels, door, steps and yoke in colour, glass and shadows. Preserve the graded surface and tyre overlay.
- **Access.** [Entry motion](../MyPlanetEngine/RoverBoarding.h) uses chassis-local tread, handrail, seat and pedal anchors. Validate the port landing in the graded chart before dismount.
- **Cabin mechanism.** Rotate the two shafts by 21° towards vertical at fixed grip centres. Sweep the spoke sections to the new sockets. Keep the steering column, pedal anchors and wheelbase unchanged.
- **Character overlay.** [Pressure garment](../MyPlanetEngine/CharacterSuit.inl) trim, sleeves, knees, gaiters and helmet follow the owner skeleton. Preserve sole and finger contact vertices. Draw the helmet externally and in the owner's shadow.
- **Dynamic support.** Four or six contact heights sample the graded lunar chart and reachable deck. The chassis and seated player follow that frame. Collision proxies follow the vehicle and accepted rocks.
- **Scatter.** Thin the existing rock distribution on the free side of the protected bank. Retain the position, scale and support of each surviving rock.
- **Optical detail.** Fine chips, partial burial, compacted tyre prints, deposited dust and contact shadows leave the terrain height field unchanged.

**First-person thumbs, 2026-12-16**

- Dynamic character geometry. Taper both [thumb surfaces](../MyPlanetEngine/CharacterHands.inl) from the retained web to the pad. Scale the skinning span with the digit radius. Refit the two [closed grips](../MyPlanetEngine/CharacterPilot.cpp) independently. The crew bank, grip meshes, collision and terrain stay unchanged.
- Shading only. Anchor the finger shadow volumes to the fitted sections in joint space.

**V9 pilot transfer, 2026-12-16**

- Dynamic character contact. Define the [footfalls](../MyPlanetEngine/V9Transfer.h) relative to the cushion and deck. Fit each weighted tread after the ankle turns. Keep one foot inside and one outside until the [seated pivot](../tools/characters/check_v9_motion.py). The meshes, support surfaces, terrain and banks stay unchanged.
- Manufactured vehicle articulation. The [V9 cook](../assets/vaisseau/navette_aaa/flight_packet.py) assigns the port armrest to rigid slot 95 and supplies its support hull. [The hinge](../MyPlanetEngine/V9Armrest.h) carries the throttle after its own pivot. The stowed pose, vertices, materials and deck stay unchanged.
- Dynamic character geometry. The [pilot approach](../MyPlanetEngine/V9Transfer.h) bends the player under the canopy and moves the limbs around the existing chair. The eye follows the same clock in hull space.
- The [clearance check](../tools/characters/check_v9_transfer.py) reads the installed VSX. The seat, floor, control pivots, walking collision, city and planetary relief retain their geometry.

**Pedestrian contacts, 2026-12-28**

- Dynamic character geometry. [Foot placement](../MyPlanetEngine/CharacterFeet.cpp) adjusts the pose against existing terrain grades, paths and cabin surfaces. The V9 stand uses the local grade where the apron has no walkable mesh.
- Moving pedestrian support. [Footsteps](../MyPlanetEngine/V9Footsteps.h) uses the eight deployed treads and landing in the existing walking profile. The hull, terrain and character banks remain unchanged.
- Shading only. [Local contacts](../MyPlanetEngine/LocalContacts.hlsli) uses camera-relative capsules for indirect visibility. These capsules have no collision or navigation role.

**Walkable V9, 2026-12-16**

- Manufactured vehicle geometry. The [door cook](../assets/vaisseau/navette_aaa/flight_door.py) opens both faces of the aft bulkhead and fits sliding leaves. The existing stair, deck, seat shells, flight controls and landing gear retain their source geometry.
- Moving pedestrian support. The [V9 profile](../MyPlanetEngine/V9Cabin.h) samples each tread, the hinge, deck and headroom over the local terrain or apron. Project wall contacts onto the walking tangent plane. Planetary relief, grading and city geometry remain unchanged.
- Dynamic character geometry. The [passenger fit](../MyPlanetEngine/V9Seats.h) folds the legs inside the measured row pitch. Preserve the walking capsule in the aisle.

**First-person hands and seated posture, 2026-12-16**

- Dynamic actor geometry replaces ten finger ends on the local skin. It preserves the webs and wrist attachment, refines the palms and rebuilds the hinges, pads and nail beds. The same indices and weights serve the colour and shadow passes.
- The upper spine bends with the occupied V9 station. The eye follows that motion. The existing cushion, controls, pedals, collision surfaces and planetary relief stay unchanged.

**V9 close contacts, 2026-12-16**

- Dynamic actor geometry gains a private elbow and knee subdivision at bank upload. Preserve the boot soles and source crowd. The same refined surface casts the shadow.
- Manufactured interior geometry loses one separate 44-triangle tab from the flight stick. The V9 cook rebuilds the corresponding support envelope. Keep both control pivots, lever and pedal planes. Planetary terrain and walking support are unchanged.

**Seating and V9 pilot, 2026-12-16**

- Dynamic character geometry follows the supported approach, cushion and articulated limb pose. The checked path uses the existing city solids and walking patch.
- The V9 pelvis, grip points and tread planes are metric contacts on the existing VSX4 mesh. The panel light and eye arc affect appearance and visibility only. Terrain, support geometry, hull and furniture meshes are unchanged.

**First-person character, 2026-12-16**

- The local index subset and articulated body are dynamic character geometry. Sole samples come from the same weighted vertices. The complete player mesh casts the shadow.
- Foot placement reads the existing walking patch and manufactured support. Invert the city tangent projection on the same sphere after a collision.
- The front of a curved row follows the clear edge of each placed cushion. This affects posture and knee clearance. Terrain, plant, building and furniture meshes are unchanged.

**Bench and boarding contact, 2026-12-16**

- Two manufactured bench variants replace the closed shells inside their reserved footprints. Keep their soil, plant instances and five levels. The slats, backrests, feet and rim are manufactured geometry.
- Stair, landing and parked hull contact use the existing structural surfaces. Missing collision comes from the first mesh level. The walker still samples the underlying terrain on the way off the last step.
- Seat height, walking clearance and floor finish are queries on placed geometry. They leave the terrain and building meshes unchanged.

**City ground and contact, 2026-12-15**

- The graded terrain remains the source of ground height. Paths, fitted aprons, commons and exposed treads are manufactured overlays. The apron follows the first tread and joins the graded path.
- Lawn blades, shrubs and gravel use existing procedural ground and plant detail. Their distribution follows a sampled distance to the manufactured surfaces. The field leaves the relief and its collision surface unchanged.
- Furniture contact spans, seat anchors and weather cover derive from placed models. These CPU queries and the glass water normals add no building geometry. [Settlement integration](spec-ville-procedurale.md#pedestrian-contact-and-gardens)

**Flight speed streaks, 2026-12-06.** Transient observer effects. Each ribbon spans two points along the apparent travel of a world-space grain. Its depth and the ship's opaque surfaces determine visibility. The same field works over land, ocean and in vacuum. [Flight optics](spec-vol-immersion.md#weather-sightlines-and-perceived-speed)

**Walking visor water, 2026-12-06.** The exterior water surface is a height field on the existing curved glass. Longitude and latitude locate droplets in metres along the dome. The height gradient supplies the water normal at each optical exit point. [Walking visor optics](spec-vol-immersion.md#weather-sightlines-and-perceived-speed)

**Airborne weather and suit glass, 2026-12-05.** Temporary ribbons and leaf surfaces follow the local air and use the opaque scene depth. The walking shader traces two curved optical interfaces across the full view. Rain and discharge light use the transport ship's existing glazing. [Weather and sightlines](spec-vol-immersion.md#weather-sightlines-and-perceived-speed)

**Cold tundra and mountain cover.** The terrain supplies the root support, slope and elevation. The habitat changes the dimensions of existing shoots and crowns. Mesh topology, root admission and source LOD limits are shared by both review states.

**Woodland violet rosettes, 2026-12-04**

- Classification is optical coverage on existing plant triangles. The model's UV bands distinguish stems, basal leaves, petals and flower centres.
- The dormant projection uses the same rooted mesh and reveals the leaves below the flower heads. The upper stalk recedes to the basal foliage along its authored UV coordinate. The live mesh and its projected views retain the same triangle allocations. [Flight route](../tools/tests/2026-12-04-floraison-violettes.txt)

**Filtered vegetation, 2026-12-04**

- Classification is optical coverage on existing terrain and vegetation triangles.
- Meshes, roots, admission distances and triangle allocations are the inputs to this treatment.
- The terrain integrates the unresolved portion of those silhouettes. [Native flight route](../tools/tests/2026-12-04-raccord-vegetation.txt)

## **Seasonal tree crowns, 2026-12-04**

- Seasonal leaf loss changes visibility on existing foliage triangles. The model frame anchors retained leaf clusters to their branches across camera movement. Branches, roots, terrain support and LOD meshes retain their geometry. The distant surface integrates the regional fraction of retained crown area. [June and December flight](../tools/tests/2026-12-04-feuillage-juin-decembre.txt)

- Winter understory uses the same visibility rule on each deciduous shrub's existing leaf material. Its woody stems keep their silhouettes. [Shrub flight](../tools/tests/2026-12-04-arbustes-hiver.txt)

## **Formation, regional forest and season review, 2026-12-04**

- Maquis edge redistribution belongs to the terrain-supported vegetation overlay. Its continuous horizontal transport refits the existing roots to accepted ground. The terrain handoff uses the corresponding change in stem density.
- Tropical crown scaling changes existing plant silhouettes. Forest associations select existing models within the source root’s triangle allowance. The same habitat supplies the unresolved canopy.
- The annual clock changes solar direction and grass reflectance. Ground, blade topology and woody recruitment use their existing allocations. [Flight route](../tools/tests/2026-12-04-formations-et-saisons.txt)

## **Maquis openings and monsoon groves, 2026-12-04**

- This trial redistributes terrain-supported woody instances. Each eligible root moves horizontally within its stand and samples the destination terrain height, slope, water and settlement clearance. Near tree bases refit their four contact heights. An unsuitable destination keeps the original root.
- Two reversible horizontal deformations place the stems across overlapping scales. Their local area change supplies the terrain, forest columns and reflections.
- The foliage bank supplies the meshes, impostors and their triangle counts. [Seasonal stand layout](recherche-biomes-et-rives.md#woody-openings-and-groves)

## **Coastal shingle, 2026-12-04**

- Within a shingle bed, local sorting scales each stone in all three dimensions. The fine gravel fills gaps below its local surface while retaining shallow relief from the underlying grains. The terrain, reflection depth and close-view parallax share that exposed stone height. The overlay uses the existing terrain indices. [Sorting review](../tools/tests/2026-12-04-tri-galets.txt)

- This is a geometric detail overlay below the 13.5 m terrain octave. Resolved marine deposits displace existing vertices along the local vertical. The terrain depth pass and colour pass share these positions. The water reflection guard samples height at its own grid spacing.
- The installed cobble height map supplies metres relative to the local mean bed. Colour and height share the anchored tile transform. The shading pass reprojects the residual stone height when the pixel resolves more than the mesh. Fine grit contributes to surface shading. Walking, plant roots and hydrology take their support from the underlying terrain. [Flight route](../tools/tests/2026-12-04-galets-en-relief.txt)

**Sediment and seasonal crowns, 2026-12-04**

- The terrain mesh, wet channel section and physical bank define the fluvial surface. Fine-grid samples carry an extra scalar for dry sediment coverage. Filtered river gravel is a surface material.
- Seasonal crowns select from existing source meshes at existing roots. LOD substitutions and mesh-to-impostor fades stay within the original root's submitted triangle allowance. [Biome and shore review](recherche-biomes-et-rives.md)

**Beach and riverbank vegetation, 2026-12-03**

- Surface cover and plant placement use the existing coastal and fluvial relief. The channel cross-section supplies an additional sediment-mobility weight.
- Active sand excludes tuft, shrub and tree roots. Pioneer tussocks reuse existing tufts as the upper dune stabilises. Gravel uses the existing scree texture and the reach's local rock colour. Vegetation keeps its source meshes, instance limits and LODs. [Shore habitats](recherche-biomes-et-rives.md#shore-habitats-in-flight)

**Meadow roots on terrain, 2026-12-03**

- The seasonal grass trial redistributes shoots around admitted roots. Each tuft keeps its 448 triangles. A shared habitat weight controls shoot distribution, terrain turf and reflection. [Terrestrial flight](recherche-biomes-et-rives.md#terrestrial-flight-trial--dry-summers-and-monsoons)

- Grass is a cover overlay. Each redistributed group takes its elevation from the local rendered terrain triangle. The reference foot supports groups that cannot spread onto a valid triangle. Water level, slope and occupied city ground constrain the spread. [Grass prototype](recherche-prairies.md#in-engine-comparison)
- In the altitude review, two leaves can share a basal sheath on an existing shoot. Each batch retains its index buffer, terrain support and 448 triangles. Unresolved grass modifies the material on the terrain surface.

**Forest stands on terrain, 2026-12-03**

- Vegetation is a cover overlay. The exact terrain supplies root elevation, slope and water level.
- Mature stands select high-crowned forms from the existing bank. Distant crowns occupy four height intervals above their local terrain.
- Grazing ridge silhouettes use the individual trees. The optical volume participates in terrain shading. [Forest rendering](spec-rendu-vegetation.md#forest-edges-and-distant-stands)

**Stabilized sea cliffs and 3D geological rock formations, 2026-12-01**

- Disabled the experimental folded and radial cornices (`TERRAIN_FOLD_REVIEW = 0`, `TERRAIN_CORNICE_RADIAL = 0`).
- Stabilized coastal heightfield cliffs at planetary scale in `Erosion.hlsli`, `Materials.hlsli` and `PixelShader.hlsl`: bounded physical face slope (`EROSION_CLIFF_MAX_SLOPE`), symmetric 3.5-cell profile filtering, band-limited meso headlands/coves, smooth C2 `coverNormal` beyond `DECISION_BASELINE`, and saltwater splash-zone snow clearance.
- Added planet-fixed GPU-instanced 3D geological rock formations (`OUTCROPS`, octaves 2–4, 4–32 m width) across 16 watertight 30³ Surface Nets monoliths (3,028–4,476 triangles, `OUTCROP_VERTICES = 14400`) in four reference-guided habitats: flared coastal headland buttresses, wide tabular stepped escarpment ribs, slope-hugging alpine granite ribs on steep bare mountain walls, and faceted pyramidal coastal sea stacks.
- Formations are extracted from wall-anchored, flared geological rock-prism SDFs cut by beveled tectonic cleavage planes, band-limited strata and dihedral fissures, refined by one crisp Taubin pass and exact SDF projection with verified CW outward winding (zero ray-jump slivers, zero sawtooth teeth, zero floating diving boards). `mOutcropPSO` uses back-face culling and `mOutcropShadowPSO` casts shadows from back faces (`CULL_MODE_FRONT` + depth bias) while `OutcropPixel.hlsl` and `PixelShader.hlsl` sample `SampleFoliageShadow` with smooth geometric normals, eliminating striped shadow acne. Per-pixel terrain contact welding (`SampleTerrainContact`) matches normals, `StrataColumn`, cover and AO cleanly; strict `m.rock * snowFree` filtering keeps snowy mountain slopes and scree flanks clean, while formations emerge smoothly over 14–32 px. Setting `OUTCROP_STRENGTH = 0` disables the overlay cleanly. [Flight review route](../tools/tests/2026-12-01-geometrie-proche.txt)

**Folded dry rock beds, 2026-11-30**

- Added terrain detail in the native review branch. The existing 8 m bed, 32 m fold and 12 m joints govern a retreat of up to 2.2 m along the substrate normal. The displaced sheet can have a floor, a ceiling and a roof on the same radial line.
- The field uses the planet-fixed 0.125 m relief footprint and a 2 m normal stencil. Soft beds on steep, dry, ungraded rock can retreat. Local curvature limits their travel. Water, graded pads and hard layers retain their support.
- `TERRAIN_FOLD_REVIEW` switches the fold in rendering, flight and walking together. Flight and walking query the physical field at 0.125 m around the body. The near mesh reconstructs its displacement from a body-fixed sample grid. This changes the rendered silhouette, depth and occlusion of the folded ground. [Geometry and motion controls](recherche-geometrie-proximite.md#folded-bed-review)

**River reflection and bed optics, 2026-11-29**

- The off-screen reflection samples a reduced drawing of the existing terrain vertices and the same planet-placed trees. The refracted bed uses the slope and depth of that terrain. Both are optical representations of the planetary geometry. [Inland water](spec-eaux-interieures.md)

**Dry rock cornices, 2026-11-29**

- Added relief below the 13.5 m terrain octave. A body-fixed 32 m fold and 12 m joints interrupt a bed with vertical periods of 8 m and 4 m. The two signed components together displace the ground by at most 0.48 m.
- The shared physical height supplies flight and walking contact, plant roots, rock placement, depth and land silhouettes. The bed fades in above a parent slope of 0.55 and away from water and graded surfaces.
- Each component fades between twelve and eight samples per period, accounting for the elevation change across a cell. The near pass subdivides the existing triangles fractionally up to five segments per edge in cells 0.32 to 1.60 m wide. Adjacent patches derive edge factors from their shared endpoints. Beyond this band the ordinary mesh carries the part it resolves.
- The domain shader recomputes the bed on the interpolated parent triangle at each draw. Its input is the current terrain. Contact probes use the full field at their own footprint. The overlay is a radial height field and can form recesses and lips with a single surface height at each ground point.

**Forest floor and scree, 2026-11-29**

- The terrain supports instanced stones, tufts, fallen trunks, branches and stumps. Their footprints follow local slope, cover and water. The texture carries the finer litter and gravel.
- The botanical review bank supplies generated trunks, crowns and understory for existing plant roles. Model choice preserves the planetary placement and root contact field. [Ground objects](spec-objets-proximite.md)

**Transport flight controls, 2026-11-25.** Manufactured vehicle geometry. Each 0.69 m elevon uses the upper and lower surfaces of the existing outer wing. The fixed wing and moving panel have closed ribs at the cut. Each elevon folds with its parent wing. The two existing fin leaves retain their individual cylinders. Rendering, shadows and contact share the hinge transforms. [Transport controls](spec-vaisseau.md)

**Transport landing support, 2026-11-24.** Vehicle contact geometry. Sample the existing terrain or lunar surface below the three authored gear pads. Their plane supplies the parked attitude and height. Surface water and slopes over 12° exclude a landing site. [Transport landing](spec-vaisseau.md)

**Transport exhausts, 2026-11-24.** Manufactured hull fittings and transient optical volumes. Each auxiliary collar follows the fixed skin around its complete perimeter. Five gas sheets start between the blades of each side grille. Both exhausts follow the selected straight axis from those fixed openings, from aft thrust through vertical lift. Four ventral outlets emit stabilizing pulses under hover load. [Shuttle jets](spec-vaisseau.md#jets-and-shadows)

**Navette AAA folding wings, 2026-11-24.** Manufactured player vehicle. Native landing clearance follows the lowest projected support across the animated packet. The bay follows the original face between the two shoulder bevels. The wing plane rises aft by 1.04°. A central shutter parks above each folded wing. Two pinned hydraulic rams carry each main door. The deployed span is 7.46 m. [Shuttle recipe](../assets/vaisseau/navette_aaa/README.md)

**Shuttle entry light, 2026-11-21.** Manufactured canopy optics. The glass contact line comes from the signed boundary of the existing fitted pane. The shock volume uses the existing hull. Planetary terrain and contact keep their existing geometry.

**Cockpit and suit optics, 2026-11-20.** Manufactured-surface shading and observer optics. The Navigator's existing outer skin supplies the panoramic optical surface inside the cabin opening. The walking visor is a camera-space optical treatment. Proposed hull motion reaches the established planetary contact field. [Flight, canopy and suit](spec-vol-immersion.md)

**Entry gas and sparks, 2026-11-20.** Transient optical volume and particles around each manufactured spacecraft. The volume follows the physical size of the bow and flanks. Opaque structures occlude the gas and sparks according to their depth. Planetary relief and collision use the shared terrain field. [Entry optics](spec-vol-immersion.md#assets-and-ownership)

**Stable plant admission, 2026-11-20.** Placement correction for terrain-seated vegetation overlays. Decide habitat on the fixed relief and seat each retained plant on its existing support surface. [Placement stability](vegetation-planetaire.md#placement-stability-2026-11-20)

**Flank scoria cones, 2026-11-20.** Replacement of a local profile inside the existing volcanic terrain layer before erosion. Vents cluster along fissures. Asymmetric aprons, craters and breaches shape the same deposit sampled by the mesh and terrain queries. [Volcanism](spec-volcanisme.md#flank-scoria-cones-2026-11-20)

**Cliff cover during approach, 2026-11-20.** Sampling support and material classification on the shared mesh. View culling retains the wide slope stencil. Cover can read the inclination of an already resolved triangle. [Terrain texturing](spec-texturage-universel.md#continuous-cover-on-cliff-faces-2026-11-20)

**Lake coverage across the sliding grid, 2026-11-20.** Rendering correction at the fine-grid and ring boundary. Classify standing water from the existing drainage stage when the fine samples are unavailable. See `spec-eaux-interieures.md`.

**Coastal waterline, 2026-11-21.** Ocean and foam coverage on the shared terrain. A shore-resolving triangle can occlude the water above its wave. Larger cells hand coverage to the signed terrain contour. The same terrain vertices supply relief and contact. [Inland and coastal water](spec-eaux-interieures.md)

**Orbital lake coverage, 2026-11-20.** Representation of standing water on the shared terrain. A bounded finer bed sample supplies wet area and depth during screen-space reconstruction. See `spec-eaux-interieures.md`.

**Graded scrub placement, 2026-11-20.** Density adjustment for terrain-seated vegetation overlays. The existing terrain-anchored candidate lattice samples the shared shrub density used for the distant canopy. See `vegetation-planetaire.md`.

**View-directed sliding terrain, 2026-11-20.** Reallocation and filtering of the shared relief. The face translates toward visible terrain on the nadir plane. The ring translation decreases toward the horizon envelope. The fine reconstruction overlaps the first rings with the same grid size. Contact and sea state read a separate nadir sample. The intermediate material bands supply colour and shading normals. See `spec-rendu-lointain.md` and `spec-texturage-universel.md`.

**Cloud weather bounds, 2026-11-19.** A culling bound for volumetric integration. A spherical weather rectangle can exclude a whole view or shadow segment using the filter support described in `spec-nuages.md`.

**Cirrus traversal, 2026-11-19.** View and shadow integration use a 10–12 km shell derived from the world-space profile and its numerical margin. The profile defines the visible shape, as described in `spec-nuages.md`.

**City earthworks, 2026-11-11:** a local replacement of the relief under a loaded city bank, not a planet-wide field. Level pads under buildings, plazas, field terraces and transport footings; banks of 1:2 on gentle ground and twice the ground's slope on steeper ground, up to 2:1, so they meet it within 24 m; entering over 2 m and rounded over 1.5 m of height; the natural relief untouched beyond. The materials classify a bank at 40 % of its slope: it keeps the ground it was cut from. The terrain mesh, pixels, screen relief, vegetation, horizons, walking and flight contact share the graded ground; erosion, the planet map and the city probe keep the natural relief. This replaces, inside the city's land grid, the 2026-11-07 rule that the planner never flattens; `spec-ville-procedurale.md#earthworks`.

**City/main integration, 2026-11-09:** manufactured overlays and body-scoped contact only. Retain the current terrestrial erosion and lunar physical fields. Export city support after erosion initialization; keep terrestrial occupation, walking surfaces and moss out of airless body contact. An older placement bank retains its original terrain hash; merging code does not recook its geometry.

**Distant terrain depth, 2026-11-08:** a representation correction, not a new terrain field. The filtered terrain map supplies the proxy's physical surface distance and ocean remains at sea level. The 8,192 m transition envelope remains a raster-coverage bound only; it no longer supplies cloud clipping depth or overwrites detailed depth. Colour blending does not interpolate signed distances; `spec-rendu-orbite.md`.

**Three airless manifests, 2026-11-08:** the two remaining moons receive the shared physical impact field with different seeds and their existing radii. The largest impact band is capped at 60% of body radius; this leaves the first moon's field unchanged. Meshes, fine grids, screen relief, contact and anchored stones use the same renderer and selected field. No additional detailed terrain buffers or terrestrial erosion changes; `spec-lune-terrain.md`.

**Free-camera contact, 2026-11-08:** contact-envelope consistency and motion response only. Stationary airless recovery now uses the same 2.5-radius support as moving contact and global clipping. Sliding redirects the remaining swept path under the same sample budget. The relief, rendered geometry, materials and object placement do not change; `spec-lune-terrain.md`.

**Airless reference iteration, 2026-11-08:** modification of the body-local physical field, not an added mesher or geometry overlay. Nine overlapping impact populations now include large basins, age-dependent depths, fractured walls, worn rims and complex central peaks. Mesh, contact and cooked distant normals sample that field. Footprint filtering and reconstructed material positions change its representation; dust colour and particulate photometry do not move geometry. The cooked atlas adds unresolved slope residuals at orbital distances without changing silhouettes or contact. The existing anchored object system supplies loose debris. Exolune's erosion settings and shared vertex budgets are unchanged; `spec-lune-terrain.md`.

**Airless moon, 2026-11-08:** a new body-local impact field, not an overlay on Exolune. The required implementation samples it through the same sliding planes, rings, fine grid and screen reconstruction as the main planet. Terrain and contact share the field; surface rocks and pebbles are added objects seated on it. The separate cube-sphere quadtree is rejected and archived in `log/spec-lune-terrain-historique.md`. No terrestrial erosion parameter changes. The descriptive contract applies to every body: `spec-manifestes-corps.md`. Integration status: `spec-lune-terrain.md`.

**Orbital exposure correction, 2026-11-07:** no mesh, relief, silhouette or body-position change. Only the light meter uses the existing planetary radius and observer altitude to locate the apparent horizon and atmospheric entry.

**Celestial prototype, 2026-11-07:** separate finite spheres, outside Exolune's terrain overlay system (`spec-ciel-celeste.md`). Three moons, three planets and the Sun use analytic intersections. Lunar craters change albedo and normals; planetary bands change albedo. No Exolune relief, landable lunar mesh or collision surface is added.

**Smooth Navigator prototype, 2026-11-03:** manufactured asset geometry, authored offline. A fitted quad control surface replaces the generated exterior skin and removes acquired dents; `recherche-vaisseau-navigateur.md`. The selectable `navigateur` profile loads its own package at scale ×4, nose −Y, up +Z, with 196,608 triangles. This exterior is outside the terrain overlay system; `spec-reflets-vaisseau.md`.

**Navigator cabin, 2026-11-03:** manufactured interior geometry, outside the terrain overlay system. A continuous wall, coved floor, rooted station and sensor follow the actual hull with a 12.5% inward margin. Five fitted solids complete the seat and recessed lateral consoles; all six cabin meshes are connected and closed. A large octagonal rear fitting replaces nine wall panels; formed pressure wells and a taller bucket seat refine the station. The cushion underside follows the evaluated seat shell. Console instrumentation adds graduated faces, knurled controls, captive seats and engraved legends within the existing two solids. Eight instrument sightlines are verified from the pilot eye. Actual mounting surfaces are checked at 1,876 points, with a maximum gap below 0.02 mm. The approved outer skin is retained. The cockpit eye is `(0, -0.65, 0.70)` m. The clear forward field is view-dependent rendering, with an opaque exterior; `spec-navigateur-cockpit-son.md`.

**Orbit evaluation, 2026-11-05:** exact activity indexing, conservative projected bounds, zero-contribution pruning and bounded GPU scheduling. Evaluation only; no new geometry, physical setting, sampling bandwidth or resolution. The missing screen stencil at the limb uses the existing filtered mesh/fine water fallback. Native precision limits and moving-camera measurements are in `diagnostic-orbite.md`.

**Further orbit evaluation, 2026-11-05 evening:** intersect candidate rectangles with the existing distance gate's spherical cap; merge the same section transitions directly; reduce screen results with four lanes per query. Evaluation only, with unchanged physical sections, quadrature and sampling. Native numerical differences remain subject to the existing tolerances; the remaining erosion cost is measured separately from correctness.

**Rivers' map for wide footprints, 2026-11-05 late night:** a startup map of the same filtered river evaluation, read in B-spline by footprints from one level-0 cell, alone from √2 cells. A filtering of step B, not a new shape; classified in the table below. Measurements and image checks in `diagnostic-orbite.md`.

**Walking, 2026-11-01:** a 0.5 m contact sampling of `ReliefElevation`, not a geometry overlay. No terrain vertex or generation setting changes; `spec-marche-ambiances.md` documents the height-field approximation and its limits.

**Flight contact, 2026-11-01:** a bounded triangulated sampling of the same relief and water stage, not a geometry overlay. No rendered vertex or terrain setting changes; `spec-vaisseau.md` describes the swept-body envelopes and sampling limits.

**Water contours, 2026-11-01:** a pixel evaluation of the same relief near unresolved water boundaries, not a geometry overlay. It changes water classification, stage and optics; mesh positions, depth, normals and silhouettes retain their existing sampling. The separate composed coastal incision filter is classified below; `spec-eaux-interieures.md` describes the rendering limits.

**Erosion against main, 2026-11-07:** the third batch's fine grid margin and plant ground pass are exact; its contour band changes water only. Channel banks after the photographs (`spec-erosion.md`): `RIVER_WIDTH_NOISE.x` from 3,000 to 1,500 m, `RIVER_BANK_EDGE` from (12 m, 0.16) to (25 m, 0.25), gentle reaches keeping 60 % of their bank displacement instead of 30 %: channel widths and shorelines. The second batch is exact, no geometry moved. The first: evaluation changes, classified here as they move geometry slightly. A connector's junction is placed by its meander at full detail at every footprint, formerly filtered with the query: sub-footprint. Under a full screen relief, mesh cells of a quarter map cell and wider read their rivers on the startup map: depth, silhouette and sun horizon only. The screen relief's crossfade ends at 200 km instead of 400 km. Measurements: `diagnostic-orbite.md`.

**Water contour rungs, 2026-11-06:** away from a shore's level, the contour evaluates the channels alone on the grid's ground. Evaluation only: the same wet fraction, stage, cut and current; no geometry, setting or sampling change.

**River evaluation, 2026-11-04:** skip zero-weight noise and unused wet-bank preparation; tighten interior chart searches while retaining the physical footprint and face-edge halo. The screen passes preserve both ray queries and composition order, share course evaluation across a GPU wave, and reuse only identical screen inputs. Evaluation only, no new geometry, setting or sampling resolution. The composed terrain, water, banks and current match the previous evaluation at tested footprints; `tools/hydro/verifie_evaluation_rivieres.py` and `spec-erosion.md`.
**Generated settlement, 2026-11-07.** Buildings, furniture, permeable paths and foundation skirts are manufactured placed overlays. The planner samples existing relief; it does not flatten, resculpt or replace terrain. Five source-derived mesh levels represent architecture. The occupancy mask removes natural instances from manufactured footprints and narrow access corridors. Exterior collision uses conservative building hulls; walking surfaces use the cooked ground triangles. Architecture materials and sunlight shadows change lighting only. See `spec-ville-procedurale.md`.

**Architectural detail, 2026-11-07.** Authored vestibules, opening mechanisms, furniture fittings, captive wheels and transport bearings add manufactured asset detail. Seeded floor spacing, setbacks and twists vary the building masters. Entrance coordinates steer the existing access paths. Virtual room depth and material fibres are shading only; they add no traversable interior, terrain displacement or collision geometry.

**Shrub witnesses, 2026-11-04.** Seeded stems, solid collars and curved leaf cutouts are placed detail in the existing shrub layer. The common terrain contact and climate distribution still determine placement. Seven mesh levels and a multiview impostor represent each reviewed shrub. See `spec-pipeline-creation3d.md`.

**Forest-floor study, 2026-11-04.** Flower colonies and woodland boulders add placed detail. The ground, rock and root moss layers change material response and fine normals. Terrain height and rock geometry remain sourced by their existing systems. See `spec-diversite-vegetale.md`.


**Local vegetation production, 2026-11-03:** generated wood, roots and individual leaves are added detail from placed plants. Continuous underside support and canonical XYZ root scaling affect plant geometry and attachments only; terrain remains the source of truth. The same deformed master feeds LODs and impostors, with protected near bases and bounded coarse error. Sampled runtime contact follows the existing ground without a horizontal squeeze. Structural variations change branch lift, crown spread, shear, twist and lean above the fixed lower fifth; `spec-pipeline-creation3d.md`.

**Radial tropical witness, 2026-11-03:** a generated lower trunk supports five primary and ten secondary cubic boughs, reconstructed offline and unified before leaf assembly. This changes the placed plant master, not terrain or planetary population. Its source, reconstructed region, seed, native levels and impostor remain explicit; `spec-pipeline-creation3d.md`.

**Vegetation diversity, 2026-11-02:** the default 31-model prototype and external 91-role review banks share the existing climate fields, population and terrain. Vertex wind moves placed detail around fixed roots. Porous forest transport changes light, not geometry or population; `spec-diversite-vegetale.md`.

**Near vegetation rendering, 2026-11-03:** seven levels refine the existing placed-detail overlay. Source wood remains exact at L1–L4; L0 adds bounded PN curvature while retaining source vertices, underside triangles and root support heights. Displacement is at most 0.5% of plant height, reduced to 0.1% horizontally on roots. Leaf and shoot reductions change plant detail only. Crown normals, bark microdetail, canopy transport, litter reflectance, observer adaptation and contact lighting do not alter terrain, placement or stored surface distance; `spec-rendu-vegetation.md`.

**Walking, 2026-11-02:** contact samples the existing `ReliefElevation` at 0.5 m spacing over a local footprint. This is a controller query, not a geometry overlay. Terrain generation and vegetation geometry remain unchanged; `spec-marche-ambiances.md` describes the height-field approximation.

**Navigator live faces, 2026-11-03:** manufactured detail within the existing console solids. Flat optical faces replace the fixed raised needles; the shader draws live heading and propulsion on those surfaces. Physical rims, contacts and the approved hull are unchanged. Display coordinates come from the authored mesh patches; no terrain overlay is changed.

## The rule

**The Exolune tectonic relief is the source of geometry truth,** since the 2026-10-31 (`spec-relief-tectonique.md`).

- **The large shapes, above 50 km, come from the tectonic map:** continents, margins, pits, chains, plateaus, rifts and ridges, narrow seas, calculated at startup (`Tectonics.cpp`), read in B-spline and put in profiles (`Tectonics.hlsli`, `Relief.hlsli`).
- **The coasts, from 60 to 3 km, are divided by type of margin,** a noise that moves the shore by a given distance: capes, bays, islands and rias on the steep coasts, cordons and lagoons on the flats.
- **The detail, under 50 km, comes from the noise of `Noise.hlsli`,** modulated by the geology of the map; the wider octave of the strings in folds along them.
- **From the original code,** written in the clean room since `recherche-relief.md`.
- **Before:** from 2026-10-20 to 2026-10-30, the port of the libnoise complexplanet example, commit `b7b8c76` and following; the 2026-10-31, an original rewrite of its composition, commit `f00004d`. There is nothing left of it.

- **The appearance of materials is worked in the rendering:** colors, textures, pixel normals, parallax, shadows. A desert that looks like a desert, a rock that looks like rock, it is first of all a rendering work.
- **Any geometry modification is an overlay,** listed in the table below before being merged.
- **Each overlay gives:** its family, wavelengths, amplitude, where it acts, its stop setting and spec.

**The three families of topcoats:**
1. **Filtering:** the same composition, from which we remove or round up what the grid cell cannot carry. The shape remains that of the relief on the scale of the grid cell.
2. **Add detail:** wavelengths that the relief does not have, under its finest octave, 13,5 m. Above, the form remains its own.
3. **Replacement:** the shape changes at scales that the relief already decides. We move away from the original composition.

**A replacement is a separate subject:**
- a dedicated spec and an explicit decision;
- a branch and a tag `piste/…` until it is decided;
- a setting that brings it back to 0.

## The superlayers

| Surcouche | Family | Scale | Amplitude | Where | Arrêt | Status |
|---|---|---|---|---|---|---|
| Geological 3D rock formations (`OUTCROPS`) | Added detail, placed rock overlays | octaves 2–5 (4–64 m width); 16 compound 6-block masters | flush-crested cliff buttresses, overhanging wall ledges, granite crags, pyramidal sea stacks; deep rooted skirts | rocky sea cliffs, steep exposed bedrock walls, exposed alpine spurs, shallow rocky surf off tall cliffs; never flat plains, lagoons, rivers or cities | `OUTCROP_STRENGTH = 0` | 2026-12-01 flight review candidate (`etude/geometrie-proche`); shadows in both cascades |
| Coastal cliff slope cap and filter | Filtering & correction within coastal erosion | `EROSION_CLIFF_FACE = 0.22`, physical face slope cap `1.25..1.80`, symmetric `1.75 * footprint` filter, band-limited 420 m / 180 m headlands | prevents 80° heightfield curtains and sliding-mesh rim shimmer | wave-eroded rocky coasts | `EROSION_CLIFF_RETREAT.x = 0` | 2026-12-01; cuts cold-cliff `TREMBLE` (TAA=0) MAE by 57% |
| Dry rock beds | Added relief | 8 m and 4 m vertical periods | At most 0.48 m either side of the parent surface | Exposed dry slopes, with shore and earthwork fades | `TERRAIN_FOLD_REVIEW = 0`, `TERRAIN_CORNICE_RADIAL = 0` | disabled 2026-12-01 in favour of stabilized cliffs + 3D rock formations |
| City earthworks | Local replacement | pads of 6 to 170 m; banks of 1:2, or twice the ground's slope up to 2:1, reached over 2 m, crest and toe rounded over 1.5 m, within 24 m of the pad; one loaded bank's land grid, 1 to 3 km | ground at the pad's level on the pad; within its bank, held to 1:2 from it; nothing beyond | terrain mesh, pixels, screen relief, vegetation, horizons, walking and flight contact near a loaded city; erosion, planet map, city probe and batch cameras read the natural relief | a bank without `grading.bin` | 2026-11-11; `spec-ville-procedurale.md#earthworks` |
| Rivers' map for wide footprints | Filtering | cells of about 25 km; sampling radius from one cell, alone from √2 cells | the complete evaluation filtered over one cell, beds folded into the ground; area kept, sharper than a much wider footprint's box | mesh vertices, distant screen texels, fine limb samples | without the map, `erosionMode.z = 0`: the courses at every footprint | 2026-11-05; `spec-erosion.md`; route `2026-11-05-orbite-correction.txt` |
| Composed river-corridor mean | Filtering | physical floor, wall, spur and bank transitions; sample footprint, minimum 2 m | signed local incision averaged with four-point quadrature on each piece; frozen local fields | step B valleys at every sampling resolution | part of the physical profile | 2026-11-03; `spec-erosion.md`; flight route `2026-11-03-approche-berges.txt` |
| Confluence bank matching | Replacement within erosion | at most nine combined nominal half-widths, within the connector; smooth angular onset to 12 degrees | downstream bank opens by the width deficit; opposite bank retains the land tongue; shifted section fits the receiving width | existing uninterrupted tributaries, at all viewing distances | `source-before-confluence-banks/` snapshot; `RIVER_CONFLUENCE.x = 0` disables added opening but keeps width matching | 2026-11-04; calibrated geometry, no sediment evolution; `spec-erosion.md` |
| Marine distributaries | Replacement within erosion | fan side offset up to 1.8 km | existing three-channel fan shares one mouth aperture | large low-gradient marine outlets on low coasts | raise `RIVER_DELTA.x/y` | Calibrated geometry; independent branch contacts remain open; `spec-erosion.md` |
| Fine bank contours | Replacement within erosion | 180, 45 and 11.25 m world octaves; displacement at most 25 m and one quarter of local width | independent opposing shorelines, smoother on gentle grades; terrain, wet support and placement agree | physical wet-channel boundaries | `RIVER_BANK_EDGE.x = 0` | 2026-11-04; filtered with the terrain bandwidth |
| Physical bank shoulders | Replacement within erosion | wet and dry runs bounded by half-width and `max(2 m, 4 depth/height)` | flat wet core, cubic wet shoulder; existing dry bank and terrace; exact local means | existing channel sections | previous quartic wet profile in the source snapshot | 2026-11-04; `RIVER_BANK_SHOULDER`; width and maximum depth unchanged |
| Contact-based mouth opening | Replacement within erosion | last eight nominal half-widths before first water, bounded by the course part | adds up to two half-widths, capped at 600 m; stage lowers to receiving water; dry bank height vanishes there | lake and sea mouths | `RIVER_MOUTH.x = 0` for widening | 2026-11-04; no coordinate conditions; no sediment evolution |
| Independent river/coastal envelopes | Composition within erosion | existing coastal and river extents | minimum of both profiles on their common substrate; prevents a second coastal cut into a lowered valley | step-B coastal catchments | previous source snapshot | 2026-11-04; no new physical scale; legacy network and original terrain retained |
| First-water river termination | Replacement within erosion | cached 256 m longitudinal search on 25 m terrain; 80 m submerged fade | clips channel and valley at the first lake or sea; removes its downstream flow contribution | rendered courses; original local runoff preserved | compare the saved pre-contact cache and original flow words | 2026-11-04; finite probe resolution, no new lake outflow routing |
| Dry head termination | Replacement within erosion | entire existing dry head extension | width and depth vanish together towards the source | fluvial dry continuations; existing glacial terrain is retained | previous source snapshot | 2026-11-04; no new connected tributary hierarchy |
| Progressive dry valley onset | Replacement within erosion | existing upstream links from 100 to 300 m³/s | width and depth share one monotone C1 growth; 15.625 % at 150 m³/s, 50 % at 200, full from 300; same terrain at every viewing distance | coarse drainage heads; water still starts at 300 m³/s | `source-before-head-scale/` snapshot | 2026-11-04; calibrated onset, no new subgrid network |
| River-bank relief | Replacement within erosion | 180, 45 and 11.25 m | centred bank-height variation up to 70%; physical wet width unchanged by this detail | actual terrain points on opposing banks | `RIVER_BANK_DETAIL.y = 0` | 2026-11-03; shared terrain/contact/placement, filtered octaves; `spec-erosion.md` |
| Riparian gravel and tufts | Added placed detail | existing object sizes and world lattice; bank band 40 m | existing meshes and burial; increased gravel and tuft probability within existing candidate bounds | dry loose banks; submerged ground rejected, slope and canopy controls retained | existing object switches | 2026-11-03; no independent terrain or object lattice; `spec-erosion.md` |
| Bank-distance envelope for recovered spurs | Correction within erosion | physical distance beyond the dry bank; 100 m rounded onset | retained height at most 0.6 times available bank distance; C1 soft cap preserves small lifts exactly; base valley walls and water sizing unchanged | step B's positive terrain recovery, including narrowing upstream courses | `EROSION_RIVERS = false` removes step B | 2026-11-03; review `2026-11-03-amont.txt`; `spec-erosion.md` |
| Filtered river section and coverage | Correction within erosion | physical banks at W and 2W; symmetric sampling radius; physical wet interval integrated separately | positive bank incision clipped against supporting ground before averaging; mean compact depth independent of wet fraction; no whole-footprint lowering to an unresolved river's stage | step B channels, including overlaps with a neighbour's dry bank; terminal lake stage retained | `EROSION_RIVERS = false` removes step B | 2026-11-03; analytic conservation for frozen single sections; overlap composition remains approximate; flight review `2026-11-03-eau-distance.txt`; `spec-erosion.md` |
| Valley spurs and variable channel widths | Replacement within erosion | existing terrain residual from the 50 km detail octaves down; water width fields at 12 km, 3 km and 750 m | positive residual reduces corridor incision, never raises original terrain; each flank contracts by a terrain factor from 0.25 to 1; smooth 60 m onset, no lift at the wet bank; the floor contains the displaced channel and dry banks; physical water-width factor 0.1 to 1.9 | step B corridors on the existing two-dimensional terrain | `EROSION_RIVERS = false` removes step B | 2026-11-03 candidate; flight review `2026-11-03-vallees.txt`; no new connected tributary hierarchy; `spec-erosion.md` |
| River corridors, erosion step B | Replacement within erosion | level 0 courses from 100 m³/s; tapered dry notches up to 300 m³/s; water fades in from 300 to 450 m³/s; meanders from 40 km; wavelengths above 20 km reserved for the bounded valley offset; floors 230 Q^0.4 m by rock and relief, capped at 8 km; base walls 300 m to 6 km, varied along the course; corridor half-width capped at 8.5 km | stage conditioned at startup where water runs, capped by sampled relief filtered at 500 m plus 15 m; node drops at most 3 %; partial cuts on dry notches; fill only where a river runs, over neither sea nor lake; channels up to 20 m deep | along selected courses on step A's relief; meanders add to lateral reach | `EROSION_RIVERS = false`: step A exactly | 2026-11-04, sized by discharge; flight review pending; `spec-erosion.md` |
| Ravines, erosion step A | Replacement within erosion, with detail under 13,5 m | periods from 5 km to 4,9 m, halving | 0,15 × period × the steering slope saturated at 0,8: up to a few hundred m at 5 km, about 0,6 m at 4,9 m; zero mean | land, faded in over the first 50 m of the steering ground; by rock, humidity and relief; none on slopes under 0,05, whole from 0,3; under 15 m, fading on slopes from 0,5 to 0,8 (`RAVINE_SLOPE`, `RAVINE_CLIFF`, 2026-11-09) | `EROSION_RAVINES = false`: the network's valleys as before | 2026-11-02; the old network's valleys, gullies, water, deltas and fans off; step B adds its own rivers and lakes; geometry accepted in flight according to the 2026-11-03 handoff; `spec-erosion.md` |
| Bounded valley/detail composition | Replacement within erosion | existing valley and detail scales | cut envelope bounds new excavation; compact water cut remains at most 20 m | existing drainage profiles, including their terminal segments | terrain call with `valleys = false`; water alone: `EROSION_WATER = 0` | 2026-11-01 first correction; no new settings; coarse routing and volcanic integration remain open; `spec-eaux-interieures.md` |
| Inland channels and lake surfaces | Replacement within erosion | discharge-sized channels; terminal catchments | quartic channel depth capped at 20 m; lake fill to the existing water-balance stage | existing erosion network | `EROSION_WATER = 0` | 2026-11-01 first implementation; `spec-eaux-interieures.md`; flight review pending |
| Global erosion and directional gullies | Replacement | network valleys; detail wavelengths from 11 km to 100 m | drained valley profiles; gully replacement constrained by the shared turning envelope | incised terrain, glacier-shaped troughs, river slopes and coasts | terrain call with `valleys = false`; gullies alone: `EROSION_GULLY_SHARE = 0` | Erosion branch, `spec-erosion.md`; 2026-11-01 blade correction awaiting flight review; conservative budget strongly attenuates rock gullies |
| Woodland boulders and flowering colonies | Added detail, placed objects | boulders 0.32–1.95 m wide; flower colonies use herb height | existing ground contact and burial | moist sheltered woodland soils and eligible flower patches | disable ordinary objects or vegetation | Review branch, 2026-11-04. See `spec-diversite-vegetale.md` |
| Rooted vegetation and structural variations | Added detail, placed plant meshes | root reach 0.14–2.4 m; existing stem and crown scales | plant vertices only; root underside support, four-contact quadratic and offline crown deformations above 20% height | climate-compatible rooted ground | choose the original catalogue, or disable plants | 2026-11-02 prototype; default 31 roles, external 91-role review; native art and performance pending; `spec-pipeline-creation3d.md` |
| Octaves filtered by grid cell | Filtering | under 2 grid cells, `MESH_BAND_LIMIT`  | octave replaced by its average | everywhere | none, it's sampling | in place |
| Connected coastal talus | Replacement within coastal erosion | nominal 35-degree apron at the physical cliff contact; 900 m patch field | existing cap of 22% of cliff height, never above the original terrain | wave-eroded rocky coasts | `EROSION_CLIFF_SCREE.y = 0` for talus alone | 2026-11-01 correction of the symmetric mound's artificial moat; `spec-erosion.md`; flight review pending |
| Coastal metric at physical scale | Filtering within coastal erosion | existing 9 km wave-erosion scale, for octaves and ria crease derivatives | controls the existing height contour and reach; does not change the source terrain | wave-eroded rocky coasts | part of `EROSION_CLIFF_SLOPE_KM`; no new setting | 2026-11-01 correction of cusp-driven walls; six CPU terrain witnesses pass; flight review pending |
| Composed coastal incision mean | Filtering within coastal erosion | symmetric radius `cellMetres * G`, fixed physical face `0.1 Hc` | never above original ground; lowering bounded by `Hc + 1 m` | wave-eroded rocky coasts | zero radius recovers the same physical section | 2026-11-01; exact local piecewise mean with frozen parameters; full 2D conservation and flight stability remain unproven |
| Valley cross-section mean | Filtering | radius of one mesh cell, minimum 2 m | the box mean of each section clipped by the point's ground: incision area kept at every footprint, never below the link's level; identical to 0.2 mm at 1 m spacing | network valleys | no new switch; part of the erosion profile | 2026-11-01; clipped before averaging since 2026-11-02, validated in flight |
| Maximum frequencies of terrain type and turbulence | Filtering | between ~100 km and ~6 km | 0,13/255 on screen; ribs of a few meters | everywhere |  `NO_LIMIT`  | removed the 2026-10-31 with the old relief |
| Rounded crests | Filtering | 2 grid cells, never under grid cells of 2 m | hollows and ridges of the billow and ridged multifractal, and chains of tectonic relief | everywhere |  `CREASE_ROUNDING` = 0 | in place |
| Expanded profiles | Filtering | 2 grid cells | pits, axial valleys, grabens, hollows of the transformants, cordons of the flat coasts: wider, shallower or less high, their average kept | everywhere | none, it's sampling | in place since the 2026-10-31 |
| Profiles crossing the sea | Filtering | part emerged on at least 2 grid cells, or completely drowned | including cords, spikes and overflows: core flattened, amplitude reduced, profile area retained; resolved profile unchanged | flat ribs; no distinct profile of arrow, plate or motu on this branch | grid cell null: original profile | 2026-10-31, `ReliefSeaProfile`, `spec-relief-tectonique.md` ; to be judged in flight |
| Relief of materials | Adding detail, which overflows | from the centimeter to the tile of 64 m | centimeters to a few meters; tile cornices from 64 m above 13,5 m | grid cells from 8 m and less |  `MATERIAL_RELIEF`, withdrawn | disabled the 2026-10-23, removed from code the 2026-10-30; tag `piste/parois-gradins`, where it is active; `log/spec-relief-reel.md`  |
| Walls and steps | Replacement | beds from 10 to 60 | up to two thirds of the thickness of a bed, i.e. 10 to 40 m | Steep slopes, grid cells of 16 m and less |  `WALL_RELIEF`, withdrawn | disabled the 2026-10-23, removed from code the 2026-10-30; tag `piste/parois-gradins` ; `log/spec-parois.md`  |
| Erosion filter | Replacement | ravines from 366 m to 11 m | tens of meters | all slopes, grid cells of 91 m and less |  `EROSION` = 0 | set aside, tag `piste/erosion-filtre`  |
| Real relief patches | Replacement | 1 to 200 m | of the actual place | Non-integrated | — | dalles IGN LiDAR HD dans `../donnees-terre/lidar-hd`, off-engine test not completed |
| Objects of proximity | Added detail, detail of laid floor, pebbles and tufts, never the bedrock | 3 cm to 2 m | buried from 8 % on rock to 40 % in loose soil; soil does not move | in rocky regions only, a recipe per soil: sand and bare soil, grass, scree, foot of real walls; by spots and by clusters, at the angle of repose; under 6 pixels or in grid cells more 1,5 times their width, nothing |  `PEBBLES`, `GRASS_ROCKS`, `DEBRIS_ABUNDANCE`, `TUFT_COVER` to 0 | experiment, tag `piste/objets-proximite`, `spec-objets-proximite.md`  |
| Plants | Adding detail, objects placed: trees and shrubs, never a form of relief | 0,5 to 64 m high | the ground does not move; the trunk buried at 15 % of the height; in the distance, the foot on the ground of the mesh, close on the exact ground; whole or absent, never growing | according to the climate, by regions and by spots, rare on the ridges; neither on the bare rock, nor on the scree, nor on the beach; under 5 to 8 pixels, the canopy in the soil material, at the height of trees, without moving a summit |  `MYPLANETENGINE_NO_PLANTS`, or no catalog | in place: the population of `piste/vegetation-v3`, drawn by planetary vegetation; plants generated v1 to v3 removed from code the 2026-10-30, tags `piste/vegetation`, `-v2` and `-v3` ; `recherche-vegetation.md`  |
| Prototype of detailed vegetation | Add detail, objects placed; representation by mesh, impostors or volumes | trees of 12 m in a bounded comparison plot; volumes of 32³ to 128³ | the ground does not move ; the feet follow the drawn mesh | deterministic plot attached to a planetary anchor; same poses in the three modes |  `MYPLANETENGINE_FOLIAGE`, withdrawn | prototype isolated, closed; removed from code the 2026-10-30, tag `jalon/24-vegetation-detaillee-main` ; `log/prototype-vegetation-volumique.md`  |
| Detailed planetary vegetation | Added detail, pose objects; mesh near and impostor far | height and width of the instances of the existing population; impostors multiviews, rectangles projected on their support | terrain does not change; extension of the lower trunk near under the foot | Same grid, climate and seeds; shrubs preserved |  `MYPLANETENGINE_NO_PLANTS`, or no catalog | in place, `jalon/24-vegetation-detaillee-main` and `jalon/25-vegetation-performance-main` ; the volume 64³ distant and other modes removed from the code the 2026-10-30, tag `piste/vegetation-relais-fondu` ; `vegetation-planetaire.md`  |
| Volcanoes | Replacement in the shared relief before erosion | Tectonic arcs, hotspot chains and rifts. Stratovolcanoes of 2–5 km, shields of 4–9 km, calderas, reefs, 15–40 m flows and scoria cones with 0.18–0.86 km equivalent radii | Around the startup catalogue. Widen each resolved profile to its sampling support | Terrain variant without volcanic edifices | `spec-volcanisme.md` |
| Tectonic relief | Replacement, decided: it's the relief | forms of more than 40 km, two texels of the tectonic map; the coasts of 60 to 3 km; the noise below | continents, plateaus, chains from 6,9 to 7,6 km, pits from −9,1 to −10,1 km, abysses to −4,5 km; coasts displaced from 8 to 12 km | everywhere | none: the old relief is at commit `f00004d`  | stages 1 to 3 of the 2026-10-31, defects corrected on the same day: coasts by margin type, emerging rifts and narrow seas, chain folds in two sets that alternate; their rise and their folds read in double precision, without walls on the ground, the rise in quintic; the more offset detail along the transformants, the cords along the smoothed shore, in arcs between passes; branch `bruit-propre`, to be judged in flight; `spec-relief-tectonique.md`  |
| Global erosion | Replacement, experimental | level 0 network at 20 km; its valleys from 40 km to bed width; gullies from 11 km to 100 m; cliffs and shore platforms within the 8 km coastal proxy, inland detail reach extended, access through a pre-erosion sea probe at 3 km, remnants around 130 m | valleys up to 2.3 km below the pre-erosion form at node p99, nominal fluvial slopes from 14 to 33°, glacial slope tangent 0.85; trough cross-section scale from 150 m to 1.5 km; deltas and fans; centered gullies, replacement bounded by the ground's critical slope, Sc = 1.25 on the mantle, approaching tan(70°) at rock-incision scales, transition from 300 m to 1 km according to mountain ranges, amplitude and equilibrium line, without reducing the underlying noise; parabolic U above the drained level, tangent walls; water and profiles joined through the same link; curves measured in the tangent plane, continuous parameters at joins; 2 km warp, no folding in 200 000 probes; support above 20 km preserved before finishing; arêtes near and above the equilibrium line, monotone profile with finite slope over the rounded crests, mean preserved; cliffs on a full-ground contour from 8 to 400 m, height from the slope of the sole main evaluation above 9 km, lowering bounded by Hc + 1 m; platform at −1 m then nominal 2 % slope, scree at 35° | land and exposed rocky coasts, `ReliefElevation(p, true)`; neither flat coasts nor sheltered bays | `valleys = false`; abrasion only: `EROSION_CLIFF_RETREAT.x = 0` | since 2026-10-31, troughs revisited on 2026-11-01, branch `erosion-globale`, existing tag `piste/erosion-globale`; coastal cliffs from the same day, checked in renders on seeds 0 and 1; stage frozen on 2026-11-01, blades and spikes reported in flight remain to fix; `spec-erosion.md` |

**Validated planetary models of the 2026-10-27:** added detail to the placed objects, milestone `jalon/24-vegetation-detaillee-main`. Hardwood Rakshi Games enriched to 7 010 triangles, pine evolveduk to 5 627 triangles, twelve climatic shrubs to 2 492–4 272 triangles. Leaves cut around mesh branches; normal by bouquets and visibilities pre-calculated without displacement of the tops. Instances and scope retained; `vegetation-planetaire.md`.

**Climate shrubs:** six families of two branched forms; same seeds and positions, reference crown preserved, height of silhouette adapted to the climate. The terrain does not change. The height diagnosis takes the average of the families; the distant cover remains superficial, without precise vertical parallax. `arbustes-climatiques.md`. Previous models and their tests remain described in `log/vegetation-planetaire-historique.md`.

**Water surface of spike FFT:** specific overlay, four cascades, amplitude of spectrum JONSWAP and swell; peaks under the sea, dampened by depth and filtered by the grid cell. The relief background is preserved. Displacement and normal share their derivatives; see [spec-mer-fft-spike.md](spec-mer-fft-spike.md). The first kernel remains in mer-animee.

**Are not top layers:**
- **The fine grid:** the same function, sampled four times finer, for pixel heights and normals. Since 2026-11-01, one cubic height reconstruction supplies both; this is shading, with no displaced mesh or refined silhouette (`spec-normales-spline.md`).
- **The screen relief and the coast's contour at the pixel:** the same function, filtered at the screen texel or at the pixel, for light, materials and the sea's coverage, since 2026-11-02. Shading only: the mesh keeps geometry, depth and silhouettes (`spec-rendu-lointain.md`).
- **The grid of the noise in pairs of floats, in flight:** the same function; the splitting of each octave on the grid into two floats, 48 bits, instead of a double, on the vertices that slide (`Noise.hlsli`, `optimisation.md`, round 8). The point is the same at 2·10⁻⁸ m; only the last bit of a height can change. The vertex under the camera remains in double precision; at a standstill, all the mesh also.
- **The planet map:** the same function on a cube fixed on the planet, 6 × 1 024², calculated at startup after the tectonic map (`PlanetMap.hlsli`). Data for mist and water: it does not move any vertices.
- **The tectonic map:** it is part of the relief, it is not a superlayer.
- **Parallax:** an illusion in pixels, without changing geometry.
- **The fine grain of pixels:** the octaves of relief that the grid cell does not bear, drawn in the light.

## The geometry track, apart

Opened the 2026-10-23, to resume after rendering. **The proximity geometry is waiting there:** the relief of materials and grades, disabled the 2026-10-23, are removed from the code the 2026-10-30; tag `piste/parois-gradins`. The rendering of the relief first goes as close as possible to photorealism. It appeared in the last meters, a sign that it is not yet well integrated into the generation by noise functions. The question: how to refine the relief under its scales, and by what? It landed then on complexplanet; it now lands on the tectonic relief.
- **noise functions or algorithms:** the erosion filter, `spec-parois-minerales.md`.
- **Real relief:** lidar patches melted by our noise functions.
- **Objects:** rocks sown in real volumes, `log/spec-parois.md`, option 3. Open the 2026-10-24 for stones and blocks: `spec-objets-proximite.md`.

**2026-11-20 · Flight surfaces**

- **Classification** Manufactured flight surfaces in ship coordinates. The Chasseur has two articulated sleeves. The Navette extends its original engine cowling.
- **Navette wing** The enamel and rolled return move outboard together. The folded span is 5.37 m and the open span is 8.56 m. The fixed stator edges establish the clearance under the lip.
- **Extension hardware** Each nacelle carries a keyed telescopic spar and paired round rams. The guide shoes attach to the rolled underside. The sleeves and their pins follow the wing actuator in both render and shadow geometry.
- **Turbine openings** The manufactured vane edges define five emitting slots per nacelle. Their projection along the film exhaust axis supplies the volume's curved source surface.
- **Shuttle body** Transverse sections taper the stern and rake the fin into the deck. The two airbrakes hinge above the fixed pressure shell.
- **Rendering** A local displacement and its gradient move the original vertices and tangent frames. Both shadow maps use the same vertex deformation.
- **Finish** The teal sill is paint on the enamel's second UV set. The four station-keeping outlets have fitted rims in the lower shell.
- **Bounds** The stowed airframe, wings and open flaps fit inside the 6.7 m ship radius. The bow shock uses the fixed hull while the wings protect themselves during hot entry.
- **Reference frame** The shell and actuators use ship coordinates. [Ship assembly](spec-vaisseau.md)

**2026-11-01 · Manufactured ship geometry**

- **Classification:** added detail on a manufactured asset, outside the terrain-overlay system.
- **Scope:** fitted console panels, curved console returns, integrated dashboard recesses, curved coaming, rolled foredeck, glazing retainer, seat upholstery, service fittings and identification plates.
- **Scale:** 1.5 mm recessed instrument faces, 10–28 mm pockets, a 34 × 12 mm glazing retainer and 4 mm seal.
- **Panel outlines:** seven custom skins follow their support contours with 7–12 mm margins and chamfered corners.
- **Dashboard curve:** the centre stays at 0.845 m; the shoulders lower by 35 mm along the dashboard plane.
- **Console junction:** a 65 mm lateral return meets the dashboard and the flat console bay at d = 3.84 m with tangent cubic sections.
- **Foredeck:** shoulder relief rises smoothly to at most 220 mm and fades before d = 3.8 m; the forward centreline lowers by at most 18 mm, fading before d = 2 m.
- **Sightline:** five eye positions cover the nominal eye, ±30 mm sideways and ±60 mm fore/aft; the camera settings are unchanged.
- **Attached details:** hull paint is regenerated from the new sections; the top and side forward attitude jets follow the revised skin.
- **Glass:** unchanged analytic shape, tessellated at 64 × 52 for the thinner retainer.
- **Reference frame:** the ship; no change to Exolune relief, planetary meshes or terrain settings.
- **Source:** `assets/vaisseau/chasseur/forme_chasseur.py`, `cockpit_chasseur.py`, `panneaux_cockpit.py`, `encastrements.py`, `cadre_verriere.py` and `finitions_cockpit.py`.
- **Selection:** the title uses the existing V9. Direct review launches default to the fighter. `-ModeleVaisseau classique` restores the original triangular asset and its geometry profile.
- **Milestone:** `jalon/2026-11-01-chasseur-par-defaut`; approved asset source: `b43d8ee`.
- **Specification:** [ship assembly](spec-vaisseau.md).

**Braided-city extension**

- **2026-12-13 · Interactive hinged and sliding doors (`CITYDOR1`).** Movable slatted timber entrance doors and bronze-framed sliding glass bays on `patio_house` (5 doors), `shell_duplex` (4 doors across all 3 storeys) and `shell_tall` (2 doors) are separate manufactured leaves packed in `library.bin` and driven per placement by optional `doors.bin`; they cast dynamic shadows, toggle walking collision between closed and open states (`E` in Walk mode), and add zero terrain displacement.
- **2026-12-13 · Three additional walkable houses (1:1 human scale).** `patio_house` (`×1.15`, `5.75 m`), `shell_duplex` (`×1.25`, `12.50 m`) and `shell_tall` (`×1.22`, `10.98 m`) extend the V10 hollow-shell, CAD millwork, coupled photovoltaic laminate, explicit floor/wall contact and curated `1:1` furniture route to all four `house` models in the city. Stairs (`<= 0.16 m` risers), `1.00–1.05 m` balustrades, `0.91 m` kitchen island, proud exterior step cascades (`>= 0.155 m`) and overhead pendants (`>= 2.165 m`) match `Walker::Eye = 1.68 m`. Annular four-sector (`patio_house`), crown (`shell_duplex`) and dual-field (`shell_tall`) roof laminates refit on all five LODs; all remain manufactured object geometry with no terrain displacement.
- **2026-12-12 · Walkable house.** The hollow envelope, fitted windows, solar laminates, floors, stair, threshold, pond, planting supports and reused furniture are manufactured geometry. The board and the H3.1 draft determine the envelope. The existing earthwork planner fits it to the exported terrain.
- **2026-12-12 · Fitted roof and openings.** Closing the draft's valley, fairing the shell lips, fitting cedar to reveals and rebuilding the photovoltaic perimeters are manufactured geometry. The laminate solver adjusts only the roof fitting at each LOD. It preserves the terrain, entry datum and garden access.
- **2026-12-12 · Rear openings and porch.** The scribed kitchen surround, upper jamb return and softened inside fold belong to the manufactured H3.1 envelope. The porch fit and isolated three-face fold repairs move shell vertices. The normal fit and lighting charts affect shading. Neither changes terrain or the entrance datum.
- **Contact.** Full-resolution floor and wall triangles belong to each model. Instancing transforms them with the building, independently of visual detail. The stair headroom, gallery cutout and open bay change walkable space. Loose furniture has no collision.
- **Shading.** Glass, water normals, indirect lighting and short-range furniture occlusion add no terrain displacement. Review trees and grass in Cycles are scenery outside the standalone model.
- The 2026-11-08 series integration derives eight runtime assets from exact neutral masters. Bounded structural simplification changes manufactured object geometry only; source-normal transfer and shared PBR materials change shading. Source footprints and fitted entrances drive the existing support/access planner. Planetary relief remains unchanged.
- The 2026-11-08 neutral series adds external manufactured sources only: bounded house deformations, a connected civic shell and a glazed greenhouse frame. It changes no terrain, placement, collision, native bank, texture or cooked LOD. Approach steps derive from each source terrace; front/rear/entry review remains on CPU.
- The original-reference house master is an external manufactured-geometry study. Independent front/rear controls, curved spans, transverse apertures and fitted glazing change only that source. Neutral CPU rendering introduces no terrain, collision, runtime bank, texture or LOD change.
- The 2026-11-08 shell-house pair rebuilds manufactured envelopes, glazing, foundations and thresholds from controlled metric profiles. It changes neither the planet's relief nor terrain sampling.
- One structural domain preserves the wing, entrance and support junctions. Roof laminates clip its actual support triangles; all of this remains manufactured object geometry.
- Roof/support contact checks constrain the manufactured LODs. Bounded outward laminate compensation changes object geometry only; it never displaces planetary terrain.
- Structural variants share the construction method but repeat source, access and LOD checks independently. Shared surface maps and the room-V correction change shading only.
- Connected portal profiles, hollow planters, seating cradles and conformal suspension saddles are manufactured object geometry.
- Their topology gate checks one connected closed surface per tagged part after recovering import seams.
- Shared panel normal/roughness sheets and virtual window interiors change shading only.
- None of these changes modifies the planet's relief.
- The 2026-11-08 multiview/parts/topology study changes only external manufactured-asset candidates. No candidate is promoted and no terrain geometry changes.

- **Manufactured overlay:** 23 planned sectors, structural building variants and three stations use the existing terrain export.
- **Paths:** a planar polygon union determines junctions; aggregate, common paving and low stone borders form non-overlapping partitions.
- **Support:** 2 m terrain samples set footing heights and buried skirts; no terrain flattening is introduced.
- **Transport:** continuous guidebeams, carrying rings, stations and static cabins share a local elevation datum. They are manufactured geometry, not relief.
- **Runtime representation:** 64 m ground chunks change culling only. Walking contact uses the full cooked surface.
- **Exclusion:** a 256 × 256 mask removes natural scatter from occupied ground; it is not a terrain or collision field.

- **Source integrity:** wing floor offsets, volumetric ramps and seam-aware reduction change manufactured architecture only. A closed structural part retains its boundary condition across LODs.
- **Foundations:** rendered support follows the projected source hull and access threshold; the conservative collision rectangle remains separate.
