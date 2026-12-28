# Log of documentation

**This is no longer relevant, for the record.** Nothing here describes the present state: for it, see `../README.md`.

## What goes there

- **A closed, replaced or disabled,** entire spec, moved by `git mv`; its references, in code and docs, point to `docs/log/`.
- **Expired sections of a live spec:** tests, intermediate measurements, options rejected. They go into `<spec>-historique.md`, and the spec keeps a link.
- **A experiment set aside out of `main`:** its doc, taken in its tag, when it does not exist anywhere else.

## What it contains

- [La relève history](spec-gameplay-historique.md) records the superseded passenger exchange.

- [Transport mission history](spec-mission-transport-historique.md) records the previous arrival tolerance and launch status.

- [Flight computer history](spec-ordinateur-bord-historique.md) records the startup survey and previous approach and pickup rules.

- [Proximity geometry experiments](recherche-geometrie-proximite-historique.md) records the intersections, contact intervals and coastal mesh refinement of the folded bed.

- [Inland water history](spec-eaux-interieures-historique.md) records the river and lake tests of screen-edge extrapolation, shallow foam and stationary shoreline flicker.

- [Flight and immersion history](spec-vol-immersion-historique.md) records the earlier drive responses, long-lived entry heat and cockpit rendering trials reviewed by the pilot.

- [Ship sound history](recherche-son-historique.md) preserves the first procedural engine, throttle mapping, wind experiments and middleware comparison.

- [Canopy water history](recherche-eau-verriere-historique.md) preserves the original triangular glass experiment and its first wetting and drying settings.

- [Volcanism history](spec-volcanisme-historique.md) preserves the former round scoria cones and their distant cover mask.

- **`spec-rendu-orbite-historique.md`:** removed signed-depth blend and expanded proxy occluder that clipped clouds during approach.

- **`spec-lune-terrain-historique.md`:** superseded single landable moon, removed contact latch, rejected lunar quadtree and appearance iterations.

- **`recherche-halo-historique.md`:** superseded opt-in halo, optical research and intermediate measurements.
- **`spec-ciel-celeste-historique.md`:** initial procedural moons, sky-only body composition and superseded display settings.
- **`recherche-tons-exposition-historique.md`:** superseded sunset clamp and sea-level orbital metering; rejected asymmetric temporal exposure experiment.

- **`recherche-ciel-nocturne.md`:** superseded 2026-10-25 branch plan; current system in `../spec-ciel-celeste.md`.

- **High-altitude performance, 2026-11-04–05:** `spec-erosion-historique.md` preserves the original diagnosis, former precision claims and rejected serial, striped, low-threshold, cooperative-mesh and mask-first schedules, plus superseded comparison tables. Current indexed evaluation is in `../spec-erosion.md`; measurements and limitations are in `../diagnostic-orbite.md`.

- **Confluence banks, 2026-11-04:** `spec-erosion-historique.md` preserves the symmetric width addition and its misleading mandatory-widening check. Current receiving-section matching is in `../spec-erosion.md`.

- **Dry valley onset, 2026-11-04:** `spec-erosion-historique.md` preserves the former 200–300 m³/s activation, its density figures and the limits of the initial distant-head diagnosis. Current physical onset and estuary scale references are in `../spec-erosion.md`.

- **Mouth/bank follow-up, 2026-11-04:** `spec-erosion-historique.md` records the superseded contact review and the rejected false-pool/dry-stripe candidate; current universal composition rules are in `../spec-erosion.md`.
- **Approach and bank refinements, 2026-11-03:** `spec-erosion-historique.md` preserves the upstream baseline and the rejected cancellation-prone vector filter. Current geometry and checks remain in `../spec-erosion.md`.

- **Erosion continuation, 2026-11-03–04:** `spec-erosion-historique.md` preserves earlier corridor measurements, superseded sizing, rejected coastal channels and the discontinuous absolute-bed union. Current rules and review are in `spec-erosion.md`.
- **River distance filtering, 2026-11-03:** the same log preserves the widened-bank construction, approach/coast reproductions, preceding sizing-review results and the verified baseline before valley-morphology changes.
- **Valley morphology, 2026-11-03:** the erosion log preserves the limited-height candidates, unchanged corridor outlines and displaced-bank confinement failure; current formulas and checks remain in `../spec-erosion.md`.
- **Upstream slot canyons, 2026-11-03:** the same log records the width-only recovery failure, its preceding verification and the discarded height-dependent recovery interval.
- **`spec-normales-spline-historique.md`:** retired cardinal prefilter and the replaced fine-grid height/normal interpolation; current reconstruction in `../spec-normales-spline.md`.
- **`spec-roche-organique-historique.md`:** texture-driven soil and scree on ledges; current cover rule in `../spec-roche-organique.md`.
- **`spec-marche-ambiances-historique.md`:** replaced prototype contact recordings and material selector; current rules in `../spec-marche-ambiances.md`.
- **`spec-vaisseau-historique.md`:** removed contact look rollback, orbital steering and pitch clamp, replaced near plane and nadir-only contact; current controls and contact in `../spec-vaisseau.md`.
- **`spec-erosion-historique.md`:** old coastal profiles, comparison of the 9 km filter and expected slope; superseded symmetric band and reach without a sea probe; singular crests, provisional climate, gullies without a slope reserve and their old measurements; C and D measurements before scale separation and spherical valley projection; removed duplicate coastal estimator from E; flattened glacial profiles and measurements from `14c99ec`; the rock-only slope budget, valley dilation, symmetric coastal talus and mesh-scale metric, signed-detail composition, rejected incision cap and archive-worktree closure, superseded on 2026-11-01; current rules in `../spec-erosion.md` and `../spec-eaux-interieures.md`.
- **`ville-procedurale-historique.md`:** superseded city banks, geometry/lighting/detail iterations and rejected neural candidates; current scope in `../spec-ville-procedurale.md`.
- **`generation-architecture-historique.md`:** pinned Pixal multiview, PartCrafter and LATO.2 trials, rejected house controls, neutral master and series iterations; current decision in `../recherche-generation-architecture.md`.
- **`spec-pipeline-creation3d-historique.md`:** superseded authoring, torn roots, branch reduction, close-detail iterations and rejected tropical reconstructions; current contracts in `../spec-pipeline-creation3d.md` and `../spec-rendu-vegetation.md`.
- **`spec-diversite-vegetale-historique.md`:** superseded scanned-fir catalogue, density choices and replaced cold-site witnesses; current scope in `../spec-diversite-vegetale.md`.
- **`recherche-generation-vegetale-historique.md`:** rejected native FoliMesh POC and acquisition recommendations; local 3D trials, rejected foliage assemblies and superseded plans; current research in `../recherche-comfyui-vegetation.md` and pipeline in `../spec-pipeline-creation3d.md`.

- **`spec-marche-ambiances-historique.md`:** superseded prototype footstep recordings and material selection; current controller and audio in `../spec-marche-ambiances.md`.
- **`spec-vaisseau-historique.md`:** superseded ship assemblies, junctions, panel layouts and their inspection measurements.
- **`recherche-vaisseau-navigateur-historique.md`:** first neural shell, rejected smoothing and mixed audio cuts, exterior-only runtime, primitive cabin, static instrument reviews and rejected motor/jet sound revisions.

**The origins of**

| File | Why here |
|---|---|
|  `general_spec.md`  | The original spec, at mesh radial; replaced by `../concept.md`. |
|  `concept-historique.md`  | The state of the sources before complexplanet's port, and the next step from then; the port is made from the milestone 01. |
|  `spec-rendu.md`  | The original rendering plan, steps A to E; made or replaced by the following specs. |
|  `spec-champ-de-vision.md`  | Field of view and performance, facts: milestones 02 and 03. Its ten reference views still serve as a measure. |
|  `spec-stabilite.md`  | The investigation of the jitter; its rules are in `../principes.md`. |
|  `spec-sommets-fixes.md`  | The experiment of fixed summits, close. |
|  `pistes-glissement.md`  | experiments against the jitter of the mesh sliding, after fixed tops. |

**The terrain and its materials**

| File | Why here |
|---|---|
|  `etat-de-l-art-details.md`  | Search for 2026-10-21 on surface details; its paths have been followed or discarded. |
|  `spec-herbe.md`  | The grass strands in geometry, proposed the 2026-10-21, never made; the tufts of strands generated instead, among the nearby objects. |
|  `spec-hybride-scans.md`  | Photo scans, tag `piste/essai-hybride-scans` ; its conclusions are integrated. |
|  `spec-textures-generees-historique.md`  | The experiments drawn from the comparison and what they became; the towers of the rock generated and its structure of 64 m, removed the 2026-10-24. |
|  `spec-texturage-universel-historique.md`  | Retired palette ramps and terrain-cover sampling trials. |
| [Proximity object experiments](spec-objets-proximite-historique.md) | October 2026 plans, reference photos, placement counts, ground contact and timings. |
|  `spec-relief-reel.md`  | The relief of materials carried by the mesh: disabled the 2026-10-23, removed from the code the 2026-10-30, tag `piste/parois-gradins` ; geometry track (`../geometrie.md`). |
|  `spec-parois.md`  | The walls in grades: disabled the 2026-10-23, removed from the code the 2026-10-30, tag `piste/parois-gradins`. |
|  `spec-normales-spline-historique.md`  | The cardinal spline prefilter and `SPLINE_SHARPENING`, removed the 2026-10-30, tag `jalon/09-normales-spline`; the fine-grid reconstruction's captures, 2026-11-01. |
|  `spec-rendu-lointain-historique.md`  | Two fixes of the relief pass of materials, removed the 2026-10-30; the screen relief's rejected options, 2026-11-02. |
|  `spec-parois-minerales-historique.md`  | Render path options, broken strips and their patches, removed the 2026-10-24; erosion filter, tag `piste/erosion-filtre`. |
|  `spec-relief-tectonique-historique.md`  | The replaced versions of the board and cords of the 2026-10-31, their measurements and their defects. |
|  `spec-parallaxe.md`  | The parallax of the rock relief: removed the 2026-10-24, the relief that she read no longer displays. |
|  `roche-regionale.md`  | The regional rock per pixel, set aside the 2026-10-24 before "single rock", tag `piste/roche-regionale` ; its measures. |

**Light, sea and rivers**

| File | Why here |
|---|---|
|  `recherche-rayons-historique.md`  | The height of shadow on a polar grid, step 1 of rays: replaced the 2026-10-24 by the step of cast shadows. |
|  `recherche-mer-historique.md`  | First pixel sea core, replaced on the experiment FFT; kept as a reference. |
|  `spec-mer-fft-spike-historique.md`  | Measurements of the prototype FFT of the 2026-10-26 and its integration with main; quality, stability, reflection and cost. |
|  `recherche-cotes-historique.md`  | The plan of the stage 1 of the beaches, before doing it on the branch `plages`. |
|  `recherche-rivieres-historique.md`  | The spikes rivers of 26 and 27 October, tag `piste/rivieres-spikes`, outside `main` : final state, replaced tests, log, rules and branch overlays. |

**The clouds**

| File | Why here |
|---|---|
|  `recherche-nuages-historique.md`  | The layer 2D and the old volume in cascades of the 24 and 25 October, tag `piste/nuages`, and its stability; replaced by the clouds of the game. |
|  `poc-nuage-stable.md`  | POC of a stable cloud and animated by a shared weather; closed. |
|  `poc-nuage-stable-historique.md`  | Fixed reference validated on 26 October 2026, before the shared weather movement. |
|  `poc-nuage-voxel.md`  | POC of a local voxelized volume; closed. |
|  `spike-nuages-voxel-planete.md`  | V3 plan interrupted before compilation; new spike to be based on published references. |
|  `spike-nuages-voxel-planete-historique.md`  | First regular placement too repetitive, performance feedback and intermediate tests of the spike voxel. |
|  `spike-nuages-reference.md`  | Frostbite-guided local reference: noise functions, profiles, extinction, origin; recipe taken from the game clouds. |
|  `spike-nuages-reference-historique.md`  | Spikes Wicked V1 to V5, weather distribution test A and intermediate measurements; Forms A and B insufficient in flight, Currents C retained, current notice for local reference Frostbite. |
|  `spike-nuages-cirrus.md`  | Cumulus, layer and cirrus in a common local scene; families taken up by the clouds of the game. |
|  `spike-nuages-cirrus-historique.md`  | First isolated attempt of cirrus; fibers too wide and envelope that cuts the waves, replaced by a common scene of the three families. |
|  `spike-nuages-region.md`  | Regional formations on an extended weather map; replaced by weather on the entire sphere. |
|  `spike-nuages-orbite.md`  | Rarer cirrus and first orbital quadrature; quadrature taken over by the clouds of the game. |
|  `spike-nuages-lumiere.md`  | Diffuse compensation without added radius, spread in flight; previous lighting restored before fusion of main. |
|  `spec-nuages-historique.md`  | The old man `spike-nuages-planete.md`, becomes `../spec-nuages.md` the 2026-10-30: its launch and its variants, the frozen witness, the isolation and the measures of the spike and the integration; tags `piste/nuages-planete-spike`, `jalon/26-nuages-main`. |

**Vegetation and optimization**

| File | Why here |
|---|---|
|  `recherche-vegetation-historique.md`  | Plants generated v1 to v3, their shapes, cost and appearance; removed from code the 2026-10-30, tags `piste/vegetation`, `-v2` and `-v3`. |
|  `prototype-vegetation-volumique.md`  | The prototype compared of detailed models, volumes and impostors multiviews, closed, its code removed the 2026-10-30; its measurements remain the reference of comparison. |
|  `prototype-vegetation-volumique-historique.md`  | First volumes removed, lack of coverage and choice of transmission filtering; intermediate measurements of the prototype. |
|  `vegetation-planetaire-historique.md`  | First flights, queue saturation, bouquet iterations, replaced impostor-light measurements, milestone 24 comparisons and removed modes. |
|  `arbustes-climatiques-historique.md`  | First collection too related, selection of families replaced and development of sub-range GPU; the flight of judgment of then. |
|  `vegetation-hiz-historique.md`  | The witnesses of the HiZ, historical depth and interlaced modes, removed the 2026-10-30; the interlaced comparison and its flight. |
|  `optimisation-vegetation-historique.md`  | Compacting and displacement tests of the impostors calculations; limits of measurements on GPU shared; the flight of comparison, removed the 2026-10-30. |
| [Optimization history](optimisation-historique.md) | Initial shader cost analysis and the [December W2, W3 and W4 flight comparison](optimisation-historique.md#december-flight-rendering-comparison). |
