#include "TerrainCorniceRange.h"

// A shared vertex always requests the same refinement, including the face/ring
// join and both sides of a contour draw. Smaller cells already carry the beds.
float CorniceRefinement(PSInput v)
{
    return smoothstep(0.0, 0.4, v.cornice.x) * smoothstep(CORNICE_FIRST_CELL, 0.60, v.cellSize)
         * (1.0 - smoothstep(1.12, CORNICE_LAST_CELL, v.cellSize));
}

struct CorniceFactors
{
    float edge[3] : SV_TessFactor;
    float inside  : SV_InsideTessFactor;
};
