# Shores: the sea of the weather and the surf

**Status, 2026-12-30:** built and seen in captures. Flight review pending: [route](../tools/tests/2026-12-30-rivages.txt). Lakes and rivers keep their earlier water.

## **Sea state**

- **Source.** [`SeaState.h`](../MyPlanetEngine/SeaState.h) adds the depressions' wind to the climate's, then raises the wind sea over the open water upwind (JONSWAP growth) and adds the swell.
- **Shared wind.** Vegetation, flight, sounds and lakes read the same storm wind through `ClimateWindAt`.
- **Foam.** The compression at which crests whiten rises with the wind. Old foam lies in rows 2 to 10 m apart along the wind.
- **Check.** `tools/tests/check_sea_state.cpp`, no Direct3D.
- **Gap.** Beyond a pixel of 4 m, the far sea still reads the climate's mean wind.

## **Surf**

- **Method.** Shallow-water equations on the real relief, in a window of 512 x 512 cells of 1 m that follows the camera ([`Surf.h`](../MyPlanetEngine/Surf.h), `Surf*.hlsl`). Fixed step of 1/60 s, three at most per frame. The picture falls between the last two steps, so the water moves on every frame at any rate.
- **Input.** The two longest FFT cascades, imposed past the breaking depth and along the window's border.
- **Shore types.** No type is declared. The bed decides: a sand slope spreads the wave, rock stops it. A bed steeper than sand holds sends water up where the flow strikes it.
- **Spray.** Drops leave the struck cells, then drift with the weather's wind. `SURF_JET` scales the throw, by eye: a 1 m cell averages the jet.
- **Picture.** The vertex shaders take the height, the pixel shader the water's edge, foam and wet film, through a cubic B-spline. Past its edge the surface runs on, level, and the ground draws the edge. The window fades between 200 and 240 m.
- **Foot of a wall.** A steep facet near the sea is rock, as drawn and at the height drawn (`shoreWall`, `PixelShader.hlsl`). The smooth field put wet sand on every other cell of a far cliff: a row of white teeth. Seen from the side, gentler banks take their drawn height too (`shoreDrawn`). The vertices' elevation will not do: on a triangle from the sea to a bank it counts from the sea bed.
- **Rocky shores.** A steep shore meets the sea by a [rock step](geometrie.md), bare up to a ragged edge, with plants set back.
  - Placed rocks of 1 m or more raise the bed from their drawn vertices ([`SurfRocks.hlsl`](../MyPlanetEngine/SurfRocks.hlsl)). Waves break on them and run off.
  - A triangle from the sea up a bank hangs over both. The view ray runs on to the water or the bed (`shoreBehind`, `PixelShader.hlsl`), and the edge shows no teeth.
  - Gaps: the nearest arc of the route's dry coast is still too regular, and the rock's texture stretches on some steep flanks. Far beaches keep a notched rim of one or two pixels.
- **Water's edge.** No line parts the sea from its ground (`PixelShader.hlsl`).
  - Under `SHORE_VEIL_DEPTH`, 0.12 m, clear water fades into its wet bed. Its foam stays opaque.
  - The film the swash leaves dries over some metres, in tongues. The bed's centimetres give the edge its lobes.
  - The swash eats the snow down to a dark shingle, up to about 0.42 of the sea's height, along a ragged line.
  - The strip near the water's height, 0.5 m and a quarter of the sea's height, is shaded every frame.
  - The edge and the foam's web are antialiased by their own slope across the pixel, the surf's rise included.
- **Bursts.** Struck rock throws water as 262,144 shares of drops ([`SurfSpray.hlsl`](../MyPlanetEngine/SurfSpray.hlsl)). No sprite.
  - Neighbouring drops leave with like speeds, from noise 0.25 to 4 m wide that lives 0.2 s. Their paths fold into sheets and threads.
  - The throw rises about 2.7 times the sea's height at most. Rock stops a drop: it falls back down the face, and is never set on top.
  - [`SurfSplat.hlsl`](../MyPlanetEngine/SurfSplat.hlsl) adds each drop's cover to the pixels it crosses during the shutter. Order does not matter. A drop shows 12 mm wide at most.
  - Mist goes to blocks of 4, 16 or 64 pixels, as wide as the gap between its shares. It reads as a veil at any distance, never as grains.
  - [`SurfSprayPS.hlsl`](../MyPlanetEngine/SurfSprayPS.hlsl) turns the sum into opacity and shades it by the water that lies towards the sun on the screen.
  - Reference: a filmed swell on a Californian cliff. The burst is one soft mass with threads, then a mist that drifts.
- **Foam's web.** [`SurfFoam.hlsli`](../MyPlanetEngine/SurfFoam.hlsli) draws holes of 4, 1 and 0.5 m with torn threads. Its lattice repeats with the window only, 512 m.
  - The water carries it. Two webs start afresh in turn every 4 s, so that shear never draws one out into lines.
  - `python tools/tests/check_surf_foam.py` checks that the web covers the share of foam asked for.
- **Uneven shore.** The bed's friction varies over 4 and 16 m, so the swash climbs in tongues. Eddies stir the foam behind a crest.
- **Limits.** The surf stops above 600 m or faster than 16 m per frame. A height field cannot curl: no tube. The camera and the ship do not feel the surf's height, only the FFT's.
- **Cost, single readings on an RTX 4070 Ti at 1280 x 720.** The FFT and surf together take 0.21 to 0.27 ms near a shore, against 0.14 to 0.24 ms offshore. Not a benchmark; the pixel and spray costs are not separated.

## **Next**

- Lakes, then rivers.
- A curling lip on near waves, to decide after the flight review.
