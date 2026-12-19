# City AAA Migration Tracker

Authoritative ledger of Exolune's procedural city AAA migration (`seed 11072026`, **54 city models**, **5 ground PBR materials**, **2,841 placed instances**).

## Effort Scale and Live Progress

- **Effort unit (`1.0 U`):** one furnished AAA individual house in cruise pipeline (Blender shell reconstruction from Tripo H3.1 draft, 2K Poly Haven PBR scans, 1:1 human scale, furnished interior, interactive doors, 5 LODs, MSVC walk check and native DX12 inspection).
- **Calibration baseline (`100%` reference):** `4.0 U` delivered in Lot 0 (the 4 residential houses, plus the amortized `CITYDOR1` interactive door engine, 44-prop bank and validation harness).
- **Total Exolune city scope:** **`44.0 U`** (**`44.0 U` completed**, **`0.0 U` remaining** — **100.0% EXOLUNE CITY COMPLETE**).
- **Current completion:**
  - **Effort:** **`44.0 / 44.0 U` (100.0%)** — `1,100%` of Lot 0 baseline; **`0.0 U` remaining** on Exolune.
  - **Models:** **`54 / 54` (100.0%)** — **0 city models remaining**.
  - **Ground PBR materials:** **`5 / 5` (100.0%)** + planetary path-to-house masonry junction fix (**0 remaining**).
  - **Urban furniture:** **`18 / 18` (100.0%)** — **0 remaining**.
  - **Transit & spaceport:** **`13 / 13` (100.0%)** (`8` E1 infra/vehicles + `5` E2 major buildings) — **0 remaining**.
  - **Markets, greenhouses, civic & utilities (Lots D1–D3):** **`6 / 6` (100.0%)** (`1` market + `2` greenhouses + `2` civic halls + `1` water tower) — **0 remaining**.
  - **Architectural buildings:** **`28 / 28` types (100.0%)**, **`422 / 422` building instances (100.0%)** — **0 remaining**.
  - **Placed city instances (`seed 11072026`):** **`2,841 / 2,841` (100.0%)** — **0 instances remaining**.
  - **Interactive doors (`CITYDOR1`):** **98 unique door definitions** across 26 buildings (`patio_house`, `shell_duplex`, `shell_tall`, `shell_courtyard`, `shell_crescent`, `ribbon_low`, `ribbon_compact`, `ribbon_lantern`, `cable_station`, `garden_station`, `interlaced_station`, `asymmetric_hangar`, `space_terminal`, `community_market`, `greenhouse_long`, `nested_greenhouse`, `civic_petals`, `civic_workshop`, `ribbon_helix`, `ribbon_apartments`, `ribbon_fan`, `ribbon_twin_loft`, `ribbon_cascade`, `ribbon_tall`, `ribbon_garden_steps`, `ribbon_crown`).

| Wave / Lot | Scope | Cost (`U`) | % of baseline (`4 U`) | % of total (`44 U`) | Status | Models / Materials | Instances |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Lot 0** | Individual houses (`house`) | `4.0 U` | 100% | 9.1% | **DONE** (`main` `6761472`) | 4 / 4 models | 137 |
| **Lot A** | Ground, paths, plazas, stairs, curbs & crops + junction fix | `1.0 U` | 25% | 2.3% | **DONE** (Wave 1 + Wave 2 fix) | 5 / 5 PBR scans | 499,171 tris (`160,964 m²`) |
| **Lot B1** | Urban furniture — Top 6 (exterior + Exolune flora) | `1.2 U` | 30% | 2.7% | **DONE** (Wave 1) | 6 / 6 models | 685 |
| **Lot E1** | Transit & spaceport — 8 infra & vehicles | `3.5 U` | 88% | 8.0% | **DONE** (Wave 1) | 8 / 8 models | 1,504 |
| **Lot B2** | Urban furniture — 12 remaining (exterior + flora) | `2.3 U` | 58% | 5.2% | **DONE** (`main` `c643e20`) | 12 / 12 models | 223 |
| **Lot C1** | Courtyard habitats (`courtyard_habitat`, 2F, walkable) | `2.5 U` | 63% | 5.7% | **DONE** (`main` `c643e20`) | 2 / 2 models | 69 |
| **Lot C2a** | Ribbon habitats — Top 3 (3F/6F/8F, modular walkable) | `4.5 U` | 113% | 10.2% | **DONE** (`main` `c643e20`) | 3 / 3 models | 100 |
| **Lot E2** | Transit & spaceport — 5 major buildings | `8.0 U` | 200% | 18.2% | **DONE** (`main` `f2aa76f`) | 5 / 5 models | 11 |
| **Lot D1** | Community market + stalls & cold-pantry door | `1.5 U` | 38% | 3.4% | **DONE** (`main` `a13fd91`) | 1 / 1 model | 20 |
| **Lot D2** | Greenhouses (2) + hydroponic crop beds & pump rooms | `2.5 U` | 63% | 5.7% | **DONE** (`main` `a13fd91`) | 2 / 2 models | 10 |
| **Lot D3** | Civic buildings (2) & cantilevered water tower (1) | `3.5 U` | 88% | 8.0% | **DONE** (`main` `a13fd91`) | 3 / 3 models | 16 |
| **Lot C2b** | Ribbon habitats — 8 remaining (modular interiors) | `9.5 U` | 238% | 21.6% | **DONE** (`main`) | 8 / 8 models | 54 |
| **Optional** | Interactive doors retrofit on `shell_house` | `0.25 U` | 6% | — | **PENDING** | 1 model update | 42 |
| **Off-planet** | Lunar colony & spaceport v2 (`moon-1`, Direction B + domes + SAS + verticality) | `~14.0 U` | 350% | — | **DONE** (`main`, R2 `spatioport-f5a4378d9436.tar`) | 18 / 18 lunar + `civil_shuttle` (19 / 19) | 84 (`moon-1`) |

---

## Completed Assets (`44.0 U` — ALL 54/54 Models + 5/5 Ground PBR Materials)

- **Active unified Wave 5 bank (100% Exolune City):** `G:\ExoluneAssets\vague5-aaa-2026-12-15\livraison\bank` (`1,360.8 MB` binary footprint, **`43` deduplicated 2K PBR `CITYATL1` layers** — down from 51 in Wave 4 and 142 pre-dedup by retiring the final 8 baked Tripo atlases)
- **Quick-launch review command:** `G:\ExoluneAssets\vague5-aaa-2026-12-15\Visiter-vague5.cmd`
- **F1–F12 flight/walk route:** `tools/tests/2026-12-15-vague5-c2b-100pct.txt`
- **Unified Wave 5 Verification (ALL PASS):**
  - `review_vague5_native.py` bank audit: **PASS (`0` errors)** across all 54/54 AAA models + 24-view DX12 BEFORE/AFTER comparison (`G:\ExoluneAssets\vague5-aaa-2026-12-15\revue\compare\`).
  - `validate.py` 4-seed placement: **PASS** with **`PORT SETTLED True`** across all 4 seeds (`11072026`: 2,841 inst / 422 bldgs; `17`: 2,770 / 391; `33`: 2,743 / 394; `2048`: 2,756 / 384).
  - `check_batch_lods.py`: **PASS (27 models audited, all coupled PV fields × 5 native LODs + `shell_house` V10 immutable regression)**.
  - `check_batch_walk.py --check-scale`: **PASS** across **all 27 furnished buildings** (`0` air, `0` wall hits, all barriers, all **98 unique `CITYDOR1` interactive doors** across 26 buildings, **26/26 1:1 human-scale audit PASS**).
  - **Engine capacity & memory (`City.cpp`, `CityPixel.hlsl`, `materials.py`, `Ship.cpp`, `PlanetFoliage.cpp`, `D3DApp.cpp`):** `CITYLIB1` guard (`models <= 512`, `materials <= 2048`), 2K PBR atlas deduplication (`43` layers), streaming `<= 43 MB` city upload chunks, `Ship` CPU pack release (`-220 MB`), bit-for-bit SHA-256 foliage texture deduplication (`-1,092 MB`), and deferred exception-safe foliage startup.

### Lot 0 — Individual Houses (`4.0 U`, DONE on `main` `6761472`, preserved 100% intact)

| Model | Kind | Floors | Instances | LOD0–LOD4 Tris | Props | Doors | Master SHA-256 |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `shell_house` | `house` | 2 | 42 | `59885 / 36674 / 18942 / 8423 / 4234` | 346 | 0 | `505247e3f2c8` |
| `patio_house` | `house` | 1 | 36 | `55801 / 34448 / 17826 / 8288 / 4774` | 113 | 5 | `4a940700f3ec` |
| `shell_duplex` | `house` | 3 | 38 | `58471 / 35403 / 17837 / 7581 / 3700` | 100 | 4 | `d3d8329ba0b1` |
| `shell_tall` | `house` | 3 | 21 | `56799 / 34503 / 17534 / 7473 / 3528` | 105 | 2 | `eb2b1afe7ea3` |

### Lot A — Ground PBR + Planetary Path-to-House Junction Fix (`1.0 U`, DONE on `feat/aaa-vague-a-b1-e1`)

- **Ground 2K PBR scans (`G:\ExoluneAssets\arch-scans\ground-manifest.json`, packed in `CITYATL1`):** `permeable` (`gravel_floor`, role 12), `path_border` (`stone_tile_wall`, role 13), `common_paving` (`sandstone_blocks_08`, role 14), `masonry` (`rustic_stone_wall_02`, role 26), `crop` (`farm_soil`, role 27).
- **Planetary path-to-house masonry junction fix (`MyPlanetEngine/City.cpp`, `tools/city/layout.py`, `tools/city/foundations.py`, `tools/city/settlement.py`):**
  - Centered `ground_i_j` chunk origins and transformed AABB centers in `City::Update` culling passes (eliminating 566/719 mis-culled ground chunks right at building steps).
  - Exact GPU-matched grading (`exact_sampler`), $C^1$ continuous junction blending (`make_level_fn`), per-edge curb/skirt classification (`SKIRT_M = 0.75 m`), sealed pinched boundaries, and curb-framed deep stair risers (`11,534 -> 0` floating risers, `425 -> 0` tears, `2,303 -> 0` grass poke-throughs, `11 -> 0` footprint hits).

### Lot B1 — Urban Furniture Top 6 (`1.2 U`, 685 instances, DONE on `feat/aaa-vague-a-b1-e1`)

- **Tool:** `tools/city/build_urban_furniture_b1.py` (`G:\ExoluneAssets\vague1-aaa-2026-12-13\b1\`).

| Model | Kind | Instances | Size (`m`) | LOD0–LOD4 Tris | Props | Master SHA-256 |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| `growing_bed` | `growing_bed` | 315 | `6.40 × 1.84 × 1.90` | `9828 / 5988 / 3123 / 1382 / 602` | 13 | `8a07bcc9b29f` |
| `planted_bench` | `bench` | 98 | `3.48 × 1.32 × 1.26` | `6758 / 4050 / 2024 / 806 / 366` | 11 | `4f2e956be0aa` |
| `agri_canopy` | `canopy` | 76 | `13.48 × 7.60 × 6.00` | `6804 / 4073 / 2101 / 1238 / 192` | 18 | `01f0438c61d4` |
| `planted_bench_wild` | `bench` | 73 | `3.66 × 1.13 × 1.24` | `6878 / 4122 / 2060 / 820 / 370` | 12 | `a4161700e840` |
| `insect_hotel` | `insect_hotel` | 62 | `1.76 × 0.99 × 2.57` | `6898 / 4129 / 2061 / 819 / 316` | 8 | `3353df6fc03d` |
| `rain_garden` | `planter` | 61 | `3.31 × 1.54 × 0.84` | `3424 / 2049 / 1024 / 403 / 160` | 14 | `e25dc20048c4` |

### Lot B2 — Urban Furniture Remaining 12 (`2.3 U`, 223 instances, DONE on `feat/aaa-vague-a-b1-e1` — 18/18 = 100%)

- **Tools:** `tools/city/build_urban_furniture_b2a.py` & `tools/city/build_urban_furniture_b2b.py` (`G:\ExoluneAssets\vague2-aaa-2026-12-13\b2\`).

| Model | Kind | Instances | Size (`m`) | LOD0–LOD4 Tris | Props | Master SHA-256 |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| `play_sculpture` | `play` | 37 | `6.48 × 4.72 × 3.09` | `9006 / 5398 / 2697 / 1073 / 406` | 0 | `1c359a759f32` |
| `pergola` | `pergola` | 29 | `7.40 × 3.38 × 2.85` | `7666 / 4592 / 2293 / 911 / 297` | 36 | `da4f144edd14` |
| `drinking_fountain` | `fountain` | 28 | `0.68 × 0.68 × 1.50` | `4674 / 2798 / 1397 / 512 / 176` | 0 | `8e79626c1a6b` |
| `petal_lamp` | `lamp` | 26 | `2.79 × 1.42 × 4.20` | `4078 / 2442 / 1218 / 471 / 161` | 0 | `239b5556b78f` |
| `bike_shelter` | `shelter` | 22 | `6.97 × 5.95 × 3.12` | `6620 / 3971 / 1987 / 819 / 398` | 19 | `36e81a6ded2a` |
| `sorting_station` | `sorting` | 20 | `3.21 × 1.00 × 1.89` | `5192 / 3112 / 1555 / 624 / 205` | 14 | `a91040cb4f27` |
| `irrigation_node` | `irrigation` | 19 | `2.82 × 2.36 × 1.30` | `5630 / 3446 / 1818 / 840 / 555` | 0 | `89e6e2a2961a` |
| `kiosk` | `kiosk` | 14 | `4.78 × 4.60 × 3.21` | `8848 / 5369 / 2774 / 1225 / 649` | 0 | `03435ad5be88` |
| `wayfinding_leaf` | `wayfinding` | 12 | `0.89 × 0.70 × 2.40` | `3466 / 2141 / 1152 / 561 / 319` | 0 | `9358634b6fca` |
| `rain_garden_long` | `planter` | 7 | `5.76 × 1.07 × 0.89` | `5084 / 3047 / 1522 / 604 / 246` | 16 | `9e331862e6b4` |
| `solar_canopy` | `canopy` | 6 | `9.77 × 4.15 × 5.00` | `5546 / 3324 / 1661 / 657 / 324` | 0 | `3cdede514754` |
| `service_cabinet` | `cabinet` | 3 | `3.28 × 1.32 × 2.10` | `6476 / 3942 / 2046 / 904 / 522` | 0 | `3dcd14424139` |

### Lot E1 — Transit & Spaceport Infrastructure & Vehicles (`3.5 U`, 1,504 instances, DONE on `feat/aaa-vague-a-b1-e1`)

- **Tools:** `tools/city/build_transit_infra_e1.py` & `tools/city/build_transit_vehicles_e1.py` (`G:\ExoluneAssets\vague1-aaa-2026-12-13\e1\`).

| Model | Kind | Instances | Size (`m`) | LOD0–LOD4 Tris | Master SHA-256 |
| :--- | :--- | :---: | :---: | :---: | :---: |
| `canopy_guideway` | `guideway` | 1,405 | `13.50 × 3.40 × 1.38` | `5800 / 3475 / 1736 / 700 / 346` | `e2bce7f4d0e4` |
| `viaduct_ring` | `viaduct_ring` | 40 | `7.26 × 30.12 × 27.00` | `24064 / 14978 / 8164 / 4076 / 2391` | `09c98a682a3d` |
| `cable_cabin` | `cable_cabin` | 30 | `3.65 × 2.02 × 2.85` | `9816 / 5880 / 2934 / 1163 / 339` | `cd40ef9ed373` |
| `runway_beacon` | `beacon` | 12 | `2.42 × 0.60 × 3.00` | `3430 / 2273 / 1410 / 890 / 675` | `0c2ac934fdc1` |
| `panoramic_train` | `suspended_train` | 8 | `16.96 × 4.40 × 5.30` | `33208 / 19913 / 9950 / 3948 / 994` | `f364e38c1076` |
| `cable_pylon` | `cable_pylon` | 5 | `24.98 × 6.37 × 24.00` | `14648 / 9116 / 4969 / 2478 / 1302` | `ab9c523821c0` |
| `landing_pad` | `landing_pad` | 2 | `29.99 × 27.24 × 4.56` | `14892 / 10964 / 8258 / 6632 / 6012` | `799b86295c8b` |
| `civil_shuttle` | `shuttle` | 2 | `16.00 × 7.42 × 6.68` | `33948 / 20356 / 10173 / 4052 / 1010` | `7a867984b3dd` |

### Lot C1 — Courtyard Habitats (`2.5 U`, 69 instances, DONE on `feat/aaa-vague-a-b1-e1`)

- **Tools:** `build/assemble/check_shell_courtyard.py`, `build/assemble/check_shell_crescent.py` (`G:\ExoluneAssets\vague2-aaa-2026-12-13\c1\`).

| Model | Kind | Floors | Instances | Above-Grade Size (`m`) | LOD0–LOD4 Tris | Props | Doors | Master SHA-256 |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `shell_courtyard` | `courtyard_habitat` | 2 | 41 | `19.72 × 16.78 × 8.34` | `52696 / 32329 / 16337 / 7256 / 3855` | 148 | 4 | `bdf437595974` |
| `shell_crescent` | `courtyard_habitat` | 2 | 28 | `29.34 × 18.17 × 7.94` | `57805 / 35376 / 18009 / 7937 / 4289` | 165 | 4 | `c2ccdcc4338a` |

### Lot C2a — Ribbon Habitats Top 3 (`4.5 U`, 100 instances, DONE on `feat/aaa-vague-a-b1-e1`)

- **Tools:** `build/assemble/check_ribbon_low.py`, `build/assemble/check_ribbon_compact.py`, `build/assemble/check_ribbon_lantern.py` (`G:\ExoluneAssets\vague2-aaa-2026-12-13\c2a\`).

| Model | Kind | Floors | Instances | Above-Grade Size (`m`) | LOD0–LOD4 Tris | Props | Doors | Master SHA-256 |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `ribbon_low` | `ribbon_habitat` | 3 | 30 | `30.12 × 22.90 × 11.76` | `56034 / 33932 / 17235 / 9081 / 6239` | 171 | 4 | `2f00f6753616` |
| `ribbon_compact` | `ribbon_habitat` | 6 | 27 | `21.59 × 19.66 × 19.36` | `49762 / 30518 / 15891 / 9511 / 7621` | 179 | 4 | `7ce74aada6e7` |
| `ribbon_lantern` | `ribbon_habitat` | 8 | 43 | `16.20 × 15.37 × 25.86` | `55112 / 33651 / 17424 / 10242 / 8078` | 179 | 4 | `b767456e7946` |

### Lot E2 — Transit & Spaceport Major Buildings (`8.0 U`, 11 instances, DONE on `feat/aaa-vague3-e2` — 13/13 = 100% Transit & Spaceport)

- **Tools:** `build/assemble/check_{cable_station,garden_station,interlaced_station,asymmetric_hangar,space_terminal}.py`, `review_vague3_native.py` (`G:\ExoluneAssets\vague3-aaa-2026-12-13\e2\`).
- **Clearance & Settlement Contracts:** `cable_station` (`lo[2]=0`, centered `R=3.96 m, Z=5.44 m` bullwheel & symmetric `±X` roller arms clear in both directions); `garden_station` & `interlaced_station` (`lo[2]=0`, `0` mesh/prop triangles inside `|Y|<=4.40 m, Z=[17.20, 23.85 m]` suspended rail & dual-train tunnel); `asymmetric_hangar` (`-Y` open shuttle bay facing spaceport pads with buried `-1.80 m` hillside plinth, `17.6 m` clear span & yellow overhead gantry crane); `space_terminal` (`lo[2]=0`, exact `64.70 × 48.29 m` footprint preserving `PORT SETTLED True` on all 4 seeds, `-Y` airside & `+Y` landside glazed portals).

| Model | Kind | Floors | Instances | Size (`m`) | LOD0–LOD4 Tris | Props | Doors | Master SHA-256 |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `cable_station` | `cable_station` | 1 | 4 | `22.00 × 19.53 × 10.88` | `47132 / 29113 / 15242 / 7524 / 4752` | 74 | 2 | `ab4e57b9e9b7` |
| `garden_station` | `station` | 3 | 3 | `33.43 × 30.12 × 30.00` | `43146 / 26050 / 13052 / 6507 / 4591` | 207 | 4 | `9c45e6be5faa` |
| `interlaced_station` | `station` | 3 | 1 | `54.84 × 43.01 × 30.04` | `41678 / 25212 / 12799 / 6691 / 4821` | 139 | 4 | `9b5f59c24172` |
| `asymmetric_hangar` | `hangar` | 2 | 2 | `31.18 × 30.96 × 14.00` (+1.8 plinth) | `32477 / 19697 / 10017 / 5018 / 3285` | 105 | 4 | `a8aa836678e9` |
| `space_terminal` | `terminal` | 2 | 1 | `64.70 × 48.29 × 12.95` | `41576 / 25363 / 12671 / 5705 / 3737` | 189 | 5 | `99ed16ee1d57` |

### Lots D1, D2 & D3 — Community Market, Greenhouses, Civic Halls & Water Tower (`7.5 U`, 46 instances, DONE on `feat/aaa-vague4-d1-d2-d3` — 100% Markets, Greenhouses, Civic & Utilities)

- **Tools:** `build/assemble/check_{community_market,greenhouse_long,nested_greenhouse,civic_petals,civic_workshop}.py`, `build/check_water_tower.py`, `review_vague4_native.py` (`G:\ExoluneAssets\vague4-aaa-2026-12-15\{d1,d2,d3}\`).
- **Architectural Highlights:** `community_market` (4-arch open-air solar pavilion, ribbed timber soffit with sky oculus, produce stalls, NE glazed cold-pantry `CITYDOR1` door); `greenhouse_long` (45.8 m curved steel/glass hydroponic barrel vault, backlit raised tomato/leafy crop beds, enclosed hydro-pump room); `nested_greenhouse` (twin glass domes linked by stainless climate duct bridge + hydro-pump house, 4 coupled PV fields PASS 5 LODs); `civic_petals` (interlocking solar petal library & assembly hall, curved backlit timber amphitheater stair & mezzanine); `civic_workshop` (twin parabolic fablab vaults, enclosed CNC bays, oak/blue workbenches, tool walls & mezzanine); `water_tower` (`--exterior` cantilevered ivory/teal C-spine, spiral maintenance stair, faceted planar `arch_glass` tank enclosing translucent `arch_water` cistern volume).

| Lot | Model | Kind | Floors | Instances | Size (`m`) | LOD0–LOD4 Tris | Props | Doors | Master SHA-256 |
| :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **D1** | `community_market` | `market` | 1 | 20 | `20.44 × 20.72 × 7.48` | `52380 / 32132 / 16341 / 7250 / 3982` | 42 | 1 | `89ed7c726e83` |
| **D2** | `greenhouse_long` | `greenhouse` | 1 | 6 | `16.91 × 45.82 × 8.50` | `50850 / 30898 / 15548 / 7045 / 3588` | 45 | 3 | `07868a27e11f` |
| **D2** | `nested_greenhouse` | `greenhouse` | 1 | 4 | `27.10 × 27.06 × 9.05` | `51192 / 31148 / 15600 / 7066 / 3777` | 59 | 4 | `b94076a976b1` |
| **D3** | `civic_petals` | `civic` | 2 | 2 | `36.28 × 28.70 × 11.94` | `48960 / 29790 / 14871 / 6926 / 4600` | 116 | 4 | `3aed5ed3964e` |
| **D3** | `civic_workshop` | `civic` | 2 | 3 | `28.96 × 28.02 × 11.00` | `47204 / 29212 / 15570 / 8278 / 6064` | 79 | 4 | `fe551a228994` |
| **D3** | `water_tower` | `water_tower` | 1 (ext) | 11 | `15.33 × 13.16 × 15.00` | `38344 / 23978 / 13208 / 6748 / 3894` | 0 | 0 | `3ef7644ce4eb` |

### Lot C2b — Ribbon Habitats Remaining 8 (`9.5 U`, 54 instances, DONE on `main` — 100.0% Exolune City Complete!)

- **Tools:** `build/assemble/check_{ribbon_helix,ribbon_apartments,ribbon_fan,ribbon_twin_loft,ribbon_cascade,ribbon_tall,ribbon_garden_steps,ribbon_crown}.py`, `review_vague5_native.py` (`G:\ExoluneAssets\vague5-aaa-2026-12-15\c2b\`).
- **Architectural Highlights:** `ribbon_helix` (9F continuous helical spiraling ivory ribbon tower, walkable 360° helical promenade, blue PV dome cap); `ribbon_apartments` (4F sweeping wave-ribbon block, looping ivory S-ribbon, central glass lift atrium, 3 PV crests); `ribbon_fan` (6F symmetrical butterfly/fan-winged decks with deep teal soffits, central glazed atrium, twin ground arches, 3 PV domes); `ribbon_twin_loft` (6F twin oval ribbon towers joined by 3 glazed skybridges — walkable `2F` skybridge — above central arch, 2 PV domes); `ribbon_cascade` (6F terraced descending wave-cascade with teal soffits & 4 stepped PV crests); `ribbon_tall` (8F monumental twin-wing V-crown tower with full-height 8-ring glazed lift atrium & 3 PV fields); `ribbon_garden_steps` (5F grand wave residence, oval skylight court & walkable 24-tread illuminated exterior staircase to `2F` pavilion, 3 PV crests); `ribbon_crown` (7F flagship landmark: arched 24 m crown tower, cantilevered sky-oculus solar halo wing, twin elevated skybridges — walkable `2F` — teal ground arches & 3 PV domes). All 8 models include `-1.80 m` buried hillside plinths, `-Y` front entrances, `4` interactive `CITYDOR1` doors each, and 100% 5-LOD coupled PV verification.

| Model | Kind | Floors | Instances | Above-Grade Size (`m`) | LOD0–LOD4 Tris | Props | Doors | Master SHA-256 |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `ribbon_helix` | `ribbon_habitat` | 9 | 13 | `22.09 × 20.53 × 27.18` | `50468 / 30764 / 16972 / 10964 / 8998` | 165 | 4 | `2683cab9bb57` |
| `ribbon_apartments` | `ribbon_habitat` | 4 | 12 | `41.08 × 18.49 × 16.98` | `53838 / 32760 / 16684 / 9367 / 7462` | 177 | 4 | `41769f953caa` |
| `ribbon_fan` | `ribbon_habitat` | 6 | 5 | `40.64 × 23.11 × 20.90` | `50470 / 31051 / 16800 / 10241 / 8673` | 174 | 4 | `d2238adf34bf` |
| `ribbon_twin_loft` | `ribbon_habitat` | 6 | 6 | `36.32 × 19.70 × 19.60` | `52934 / 32073 / 17005 / 10544 / 8688` | 158 | 4 | `d7789374dea6` |
| `ribbon_cascade` | `ribbon_habitat` | 6 | 7 | `45.10 × 20.65 × 20.87` | `54074 / 33292 / 17819 / 11845 / 9987` | 178 | 4 | `e67422ff419d` |
| `ribbon_tall` | `ribbon_habitat` | 8 | 5 | `41.11 × 24.18 × 29.95` | `53494 / 32572 / 16391 / 7934 / 5866` | 174 | 4 | `0b14bcfab8ef` |
| `ribbon_garden_steps` | `ribbon_habitat` | 5 | 4 | `49.87 × 22.54 × 18.92` | `50924 / 31086 / 15892 / 8919 / 6879` | 181 | 4 | `5492c70ba63a` |
| `ribbon_crown` | `ribbon_habitat` | 7 | 2 | `44.54 × 35.96 × 23.89` | `53236 / 32714 / 18543 / 13296 / 11560` | 177 | 4 | `074c448e9768` |

---

### Off-Planet — Moon 1 Lunar Colony & Spaceport AAA v2 (`moon-1`, Direction B "steel and armour", DONE & published to R2)

- **Published lunar AAA v2 bank:** `assets/banques.json` (`spatioport-f5a4378d9436.tar`, `960 MiB`, 4 parts on Cloudflare R2 `exolune-assets`, extracted to `assets/banks/spatioport`; source `G:\ExoluneAssets\lune-aaa-2026-12-19\livraison\bank`; `46` deduplicated 2K PBR `CITYATL1` layers + `26` `CITYTEX1` lightmap/base layers, `384` material slots, `0` missing textures) + `domes.json` (native zero-env-var auto-spawn of automated clamshell glass pad domes on Pads 0, 1 & 2 via `Dome.h` / `Dome*.hlsl` + spatialized 3D XAudio2 WAVs in `assets/audio/dome/`).
- **Quick-launch review command:** `G:\ExoluneAssets\lune-aaa-2026-12-19\Visiter-lune-aaa.cmd`
- **F1–F12 Moon 1 flight/walk route:** `tools/tests/2026-12-19-spatioport-lunaire.txt` (12 stops, F12 walk spawn at Terminal North 2-door EVA SAS -> South Covered Pier -> Domed Pad 0; press `K` or `E` at Pad-Ops kiosk to open/close the clamshell dome).
- **Tools:** `build/assemble/check_lunar_{terminal,habitat,hangar,tube,greenhouse,biodome,hab_tower,control_tower}.py`, `build/check_lunar_{landing_pad,power_comms,ops_pack,colony_infra}.py`, `deliver_lunar_aaa.py`, `review_lunar_native.py` (`G:\ExoluneAssets\lune-aaa-2026-12-19\`).
- **Verification (`revue_v2/audit-lunar.json` + `walk-lunar.json`: ALL PASS, `0` errors):**
  - **19/19 models × 5 LODs**, **84 instances** on **53 graded pads** (`moon-1`, `lat=-50.2545, lon=-69.1579`, `seed=9173`), `max_ground_error_m = 0.0179 m`, **8/8 airtight T-network collar seams PASS** (`388 m` E-W pressurized spine `lunar_biodome -> lunar_greenhouse -> lunar_hab_tower -> lunar_habitat -> lunar_terminal -> lunar_hab_tower -> lunar_habitat -> lunar_control_tower` + `65 m` South covered boarding pier `lunar_terminal -> 5× lunar_tube -> Domed Pad 0`), **3/3 `civil_shuttle` pad seatings PASS** (`xy_offset = 0.000 m, z_error = 0.000 m` on `Z = 2.4823 m`), **3/3 automated clamshell domes (`R = 14.35 m`, `foot_above_deck = 2.08 m`) PASS**.
  - Production C++ CPU walk & interactive doors (`g = 1.62 m/s²`): **30/30 `CITYDOR1` interactive airlock & collar blast doors PASS** (true 2-door pressurized EVA SAS chambers on every pressurized building), **9/9 walkable models PASS** (4-level `28 m` Control Tower, 3-level `19.5 m` Hab Tower, 2-level `17 m` Botanical Biodome with 6-stratum 100%-opaque 3D organic trees & real 2K flora, Pad 0/1/2 boarding SAS), plus continuous cross-building traversals `pressurized_street_end_to_end` (`111/111`, `air=0, hits=0`) and `terminal_pier_to_pad0_dome_deck` (`82/82`, `air=0, hits=0`).
  - Live DX12 Moon 1 Visual QA: **26/26 views PASS** across 5 contact sheets (`G:\ExoluneAssets\lune-aaa-2026-12-19\revue_v2\`), including 4-frame automated dome opening (`0% / 35% venting plume / 70% / 100% open`), 2-door EVA SAS chambers, 3D Biodome forest & 2K Greenhouse flora, and vertical landmarks.

| Model | Role | Instances | Size (`m`) | LOD0–LOD4 Tris | Props | Doors | Master SHA-256 |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `lunar_terminal` | Flagship 3-collar concourse hub (`-X/+X/-Y` pier + `+Y` 2-door EVA SAS) | 1 | `35.79 × 22.93 × 10.80` | `48534 / 29115 / 14566 / 6672 / 4915` | 62 | 5 | `b4f7d7d6fd80` |
| `lunar_control_tower` | 28 m 4-level vertical ATC tower (`360°` cab, `-X` collar, 2-door EVA SAS) | 1 | `16.00 × 16.00 × 28.00` | `33992 / 22032 / 13281 / 9165 / 9004` | 43 | 4 | `b4f2bf46d04b` |
| `lunar_biodome` | 17 m 2-level botanical biodome (3D trees, pond, skywalk, `+X` collar, 2-door SAS) | 1 | `28.00 × 28.00 × 17.00` | `34886 / 21021 / 21021 / 5667 / 4743` | 154 | 3 | `8477ee74c36e` |
| `lunar_hab_tower` | 19.5 m 3-level vertical hab & science tower (`±X` collars, 2-door EVA SAS) | 2 | `23.00 × 18.00 × 19.50` | `25274 / 15113 / 7580 / 3957 / 3805` | 78 | 4 | `4ae1f5488c2a` |
| `lunar_habitat` | Pressurized 3-dome crew habitat (2K flora grow wall, `±X` collars, 2-door SAS) | 2 | `30.59 × 14.49 × 8.60` | `41832 / 25271 / 13019 / 5975 / 3935` | 87 | 4 | `d43d7ccbcce6` |
| `lunar_greenhouse` | Pressurized hydroponic greenhouse (`316` 2K flora, `±X` collars, 2-door SAS) | 1 | `30.00 × 14.00 × 7.60` | `50570 / 30316 / 15336 / 7517 / 5299` | 324 | 4 | `2025a1ae26d8` |
| `lunar_hangar` | Ultra-clean aerospace launch hangar (`17 × 8.4 m` bay + 2-door control SAS) | 1 | `27.14 × 24.70 × 11.75` | `30353 / 18263 / 9218 / 4230 / 2979` | 23 | 4 | `dbaf640e4d07` |
| `lunar_landing_pad` | Pressurized domed pad (`Z=4.563 m` parapet, `+X` pier collar & 2-door SAS) | 3 | `40.00 × 37.82 × 4.56` | `29224 / 18361 / 10769 / 6214 / 5065` | 0 | 2 | `d6263f5e57df` |
| `lunar_tube` | Telescoping pressurized docking corridor (`14` E-W spine + `5` South pier) | 19 | `14.00 × 3.98 × 4.56` | `32248 / 19344 / 9668 / 3864 / 1702` | 0 | 0 | `2e0b58432ee7` |
| `civil_shuttle` | Wave 1 AAA shuttle (reused flush on Pads 0, 1 & 2) | 3 | `16.00 × 7.42 × 6.68` | `33948 / 20356 / 10173 / 4052 / 1010` | 0 | 0 | `7a867984b3dd` |
| `lunar_reactor` | 15 m armored kilopower nuclear reactor & transformer substation | 1 | `14.50 × 14.50 × 15.00` | `19664 / 12134 / 6486 / 3002 / 1792` | 0 | 0 | `7f5f23b13258` |
| `lunar_cargo_gantry` | 15.5 m straddle bridge crane & pressurized cargo staging bay | 2 | `18.00 × 12.00 × 15.50` | `15016 / 9560 / 5468 / 2976 / 2048` | 0 | 0 | `351cbf52e321` |
| `lunar_rover` | 6-wheel pressurized lunar exploration rover (glazed cockpit & rear EVA hatch) | 4 | `6.82 × 3.19 × 3.00` | `14710 / 11648 / 9354 / 7978 / 7480` | 0 | 0 | `7b5ea9bd4360` |
| `solar_tower` | Polar 8° vertical PV power tower | 8 | `5.39 × 5.39 × 18.00` | `7460 / 4562 / 2390 / 824 / 428` | 0 | 0 | `70f209d94416` |
| `radiator_array` | 6-fin anodized titanium thermal bank | 6 | `12.00 × 3.16 × 6.50` | `9576 / 5826 / 3022 / 1306 / 924` | 0 | 0 | `a7ca23e0f25f` |
| `comm_mast` | 24 m dual-dish Exolune deep-space relay mast | 1 | `8.46 × 8.66 × 24.00` | `11292 / 6786 / 3408 / 1318 / 552` | 0 | 0 | `8c9bd96560a8` |
| `propellant_depot` | Twin armored LOX/CH4 cryo spheres | 1 | `17.99 × 14.02 × 9.50` | `18728 / 11664 / 6370 / 3266 / 1748` | 0 | 0 | `01b0dda1d417` |
| `regolith_plant` | ISRU regolith rotary kiln & sintering plant | 1 | `20.06 × 12.02 × 8.48` | `11692 / 7160 / 3762 / 1726 / 900` | 0 | 0 | `81d0839581fa` |
| `lunar_beacon` | Rover-track & apron approach beacon | 26 | `1.12 × 1.10 × 2.80` | `2220 / 1328 / 1328 / 220 / 100` | 0 | 0 | `3c68a95e825b` |

---

## Remaining Optional Backlog (`0.0 U` Remaining on Exolune & Moon 1)

- **Optional:** `shell_house` interactive doors retrofit (`0.25 U`, 42 inst.).
