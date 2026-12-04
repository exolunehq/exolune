# Proximity objects

**Placement and support**

- The GPU places loose stones, grass clumps and deadwood on a planet-fixed grid. Each size class has a deterministic seed, so returning to a patch gives the same anchors and shape variants.
- Candidates sample terrain elevation, the local water level and the slope at their foot. Occupied city and spaceport ground is excluded. Burial depends on the object, slope and rendered ground. Bedrock, ledges and cliff faces belong to the terrain mesh. [Terrain geometry](geometrie.md)
- The airless surface uses the stone family. On Exolune, soil, climate, riverbanks, tree cover and patch density select the local mix. [Placement shader](../MyPlanetEngine/ObjectPlacement.hlsl)

**Habitats**

- **Stones.** Dry bare ground, scree and slopes concentrate loose fragments. Uphill cliffs supply talus. Alpine blocks can protrude through snow. Riverbanks and shores favour rounded cobbles. Damp woodland admits sparse, partly buried stones. Fractured and rounded shapes share the regional bedrock colour and darken near water.
- **Grass and undergrowth.** Sixteen variants of 64 interlocking 4-segment Bezier blades form meadow swards, riverbank reeds, alpine or dry tussocks, woodland ferns and sedges, flower-flecked warm clearings, and boreal floor cover. Vertex view-dependent broadening prevents edge-on disappearance and mid-range sub-pixel shimmer. Clumps use the local ground colour, per-blade straw variation, mid-rib shading, and shared travelling wind waves. Finer litter beneath the canopy is a ground texture. [Ground materials](spec-texturage-universel.md)
- **Deadwood.** Sheltered wooded soils support curved fluted fallen nurse logs with jagged splintered ends and recessed hollows, buttressed shattered hollow stumps, and tapered forked branches (8 variants, 960 vertices each). Riverbanks and beaches collect weathered driftwood. Shading combines multi-scale domain-warped fissured bark, concentric end-grain growth rings, and crevice-hugging 3-octave woodland moss. Slope and snow limit the eligible area. [Deadwood shapes](../MyPlanetEngine/DeadwoodShapes.cpp)

**Visibility in flight**

- The grass review route switches between tufted and distributed roots in flight. Both use the same indirect draw and the same 448 triangles per accepted batch. The terrain supports small groups of four in suitable meadow habitat. [Grass prototype](recherche-prairies.md#in-engine-comparison)
- The altitude route compares the distributed roots with paired grass leaves and a terrain material that takes over unresolved cover. The terrain and the visible leaves share pigment and broad variations. F12 switches in place. [Altitude route](../tools/tests/2026-12-03-prairies-altitude.txt)

- Projected width and terrain mesh spacing both control visibility. Stones and wood fade across 6–9 screen pixels, and grass across 2.6–6.0 pixels. Stones and wood also fade as mesh spacing grows from 1 to 1.5 times their width. For grass the corresponding range is 2.4 to 4.5 times the clump width. [Placement settings](../MyPlanetEngine/PlanetSettings.hlsli)
- Stones and wood shrink around their anchors. Grass blades lower into the ground while retaining most of the clump's width and smoothly converging their shading to the terrain colour with distance. Size-dependent distance limits reach at most 84 m for grass and 95 m for wood. [Object vertex shader](../MyPlanetEngine/ObjectVertex.hlsl)
- Review the ground from the tropical clearing, temperate forest, riverbank and beach, then climb above the same patches to inspect the transition to ground shading. [Flight route](../tools/tests/2026-11-29-rendu-planete.txt)

The initial placement trials, measurements and reference photos are in the [experiment history](log/spec-objets-proximite-historique.md).
