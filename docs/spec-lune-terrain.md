# Airless terrain

**Status**
- Three airless moons share the landable stack, on erosion base `9780367`.
- The impact stack feeds the common sliding-plane path; background stills cover orbit, descent and walking.
- The earlier separate quadtree is rejected; its settings and preliminary checks are in [history](log/spec-lune-terrain-historique.md).
- Shared rendering and descriptive manifests are mandatory: [body manifest contract](spec-manifestes-corps.md).
- The other planets remain distant visual bodies.

**Body manifests**
- `CelestialManifest.h` describes each moon's identifier, version, radius, seed, gravity, mean reflectance and cooked atlas.
- Moon 1 retains radius 1,800 km, seed 9173 and gravity 1.62 m/s².
- Moon 2 uses radius 700 km, seed 28411 and gravity 0.63 m/s².
- Moon 3 uses radius 260 km, seed 60149 and gravity 0.234 m/s².
- The latter gravities scale with radius at the first moon's mean density; these are fictional bodies.
- Existing neutral, cool and ochre tints remain part of their descriptions.
- This is a typed manifest for the airless stack; the complete serialized celestial schema remains future work.

**Physical field**
- `Airless::Surface` receives the selected manifest's radius and deterministic seed.
- Broad fractured highlands and nine impact bands replace hydrology, continents, water and vegetation.
- Impact scales start at the smaller of 1,000 km and 60% of body radius, then divide by five; no impact is larger than its host body.
- Regolith, exposed rock, pebbles and boulders remain required through the shared material and object systems.
- Impacts excavate bowls, raise compact rims and ejecta aprons, and add central uplifts to large craters.
- Impact age controls floor infill and rim wear; large impacts have broad floors, steeper walls and displaced rim outlines.
- Fresh ejecta and old dark basin floors are material fields of those same impacts, not unrelated colour noise.
- Overlapping impacts share an excavation/deposit envelope within each band; their depths do not accumulate without a bound.
- The shared rendering and contact envelope is -16 to +16 km around the reference sphere.
- Mesh vertices, contact and the distant proxy compile the same `AirlessField.hlsli` field in body coordinates.
- Footprint filtering removes unresolved relief before mesh generation.
- The 2,048 × 1,024 linear albedo/normal atlas is cooked by `tools/prepare_airless.ps1`, including twelve mip levels.
- Regenerate that atlas after changing the field or its seed.
- The cooker builds all three atlases from the same manifests. A 32-byte header identifies layout, field version, radius, seed and dimensions; mismatched runtime data is rejected.
- `assets/celestial/airless-provenance.json` records source and cooked-file hashes.
- Its colour and normals are filtered at the atlas footprint before cooking; it contains no lunar photograph or painted lighting.
- When the detailed grid is coarser than that atlas, two filtered reads restore its unresolved slope residual and reflectance.
- This bridge uses the existing terrain map slot, fades out before landing and adds no vertices or physical-field queries per pixel.
- A shared particulate reflectance approximation lights detailed ground, rocks and the distant disc.
- Unresolved flux integrates that same surface law; the existing incident meter and lack of temporal exposure smoothing are preserved.
- This is a fictional surface, not a reconstruction of the real Moon.

**Regolith at walking height**

- [AirlessMaterial](../MyPlanetEngine/AirlessMaterial.hlsli) keeps the 3.125–50 cm material bands down to the ground. The impact sampler has a 25 cm footprint floor even when the rendering grid gets finer.
- The [fine scree recipe](../MyPlanetEngine/MaterialGenerator.hlsl) supplies mineral specks and two sizes of angular fragments. The shared stochastic projection scales each 2 m donor by 0.70–1.55 in body coordinates. The existing mip chain filters its height, colour and slope together.
- The moon seed drives metre-scale patches of dust. Filtered fragment height controls emergence. Fresh ejecta expose more chips. Loose cover falls away between slope tangents 0.45 and 0.85. The fragment layer fades between 7.8 and 15.6 mm per pixel.
- Use the terrain normal for Smith masking at grazing incidence and the perturbed normal for particulate scattering. These material details affect shading only. The physical atlas, contact field and stone placement retain the same source.
- [Stone placement](../MyPlanetEngine/ObjectPlacement.hlsl) preserves every cell reserved for lunar structures and access. On the natural side, thin the existing candidates by distance to the nearest occupied cell. Gravel returns before boulders. The transition spans one to two cells (4–8 m at the port), with its width varying over body-fixed 4–16 m patches. Surviving stones keep their position and size.
- Boulders at least 25 cm across cast into the first shared 42 m shadow cascade. Snap its texels in the selected body's frame. Soil only receives this map, so four comparison taps need no normal offset. A quarter-texel depth bias keeps contact under low sun.
- Ground and stones export direct sunlight separately. [Local contacts](../MyPlanetEngine/LocalContacts.hlsli) trace short shadows against that light. Planet shine and local flashes stay outside the solar channel.
- [Cascade coverage](../MyPlanetEngine/AirlessRockShadow.hlsli) fades near the map edge and at 30–43 m. The same weight shortens the six screen probes to 2.5–20 cm where the map already covers boulders. Smaller stones need a visible caster.

**Reference review**
- Full disc: [Galileo PIA00113](https://science.nasa.gov/photojournal/moon-color-composite/) supplies basin, ejecta and crater-scale relationships.
- Its violet/red/near-infrared composite is a morphology reference, not a colour calibration.
- Low orbit: [LRO Taurus-Littrow oblique images](https://svs.gsfc.nasa.gov/4302/) supply nested crater sizes, slopes and cast-shadow relationships.
- Ground: the Apollo 17 panorama on that same NASA page supplies regolith, scattered stones, foothills and a sharp airless horizon.
- [Tycho](https://science.nasa.gov/resource/tycho-crater-oblique-view/) supplies a young complex crater's walls and central massif.
- [Lunar-Lambert photometry](https://pubs.usgs.gov/publication/70016679) motivates the inexpensive diffuse/single-scattering approximation; this is not a calibrated Hapke material.
- Compare spatial structure and illumination at several footprints; do not copy a photograph's exposure into the renderer.
- Keep a common site and sunlight during descent, then review another site and low sunlight.
- The dated route is `tools/tests/2026-11-08-lune-references.txt`; captures remain outside Git under `artifacts/lune-references-2026-11-08/`.
- Fourteen poses were inspected across three iterations; the final pass recaptured seven views, including the proxy transition, full disc, walking, basin and polar terrain.

**Bounded work**
- Small resolved bodies draw only within conservative projected rectangles; invisible rectangles submit nothing.
- Subpixel bodies retain the existing stellar flux representation.
- The detailed moon must reuse Exolune's sliding planes, rings, footprint filters, fine grid and screen reconstruction.
- Refinement follows the same per-frame camera motion and continuous scale changes as Exolune.
- The impact stack changes the sampled field; it must not introduce another mesh or transition system.
- Geometry, samples, objects, memory and preparation use shared global budgets.
- The prototype has three fixed atlas slots, each with 11,184,812 bytes of texels and mips; total payload is 33,554,436 bytes.
- This replaces the former procedural atlas plus NASA reference atlas; the net payload increase is 11,184,812 bytes.
- The catalogue cannot exceed these slots without implementing bounded residency; it does not allocate another detailed terrain engine per body.
- Each visible moon's draw binds its own atlas once; pixels do not search the moon catalogue.
- One selected nearby moon owns the existing detailed buffers. Changing bodies invalidates terrain, screen, placement and contact histories before reuse.
- Exolune uses its existing relief/climate maps once its maximum relief is below a quarter pixel.
- That representation bypasses terrain generation, horizon integration, FFT sea, objects and vegetation.
- Atmospheric scattering and clouds remain in the common physical frame.
- These are explicit work bounds, not measured frame-rate guarantees; no performance benchmark was requested.
- The current catalogue still has seven finite celestial bodies; arbitrary planet counts are not implemented.

**Landing and reference frames**
- Positions and body-relative subtraction use doubles; the common renderer uses camera-relative coordinates.
- Horizon and Fixed altitude share the selected body's local vertical. Forward follows the sightline in Horizon and the surface in Fixed altitude.
- Free-camera attitude follows its own axes. The same wheel setting gives the same travel speed above Exolune and its moons.
- Near a moon the free camera and landed ship follow its orbital translation. An orbit camera follows its selected body at any distance.
- The prototype does not rotate the lunar surface or integrate spacecraft orbital dynamics.
- Flight sweeps the travelled segment through the shared relief field, including orbital chords.
- The swept spherical hull is conservative; exhausting the query budget stops motion at the last tested position.
- The airless support is 2.5 times the hull radius in placement, movement and clipping, with a 2 cm contact skin and up to 4 cm recovery clearance.
- Existing contact removes only the inward displacement; outward input and tangential sliding remain available, including submillimetre requests.
- At most five responses per sweep redirect unconsumed motion; body and chase-eye sweeps share 192 height samples across candidate moons.
- Every redirected segment is swept again; the correction does not permit endpoint-only escape through intervening terrain.
- Walking samples the shared terrain at 0.5 m and uses the selected manifest's gravity without a sea-level restriction.
- No lunar wind, rain, ocean or terrestrial environmental sound is queried.
- A city bank on moon 1 (the [lunar spaceport](spec-ville-procedurale.md#lunar-spaceport)) grades the field with its pads: `CityGrade` in `AirlessRelief.hlsli` on the GPU, `Airless::MoonGrades` on the CPU. Mesh, contact, walking and the camera's ground meet the same graded relief; rocks keep off its land mask.
- The incident exposure meter uses the lunar horizon and planet shine without temporal exposure smoothing.

**Current limits**
- Release x64 and CPU relief/contact/reflectance checks pass; interactive flight review remains with the user.
- Native walking views contain 436 and 77 placed stones at two different sites, with Exolune visible from the second site.
- Terrain shadows and object contact are visible in the stills; boarding, takeoff and ship interaction still need flight review.
- The crater hierarchy remains procedural and can repeat recognizable bowl forms; it is not a measured lunar terrain model.
- Some oblique crater walls remain smoother than the LRO reference; assess those views during flight as well as the improved orbital disc.
- Flight contact uses a spherical hull envelope; it does not solve individual landing-gear contacts.
- The distant Exolune material uses filtered relief and climate colours; detailed water glints and land materials require its terrain representation.
- All three moons use the same displaced terrain, surface objects, landing contact and walking controller.
- Eight final background stills validate the three-body integration; both new walking sites show Exolune and anchored stones. Evidence: `artifacts/trois-lunes-2026-11-08/lunes/`.
- Continuous flight and inter-body switching remain for the user's interactive review; the stills are not a motion-performance measurement.

**Review**
- Build: `powershell -NoProfile -ExecutionPolicy Bypass -File tools/lance.ps1 -Build -NoLaunch`.
- Model checks: `powershell -NoProfile -ExecutionPolicy Bypass -File tools/tests/check_airless.ps1`.
- Contact checks include 96 approach/retreat/slide/recovery sequences over synthetic profiles and all three shipped manifests, both poles, and camera/ship hull sizes.
- Body selection, geometry bounds, seed variation, orbital chords and the shared query budget are also checked without a GPU.
- Contact review: `tools/tests/2026-11-08-contact-libre.txt`; start with `-Camera libre`, touch the ground, hold briefly, then retreat and slide without changing views.
- Flight route: `tools/tests/2026-11-08-lune-references.txt`.
- Launch: `powershell -NoProfile -ExecutionPolicy Bypass -File tools/lance.ps1 -Parcours tools/tests/2026-11-08-lune-references.txt -DepartTest 3 -Resolution fenetre`.
- F1–F4 visit approach and orbit; F5–F10 visit descent and two ground sites; F11–F12 return to Exolune.
- The Tests palette also includes a basin under low sunlight and polar highlands.
- The original `tools/tests/2026-11-08-lune.txt` retains night and earlier terrestrial exposure checks.
- `J` disembarks; use the existing flight controls to descend and take off.
- `lune` and `lune1` select the first moon; `lune2` and `lune3` select the other manifests, using latitude/longitude and clearance above their own terrain.
- The three-body review route is `tools/tests/2026-11-08-trois-lunes.txt`; start with `-Camera libre`.
- Existing terrestrial rows retain their sea-level altitude.
- Functional stills: `tools/tests/capture_airless.ps1`; no benchmark comparisons are included.
- Use background native captures for agent visual checks, as requested on 2026-11-08; leave interactive flight review to the user.

## Surface transport

- The [LVR-04 and LVR-06](../MyPlanetEngine/RoverDynamics.h) sample the graded height field under the four or six active wheels. Each contact drives one spring and damper. Sum vertical forces and pitch and roll moments on a single body. This follows the sprung mass approach in [PhysX Vehicles](https://nvidia-omniverse.github.io/PhysX/physx/5.4.2/docs/Vehicles.html).
- Resolve lateral slip and longitudinal force at the steered hubs. An unloaded tyre supplies no traction. Free wheels retain spin in flight.
- Use assisted longitudinal grip for a quick launch and short braking distances. Share an elliptical traction budget with lateral slip. Build extra drive above quarter pedal and taper it towards full steering lock and rated speed. Keep reverse geared for parking. Limit pitch transfer and compensate for unequal drive torque as the rack centres.
- Reduce lock with speed through a smooth heading-rate limit. Steer front and rear hubs towards the same turn centre. A load-weighted yaw moment and course correction assist fast turns. Rotate the velocity vector without supplying power. Leave residual slip to the tyres and bound roll transfer. Both assists vanish in flight.
- Use oriented footprints for buildings and parked rovers. Use circles for large boulders. Reject the crossing and apply a normal impulse with a yaw moment. For glancing contacts, retry motion once with the outgoing velocity. Recheck support and all blockers before advancing the hubs. Hold the supported upright range. Roof contacts, damage and deformation are outside this model.
- The wheel samples the ground at one point. [Project Chrono](https://api.chrono.projectchrono.org/wheeled_tire.html) describes wider contact envelopes for obstacles. The prints here remain optical. Compaction, soil displacement and sinkage require a separate wheel and soil model such as the [NASA LTV study](https://ntrs.nasa.gov/citations/20220010732).
- [Checks](../tools/tests/check_rover_dynamics.cpp) cover uphill support, load transfer, one-sided obstacles, frontal and glancing impacts, reverse, flight, landing and rough travel on all three moons. [Drive in the engine](lancement.md#launch-the-app).
