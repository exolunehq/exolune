// Follow the same bent, graded chart as CityBend and Airless::MoonSurface.
// All stored vehicle positions are body-relative, including while parked.
namespace {
Vec3d RoverDirection(const City& city,double x,double y){
    const auto k=AnchorOf(city);
    const double r=city.Radius();
    return k.up*std::sqrt(1.-(x*x+y*y)/(r*r))+k.east*(x/r)+k.north*(y/r);
}
// Double precision local basis, rebuilt after each orbital update.
struct RoverAxes {
    Vec3d origin,front,left,up;
    RoverAxes(const City& city,const RoverDynamics& r,Vec3d centre){
        auto at=[&](const RoverDynamics::Point& p){
            return centre+RoverDirection(city,p.x,p.y)*(city.Radius()+p.z);
        };
        origin=at(r.Transform(0,0,0));
        front=Normalize(at(r.Transform(1,0,0))-origin);
        up=Normalize(Cross(at(r.Transform(0,1,0))-origin,front));
        left=Cross(front,up);
    }
    Vec3d Local(Vec3d v) const {return {Dot(v,front),Dot(v,left),Dot(v,up)};}
    Vec3d Vector(Vec3d v) const {return front*v.x+left*v.y+up*v.z;}
    Vec3d Point(Vec3d v) const {return origin+Vector(v);}
};
}

double D3DApp::RoverGround(double x,double y) const {
    const auto n=RoverDirection(mMoonCity,x,y);
    const auto field=Airless::MoonSurface(MoonCityBody);
    double z=field.Height({n.x,n.y,n.z}),floor;
    if(mMoonCity.StreetSurface(x,y,floor)&&floor-z<.25)z=std::max(z,floor);
    return z;
}

void D3DApp::GroundRovers(){
    for(size_t i=0;i<mMoonCity.RoverCount();++i){
        auto pose=mMoonCity.Rover(i);
        if(pose.Reset(pose.x,pose.y,pose.yaw,[this](double x,double y){return RoverGround(x,y);}))
            mMoonCity.SetRover(i,pose);
    }
}

int D3DApp::NearbyRover() const {
    if(mView!=View::Walk || Driving() || !mWalker.grounded || mSeated || mSeatBlend>0 ||
       mTransfer.active || !mMoonCity.RoverCount() || MoonAt(mWalkFoot)!=int(MoonCityBody))return -1;
    const auto k=AnchorOf(mMoonCity);
    const auto offset=(SurfaceUp(mWalkFoot)-k.up)*mMoonCity.Radius();
    const double x=Dot(offset,k.east),y=Dot(offset,k.north);
    for(size_t i=0;i<mMoonCity.RoverCount();++i){
        const auto& r=mMoonCity.Rover(i);
        if(!r.CanExit() || (mSurfacePilot.Uncrewed() && mSurfacePilot.index==i))continue;
        const double c=std::cos(r.yaw),s=std::sin(r.yaw);
        const double forward=(x-r.x)*c+(y-r.y)*s;
        const double side=(y-r.y)*c-(x-r.x)*s;
        if(std::abs(mWalker.elevation-r.z)>1.15 || std::abs(forward-RoverMesh::EntryX)>1.75 ||
           side<1.25 || side>3.65)continue;
        const auto toward=(k.north*c-k.east*s)*(-1.);
        if(Dot(mCamForward,toward)>.1)return int(i);
    }
    return -1;
}

void D3DApp::ParkRover(){
    if(Driving()){
        auto pose=mMoonCity.Rover(mDriver.vehicle);
        pose.Park();
        mMoonCity.SetRoverDoor(mDriver.vehicle,0.);
        mMoonCity.SetRover(mDriver.vehicle,pose);
    }
    mDriver={};
}

void D3DApp::ToggleRoverCamera(){
    if(mDriver.direction)return;
    mDriver.chase=!mDriver.chase;
    mDriver.yaw=0; mDriver.pitch=-.255;
    mHistoryValid=false;
}

// The driver always uses the port opening. Validate the entire step away,
// including the first tread's effective height on a bank or a depression.
bool D3DApp::RoverLanding(const RoverDynamics& pose,RoverBoarding::Stop& stop) const {
    const auto centre=SurfaceCentre(mWalkFoot);
    const RoverAxes frame(mMoonCity,pose,centre);
    const auto inner=pose.Transform(1.14,2.15,0);
    const double bottom=RoverGround(inner.x,inner.y);
    stop.landing=(bottom-inner.z)*std::cos(pose.pitch)*std::cos(pose.roll);
    const double rise=RoverMesh::StepTop[0]-stop.landing;
    if(rise<-.08 || rise>.64)return false;
    for(double along:{1.14,.77,1.52})for(double distance:{2.50,2.24,2.80}){
        const auto p=pose.Transform(along,distance,0);
        const double z=RoverGround(p.x,p.y);
        if(std::abs(z-p.z)>.45 || std::abs(z-bottom)>.37)continue;
        const double dx=RoverGround(p.x+.3,p.y)-RoverGround(p.x-.3,p.y);
        const double dy=RoverGround(p.x,p.y+.3)-RoverGround(p.x,p.y-.3);
        if(std::hypot(dx,dy)>.6*Walker::MaxSlope)continue;
        bool blocked=false;
        for(const auto& rock:mDriver.boulders){
            if(rock.base.z+rock.height<z+.12 || rock.base.z>z+Walker::Eye)continue;
            const double a=p.x-inner.x,b=p.y-inner.y;
            const double t=SeatMotion::Clamp(((rock.base.x-inner.x)*a+(rock.base.y-inner.y)*b)/(a*a+b*b),0.,1.);
            if(std::hypot(inner.x+a*t-rock.base.x,inner.y+b*t-rock.base.y)<rock.radius+Walker::Radius){
                blocked=true;
                break;
            }
        }
        if(blocked)continue;
        double x=p.x,y=p.y;
        if(mMoonCity.ResolveMovement(inner.x,inner.y,x,y,z))continue;
        const auto up=RoverDirection(mMoonCity,x,y);
        const auto point=centre+up*(mMoonCity.Radius()+z);
        stop.foot=frame.Local(point-frame.origin);
        stop.eye=frame.Local(point-frame.origin+up*Walker::Eye);
        return true;
    }
    return false;
}

bool D3DApp::ToggleRover(){
    if(mDriver.direction){
        // Retrace the current motion, including a half-open door.
        mDriver.direction=-mDriver.direction;
        return true;
    }
    if(!Driving()){
        const int index=NearbyRover();
        if(index<0)return false;
        const auto& pose=mMoonCity.Rover(index);
        const RoverAxes frame(mMoonCity,pose,SurfaceCentre(mWalkFoot));
        RoverBoarding::Stop stop;
        if(!RoverLanding(pose,stop))return true;
        stop.foot=frame.Local(mWalkFoot-frame.origin);
        stop.eye=frame.Local(mCamPos-frame.origin);
        const auto look=frame.Local(mCamForward);
        stop.yaw=std::atan2(-look.y,look.x);
        stop.pitch=std::asin(SeatMotion::Clamp(look.z,-1.,1.));
        HolsterWeapon(true);
        mDriver={};
        mDriver.vehicle=index;
        mDriver.outside=stop;
        mDriver.direction=1;
        mWalkVelocity={};
        mWalkPatchValid=false;
    }else{
        auto pose=mMoonCity.Rover(mDriver.vehicle);
        RoverBoarding::Stop stop;
        if(!pose.CanExit() || !RoverLanding(pose,stop)){
            mDriver.exitWarning=mClock+2;
            return true;
        }
        // Keep the loaded suspension pose while climbing out. Snapping to
        // the static ground plane here would visibly move the seat.
        pose.speed=pose.lateral=pose.yawRate=0.;
        mMoonCity.SetRover(mDriver.vehicle,pose);
        mDriver.direction=-1;
        mDriver.progress=1.;
        mDriver.outside=stop;
        mDriver.exitWarning=mDriver.effort=0.;
        mDriver.lookX=mDriver.lookY=0.;
        if(mDriver.chase){
            const RoverAxes frame(mMoonCity,pose,SurfaceCentre(mWalkFoot));
            mDriver.chaseEye=frame.Local(mCamPos-frame.origin);
            mDriver.chaseLook=frame.Local(mCamForward);
        }
    }
    mWalkJump=false;mRawDx=mRawDy=0;
    UpdateRoverAccess(0.);
    return true;
}

void D3DApp::UpdateRoverAccess(double dt){
    using namespace RoverBoarding;
    auto& d=mDriver;
    const auto& r=mMoonCity.Rover(d.vehicle);
    const auto centre=SurfaceCentre(mWalkFoot);
    const RoverAxes frame(mMoonCity,r,centre);
    const double t=d.progress=SeatMotion::Clamp(d.progress+d.direction*std::min(dt,.10)/Duration,0.,1.);
    d.lookX=SeatMotion::Clamp(d.lookX+.002*mRawDx,-.61,.61);
    d.lookY=SeatMotion::Clamp(d.lookY-.002*mRawDy,-.42,.51);
    mRawDx=mRawDy=0;mWalkJump=false;
    auto& p=d.access;
    p=Sample(t,d.outside,d.yaw,d.pitch);
    d.up=frame.up; d.forward=frame.front;
    const auto& seat=RoverMesh::SeatBase;
    d.floor=frame.Point({seat[0],seat[1],seat[2]});
    mMoonCity.SetRoverDoor(d.vehicle,Door(t));
    const double free=Ease(t,0.,.14)*(1.-Ease(t,.82,1.));
    const double yaw=p.yaw+free*d.lookX, pitch=SeatMotion::Clamp(p.pitch+free*d.lookY,-1.23,1.12);
    Vec3d gaze{std::cos(yaw)*std::cos(pitch),-std::sin(yaw)*std::cos(pitch),std::sin(pitch)};
    Vec3d eye=p.eye;
    // From chase, arc round the port side, then follow the dismounted
    // walker from behind until the camera meets the eyes outside.
    if(d.chase){
        const double turn=Ease(t,.305,1.);
        const auto v=d.chaseEye;
        const double angle=std::atan2(-v.x,v.y)*turn;
        const double distance=4.8+(std::hypot(v.x,v.y)-4.8)*turn;
        const Vec3d boom{1.10*(1.-turn)-distance*std::sin(angle),distance*std::cos(angle),2.56+(v.z-2.56)*turn};
        const double follow=Ease(t,.008,.29);
        const auto aim=Normalize(Vec3d{1.14,.89,1.65}-boom);
        gaze=Normalize(Mix(gaze,Normalize(Mix(aim,d.chaseLook,turn)),follow));
        eye=Mix(eye,boom,follow);
    }
    mCamPos=frame.Point(eye);
    mCamForward=Normalize(frame.Vector(gaze));
    const auto groundUp=Normalize(frame.Point(d.outside.foot)-centre);
    mCamUp=Normalize(Mix(groundUp,frame.up,Ease(t,0.,.37)));
    mWalkFoot=frame.origin;
    mWalker.elevation=r.z;mGroundHeight=r.z;mOceanElevation=float(r.z);
    if(t>=1. && d.direction>0){
        d.direction=0; d.access={};
        RoverCamera(r);
    }else if(t<=0. && d.direction<0){
        const auto foot=frame.Point(d.outside.foot);
        const double z=Length(foot-centre)-mMoonCity.Radius();
        mWalker={};mWalker.elevation=z;mWalker.eye=Walker::Eye;mWalker.grounded=true;
        mWalker.gravity=Celestial::Moons[MoonCityBody].gravity;mWalker.waterFloor=-1e10;
        mWalkFoot=mWalkSafeFoot=foot;
        mWalkSafeEye=mWalker.eye;mWalkSafeGrounded=true;
        mCamPos=foot+groundUp*Walker::Eye;
        mWalkVelocity={};mWalkPatchValid=false;
        d={};
        QueueWalkGround();
    }
}

// Read the completed slot only. Its origin is body-relative so the moon's
// intervening orbital motion does not move the contacts under the wheels.
void D3DApp::ReadRoverBoulders(const UINT* counters,Vec3d camera){
    const bool wheels=(Driving() || mSurfacePilot.Uncrewed()) && mMoonCity.Ready() && mActiveMoon==int(MoonCityBody);
    const auto k=wheels?AnchorOf(mMoonCity):Anchor{};
    const double r=mMoonCity.Radius();
    auto& rocks=mDriver.boulders;
    if(wheels)rocks.clear();
    mPickupRocks.clear();
    const UINT count=std::min(counters[ROVER_ROCK_COUNT],ROVER_ROCK_CAPACITY);
    for(UINT i=0;i<count;++i){
        const UINT* data=counters+ROVER_ROCK_COUNT+1+i*ROVER_ROCK_STRIDE;
        XMFLOAT4 record;
        std::memcpy(&record,data,sizeof(record));
        const auto p=camera+Vec3d{record.x,record.y,record.z};
        mPickupRocks.push_back({p,.65*record.w});
        if(!wheels)continue;
        const auto n=Normalize(p);
        // Match the eight BuildRocks profiles, burial and ObjectVertex
        // seed stretch. A disc approximates each irregular footprint.
        const UINT seed=data[4];
        const auto random=[seed](int shift){return double((seed>>shift)&255)/127.5-1.;};
        const double width=record.w*std::sqrt((1.+.25*random(8))*(1.+.25*random(24)));
        const double height=record.w*mRockHeight[seed%RockVariants]*(1.+.20*random(16))*(1.-AIRLESS_ROCK_BURIAL);
        rocks.push_back({{r*Dot(n,k.east),r*Dot(n,k.north),Length(p)-r},.45*width,height});
    }
}

void D3DApp::DriveRover(double dt,double throttle,double steer,bool brake){
    const auto i=mDriver.vehicle;
    auto pose=mMoonCity.Rover(i);
    if(mDriver.direction){UpdateRoverAccess(dt);return;}
    mDriver.yaw=SeatMotion::Clamp(mDriver.yaw+.002*mRawDx,mDriver.chase?-XM_PI:-1.55,mDriver.chase?XM_PI:1.55);
    mDriver.pitch=SeatMotion::Clamp(mDriver.pitch-.002*mRawDy,-1.16,mDriver.chase?-.035:1.12);
    mRawDx=mRawDy=0;
    mDriver.effort=brake?-1.:std::abs(throttle);
    AdvanceSurfaceRover(i,pose,dt,{throttle,steer,brake});
    RoverCamera(pose);
}

void D3DApp::AdvanceSurfaceRover(size_t i,RoverDynamics& pose,double dt,RoverDynamics::Input input){
    pose.Step(dt,input,Celestial::Moons[MoonCityBody].gravity,
        [this](double x,double y){return RoverGround(x,y);},
        [this,i,&pose](const RoverDynamics& trial)->RoverDynamics::Contact{
            // Remain in the rendering and collision domain of the chart.
            if(std::hypot(trial.x,trial.y)>16000)return true;
            if(mSurfacePilot.Uncrewed()){
                double x,y;
                if(!SurfaceTarget(mWalkFoot,x,y))return true;
                if(std::hypot(x-trial.x,y-trial.y)<5.5)return true;
            }
            const auto cityHit=mMoonCity.RoverBlocked(i,trial);
            if(cityHit)return cityHit;
            for(const auto& rock:mDriver.boulders){
                const auto hit=trial.EntersBoulder(pose,rock);
                if(hit)return hit;
            }
            if(mTransport.GroundLocked() && MoonAt(mShipPos)==int(MoonCityBody)){
                const auto centre=SurfaceCentre(mShipPos);
                const auto p=RoverDirection(mMoonCity,trial.x,trial.y)*(mMoonCity.Radius()+trial.z);
                if(Length(p-(mShipPos-centre))<9.)return true;
            }
            return false;
        });
    mMoonCity.SetRover(i,pose);
}

void D3DApp::RoverCamera(const RoverDynamics& pose){
    const auto k=AnchorOf(mMoonCity);
    const auto centre=SurfaceCentre(mWalkFoot);
    const double radius=mMoonCity.Radius();
    auto world=[&](const RoverDynamics::Point& p){
        return centre+RoverDirection(mMoonCity,p.x,p.y)*(radius+p.z);
    };
    const auto origin=world(pose.Transform(0,0,0));
    const auto forward=Normalize(world(pose.Transform(1,0,0))-origin);
    const auto left=Normalize(world(pose.Transform(0,1,0))-origin);
    const auto up=Normalize(Cross(left,forward));
    mDriver.forward=forward;
    mDriver.up=up;
    const auto& seat=RoverMesh::SeatBase;
    mDriver.floor=world(pose.Transform(seat[0],seat[1],seat[2]));
    mWalkFoot=origin;mWalker.elevation=pose.z;
    mGroundHeight=pose.z;mOceanElevation=float(pose.z);
    const auto bearing=forward*std::cos(mDriver.yaw)-left*std::sin(mDriver.yaw);
    mCamForward=Normalize(bearing*std::cos(mDriver.pitch)+up*std::sin(mDriver.pitch));
    mCamUp=up;
    if(!mDriver.chase){
        const auto& eye=RoverMesh::PilotEye;
        mCamPos=world(pose.Transform(eye[0],eye[1],eye[2]));
        return;
    }
    // Sweep from above the roof so the spring arm cannot see through a wall.
    const auto focus=origin+up*2.9;
    double reach=10.;
    City::RayHit hit;
    const auto local=[&](const Vec3d& v){return XMFLOAT3(float(Dot(v,k.east)),float(Dot(v,k.north)),float(Dot(v,k.up)));};
    const auto ray=mCamForward*(-1.);
    const auto from=pose.Transform(0,0,3.18);
    if(mMoonCity.Raycast({float(from.x),float(from.y),float(from.z)},local(ray),float(reach),hit))
        reach=std::max(.25,double(hit.distance)-.28);
    mCamPos=focus+ray*reach;
    const auto camUp=Normalize(mCamPos-centre);
    const double floor=RoverGround(radius*Dot(camUp,k.east),radius*Dot(camUp,k.north));
    mCamPos=mCamPos+camUp*std::max(0.,radius+floor+.4-Length(mCamPos-centre));
    mCamForward=Normalize(origin+up*1.5-mCamPos);
}
