// The close character has its own articulated fingers. Make the graft once,
// in bind space. Retain the interdigital webs, wrist and shared jacket seam.
// All measurements in this file are in millimetres.
#include <map>

namespace PlayerHands {
constexpr double tau=6.283185307179586;
inline double fade(double x) {
    x=std::max(0.,std::min(1.,x));
    return x*x*(3.-2.*x);
}
inline double bell(double x) { return std::exp(-x*x); }
inline Vec3d read(const float* v) { return {v[0],v[1],v[2]}; }
inline void put(float* v,Vec3d p) { v[0]=float(p.x);v[1]=float(p.y);v[2]=float(p.z); }

// Each joint sits slightly off the centre of its cross section. Measured
// at the two hinges and the pad on the asymmetrical crew_lead rig.
// The cut is a fraction of the first bone, safely beyond the web.
struct Fit {
    double cut,radius,tipLength;
    Vec3d lateral,dorsal;
};
constexpr Fit fit[2][5]={
    {{.68,11.9,24.0,{ .6,-.6,-1.3},{-1.1,-2.,-2.5}},
     {.68,12.4,27.9,{1.3, .1,-.3},{-.4,-.7,-1.8}},
     {.68,11.6,26.2,{-1.3,.3,1.},{-.4,.2,-.8}},
     {.72,10.2,19.8,{-4.4,.1,1.9},{6.5,0.,-3.1}},
     {.80,12.35,30.2,{-7.5,-5.,-4.5},{.3,-6.1,-10.3}}},
    {{.72,11.9,25.2,{0.,.4,.9},{-.2,-1.2,-2.7}},
     {.68,12.4,29.,{.4,-.3,-.8},{.5,-1.9,-3.7}},
     {.76,11.6,27.,{.6,-.2,0.},{1.1,-.8,-2.9}},
     {.68,10.2,21.9,{-.4,-.2,.1},{4.,1.3,.1}},
     {.82,12.35,26.1,{.7,3.4,4.1},{-1.5,-4.,-4.8}}}
};

struct Finger {
    int proximal,middle,tip;
    Vec3d root,axis,side,back;
    double pip,dip;
    Fit shape;
    bool thumb;
    struct Edge { uint32_t a,b; double angle; };
    std::vector<Edge> seam;

    // Lengthwise offsets interpolate through the hinges. Extrapolate a
    // short distance towards the web to meet the retained skin.
    double offset(Vec3d v,double x) const {
        return v.x+(v.y-v.x)*std::min(1.,(x-pip)/(dip-pip))
            +(v.z-v.y)*fade((x-dip)/(.58*shape.tipLength));
    }
    Vec3d centre(double x) const {
        return root+axis*x+side*offset(shape.lateral,x)+back*offset(shape.dorsal,x);
    }

    // Sweep an asymmetric section with a broad fingertip pad, narrower
    // shaft, extensor hood, compression crease and a curved nail plate.
    Vec3d surface(double x,double angle,double& nail,double& flush,double& edge) const {
        const double s=std::sin(angle),c=std::cos(angle);
        // Keep the breadth of the web only at the root of the thumb.
        const double r=shape.radius+(thumb?1.6*(1.-fade((x-pip+6.)/19.)):0.);
        const double t=(x-dip)/shape.tipLength;
        const double pad=fade(t/.51);
        const double outer=fade(s),inner=fade(-s);
        const double first=(x-pip)/r,second=(x-dip)/r;
        const double ridge=bell(first/.62)+.72*bell(second/.48);
        const double crease=bell((first-.02+.09*c*c)/.125)+.83*bell((second+.07*c*c)/.115);
        const double fold=bell((first-.21)/.095)+.6*bell((first+.22)/.105);
        const double shaft=fade((x-pip)/(.83*(dip-pip)));
        const double breadth=.974-.087*shaft+.084*ridge+.038*pad+.071*bell((first+1.15)/.56);
        const double thickness=.973-.109*shaft+.073*ridge-.061*pad;
        const double arch=outer*(.83*ridge-.38*crease-.24*fold);
        const double underside=inner*(.74*bell((first-1.17)/.7)+.65*pad-.91*crease);
        const double taper=thumb?.51:.61;
        const double round=std::max(0.,(t-taper)/(1.-taper));
        const double cap=std::sqrt(std::max(0.,1.-round*round));
        double y=r*breadth*c*cap;
        double z=(r*thickness+arch+underside)*s*cap;
        // The thumbnail sits on a shallow bed, with a rounder root
        // and a broad trimmed end. Measure its width across the skin,
        // independently of the radius of the closing fingertip.
        double cuticle;
        if(thumb){
            // Narrow the sides between the two knuckles. Keep the pad
            // full as the back rises over the interphalangeal joint.
            const double waist=bell((second+1.02)/.61);
            y*=1.-.065*waist;
            z+=outer*(.55*bell((second+.14)/.33)-.78*waist);
            const double half=std::min(7.9,.285*shape.tipLength)/shape.tipLength;
            const double ny=y/(.545*r);
            const double nx=1.+(t-.864+.024*ny*ny)/half;
            const double power=nx<0.?2.45:3.65;
            const double border=1.-std::pow(std::pow(std::abs(nx),power)+std::pow(std::abs(ny),power),1./power);
            nail=fade((border+.085)/.17)*outer;
            edge=fade((nx+.06*ny*ny-.78)/.19)*nail;
            cuticle=bell((border+.055)/.098)*outer;
            // Blend into the side walls and leave the load-bearing pad
            // untouched. Account for the offset of the distal joint.
            const double bed=.844*r+shape.dorsal.z-offset(shape.dorsal,x)
                -.155*(t-.57)*shape.tipLength-.42*nx*nx-1.68*ny*ny;
            const double blend=fade((t-.085)/.21)*fade((1.-t)/.173)
                *fade((s-.12)/.52)*fade((1.44-std::abs(ny))/.42);
            z+=(bed-z)*blend+.20*nail-.105*cuticle;
        }else{
            // Rounded rectangular nail with a slightly longer central edge.
            // Its rim and recessed cuticle are in the surface, even in shadow.
            const double ny=c/.596;
            const double nx=(t-.615+.037*ny*ny)/.303;
            const double border=1.-std::sqrt(std::sqrt(nx*nx*nx*nx+ny*ny*ny*ny));
            nail=fade((border+.094)/.188)*outer;
            edge=fade((nx+.08*ny*ny-.78)/.19)*nail;
            cuticle=bell((border+.052)/.102)*outer;
            z+=cap*(nail*(.84+.33*ny*ny)-.42*cuticle-.44*pad*outer*outer);
        }
        flush=std::min(1.,ridge*(.34+.48*outer)+.32*inner*crease+.30*cuticle+.28*pad*inner);
        return centre(x)+side*y+back*z;
    }

    template<class Vertex>
    void graft(std::vector<Vertex>& mesh,std::vector<uint32_t>& faces) const {
        const unsigned around=thumb?64:32;
        const double step=tau/around;
        const uint32_t first=uint32_t(mesh.size());
        const auto prototype=mesh[seam.front().a];
        auto vertex=[&](double x,double angle){
            Vertex v=prototype;
            double nail,flush,edge;
            const auto pt=surface(x,angle,nail,flush,edge);
            put(v.pos,pt*.001);
            // Stock blend weights can cross into the neighbouring digit.
            // Articulate each hinge in its own continuous coordinate.
            const double span=1.36*shape.radius;
            const double u=fade(.5+(x-pip)/(2.*span)),w=fade(.5+(x-dip)/(1.82*span));
            v.joints[0]=uint16_t(proximal); v.joints[1]=uint16_t(middle); v.joints[2]=uint16_t(tip);
            v.weights[0]=float(1.-u); v.weights[1]=float(u-w); v.weights[2]=float(w); v.weights[3]=0;
            // Tendons only occur on the retained hand. On a nail this
            // channel carries the free edge in the digit's own frame.
            v.pad=255u|(uint32_t(255.*nail+.5)<<8)|(uint32_t(255.*flush+.5)<<16)
                      |(uint32_t(255.*edge+.5)<<24);
            mesh.push_back(v);
        };
        auto tri=[&](uint32_t a,uint32_t b,uint32_t c){ faces.insert(faces.end(),{a,b,c}); };
        const double start=pip*shape.cut+3.;
        const auto rows=unsigned(std::ceil((dip-start)/1.32));
        const double startAngle=seam.front().angle;
        const unsigned endRows=thumb?48:24;
        const auto base=faces.size();
        for(unsigned k=0;k<rows+endRows;++k){
            const auto ring=uint32_t(mesh.size());
            const double x=k<rows ? start+(dip-start)*k/rows : dip+shape.tipLength*(k-rows)/endRows;
            for(unsigned i=0;i<around;++i) vertex(x,startAngle+i*step);
            if(!k){
                // Stitch two closed rings of unequal valence. Advance
                // whichever edge has the earlier angular midpoint.
                unsigned j=0;
                for(size_t i=0;i<seam.size();++i){
                    const auto& edge=seam[i];
                    const double next=i+1<seam.size()?seam[i+1].angle:startAngle+tau;
                    auto join=[&](uint32_t prev){
                        tri(prev,first+(j+1)%around,first+j%around);
                        ++j;
                    };
                    while(startAngle+(j+.5)*step < (edge.angle+next)*.5) join(edge.a);
                    tri(edge.a,edge.b,first+j%around);
                    if(i+1==seam.size())while(j<around)join(edge.b);
                }
            }else{
                for(unsigned i=0;i<around;++i){
                    const uint32_t a=ring+i,b=ring+(i+1)%around;
                    tri(a-around,b-around,a);tri(b-around,b,a);
                }
            }
        }
        const uint32_t end=uint32_t(mesh.size());
        vertex(dip+shape.tipLength,0);
        for(unsigned i=0;i<around;++i)tri(end-around+i,end-around+(i+1)%around,end);

        std::vector<Vec3d> normals(mesh.size()-first);
        for(size_t i=base;i<faces.size();i+=3){
            auto pos=[&](int j){return read(mesh[faces[i+j]].pos);};
            const auto n=Cross(pos(1)-pos(0),pos(2)-pos(0));
            for(int j=0;j<3;++j)if(faces[i+j]>=first)normals[faces[i+j]-first]=normals[faces[i+j]-first]+n;
        }
        for(uint32_t i=first;i<mesh.size();++i){
            auto& v=mesh[i];
            const auto n=Normalize(normals[i-first]);
            const auto t=std::abs(Dot(n,axis))<.96?axis:back;
            put(v.normal,n);put(v.tangent,Normalize(t-n*Dot(t,n))); v.tangent[3]=1;
        }
    }
};

// Fair the palm through the web and into the metacarpals. Diffuse skin
// weights along the mesh, never across the air gap between two digits.
// The wrist seam and each proximal ring are fixed boundary conditions.
template<class Vertex>
void palm(std::vector<Vertex>& mesh,const std::vector<uint32_t>& faces,
          const std::vector<uint32_t>& canonical,const std::vector<int>& rim){
    std::vector<std::vector<uint32_t>> neighbours(mesh.size());
    std::vector<uint32_t> active;
    for(size_t t=0;t<faces.size();t+=3){
        for(int k=0;k<3;++k){
            const auto v=faces[t+k],u=faces[t+(k+1)%3];
            if((mesh[v].pad&255)<128||(mesh[u].pad&255)<128)continue;
            const auto a=canonical[v],b=canonical[u];
            if(neighbours[a].empty()&&rim[a]<0&&(mesh[a].pad&255)>225)active.push_back(a);
            neighbours[a].push_back(b);
        }
    }
    std::vector<Vertex> next(active.size());
    for(int pass=0;pass<18;++pass){
        for(size_t j=0;j<active.size();++j){
            const auto i=active[j];
            const auto& v=mesh[i];
            auto& out=next[j];
            out=v;
            const double n=double(neighbours[i].size());
            float sum[256]={}; // CHR1 loader limits the joint palette to 256.
            unsigned last=0;
            auto add=[&](const Vertex& u,float w){
                for(int k=0;k<4;++k)if(u.weights[k]>0){
                    last=std::max(last,unsigned(u.joints[k]));
                    sum[u.joints[k]]+=w*u.weights[k];
                }
            };
            add(v,.35f);
            Vec3d mean={};
            for(auto b:neighbours[i]){
                add(mesh[b],float(.65/n));
                mean=mean+read(mesh[b].pos);
            }
            if(pass<3){
                const auto p=read(v.pos),normal=read(v.normal);
                const auto lap=mean*(1./n)-p;
                put(out.pos,p+(lap-normal*(.80*Dot(lap,normal)))*.51);
            }
            float total=0;
            for(int k=0;k<4;++k){
                auto* best=std::max_element(sum,sum+last+1);
                out.joints[k]=uint16_t(best-sum);
                total+=out.weights[k]=*best;
                *best=0;
            }
            for(auto& weight:out.weights)weight/=total;
        }
        for(size_t j=0;j<active.size();++j)mesh[active[j]]=next[j];
    }
    // A little relief across the knuckle heads and extensor tendons.
    // Leave the bearing surface of the palm untouched.
    for(auto i:active){
        auto& v=mesh[i];
        const auto n=read(v.normal);
        const double joint=((v.pad>>16)&255)/255., tendon=(v.pad>>24)/255.;
        put(v.pos,read(v.pos)+n*(.00125*joint*joint+.00072*tendon));
    }
    std::vector<Vec3d> normals(mesh.size());
    for(size_t t=0;t<faces.size();t+=3){
        if((mesh[faces[t]].pad&255)<128)continue;
        auto at=[&](int k){return read(mesh[faces[t+k]].pos);};
        const auto n=Cross(at(1)-at(0),at(2)-at(0));
        for(int k=0;k<3;++k){
            const auto v=canonical[faces[t+k]];
            normals[v]=normals[v]+n;
        }
    }
    for(auto i:active)if(Length(normals[i])>1.e-10){
        auto& v=mesh[i];
        put(v.normal,Normalize(read(v.normal)+Normalize(normals[i])*1.5));
    }
    for(uint32_t i=0;i<mesh.size();++i){
        auto& v=mesh[i];
        if((v.pad&255)<128||i==canonical[i])continue;
        const auto& src=mesh[canonical[i]];
        put(v.pos,read(src.pos)); put(v.normal,read(src.normal));
        for(int k=0;k<4;++k){v.joints[k]=src.joints[k];v.weights[k]=src.weights[k];}
    }
}

// Follow the surface from a fingertip to its cut plane. Nearby digits can
// project through the same plane. Only traverse connected edges. Weld UV
// splits for this search only, keeping every actual edge at the join.
template<class Vertex,class Joint,class Pivot,class FitShadow>
bool replace(std::vector<Vertex>& mesh,std::vector<uint32_t>& faces,
             std::vector<uint32_t>& head,Joint joint,Pivot pivot,FitShadow fitShadow){
    std::vector<Finger> fingers;
    std::vector<int> removed(mesh.size(),-1);
    std::vector<uint32_t> canonical(mesh.size());
    std::map<std::array<float,3>,uint32_t> weld;
    std::vector<size_t> triangles;
    for(uint32_t i=0;i<mesh.size();++i){
        if((mesh[i].pad&255)<128)continue;
        const auto* p=mesh[i].pos;
        canonical[i]=weld.emplace(std::array<float,3>{p[0],p[1],p[2]},i).first->second;
    }
    for(size_t i=0;i<faces.size();i+=3){
        if((mesh[faces[i]].pad&255)>=128 && (mesh[faces[i+1]].pad&255)>=128 &&
           (mesh[faces[i+2]].pad&255)>=128)triangles.push_back(i);
    }
    auto pos=[&](uint32_t i){return read(mesh[i].pos)*1000.;};
    for(int h=0;h<2;++h){
        const std::string prefix=h?"RightHand":"LeftHand";
        auto bone=[&](const std::string& part){return joint(prefix+part);};
        const int wrist=bone(""),index=bone("Index1"),little=bone("Pinky1");
        if(wrist<0||index<0||little<0)return false;
        if(Length(pivot(index)-pivot(little))<.04)return false;
        const auto across=Normalize(pivot(index)-pivot(little));
        const auto top=Normalize(Cross((pivot(index)+pivot(little))*.5-pivot(wrist),across))*(h?1.:-1.);
        const char* names[]={"Index","Middle","Ring","Pinky","Thumb"};
        for(int k=0;k<5;++k){
            const std::string name=names[k];
            const int a=bone(name+"1"),b=bone(name+"2"),c=bone(name+"3");
            if(a<0||b<0||c<0)return false;
            const auto first=pivot(b)-pivot(a),second=pivot(c)-pivot(b);
            if(Length(first)<.025||Length(first)>.055||Length(second)<.018||
               Length(second)>.039||Dot(Normalize(first),Normalize(second))<.98)return false;
            const auto root=pivot(a)*1000.,axis=Normalize(second);
            const auto side=Normalize(Cross(k==4?across:top,axis));
            Finger f{a,b,c,root,axis,side,Cross(axis,side),Length(pivot(b)*1000.-root),
                     Length(pivot(c)*1000.-root),fit[h][k],k==4,{}};
            const int owner=int(fingers.size());
            bool more=false;
            for(const auto& item:weld){
                const auto i=item.second;
                if(mesh[i].joints[0]==c && mesh[i].weights[0]>.7f){
                    removed[i]=owner;
                    more=true;
                }
            }
            while(more){
                more=false;
                for(auto i:triangles){
                    const uint32_t tri[]={canonical[faces[i]],canonical[faces[i+1]],canonical[faces[i+2]]};
                    if(removed[tri[0]]!=owner&&removed[tri[1]]!=owner&&removed[tri[2]]!=owner)continue;
                    for(auto v:tri)if(removed[v]!=owner&&Dot(pos(v)-root,axis)>f.shape.cut*f.pip){
                        if(removed[v]>=0)return false;
                        removed[v]=owner;
                        more=true;
                    }
                }
            }
            Vec3d mean={};
            for(auto i:triangles)for(int j=0;j<3;++j){
                const auto u=faces[i+j],v=faces[i+(j+1)%3],w=faces[i+(j+2)%3];
                if(removed[canonical[w]]!=owner||removed[canonical[u]]==owner||removed[canonical[v]]==owner)continue;
                f.seam.push_back({u,v,0});
                mean=mean+pos(u);
            }
            if(f.seam.size()<8||f.seam.size()>36)return false;
            mean=mean*(1./f.seam.size());
            for(auto& e:f.seam){
                auto d=pos(e.a)-mean;
                e.angle=std::atan2(Dot(d,f.back),Dot(d,f.side));
            }
            std::sort(f.seam.begin(),f.seam.end(),[](auto& l,auto& r){return l.angle<r.angle;});
            for(size_t j=0;j<f.seam.size();++j){
                if(canonical[f.seam[j].b]!=canonical[f.seam[(j+1)%f.seam.size()].a])return false;
            }
            fingers.push_back(std::move(f));
        }
    }

    // Commit only a full, closed pair. A different character bank can
    // retain its own hands without losing any of its surface or shadow.
    // The junction crosses UV islands. Give coincident corners one pose
    // and ease each irregular rim into a finer section of the same finger.
    std::vector<int> rim(mesh.size(),-1);
    for(const auto& f:fingers){
        for(size_t j=0;j<f.seam.size();++j){
            const auto& e=f.seam[j];
            const auto before=f.seam[(j+f.seam.size()-1)%f.seam.size()].a;
            const auto i=canonical[e.a];
            const auto p=pos(e.a);
            const auto tangent=Normalize(Cross(f.axis,p-f.centre(Dot(p-f.root,f.axis))));
            const auto lap=(pos(before)+pos(e.b))*.5-p;
            const auto delta=tangent*(Dot(lap,tangent)*.56)+f.axis*(Dot(lap,f.axis)*.31);
            rim[i]=f.proximal;
            put(mesh[i].pos,(p+delta)*.001);
        }
    }
    for(uint32_t i=0;i<mesh.size();++i){
        auto& v=mesh[i];
        if((v.pad&255)<128||rim[canonical[i]]<0)continue;
        put(v.pos,read(mesh[canonical[i]].pos));
        v.joints[0]=uint16_t(rim[canonical[i]]);
        v.weights[0]=1;v.weights[1]=v.weights[2]=v.weights[3]=0;v.pad=255;
    }
    std::vector<uint32_t> joined;
    joined.reserve(faces.size()+120000);
    size_t cursor=0;
    for(auto i:triangles){
        if(removed[canonical[faces[i]]]<0&&removed[canonical[faces[i+1]]]<0&&removed[canonical[faces[i+2]]]<0)continue;
        joined.insert(joined.end(),faces.begin()+cursor,faces.begin()+i);
        cursor=i+3;
    }
    joined.insert(joined.end(),faces.begin()+cursor,faces.end());
    faces.swap(joined);

    palm(mesh,faces,canonical,rim);
    std::vector<uint32_t> remap(mesh.size());
    uint32_t count=0;
    for(uint32_t i=0;i<mesh.size();++i){
        if((mesh[i].pad&255)>=128&&removed[canonical[i]]>=0)continue;
        remap[i]=count;
        mesh[count++]=mesh[i];
    }
    mesh.resize(count);
    for(auto& i:faces)i=remap[i];
    for(auto& i:head)i=remap[i];
    for(size_t i=0;i<fingers.size();++i){
        auto& f=fingers[i];
        fitShadow(i/5,i%5,f);
        for(auto& edge:f.seam){edge.a=remap[edge.a];edge.b=remap[edge.b];}
        f.graft(mesh,faces);
    }
    return true;
}
} // namespace PlayerHands
