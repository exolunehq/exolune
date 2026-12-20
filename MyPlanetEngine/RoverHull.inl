// The same section grid defines the exterior, the moving door, the reveals
// and the glass. u runs from the stern centreline round to the bow. v runs
// from the battery tray to the crown. Integers are permanent feature lines.
struct Lander : Builder {
    RoverDynamics model;
    Lander(unsigned level,bool scout) : Builder(level) { model.scout=scout; }
    struct Section { double z, width, setback, rake; };
    static double sat(double q) { return (std::min)(1.,(std::max)(0.,q)); }
    static double ease(double q) { q=sat(q); return q*q*(3.-2.*q); }
    static double mix(double a,double b,double t){ return a+(b-a)*t; }
    static double corner(double d,double r){
        double t=sat(d/r);
        return r*(1.-std::sqrt(t*(2.-t)));
    }
    // Monotone cubic interpolation, with no overshoot at a shoulder.
    template<class Fn> static double profile(double t,int n,Fn f){
        t=(std::min)(double(n),(std::max)(0.,t));
        int i=(std::min)(n-1,int(t));
        double a=f(i),b=f(i+1),d=b-a;
        auto tangent=[&](double k){ return k*d<=0?0.:2.*d*k/(d+k); };
        double u=t-i, v=1-u;
        double l=i?tangent(a-f(i-1)):d,r=i+1<n?tangent(f(i+2)-b):d;
        return mix(a,b,u*u*(3-2*u))+u*v*(l*v-r*u);
    }
    V skin(double u,double v,double s) const {
        static constexpr Section stations[]={
            // height, half-beam, nose inset, tail inset
            {.520,.494,.415,.315},{.537,.611,.364,.256},{.650,.735,.240,.126},
            {.762,.716,.162,.076},{1.024,.782,.041,.018},{1.352,.817,.000,.000},
            {1.414,.839,.003,.001},{1.488,.894,.012,.003},{1.567,.976,.026,.008},
            {2.401,.995,.352,.075},{2.465,.979,.409,.083},{2.539,.940,.489,.107},
            {2.598,.868,.606,.151},{2.626,.785,.698,.223},{2.636,.691,.792,.319}
        };
        auto attr=[&](double Section::*field){
            return profile(v,14,[&](int i){return stations[i].*field;});
        };
        double z=attr(&Section::z),w=attr(&Section::width);
        const bool compact=model.scout;
        double nose=(compact?2.996:3.251)-attr(&Section::setback)*(compact?1.:.77);
        double tail=(compact?-1.554:-3.058)+attr(&Section::rake);
        double frontR=mix(.233,.41,ease((z-.76)/.72))-.138*ease((v-10.)/4.);
        double backR=.215-.091*ease((v-10.)/4.);
        // The sills flare only between axles. Keep the nose narrow beside
        // the pinned damper and roll out above the fender.
        double x,y;
        if(u<=2.) {
            double a=Tau*.25*sat(u-1.);
            x=tail+backR*(1.-std::cos(a));
            y=(w-backR)*sat(u)+backR*std::sin(a);
        } else if(u>=10.) {
            double a=Tau*.25*sat(u-10.);
            x=nose-frontR*(1.-std::sin(a));
            y=(w-frontR)*sat(12.-u)+frontR*std::cos(a);
        } else {
            // The dark waist rises out of the sill and divides the two
            // cabins. Both rear lights rake with the same structural post.
            double q=sat((z-1.42)/.994);
            double bend=compact?.045*q:.198*q;
            double arc=corner((std::min)(z-1.567,2.401-z),.109);
            double toe=corner((std::min)(z-1.024,2.401-z),.082);
            double post=.671-.123*std::sin(q*3.14159265)-.064*q+toe;
            double end=1.914-.096*q-toe;
            double b=ease((v-10.)/4.);
            const double run[]={tail+backR,
                (compact?-.967:-2.498)+bend+arc,
                (compact?-.785:-1.394)+bend-arc,
                (compact?-.664:-1.280)+bend+arc,
                (compact?-.54:-.116)+bend-arc,
                (compact?-.41:.147)+bend,post,end,nose-frontR};
            // For the 04 the stations underneath the sloped equipment
            // deck carry no windows. Keep their order through the turn.
            int k=int(u)-2;
            auto at=[&](int j){
                if(compact && j>0 && j<6) return mix(tail+backR,-.018+.182*q,j/5.);

                if(j==7) return end-.089*b;
                return run[j];
            };
            x=mix(at(k),at(k+1),u-int(u)); y=w;
            double sill=ease((x-.27)/.44)*(1.-ease((x-1.42)/.51));
            y+=sill*ease((z-.81)/.26)*(1.-ease((z-1.35)/.31))*.176;
        }
        // Short equipment deck vs full-height passenger compartment.
        // Couple the roof line to x, including its rolled return.
        if(compact) {
            double deck=.978*(1.-ease((x+.49)/.91));
            z-=deck*sat((z-1.302)/1.334);
        } else z+=.127*ease((v-8.)/6.);
        return {x,s*y,z};
    }
    V normal(double u,double v,double s) const {
        const double a=.00015;
        auto du=skin((std::min)(12.,u+a),v,s)-skin((std::max)(0.,u-a),v,s);
        auto dv=skin(u,v+a,s)-skin(u,v-a,s);
        return unit(cross(dv,du))*s;
    }

    Finish material(int u,int v) const {
        if(v<2) return titanium;
        if(v<3) return belly;
        if(model.scout && u>=10 && v>=3 && v<=10) return glass;
        if(u>=11 && v<(model.scout?11:9)) {
            if(!model.scout && v>=5 && v<8) return enamel;
            return glass;
        }
        if(u>=9 && v>=(model.scout?6:8) && v<(model.scout?11:9)) return glass;
        if(u==8 && v>=4 && v<9) {
            if(v==5) return gasket;
            if(v>=6 || (model.scout && v<5)) return glass;
        }
        if(!model.scout && u==7 && v>=7 && v<9) return glass;
        if(!model.scout && (u==3||u==5||u==0) && v==8) return glass;
        if(!model.scout && v==6 && u<=5) return lagoon;
        if(!model.scout && u==6 && v>=6) return lagoon;
        if(u==8 && v==3) return lagoon;
        return enamel;
    }
    static uint32_t panelPart(int u,int v,double s){
        return u==8 && v>=4 && v<9 && s>0?Door:Body;
    }
    // Vertices on both sides of a part or material split are sampled at
    // identical parameters, including the two returns at the ends.
    int steps(int u,bool vertical) const {
        int count=vertical?(u==8?16:u==4?7:u==3?4:u>=9?3:2):
            (u==1||u==10?12:u==8||u==9?6:5);
        return (std::max)(1,count/(1<<lod));
    }
    static double fraction(int j,int n) {
        return mix(double(j)/n,.5-.5*std::cos(Tau*.5*j/n),.48);
    }
    void patch(int u,int v,double s,Finish m) {
        int nu=steps(u,false),nv=steps(v,true);
        uint32_t pitch=nu+1;
        for(int j=0;j<=nv;++j) for(int i=0;i<=nu;++i) {
            double a=u+double(i)/nu,b=v+fraction(j,nv);
            uint32_t k=vertex(skin(a,b,s),normal(a,b,s),m,float(a),float(b));
            if(i && j) {
                if(s>0) face(k-pitch-1,k-1,k,k-pitch);
                else face(k-pitch-1,k-pitch,k,k-1);
            }
        }
    }
    // Sweep each visible reveal once. Door seals ride on the moving skin.
    void reveal(int u,int v,bool vertical,double s) {
        int a=u-(!vertical?0:1),b=v-(vertical?0:1);
        bool slot=panelPart(a,b,s)!=panelPart(u,v,s);
        bool glazing=(material(a,b).role==Glass)!=(material(u,v).role==Glass);
        if(!slot && !glazing) return;
        part=slot?Door:panelPart(u,v,s);
        std::vector<CurvePoint> path;
        int n=steps(vertical?v:u,vertical);
        for(int i=0;i<=n;++i){
            double h=u+(vertical?0.:double(i)/n),t=v+(vertical?fraction(i,n):0.);
            V dir=normal(h,t,s);
            path.push_back({skin(h,t,s),dir});
        }
        bead(path,slot?.029:.024,.032,gasket);
        if(!lod) {
            for(auto& p:path) p.p=p.p+p.n*.031;
            bead(path,.0065,.0035,titanium);
        }
        part=Body;
    }

    // Close the rounded perimeter by sweeping each boundary edge to
    // the centreline. The crown inherits the canopy and its division.
    void lid(double s,bool top,bool clear) {
        double v=top?14.:0.;
        for(int u=1;u<11;++u){
            bool lite=top && (u==8 || u==9 || (model.scout && u==6));
            if(lite!=clear) continue;
            int n=steps(u,false);
            for(int i=0;i<n;++i){
                auto a=skin(u+double(i)/n,v,s), b=skin(u+double(i+1)/n,v,s);
                auto c=b,d=a; c.y=d.y=0;
                if((top?1.:-1.)*s>0) {std::swap(a,b);std::swap(c,d);}
                quad(a,b,c,d,clear?glass:top?enamel:titanium);
            }
        }
        if(top && !clear) for(double u:{6.,7.,8.,10.}){
            if(u<8.&&!model.scout) continue;
            auto a=skin(u,v,s);auto b=a;b.y=0;
            cylinder(a,b,.024,gasket,10);
            if(lod<2) cylinder(a-Z*.024,b-Z*.024,.006,amber,8);
        }
    }
    void hull(double s,bool clear) {
        for(int u=0;u<12;++u) for(int v=0;v<14;++v) {
            Finish m=material(u,v);
            if((m.role==Glass)==clear) {
                part=panelPart(u,v,s);
                patch(u,v,s,m);
                part=Body;
            }
            if(clear) continue;
            if(u>0) reveal(u,v,true,s);
            if(v>0) reveal(u,v,false,s);
        }
        lid(s,true,clear); lid(s,false,clear);
    }
    void edging(double u0,double u1,double v0,double v1,double s,double lift,double width,Finish paint) {
        std::vector<CurvePoint> path;
        int n=lod?8:24;
        for(int i=0;i<=n;++i){
            double t=double(i)/n,u=mix(u0,u1,t),v=mix(v0,v1,t);
            auto dir=normal(u,v,s);
            path.push_back({skin(u,v,s)+dir*lift,dir});
        }
        bead(path,width,width*.74,paint);
    }
    // Curve-following inlay. Both lips of the rising accent follow the
    // fairing. The two tangencies stay pinned under LOD reduction.
    void sash(double s) {
        int n=lod==0?80:lod==1?38:16;
        for(int i=0;i<=n;++i){
            double t=double(i)/n,u=mix(model.scout?2.16:4.96,8.,t);
            double bend=ease((u-(model.scout?4.37:5.76))/(model.scout?2.9:1.9));
            double high=model.scout?8.21:6.42;
            double offset=mix(high,3.54,bend);
            double span=mix(model.scout?.63:.45,.414,bend)*ease(t*7.);
            span=(std::max)(.06,span);
            for(double a:{-1.,-.62,.62,1.}) {
                double v=offset+span*a;
                V dir=normal(u,v,s);
                auto k=vertex(skin(u,v,s)+Y*(s*.016),dir,lagoon);
                if(i && a>-1.) {
                    if(s>0) face(k-5,k-4,k,k-1);
                    else face(k-5,k-1,k,k-4);
                }
            }
        }
    }
    // Pressings use local skin coordinates so the hatch perimeter, its
    // quarter-turn catches and the illuminated release stay on the shell.
    void access(double u,double v,double du,double dv,double s) {
        if(lod>=2) return;
        std::vector<CurvePoint> outline;
        int n=lod?20:52;
        for(int i=0;i<=n;++i) {
            double theta=Tau*i/n;
            auto soft=[](double t){return t/std::sqrt(.26+.74*t*t);};
            double a=u+du*soft(std::cos(theta)),b=v+dv*soft(std::sin(theta));
            V dir=normal(a,b,s);
            outline.push_back({skin(a,b,s)+dir*.009,dir});
        }
        bead(outline,.005,.006,titanium);
        edging(u-du*.35,u+du*.35,v+dv*.56,v+dv*.56,s,.012,.013,gasket);
        if(!lod) {
            edging(u-du*.24,u+du*.24,v+dv*.56,v+dv*.56,s,.021,.005,amberTrim);
            for(double j:{-.8,.8}) for(double t:{-.76,.76}){
                double a=u+du*j,b=v+dv*t;
                auto dir=normal(a,b,s);
                screw(skin(a,b,s)+dir*.008,dir,.009);
            }
        }
    }
    void fairings(double s) {
        sash(s);
        if(lod>=2) return;
        // Seal the canopy all the way to the sill, including the two
        // clear-on-clear edges taking the load from the roof rails.
        if(model.scout) {
            edging(10.075,10.075,3.02,10.97,s,0.,.024,gasket);
            edging(1.02,1.95,8.48,8.4,s,.006,.02,lagoon);
            edging(6.,7.,14.,14.,s,.0,.024,gasket);
            access(7.43,4.52,.343,.468,s);
            access(.498,4.36,.41,.83,s);
        } else {
            access(4.44,4.265,1.02,1.16,s);
            access(2.6,4.19,.273,.69,s);
            access(.514,4.437,.426,1.24,s);
            // The narrow centre band above the observation pane carries
            // the front service release and the two ends of the bumper.
            edging(11.,12.,7.53,7.53,s,.01,.015,lagoon);
            edging(11.25,12.,7.53,7.53,s,.019,.005,amber);
            edging(10.43,11.,7.53,7.53,s,.01,.015,lagoon);
            edging(11.19,11.19,5.46,7.44,s,.005,.006,titanium);
            edging(11.19,12.,5.46,5.46,s,.006,.006,titanium);
            V lamp=skin(11.53,6.51,s);
            rounded(lamp+X*.014,{.141,.036,.011},titanium,.017,.005,endFrame(1.));
            edging(1.56,1.56,7.86,9.42,s,.017,.041,gasket);
            edging(1.56,1.56,8.02,9.37,s,.053,.019,amber);
            edging(10.07,10.07,8.,9.,s,.0,.028,gasket);
        }
        // Aperture handrail anchored back into the port jamb.
        if(s>0) for(double dz:{-.213,.213}) {
            V pin=point(EntryGrip)+Z*dz-X*.044;
            V root=skin(8.,dz<0?8.16:8.51,s);
            cylinder(pin,root,.025,titanium,10);
            cylinder(root-Y*.027,root+Y*.006,.036,gasket,12);
        }
        // The wing cap and sill have a common dark return inside the lamp.
        for(int j=0;j<3;j++) if(model.HasAxle(j)) {
            double x=model.Axle(j);
            V pivot{x+ShockUpper,s*.96,ShockTop-.027};
            extrusion(pivot-X*.086,pivot+X*.089,.125,.11,titanium,.038);
            V tab{x-.413,.834*s,1.326};
            extrusion(tab,tab+Y*(s*.356)+Z*.059,.091,.068,titanium,.024);
        }
        if(!lod){
            for(double u:{8.21,8.76}) {
                V root=skin(u,12.77,s)-Z*.034;
                cylinder(root,root-Z*.017,.028,titanium,12);
                cylinder(root-Z*.017,root-Z*.023,.022,amber,12);
            }
        }
    }
    void finish(double s){
        fairings(s);
        // Recessed luminous brow and lower sill, cut into the same radii.
        edging(11.04,12.,2.74,2.74,s,.009,.027,lagoon);
        edging(11.06,12.,2.74,2.74,s,.028,.011,amber);
        if(!model.scout){
            edging(9.78,12.,9.67,9.67,s,.014,.046,gasket);
            edging(9.79,12.,9.67,9.67,s,.055,.012,amber);
            edging(3.,6.,6.15,6.15,s,.008,.009,amberTrim);
        }
        double tailLamp=model.scout?8.5:7.45;
        edging(.0,.837,tailLamp,tailLamp,s,.009,.038,gasket);
        edging(.0,.809,tailLamp,tailLamp,s,.039,.017,red);
        if(lod>=2) return;
        // The forearm rest belongs to the door leaf, not the wall.
        part=s>0?Door:Body;
        V pad=skin(8.43,5.5,s);
        rounded(pad-Y*(s*.06),{.787,.082,.141},gasket,.039,.017,sideFrame(-s));
        rounded(pad-Y*(s*.132),{.671,.015,.011},amberTrim,.007,.004,sideFrame(-s));
        V tab=skin(8.18,5.49,s);
        rounded(tab+Y*(s*.013),{.166,.066,.028},gasket,.024,.009,sideFrame(s));
        rounded(tab+Y*(s*.029),{.124,.016,.009},metal,.007,.003,sideFrame(s));
        part=Body;
        // Printed registration follows the tangent plane of the C-pillar.
        double u=model.scout?6.89:6.53, v=model.scout?8.52:9.55;
        auto dir=normal(u,v,s);
        V along=unit(cross(Z,dir)),up=cross(dir,along);
        double h=model.scout?.059:.055;
        V p=skin(u,v,s)+dir*.012-along*(2.27*h);
        label(p,{along,up,dir},h,model.Name(),model.scout?lagoon:pearl);
        if(!lod) for(double i:{3.,4.,5.,6.}) {
            V n=normal(i,5.55,s);
            screw(skin(i,5.55,s),n,.011);
        }
        // Slotted radiator following the short deck or the roof fairing.
        Frame roof{X,Y,Z};
        if(model.scout) {
            rounded({-.913,s*.309,1.665},{.656,.494,.038},lagoon,.077,.016,roof);
            for(int i=-5;i<=5;++i)
                rounded({-.91+.052*i,s*.309,1.687},{.029,.434,.02},titanium,.012,.007,roof);
        } else for(double x:{-1.865,-.383}){
            V base{x,s*.489,2.776};
            rounded(base,{.986,.317,.123},titanium,.082,.038);
            rounded(base+Y*(s*.156),{.866,.084,.013},seal,.027,.005,sideFrame(s));
            for(int i=-12;i<=12;++i)
                casing(base+Y*(s*.165)+X*(i*.033),{.011,.052,.009},gold,0,sideFrame(s));
        }
    }

    Mesh build(){
        for(unsigned i=0;i<6;++i) if(model.HasAxle(i/2)){
            double s=i%2?-1.:1.;
            V hub{model.Axle(i/2),s*model.HalfTrack,model.WheelRadius};
            part=FirstWheel+i;
            wheel(hub,s);
            suspension(i,hub,s);
            fender(hub.x,s);
        }
        boardingStep();
        double rear=model.scout?.366:-2.601;
        const double end=2.412;
        rounded({.5*(rear+end),0,FloorHeight-.049},{end-rear,1.589,.098},grip,.082,.022);
        for(double s:{-1.,1.}) {
            hull(s,false);
            finish(s);
            if(lod<3) {
                seat(DriverSeat[0],s,s>0);
                if(!model.scout) for(double station:{-.451,-1.827}) seat(station,s,false);
            }
        }
        if(lod<3) { instruments(); console(); }
        if(lod<2) steering();
        mesh.opaqueCount=uint32_t(mesh.indices.size());
        for(double s:{-1.,1.}) hull(s,true);
        return std::move(mesh);
    }
};
