# History of optimization

**What was used for rounds, and no longer describes the present state** (`../optimisation.md`).

## V9 rendering controls

**2026-12-20 · Release x64 · RTX 4070 Ti · 1920 × 1080**

- Use the [paired V9 route](../optimisation.md#v9-route) with the same four rows in both builds. A and B are fresh starts of the final binary. The baseline includes the preceding spaceport changes.
- Keep the order of the 14 hull jobs. Append three city fleet controls after them. Each sample covers 120 intervals after 12 settle frames and 120 warm-up frames. GPU counters include city, vegetation, atmosphere and vehicle work. The interactive HUD also includes presentation and audio.
- F4 covered 210.9 m and F5 covered 268.6 m including warm-up. The F2 camera did not move. Compare only matching camera, speed, displacement and weather records.

| Scene | Before FPS | A FPS | B FPS | A p95 ms | B p95 ms | A over / 120 | B over / 120 | Direct ship ms A / B |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| F4 cockpit | 31.2 | 47.8 | 46.8 | 22.60 | 23.79 | 120 | 120 | 1.03 / 1.06 |
| F4 chase | 33.3 | 44.2 | 47.8 | 25.84 | 23.56 | 118 | 120 | 0.74 / 0.70 |
| F5 cockpit | 38.2 | 51.5 | 55.8 | 22.25 | 19.64 | 118 | 110 | 1.08 / 1.00 |
| F5 chase | 46.1 | 53.8 | 60.8 | 21.13 | 18.90 | 117 | 39 | 0.73 / 0.68 |
| F8 cockpit | 54.0 | 52.3 | 54.0 | 21.35 | 19.80 | 120 | 120 | 0.75 / 0.74 |
| F8 chase | 49.4 | 50.8 | 52.6 | 22.02 | 20.74 | 118 | 116 | 0.51 / 0.50 |
| F2 walking | 58.5 | 62.2 | 61.4 | 17.49 | 19.68 | 29 | 40 | 0.54 / 0.53 |

**Attribution**

- The direct column sums hull, glass and ship shadow timestamps. The net GPU cost includes revealed scenery. On F4 in the cockpit this difference was −0.03 and +0.92 ms. On F5 it was +0.89 and −0.07 ms. F8 exposed more water and terrain without the cockpit. Small differences include run noise.
- In the last frame the parked fleet added 930,925 opaque triangles on F2 and 45,550 on F4 before GPU occlusion. F5 had identical city submissions with the fleet excluded. Preserve the walking control separately from a chase camera.
- On F4 the mesh recovery reduced terrain compute from 2.64 to about 1.1 ms. The visible bank priority and smaller relief allocation coincided with opaque city time dropping from 8.55 to 0.73–0.76 ms. The driver determines actual residency. Warming the first bank still affected F2.
- F5 spent 5.72–6.19 ms drawing foliage in the cockpit. F8 still spent roughly 4 ms shading terrain rings and over 1 ms on water reflections. The cockpit did not improve on F8. No flight met the budget throughout.

**Reversed order**

- Start with the player's hull hidden on F2. Run ten F2 jobs in order H, V, P, V, H, P, V, P, H, V. H hides the player's hull, V shows all vehicles and P hides the parked fleet. Then run chase hidden, chase visible, cockpit hidden and cockpit visible on F4, F5 and F8.
- The first F2 job ran at 60.8 FPS with the player hull hidden. The original order started at 62.2 and 61.4 with that hull visible. The first job consistently paid about 4 ms for opaque city drawing. Subsequent full draws took 0.56–0.60 ms.
- After that first F2 job, the mean of the per-job rates was 75.1 FPS for V, 75.7 for H and 75.9 for P. The large difference on the first job follows startup order.
- The net chase cost of drawing the active ship in the reversed run was 1.31 ms on F4, 0.45 ms on F5 and 0.39 ms on F8. Cockpit differences were −0.06, −0.06 and +0.35 ms respectively. The third start reached 48.5, 55.0 and 50.1 FPS in the cockpit. F5 chase averaged 60.7 with 33 intervals over budget.

**Image checks for both starts**

- Compare the seven ordinary final frames with the first build. At most 0.55% of pixels differ by more than eight levels on any channel. The largest flight fraction is 0.506% on F4 in chase. Inspect matching captures separately from the hidden hull controls. This check covers the last frame only.
- Run the stock ground survey at 1280 × 720, with 30 sites, five heights and nine captures per height. None of the 55 matched p95 metrics exceeded +10% against 9825e14 or the preceding local V9 build. The largest increases were 0.0037% and 0.0048% respectively.
- The October reference still fails 19 of 53 matched checks on both 9825e14 and the current build. Rock at 3000 m and scree at 12 m lack matched samples. This survey does not render the city.

**Discarded experiments**

- A per-triangle GPU filter cost more than it saved. Splitting mixed fade batches, eight-quad terrain runs and four-probe reflection lookahead produced no consistent benefit. Restore the original classifier and reflection shader together with their compiled outputs. A stale ring shader disagreed with the CPU indirect stride and left holes in the image. Exclude that entire run.

**Source fingerprints**

- Baseline `perf.json` SHA-256 `5aa138e8f902898a48fa48ee48776010d6ed340919c567e8dc32b6cb612eeec7`
- A `perf.json` SHA-256 `2ecbc286e4196f3838d3040b0db70bdd806728022a7318dfbe61c0311f9c28eb`
- B `perf.json` SHA-256 `6e1c84aad845904442a2331245b07b7809b9b6dab4b3194d2d1466ecd2d25cbf`

## V9 at the spaceport

**2026-12-20 · Release x64 · RTX 4070 Ti · 1920 × 1080**

- Use the [same test rows](../../tools/tests/2026-12-20-performances.txt) as the player. See the [procedure](../optimisation.md#v9-route).
- One headless engine with VSync off. Take 120 presentation intervals after 12 settle frames and 120 warm-up frames. Derive FPS from mean interval and p95 from the 114th sorted interval. Count every interval above 1000/60 ms.
- Early automation held the ship still even with a nonzero airspeed. The first pair compares those fixed views. The second pair includes physics at a fixed 60 Hz simulation step. Its first run already includes the initial rendering changes. Keep the two baselines separate.
- Displacement includes warm-up. F2 and F3 use the walking camera with the player standing still. The interactive test includes audio, controls and HUD.

| Scene | Fixed initial FPS | Fixed final FPS | Simulated first FPS | Simulated final FPS | Final p95 ms | Over budget / 120 | Hull m |
|---|---:|---:|---:|---:|---:|---:|---:|
| F1 Spaceport, V9 at berth 43 | 29.3 | 71.5 | 41.4 | 67.4 | 15.14 | 6 | 0.0 |
| F2 Quay, on foot | 45.1 | 61.1 | 61.2 | 62.2 | 17.03 | 16 | 0.0 |
| F3 Square, on foot | 35.8 | 68.3 | 56.2 | 68.4 | 16.28 | 3 | 0.0 |
| F4 Approach to port | 38.3 | 42.3 | 30.4 | 35.5 | 29.37 | 120 | 210.9 |
| F5 City overflight | 44.3 | 57.8 | 40.5 | 44.3 | 24.24 | 120 | 268.6 |
| F6 Tropical forest | 74.1 | 84.7 | 59.2 | 66.3 | 16.87 | 11 | 83.2 |
| F7 Coastal hills | 84.0 | 78.0 | 59.5 | 65.3 | 17.77 | 17 | 263.5 |
| F8 Low beach pass | 65.1 | 68.1 | 46.4 | 54.4 | 19.73 | 119 | 184.8 |
| F9 Open water | 121.4 | 116.8 | 93.6 | 103.0 | 10.38 | 4 | 155.1 |

**Attribution**

- On the fixed berth view, opaque city time fell from 9.33 to 2.23 ms. City shadow work fell from 3.85 to 0.00 ms. Skinning and character shadows fell from 2.46 to 0.20 ms.
- On approach the early contact signal reduced mean GPU idle time from 3.23 to 0.36 ms. The GPU still spent 27.84 ms per frame including 6.64 ms on the opaque city and 4.30 ms drawing foliage.
- F8 has no city draw. Shading the terrain consumed 5.13 ms. Drawing foliage consumed 3.54 ms. The coast also pays for water reflections and clouds.
- Rejected a second solid shell depth pass. It raised opaque city time from 6.76 to 9.02 ms on approach. A separate common-material shader moved both urban flight means by less than 1 FPS. Neither experiment ships. The previous run of the retained build recorded 73.2 FPS at the berth with no missed intervals. The final rerun had six 34–41 ms spikes split across GPU passes. Retain them in the reported statistics.
- Six of nine scenes averaged at least 60 FPS. Every scene missed at least one frame on the last run. At the berth, the in-game counter showed 72 FPS after settling. Shift+I hid and restored it in full screen.

**Image checks**

- Compare final native captures with their matching controls. At most 0.531% of fixed-view pixels and 1.832% of simulated-view pixels changed by more than eight levels on any channel. This metric cannot establish perceptual equivalence or temporal stability.
- Keep the stock ground reference. The separate November protocol covers 30 sites at five heights with nine captures each at 1280 × 720. It uses no cockpit or city geometry.
- With the same assets and sites, none of 55 comparable p95 checks exceeded +10% against a separate build of main at 9825e14. The largest increase was 0.04%. Against the 2026-10-24 reference both builds fail the same 19 of 53 checks. Rock at 3000 m and scree at 12 m lack matched samples. This test precedes the final recentering and route title changes. Neither runs in the free-camera survey.

## Round 1: the initial analysis

**Cloud passing weighs the most everywhere,** from 10 to 51 ms. One ray per pixel at full resolution, in each frame; with each step in a cloud, four samples towards the sun.

**What each part costs,** measured by shader variants:
- **The distant quadrature,** four rays more per pixel in the distance (`spike-nuages-orbite.md`): 39 ms on 51 in orbit, 11 on the globe, 6 at sea, 4 at cumulus. In sea and cumulus, the camera under 14 km turns it off: these 6 and 4 ms came from the weight of its code on the registers of all pixels.
- **The shadow of clouds on the ground,** a walk to the sun per illuminated pixel: 3 to 4 ms near the ground, 1 to 6 elsewhere.
- **The main march, without these two parts:** still 23 to 35 ms at sea, at cumulus and on the globe. By raking the horizon, a radius crosses hundreds of kilometers of layer at steps of 240 m at most.

## Round 2: the initial analysis

**The terrain drawing weighed 11 to 17 ms near the ground, and 12 ms overhead.** The vertex shader and the frame take only 0,2 to 0,3 ms: everything is in the pixel shader.

**What each part costs,** shader variants before depth first, ms in forest / mountain / flyover:
- **The whole soil, materials and vegetation:** 12,4 / 16,6 / 11,4. The rest, normal, light, sea: 0,5 to 0,7.
- **Vegetation:** 4,9 / 7,0 / 5,5.
- **The textures:** 5,1 / 9,4 / 4,1.
- **The local and retail noise functions:** 2,9 / 3,0 / 2,8.
- **The strata:** 0,8 / 0,4 / 1,0; squares of slopes 0,2 / 1,8 / 0,4; normals of splines and fine slope, up to 0,5 each.

**After depth first,** ms in forest / mountain / flyover / orbit:
- **The presence of wood:** 1,5 / 1,8 / 2,6 / 0,6; the slab of the canopy: 0,8 / 1,0 / 1,1 / 0,2; `PlantsDrawn`: 0,8 / 0,8 / 0,6 / 0,5.
- **Rock:** 1,0 / 2,8 / 1,5 / 0,7; grass: 1,2 / 0,9 / 0,7 / 0,3.

**Quad overhead,** measured after depth first (`IsHelperLane`, model 6.6): 2,0 lanes per pixel shown in flyby, 1,9 in forest, 1,6 in mountain and cumulus, 1,2 in orbit.

## December flight rendering comparison

**Archived on 2026-12-20 from the original 2026-12-11 recordings.**

- The December work reached main through `45f618f` and `348ad69`.
- The W2 baseline already contains earlier optimizations. W3 is the last full 11-view comparison recovered from this campaign. Further fixes and the W4 compaction series followed.
- The [performance driver](../../tools/banc_perf.py) ran the free camera at 1920 × 1080 on an RTX 4070 Ti. VSync was off. The title records Eco clouds and paused weather.
- Frames per second are 1,000 divided by mean `cadence` in ms. The two right columns use the 120 individual W3 moving frames in each view. The 95th percentile uses nearest rank.
- The sea view at −20.47°, −75.45° faced open water at 3 m with no trees drawn. No row measured a low V9 cockpit over a tropical beach.

| Scene | Height (m) | Still W2 | Still W3 | Moving W2 | Moving W3 | W3 frames over 16.67 ms | W3 p95 ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| foret_sol | 2 | 94.0 | 104.5 | 46.6 | 61.2 | 28 | 20.23 |
| lisiere | 3 | 89.2 | 98.0 | 49.5 | 65.9 | 7 | 16.88 |
| montagne | 30 | 143.8 | 149.3 | 113.2 | 122.1 | 5 | 14.49 |
| mer | 3 | 129.1 | 132.4 | 93.3 | 108.3 | 1 | 10.78 |
| survol | 1300 | 123.6 | 141.7 | 69.4 | 86.4 | 1 | 13.03 |
| cumulus_sol | 150 | 88.6 | 97.0 | 59.7 | 75.9 | 1 | 14.28 |
| cumulus | 10000 | 99.2 | 102.0 | 60.1 | 64.9 | 8 | 16.70 |
| haut160 | 160000 | 212.9 | 211.3 | 86.0 | 91.1 | 1 | 12.03 |
| orbite | 300000 | 187.6 | 192.3 | 87.0 | 87.8 | 1 | 12.30 |
| haut440 | 440000 | 236.9 | 240.7 | 106.4 | 111.9 | 1 | 9.40 |
| globe | 1e+07 | 258.4 | 259.5 | 110.6 | 116.9 | 1 | 9.70 |

**Later checks**

On the main revision `9825e14`, a visible ship moving over 0.02 m per frame below 2 km forced a full terrain lighting refresh. A free camera could keep the reuse path while a low flying cockpit could not. The 2026-12-20 local guard replaces this condition.

Keep the 4-view compact-buffer rerun and the separate fast-flight diagnostic distinct. Their coverage and motion differ.

| Scene | W4 still | W4 moving | Fast-flight diagnostic |
|---|---:|---:|---:|
| foret_sol | 104.9 | 70.8 | 43.3 |
| lisiere | 97.8 | 67.0 | 42.0 |
| montagne | — | — | 101.5 |
| survol | 142.5 | 86.4 | — |
| cumulus_sol | 97.7 | 72.9 | 53.2 |

**Source identification**

The local performance archive is `c83e0d97-0fa2-4f0b-b012-394b8e72d915/scratch`. The table retains each original `perf.json` SHA-256. Per-frame files are `w3_final_vol/<scene>.bmp.frames.csv`.

- `w2_base_fixe` · `15e7cf2df60b68d1fc31ead852fd78c5a99e0f13f9a82324955830a8b398cf98`
- `w3_final_fixe` · `4bb0de4fa65c7f08e249352df3846d3248aac8ffee0d257e822e4c6c2cc92d77`
- `w2_base_vol` · `75626f9e06623b994918f372a7f9e7d4396bb9358375372718171e3042ff6450`
- `w3_final_vol` · `63c2c5a297e4ce693c67e26cfb7c70a90998769be4ec916bf1c1f71dfd1ed8a7`
- `w4_compact_fixe` · `bfeab7d1b9cdf6f15904a0919950d324e0a78a76473b742f1d242d0b60e195b1`
- `w4_compact_vol` · `dcc910f529bb8ded7ab9fa9972034b99a8dcf9197db1fd027d53970443193701`
- `diag_fast_flight` · `5ab2d6b70ab898673bc51289b21088dd8a8bf11ba2cbebbc568d57a79ad5ad49`

See [active rendering paths](../optimisation.md).
