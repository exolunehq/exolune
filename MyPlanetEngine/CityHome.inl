namespace {
// A fitted surface can uncover the old occluder's baked footprint. Locate
// the exposed patch in UV2 from a supporting triangle, independent of atlas
// packing. Interpolate diffuse irradiance from the undisturbed perimeter.
// Alpha is the separate furniture channel and stays untouched.
struct ExposedFloor {
    UINT layer=UINT(-1);
    float u=0,v=0,radius=0;

    template<class Vertex>
    bool Locate(const Vertex& a,const Vertex& b,const Vertex& c,float x,float y,float metres){
        const float bx=b.p[0]-a.p[0],by=b.p[1]-a.p[1];
        const float cx=c.p[0]-a.p[0],cy=c.p[1]-a.p[1];
        const float det=bx*cy-cx*by;
        if(fabsf(det)<1e-7f)return false;
        const float s=((x-a.p[0])*cy-(y-a.p[1])*cx)/det;
        const float t=((y-a.p[1])*bx-(x-a.p[0])*by)/det;
        if(s<0 || t<0 || s+t>1)return false;
        const float du=b.uv2[0]-a.uv2[0],dv=b.uv2[1]-a.uv2[1];
        u=a.uv2[0]+s*du+t*(c.uv2[0]-a.uv2[0]);
        v=a.uv2[1]+s*dv+t*(c.uv2[1]-a.uv2[1]);
        radius=metres*hypotf(du,dv)/hypotf(bx,by);
        return radius>0 && radius<.05f;
    }

    void Fill(unsigned char* image,UINT size) const {
        const float x=u*size-.5f,y=v*size-.5f,r=radius*size;
        if(r<2 || x<r+1 || y<r+1 || x+r+1>=size || y+r+1>=size)return;
        // Only a few texels at the first three mips. Sample the ring
        // before writing so the interpolation is independent of scan order.
        struct Sample { float x,y,rgb[3]; };
        std::array<Sample,32> ring;
        for(size_t i=0;i<ring.size();++i){
            auto& p=ring[i];
            p.x=x+r*cosf(XM_2PI*i/ring.size());p.y=y+r*sinf(XM_2PI*i/ring.size());
            const auto* rgb=image+4*(UINT(p.y+.5f)*size+UINT(p.x+.5f));
            for(int j=0;j<3;++j)p.rgb[j]=float(rgb[j]);
        }
        for(UINT row=UINT(y-r);row<=y+r;++row)for(UINT col=UINT(x-r);col<=x+r;++col){
            if(hypotf(row-y,col-x)>=r)continue;
            float total=0,sum[3]={};
            for(const auto& p:ring){
                const float dx=p.x-col,dy=p.y-row,w=1/std::max(.01f,dx*dx+dy*dy);
                for(int j=0;j<3;++j)sum[j]+=w*p.rgb[j];
                total+=w;
            }
            for(int j=0;j<3;++j)image[4*(row*size+col)+j]=static_cast<unsigned char>(sum[j]/total+.5f);
        }
    }
};
}

// Fit the generated V10 shell once, before the contact grid, cover, shadow
// streams and draw buffers are derived. All measurements are in the source
// frame of tools/city/shell_joinery.py. No site or player position is involved.
void City::FitHomeJoinery(std::vector<Vertex>& vertices,std::vector<UINT>& indices,
                          const std::vector<XMFLOAT4>& materials) {
    // The fitted patio study uses the same four-chair table assembly as
    // the dining room. Reserve a clear approach to the adjacent slider.
    // Move the entire group, including tabletop attachments, before
    // BuildFurniture derives its seating and contact volumes.
    for(auto& room:mModels)if(room.name=="patio_house"){
        for(const auto& d:room.doors){
            if(mModels[d.leafModel].name!="door_patio_house_study_slide")continue;
            const float dx=d.bx-d.ax,dy=d.by-d.ay,len=hypotf(dx,dy);
            if(len<.01f)continue;
            const float tx=dx/len,ty=dy/len;
            const auto table=std::find_if(room.props.begin(),room.props.end(),[&](const PropRef& p){
                return mModels[p.model].name=="prop_custom_dining_table" &&
                       hypotf(p.pos.x-.5f*(d.ax+d.bx),p.pos.y-.5f*(d.ay+d.by))<2.2f;
            });
            if(table==room.props.end())continue;
            const auto centre=table->pos;
            const float depth=(centre.y-d.ay)*tx-(centre.x-d.ax)*ty;
            const float gap=2.06f-depth;
            if(gap<=.01f || gap>.60f)continue;
            for(auto& p:room.props){
                if(hypotf(p.pos.x-centre.x,p.pos.y-centre.y)>1.05f || fabsf(p.pos.z-centre.z)>.85f)continue;
                p.pos.x+=gap*(.7f*tx-ty);
                p.pos.y+=gap*(.7f*ty+tx);
            }
        }
    }

    auto found=std::find_if(mModels.begin(),mModels.end(),[](const Model& m){return m.name=="shell_house";});
    if(found==mModels.end() || !found->doors.empty() || found->levels.size()!=5)return;
    auto& house=*found;
    constexpr float floor=.600f,upper=3.935f,wellX=.95f,wellY=2.40f;
    constexpr float ux=.978147601f,uy=-.207911691f; // porch tangent, -12 degrees
    constexpr XMFLOAT3 porch{2.42f,-.45f,floor};
    auto frame=[=](float x,float y,float z){
        return XMFLOAT3{ux*(x-porch.x)+uy*(y-porch.y),uy*(x-porch.x)-ux*(y-porch.y),z-floor};
    };
    // Only the two cedar faces and the thickness between them belong to
    // the old wall proxy. Leave the rounded reveal and both stops intact.
    auto panel=[&](const Tri& t){
        for(const auto& p:{t.a,t.b,t.c}){
            const auto v=frame(p.x,p.y,p.z);
            if(fabsf(v.x)>.622f || v.z<.008f || v.z>2.383f ||
               std::min(fabsf(v.y-.061f),fabsf(v.y+.034f))>.002f)return false;
        }
        return true;
    };
    if(std::none_of(house.wallTris.begin(),house.wallTris.end(),panel))return;
    auto role=[&](const Vertex& v){return int(materials[3*UINT(v.material)+1].w+.5f);};
    auto leafFace=[&](UINT first){
        const int finish=role(vertices[indices[first]]);
        for(UINT k=first;k<first+3;++k){
            const auto& p=vertices[indices[k]].p;
            const auto v=frame(p[0],p[1],p[2]);
            if(fabsf(v.x)>.65f || fabsf(v.y)>.16f || v.z<.003f || v.z>2.42f)return false;
            if(finish==23)continue; // cedar
            if(fabsf(v.x)>.516f)return false;
            if(finish==19 || finish==6)continue; // pulls, diffuser
            if(finish!=5 || (fabsf(v.x)>.04f &&
               std::min(fabsf(v.y-.061f),fabsf(v.y+.034f))>.004f))return false;
        }
        return true;
    };
    // Require a complete matching door at every scale before touching a
    // legacy library. New sources carrying CITYDOR1 already bypass this fit.
    float oak=-1,steel=-1,light=-1;
    for(const auto& l:house.levels){
        bool cedar=false;
        for(UINT t=l.first;t<l.first+l.count;t+=3){
            const auto& v=vertices[indices[t]];
            switch(role(v)){
            case 23: cedar|=leafFace(t);break;
            case 2: if(oak<0)oak=v.material;break;
            case 19: steel=v.material;break;
            case 6: light=v.material;break;
            }
        }
        if(!cedar)return;
    }
    if(oak<0 || steel<0 || light<0 || mModels.size()>=MaxCityModels)return;

    Model leaf;
    leaf.name="door_shell_house_entry";
    leaf.lo={-1.26f,-.16f,0};leaf.hi={.08f,.41f,2.42f};
    DoorDef door{};
    door.leafModel=UINT(mModels.size());
    // The porch has no cavity beyond the jamb. Pivot the full arched
    // panel away from the visitor on a double-action hinge.
    door.doubleAction=true;
    door.swingRad=XM_PIDIV2;
    door.pivot={porch.x+.594f*ux,porch.y+.594f*uy,porch.z};
    door.ax=porch.x-.62f*ux;door.ay=porch.y-.62f*uy;
    door.bx=porch.x+.62f*ux;door.by=porch.y+.62f*uy;
    door.zMin=floor+.011f;door.zMax=floor+2.38f;
    house.wallTris.erase(std::remove_if(house.wallTris.begin(),house.wallTris.end(),panel),house.wallTris.end());

    // Ease the low slope over the stair. Keep the floor, rail, fenestration
    // and external footprint fixed. Apply the same smooth displacement to
    // soffit, weather skin and solar laminate, including their seam vertices.
    auto lift=[=](float x,float y,float z){
        const float dx=(x-.45f)/3.7f,dy=(y-1.95f)/3.6f;
        const float w=std::max(0.f,1.f-dx*dx-dy*dy);
        return 1.53f*w*w*SmoothDoor((z-upper)/1.20f);
    };
    auto roof=[&](Vertex& v){
        auto& p=v.p;
        if(p[2]<=upper)return;
        // The crown of the lower vault must stop below the oak finish.
        // Keep its underside and the external returns at full thickness.
        if(role(v)==0 && p[2]<upper+.50f && hypotf(p[0]-.48f,p[1]+.45f)<.85f){
            p[2]=upper-.012f;
            return;
        }
        // Vertical battens, steelwork and glass at the well have their
        // own datum. The actual roof starts above them.
        const int finish=role(v);
        if(finish!=0 && finish!=3 && p[2]<5.18f)return;
        const float h=lift(p[0],p[1],p[2]);
        if(h<=0)return;
        const float dx=(lift(p[0]+.001f,p[1],p[2])-h)*1000;
        const float dy=(lift(p[0],p[1]+.001f,p[2])-h)*1000;
        const float dz=(lift(p[0],p[1],p[2]+.001f)-h)*1000;
        auto& n=v.n;
        n[2]/=1+dz;n[0]-=dx*n[2];n[1]-=dy*n[2];
        const float inv=1/std::max(.0001f,sqrtf(n[0]*n[0]+n[1]*n[1]+n[2]*n[2]));
        for(auto& c:n)c*=inv;
        p[2]+=h;
        house.hi.z=std::max(house.hi.z,p[2]);
    };

    // The swept helix itself is unchanged. Redistribute the original rounded
    // treads and their steel studs on it: 20 rises of 166.75 mm instead of 18.
    constexpr int oldCount=18,risers=20;
    constexpr float rad=XM_PI/180, start=202*rad, sweep=270*rad;
    auto at=[=](float angle,float r,float z){
        return XMFLOAT3{wellX+cosf(angle)*r,wellY+sinf(angle)*r,z};
    };
    auto stepPart=[&](UINT first){
        const int finish=role(vertices[indices[first]]);
        const bool pin=finish==19;
        if(!pin && finish!=2)return -1;
        const float dz=(upper-floor)/oldCount;
        int step=-1;
        for(UINT k=first;k<first+3;++k){
            const auto& p=vertices[indices[k]].p;
            const float dx=p[0]-wellX,dy=p[1]-wellY,r=hypotf(dx,dy);
            if(pin?(r<.669f || r>.771f):(r<.167f || r>1.108f))return -1;
            const int j=int(roundf((p[2]+(pin?.1085f:.028f)-floor)/dz))-1;
            if(j<0 || j>=oldCount || (step!=-1 && j!=step))return -1;
            const float depth=floor+(j+1)*dz-p[2];
            if(pin?(depth<.051f || depth>.166f):(depth<-.001f || depth>.057f))return -1;
            const float a=start-sweep*(j+.5f)/oldCount;
            if(dx*cosf(a)+dy*sinf(a)<.986f*r)return -1;
            step=j;
        }
        return step;
    };

    // The landing is open only on the descending side. Tie the cut end
    // of the upper guard into the spindle, with a matching toe rail.
    const auto left=at(-119*rad,1.187f,upper),end=at(-119*rad,.16f,upper);
    auto barrier=[&](XMFLOAT3 a,XMFLOAT3 b,float top){
        const XMFLOAT3 c={b.x,b.y,top},d={a.x,a.y,top};
        house.wallTris.push_back({a,b,c});house.wallTris.push_back({a,c,d});
    };
    barrier(left,end,upper+1);
    for(int i=0;i<20;++i)
        barrier(at(i*18*rad,.166f,floor),at((i+1)*18*rad,.166f,floor),upper+1);

    // Keep loft furniture in a group with its fitted lamp clamp. Slide
    // the bedside unit along the headboard, clear of the approach.
    for(auto& prop:house.props){
        const auto& id=mModels[prop.model].name;
        if(prop.pos.z>=upper-.001f && prop.pos.z<upper+.6f && prop.pos.x<2 &&
           (id=="prop_side_table_01" || id=="prop_desk_lamp_arm_01")){
            prop.pos.x-=.081f;prop.pos.y-=.20f;
        }
        if(prop.pos.z>upper+2.2f)prop.pos.z+=lift(prop.pos.x,prop.pos.y,prop.pos.z);
    }
    // Fit the added profiles to the same material set at each distance.
    // Use the nearest oak tread's lightmap sample for its recessed inlay.
    auto quad=[&](XMFLOAT3 a,XMFLOAT3 b,XMFLOAT3 c,XMFLOAT3 d,float mat,const Vertex& sample){
        const XMVECTOR ab=XMVectorSubtract(XMLoadFloat3(&b),XMLoadFloat3(&a));
        const XMVECTOR ac=XMVectorSubtract(XMLoadFloat3(&c),XMLoadFloat3(&a));
        XMFLOAT3 normal;XMStoreFloat3(&normal,XMVector3Normalize(XMVector3Cross(ab,ac)));
        const UINT base=UINT(vertices.size());
        for(const auto& p:{a,b,c,d}){
            Vertex v=sample;v.material=mat;
            v.p[0]=p.x;v.p[1]=p.y;v.p[2]=p.z;
            v.n[0]=normal.x;v.n[1]=normal.y;v.n[2]=normal.z;
            v.uv[0]=p.x+.37f*p.y;v.uv[1]=p.z+.64f*p.y;
            vertices.push_back(v);
        }
        indices.insert(indices.end(),{base,base+1,base+2,base,base+2,base+3});
    };

    // A vertex is shared by many triangles, sometimes by several LODs.
    // Transform it once and leave unrelated models' vertices untouched.
    std::map<UINT,UINT> moving;
    std::vector<unsigned char> fitted(vertices.size());
    for(size_t level=0;level<house.levels.size();++level){
        auto& l=house.levels[level];
        std::vector<UINT> body,sash;
        std::array<std::vector<UINT>,oldCount> steps;
        for(UINT i=l.first;i<l.first+l.count;i+=3){
            const int step=level<3?stepPart(i):-1;
            auto& target=leafFace(i)?sash:(step>=0?steps[step]:body);
            for(UINT k=i;k<i+3;++k)target.push_back(indices[k]);
        }
        for(UINT& id:sash){
            auto it=moving.emplace(id,UINT(vertices.size()));
            if(it.second){
                Vertex v=vertices[id];
                v.p[0]-=door.pivot.x;v.p[1]-=door.pivot.y;v.p[2]-=door.pivot.z;
                vertices.push_back(v);
            }
            id=it.first->second;
        }
        for(UINT id:body)if(!fitted[id]){fitted[id]=1;roof(vertices[id]);}
        for(UINT k=l.glassFirst;k<l.glassFirst+l.glassCount;++k){
            const UINT id=indices[k];
            if(!fitted[id]){fitted[id]=1;roof(vertices[id]);}
        }
        // Keep the original glass range and pack the revised opaque faces.
        const UINT first=UINT(indices.size());
        indices.insert(indices.end(),body.begin(),body.end());
        if(level<3){
            const float angle=sweep/risers, rise=(upper-floor)/risers;
            Vertex wood={};
            for(int j=0;j<risers;++j){
                const int src=j*oldCount/risers;
                const float a=start-(j+.5f)*angle;
                const float old=start-(src+.5f)*sweep/oldCount;
                const float top=floor+(j+1)*rise;
                std::map<UINT,UINT> remap;
                for(UINT id:steps[src]){
                    auto it=remap.emplace(id,UINT(vertices.size()));
                    if(it.second){
                        Vertex v=vertices[id];auto& p=v.p;
                        const float x=p[0]-wellX,y=p[1]-wellY;
                        const float delta=atan2f(y*cosf(old)-x*sinf(old),x*cosf(old)+y*sinf(old));
                        const float turn=a-old+delta*(float(oldCount)/risers-1);
                        const float c=cosf(turn),s=sinf(turn),nx=v.n[0];
                        p[0]=wellX+c*x-s*y;p[1]=wellY+s*x+c*y;
                        p[2]+=top-floor-(src+1)*(upper-floor)/oldCount;
                        v.n[0]=c*nx-s*v.n[1];v.n[1]=s*nx+c*v.n[1];
                        if(role(v)==2)wood=v;
                        vertices.push_back(v);
                    }
                    indices.push_back(it.first->second);
                }
                if(level>1)continue;
                // Flush dark anti-slip nosing with one short warm marker
                // towards the wide edge. Keep the landing clear.
                const float lip=a+angle*.5f-.031f;
                auto inset=[&](float r0,float r1,float halfWidth,float z,float mat){
                    quad(at(lip-halfWidth/r0,r0,z),at(lip-halfWidth/r1,r1,z),
                         at(lip+halfWidth/r1,r1,z),at(lip+halfWidth/r0,r0,z),mat,wood);
                };
                inset(.41f,1.045f,.014f,top+.001f,steel);
                inset(.82f,1.012f,.005f,top+.002f,light);
            }
            auto rail=[&](XMFLOAT3 a,XMFLOAT3 b,float radius,float material){
                auto section=[&](XMFLOAT3 p,float t){
                    const float x=b.x-a.x,y=b.y-a.y,z=b.z-a.z;
                    const float norm=hypotf(x,y);
                    if(norm<.0001f)return XMFLOAT3{p.x+radius*cosf(t),p.y+radius*sinf(t),p.z};
                    const float inv=1/sqrtf(norm*norm+z*z);
                    const float offset=sinf(t)*z*inv;
                    return XMFLOAT3{p.x-radius*(y*cosf(t)+x*offset)/norm,
                                    p.y+radius*(x*cosf(t)-y*offset)/norm,
                                    p.z+radius*sinf(t)*norm*inv};
                };
                const int sides=level?6:10;
                for(int i=0;i<sides;++i){
                    const float p=i*XM_2PI/sides,q=(i+1)*XM_2PI/sides;
                    quad(section(a,p),section(a,q),section(b,q),section(b,p),material,wood);
                }
            };
            for(float height:{.032f,1.f}){
                auto a=left,b=end;a.z+=height;b.z+=height;
                rail(a,b,.032f,height>.5f?oak:steel);
            }
            for(int i=0;i<9;++i){
                auto p=at(-119*rad,.22f+i*.119f,upper+.033f),q=p;q.z=upper+1;
                rail(p,q,.014f,oak);
            }
        }
        l.first=first;l.count=UINT(indices.size())-first;
        const UINT begin=UINT(indices.size());
        indices.insert(indices.end(),sash.begin(),sash.end());
        leaf.levels.push_back({begin,UINT(sash.size()),UINT(indices.size()),0});
    }
    // The proxy follows the very same continuous helix as the stringer.
    house.doors.push_back(door);
    mModels.push_back(std::move(leaf));
}
