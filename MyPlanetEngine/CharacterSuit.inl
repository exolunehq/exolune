// Per-owner equipment in the same bind space as the fitted CHR1 surface.
// Positions in metres. All attachments use the existing DQ palette. Leave
// the measured hand pads, heel contacts and footwell clearance unchanged.
void Characters::DressPlayer(std::vector<RestVertex>& vertices,std::vector<uint32_t>& indices){
    const auto& model=mModels[mPlayer.model];
    auto joint=[&](const std::string& part){
        auto it=std::find(mJointNames.begin(),mJointNames.end(),"mixamorig:"+part);
        return it==mJointNames.end()?-1:int(it-mJointNames.begin());
    };
    auto bind=[&](int j){
        XMFLOAT4X4 mat;
        std::memcpy(&mat,model.invBind[j].c,sizeof(mat));
        XMStoreFloat4x4(&mat,XMMatrixInverse(nullptr,XMLoadFloat4x4(&mat)));
        return Vec3d{mat._41,mat._42,mat._43};
    };
    auto smooth=[](double t){
        t=std::max(0.,std::min(t,1.));
        return t*t*(3.-2.*t);
    };
    auto put=[](float* dst,Vec3d v){ dst[0]=float(v.x);dst[1]=float(v.y);dst[2]=float(v.z); };
    auto unit=[](Vec3d v){return v*(1./std::max(Length(v),1.e-10));};
    const uint32_t material=vertices[mLocalVertex].material;
    // The part code occupies the low byte of the equipment draw only.
    // The garment draw keeps its original dedicated digit masks.
    enum Finish { Canvas=1, Binding, Ceramic, Rubber, Orange, Alloy, Visor, EarCup, Rib, Seal, Strap };
    auto strip=[&](unsigned columns,unsigned rows,Finish finish,auto surface,auto skin){
        const uint32_t first=uint32_t(vertices.size())-mLocalVertex;
        for(unsigned j=0;j<=rows;++j){
            for(unsigned i=0;i<=columns;++i){
                const double u=double(i)/columns,v=double(j)/rows;
                const Vec3d p=surface(u,v);
                const auto t=unit(surface(u+.0001,v)-surface(u-.0001,v));
                const auto b=unit(surface(u,std::min(1.,v+.0001))-surface(u,std::max(0.,v-.0001)));
                RestVertex out={};
                put(out.pos,p);put(out.tangent,t);out.tangent[3]=1;
                put(out.normal,unit(Cross(t,b)));
                out.material=material;out.uv[0]=float(u);out.uv[1]=float(v);
                out.pad=finish;
                skin(p,out);
                vertices.push_back(out);
                if(i && j){
                    const uint32_t k=first+j*(columns+1)+i;
                    indices.insert(indices.end(),{k-columns-2,k-columns-1,k,k-columns-2,k,k-1});
                }
            }
        }
    };
    auto rigid=[](int id){return [=](Vec3d,RestVertex& v){v.joints[0]=uint16_t(id);v.weights[0]=1;};};
    auto blend=[](RestVertex& v,int a,int b,double weight){
        v.joints[0]=uint16_t(a);v.joints[1]=uint16_t(b);
        v.weights[0]=float(1.-weight);v.weights[1]=1.f-v.weights[0];
    };
    constexpr double tau=6.283185307179586;
    auto arc=[&](double u){return tau*(u-.5);};
    auto range=[&](GearRange& r){r.count=uint32_t(indices.size())-r.first;};
    const size_t start=vertices.size();
    mSleeves.first=uint32_t(indices.size());
    for(const std::string side:{"Left","Right"}){
        const int wrist=joint(side+"Hand"),elbow=joint(side+"ForeArm"),twist=joint(side+"ForeArmTwist");
        if(wrist<0 || elbow<0 || twist<0)continue;
        const double hand=side=="Left"?1.:-1.;
        const Vec3d shaft=bind(wrist)-bind(elbow),axis=unit(shaft);
        const Vec3d x=unit(Cross(axis,{0,0,1})),z=Cross(x,axis);
        // Place the sleeve around the cut of the fabric, offset from the
        // skeletal line. The narrow ring follows wrist pronation, not an
        // independent rigid cylinder inside the elbow bend.
        auto cuffSkin=[&](Vec3d p,RestVertex& v){
            const double t=Dot(p-bind(elbow),axis)/Length(shaft);
            const double twistWeight=smooth((t-.155)/.775);
            const double wristWeight=.38*smooth((t-.745)/.25);
            blend(v,elbow,twist,twistWeight);
            v.joints[2]=uint16_t(wrist);
            v.weights[2]=float(wristWeight);
            v.weights[1]-=v.weights[2];
        };
        auto sleeve=[&](double u,double d,double extra){
            const double a=arc(u), c=std::cos(a), s=std::sin(a);
            const double t=(d-.08)/.16;
            // The right-hand pattern is cut progressively off the shaft.
            // Keep clearance for the twisted jacket under the entire cuff.
            const Vec3d centre=bind(elbow)+axis*d+x*(hand>0?.002+.008*t:.008-.001*t)
                -z*((hand>0?.015:.027)-.008*t);
            return centre+x*((.063-.009*t+extra)*s)+z*((.069-.009*t+extra)*c);
        };
        // Bias-cut elbow to wrist, integrated compression folds. The
        // annular closure rolls over the seam on both sides.
        strip(40,42,Canvas,[&](double u,double v){
            const double a=arc(u),d=.055+.164*v+.003*std::sin(a);
            const double ripple=.0023*std::sin(34.*v+2.*std::sin(a+.8))
                               +.0015*std::sin(56.*v+3.*std::cos(2.*a))+ .002*std::cos(4.*a-v);
            return sleeve(u,d,ripple-.017*(1.-smooth(v/.17)));
        },cuffSkin);
        auto lip=[&](double a,double b,double lift,Finish m){
            strip(48,6,m,[&](double u,double v){
                const double h=std::sin(v*3.14159265359);
                return sleeve(u,a+(b-a)*v,lift-.005*(1.-std::sqrt(std::max(0.,h))));
            },cuffSkin);
        };
        lip(.176,.229,.0055,Binding);
        lip(.180,.187,.007,Alloy);
        lip(.198,.211,.0085,Seal);
        lip(.221,.231,.006,Rubber);
        strip(48,12,Rib,[&](double u,double v){
            return sleeve(u,.226+v*.025,.004+.0016*std::cos(v*18.85)-.025*smooth((v-.41)/.59));
        },cuffSkin);
    }
    range(mSleeves);
    mPressureGear.first=uint32_t(indices.size());
    for(const std::string side:{"Left","Right"}){
        const int thigh=joint(side+"UpLeg"),knee=joint(side+"Leg"),ankle=joint(side+"Foot");
        if(thigh<0 || knee<0 || ankle<0)continue;
        const Vec3d axis=unit(bind(ankle)-bind(thigh)),kneecap=bind(knee);
        const Vec3d x=unit(Cross(axis,{0,0,1})),z=Cross(x,axis);
        // Share the taper of the underlying knee in CharacterTailor.inl.
        auto kneeSkin=[&](Vec3d p,RestVertex& v){
            blend(v,thigh,knee,smooth(.5+Dot(p-kneecap,axis)/(3.6*.071)));
        };
        auto guard=[&](double u,double v,double lift){
            const double a=(u-.5)*(2.65-.30*std::cos(v*tau));
            const double depth=(v-.5)*(.196-.048*std::pow(std::abs(std::sin(a)),4.));
            const double crown=.003*std::cos((v-.5)*3.14)+.006*std::cos(a);
            return kneecap+axis*depth+x*((.078+lift)*std::sin(a))
                         +z*((.079+lift+crown)*std::cos(a));
        };
        strip(34,30,Rubber,[&](double u,double v){
            const double edge=std::min(std::min(u,1.-u),std::min(v,1.-v));
            return guard(u,v,-.024*(1.-smooth(edge/.08)));
        },kneeSkin);
        strip(32,26,Ceramic,[&](double u,double v){
            const double edge=std::min(std::min(u,1.-u),std::min(v,1.-v));
            return guard(.104+.792*u,.13+.74*v,.009*smooth(edge/.09)-.001);
        },kneeSkin);
        // Boot gaiter and rolled closure above the flexible ankle. These
        // close into the trousers above and the boot upper below.
        const auto shin=bind(ankle)-kneecap;
        const auto axisS=unit(shin);
        const auto xS=unit(Cross(axisS,{0,0,1})),zS=Cross(xS,axisS);
        const double skew=side=="Left"?0.:.01;
        auto leg=[&](double u,double d,double extra){
            const double a=arc(u);
            const Vec3d centre=kneecap+axisS*d+xS*(.009+skew*.25)-zS*(.025+skew*1.6);
            const double shrink=(d-.205)/.16;
            return centre+xS*(std::sin(a)*(.074-.021*shrink+extra))
                         +zS*(std::cos(a)*(.089-.023*shrink+extra));
        };
        strip(36,30,Canvas,[&](double u,double v){
            const double edge=std::min(v,1.-v);
            return leg(u,.169+v*.214,.0018*std::sin(34*v+std::sin(tau*u)*3)-.021*(1.-smooth(edge/.14)));
        },rigid(knee));
        for(double top:{.213,.321}){
            strip(40,8,Strap,[&](double u,double v){
                return leg(u,top+v*.034,.0055-.009*(1.-smooth(std::min(v,1.-v)/.20)));
            },rigid(knee));
        }
    }
    range(mPressureGear);
    mHelmet.first=uint32_t(indices.size());
    const int head=joint("Head");
    if(head>=0){
        // Keep the eye box clear in owner view. The complete visor, shell,
        // radio earcups and gasket follow the head in reflections and shade.
        const Vec3d centre=bind(head)+Vec3d{-.008,.132,.046};
        auto dome=[&](double u,double a,double r){
            const double t=-arc(u);
            const double x=std::cos(t)*std::sin(a), y=std::sin(t)*std::sin(a), z=std::cos(a);
            return centre+Vec3d{(.137+r)*x,(.176+r)*y,(.162+r)*z};
        };
        auto visorEdge=[&](double u){
            const double s=std::sin(-arc(u));
            return 1.229-.34*s*s+.04*s;
        };
        strip(72,20,Visor,[&](double u,double v){
            return dome(u,.0001+v*(visorEdge(u)-.0001),0.);
        },rigid(head));
        strip(72,32,Ceramic,[&](double u,double v){
            const double rim=visorEdge(u);
            return dome(u,rim+v*(3.14149-rim),0.);
        },rigid(head));
        strip(72,12,Binding,[&](double u,double v){
            return dome(u,visorEdge(u)-.031+v*.109,.005*std::sin(v*3.14159265359)-.0003);
        },rigid(head));
        strip(72,4,Alloy,[&](double u,double v){
            return dome(u,visorEdge(u)+.015+v*.018,.006);
        },rigid(head));
        for(double sign:{-1.,1.}){
            strip(36,12,EarCup,[&](double u,double v){
                const double r=.055*(1.-.999*v);
                const double d=.119+.029*smooth(v/.205)+.004*std::sin(v*3.14);
                return centre+Vec3d{sign*d,-.004-r*std::sin(arc(u)),-.021+r*std::cos(arc(u))*sign};
            },rigid(head));
        }
        strip(48,12,Seal,[&](double u,double v){
            const double r=.116+.008*std::sin(3.14159265359*v);
            return centre+Vec3d{-r*std::sin(arc(u)),-.14-.056*v,.96*r*std::cos(arc(u))};
        },rigid(head));
    }
    range(mHelmet);
    const auto added=uint32_t(vertices.size()-start);
    mLocalVertices+=added;
    mTotalSkinnedVerts+=added;
}
