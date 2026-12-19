# First-person electromagnetic pistol in Exolune

**Research & architecture · 2026-12-19**

This document audits Exolune's true-first-person character, input and rendering architecture on branch `feat/fps-em-pistol` (`a4ea8a3`), synthesizes AAA true-first-person weapon engineering, and specifies a zero-collision C++ implementation plan for a grounded near-future electromagnetic (coilgun) sidearm.

## Codebase audit

### Existing weapon and combat code

- **Zero prior combat or weapon systems exist** across `MyPlanetEngine/*.h`, `*.cpp`, `*.inl`, and `*.hlsl`.
- Existing `aim` symbols belong exclusively to NPC head/neck eye-contact `ozz::animation::IKAimJob` ([Characters.cpp](../MyPlanetEngine/Characters.cpp#L895-L963), [CharacterSequences.cpp](../MyPlanetEngine/CharacterSequences.cpp#L452-L493)), ship mission guidance ([Mission.h](../MyPlanetEngine/Mission.h)), and terrain focus sampling ([TerrainFocus.h](../MyPlanetEngine/TerrainFocus.h)).
- Existing world-collision helpers available to ballistics and barrel clearance probes are `WalkTerrain::Sample` ([WalkController.h](../MyPlanetEngine/WalkController.h#L62-L104)), `City::Model::walkTris`/`wallTris` and `City::ResolveMovement` ([City.h](../MyPlanetEngine/City.h#L61-L115)), `V9Cabin::Sample` ([D3DAppCabin.cpp](../MyPlanetEngine/D3DAppCabin.cpp#L28-L55)), and `Airless::MoonSurface::Height`.

### Input routing and conflict matrix

All window input enters `D3DApp::MsgProc` ([D3DApp.cpp](../MyPlanetEngine/D3DApp.cpp#L6581-L6821)), with modal intercepts before the switch for `ComputerInput` (line 6587), cine playback (`!mCine.empty()`, lines 6588–6589), and `mTransportMenu` (lines 6595–6600).

| Input | Current binding | Exact code location | Weapon binding in `View::Walk` | Conflict guard |
| --- | --- | --- | --- | --- |
| `WM_MOUSEWHEEL` | `View::Walk`: no-op (`return 0`). Ship views: `MoveShipThrottle`. `View::Free`: `mCameraSpeed`. | [D3DApp.cpp](../MyPlanetEngine/D3DApp.cpp#L6663-L6672) | Toggle / cycle weapon slot (Holstered ↔ EM Pistol). | Require `mView == View::Walk && mMouseHeld && !mSeated && mSeatBlend == 0 && !mTransfer.active`. |
| `WM_LBUTTONDOWN` | Unhandled everywhere. | — | Fire semi-auto EM shot (edge-triggered latch). | Require `mView == View::Walk && mMouseHeld && !mSeated && mSeatBlend == 0 && !mTransfer.active && mCine.empty() && !mSettings.Automated()`. Ignore if cursor was just captured on `WM_ACTIVATE`. |
| `WM_LBUTTONUP` | `mTransportMenu` panel click; when `!mMouseHeld`, clicks `ActionOverlay` buttons. | [D3DApp.cpp](../MyPlanetEngine/D3DApp.cpp#L6596), [L6602-L6615](../MyPlanetEngine/D3DApp.cpp#L6602-L6615) | Release trigger latch when `mMouseHeld`. | Preserve `!mMouseHeld` UI click path untouched. |
| `WM_RBUTTONDOWN` / `UP` | Unconditionally sets `mLooking`, clears `mHeadFree`, sets `mHeadKept = true` on up; captures mouse in `View::Free`. | [D3DApp.cpp](../MyPlanetEngine/D3DApp.cpp#L6644-L6654) | Hold to Aim Down Sights (ADS) when armed in `View::Walk`. | Branch on `mView == View::Walk`: drive `mWeaponAds` only and never mutate `mLooking`/`mHeadKept` (prevents `mLooking` leaking across `SetView` into `View::Cockpit`, where `D3DAppWalk.cpp:335` checks `mLooking`). Clear `mWeaponAds` on `HoldMouse(false)`, `SetView`, `ToggleSeat`, `BeginTransfer`. |
| `R` (`WM_KEYDOWN`) | `View::Free`: `mFaceted`. `View != View::Free`: transfer look center or ship head-recenter (`mHeadFree = mHeadKept = false`). | [D3DApp.cpp](../MyPlanetEngine/D3DApp.cpp#L6765-L6774) | Reload EM cell / capacitor cycle when armed on foot. | In `View::Walk && !mTransfer.active && !mSeated && mSeatBlend == 0`, handle reload and `return 0` before ship recenter logic. |
| `2` or `X` | `2..6`: ship equipment only when `mView != Free && mView != Walk` (line 6736). `X`: ship brake only when `TransportInView()` (line 6718). | [D3DApp.cpp](../MyPlanetEngine/D3DApp.cpp#L6718), [L6736](../MyPlanetEngine/D3DApp.cpp#L6736) | Optional keyboard toggle (`2` equip/holster pistol, `X` low-ready/holster) alongside wheel. | Never hijack `1` (global `mErosionMode`, line 6795) or `0` (`mHelmetWorn`, line 6762). |
| `Shift` / `Ctrl` / `Space` | Sprint (`3.6 m/s`), crouch (`eye 1.05 m`, `0.75 m/s`), jump (`4.0 m/s`). | [D3DAppWalk.cpp](../MyPlanetEngine/D3DAppWalk.cpp#L502) | Sprint lowers weapon into tucked sprint-ready (cancels ADS, blocks fire); crouch tightens sway and recoil; airborne adds mild sway. | Read accepted walker speed and `grounded`/`crouch` state rather than raw key state alone. |
| `E` / `J` / `Tab` / `Back` | Door/seat/pilot transfer, walk↔ship toggle, view cycle. | [D3DApp.cpp](../MyPlanetEngine/D3DApp.cpp#L6756-L6759), [L6808-L6812](../MyPlanetEngine/D3DApp.cpp#L6808-L6812) | Auto-holster interlock. | Force clean holster on `ToggleSeat`, `BeginTransfer`, `ToggleWalking`, and `SetView` leaving `View::Walk`. |

- **Raw mouse & cursor lock:** `HoldMouse(true)` hides and clips the cursor in `View::Walk` ([D3DAppShip.cpp](../MyPlanetEngine/D3DAppShip.cpp#L535-L550)); `Alt` or `M` sets `mMouseHeld = false` for `ActionOverlay` and the `Tests` palette. Weapon fire and ADS inputs are gated strictly on `mMouseHeld`, while keeping the pistol equipped visually when the user momentarily taps `Alt`.
- **AZERTY safety:** Movement keys use physical scan codes in `mMoveKeys[0..5]` ([D3DApp.cpp](../MyPlanetEngine/D3DApp.cpp#L716-L718)); avoid binding `Q`, `A`, `W`, `Z` to weapon actions.

### Skeleton, reach envelope, and reusable rig machinery

Measured directly from `assets/banks/personnages/characters.bin` (`CHR1` v1) and `skel_1.ozz` for `crew_lead` (`1.78 m` rest height, 54 canonical mesh joints including 30 finger joints, 56 ozz skeleton joints including root wrappers `[0] Armature` and `[1] tripo_node_...`):

- **Exact upper-body ozz hierarchy (`skel_1.ozz`):**
  - `[2] Hips` → `[11] Spine` → `[12] Spine1` → `[13] Spine2` → `[34] Neck` → `[35] Head` (hidden in local colour draw by dominant joint in [CharacterPlayer.cpp](../MyPlanetEngine/CharacterPlayer.cpp#L22-L29), retained in shadow draw).
  - Left arm: `[13] Spine2` → `[14] LeftShoulder` (`0.1861 m` clavicle) → `[15] LeftArm` (`0.2924 m` upper arm) → `[16] LeftForeArm` (`0.2546 m` forearm; total 2-bone reach **`0.5470 m`**) → **`[17] LeftForeArmTwist`** AND **`[18] LeftHand`** (siblings!).
  - Right arm: `[13] Spine2` → `[36] RightShoulder` (`0.1861 m` clavicle) → `[37] RightArm` (`0.2740 m` upper arm) → `[38] RightForeArm` (`0.2522 m` forearm; total 2-bone reach **`0.5262 m`**) → **`[39] RightForeArmTwist`** AND **`[40] RightHand`** (siblings!).
  - Hand dimensions: `Wrist → Index1` is `0.1162 m` (R) / `0.1179 m` (L); palm breadth `Index1 → Pinky1` is `0.0818 m` (R) / `0.0940 m` (L); shoulder span `LeftArm ↔ RightArm` is `0.3726 m`.
- **Critical finding #1 — Forearm twist sibling joints:** `LeftForeArmTwist` drives **2,477** distal-sleeve/wrist vertices and `RightForeArmTwist` drives **2,330** vertices. Because each twist joint is a sibling of `Hand` under `ForeArm`, rotating `Hand` in pronation/supination via `BodyChain::Orient` ([CharacterPlayer.cpp](../MyPlanetEngine/CharacterPlayer.cpp#L137-L143)) leaves `ForeArmTwist` unrotated, causing sleeve-cuff twist pinch at `0.35 m` unless we extract the axial roll component of `Hand`'s local rotation and apply `50%` of it to `ForeArmTwist` (which does not move `Hand` or the attached weapon).
- **Critical finding #2 — Standing arm reach vs `0.32–0.52 m` eye distance:** In standing `CharacterPlayer.cpp` ([L247](../MyPlanetEngine/CharacterPlayer.cpp#L247), [L485](../MyPlanetEngine/CharacterPlayer.cpp#L485)), `stance = f.foot - ahead * (.135 + .045 * crouch + f.stanceBack)` places `RightArm` at `(-0.186, 1.451, -0.223) m` relative to the foot (eye at `(0, 1.68, 0)`). With `0.526 m` total right-arm reach (`soften = 0.985` engages at `0.518 m`), the wrist can reach at most `z = +0.249 m` ahead of the eye at ADS height (`y = 1.59 m, x = 0`) if the torso stays upright and retracted—barely clearing a `0.30 m` rear sight and over-extending at `0.38–0.45 m`.
  - **Fix (matching real isosceles/combat pistol stance):** Blend three anatomical contributions with equip/aim weight:
    1. Advance standing `stance` pullback from `0.135 m` to `0.080 m` (`+5.5 cm` forward torso shift, leaving `>8 cm` clearance behind the `5 cm` near plane).
    2. Protract `LeftShoulder` and `RightShoulder` forward by `10°–16°` (`0.186 × sin 14° ≈ +4.5 cm` reach gain plus narrower lateral span).
    3. Apply upper-body spine pitch/yaw aim tracking across `pilotSpine[0..2]` (`Spine` `0.46`, `Spine1` `0.32`, `Spine2` `0.22`) with `+6°` athletic forward lean.
  - Together these yield `~10–11 cm` additional forward wrist reach, keeping both elbows naturally bent (`145°–168°`, `82–93%` reach utilization) across the entire `0.32–0.52 m` pistol envelope.
- **Coordinate handedness trap:** Planet and camera axes are **left-handed** (`camRight = Cross(up, forward)`, [D3DApp.cpp](../MyPlanetEngine/D3DApp.cpp#L3813)). Character actor space is **right-handed mapped to face-local** (`+X = left = Cross(ahead, up)`, `+Y = up`, `+Z = ahead`, [CharacterPlayer.cpp](../MyPlanetEngine/CharacterPlayer.cpp#L243), [L489](../MyPlanetEngine/CharacterPlayer.cpp#L489)). Right-side offsets are **negative X** in actor space and **positive X** in camera space; all conversions must use explicit orthonormal basis dot products.
- **Directly reusable machinery:**
  - `BodyChain` (`IKTwoBoneJob` + `BlendOrientation` + `Orient`, [CharacterPlayer.cpp](../MyPlanetEngine/CharacterPlayer.cpp#L100-L144)).
  - `ContactFit` palm-frame bind basis (`Basis(reach, inward)` from `Wrist`, `Index1`, `Pinky1`, [CharacterPilot.cpp](../MyPlanetEngine/CharacterPilot.cpp#L14-L30), [L117-L133](../MyPlanetEngine/CharacterPilot.cpp#L117-L133)).
  - `FingerPose` local bind-space phalanx quaternion library ([CharacterPilot.cpp](../MyPlanetEngine/CharacterPilot.cpp#L82-L97), [L136-L175](../MyPlanetEngine/CharacterPilot.cpp#L136-L175)) paired with the grafted high-detail fingers and nail/knuckle/tendon vertex masks in [CharacterHands.inl](../MyPlanetEngine/CharacterHands.inl) and [CharacterTailor.inl](../MyPlanetEngine/CharacterTailor.inl).
  - `pilotSpine[3]` spine-bend distributor ([CharacterPlayer.cpp](../MyPlanetEngine/CharacterPlayer.cpp#L84-L89), [L216-L242](../MyPlanetEngine/CharacterPlayer.cpp#L216-L242)).
  - `mFramePtr->fingers[2][5][4]` analytical phalanx occlusion capsules uploaded every frame in [Characters.cpp](../MyPlanetEngine/Characters.cpp#L589-L612).

### Rendering, shadows, motion vectors, and near-clip constraints

- **Near plane & depth precision:** `D3DApp::Draw` uses infinite reversed-Z with `nearZ = 0.05f` (`5 cm`, `D3D12_COMPARISON_FUNC_GREATER`, [D3DApp.cpp](../MyPlanetEngine/D3DApp.cpp#L3806-L3809)). A held pistol spanning `0.28–0.54 m` (including `-3.5 cm` recoil kickback in ADS) stays `5.6×–10.8×` beyond `nearZ` with sub-micrometre FP32 depth resolution. **Keep the weapon strictly in scene space**—no separate FOV projection or depth-clear pass—preserving exact occlusion with hands, walls, visor optics, and shadows ([first-person body decision](recherche-corps-premiere-personne.md#which-representation)).
- **Texel demand & ADS FOV:** At 1080p and `60°` vertical FOV (`ViewFov()`, [D3DApp.h](../MyPlanetEngine/D3DApp.h#L820)), frontal resolution at `0.32–0.52 m` is `1,800–2,920 px/m` (`~3,400 px/m` at `50°` ADS zoom). Adding a smoothly damped `mWeaponFovOffset` (`0° → -9°`) to `ViewFov()` is already compatible with `mWaterSsrPreviousFov` ([D3DApp.cpp](../MyPlanetEngine/D3DApp.cpp#L3455)) and `reproject` in `ToneMap.hlsl` and `TerrainTemporalReproject.hlsl`.
- **Shadow pass (`D3DApp.cpp:5176`):** Draw the held pistol into `Characters`'s `2048²` (`48 m × 48 m`) local shadow map right inside/after `mCharacters.DrawShadows`, while the DSV is still bound before transitioning to SRV. The pistol then casts sun shadows onto terrain, city surfaces, sleeves, and hands; `TerrainTemporalReproject.hlsl:83` already forces fresh terrain shading within `charShadowInfo.z` (`ShadowReachM()`), preventing shadow trails.
- **Forward HDR + SunPart + TAA velocity MRTs (`D3DApp.cpp:5632-5640`):** Render the pistol immediately after `mCharacters.Draw` into the same 3-target `charRtvs` (`mHdrTarget` `R32G32B32A32_FLOAT`, `mSunPart` `R16G16B16A16_FLOAT`, `mVelocity` `R16G16_FLOAT`):
  - `radiance.a = length(pos) / 1000.0` (km, positive—required by `AtmospherePass`, `LocalContacts`, and `HelmetVisor.hlsli:86`, which clamps `max(distanceMetres, 0.35)` cleanly).
  - `sunPart.a = 0.0` (values `> 0.5` are reserved for `shipCoverage` in [ToneMap.hlsl](../MyPlanetEngine/ToneMap.hlsl#L109)).
  - `velocity = clamp(prevUv - currUv, -2, 2)` (or `-4.0` when disoccluded; untouched pixels stay `-10.0`), computed per articulated sub-part (`frame`, `slide`, `trigger`) from `prevClipModel` so [ToneMap.hlsl](../MyPlanetEngine/ToneMap.hlsl#L116-L127) reprojects reciprocating slide blowback and ADS sweeps with zero TAA ghosting.
- **Mutual capsule occlusion & muzzle light (`CharacterPixel.hlsl` ↔ `WeaponPixel.hlsl`):**
  - `CharacterPixel.hlsl:109-134` already evaluates `FingerOcclusion(p, n, a, b)` against `charFingers[40]` and `charGrips[4]`. Decoupling `charGrips` from `charPilotPanel.w` (checking `charGrips[2*side].w > 0.0` instead) lets the pistol's grip and frame capsules cast soft contact AO onto both hands for zero extra pass cost.
  - Conversely, binding `Characters`'s `CharFrame` CBV (`b2`) in `WeaponPixel.hlsl` lets the pistol call the identical `FingerOcclusion` loop over `charFingers[40]` so the player's curled fingers and thumbs cast artifact-free contact AO onto the pistol grip and trigger guard.
  - Reusing the 2-slot HDR dynamic light extension in `FrameConstants` (`b0`, `emLightPos[2]` + `emLightColor[2]`, +64 B of ~2.7 KB free, per `#146`) illuminates fingers, nails, jacket cuffs, the pistol slide, and nearby walls/ground in perfect sync during the `45 ms` EM discharge and impact flashes without duplicating a separate muzzle light inside `CharFrame`.
- **Post-process audit (`LocalContacts.hlsli` & `Glare`):** `LocalContacts` bilateral upsampling uses a `0.03 m` depth kernel ([LocalContacts.hlsli](../MyPlanetEngine/LocalContacts.hlsli#L107)), preventing background halos around the pistol silhouette; physical `mGlare` ([D3DApp.cpp](../MyPlanetEngine/D3DApp.cpp#L5883)) naturally gives the rear micro-LEDs and muzzle arc subtle optical bloom.

## AAA true-first-person weapon state of the art

- **Unified frame-synchronous solve:** [Froyok (2018)](https://www.froyok.fr/blog/2018-06-true-first-person-camera-in-unreal-engine-4/) and [Epic First Person Rendering](https://dev.epicgames.com/documentation/unreal-engine/first-person-rendering?lang=en-US) establish the cardinal TFP invariant: never read last frame's animated bone to place the camera or sights. Solve weapon pose from the current accepted camera frame, run limb IK, and skin in the same frame.
- **Hybrid camera-authored pose + dominant-hand lock + support-hand IK:** Modern tactical TFP rigs (*Ready or Not*, *Escape from Tarkov*, *Squad*, *Star Citizen* unified rig) avoid raw clip-driven weapon jitter by authoring hip/ADS/sprint/reload weapon poses in **eye space**, computing exact iron-sight alignment analytically from a `sight_rear` / `sight_front` socket delta, solving the dominant arm IK (`RightArm → RightForeArm → RightHand`) to `grip_right`, **locking the rendered weapon back to the achieved `RightHand` transform** (so arm-reach clamping never detaches palm from grip), and solving the support arm (`LeftArm → LeftForeArm → LeftHand`) via two-bone IK to the weapon's object-space `grip_left` socket.
- **Per-finger pose blending:** Following [Valve's SteamVR Skeleton Poser](https://valvesoftware.github.io/steamvr_unity_plugin/articles/Skeleton-Poser.html) and Exolune's existing `FingerPose` table, separate grip states (`relaxed`, `holster_draw`, `ready_indexed` with trigger finger straight outside the guard, `fire_squeeze` with index flexed on trigger, `reload_pinch` for left-hand cell swap) blend smoothly per digit in local joint space without full-body animation clip explosion.
- **Decoupled dual-spring procedural dynamics:** AAA gunfeel (*Call of Duty: Modern Warfare*, David Rosen's procedural spring-damper architecture) decouples:
  1. **Weapon physical spring-damper (6-DOF: Z kickback, Y rise, pitch flip, slight roll/yaw jitter):** High stiffness, under-to-critically damped (`ω_n ≈ 28–36 rad/s`, `ζ ≈ 0.58–0.72`) driven by sharp shot impulses—creates immediate, weighty return without mushy sine waves.
  2. **Camera micro-impulse (separate damped pitch/roll kick + automatic recovery):** Subtle (`~0.8°–1.4°` pitch kick, `±0.2°` yaw, fast `~160 ms` recovery) so shots feel punchy while keeping Exolune's horizon authority and preventing nausea.
  3. **Inertial lag sway + walk bob + breath + wall obstruction:** Mouse velocity feeds a critically damped rotational/translational lag spring (`mRawDx`/`mRawDy`, attenuated `75%` in ADS); accepted `Walker::Gait()` drives figure-eight stride bob (zero when blocked/airborne); a short `0.20–0.62 m` forward clearance ray smoothly pulls/cants the weapon back when approaching walls so the muzzle never clips into world geometry.
- **Grounded near-future EM coilgun mechanics (not a laser gun):**
  - **Propulsion:** Multi-stage recessed copper/steel induction coils accelerate a brassless solid tungsten/ferromagnetic micro-slug (`~5 mm`, `~900–1,100 m/s`), powered by a grip-housed high-density capacitor cell (weight centered in the palm, low bore axis, minimal muzzle flip).
  - **Mechanical reciprocating top shroud/bolt:** A crisp ~`20 mm` linear shroud cycle (`~55 ms` back-and-return) feeds the next caseless slug and vents coil Joule-heat through precision side vents, providing tactile visual recoil cues, sharp metallic slide audio, and authentic per-part motion vectors.
  - **Diegetic feedback:** A flush rear capacitor/round micro-LED strip (12-round EM cell) on the rear bridge and faint recessed coil glow communicate readiness, discharge recovery (`~160 ms` cycle, `~375 RPM` semi-auto cap), and empty-cell lock-back cleanly in both hip and ADS.

## Technical architecture and C++ design

### Weapon state machine

```mermaid
stateDiagram-v2
    [*] --> Holstered
    Holstered --> Drawing : Wheel / Key 2 (on foot, standing/crouching)
    Drawing --> Ready : t >= 0.38s
    Ready --> Aiming : Hold RMB (not sprinting)
    Aiming --> Ready : Release RMB / Sprint
    Ready --> Firing : LMB (rounds > 0 && cycle ready)
    Aiming --> Firing : LMB (rounds > 0 && cycle ready)
    Firing --> Ready : cycle >= 0.16s (RMB up)
    Firing --> Aiming : cycle >= 0.16s (RMB down)
    Ready --> Reloading : Key R (rounds < 12)
    Aiming --> Reloading : Key R (rounds < 12)
    Reloading --> Ready : t >= 1.35s (rounds = 12)
    Ready --> Holstering : Wheel / Key 2 / Seat / Transfer / Ship
    Aiming --> Holstering : Wheel / Key 2 / Seat / Transfer / Ship
    Reloading --> Holstering : Force stow (Seat / Transfer / Ship)
    Holstering --> Holstered : t >= 0.30s
```

- **State invariants:**
  - Entering a seat (`ToggleSeat`), V9 pilot transfer (`BeginTransfer`), or leaving `View::Walk` (`SetView`) transitions immediately to `Holstering` (or snaps to `Holstered` on view teleport) and clears `ads` and `triggerHeld`.
  - Firing with `rounds == 0` emits a crisp dry-fire trigger click and micro-jolt without cycling the shroud (shroud locks slightly back `~10 mm` on empty as a diegetic empty indicator, snapping forward at the end of `Reloading`).
  - Sprint (`Walker` speed `> 2.4 m/s`) blends a `sprintT ∈ [0, 1]` overlay that cants the pistol down-left into tactical low-ready and blocks firing until sprint drops (`~110 ms` sprint-to-fire recovery).

### Exact per-frame pose and IK pipeline

All steps execute **once per frame inside `D3DApp::Draw`**, after `UpdateWalking(dt)` commits camera/walker pose and **before** `mCharacters.Skin()` and shadow/opaque rendering:

1. **Advance `EmPistolState` (`EmPistolState.h`, single pure-math shared state header owned by Workstream A):**
   - Integrate state timer (`draw`, `holster`, `reload`), `adsBlend` (critically damped `τ ≈ 0.055 s`, ~`180 ms` to 95%), `sprintBlend`, `obstructionBlend` (from `0.20–0.62 m` forward clearance ray), `triggerPull`, `slideTravel` (`0..20 mm` blowback or `10 mm` empty lock), and `capacitorCharge` (`0..1`).
   - Step 6-DOF spring-damper recoil `(pos, rot)` with exact semi-implicit / analytical damped-oscillator update (`dt <= 0.1` substepped at `<= 1/120 s` for framerate independence) + mouse-inertia sway + `Walker::Gait()` figure-eight bob + subtle breathing wave.
   - Apply bounded camera micro-recoil pitch/yaw impulse and recovery to `mCamForward` (without moving collision capsule or horizon up-vector).
   - Output `mWeaponFovOffset = -9.0 * adsBlend` into `ViewFov()`.
2. **Compute desired pistol frame in eye space:**
   - **Hip ready anchor (eye space, metres, +X right, +Y up, +Z forward):** Grip reference around `(+0.135, -0.145, +0.345)`, pistol body spanning `z ∈ [0.32, 0.52] m`, canted slightly inward (`~4°` yaw) so sights point toward convergence (`~25 m`).
   - **ADS anchor (computed analytically from weapon sockets):** Translate and rotate the weapon so the midpoint of `sight_rear` aligns on the camera optical axis `(0, 0, +0.34 m)` with `sight_rear → sight_front` parallel to `+Z` (camera forward), keeping the rear slide at `~0.31 m` from the eye (`> 0.27 m` even at peak recoil kickback).
   - **Draw / Holster trajectory:** Right-thigh holster socket in actor pelvis space `(-0.18, -0.06, +0.05)` blends smoothly (`t ∈ [0.28, 1.0]`) into eye-space ready pose while `leftHandWeight` engages over `t ∈ [0.45, 0.92]`.
   - **Reload choreography (procedural two-hand):** Weapon cants `~35°` roll / `~18°` pitch up-left; left hand detaches from `grip_left`, drops toward belt/chest pouch (`t ∈ [0.15, 0.50]`), inserts fresh EM cell into grip base (`t ∈ [0.55, 0.78]`), and re-establishes two-handed grip (`t ∈ [0.80, 1.0]`) as the shroud snaps closed.
3. **Solve `Characters::PosePlayer` with weapon rig (`CharacterPlayer.cpp` + `CharacterWeapon.cpp`):**
   - Advance standing `stance` pullback (`0.135 → 0.080 m` by `equipWeight`), then run `BlendingJob` + `ForwardKinematics`.
   - Distribute camera pitch (`clamp(pitch, -1.13, +1.13) rad`) + `+6°` athletic lean + residual yaw across `pilotSpine[0..2]` (`Spine/Spine1/Spine2`) and protract `LeftShoulder`/`RightShoulder` (`10°–16°`).
   - Run existing standing leg IK (`solveLegs()`), refreshing shoulder positions.
   - Convert desired weapon transform from eye space into actor space; compute right-wrist target from `weaponTransform * grip_right` via calibrated `WeaponGripFit` (reusing `ContactFit` palm basis); solve right `BodyChain` IK (`RightArm → RightForeArm → RightHand`) with outward-downward elbow pole (`{-0.55, -0.65, -0.40}` in actor space) and restore right wrist orientation (`arm.Orient`).
   - Run `ForwardKinematics`, **read back actual achieved `RightHand` model matrix**, and recompute final locked `weaponModelMatrix` from the achieved palm (`RightHand * inv(grip_right)`) when `equipWeight > 0.28`—guaranteeing **zero palm-to-grip detachment** at every pitch, crouch, or stride!
   - Compute left-wrist target from `weaponModelMatrix * grip_left` (or reload/holster trajectory); solve left `BodyChain` IK (`LeftArm → LeftForeArm → LeftHand`) with pole `{+0.55, -0.65, -0.35}` and restore left wrist orientation.
   - Apply **50% swing-twist roll** from `LeftHand`/`RightHand` local rotation onto `LeftForeArmTwist`/`RightForeArmTwist` (eliminating sleeve-cuff twist pinch).
   - Apply per-digit `WeaponFingerPose` curls (right index straight along frame in `Ready`/`Aiming`, curling onto trigger proportionally to `triggerPull` in `Firing`; right thumb high along slide shelf; left palm cupped around right fingers with thumbs-forward grip).
   - Final `ForwardKinematics`, upload skinning palettes (`UploadPose`), publish face-local `weaponWorldMatrix`, `charGrips[0..3]` (pistol grip + slide capsules), and `charFingers[40]`.
4. **Render (`D3DApp::Draw`):**
   - `mCharacters.Skin(cmd)` → `mCharacters.DrawShadows(cmd)` (+ `mWeapon.DrawShadows(cmd, mCharacters.Shadow())` inside the same DSV pass before barrier).
   - Scene opaque pass → `mCharacters.Draw(...)` → `mWeapon.Draw(...)` (bound to `charRtvs` = HDR + SunPart + Velocity, sampling `mCharacters.FrameCbv()` for `charFingers[40]` contact occlusion, `charShadowMap`, `cityShadowMap`, `shipShadowMap`, and `b0` `emLightPos/Color[2]`).
   - Ballistic tracer, ionized muzzle micro-arc, and impact sparks render across `mComposite` (soft puffs/vapor before `mGlare`) and `mShip.OverlayTarget()` (crisp post-TAA tracer needles and muzzle micro-arcs, per `#146`).

### Proposed Stage 2 file ownership split (zero collisions)

To allow parallel Stage 2 workers with zero overlapping edits, partition ownership strictly across four workstreams:

| Workstream | Owner scope | Exclusive new files | Scoped edits to existing files |
| --- | --- | --- | --- |
| **A · Rig & State** | Single shared pure-math weapon state machine (`EmPistolState.h`), 6-DOF spring recoil/sway/ADS math, `crew_lead` spine/clavicle/arm IK, forearm twist, 30-joint pistol finger poses, hand capsule occlusion hook | `MyPlanetEngine/EmPistolState.h`, `MyPlanetEngine/CharacterWeapon.cpp`, `tools/weapons/check_weapon_rig.py` | `PlayerBody.h`, `CharactersInternal.h`, `CharacterPlayer.cpp`, `Characters.h`, `Characters.cpp`, `Characters.hlsli`, `CharacterPixel.hlsl` |
| **B · Asset & Renderer** | CAD-precision Blender generator, cooked weapon binary + 2K PBR maps, articulated DX12 weapon renderer (`frame`, `slide`, `trigger`, `coil_glow`, `charge_led`), shadow + MRT velocity shaders | `tools/weapons/build_em_pistol.py`, `MyPlanetEngine/Weapon.h`, `MyPlanetEngine/Weapon.cpp`, `MyPlanetEngine/Weapon.hlsli`, `MyPlanetEngine/WeaponVertex.hlsl`, `MyPlanetEngine/WeaponPixel.hlsl`, `MyPlanetEngine/WeaponShadow.hlsl` | None (self-contained module exposing `Initialize`, `Update`, `DrawShadows`, `Draw`, `Sockets`) |
| **C · Ballistics, VFX & Audio** | Stepped kinetic slug raycast (terrain/city/ship/cabin + async GPU ray), muzzle obstruction probe, muzzle micro-arc + tracer + material impacts, shared `EmLight.hlsli`, procedural EM gunshot/foley WAV generator & XAudio2 cues (aligned with `#146`) | `MyPlanetEngine/EmBallistics.h`, `MyPlanetEngine/EmBallistics.cpp`, `MyPlanetEngine/EmBallisticRay.hlsl`, `MyPlanetEngine/EmVfx.h`, `MyPlanetEngine/EmVfx.cpp`, `MyPlanetEngine/EmVfx.hlsli`, `MyPlanetEngine/EmVfxVS.hlsl`, `MyPlanetEngine/EmVfxPS.hlsl`, `MyPlanetEngine/EmLight.hlsli`, `tools/audio/synth_em_pistol.py`, `assets/audio/weapon/*.wav` | `Audio.h`, `WorldAudio.h`, `WorldAudio.cpp`, `City.h`, `City.cpp` (`City::Raycast`) |
| **D · Integration & QA** | `D3DApp` input wiring, FOV ADS offset, camera recoil, frame orchestration, `FrameConstants` (`b0`) `+64 B` dynamic lights + 1-line `EmDynamicLight` shader hooks, descriptor slots (`WeaponSrv`), `.vcxproj` registration, in-flight review route | `tools/tests/<date>-pistolet-em.txt` | `D3DApp.h`, `D3DApp.cpp`, `D3DAppWalk.cpp`, `D3DAppShip.cpp`, `D3DAppCity.cpp`, `D3DAppCabin.cpp`, `Planet.hlsli`, `CityPixel.hlsl`, `ShipPixel.hlsl`, `PixelShader.hlsl`, `AirlessPixel.hlsl`, `MyPlanetEngine.vcxproj`, `MyPlanetEngine.vcxproj.filters`, `docs/README.md` |

### Shared interface contracts between workstreams

- **Weapon-local axes (`B ↔ A`):** Metric metres, `+Z` toward muzzle, `+Y` up toward sights, `+X` left (identical to `crew_lead` actor axes). Named socket transforms exported by `Weapon::Sockets()`: `grip_right`, `grip_left`, `muzzle`, `sight_rear`, `sight_front`, plus two occlusion capsules (`gripCapsule[2]`, `slideCapsule[2]`) in weapon-local metres.
- **Per-frame render packet (`A/D → B/C`):** `WeaponRenderFrame` carries `currWorld` / `prevClip` for `frame`, `slide`, and `trigger`, `muzzleWorldPos`, `muzzleDir`, `chargeFraction` (`0..1`), `roundsRemaining` (`0..12`), `coilHeat` (`0..1`), and `muzzleFlashIntensity` (`0..1`).
- **Automated headless verification before user flight test:** Extend the `check_v9_station.py` / `check_v9_posture.py` pattern into `tools/weapons/check_weapon_rig.py`: sweep standing/crouching × pitch `[-65°, +65°]` × `{Holstered, Drawing, Ready, ADS, RecoilPeak, Reloading}` at 21:9 and 16:9 (`60°` and `51°` vFOV), asserting zero near-plane (`50 mm`) crossings, arm extension `< 97%`, right/left palm contact error `< 1 mm`, iron-sight optical-axis error `< 0.25 mrad` in ADS, and zero finger-grip interpenetration.
