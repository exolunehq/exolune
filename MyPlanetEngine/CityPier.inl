// The terminal pier and every remote pressure lock mate to the same tube.
// Build the branches from the *loaded* kit. Socket overlap, glass ranges,
// materials, all five LODs and the authored pressure-wall proxies survive.
void City::ConnectPadPiers(std::vector<Vertex>& vertices,std::vector<UINT>& indices,
                           const std::vector<PierJoint>& joints){
    // build_lunar_tube.py: 14 m overall, 1.16 m spigot inside the next socket.
    constexpr float pitch=12.84f,half=pitch*.5f,barrel=11.68f;
    UINT tube=UINT(-1),hub=UINT(-1);
    std::vector<XMFLOAT4> pads,loose;
    for(const auto& p:mPlacements){
        const auto& m=mModels[p.model];
        if(m.name=="lunar_tube" && std::abs(m.hi.x-m.lo.x-14)<.01f)tube=p.model;
        if(m.name=="lunar_landing_pad")pads.push_back(p.instance.originYaw);
    }
    for(const auto& joint:joints)
        if(mPlacements[joint.placement].model!=tube)
            throw std::runtime_error("City pier joint requires a 14 m lunar_tube.");
    if(tube==UINT(-1) || (pads.size()<2 && joints.empty()))return;
    const auto offset=[](XMFLOAT4 q,float x,float y){
        const float c=std::cos(q.w),s=std::sin(q.w);
        return XMFLOAT2(q.x+c*x-s*y,q.y+s*x+c*y);
    };
    // Docking plane at 18.96 m, 1.04 m inside the pad's outer flange.
    constexpr float dock=18.96f+.53f;
    for(const auto& p:pads){
        std::vector<UINT> pier;
        for(;;){
            const auto next=offset(p,dock+half+float(pier.size())*pitch,0);
            UINT i=0;
            for(;i<mPlacements.size();++i){
                const auto& node=mPlacements[i];
                const auto& q=node.instance.originYaw;
                if(node.model==tube && std::hypot(q.x-next.x,q.y-next.y)<.08f &&
                   std::abs(p.z-q.z)<.04f && std::cos(q.w-p.w)>.999f)break;
            }
            if(i==mPlacements.size())break;
            pier.push_back(i);
        }
        // Keep both end sockets and the platform clear. The junction takes
        // the place of the first interior module on the terminal side.
        if(pier.size()>=3)hub=pier[pier.size()-2];
        if(pier.empty())loose.push_back(p);
    }
    // Explicit campus joints also work in scenes with no automatic pad routes.
    if(hub==UINT(-1))loose.clear();
    const XMFLOAT4 origin=hub==UINT(-1)?XMFLOAT4{}:mPlacements[hub].instance.originYaw;
    const float ca=std::cos(origin.w),sa=std::sin(origin.w);
    // Plan in the terminal pier frame: forward is away from the terminal,
    // starboard is positive. Keep the pressure shell off every other parcel.
    struct Point{float f,l;};
    auto local=[&](XMFLOAT4 q){
        const float x=q.x-origin.x,y=q.y-origin.y;
        return Point{-ca*x-sa*y,-sa*x+ca*y};
    };
    struct Route{std::vector<Point> joints;float deck,top;};
    std::vector<Route> routes;
    auto clear=[&](Point a,Point b){
        for(UINT i=0;i<mPlacements.size();++i){
            const auto& p=mPlacements[i];
            const auto& m=mModels[p.model];
            if(p.model==tube || m.parkedShuttle || Ground(m.name))continue;
            const auto q=p.instance.originYaw;
            const auto v=local(q);
            const float c=std::abs(std::cos(q.w-origin.w)),s=std::abs(std::sin(q.w-origin.w));
            const float x=std::max(-m.lo.x,m.hi.x),y=std::max(-m.lo.y,m.hi.y);
            const float dx=std::abs(v.f-.5f*(a.f+b.f))-.5f*std::abs(a.f-b.f)-x*c-y*s;
            const float dy=std::abs(v.l-.5f*(a.l+b.l))-.5f*std::abs(a.l-b.l)-y*c-x*s;
            if(std::max(dx,dy)<2.16f)return false;
        }
        return true;
    };
    // Prefer a direct elbow. Where a cargo gantry or a hangar occupies
    // the approach, bypass it by whole modules and rejoin on the lock axis.
    for(const auto& pad:loose){
        if(std::cos(pad.w-origin.w)<.999f)continue;
        Point goal=local(pad);goal.f-=dock;
        const float side=goal.l>0?1.f:-1.f;
        if(std::abs(goal.l)<4*pitch || goal.f<9*pitch || goal.f>64*pitch ||
           std::abs(goal.l)>64*pitch || std::abs(pad.z-origin.z)>4)continue;
        if(!routes.empty() && side*routes.front().joints[1].l>0)continue;
        for(int detour:{0,1,-1,2,-2,3,-3}){
            const float lane=goal.l+detour*pitch*side;
            const float bend=goal.f-4*pitch;
            if(lane*side<4*pitch || !clear({0,0},{0,lane}) ||
               !clear({0,lane},{detour?bend:goal.f-half,lane}))continue;
            Route route={{{0,0},{0,lane}},pad.z,std::min(pad.z,origin.z)+5.15f};
            if(detour){
                if(!clear({bend,lane},{bend,goal.l})||!clear({bend,goal.l},{goal.f-half,goal.l}))continue;
                route.joints.push_back({bend,lane});
                route.joints.push_back({bend,goal.l});
            }
            route.joints.push_back(goal);
            routes.push_back(route);break;
        }
        if(routes.size()==2)break;
    }
    if(routes.empty() && joints.empty())return;

    // Fit one reusable model per span pitch and rise. End fittings stay
    // level, in register with the preceding male / following female joint.
    // Corners use bisecting cuts through the tube, including its inner liner.
    // Keep an owned copy. New variants may reallocate mModels.
    const Model source=mModels[tube];
    if(!joints.empty() && (source.levels.size()!=5 || source.walkTris.empty() || source.wallTris.empty() ||
       std::any_of(source.levels.begin(),source.levels.end(),[](const Level& l){return !l.count;})))
        throw std::runtime_error("City pier joint source missing LOD or collision data.");
    struct Cut { float x,y; XMFLOAT2 turn={1,0}; }; // clip in tube space, then rotate by (cos,sin)
    auto build=[&](const char* name,float length,float rise,const std::vector<Cut>& cuts){
        if(!joints.empty() && mModels.size()>=MaxCityModels)
            throw std::runtime_error("City pier model budget exceeded.");
        Model m={};
        m.name=name;
        m.lo={1e6f,1e6f,1e6f};m.hi={-1e6f,-1e6f,-1e6f};
        auto rotate=[](float* p,XMFLOAT2 turn){
            const float u=p[0],v=p[1];
            p[0]=turn.x*u-turn.y*v;p[1]=turn.y*u+turn.x*v;
        };
        auto fit=[&](Vertex v,XMFLOAT2 turn={1,0}){
            const float t=std::max(-.5f,std::min(.5f,v.p[0]/barrel));
            v.p[0]+=(length-pitch)*t;
            v.p[2]+=rise*t;
            if(std::abs(t)<.5f){
                v.n[0]=(barrel*v.n[0]-rise*v.n[2])/(barrel+length-pitch);
            }
            const float inv=1.f/std::sqrt(std::max(1e-10f,v.n[0]*v.n[0]+v.n[1]*v.n[1]+v.n[2]*v.n[2]));
            for(auto& n:v.n)n*=inv;
            if(turn.y){rotate(v.p,turn);rotate(v.n,turn);}
            return v;
        };
        auto emit=[&](Vertex v){
            if(!joints.empty() && (vertices.size()>=MaxCityVertices || indices.size()>=MaxCityIndices))
                throw std::runtime_error("City pier geometry budget exceeded.");
            m.lo.x=std::min(m.lo.x,v.p[0]);m.lo.y=std::min(m.lo.y,v.p[1]);m.lo.z=std::min(m.lo.z,v.p[2]);
            m.hi.x=std::max(m.hi.x,v.p[0]);m.hi.y=std::max(m.hi.y,v.p[1]);m.hi.z=std::max(m.hi.z,v.p[2]);
            vertices.push_back(v);
            return UINT(vertices.size()-1);
        };
        auto interpolate=[](Vertex a,const Vertex& b,float t){
            for(int i=0;i<3;++i){
                a.p[i]+=(b.p[i]-a.p[i])*t;
                a.n[i]+=(b.n[i]-a.n[i])*t;
            }
            for(int i=0;i<2;++i){
                a.uv[i]+=(b.uv[i]-a.uv[i])*t;
                a.uv2[i]+=(b.uv2[i]-a.uv2[i])*t;
            }
            a.ambient+=(b.ambient-a.ambient)*t;
            return a;
        };
        auto clip=[&](Vertex a,Vertex b,Vertex c,auto triangle){
            for(const auto& plane:cuts){
                Vertex poly[6]={a,b,c},tmp[6];
                int n=3;
                // The fourth arm of a cross requires two cuts per piece.
                // A tee has a complete wall on the unbranched side.
                auto slice=[&](float x,float y){
                    int k=0;
                    for(int i=0;i<n;++i){
                        const auto& u=poly[i];const auto& v=poly[(i+1)%n];
                        const float du=x*u.p[0]+y*u.p[1],dv=x*v.p[0]+y*v.p[1];
                        if(du>=0)tmp[k++]=u;
                        if(du*dv<0)tmp[k++]=interpolate(u,v,du/(du-dv));
                    }
                    n=k;
                    for(int i=0;i<n;++i)poly[i]=tmp[i];
                };
                if(!plane.y){slice(plane.x,-1);slice(plane.x,1);}
                else {
                    slice(plane.x,plane.y);
                    if(cuts.size()==3)slice(plane.x,0);
                }
                for(int i=0;i<n;++i)poly[i]=fit(poly[i],plane.turn);
                for(int i=2;i<n;++i)triangle(poly[0],poly[i-1],poly[i]);
            }
        };
        for(const auto& l:source.levels){
            auto range=[&](UINT first,UINT count){
                if(!count)return;
                if(cuts.empty()){
                    if(!joints.empty() && indices.size()+count>MaxCityIndices)
                        throw std::runtime_error("City pier index budget exceeded.");
                    auto bounds=std::minmax_element(indices.begin()+first,indices.begin()+first+count);
                    const UINT start=*bounds.first;
                    std::vector<UINT> ids(*bounds.second-start+1,UINT(-1));
                    for(UINT i=first;i<first+count;++i){
                        const UINT src=indices[i];auto& dest=ids[src-start];
                        if(dest==UINT(-1))dest=emit(fit(vertices[src]));
                        indices.push_back(dest);
                    }
                } else for(UINT i=first;i<first+count;i+=3){
                    clip(vertices[indices[i]],vertices[indices[i+1]],vertices[indices[i+2]],
                         [&](Vertex a,Vertex b,Vertex c){
                             indices.push_back(emit(a));indices.push_back(emit(b));indices.push_back(emit(c));
                         });
                }
            };
            const UINT first=UINT(indices.size());
            range(l.first,l.count);
            const UINT glass=UINT(indices.size());
            range(l.glassFirst,l.glassCount);
            m.levels.push_back({first,glass-first,glass,UINT(indices.size())-glass});
        }
        auto proxy=[&](const std::vector<Tri>& from,std::vector<Tri>& to){
            for(const auto& t:from){
                Vertex a={{t.a.x,t.a.y,t.a.z}},b={{t.b.x,t.b.y,t.b.z}},c={{t.c.x,t.c.y,t.c.z}};
                auto add=[&](Vertex u,Vertex v,Vertex w){
                    if(!joints.empty() && to.size()>=MaxCityContacts)
                        throw std::runtime_error("City pier collision budget exceeded.");
                    to.push_back({XMFLOAT3(u.p),XMFLOAT3(v.p),XMFLOAT3(w.p)});
                };
                if(cuts.empty())add(fit(a),fit(b),fit(c));
                else clip(a,b,c,add);
            }
        };
        proxy(source.walkTris,m.walkTris);proxy(source.wallTris,m.wallTris);
        mModels.push_back(std::move(m));
        return UINT(mModels.size()-1);
    };

    // Campus sockets face -X on entry and +X on exit. The two halves of
    // an elbow meet on x + tan(angle/2)*y = 0 in the incoming frame.
    // Unlike the pad routes, these branches point out along their own +X.
    std::map<std::pair<UINT,float>,UINT> variants;
    for(const auto& joint:joints){
        if(!routes.empty() && joint.placement==hub)
            throw std::runtime_error("City pier joint overlaps the automatic pad junction.");
        const float side=joint.angle>0?1.f:-1.f;
        const bool rightAngle=std::abs(std::abs(joint.angle)-XM_PIDIV2)<=1e-6f;
        const float angle=rightAngle?side*XM_PIDIV2:joint.angle;
        const auto key=std::make_pair(joint.kind,angle);
        auto found=variants.find(key);
        if(found==variants.end()){
            UINT model;
            if(joint.kind==PierJoint::Elbow){
                const float t=rightAngle?side:std::tan(.5f*angle);
                const XMFLOAT2 turn=rightAngle?XMFLOAT2{0,side}:XMFLOAT2{std::cos(angle),std::sin(angle)};
                model=build("lunar_pier_elbow",pitch,0,{{-1,-t},{1,-t,turn}});
            } else {
                model=build("lunar_pier_junction",pitch,0,{{-1,-side},{1,-side},{1,0,{0,side}}});
            }
            found=variants.emplace(key,model).first;
        }
        mPlacements[joint.placement].model=found->second;
    }
    if(routes.empty())return;

    // One faceted pedestal under each module's steel saddle. Its shaft
    // descends past the rough regolith, leaving the space between piers
    // open to rovers. One mesh for all piers, including the contact faces.
    auto pedestal=[&](){
        Model m={};
        m.name="lunar_pier_foot";m.lo={-.64f,-1.79f,-16};m.hi={.64f,1.79f,.06f};
        const auto& l=source.levels.front();
        float finish=vertices[indices[l.first]].material;
        for(UINT i=l.first;i<l.first+l.count;++i){
            const auto v=vertices[indices[i]];
            if(v.p[2]<.025f && std::abs(v.p[0])<.7f && std::abs(v.p[1])<1.85f){finish=v.material;break;}
        }
        const UINT first=UINT(indices.size());
        const XMFLOAT2 outline[]={{1,.84f},{.78f,1},{-.78f,1},{-1,.84f},{-1,-.84f},{-.78f,-1},{.78f,-1},{1,-.84f}};
        const XMFLOAT3 profile[]={{.43f,.93f,-16},{.43f,.93f,-.79f},{.46f,1.02f,-.69f},
                                  {.61f,1.73f,-.19f},{.64f,1.79f,-.14f},{.64f,1.79f,.06f}};
        for(int i=0;i<8;++i)for(int j=0;j<5;++j){
            auto p=[&](int a,int b){
                const auto o=outline[a%8];const auto s=profile[b];
                return XMFLOAT3{o.x*s.x,o.y*s.y,s.z};
            };
            auto a=p(i,j),b=p(i+1,j),c=p(i+1,j+1),d=p(i,j+1);
            m.wallTris.push_back({a,b,c});m.wallTris.push_back({a,c,d});
            XMFLOAT3 n;
            XMStoreFloat3(&n,XMVector3Normalize(XMVector3Cross(
                XMVectorSubtract(XMLoadFloat3(&b),XMLoadFloat3(&a)),
                XMVectorSubtract(XMLoadFloat3(&d),XMLoadFloat3(&a)))));
            const UINT v=UINT(vertices.size());
            for(auto q:{a,b,c,d})
                vertices.push_back({{q.x,q.y,q.z},{n.x,n.y,n.z},{q.x+q.y,q.z},finish,.72f,{}});
            indices.insert(indices.end(),{v,v+1,v+2,v,v+2,v+3});
        }
        m.levels.push_back({first,UINT(indices.size())-first,UINT(indices.size()),0});
        mModels.push_back(std::move(m));return UINT(mModels.size()-1);
    };
    const UINT foot=pedestal();
    const float side=routes.front().joints[1].l>0?1.f:-1.f;
    const float bound=routes.size()==2?0.f:-side;
    std::vector<Cut> arms={{1,bound},{-1,bound},{-1,0,{0,-side}}};
    if(routes.size()==2)arms.push_back({-1,0,{0,side}});
    mPlacements[hub].model=build("lunar_pier_junction",pitch,0,arms);
    UINT elbows[]={UINT(-1),UINT(-1)};
    auto place=[&](UINT model,Point p,float z,float yaw){
        const auto w=offset(origin,-p.f,p.l);
        mPlacements.push_back({model,{{w.x,w.y,z,yaw},{1,1,0,0},{0,0,0,0}}});
        mPlacements.push_back({foot,{{w.x,w.y,z,yaw},{1,1,0,0},{0,0,0,0}}});
    };
    for(const auto& route:routes){
        const auto& path=route.joints;
        float z=origin.z;
        for(size_t j=1;j<path.size();++j){
            const auto a=path[j-1],b=path[j];
            const bool last=j+1==path.size();
            const float length=std::hypot(b.f-a.f,b.l-a.l);
            const float df=(b.f-a.f)/length,dl=(b.l-a.l)/length;
            const float yaw=origin.w+std::atan2(-dl,df);
            const float span=length-half-(last?0:half);
            const float end=last?route.deck:route.top;
            if(span>.05f){
                const int n=std::max(1,int(std::round(span/pitch)));
                const float step=span/n,dh=(end-z)/n;
                const UINT id=std::abs(step-pitch)<.0001f && dh==0 ? tube :
                    build("lunar_pier_span",step,-dh,{});
                for(int i=0;i<n;++i){
                    const float t=half+(i+.5f)*step;
                    place(id,{a.f+t*df,a.l+t*dl},z+(i+.5f)*dh,yaw);
                }
            }
            z=end;
            if(!last){
                const auto c=path[j+1];
                const float dir=dl*(c.f-b.f)-df*(c.l-b.l)>0?1.f:-1.f;
                UINT& elbow=elbows[dir>0];
                if(elbow==UINT(-1))elbow=build("lunar_pier_elbow",pitch,0,{{1,dir},{-1,dir,{0,dir}}});
                place(elbow,b,z,yaw);
            }
        }
    }
}
