// The crew rover uses the same local datum and wheel stations as lunar_rover
// in tools/city/build_lunar_colony_infra.py. Rigid parts use rest coordinates.
// Metres, +X forward, +Y port, +Z up. All colours are linear.
#pragma once
#include "RoverDynamics.h"
#include "RoverMeshLayout.h"
#include <cstdint>
#include <initializer_list>
#include <utility>
#include <vector>

namespace RoverMesh {
enum Part : uint32_t { Body, FirstWheel, FirstHub = 7, Steering = 13, Door = 14, Steps = 15, MidStep, LowStep, UpperArm, LowerArm,
    FirstBarrel, FirstRod=FirstBarrel+6, PartCount=FirstRod+6 };
enum Role : uint32_t { Paint, Glass, Speed, Navigation, Attitude, Tire, Fabric };

struct Vertex {
    float pos[3], normal[3], color[3];
    float roughness, metallic, emission, uv[2];
    uint32_t part, role;
};
static_assert(sizeof(Vertex) == 64, "Rover vertex format");
struct Mesh {
    std::vector<Vertex> vertices;
    std::vector<uint32_t> indices;
    uint32_t opaqueCount = 0; // glass follows the opaque indices
};

namespace Detail {
constexpr double Tau = 6.283185307179586;
struct V {
    double x,y,z;
    V operator+(V v) const { return {x+v.x,y+v.y,z+v.z}; }
    V operator-(V v) const { return {x-v.x,y-v.y,z-v.z}; }
    constexpr V operator-() const { return {-x,-y,-z}; }
    V operator*(double k) const { return {x*k,y*k,z*k}; }
};
constexpr V X{1,0,0}, Y{0,1,0}, Z{0,0,1};
inline V point(const float (&v)[3]) { return {v[0],v[1],v[2]}; }
inline V cross(V a,V b) {
    return {a.y*b.z-a.z*b.y, a.z*b.x-a.x*b.z, a.x*b.y-a.y*b.x};
}
inline double norm(V a) { return std::sqrt(a.x*a.x+a.y*a.y+a.z*a.z); }
inline V unit(V a) { return a*(1./norm(a)); }
struct Frame {
    V x,y,z;
    V radial(double angle) const { return x*std::cos(angle)+y*std::sin(angle); }
};
constexpr Frame Local{X,Y,Z};
inline Frame around(V axis) {
    V w=unit(axis);
    V u=unit(cross(std::abs(w.z)<.95 ? Z : X,w));
    return {u,cross(w,u),w};
}

struct Finish {
    V rgb;
    double roughness,metallic,emission=0;
    Role role=Paint;
};
constexpr Finish ceramic{{.625,.671,.682},.39,.14};
constexpr Finish pearl{{.802,.831,.815},.33,.08};
constexpr Finish grey{{.266,.326,.357},.47,.36};
constexpr Finish metal{{.534,.588,.61},.31,.82};
constexpr Finish steel{{.194,.229,.253},.36,.74};
constexpr Finish dark{{.042,.061,.079},.42,.55};
constexpr Finish seal{{.013,.018,.024},.75,.04};
constexpr Finish ochre{{.94,.338,.036},.42,.18};
constexpr Finish gold{{.776,.411,.059},.38,.79};
constexpr Finish teal{{.019,.219,.254},.36,.21};
constexpr Finish tyre{{.055,.065,.074},.65,.29,0,Tire};
constexpr Finish grip{{.045,.056,.065},.76,.04,0,Fabric};
constexpr Finish fabric{{.105,.181,.212},.85,.03,0,Fabric};
// Linear equivalents of the NAV finishes in navette_aaa/materials.py.
constexpr Finish enamel{{.78741,.76777,.71057},.24,0};
constexpr Finish belly{{.60383,.58702,.52252},.30,0};
constexpr Finish lagoon{{.00271,.05497,.07829},.22,0};
constexpr Finish titanium{{.14732,.15487,.17064},.32,.90};
constexpr Finish blade{{.01002,.01165,.01341},.34,.85};
constexpr Finish amberTrim{{.84809,.18782,.00598},.28,0,.60};
constexpr Finish glass{{.01533,.05088,.06848},.02,0,0,Glass};
constexpr Finish ice{{.22,.84,1},.23,.12,1.35};
constexpr Finish amber{{1,.286,.018},.29,.21,1.23};
constexpr Finish red{{1,.035,.01},.32,.19,1.25};
constexpr Finish headlight{{1,.922,.765},.24,.16,3.2};
constexpr Finish legend{{.68,.78,.79},.51,.05,.22};

constexpr Finish gasket{{.014,.021,.027},.37,.32};
constexpr Finish hide{{.897,.325,.013},.56,.02,0,Fabric};
constexpr Finish caramel{{.312,.085,.003},.62,.02,0,Fabric};

struct Builder {
    Mesh mesh;
    uint32_t part=Body;
    const unsigned lod;
    explicit Builder(unsigned level) : lod(level) {}

    uint32_t vertex(V p,V n,Finish m,float u=0,float v=0) {
        const auto i=uint32_t(mesh.vertices.size());
        mesh.vertices.push_back({{float(p.x),float(p.y),float(p.z)},
            {float(n.x),float(n.y),float(n.z)},
            {float(m.rgb.x),float(m.rgb.y),float(m.rgb.z)},
            float(m.roughness),float(m.metallic),float(m.emission),{u,v},part,m.role});
        return i;
    }
    void face(uint32_t a,uint32_t b,uint32_t c,uint32_t d) {
        mesh.indices.insert(mesh.indices.end(),{a,b,c,a,c,d});
    }
    void quad(V a,V b,V c,V d,Finish m) {
        const V n=unit(cross(b-a,d-a));
        const auto i=vertex(a,n,m,0,0);
        vertex(b,n,m,1,0); vertex(c,n,m,1,1); vertex(d,n,m,0,1);
        face(i,i+1,i+2,i+3);
    }
    // A flat print, lens or display with a known top edge. Looking at the
    // board from outside, +x is right and +y is up. UV origin is top left.
    void panel(V centre,Frame f,double width,double height,Finish m) {
        V u=f.x*(width*.5),v=f.y*(height*.5);
        const auto i=vertex(centre-u+v,f.z,m,0,0);
        vertex(centre+u+v,f.z,m,1,0);
        vertex(centre+u-v,f.z,m,1,1);
        vertex(centre-u-v,f.z,m,0,1);
        face(i,i+3,i+2,i+1);
    }
    using Ring=std::array<V,8>;
    // Press-formed octagonal sections. Each pair can have a different
    // rake or cross-section, e.g. the pressure shell and nose fairing.
    static Ring section(V p,Frame f,double w,double h,double bevel) {
        const V u=f.x*(w*.5),v=f.y*(h*.5),a=f.x*bevel,b=f.y*bevel;
        return {p-u-v+a,p+u-v-a,p+u-v+b,p+u+v-b,
                p+u+v-a,p-u+v+a,p-u+v-b,p-u-v+b};
    }
    void cap(const Ring& r,Finish m,bool top) {
        V n=unit(cross(r[1]-r[0],r[7]-r[0]));
        auto i=uint32_t(mesh.vertices.size());
        for(V p:r) vertex(p,top?n:-n,m);
        for(unsigned j=1;j<7;++j) {
            if(top) mesh.indices.insert(mesh.indices.end(),{i,i+j,i+j+1});
            else mesh.indices.insert(mesh.indices.end(),{i,i+j+1,i+j});
        }
    }
    void join(const Ring& a,const Ring& b,Finish m) {
        for(int i=0;i<8;i++){
            int next=(i+1)%8;
            quad(a[i],a[next],b[next],b[i],m);
        }
    }
    void casing(V p,V size,Finish m,double bevel=0,Frame f=Local) {
        V half=f.z*(size.z*.5);
        if(bevel>0 && lod<2) {
            bevel=(std::min)({bevel,.42*size.x,.42*size.y});
            Ring a=section(p-half,f,size.x,size.y,bevel);
            Ring b=section(p+half,f,size.x,size.y,bevel);
            if(lod==0 && bevel>=.014) {
                // A short second chamfer catches light around the cover.
                double shoulder=(std::min)(.4*bevel,.23*size.z);
                Ring outer=section(p+half,f,size.x-2*shoulder,size.y-2*shoulder,bevel-.58*shoulder);
                b=section(p+half-f.z*shoulder,f,size.x,size.y,bevel);
                join(b,outer,m); cap(outer,m,true);
            } else cap(b,m,true);
            cap(a,m,false); join(a,b,m);
            return;
        }
        V u=f.x*(size.x*.5),v=f.y*(size.y*.5);
        for(double sign:{-1.,1.}) {
            V z=half*sign;
            quad(p-u-v*sign+z,p+u-v*sign+z,p+u+v*sign+z,p-u+v*sign+z,m);
            V x=u*sign;
            quad(p+x-v-half*sign,p+x+v-half*sign,p+x+v+half*sign,p+x-v+half*sign,m);
            V y=v*sign;
            quad(p-u*sign+y-half,p-u*sign+y+half,p+u*sign+y+half,p+u*sign+y-half,m);
        }
    }
    // Extrude a rounded panel and roll both rims into its flat faces. The
    // corner radius belongs to the XY profile, the fillet to its two lips.
    // The positions, silhouettes and analytic normals share each arc.
    void rounded(V p,V size,Finish m,double corner,double fillet,Frame f=Local) {
        if(lod>=2 || corner<=0 || fillet<=0) {
            casing(p,size,m,0,f);
            return;
        }
        const double radius=(std::min)({corner,.49*size.x,.49*size.y});
        const double roll=(std::min)({fillet,.9*radius,.49*size.z});
        const int steps=lod==0 ? (radius>=.081?4:radius>=.029?3:2) : 1;
        const int lipSteps=lod==0 && roll>=.005 ? 2:1;
        const uint32_t count=4*(steps+1);
        const uint32_t base=uint32_t(mesh.vertices.size());
        V cornerX=f.x*(size.x*.5-radius),cornerY=f.y*(size.y*.5-radius);
        for(double sign:{-1.,1.}) {
            for(int j=0;j<=lipSteps;j++) {
                double angle=(sign<0?lipSteps-j:j)*(.25*Tau/lipSteps);
                double radial=std::cos(angle),axial=std::sin(angle);
                V centre=p+f.z*(sign*(size.z*.5-roll+roll*axial));
                uint32_t row=uint32_t(mesh.vertices.size());
                for(int k=0;k<4;k++) {
                    V c=centre+cornerX*(k==0||k==3?1.:-1.)+cornerY*(k<2?1.:-1.);
                    for(int i=0;i<=steps;i++) {
                        V r=f.radial((k+double(i)/steps)*Tau*.25);
                        vertex(c+r*(radius-roll+roll*radial),r*radial+f.z*(sign*axial),m);
                    }
                }
                if(row!=base) for(uint32_t i=0;i<count;++i) {
                    uint32_t a=row+i,b=row+(i+1)%count;
                    face(a-count,b-count,b,a);
                }
            }
        }
        uint32_t last=uint32_t(mesh.vertices.size())-count;
        for(uint32_t j=1;j+1<count;j++) {
            mesh.indices.insert(mesh.indices.end(),{base,base+j+1,base+j,last,last+j,last+j+1});
        }
    }

    void rail(V a,V b,double width,double height,Finish m,double bevel=0) {
        casing((a+b)*.5,{width,height,norm(b-a)},m,bevel,around(b-a));
    }
    void extrusion(V a,V b,double width,double height,Finish m,double corner) {
        rounded((a+b)*.5,{width,height,norm(b-a)},m,corner,.004,around(b-a));
    }

    // Turn a profile around the local z axis. Hard edges across profile
    // changes and smooth angular normals represent machined surfaces.
    struct Station { double radius,depth; };
    void turn(V centre,Frame f,Finish m,int sides,std::initializer_list<Station> profile) {
        auto a=profile.begin();
        for(auto b=a+1;b!=profile.end();a=b++) {
            double dh=b->depth-a->depth,dr=b->radius-a->radius;
            const double scale=1./std::sqrt(dh*dh+dr*dr);
            const auto start=uint32_t(mesh.vertices.size());
            for(int i=0;i<sides;i++) {
                V r=f.radial(Tau*i/sides);
                V n=(r*dh-f.z*dr)*scale;
                vertex(centre+r*a->radius+f.z*a->depth,n,m);
                vertex(centre+r*b->radius+f.z*b->depth,n,m);
            }
            for(int i=0;i<sides;i++) {
                uint32_t k=start+2*i,j=start+2*((i+1)%sides);
                if(a->radius>0) mesh.indices.insert(mesh.indices.end(),{k,j,j+1});
                if(b->radius>0) mesh.indices.insert(mesh.indices.end(),{k,j+1,k+1});
            }
        }
    }
    void cylinder(V a,V b,double radius,Finish m,int sides=8) {
        const double length=norm(b-a);
        turn(a,around(b-a),m,sides,{{0,0},{radius,0},{radius,length},{0,length}});
    }
    void screw(V seat,V axis,double radius) {
        if(lod==0) cylinder(seat,seat+axis*(.42*radius),radius,metal,6);
    }
    // A closed section swept through a circular bend, including grip covers.
    void tubeArc(V p,Frame f,double radius,double thickness,double from,double to,
                 int steps,int sides,Finish m) {
        const auto base=uint32_t(mesh.vertices.size());
        for(int i=0;i<=steps;i++){
            V r=f.radial(from+(to-from)*i/steps);
            for(int j=0;j<sides;j++){
                double a=Tau*j/sides;
                V n=r*std::cos(a)+f.z*std::sin(a);
                vertex(p+r*radius+n*thickness,n,m);
                if(i>0) {
                    const auto k=base+i*sides+j,t=base+i*sides+(j+1)%sides;
                    face(k-sides,k,t,t-sides);
                }
            }
        }
    }

    void wheel(V hub,double side) {
        const Frame axle{X,Z*(-side),Y*side};
        const int steps=lod==0?40:lod==1?24:lod==2?16:12;
        constexpr double radius=RoverDynamics::WheelRadius;
        if(lod>=2) {
            turn(hub,axle,tyre,steps,{{0,-.214},{.52,-.214},{radius,-.157},
                                     {radius,.157},{.52,.214},{.325,.214},{.325,.16},{0,.16}});
            turn(hub,axle,metal,steps,{{.294,.16},{.294,.183},{.139,.183},{.139,.228},{0,.228}});
            return;
        }

        // Flexible carcass with recessed rim, bead seats and narrow wear rings.
        turn(hub,axle,tyre,steps,{{.303,-.19},{.404,-.222},{.479,-.224},
             {.516,-.196},{radius-.013,-.118},{radius-.013,.118},{.516,.196},
             {.479,.224},{.40,.226},{.349,.214},{.334,.196}});
        const int rim=lod==0?32:16,core=lod==0?20:12;
        turn(hub,axle,dark,rim,{{0,-.19},{.308,-.19},{.326,-.172},
             {.326,.095},{.322,.112},{.16,.112},{0,.112}});
        turn(hub,axle,titanium,rim,{{.341,.182},{.341,.207},{.333,.218},
             {.307,.218},{.301,.21},{.301,.108}});
        turn(hub,axle,steel,core,{{.09,.109},{.13,.124},{.14,.176},
             {.14,.219},{.116,.236},{0,.236}});
        turn(hub,axle,gold,core,{{.147,.175},{.148,.201},{.138,.205}});
        turn(hub,axle,dark,core,{{.089,.234},{.085,.24},{0,.24}});
        if(!lod) {
            turn(hub,axle,steel,steps,{{.483,.219},{.482,.225},{.475,.229},{.467,.222}});
            turn(hub,axle,seal,steps,{{.403,.225},{.399,.232},{.392,.232},{.389,.223}});
            turn(hub,axle,gold,rim,{{.282,.11},{.276,.123},{.257,.122},{.249,.108}});
            turn(hub,axle,gold,rim,{{.091,.232},{.087,.238},{.08,.239},{.076,.234}});
            turn(hub,axle,seal,rim,{{.166,.109},{.176,.118},{.171,.119},{.167,.109}});
        }

        for(int i=0;i<8;i++) {
            V radial=axle.radial(Tau*i/8),tangent=cross(axle.z,radial);
            Frame spoke{radial,tangent,axle.z};
            casing(hub+radial*.222+axle.z*.152,{.182,.056,.062},steel,.013,spoke);
            casing(hub+radial*.219+axle.z*.185,{.175,.032,.017},titanium,.012,spoke);
            screw(hub+radial*.106+axle.z*.236,axle.z,.009);
            screw(hub+radial*.319+axle.z*.218,axle.z,.008);
            if(!lod) {
                for(double t:{-.014,.014}) panel(hub+radial*.439+axle.z*.227+tangent*t,
                    spoke,.034,.012,i==0?ochre:steel);
            }
        }

        // Opposed chevrons. Each shoe follows the shoulders of the carcass
        // down to the sidewall. The centre crown defines the rolling radius.
        const int shoes=lod==0?32:20;
        for(int i=0;i<shoes;i++) {
            double phase=Tau*i/shoes;
            V radial=axle.radial(phase);
            if(lod==1) {
                casing(hub+radial*(radius-.0205),{.043,.362,.04},steel,0,
                       {cross(axle.z,radial),axle.z,radial});
                continue;
            }
            const double width=.054;
            for(double s:{-1.,1.}) {
                auto point=[&](double a,double r,double t) {
                    return hub+axle.radial(phase+(t-a)*side)*r+axle.z*(s*a*1.83);
                };
                // On both halves the tip points in the direction of travel.
                // Tangential parameter and axial parameter orient the tread.
                auto band=[&](double a,double b,double r0,double r1,bool end) {
                    V left0=point(a,r0,-width),right0=point(a,r0,width);
                    V left1=point(b,r1,-width),right1=point(b,r1,width);
                    if(s*side<0) { std::swap(left0,right0); std::swap(left1,right1); }
                    V n0=unit(left0-hub-axle.z*(a*s*1.83));
                    V n1=unit(left1-hub-axle.z*(b*s*1.83));
                    quad(left0,right0,right1,left1,{{.134,.124,.116},.67,.17,0,Tire});
                    quad(left0,left1,left1-n1*.025,left0-n0*.025,dark);
                    quad(right1,right0,right0-n0*.025,right1-n1*.025,dark);
                    if(end) quad(left1,right1,right1-n1*.025,left1-n1*.025,dark);
                };
                band(0,.068,radius,radius-.003,false);
                band(.068,.109,radius-.003,.522,false);
                band(.109,.124,.522,.456,true);
            }
        }
    }

    void suspension(unsigned i,V hub,double s) {
        double x=hub.x;
        V out=Y*s;
        V lower{x+ShockLower,s*.962,hub.z}, upper{x+ShockUpper,s*.962,ShockTop};
        V dir=unit(upper-lower);
        auto f=around(dir);
        int n=lod?8:18;
        part=FirstHub+i;
        cylinder({x,s*.626,hub.z},hub,.082,titanium,n);
        extrusion({x-.116,s*.942,hub.z},lower,.104,.11,metal,.033);
        if(lod<2){
            for(double dz:{-.063,.088}){
                V end=hub-out*.272+Z*dz;
                for(double a:{-1.,1.}) {
                    V pin{x+a*.235,s*.879,hub.z+dz+.053};
                    if(dz<0) cylinder(pin,pin+Z*.575,.029,steel,n);
                    extrusion(end,pin,.088,.082,metal,.029);
                    cylinder(pin-out*.224,pin+out*.072,.059,titanium,n);
                    cylinder(pin+out*.071,pin+out*.08,.043,steel,n);
                    screw(pin+out*.08,out,.019);
                }
                cylinder(end-out*.155,end,.062,titanium,n);
            }
            cylinder(lower-out*.118,lower+out*.067,.072,steel,n);
            cylinder(lower+out*.067,lower+out*.08,.042,metal,n);
            screw(lower+out*.08,out,.028);
        }
        part=FirstRod+i;
        cylinder(lower,lower+dir*ShockRod,.034,metal,n);
        part=FirstBarrel+i;
        cylinder(upper-dir*ShockTube,upper,.059,steel,n);
        if(lod<2) {
            // Machined gland, two stop rings and the fluted rebound sleeve.
            turn(upper,f,metal,n,{{.036,-.532},{.061,-.53},{.071,-.514},
                 {.071,-.452},{.06,-.445},{.06,-.13},{.069,-.119},{.069,-.088},{.052,-.079}});
            turn(upper,f,titanium,n,{{.061,-.445},{.074,-.436},{.074,-.205},{.061,-.202}});
            for(int j=0;j<6;++j) {
                double h=-.418+.031*j;
                turn(upper,f,seal,n,{{.073,h},{.077,h+.003},{.077,h+.012},{.073,h+.014}});
            }
            cylinder(upper-dir*.211,upper-dir*.184,.077,gold,n);
        }
        part=Body;
        if(lod<2) {
            for(double sign:{-1.,1.}){
                V slide{x+sign*.235,s*.879,.71};
                // The inboard bush travels inside a vertical guide fixed
                // to the chassis at both sides of the axle.
                cylinder(slide+Z*.179,slide+Z*.611,.051,seal,n);
                cylinder(slide+Z*.552-out*.078,slide+Z*.552+out*.07,.04,titanium,n);
                cylinder(slide+Z*.174,slide+Z*.194,.056,gold,n);
            }
            cylinder(upper-out*.122,upper+out*.079,.073,steel,n);
            cylinder(upper+out*.078,upper+out*.092,.043,belly,n);
            screw(upper+out*.092,out,.024);
        }
    }

    // Rolled wheel pods. A shallow crown blends into a steep return
    // above the shock. The lower lip follows the wheel's bump envelope.
    void fender(double x,double s) {
        struct Fold {double y,z; Finish paint;};
        static constexpr Fold rim[]={
            {.981, .034,enamel},{1.18,.044,enamel},{1.445,.041,enamel},
            {1.508,.035,enamel},{1.543,.022,enamel},{1.566,.001,enamel},
            {1.577,-.027,enamel},{1.578,-.065,belly},{1.569,-.076,seal},
            {1.54,-.078,seal},{1.51,-.066,seal},{.981,-.066,titanium}
        };
        constexpr int count=int(sizeof(rim)/sizeof(*rim));
        int n=lod==0?32:lod==1?16:6;
        auto at=[&](int i,int k){
            double t=double(i)*2./n-1.,a=std::abs(t);
            double arch=.031*t*t+.168*std::pow(a,4);
            auto fold=rim[k];
            return V{x+s*t*((x>2.&&s*t>0?.676:.613)+.48*fold.z),s*(fold.y<1?.848-.071*a*a:fold.y-.043*a*a),
                     1.47+fold.z-arch};
        };
        for(int k=0;k<count;++k) {
            int b=(k+1)%count;
            uint32_t base=uint32_t(mesh.vertices.size());
            for(int i=0;i<=n;++i){
                for(int j:{k,b}) {
                    V tangent=at((std::min)(n,i+1),j)-at((std::max)(0,i-1),j);
                    V across=(j==0||j==count-1)?at(i,b)-at(i,k):at(i,j+1)-at(i,j-1);
                    vertex(at(i,j),unit(cross(tangent,across)),rim[k].paint);
                }
                if(i){auto ix=base+2*i;face(ix-2,ix,ix+1,ix-1);}
            }
        }
        for(int i:{0,n}){
            double dir=(i==n?s:-s);
            V centre=(at(i,1)+at(i,count-2))*.5;
            for(int j=0;j<count;++j){
                V a=at(i,j),b=at(i,(j+1)%count);
                if(cross(a-centre,b-centre).x*dir<0.) std::swap(a,b);
                V axis=unit(cross(a-centre,b-centre));
                auto k=vertex(centre,axis,belly);
                vertex(a,axis,belly);vertex(b,axis,belly);
                mesh.indices.insert(mesh.indices.end(),{k,k+1,k+2});
            }
        }
        if(lod>=2) return;
        // A straked lamp recess hangs from the brow of each forward wing.
        if(x>2.) {
            V p{x+.673,1.199*s,1.237};
            Frame front{Y,Z,X};
            rounded(p-X*.064,{.683,.287,.179},enamel,.135,.048,front);
            rounded(p+X*.025,{.611,.247,.036},lagoon,.103,.015,front);
            rounded(p+X*.044,{.537,.187,.014},gasket,.091,.005,front);
            std::vector<CurvePoint> light;
            for(int i=0;i<=16;i++) {
                double a=(.5-double(i)/16)*Tau*.5;
                V q=p+X*.058+Y*(s*(.147+.078*std::cos(a)+.045*std::sin(a)))+Z*(.078*std::sin(a));
                light.push_back({q,X});
            }
            light.insert(light.begin(),{p+X*.058-Y*(s*.217)+Z*.078,X});
            light.push_back({p+X*.058-Y*(s*.103)-Z*.078,X});
            bead(light,.013,.008,amber);
            if(!lod) for(int j=-2;j<=2;++j)
                rounded(p+X*.052-Y*(s*.044)+Z*(.019*j),{.285,.009,.009},titanium,.004,.003,front);
        }
        for(double d:{-.438,.438}) screw({x+d,1.56*s,1.39},Y*s,.011);
    }

    static Frame endFrame(double s) { return {Y*s,Z,X*s}; }
    static Frame sideFrame(double s) { return {X*(-s),Z,Y*s}; }
    struct CurvePoint { V p,n; };
    void bead(const std::vector<CurvePoint>& path,double width,double depth,Finish m) {
        const uint32_t count=lod==0?8:4;
        for(size_t j=0;j<path.size();j++) {
            V along=unit(path[j+1<path.size()?j+1:j].p-path[j?j-1:j].p);
            V w=unit(cross(path[j].n,along));
            V up=cross(along,w);
            auto first=uint32_t(mesh.vertices.size());
            for(uint32_t k=0;k<count;k++) {
                V a=w*std::cos(k*Tau/count),b=up*std::sin(k*Tau/count);
                vertex(path[j].p+a*width+b*depth,unit(a*depth+b*width),m);
            }
            if(j) for(uint32_t i=0;i<count;i++) {
                uint32_t a=first+i,b=first+(i+1)%count;
                face(a-count,b-count,b,a);
            }
        }
    }

    void boardingStep() {
        if(lod<2) {
            V hand=point(EntryGrip);
            cylinder(hand-Z*.19,hand+Z*.19,.021,ochre,12);
            for(double sign:{-1.,1.}) {
                V end=hand+Z*(sign*.189);
                V root=end+Z*(sign*.037)-X*.046;
                cylinder(end-Z*(sign*.01),root,.022,metal,12);
                cylinder(root-X*.008,root+X*.028,.032,dark,12);
                cylinder(root+X*.023,root+X*.031,.024,titanium,12);
            }
        }
        // Only port has access. Build the ladder in its extended pose inside
        // the wheel envelope. StepY refers to deployed contact coordinates.
        const Frame f=sideFrame(1);
        const double deck=StepTop[2];
        rounded({EntryX,.970,deck+.01},{.796,.19,.018},steel,.041,.006);
        for(double dx:{-.333,.333}) {
            double x=EntryX+dx;
            rounded({x,.774,deck-.13},{.113,.528,.112},titanium,.034,.018);
        }
        part=Steps;
        for(int k=0;k<3;k++) {
            part=k==0?LowStep:k==1?MidStep:Steps;
            const bool landing=k==2;
            V p{EntryX,StepY[k]-StepOut,StepTop[k]};
            const double width=landing?.802:.768,depth=landing?.278:.216;
            // Tread lands are the contact plane, 2 mm above the tray.
            rounded(p-Z*(lod?.042:.043),{width,depth,lod?.084:.082},titanium,.069,.018);
            if(lod>=2) continue;
            rounded(p+Y*(depth*.5)-Z*.045,{width-.115,.021,.012},amberTrim,.01,.004,f);
            if(k==1) {
                // Closed, the forward edge of the second tread becomes
                // the dust cover. Its rim sits just below the port sill.
                V cover=p+Y*.114-Z*.074;
                rounded(cover,{.789,.155,.031},belly,.062,.013,f);
                rounded(cover+Y*.014,{.653,.093,.017},lagoon,.044,.008,f);
                rounded(cover+Y*.025,{.577,.012,.007},amberTrim,.005,.003,f);
            }
            if(!lod) for(int j=-6;j<=6;j++)
                casing(p+X*(.056*j)-Z*.003,{.028,depth-.061,.006},metal,.003);
        }
        for(double dx:{-.333,.333}) {
            V a{EntryX+dx,StepY[0]-StepOut,StepTop[0]-.063};
            V b{EntryX+dx,StepY[1]-StepOut,StepTop[1]-.063};
            V c{EntryX+dx,StepY[2]-StepOut,deck-.063};
            part=LowerArm;
            extrusion(a,b,.068,.064,lagoon,.018);
            part=UpperArm;
            extrusion(b,c,.068,.064,lagoon,.018);
            part=Steps;
            extrusion(c-Z*.065-Y*.386,c-Z*.065+Y*.114,.077,.081,metal,.021);
            if(lod<2) for(V p:{a,b,c}) {
                part=p.z==a.z?LowStep:p.z==b.z?MidStep:Steps;
                cylinder(p-X*.032,p+X*.032,.046,steel);
                screw(p+X*(dx>0?.032:-.032),dx>0?X:-X,.019);
            }
        }
        part=Body;
    }

    static const char* stencil(char c) {
        switch(c) {
        case 'A': return "C315E 68";
        case 'D': return "C015BDC";
        case 'E': return "20CE 68";
        case 'G': return "2139DB87";
        case 'H': return "0C 2E 68";
        case 'K': return "0C 62 6E";
        case 'L': return "0CE";
        case 'M': return "C042E";
        case 'N': return "C0E2";
        case 'O': return "139DB51";
        case 'P': return "C01576";
        case 'R': return "C01576 7E";
        case 'S': return "21378BD9";
        case 'T': return "02 1D";
        case 'V': return "0D2";
        case '0': return "139DB51 95";
        case '4': return "068 2E";
        case '6': return "2139DB76";
        case '-': return "68";
        case '/': return "C2";
        default: return "";
        }
    }
    void label(V p,Frame f,double height,const char* text,Finish m) {
        auto node=[&](char c) {
            int k=c<='9'?c-'0':10+c-'A';
            return p+f.x*((k%3-1)*height*.287)+f.y*((2-k/3)*height*.25);
        };
        for(;*text;++text,p=p+f.x*(height*.91)) {
            const char* stroke=stencil(*text);
            for(;stroke[0]&&stroke[1];++stroke) {
                if(stroke[0]==' '||stroke[1]==' ') continue;
                V a=node(stroke[0]),b=node(stroke[1]);
                V axis=unit(b-a),w=cross(f.z,axis)*(height*.063);
                V offset=axis*(height*.029);
                quad(a-offset-w,b+offset-w,b+offset+w,a-offset+w,m);
            }
        }
    }

    // Each bucket has two rails, a bolstered cushion and a head restraint.
    // The pilot's hip, heel and eye remain in the kinematic frame.
    void seat(double x,double s,bool pilot) {
        double y=s*DriverSeat[1];
        V top{x,y,DriverSeat[2]};
        Frame lean{Y,{-.174,0,.98474565},{.98474565,0,.174}};
        V back=top-X*.242+Z*.337;
        rounded(top-Z*.223,{.473,.427,.25},titanium,.079,.031);
        rounded(top-Z*.086,{.567,.517,.122},gasket,.086,.038);
        rounded(top-Z*.048,{.546,.427,.096},hide,.088,.038);
        rounded(back,{.537,.739,.146},gasket,.123,.051,lean);
        rounded(back+lean.z*.067,{.412,.62,.108},hide,.092,.043,lean);
        rounded(back+lean.y*.412,{.361,.215,.157},gasket,.073,.042,lean);
        rounded(back+lean.y*.412+lean.z*.047,{.343,.206,.158},hide,.073,.051,lean);
        if(lod>=2) return;
        for(double k:{-1.,1.}) {
            V shift=Y*(k*.229);
            rounded(top+shift-Z*.026,{.489,.098,.153},hide,.048,.045);
            rounded(back+shift+lean.z*.093,{.119,.601,.157},hide,.057,.046,lean);
            rounded(back+shift+lean.y*.035+lean.z*.017,{.125,.705,.114},gasket,.061,.042,lean);
            V pivot=top+Y*(k*.298)-X*.176+Z*.166;
            if(!pilot || k<0) {
                cylinder(pivot-Y*.037,pivot+Y*.037,.055,titanium,14);
                rounded(pivot+X*.149+Z*.04,{.427,.084,.085},grip,.041,.039);
                rounded(pivot+X*.164+Z*.066,{.365,.08,.049},gasket,.039,.022);
            }
            if(lod) continue;
            for(double h:{-.261,.26}){
                V a=back+lean.z*.113+lean.y*h+Y*(k*.13);
                cylinder(a-lean.y*.038,a+lean.y*.038,.002,ochre,6);
            }
            V railPos=top-Z*.297+Y*(k*.169);
            rounded(railPos,{.571,.066,.09},steel,.023,.009);
            if(!pilot) continue;
            Frame pedal{-Y,point(PedalUp),point(PedalNormal)};
            V foot=point(PedalCentre)+Y*(k*PedalSpacing)-pedal.z*.0275;
            rounded(foot,{.112,.177,.034},metal,.026,.008,pedal);
            rail(foot,{2.32,foot.y,1.026},.061,.049,dark);
            for(int i=-2;i<=2;++i) {
                V rib=foot+pedal.z*.020+pedal.y*(.024*i);
                casing(rib,{.091,.011,.015},grip,0,pedal);
            }
        }
        if(!lod) for(double h:{-.169,.116}) {
            V trim=back+lean.z*.121+lean.y*h;
            rounded(trim,{.35,.007,.006},caramel,.003,.002,lean);
        }
    }

    // A hollow wishbone grows from the transmission tunnel into the display
    // carrier. Vary the oval section along both rails to leave the toe boxes
    // and the lower panes open. The mould line follows the back of the fork.
    void panelSupport() {
        const int steps=lod==0?16:7,sides=lod==0?16:8;
        for(double sign:{-1.,1.}){
            auto centre=[=](double t){
              return V{2.32+.151*t+.033*std::sin(Tau*.5*t),sign*(.056+.407*t*t),1.22+.336*(2.*t-t*t)};
            };
            auto shellPoint=[&](double t,double angle){
              V tangent=unit(centre(t+.001)-centre(t-.001));
              V side=unit(cross(tangent,X));
              V fore=cross(side,tangent);
              double waist=t*(1.-t)*4.;
              return centre(t)+side*((.077-.044*waist)*std::cos(angle))
                    +fore*((.093-.052*waist)*std::sin(angle));
            };
            for(int j=0;j<=steps;++j){
              const double t=double(j)/steps;
              uint32_t first=uint32_t(mesh.vertices.size());
              for(int k=0;k<sides;++k){
                  double angle=Tau*k/sides;
                  V da=shellPoint(t,angle+.001)-shellPoint(t,angle-.001);
                  V dt=shellPoint(t+.001,angle)-shellPoint(t-.001,angle);
                  V n=unit(cross(dt,da));
                  vertex(shellPoint(t,angle),n,k==sides/4?lagoon:titanium);
              }
              if(j)for(int k=0;k<sides;++k){
                  auto a=first+k,b=first+(k+1)%sides;
                  face(a-sides,a,b,b-sides);
              }
            }
        }
    }

    void instruments() {
        panelSupport();
        // Tilt the panel towards the pilot. Its top stays below the sill's
        // projected horizon. All displays have the same 2:1 raster.
        constexpr Frame f{-Y,{.461,0,.887400135},{-.887400135,0,.461}};
        const V centre{2.38,-.028,1.69};
        const double lateral[]={DriverSeat[1],-.056,-.496};
        rounded(centre-f.z*.085,{1.432,.158,.104},dark,.076,.039,f);
        for(double s:{-1.,1.}) {
            V tip=centre+f.x*(s*.694)-f.z*.09;
            V base=tip+f.x*(s*.131)-Z*.196;
            extrusion(tip,base,.074,.054,gasket,.026);
            rounded(base,{.152,.064,.082},titanium,.03,.021);
        }
        for(int i=0;i<3;i++) {
            V screen{centre.x,lateral[i],centre.z};
            Role role=Role(Speed+i);
            // The metal reveal continues around all four radiused corners.
            rounded(screen-f.z*.027,{.430,.255,.049},grey,.033,.007,f);
            if(!lod)rounded(screen-f.z*.009,{.419,.247,.015},steel,.028,.0043,f);
            rounded(screen-f.z*.005,{.385,.201,.009},seal,.014,.0035,f);
            panel(screen,f,.364,.182,{{.009,.018,.023},.29,.04,0,role});
            if(lod>0) continue;
            // Captive panel screws, recessed soft keys and power indicators.
            V frame=screen-f.z*.0015;
            for(double x:{-.195,.195}) for(double y:{-.103,.103})
                screw(frame+f.x*x+f.y*y,f.z,.0058);
            for(double x:{-.197,.197}) for(int k=-1;k<=1;k++) {
                V pad=frame+f.x*x+f.y*(k*.052);
                casing(pad,{.017,.033,.011},grip,.003,f);
                panel(pad+f.z*.006,f,.007,.0024,legend);
            }
            V strip=frame+f.y*.111;
            label(strip-f.x*.166+f.z*.0005,f,.013,i==0?"KM/H":i==1?"HOME":"STEER / GRADE",legend);
            for(int j=0;j<4;j++) panel(strip+f.x*(.153+.007*j)+f.z*.0005,f,.004,.006,j<3?ice:dark);
            for(int k=-3;k<=3;k++) {
                V key=frame+f.y*(-.111)+f.x*(k*.046);
                casing(key,{.037,.018,.012},seal,.003,f);
                panel(key+f.z*.0062,f,.014,.0021,k==0?amber:grey);
            }
        }
        if(lod<2) {
            // Rolled visor lip and a recessed lower return wrap around the
            // end vents. The top's radius lies in the plane of the hood.
            Frame shelf{f.x,-f.z,f.y};
            rounded(centre+f.y*.123-f.z*.047,{1.342,.153,.022},grip,.096,.017,shelf);
            if(!lod)rounded(centre+f.y*.119+f.z*.066,{1.316,.007,.004},grey,.003,.0017,f);
            rounded(centre-f.y*.12-f.z*.061,{1.353,.103,.031},grip,.069,.028,shelf);
            // Keep the entire chin glazing visible below the rolled return.
            if(!lod) for(double s:{-1.,1.}) {
                V point=centre+f.x*(s*.721);
                rounded(point-f.z*.037,{.046,.157,.075},steel,.035,.01,f);
                rounded(point-f.z*.006,{.039,.144,.015},seal,.029,.004,f);
                for(int k=-2;k<=2;k++) casing(point+f.y*(k*.025),{.038,.008,.013},grey,.003,f);
            }
        }
    }

    void console() {
        rounded({1.891,0,1.182},{1.15,.282,.294},dark,.099,.042);
        rounded({1.588,0,1.354},{.387,.281,.081},grip,.097,.038);
        if(lod>1) return;
        const Frame f{-Y,{.968245837,0,.25},{-.25,0,.968245837}};
        V top{2.054,0,1.381};
        rounded(top-f.z*.064,{.29,.541,.128},grey,.059,.016,f);
        rounded(top-f.z*.004,{.259,.491,.014},dark,.044,.006,f);
        // Detented traction selector with a guarded emergency stop.
        V dial=top-f.y*.056-f.x*.056;
        turn(dial,f,seal,20,{{.054,0},{.054,.024},{0,.024}});
        turn(dial,f,metal,32,{{.037,.022},{.042,.026},{.042,.061},{.04,.066},{.036,.069},{0,.069}});
        turn(dial,f,grip,20,{{.033,.068},{.033,.071},{0,.071}});
        panel(dial+f.z*.0713+f.y*.021,f,.005,.017,ice);

        V stop=top+f.x*.066+f.y*.118;
        turn(stop,f,ochre,16,{{.042,.003},{.043,.021},{0,.021}});
        turn(stop,f,red,24,{{.016,.02},{.017,.039},{.027,.042},{.03,.046},{.03,.053},{.028,.057},{.023,.059},{0,.059}});
        if(lod) return;
        for(int i=0;i<20;i++) {
            V r=f.radial(i*Tau/20);
            V p=dial+r*.042;
            cylinder(p+f.z*.029,p+f.z*.061,.0026,steel,4);
        }
        for(int i=-1;i<=1;i++) {
            V p=dial+f.radial(Tau*(.25-i*.111))*.072+f.z*.004;
            label(p,f,.014,i==-1?"R":i==0?"N":"D",i==0?ice:legend);
        }
        label(stop-f.y*.066-f.x*.023+f.z*.004,f,.016,"STOP",legend);
        for(double x:{-.044,.044}) {
            V railEnd=stop+f.x*x+f.y*.046;
            for(double s:{0.,1.}){
                V base=railEnd-f.y*(s*.084);
                V inward=f.y*(2*s-1);
                cylinder(base,base+f.z*.058,.006,metal);
                tubeArc(base+inward*.019+f.z*.058,{-inward,f.z,cross(-inward,f.z)},
                        .019,.006,0,Tau*.25,5,8,metal);
            }
            cylinder(railEnd+f.z*.077-f.y*.019,railEnd+f.z*.077-f.y*.065,.006,metal);
        }
        for(int j=0;j<3;j++) {
            V key=top+f.x*.066+f.y*(-.028-.066*j);
            rounded(key+f.z*.012,{.073,.052,.019},grey,.012,.003,f);
            rounded(key+f.z*.022,{.065,.044,.014},seal,.01,.004,f);
            panel(key+f.z*.0293,f,.034,.005,j?legend:amber);
        }
        V handle=top-f.x*.061+f.y*.16;
        casing(handle+f.z*.011,{.077,.137,.018},seal,.01,f);
        cylinder(handle+f.z*.017,handle+f.z*.081,.016,steel,12);
        rounded(handle+f.z*.081,{.109,.047,.049},grip,.023,.020,f);
    }

    // Tapered cast arms. The section rotates with the centreline, then
    // flares into the grip socket. The short inlay follows the same curve.
    void spoke(V p,Frame f,double sign,bool inlay){
        const unsigned steps=lod?4:9, sides=inlay?6:lod?8:14;
        for(unsigned j=0;j<=steps;++j){
            double t=double(j)/steps;
            if(inlay)t=.09+.84*t;
            const double curve=t*t*(3-2*t);
            const V drop=f.y*(GripOffset+.011)-gripUp(f)*GripSocket;
            const V at=p+f.x*(sign*(.037+t*(SteeringRadius-.037)))-f.y*.011+drop*curve;
            const V tangent=unit(f.x*(sign*(SteeringRadius-.037))+drop*(6*t*(1-t)));
            const V lateral=unit(cross(f.z,tangent));
            const V outward=cross(tangent,lateral);
            const double waist=4*t*(1-t);
            const double width=.034-.01*t-.009*waist;
            const double depth=.024-.005*waist;
            const auto start=uint32_t(mesh.vertices.size());
            for(unsigned k=0;k<sides;++k){
                const double c=std::cos(k*Tau/sides),s=std::sin(k*Tau/sides);
                const double a=inlay?.0046:width,d=inlay?.0019:depth;
                const V n=unit(lateral*(c/a)+outward*(s/d));
                vertex(at+lateral*(a*c)+outward*(s*d+(inlay?depth-.0008:0)),n,inlay?metal:grey);
            }
            if(j)for(unsigned k=0;k<sides;++k){
                const auto a=start+k,b=start+(k+1)%sides;
                face(a-sides,b-sides,b,a);
            }
        }
    }

    static V gripUp(Frame f) {return f.y*std::cos(GripPitch)+f.z*std::sin(GripPitch);}
    void steering() {
        V p=point(SteeringCentre);
        V axis=point(SteeringAxis);
        Frame f{-Y,cross(axis,-Y),axis};
        turn(p,f,dark,16,{{.026,-.39},{.032,-.192},{.041,-.183},{.041,-.139},
                          {.043,-.121},{.043,-.019},{0,-.019}});
        part=Steering;
        // An open yoke leaves a sightline to the speed display. Connect
        // below the grip so the fingers wrap around an unobstructed shaft.
        const int hubSides=lod?16:40;
        turn(p,f,steel,hubSides,{{0,-.038},{.054,-.038},{.06,-.031},{.064,-.018},
                                 {.064,.016},{.062,.021},{.057,.026},{.051,.028},{0,.028}});
        turn(p,f,grip,hubSides,{{.05,.027},{.048,.031},{.043,.033},{0,.033}});
        if(!lod) {
            turn(p,f,metal,40,{{.055,.026},{.054,.0285},{.051,.029},{.050,.027}});
            for(int i=0;i<6;++i){
                const auto r=f.radial(Tau*(i+.5)/6);
                screw(p+r*.037+f.z*.032,f.z,.0027);
            }
            panel(p+f.z*.034,f,.032,.006,legend);
            panel(p+f.z*.034+f.y*.011,f,.023,.005,metal);
            panel(p+f.z*.034-f.y*.011,f,.023,.005,ochre);
        }
        for(double sign:{-1.,1.}) {
            V across=f.x*sign;
            V handle=p+across*SteeringRadius+f.y*GripOffset;
            const V shaft=gripUp(f);
            V mount=handle-shaft*GripSocket;
            spoke(p,f,sign,false);
            if(!lod)spoke(p,f,sign,true);
            Frame vertical{f.x,cross(shaft,f.x),shaft};
            const int aroundGrip=lod?12:24;
            turn(mount,vertical,steel,aroundGrip,{{0,-.024},{.019,-.023},{.026,-.019},
                {.028,-.012},{.028,.012},{.026,.018},{.021,.021},{0,.021}});
            // Preserve the cylinder sampled by the finger solver. Round
            // only the two collars outside the grasp.
            cylinder(handle-shaft*.08,handle+shaft*.08,GripRadius,grip,aroundGrip);
            turn(handle,vertical,grey,aroundGrip,{{.020,.078},{.022,.08},{.022,.085},{.020,.088},{0,.088}});
            turn(handle,vertical,sign<0?teal:ochre,aroundGrip,{{.016,.087},{.016,.093},{.014,.096},{.011,.097},{0,.097}});
            if(lod) continue;
            // Pairs of recessed rocker switches beside the hub.
            V pad=p+across*.083-f.y*.009;
            rounded(pad,{.064,.065,.044},grip,.027,.014,f);
            rounded(pad+f.z*.02,{.046,.043,.009},steel,.020,.003,f);
            turn(pad,f,seal,24,{{.017,.02},{.017,.028},{.015,.031},{0,.031}});
            panel(pad+f.z*.0313,f,.014,.0027,legend);
            if(sign>0) panel(pad+f.z*.0315,f,.0027,.014,legend);
            panel(pad+f.z*.0215+f.y*.024,f,.024,.0025,ice);
            for(double band:{-.073,.075}) {
                V stripe=handle+shaft*band;
                cylinder(stripe-shaft*.0014,stripe+shaft*.0014,GripRadius+.0004,grey,16);
            }
        }
        part=Body;
    }

};
#include "RoverHull.inl"
} // namespace Detail

inline Mesh Build(unsigned lod,bool scout=false) {
    return Detail::Lander(lod,scout).build();
}
} // namespace RoverMesh
