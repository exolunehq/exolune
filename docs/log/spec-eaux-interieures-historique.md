# Inland water rendering history

**2026-11-29 · Extrapolating the last visible bank**

- Three screen-edge samples estimated the colour and height of the last visible bank. Angular and height limits removed a dark streak at a flat lake.
- The forest reflection still ended at the right edge of the river view at −6.299561°, 125.335448°. The camera frame contained too few samples of the trees beyond it. The current renderer draws those trees into an extended view. [Current water optics](../spec-eaux-interieures.md)

**2026-11-29 · Shallow bed and foam**

- At the 0.34 m shoal, the foam diagnostic placed the brightest patches over visible stones. A calculation based on the downstream fall of the water surface removed these opaque patches.
- Measuring that fall between neighbouring pixels left a two-pixel grain near the bank. Measuring relative stage across the native terrain removed the grain in the same camera view. [Shoal flight view](../../tools/tests/2026-11-29-eau-riviere.txt)

**2026-11-29 · Stationary forest reflection**

- Three screenshots at −6.298899°, 125.335559° align on the trees after correcting the desktop window offsets. The narrow band immediately below the bank changes between views.
- With the water clock held still, the old reflection still varied on the foliage sampling sequence. With the reflection disabled, a second jump remained at the 16 s crossover of the coarse wave field.
- Native captures used 1280 × 720 pixels and a fixed camera at 40 frames/s. The measurement follows 505 columns from 2 to 13 pixels below the waterline. With water frozen, the median frame-to-frame mean absolute luminance difference fell from 2.46 to 0.19 on the 8-bit scale over 32 frames.
- A 58-frame sequence starting at 15.3 s crossed the 16 s wrap. The largest mean change in that band fell from 5.40 to 0.35. [Stationary flight view](../../tools/tests/2026-11-29-eau-riviere.txt)
