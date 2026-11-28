// A moon's relief for the offline city planner, in the city probe's CITYGRD1 layout (D3DAppCity.cpp, layout.Terrain).
// The same AirlessField.hlsli that the terrain mesh, contact and walking compile, sampled on the tangent plane at the
// anchor: a point east*x + north*y off the anchor stands on the ground below it, as on Exolune (CityGround.hlsl).
// Usage: moon_probe <moon 1-3> <latitude> <longitude> <odd side 3-1025> <cell metres> <out.bin>
#include "../../MyPlanetEngine/AirlessTerrain.h"
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <vector>
using namespace Airless;
int main(int argc,char** argv) {
    if(argc!=7){std::fprintf(stderr,"moon_probe <moon 1-3> <latitude> <longitude> <odd side> <cell m> <out.bin>\n");return 2;}
    const int moon=std::atoi(argv[1]);const double lat=std::atof(argv[2]),lon=std::atof(argv[3]),cell=std::atof(argv[5]);
    const uint32_t side=uint32_t(std::atoi(argv[4]));
    if(moon<1||moon>3||!(side&1)||side<3||side>1025||!(cell>=.25&&cell<=40)||std::abs(lat)>89.9||std::abs(lon)>180)
        {std::fprintf(stderr,"bad request\n");return 2;}
    const Surface body=MoonSurface(unsigned(moon-1));
    const double a=lat*3.14159265358979323846/180,b=lon*3.14159265358979323846/180;
    // LatLonToDir (D3DApp.h): y towards the north.
    const Vec up={std::cos(a)*std::cos(b),std::sin(a),std::cos(a)*std::sin(b)},east={-std::sin(b),0,std::cos(b)};
    const Vec north={-std::sin(a)*std::cos(b),std::cos(a),-std::sin(a)*std::sin(b)};
    std::vector<float> heights(size_t(side)*side);
    for(uint32_t j=0;j<side;++j)for(uint32_t i=0;i<side;++i) {
        const double x=(int(i)-int(side/2))*cell,y=(int(j)-int(side/2))*cell;
        heights[size_t(j)*side+i]=float(body.Height(up*body.radius+east*x+north*y,.25));
    }
    std::ofstream out(argv[6],std::ios::binary);
    out.write("CITYGRD1",8);out.write(reinterpret_cast<const char*>(&side),4);
    out.write(reinterpret_cast<const char*>(&body.seed),4);
    for(double v:{lat,lon,cell})out.write(reinterpret_cast<const char*>(&v),8);
    out.write(reinterpret_cast<const char*>(heights.data()),std::streamsize(heights.size()*4));
    return out?0:1;
}
