// Included by City.cpp and the walking probes. Furniture comes from the same
// instanced LOD0 mesh and local transform on every floor, regardless of render LOD.
void City::BuildFurniture(const std::vector<Vertex>& vertices,const std::vector<UINT>& indices) {
    if(!(mLandGrid.z>0))return;
    mContactShapes.resize(mModels.size());
    mSolidCells.resize(MaskSide*MaskSide);
    const float cell=ContactShape::Cell;
    for(UINT id=0;id<mModels.size();++id){
        const auto& m=mModels[id];auto& shape=mContactShapes[id];
        const float width=m.hi.x-m.lo.x,depth=m.hi.y-m.lo.y;
        // Ignore small tabletop dressing, foliage, suspended fittings and the buildings' own hulls.
        if(!m.walkTris.empty()||!m.wallTris.empty()||Ground(m.name)||m.name.rfind("prop_garden_",0)==0||
           m.hi.z<.27f||!m.FurnitureSize()||width<.12f||depth<.12f||
           m.name.find("fern")!=std::string::npos||m.name.find("calathea")!=std::string::npos)continue;
        // Author only the local plan. The nominal front is -Y.
        if(m.name=="prop_custom_curved_sofa")shape.seats={{-1.03f,-.15f},{0,.09f},{1.03f,-.15f}};
        if(m.name=="prop_modern_arm_chair_01"||m.name=="prop_mid_century_lounge_chair")shape.seats={{0,-.08f}};
        if(m.name=="prop_custom_dining_chair")shape.seats={{0,-.02f}};
        if(m.name=="planted_bench"||m.name=="planted_bench_wild"){
            const float side=m.name=="planted_bench"?1.f:-1.f;
            shape.publicBench=true;
            shape.seats={{side*.30f,-.12f},{side*1.03f,-.12f}};
        }
        shape.width=int(width/cell)+1;shape.height=int(depth/cell)+1;
        shape.spans.assign(shape.width*shape.height,XMFLOAT2(1e6f,-1e6f));
        const auto& level=m.levels.front();
        // Sample both the edges and interior of triangles. A vertical post has
        // zero projected area, and a canopy does not fill the space beneath it.
        for(UINT t=level.first;t<level.first+level.count;t+=3){
            const auto& a=vertices[indices[t]].p;
            const auto& b=vertices[indices[t+1]].p;
            const auto& c=vertices[indices[t+2]].p;
            if(std::min({a[2],b[2],c[2]})>2.2f)continue;
            const auto length=[](const float* p,const float* q){return std::max(fabsf(q[0]-p[0]),fabsf(q[1]-p[1]));};
            const int n=std::min(512,1+int(std::max({length(a,b),length(a,c),length(b,c)})/(cell*.75f)));
            for(int j=0;j<=n;++j)for(int i=0;i+j<=n;++i){
                auto sample=[&](int axis){return a[axis]+((b[axis]-a[axis])*i+(c[axis]-a[axis])*j)/n;};
                const int u=int((sample(0)-m.lo.x)/cell),v=int((sample(1)-m.lo.y)/cell);
                if(u<0||u>=shape.width||v<0||v>=shape.height)continue;
                auto& z=shape.spans[v*shape.width+u];const float h=sample(2);
                z.x=std::min(z.x,h);z.y=std::max(z.y,h);
            }
        }
        // Fit each cushion to the top of a 21 cm patch. A median bridges
        // plank gaps and upholstery seams. Reject missing or covered seats.
        // Only steer a curved row. A single seat or a straight row has
        // a reliable authored front even if one armrest is asymmetric.
        const auto row=shape.seats;
        auto unsupported=[&](Cushion& seat){
            const int u=int((seat.x-m.lo.x)/cell),v=int((seat.y-m.lo.y)/cell);
            float samples[9];int count=0;
            for(int j=std::max(0,v-1);j<=std::min(v+1,shape.height-1);++j)
                for(int i=std::max(0,u-1);i<=std::min(u+1,shape.width-1);++i){
                    const float top=shape.spans[j*shape.width+i].y;
                    if(top>=.28f&&top<=.66f)samples[count++]=top;
                }
            if(count<5)return true;
            std::sort(samples,samples+count);
            seat.z=samples[count/2];
            // Find the clear edge for both shins in the actual mesh. A
            // curved row can have a different normal at each cushion. Favour
            // the authored front on a straight row and across plank gaps.
            float bend=0;
            for(const auto& other:row){
                const float dx=other.x-seat.x;
                if(fabsf(dx)>cell)bend+=(other.y-seat.y)/dx;
            }
            if(fabsf(bend)<.05f)return false;
            float best=1.e6f;
            for(int a=-12;a<=12;++a){
                if(a*bend<0)continue;
                const float angle=a*.08726646f, s=sinf(angle),c=cosf(angle);
                float cost=.35f*angle*angle;
                for(float side:{-.21f,-.12f,.12f,.21f}){
                    for(int step=0;step<16;++step){
                        const float d=.16f+step*cell*.5f;
                        const int i=int(floorf((seat.x+side*c+d*s-m.lo.x)/cell));
                        const int j=int(floorf((seat.y+side*s-d*c-m.lo.y)/cell));
                        if(i<0||j<0||i>=shape.width||j>=shape.height)continue;
                        const float top=shape.spans[j*shape.width+i].y;
                        if(top>seat.z+.10f)cost+=.25f;
                        if(top>.18f)cost+=std::max(0.f,d-.31f);
                    }
                }
                if(cost<best){best=cost;seat.frontX=s;seat.frontY=-c;}
            }
            return false;
        };
        shape.seats.erase(std::remove_if(shape.seats.begin(),shape.seats.end(),unsupported),shape.seats.end());
    }
    auto add=[&](UINT id,float x,float y,float z,float yaw,float scale){
        if(!mContactShapes[id].width)return;
        const auto& m=mModels[id];
        const double r=scale*std::hypot(std::max(fabs(m.lo.x),fabs(m.hi.x)),std::max(fabs(m.lo.y),fabs(m.hi.y)))+1.75;
        const UINT index=UINT(mSolids.size());
        mSolids.push_back({id,x,y,z,cosf(yaw),sinf(yaw),scale});
        for(int j=std::max(0,int(floor((y-r-mLandGrid.y)/mLandGrid.z)));j<=std::min(int(MaskSide)-1,int(floor((y+r-mLandGrid.y)/mLandGrid.z)));++j)
            for(int i=std::max(0,int(floor((x-r-mLandGrid.x)/mLandGrid.z)));i<=std::min(int(MaskSide)-1,int(floor((x+r-mLandGrid.x)/mLandGrid.z)));++i)
                mSolidCells[j*MaskSide+i].push_back(index);
    };
    for(const auto& p:mPlacements){
        const auto& q=p.instance.originYaw;
        add(p.model,q.x,q.y,q.z,q.w,1);
        const float c=cosf(q.w),s=sinf(q.w);
        for(const auto& prop:mModels[p.model].props)
            add(prop.model,q.x+c*prop.pos.x-s*prop.pos.y,q.y+s*prop.pos.x+c*prop.pos.y,
                q.z+prop.pos.z,q.w+prop.yaw,prop.scale);
    }
}

const std::vector<UINT>& City::FurnitureAt(double x,double y) const {
    static const std::vector<UINT> none;
    if(mSolidCells.empty())return none;
    const int i=int(floor((x-mLandGrid.x)/mLandGrid.z)),j=int(floor((y-mLandGrid.y)/mLandGrid.z));
    if(i<0||j<0||i>=int(MaskSide)||j>=int(MaskSide))return none;
    return mSolidCells[j*MaskSide+i];
}

double City::FurnitureDistance(const Solid& item,double x,double y,double elevation) const {
    const auto& m=mModels[item.model];const auto& shape=mContactShapes[item.model];
    const double low=(elevation+.16-item.z)/item.scale,high=(elevation+1.68-item.z)/item.scale;
    if(low>m.hi.z||high<m.lo.z)return 1e9;
    const double cell=ContactShape::Cell;
    const double u=((x-item.x)*item.c+(y-item.y)*item.s)/item.scale-m.lo.x;
    const double v=((y-item.y)*item.c-(x-item.x)*item.s)/item.scale-m.lo.y;
    double best=1e9;
    // Include a seated occupant's knees in the low furniture collision.
    if(item.occupied&&low<.7)for(UINT j=0;j<shape.seats.size();++j){
        if(!(item.occupied&(1u<<j)))continue;
        const auto& seat=shape.seats[j];
        const double dx=u+m.lo.x-seat.x-seat.frontX*.45/item.scale;
        const double dy=v+m.lo.y-seat.y-seat.frontY*.45/item.scale;
        const double clearance=std::max(0.,std::hypot(dx,dy)-.20/item.scale);
        best=std::min(best,clearance*clearance);
    }
    const double r=.30/item.scale;
    if(u< -r||v< -r||u>m.hi.x-m.lo.x+r||v>m.hi.y-m.lo.y+r)return best*item.scale*item.scale;
    for(int j=std::max(0,int((v-r)/cell));j<=std::min(shape.height-1,int((v+r)/cell));++j)
        for(int i=std::max(0,int((u-r)/cell));i<=std::min(shape.width-1,int((u+r)/cell));++i){
            const auto& z=shape.spans[j*shape.width+i];
            if(z.y<low||z.x>high)continue;
            const double du=std::max(0.,fabs(u-(i+.5)*cell)-cell*.5);
            const double dv=std::max(0.,fabs(v-(j+.5)*cell)-cell*.5);
            best=std::min(best,du*du+dv*dv);
        }
    return best*item.scale*item.scale;
}

City::SeatQuery City::SeatAt(const Solid& item,const Cushion& seat) {
    const XMFLOAT3 contact={item.x+item.scale*(seat.x*item.c-seat.y*item.s),
                            item.y+item.scale*(seat.x*item.s+seat.y*item.c),
                            item.z+item.scale*seat.z};
    // The cushion scales with the prop, the seated observer does not.
    constexpr float seatedEyes=.785f;
    const XMFLOAT3 front={seat.frontX*item.c-seat.frontY*item.s,seat.frontX*item.s+seat.frontY*item.c,0};
    return {true,{contact.x,contact.y,contact.z+seatedEyes},front,contact,item.z};
}

City::SeatQuery City::ReserveBench(const XMFLOAT3& hint) {
    // Character banks outlive individual layouts. Use their waypoints only
    // to select the local cluster, never as the pose of a seated actor.
    SeatQuery result;
    double best=40.*40.;
    UINT solid=0,slot=0;
    for(UINT i=0;i<mSolids.size();++i){
        const auto& item=mSolids[i];
        const auto& shape=mContactShapes[item.model];
        if(!shape.publicBench||fabsf(item.z-hint.z)>1.f)continue;
        for(UINT j=0;j<shape.seats.size();++j){
            if(item.occupied&(1u<<j))continue;
            const auto pose=SeatAt(item,shape.seats[j]);
            const auto& p=pose.contact;
            const double dx=p.x-hint.x,dy=p.y-hint.y,d=dx*dx+dy*dy;
            if(d>=best)continue;
            double x=p.x+.75*pose.forward.x,y=p.y+.75*pose.forward.y;
            if(ResolveMovement(p.x,p.y,x,y,item.z,i))continue;
            best=d;solid=i;slot=j;result=pose;
        }
    }
    if(result.found)mSolids[solid].occupied|=1u<<slot;
    return result;
}

bool City::InReachOfFurniture(const XMFLOAT3& point,float yaw) const {
    for(float d=.25f;d<1.f;d+=.15f){
        const double x=point.x+d*cosf(yaw),y=point.y+d*sinf(yaw);
        for(UINT index:FurnitureAt(x,y))
            if(FurnitureDistance(mSolids[index],x,y,point.z)<.12*.12)return true;
    }
    return false;
}

// Fit the authored crowd once, after all bench reservations. Keep clear
// routes intact. Test the closing span as walkers loop back to the start.
bool City::FitCrowdPath(std::vector<XMFLOAT3>& path) const {
    auto clear=[&](const XMFLOAT3& a,const XMFLOAT3& b){
        double x=b.x,y=b.y;
        return !ResolveMovement(a.x,a.y,x,y,a.z);
    };
    auto freeSpot=[&](const XMFLOAT3& p){
        for(UINT index:FurnitureAt(p.x,p.y)){
            const auto& item=mSolids[index];
            if(FurnitureDistance(item,p.x,p.y,p.z)<.29*.29)return false;
            // Keep stationary bystanders out of the apron where seatmates
            // stretch their legs. A passing walker only needs knee clearance.
            if(path.size()!=1||!item.occupied||fabsf(p.z-item.z)>1.f)continue;
            const auto& seats=mContactShapes[item.model].seats;
            for(UINT j=0;j<seats.size();++j)if(item.occupied&(1u<<j)){
                const auto pose=SeatAt(item,seats[j]);
                if(std::hypot(p.x-pose.contact.x-.62f*pose.forward.x,
                              p.y-pose.contact.y-.62f*pose.forward.y)<1.02f)return false;
            }
        }
        return clear(p,p);
    };
    for(auto& p:path){
        if(freeSpot(p))continue;
        bool found=false;
        for(int ring=1;ring<=8&&!found;++ring)for(int j=0;j<16;++j){
            const float angle=j*.39269908f;
            XMFLOAT3 q={p.x+.25f*ring*cosf(angle),p.y+.25f*ring*sinf(angle),p.z};
            double floor;
            if(!Surface(q.x,q.y,p.z,floor,.28)||fabs(floor-p.z)>.28)continue;
            q.z=float(floor);
            if(freeSpot(q)){p=q;found=true;break;}
        }
        if(!found)return false;
    }
    if(path.size()<2)return true;
    std::vector<XMFLOAT3> fitted;
    for(size_t i=0;i<path.size();++i){
        const auto& a=path[i];
        const auto& b=path[(i+1)%path.size()];
        fitted.push_back(a);
        if(clear(a,b))continue;
        const float dx=b.x-a.x,dy=b.y-a.y,length=std::hypot(dx,dy);
        if(length<.01f)return false;
        bool found=false;
        for(int j=1;j<=6&&!found;++j)for(float t:{.5f,.25f,.75f,.125f,.875f}){
            for(float side:{1.f,-1.f}){
                const float s=.5f*j*side/length;
                XMFLOAT3 q={a.x+t*dx-s*dy,a.y+t*dy+s*dx,a.z+t*(b.z-a.z)};
                if(!freeSpot(q)||!clear(a,q)||!clear(q,b))continue;
                fitted.push_back(q);
                found=true;break;
            }
            if(found)break;
        }
        if(!found)return false;
    }
    path.swap(fitted);
    return true;
}

City::SeatQuery City::FindSeat(double x,double y,double ground,const XMFLOAT3& forward) const {
    SeatQuery q;
    const double horizon=std::hypot(forward.x,forward.y);
    double best=1e9;
    for(UINT index:FurnitureAt(x,y)){
        const auto& item=mSolids[index];
        if(fabs(item.z-ground)>.29)continue;
        const auto& seats=mContactShapes[item.model].seats;
        for(UINT j=0;j<seats.size();++j){
            if(item.occupied&(1u<<j))continue;
            const auto pose=SeatAt(item,seats[j]);
            const float sx=pose.contact.x,sy=pose.contact.y;
            const float fx=pose.forward.x,fy=pose.forward.y;
            const double dx=sx-x,dy=sy-y,d=std::hypot(dx,dy);
            const double back=dx*fx+dy*fy;
            if(d>1.65||d<.05||back>.24||horizon<.03||forward.z>.55f)continue;
            const double facing=(dx*forward.x+dy*forward.y)/(d*horizon);
            const double score=d+2*(1-facing);
            if(facing<.72||score>=best)continue;
            // Keep the walker's grounded exit. The whole approach must clear
            // other solids, the doors in their current pose and all wall slices.
            double tx=sx,ty=sy;
            if(ResolveMovement(x,y,tx,ty,ground,index))continue;
            best=score;
            q=pose;
        }
    }
    return q;
}
