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
           m.hi.z<.27f||m.hi.z>6||width<.12f||depth<.12f||width>16||depth>16||
           m.name.find("fern")!=std::string::npos||m.name.find("calathea")!=std::string::npos)continue;
        // Local cushion centres and facing in the source meshes. The planter
        // occupies the other end of each asymmetric bench.
        if(m.name=="prop_custom_curved_sofa")shape.seats={{-1.03f,-.15f,.48f,-1},{0,.09f,.48f,-1},{1.03f,-.15f,.48f,-1}};
        if(m.name=="prop_modern_arm_chair_01")shape.seats={{0,-.08f,.54f,-1}};
        if(m.name=="prop_mid_century_lounge_chair")shape.seats={{0,-.08f,.44f,-1}};
        if(m.name=="prop_custom_dining_chair")shape.seats={{0,-.02f,.48f,-1}};
        if(m.name=="planted_bench"||m.name=="planted_bench_wild"){
            // The timber slats are opposite the planted end. Both backs are on +Y.
            const float side=m.name=="planted_bench"?1.f:-1.f;
            // The low ceramic return above the slats is only 1 m high. Sit
            // on the front slat and lean out past the lip, clear of the shell.
            const float edge=m.lo.y*.63f,lean=edge-m.lo.y+.14f;
            shape.seats={{side*.30f,edge,.45f,-1,lean},{side*1.03f,edge,.46f,-1,lean}};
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
    const double r=.30/item.scale;
    if(u< -r||v< -r||u>m.hi.x-m.lo.x+r||v>m.hi.y-m.lo.y+r)return 1e9;
    double best=1e9;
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

City::SeatQuery City::FindSeat(double x,double y,double ground,const XMFLOAT3& forward) const {
    SeatQuery q;
    const double horizon=std::hypot(forward.x,forward.y);
    double best=1e9;
    for(UINT index:FurnitureAt(x,y)){
        const auto& item=mSolids[index];
        if(fabs(item.z-ground)>.29)continue;
        for(const auto& seat:mContactShapes[item.model].seats){
            const float sx=item.x+item.scale*(seat.x*item.c-seat.y*item.s);
            const float sy=item.y+item.scale*(seat.x*item.s+seat.y*item.c);
            const float fx=-seat.direction*item.s,fy=seat.direction*item.c;
            const double dx=sx-x,dy=sy-y,d=std::hypot(dx,dy);
            const double back=dx*fx+dy*fy;
            if(d>1.65||d<.05||back>(seat.lean>0?-.48:.24)||horizon<.03||forward.z>.55f)continue;
            const double facing=(dx*forward.x+dy*forward.y)/(d*horizon);
            const double score=d+2*(1-facing);
            if(facing<.72||score>=best)continue;
            // Keep the walker's grounded exit. The whole approach must clear
            // other solids, the doors in their current pose and all wall slices.
            double tx=sx,ty=sy;
            if(ResolveMovement(x,y,tx,ty,ground,index))continue;
            best=score;
            const float lean=item.scale*seat.lean;
            const float height=item.z+item.scale*seat.z+sqrtf(std::max(.25f,.765f*.765f-lean*lean));
            q={true,{sx+fx*lean,sy+fy*lean,height},{fx,fy,0}};
        }
    }
    return q;
}
