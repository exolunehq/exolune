# City AAA Migration Tracker

Authoritative ledger of Exolune's procedural city AAA migration (`seed 11072026`, **54 city models**, **5 ground PBR materials**, **2,834 placed instances**).

## Effort Scale and Live Progress

- **Effort unit (`1.0 U`):** one furnished AAA individual house in cruise pipeline (Blender shell reconstruction from Tripo H3.1 draft, 2K Poly Haven PBR scans, 1:1 human scale, furnished interior, interactive doors, 5 LODs, MSVC walk check and native DX12 inspection).
- **Calibration baseline (`100%` reference):** `4.0 U` delivered in Lot 0 (the 4 residential houses, plus the amortized `CITYDOR1` interactive door engine, 44-prop bank and validation harness).
- **Total Exolune city scope:** **`44.0 U`** (**`27.0 U` completed**, **`17.0 U` remaining**).
- **Current completion:**
  - **Effort:** **`27.0 / 44.0 U` (61.4%)** — `675%` of Lot 0 baseline; **`17.0 U` (38.6%)** remaining.
  - **Models:** **`40 / 54` (74.1%)** — **14 city models remaining**.
  - **Ground PBR materials:** **`5 / 5` (100.0%)** + planetary path-to-house masonry junction fix (**0 remaining**).
  - **Urban furniture:** **`18 / 18` (100.0%)** — **0 remaining**.
  - **Transit & spaceport:** **`13 / 13` (100.0%)** (`8` E1 infra/vehicles + `5` E2 major buildings) — **0 remaining**.
  - **Architectural buildings:** **`14 / 28` types (50.0%)**, **`317 / 417` building instances (76.0%)** — **14 building types remaining** (13 walkable + `water_tower`).
  - **Placed city instances (`seed 11072026`):** **`2,729 / 2,834` (96.3%)** — **105 instances remaining**.
  - **Interactive doors (`CITYDOR1`):** **50 unique door definitions** across 13 buildings (`patio_house`, `shell_duplex`, `shell_tall`, `shell_courtyard`, `shell_crescent`, `ribbon_low`, `ribbon_compact`, `ribbon_lantern`, `cable_station`, `garden_station`, `interlaced_station`, `asymmetric_hangar`, `space_terminal`).

| Wave / Lot | Scope | Cost (`U`) | % of baseline (`4 U`) | % of total (`44 U`) | Status | Models / Materials | Instances |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Lot 0** | Individual houses (`house`) | `4.0 U` | 100% | 9.1% | **DONE** (`main` `6761472`) | 4 / 4 models | 137 |
| **Lot A** | Ground, paths, plazas, stairs, curbs & crops + junction fix | `1.0 U` | 25% | 2.3% | **DONE** (Wave 1 + Wave 2 fix) | 5 / 5 PBR scans | 501,377 tris (`160,964 m²`) |
| **Lot B1** | Urban furniture — Top 6 (exterior + Exolune flora) | `1.2 U` | 30% | 2.7% | **DONE** (Wave 1) | 6 / 6 models | 685 |
| **Lot E1** | Transit & spaceport — 8 infra & vehicles | `3.5 U` | 88% | 8.0% | **DONE** (Wave 1) | 8 / 8 models | 1,504 |
| **Lot B2** | Urban furniture — 12 remaining (exterior + flora) | `2.3 U` | 58% | 5.2% | **DONE** (`main` `c643e20`) | 12 / 12 models | 223 |
| **Lot C1** | Courtyard habitats (`courtyard_habitat`, 2F, walkable) | `2.5 U` | 63% | 5.7% | **DONE** (`main` `c643e20`) | 2 / 2 models | 69 |
| **Lot C2a** | Ribbon habitats — Top 3 (3F/6F/8F, modular walkable) | `4.5 U` | 113% | 10.2% | **DONE** (`main` `c643e20`) | 3 / 3 models | 100 |
| **Lot E2** | Transit & spaceport — 5 major buildings | `8.0 U` | 200% | 18.2% | **DONE** (`main`) | 5 / 5 models | 11 |
| **Lot C2b** | Ribbon habitats — 8 remaining (modular interiors) | `9.5 U` | 238% | 21.6% | **PENDING** | 0 / 8 models | 60 |
| **Lot D1** | Community market + market props | `1.5 U` | 38% | 3.4% | **PENDING** | 0 / 1 model | 21 |
| **Lot D2** | Greenhouses (2) + hydroponics props | `2.5 U` | 63% | 5.7% | **PENDING** | 0 / 2 models | 10 |
| **Lot D3** | Civic buildings (2) & water tower (1) | `3.5 U` | 88% | 8.0% | **PENDING** | 0 / 3 models | 15 |
| **Optional** | Interactive doors retrofit on `shell_house` | `0.25 U` | 6% | — | **PENDING** | 1 model update | 42 |
| **Off-planet** | Lunar spaceport (`assets/city/lunar-spaceport.json`) | `~3.5 U` | 88% | — | **PENDING** | 0 / 5 models | `moon-1` |

---

## Completed Assets (`27.0 U` — 40 Models + 5 Ground PBR Materials)

- **Active unified Wave 3 bank:** `G:\ExoluneAssets\vague3-aaa-2026-12-13\livraison\bank`
- **Quick-launch review command:** `G:\ExoluneAssets\vague3-aaa-2026-12-13\Visiter-vague3.cmd`
- **F1–F12 flight/walk route:** `tools/tests/2026-12-14-vague3-e2.txt`
- **Unified Wave 3 Verification (ALL PASS):**
  - `review_vague3_native.py` bank audit: **PASS (`0` errors)** + 20-view DX12 BEFORE/AFTER comparison (`G:\ExoluneAssets\vague3-aaa-2026-12-13\revue\compare\`).
  - `validate.py` 4-seed placement: **PASS** with **`PORT SETTLED True`** across all 4 seeds (`11072026`: 2,834 inst / 422 bldgs; `17`: 2,772 / 395; `33`: 2,750 / 396; `2048`: 2,757 / 386).
  - `check_batch_lods.py`: **PASS (14 models audited, all coupled PV fields × 5 native LODs + `shell_house` V10 immutable regression)**.
  - `check_batch_walk.py --check-scale`: **PASS** across **all 14 furnished buildings** (`0` air, `0` wall hits, all barriers, all **50 unique `CITYDOR1` interactive doors**, **13/13 1:1 human-scale audit PASS**).
  - **Engine memory & 2K PBR atlas deduplication (`City.cpp`, `CityPixel.hlsl`, `materials.py`, `Ship.cpp`, `PlanetFoliage.cpp`, `D3DApp.cpp`):** Wave 3 `CITYATL1` atlas deduplicated (`142 -> 57` layers, `-737 MB`, total Wave 3 bank `1,261 MB`), streaming `<= 43 MB` city upload chunks, `Ship` CPU pack release (`-220 MB`), bit-for-bit SHA-256 foliage texture deduplication (`-1,092 MB` permanent VRAM/commit), and deferred exception-safe foliage startup (`~12.6 GiB -> ~8.5 GiB` total commit, zero fatal `bad allocation`).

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

---

## Remaining Backlog (`17.0 U` — 14 City Models + 5 Lunar Models)

### Lot C2b — Ribbon Habitats Remaining 8 (`9.5 U`, ~60 instances, PENDING)
`ribbon_helix` (9F, 14), `ribbon_apartments` (4F, 13), `ribbon_fan` (6F, 8), `ribbon_twin_loft` (6F, 8), `ribbon_cascade` (6F, 6), `ribbon_tall` (8F, 6), `ribbon_garden_steps` (5F, 3), `ribbon_crown` (7F, 2).

### Lot D1 — Community Market (`1.5 U`, 21 instances, PENDING)
`community_market` (1F, 21) + market prop family.

### Lot D2 — Greenhouses (`2.5 U`, 10 instances, PENDING)
`greenhouse_long` (1F, 6), `nested_greenhouse` (1F, 4) + hydroponic prop family.

### Lot D3 — Civic & Utility (`3.5 U`, 15 instances, PENDING)
`civic_petals` (2F, 2), `civic_workshop` (2F, 2), `water_tower` (1F exterior-only, 11) + civic prop family.

### Optional / Off-Planet (PENDING)
- `shell_house` interactive doors retrofit (`0.25 U`, 42 inst.).
- Lunar spaceport (`~3.5 U`, 5 models in `assets/city/lunar-spaceport.json` for `moon-1`).
