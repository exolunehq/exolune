#pragma once
#include <vector>

// The flower-free silhouette of the installed mesh, in the same linear premultiplied planes as its cooked impostor.
struct FlowerRosette {
    std::vector<float> surface,light;
};
FlowerRosette BakeFlowerRosette(const unsigned char* vertices,unsigned vertexCount,const unsigned char* indices,unsigned indexCount,
                               const unsigned char* atlas,unsigned atlasWidth,unsigned atlasHeight,unsigned materials,
                               const unsigned char* vertexLight,unsigned azimuths,unsigned elevations,unsigned width,unsigned height,float radius);
