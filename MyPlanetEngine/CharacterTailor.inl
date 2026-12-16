#include "CharacterHands.inl"

// Close character finish. Build one private rest range during bank upload.
// All views, including the owner's shadow, use the same deformation each frame.
void Characters::TailorPlayer(std::vector<RestVertex>& vertices, std::vector<uint32_t>& indices) {
    const auto& m = mModels[mPlayer.model];
    auto point = [](const float* v) { return Vec3d{v[0], v[1], v[2]}; };
    auto store = [](float* v, Vec3d p) { v[0] = float(p.x); v[1] = float(p.y); v[2] = float(p.z); };
    auto smooth = [](double x) {
        x = std::min(1., std::max(0., x));
        return x*x*(3.-2.*x);
    };
    auto joint = [&](const std::string& part) {
        auto it = std::find(mJointNames.begin(), mJointNames.end(), "mixamorig:" + part);
        return it == mJointNames.end() ? -1 : int(it - mJointNames.begin());
    };
    auto pivot = [&](int id) {
        XMFLOAT4X4 v;
        std::memcpy(&v, m.invBind[id].c, sizeof(v));
        XMStoreFloat4x4(&v, XMMatrixInverse(nullptr, XMLoadFloat4x4(&v)));
        return Vec3d{v._41, v._42, v._43};
    };

    // The knee and elbow patches on the crew mesh can span 11 cm in one
    // triangle. Taper the weight field on either side of the joint and split
    // the long edges before skinning. The original boot and grip are retained.
    struct Bend { int parent, child; Vec3d centre, axis; double radius; };
    std::vector<Bend> bends;
    struct Tip { Vec3d centre, along, across, dorsal; double width; };
    std::vector<Tip> tips;
    struct Digit { Vec3d base, middle, end, wrist, back; };
    std::vector<Digit> digits;
    std::vector<bool> hand(mJointCount);
    for (uint32_t j=0; j<mJointCount; ++j) hand[j] = mJointNames[j].find("Hand") != std::string::npos;
    for (const std::string side : {"Left", "Right"}) {
        auto add = [&](int a, int b, int c, double radius) {
            if (a<0 || b<0 || c<0) return;
            bends.push_back({a, b, pivot(b), Normalize(pivot(a)-pivot(c)), radius});
        };
        add(joint(side+"UpLeg"), joint(side+"Leg"), joint(side+"Foot"), .071);
        add(joint(side+"Arm"), joint(side+"ForeArm"), joint(side+"Hand"), .054);
        const auto prefix = side+"Hand";
        const int wrist=joint(prefix), index=joint(prefix+"Index1"), pinky=joint(prefix+"Pinky1");
        if (wrist<0 || index<0 || pinky<0) continue;
        const Vec3d reach=(pivot(index)+pivot(pinky))*.5-pivot(wrist);
        const Vec3d back=Normalize(Cross(reach,pivot(index)-pivot(pinky)))*(side=="Left"?-1.:1.);
        for (const std::string finger : {"Index","Middle","Ring","Pinky","Thumb"}) {
            const int a=joint(prefix+finger+"2"), b=joint(prefix+finger+"3");
            if (a<0 || b<0) continue;
            const auto along=Normalize(pivot(b)-pivot(a));
            const Vec3d dorsal=finger=="Thumb"?Normalize(pivot(index)-pivot(pinky)):back;
            const auto across=Normalize(Cross(along,dorsal));
            const auto normal=Cross(across,along);
            const int root=joint(prefix+finger+"1");
            if (root>=0) digits.push_back({pivot(root),pivot(a),pivot(b),pivot(wrist),normal});
            // Centre the nail on the dorsal surface of this fingertip. Both
            // hands have asymmetric bind offsets and phalanx lengths.
            double end=0;
            Vec3d centre={};
            double total=0;
            for (uint32_t j=0; j<m.vertexCount; ++j) {
                const auto& v=vertices[m.firstVertex+j];
                if (v.joints[0]!=b || v.weights[0]<.6f) continue;
                const auto d=point(v.pos)-pivot(b);
                end=std::max(end,Dot(d,along));
                const double w=std::max(0.,Dot(point(v.normal),normal));
                centre=centre+d*w;
                total+=w;
            }
            if (total>0 && end>.01 && end<.045)
                tips.push_back({pivot(b)+along*(end*.66)+across*(Dot(centre,across)/total),
                                along,across,normal,finger=="Thumb"?.007:.0058});
        }
    }

    std::vector<RestVertex> local(vertices.begin()+m.firstVertex, vertices.begin()+m.firstVertex+m.vertexCount);
    std::vector<int> patch(m.vertexCount,-1);
    for (uint32_t i=0; i<m.vertexCount; ++i) {
        auto& v=local[i];
        const Vec3d p=point(v.pos), n=point(v.normal);
        double skin=0, nail=0;
        for (int k=0; k<4; ++k) if (hand[v.joints[k]]) skin+=v.weights[k];
        if (skin>.1) for (const auto& tip : tips) {
            const auto d=p-tip.centre;
            const double x=Dot(d,tip.across)/tip.width, y=Dot(d,tip.along)/.0075;
            if (std::abs(Dot(d,tip.dorsal))<.021)
                nail=std::max(nail,smooth((1.55-x*x-y*y)/1.1)*smooth((Dot(n,tip.dorsal)-.1)/.55));
        }
        // Pigmentation at the knuckles and the four broad dorsal tendons.
        // Store coverage in bind space to keep marks attached through flexion.
        double knuckle=0, tendon=0;
        if (skin>.1) for (const auto& digit : digits) {
            const auto back=digit.back;
            const double dorsal=smooth((Dot(n,back)+.1)/.85);
            const double proximal=Length(p-digit.base);
            const double distal=std::min(Length(p-digit.middle),Length(p-digit.end));
            knuckle=std::max(knuckle,dorsal*std::max(smooth((.030-proximal)/.017),smooth((.018-distal)/.010)));
            const auto a=digit.base, b=digit.wrist*.73+digit.base*.27;
            const auto ab=b-a;
            const double t=Dot(p-a,ab)/std::max(.0001,Dot(ab,ab));
            if (t>0 && t<1.) {
                const double across=std::abs(Dot(p-a,Normalize(Cross(ab,back))));
                tendon=std::max(tendon,dorsal*smooth(1.-across/.011)*smooth(t*6.)*smooth((1.-t)*3.));
            }
        }
        auto pack=[](double mask){return uint32_t(255.*std::min(mask,1.)+.5);};
        v.pad=pack(skin) | (pack(nail)<<8) | (pack(knuckle)<<16) | (pack(tendon)<<24);
        for (int j=0; j<int(bends.size()); ++j) {
            const auto& b=bends[j];
            if (v.joints[0]!=b.parent && v.joints[0]!=b.child) continue;
            const auto d=p-b.centre;
            const double axial=Dot(d,b.axis);
            if (std::abs(axial)>2.25*b.radius) continue;
            const Vec3d radial=d-b.axis*axial;
            const double radius=Length(radial);
            if (radius<.4*b.radius || radius>1.8*b.radius) continue;
            patch[i]=j;
            // Keep the jacket and boot cut unchanged outside the bend.
            const double blend=smooth((2.05-std::abs(axial)/b.radius)/1.25);
            const Vec3d direction=radial*(1./radius);
            store(v.pos,p+direction*((b.radius-radius)*.52*blend));
            store(v.normal,Normalize(n+direction*(1.55*blend)));
            break;
        }
    }

    std::unordered_map<uint64_t,uint32_t> edges;
    auto edge = [&](uint32_t a, uint32_t b) {
        if (a>b) std::swap(a,b);
        const uint64_t key=uint64_t(a)<<32|b;
        auto found=edges.find(key);
        if (found!=edges.end()) return found->second;
        const auto& u=local[a]; const auto& v=local[b];
        RestVertex mid=u;
        const Vec3d p=point(u.pos), q=point(v.pos), n=point(u.normal), t=point(v.normal);
        // Cubic point-normal midpoint. Shared endpoints also yield identical
        // geometry across split texture charts.
        store(mid.pos,(p+q)*.5+(t*Dot(q-p,t)-n*Dot(q-p,n))*.125);
        store(mid.normal,Normalize(n+t));
        for (int k=0; k<2; ++k) mid.uv[k]=.5f*(u.uv[k]+v.uv[k]);
        for (int k=0; k<3; ++k) mid.tangent[k]=.5f*(u.tangent[k]+v.tangent[k]);
        uint32_t id=uint32_t(local.size());
        local.push_back(mid);
        patch.push_back(patch[a]);
        edges.emplace(key,id);
        return id;
    };
    std::vector<uint32_t> refined, head;
    auto split = [&](auto& self, uint32_t a, uint32_t b, uint32_t c, unsigned depth) -> void {
        const uint32_t tri[]={a,b,c,a,b};
        int longest=-1;
        double maxLength=.017;
        for (int k=0; k<3; ++k) {
            const uint32_t i=tri[k], j=tri[k+1];
            if (patch[i]<0 || patch[i]!=patch[j]) continue;
            const double length=Length(point(local[i].pos)-point(local[j].pos));
            if (length>maxLength) { longest=k; maxLength=length; }
        }
        if (longest<0 || depth>=15) {
            refined.insert(refined.end(),{a,b,c});
            return;
        }
        const uint32_t i=tri[longest], j=tri[longest+1], k=tri[longest+2], h=edge(i,j);
        self(self,i,h,k,depth+1);
        self(self,h,j,k,depth+1);
    };
    // PreparePlayer kept the original triangle order in the owner subset.
    // Append the excluded triangles only to the complete shadow range.
    uint32_t next=mLocalFirst;
    for (uint32_t i=m.firstIndex; i<m.firstIndex+m.indexCount; i+=3) {
        if (next<mLocalFirst+mLocalCount && std::equal(&indices[i],&indices[i]+3,&indices[next])) {
            split(split,indices[i],indices[i+1],indices[i+2],0);
            next+=3;
        } else head.insert(head.end(),&indices[i],&indices[i]+3);
    }
    for (uint32_t i=0; i<local.size(); ++i) if (patch[i]>=0) {
        auto& v=local[i];
        const auto& b=bends[patch[i]];
        const double weight=smooth(.5+Dot(point(v.pos)-b.centre,b.axis)/(3.6*b.radius));
        v.joints[0]=uint16_t(b.parent); v.joints[1]=uint16_t(b.child);
        v.weights[0]=float(weight); v.weights[1]=1.f-v.weights[0];
        v.weights[2]=v.weights[3]=0;
    }
    // On the thumb the last bone runs close to the nail. Follow the
    // centres of the skin sections so the nail cannot shadow itself.
    auto fitShadow=[&](size_t side,size_t digit,const PlayerHands::Finger& finger){
        auto& chain=mImpl->fingerCentres[side][digit];
        auto anchor=[&](int k,int id,double x){
            const auto p=finger.centre(x)*.001;
            XMFLOAT4X4 v;
            std::memcpy(&v,m.invBind[id].c,sizeof(v));
            const auto q=XMVectorSet(float(p.x),float(p.y),float(p.z),1.f);
            XMStoreFloat3(&chain[k],XMVector3TransformCoord(q,XMLoadFloat4x4(&v)));
        };
        anchor(1,finger.middle,finger.pip);
        anchor(2,finger.tip,finger.dip);
        anchor(3,finger.tip,finger.dip+finger.shape.tipLength-.72*.88*finger.shape.radius);
    };
    mImpl->fittedFingers=PlayerHands::replace(local,refined,head,joint,pivot,fitShadow);
    mLocalVertex=uint32_t(vertices.size());
    mLocalVertices=uint32_t(local.size());
    mTotalSkinnedVerts+=mLocalVertices-m.vertexCount;
    vertices.insert(vertices.end(),local.begin(),local.end());
    indices.resize(mLocalFirst);
    indices.insert(indices.end(),refined.begin(),refined.end());
    mLocalCount=uint32_t(refined.size());
    indices.insert(indices.end(),head.begin(),head.end());
    mLocalShadowCount=mLocalCount+uint32_t(head.size());
}
