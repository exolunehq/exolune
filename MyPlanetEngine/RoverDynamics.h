// Shared four- and six-wheel chassis. Local +X faces forward, +Y left and +Z up.
// Distances in metres, angles in radians, time in seconds.
#pragma once
#include <algorithm>
#include <array>
#include <cmath>

struct RoverDynamics {
    static constexpr std::array<double,3> Axles{{2.10, .05, -2.05}};
    static constexpr double HalfTrack = 1.36, WheelRadius = .56, Travel = .18;
    static constexpr double HalfLength = 3.40, HalfWidth = 1.60, Height = 3.0;
    static constexpr double MaxForward(bool compact) { return compact?25.:20.; } // powered m/s
    static constexpr double MaxReverse = 4.5;
    static constexpr double MaxSteer = .5235987755982989; // 30 degrees on the inside front wheel

    struct Point { double x, y, z; };
    struct Boulder { Point base; double radius, height; };
    struct Input {
        double throttle = 0, steer = 0; // signed demand, positive forward and left
        bool brake = false;
    };
    // Unit push normal in body axes and signed moment arm (r cross n).
    // A boolean blocker without a normal is a square stop on the path.
    struct Contact {
        double forward=0, left=0, arm=0;
        bool hit=false;
        Contact(bool stop=false):hit(stop){}
        Contact(double u,double v,double lever):forward(u),left(v),arm(lever),hit(true){}
        operator bool() const { return hit; }
    };
    // Engineering estimates for a loaded, enclosed six-wheel survey rover.
    // Moments are mass times squared radii of gyration (m²).
    static constexpr double Mass=2600., PitchInertia=3.45, RollInertia=1.94, YawInertia=4.62;
    static constexpr double CentreHeight=1.10, CentreX=(Axles[0]+Axles[1]+Axles[2])/3.;
    // Keep the seat and port sill at a common datum. The 04 omits the
    // middle pair and moves the rear axle, so its mass centre moves too.
    bool scout=false;
    static constexpr double ScoutRear=-.85;
    const char* Name() const { return scout?"LVR-04":"LVR-06"; }
    bool HasAxle(size_t row) const { return !scout || row!=1; }
    double Axle(size_t row) const { return scout && row==2?ScoutRear:Axles[row]; }
    unsigned WheelCount() const { return scout?4:6; }
    double SteeringLock() const { return scout?.57596:MaxSteer; }
    double Centre() const { return scout?.5*(Axles.front()+ScoutRear):CentreX; }
    double Front() const { return scout?3.05:HalfLength; }
    double Rear() const { return scout?1.65:HalfLength; }
    double YawMoment() const { return scout?2.54:YawInertia; }
    double PitchMoment() const { return scout?2.12:PitchInertia; }
    double RideCentre() const { return scout?.96:CentreHeight; }
    struct Wheel {
        double travel = 0;  // vertical offset from the static hub, positive in compression
        double steer = 0;   // about local +Z, then spin about the steered +Y
        double spin = 0, angularSpeed = 0;
        double load=1, slip=0; // load / static wheel weight, lateral slip in m/s
    };

    double x = 0, y = 0, z = 0; // east, north, up at the nominal ground plane
    double yaw = 0, pitch = 0, roll = 0; // east to north, nose up, left side up
    double speed = 0, steer = 0; // signed ground speed and filtered steering demand
    double lateral=0, yawRate=0, shock=0; // leftward m/s, rad/s, cabin impact envelope
    std::array<Wheel,6> wheels{}; // front left, front right, middle pair, rear pair

    Point Transform(double forward, double left, double up) const {
        const double side = std::cos(roll)*left - std::sin(roll)*up;
        const double height = std::sin(roll)*left + std::cos(roll)*up;
        const double along = std::cos(pitch)*forward - std::sin(pitch)*height;
        return {x + std::cos(yaw)*along - std::sin(yaw)*side,
                y + std::sin(yaw)*along + std::cos(yaw)*side,
                z + std::sin(pitch)*forward + std::cos(pitch)*height};
    }

    // Separating axes in the moving body frame. The support interval on
    // the tangent supplies a lever arm for a corner or a broadside impact.
    Contact HitBox(double east, double north, double angle, double a, double b) const {
        const double c=std::cos(yaw), s=std::sin(yaw);
        const double length=.5*(Front()+Rear()), offsetX=.5*(Front()-Rear());
        const double dx=(east-x)*c+(north-y)*s-offsetX, dy=(north-y)*c-(east-x)*s;
        const double u=std::cos(angle-yaw), v=std::sin(angle-yaw);
        Contact best;
        double depth=1.e10;
        auto test=[&](double nx,double ny) {
            const double ha=nx*u+ny*v, hb=ny*u-nx*v;
            const double offset=dx*nx+dy*ny;
            const double overlap=length*std::abs(nx)+HalfWidth*std::abs(ny)
                +a*std::abs(ha)+b*std::abs(hb)-std::abs(offset);
            if(overlap<0.)return false;
            if(overlap<depth) {
                depth=overlap;
                const double dir=offset>0.?-1.:1.;
                const double extent=length*std::abs(ny)+HalfWidth*std::abs(nx);
                const double width=a*std::abs(hb)+b*std::abs(ha);
                const double t=dy*nx-dx*ny;
                const double centre=.5*(std::max(-extent,t-width)+std::min(extent,t+width));
                // For an oblique plane use the incident corner. Blend to
                // the overlap centre for nearly parallel opposing faces.
                // At the incident corner r points towards the obstacle,
                // opposite the push normal. Reversing both leaves r x n unchanged.
                const double corner=std::copysign(HalfWidth,ny)*nx-std::copysign(length,nx)*ny;
                const double turn=std::min(1.,std::min(std::abs(nx),std::abs(ny))/.12);
                best={dir*nx,dir*ny,turn*corner-(1.-turn)*dir*centre+(offsetX-Centre())*dir*ny};
            }
            return true;
        };
        if(!test(1.,0.) || !test(0.,1.) || !test(u,v) || !test(-v,u))return {};
        return best;
    }

    // A round footprint against the oriented chassis. Block entry only.
    // Contacts arrive asynchronously, so a rock first reported underneath
    // must allow the rover to clear it in either direction, even on landing.
    Contact EntersBoulder(const RoverDynamics& before, const Boulder& rock) const {
        const double xOffset = rock.base.x - x, yOffset = rock.base.y - y;
        const double reach = HalfLength + HalfWidth + rock.radius;
        if (rock.height <= .55*WheelRadius || std::abs(xOffset)>reach || std::abs(yOffset)>reach)
            return false;
        auto overlaps = [&](const RoverDynamics& pose) {
            const double dx = rock.base.x-pose.x, dy = rock.base.y-pose.y;
            const double c = std::cos(pose.yaw), s = std::sin(pose.yaw);
            const double u = std::max(0., std::abs(dx*c+dy*s-.5*(Front()-Rear()))-.5*(Front()+Rear()));
            const double v = std::max(0., std::abs(dy*c-dx*s)-HalfWidth);
            return u*u+v*v < rock.radius*rock.radius;
        };
        if (!overlaps(*this) || overlaps(before)) return false;
        const double along = xOffset*std::cos(yaw) + yOffset*std::sin(yaw);
        const double side = yOffset*std::cos(yaw) - xOffset*std::sin(yaw);
        const double plane = z + along*std::tan(pitch) + side*std::tan(roll)/std::cos(pitch);
        if (rock.base.z+rock.height<=plane || rock.base.z>=plane+Height) return {};
        const double px=Clamp(along,-Rear(),Front()), py=Clamp(side,-HalfWidth,HalfWidth);
        const double r=std::hypot(px-along,py-side);
        if(r<1.e-7)return true;
        return {(px-along)/r,(py-side)/r,(py*along-px*side-Centre()*(py-side))/r};
    }

    // Ground(east, north) returns an elevation in this same frame. Iterate
    // once to place the wheel footprints on the inclined chassis axes.
    template<class Ground>
    bool Reset(double east, double north, double heading, Ground&& ground) {
        RoverDynamics pose;
        pose.scout=scout;
        pose.x = east;
        pose.y = north;
        pose.yaw = heading;
        for (int pass = 0; pass < 2; ++pass) {
            if (!pose.Sample(ground, true)) return false;
            pose.Settle();
        }
        *this = pose;
        return true;
    }

    // Each accepted pose owns its wheel contacts. Query the moving footprint
    // at most 12.5 cm apart at cruise. Integrate springs even against a wall.
    template<class Ground, class Blocked>
    void Step(double dt, const Input& input, double gravity, Ground&& ground, Blocked&& blocked) {
        if (!(gravity > 0) || !(dt > 0)) return;
        double remaining = std::min(dt, 0.1);
        while (remaining > 1e-8) {
            const double step = std::min(remaining, speed*speed+lateral*lateral>14.5*14.5?1./240.:1./120.);
            remaining -= step;
            shock *= std::exp(-step/.105);
            const double demand = Clamp(input.steer, -1., 1.);
            const double response = (steer*demand<=0. ? .034 : .051)*(scout?.8:1.);
            steer += (demand - steer)*(1.-std::exp(-step/response));
            const double curve = Curvature();
            for (size_t i = 0; i < wheels.size(); ++i)
                wheels[i].steer = HasAxle(i/2)?std::atan2(curve*(Axle(i/2)-Centre()), 1.-curve*Side(i)):0.;
            if (speed==0 && lateral==0 && yawRate==0 && (input.throttle==0 || input.brake) && settled) continue;

            RoverDynamics next = *this;
            next.Advance(input, gravity, step, curve);
            Contact hit=true;
            if(next.Sample(ground,false)){
                next.Suspend(step,gravity,(next.speed-speed)/step-lateral*next.yawRate,
                             (next.lateral-lateral)/step+speed*next.yawRate);
                hit=blocked(next);
            }
            if(hit) {
                // Discard the crossing and solve at the last safe pose.
                Impact(hit, next);
                // A glancing impact retains tangential momentum. Retry
                // with the deflected velocity, without applying power twice.
                // Check terrain and every blocker again, including corners.
                if(std::abs(lateral*hit.forward-speed*hit.left)>.001) {
                    // The impulse and its normal belong to the trial frame.
                    // Express the outgoing velocity at the previous heading.
                    const double c=std::cos(next.yaw-yaw),s=std::sin(next.yaw-yaw);
                    const double along=c*speed-s*lateral;
                    lateral=s*speed+c*lateral;
                    speed=along;
                    next=*this;
                    next.Move(step,input.brake,speed,lateral,yawRate,0.);
                    if(next.Sample(ground,false)){
                        next.Suspend(step,gravity,0.,0.);
                        if(!blocked(next)){
                            *this=next;
                            continue;
                        }
                    }
                }
                Suspend(step,gravity,0.,0.);
            } else *this=next;
        }
    }

    bool CanExit() const {
        return Grounded() && std::hypot(speed,lateral)<.12 && std::abs(yawRate)<.04 &&
               std::abs(heaveRate)<.25 && std::abs(pitchRate)+std::abs(rollRate)<.20;
    }

    void Park() {
        speed = lateral = yawRate = shock = steer = 0;
        for (Wheel& wheel : wheels) wheel.steer = wheel.angularSpeed = wheel.slip = 0;
        Settle();
    }

    bool Grounded() const {
        for (size_t i=0;i<wheels.size();++i)
            if (HasAxle(i/2) && wheels[i].travel > -Travel) return true;
        return false;
    }

private:
    // The local plane uses horizontal distances forward and left of the
    // chassis origin. Preserve each residual for the independent springs.
    struct Support {
        double elevation = 0, forwardSlope = 0, leftSlope = 0;
        std::array<double,6> residual{};
    } support;
    double heaveRate = 0, pitchRate = 0, rollRate = 0;
    double horizontalFraction = 1, roughness = 0;
    bool settled = true;

    static double Clamp(double value, double lower, double upper) {
        return std::max(lower, std::min(value, upper));
    }

    static constexpr double Side(size_t wheel) { return wheel%2 ? -HalfTrack : HalfTrack; }

    double Curvature() const {
        // Keep parking lock at walking speed, then limit heading rate.
        // The same radius drives the rack, wheel slip and assist.
        const double lock = 1./((Axle(0)-Centre())/std::tan(SteeringLock()) + HalfTrack);
        const double v2=speed*speed;
        const double rate=(scout?1.10:.92)/std::sqrt(1.+v2/(210.+.78*v2));
        const double ratio=speed*lock/rate;
        const double square=ratio*ratio;
        return steer*lock/std::sqrt(std::sqrt(1.+square*square));
    }

    // Driven hubs with traction control. All forces below are divided
    // by sprung mass. The friction ellipse is shared between braking, drive
    // and slip correction. Axles without normal force supply no traction.
    void Advance(const Input& input, double gravity, double step, double curve) {
        const double start=speed, startSide=lateral, startTurn=yawRate;
        const double throttle=Clamp(input.throttle,-1.,1.);
        const double grade=RoadPitch();
        double courseAssist=0.;
        if(Grounded()){
            horizontalFraction=std::cos(grade);
            const double slope=gravity*std::sin(grade);
            const double speed2=start*start;
            const double normal=gravity*horizontalFraction;
            const double traction=(scout?1.58:1.40)*normal;
            const double braking=(scout?4.65:3.90)*normal;
            // Assist forward torque at high pedal demand. Taper with hub
            // speed, leaving fine control for parking and a short reverse.
            const double rated=MaxForward(scout);
            const double pedal=Clamp((throttle-.25)/.75,0.,1.);
            const double lock=steer*steer;
            const double boost=pedal*pedal*(1.-lock*lock)*(scout?2.05:1.50)/(1.+speed2/(rated*rated));
            const double driveCap=start*throttle<0.?braking:normal*((scout?1.25:1.10)+boost);
            const double drive=input.brake?0.:throttle*driveCap;
            const double cruise=std::min(1.,speed2/(20.*gravity));
            const double resistance=input.brake?braking:
                gravity*(.035+(.34+.20*cruise)*std::max(0.,1.-6.*std::abs(throttle)));
            const double rolling=Clamp(start/step+drive-slope,-resistance,resistance);
            // Bound powered speed on low-gravity bodies and ease into tight
            // turns. The governor requests wheel torque, never a velocity
            // change. It releases fully on takeoff.
            // The contact residuals remove the local grade. A rough
            // patch trims cruise until the wheels have seen smooth ground.
            roughness=std::max(0.,roughness-.25*step);
            for(double height:support.residual)
                roughness=std::max(roughness,Clamp((std::abs(height)-.02)/.10,0.,1.));
            const double trim=std::max(.40*lock*lock,.50*roughness);
            const double top=rated*std::min(1.,std::sqrt(gravity/1.6))*(1.-trim);
            const double back=std::min(MaxReverse,std::sqrt(24.*gravity));
            const double upper=std::max(-.55*braking,(top-start)*4.+slope);
            const double lower=std::min(.55*traction,(-back-start)*4.+slope);
            const double request=Clamp(drive-rolling,lower,upper);
            double forward=-slope, side=0, twist=0, driveTwist=0, supportLoad=0;
            for(size_t i=0;i<wheels.size();++i){
                if(!HasAxle(i/2))continue;
                auto& w=wheels[i];
                const double arm=Axle(i/2)-Centre();
                const double c=std::cos(w.steer),s=std::sin(w.steer);
                const double along=start-startTurn*Side(i), across=startSide+startTurn*arm;
                w.slip=across*c-along*s;
                // Filter the transient landing spike for the tyre only.
                const double ratio=w.travel<=-Travel?0.:std::min(w.load,2.);
                supportLoad+=ratio/WheelCount();
                const double corner=Clamp(-w.slip/(.041+.005*std::abs(along)),-traction,traction);
                const double share=corner/traction;
                const double limit=braking*std::sqrt(std::max(0.,1.-share*share));
                const double longitudinal=Clamp(request,-limit,limit);
                const double fx=(longitudinal*c-corner*s)*ratio/WheelCount();
                const double fy=(longitudinal*s+corner*c)*ratio/WheelCount();
                forward+=fx; side+=fy;
                twist+=arm*fy-Side(i)*fx;
                driveTwist+=(arm*s-Side(i)*c)*longitudinal*ratio/WheelCount();
            }
            // Grounded steering assistance. A bounded yaw moment helps
            // the driven axles reverse under load. Keep the final fraction
            // of lateral acceleration on the tyres so a turn still drifts.
            const double authority=std::min(1.,supportLoad);
            const double error=start*curve-startTurn;
            const double limit=scout?6.2:4.9;
            // Balance the extra drive torque across differently loaded
            // wheels so a power-on exit still follows the centring rack.
            const double moment=YawMoment();
            twist+=moment*authority*Clamp(error/(scout?.105:.135)-driveTwist/moment,-limit,limit);
            // Act through the mass centre, perpendicular to velocity.
            // This changes course without adding power or wheel load.
            const double freeTurn=.85*gravity/std::max(std::abs(start),.1);
            courseAssist=authority*(startTurn-Clamp(startTurn,-freeTurn,freeTurn))*step;
            speed=start+forward*step;
            lateral+=side*step;
            yawRate+=twist*step/YawMoment();
            if((input.brake || throttle==0) && std::abs(speed)<.001) speed=0;
            if(std::abs(lateral)<1.e-6) lateral=0;
            if(std::abs(yawRate)<1.e-6) yawRate=0;
        }
        Move(step,input.brake,start,startSide,startTurn,courseAssist);
    }

    void Move(double step, bool brake, double start, double startSide, double startTurn, double courseAssist) {
        const double turn=.5*(startTurn+yawRate)*step;
        // Transport velocity between successive body frames. In free fall
        // angular momentum survives, while the path remains ballistic.
        const double c=std::cos(turn-courseAssist),s=std::sin(turn-courseAssist);
        const double u=speed*c+lateral*s, v=lateral*c-speed*s;
        const double dx=.5*(start+u)*step,dy=.5*(startSide+v)*step;
        x+=dx*horizontalFraction*std::cos(yaw+.5*turn)-dy*std::sin(yaw+.5*turn);
        y+=dx*horizontalFraction*std::sin(yaw+.5*turn)+dy*std::cos(yaw+.5*turn);
        // Planar velocity belongs to the centre of mass, offset from the seat datum.
        const double arm=Centre()*std::cos(pitch);
        x+=arm*(std::cos(yaw)-std::cos(yaw+turn));
        y+=arm*(std::sin(yaw)-std::sin(yaw+turn));
        speed=u; lateral=v; yaw+=turn;
        for(size_t i=0;i<wheels.size();++i){
            if(!HasAxle(i/2))continue;
            auto& w=wheels[i];
            const double run=(dx-turn*Side(i))*std::cos(w.steer)
                           +(dy+turn*(Axle(i/2)-Centre()))*std::sin(w.steer);
            if(w.travel>-Travel) w.angularSpeed=run/(step*WheelRadius);
            else if(brake) w.angularSpeed*=std::exp(-step*8.);
            w.spin=std::remainder(w.spin+w.angularSpeed*step,6.283185307179586);
        }
    }

    void Impact(Contact n, const RoverDynamics& trial){
        const double velocity=std::hypot(trial.speed,trial.lateral);
        if(n.forward==0 && n.left==0){
            if(velocity<1.e-8){ speed=lateral=yawRate=0; return; }
            n={-trial.speed/velocity,-trial.lateral/velocity,0.};
        }
        const double into=trial.speed*n.forward+trial.lateral*n.left+trial.yawRate*n.arm;
        // Static obstacle. Solve the normal impulse at the contact point.
        // Keep tangential momentum. Suppress restitution on resting contacts.
        const double restitution=into<-.9?std::min(.105,1.45/-into):0.;
        const double impulse=-(1.+restitution)*std::min(0.,into)/(1.+n.arm*n.arm/YawMoment());
        speed=trial.speed+impulse*n.forward;
        lateral=trial.lateral+impulse*n.left;
        yawRate=trial.yawRate+impulse*n.arm/YawMoment();
        if(std::abs(speed)<.001)speed=0;
        if(std::abs(lateral)<.001)lateral=0;
        if(std::abs(yawRate)<.001)yawRate=0;
        const double lever=RideCentre()-.85; // bumper below the mass centre
        pitchRate+=impulse*lever*n.forward/PitchMoment();
        rollRate+=impulse*lever*n.left/RollInertia;
        shock=std::max(shock,Clamp((impulse-.10)/4.,0.,1.));
    }

    template<class Ground>
    bool Sample(Ground& ground, bool placing) {
        std::array<double,6> heights;
        const bool airborne=!placing && !Grounded();
        const double cp = std::cos(pitch), sp = std::sin(pitch);
        const double cr = std::cos(roll), sr = std::sin(roll);
        double mean = 0, across = 0;
        for (size_t i=0; i<wheels.size(); ++i) {
            if(!HasAxle(i/2))continue;
            const Point foot = Transform(Axle(i/2), Side(i), 0);
            const double h = ground(foot.x, foot.y);
            if (!std::isfinite(h)) return false;
            // Reject square steps taller than the tyre can climb. A wheel
            // over a drop runs out of droop instead of pulling the cab down.
            if (!placing && h > foot.z + wheels[i].travel + .55*WheelRadius) return false;
            support.residual[i] = h;
            // Droop clipping excludes a far side of a ledge from the supporting
            // plane. In flight that plane would simply rotate with the hull.
            heights[i] = placing || airborne ? h : std::max(h, foot.z - 2*Travel);
            mean += heights[i];
            across += heights[i]*Side(i);
        }
        mean /= WheelCount();
        // A symmetric track cancels cross terms on all active axles.
        const double run = (Axle(0)-Axle(2))*cp;
        const double rise = .5*(heights[0]+heights[1]-heights[4]-heights[5]);
        double forwardSlope = rise/run;
        double leftSlope = (across/(WheelCount()*HalfTrack*HalfTrack)+sp*sr*forwardSlope)/cr;
        const double slope=std::hypot(forwardSlope,leftSlope);
        if(slope>.85) {
            if(!airborne)return false;
            // Flying over a steep incline cannot apply a wall impulse.
            // Preserve each measured heel height in the residuals below.
            forwardSlope*=.85/slope;
            leftSlope*=.85/slope;
        }
        support.forwardSlope = forwardSlope;
        support.leftSlope = leftSlope;
        support.elevation = mean - Centre()*cp*forwardSlope;
        for (size_t i=0; i<wheels.size(); ++i) {
            if(!HasAxle(i/2))continue;
            const double along = Axle(i/2)*cp - Side(i)*sp*sr;
            support.residual[i] -= support.elevation + along*forwardSlope + Side(i)*cr*leftSlope;
        }
        return true;
    }

    double RoadPitch() const { return std::atan(support.forwardSlope); }
    double RoadRoll() const { return std::atan(support.leftSlope*std::cos(RoadPitch())); }

    void Settle() {
        pitch = RoadPitch();
        roll = RoadRoll();
        z = support.elevation;
        pitchRate = rollRate = heaveRate = 0;
        SetWheelTravel();
        for(size_t i=0;i<wheels.size();++i) wheels[i].load=HasAxle(i/2) && wheels[i].travel>-Travel?1.:0.;
        settled = true;
    }

    // Each spring carries an equal share of the static weight plus compression
    // and damper force. The suspension may push, never pull a wheel down
    // a drop. Include the relative speed of both ends of each damper.
    void Suspend(double dt, double gravity, double longitudinal, double transverse) {
        double vertical=-gravity;
        const bool supported=Grounded();
        // Active pitch and roll control isolate the cabin from assisted
        // forces beyond the tyre transfer budget.
        double pitchMoment=supported?Clamp(longitudinal,-gravity,gravity)*RideCentre():0.;
        double rollMoment=supported?Clamp(transverse,-gravity,gravity)*RideCentre():0.;
        const double mass=scout?1860.:Mass, sprung=mass/WheelCount();
        // Tune to 36 mm static sag at the host gravity. A fixed Earth
        // spring would launch a lightly loaded wheel on small features.
        const double frequency=std::sqrt(gravity/.036), damping=.80;
        const double stiffness=sprung*frequency*frequency;
        const double damper=2.*damping*frequency*sprung;
        const double normal=SupportNormal();
        for(size_t i=0;i<wheels.size();++i){
            if(!HasAxle(i/2))continue;
            auto& w=wheels[i];
            const double arm=Axle(i/2)-Centre();
            const double stroke=Stroke(i,normal);
            const double velocity=(stroke-w.travel)/dt-heaveRate/normal
                                  -arm*pitchRate-Side(i)*rollRate;
            // Rate limiting keeps a sampled rock edge from acting as an
            // infinitely fast actuator. End stops are resolved separately.
            const double force=stroke<=-Travel?0.:std::max(0.,sprung*gravity+
                stiffness*std::min(stroke,Travel)+damper*Clamp(velocity,-2.5,2.5));
            w.load=force/(sprung*gravity);
            if(w.travel<=-Travel && force>0.)
                shock=std::max(shock,Clamp((velocity-.48)/3.,0.,1.));
            vertical+=force/mass;
            pitchMoment+=arm*force/mass;
            rollMoment+=Side(i)*force/mass;
        }
        z+=(heaveRate+.5*vertical*dt)*dt;
        heaveRate+=vertical*dt;
        pitchRate+=pitchMoment*dt/PitchMoment();
        rollRate+=rollMoment*dt/RollInertia;
        const double oldPitch=pitch;
        // The upright contact model has no roof support. Arrest outward
        // rotation progressively within one suspension response time of
        // tipping. Leave the inward recovery and centre trajectory free.
        auto rotate=[&](double extent,double& angle,double& rate){
            const double limit=std::atan(extent/RideCentre());
            rate=Clamp(rate,(-limit-angle)*frequency,(limit-angle)*frequency);
            angle+=rate*dt;
        };
        rotate(HalfTrack-(HalfWidth-HalfTrack),roll,rollRate); // inner tread edge
        rotate(std::min(Axle(0)-Centre(),Centre()-Axle(2)),pitch,pitchRate);
        if(!supported) {
            const double shift=Centre()*(std::cos(oldPitch)-std::cos(pitch));
            x+=shift*std::cos(yaw);
            y+=shift*std::sin(yaw);
            support.elevation+=shift*support.forwardSlope;
        }
        z+=Centre()*(std::sin(oldPitch)-std::sin(pitch));
        const bool bottomed=SetWheelTravel();
        if(supported && !Grounded()){
            // Project once at takeoff. Yaw couples horizontal components
            // in flight, so the launch grade must no longer scale just X.
            speed*=horizontalFraction;
            horizontalFraction=1.;
        }
        settled=false;
        if(speed==0 && lateral==0 && yawRate==0 &&
           std::abs(pitch-RoadPitch())+std::abs(roll-RoadRoll())<.0002 &&
           std::abs(heaveRate)+std::abs(pitchRate)+std::abs(rollRate)<.002 &&
           (bottomed || std::abs(z-support.elevation)<.001)) Settle();
    }

    double SupportNormal() const {
        return std::max(.5,(std::cos(pitch)+support.forwardSlope*std::sin(pitch))*std::cos(roll)
                          +support.leftSlope*std::sin(roll));
    }
    double Stroke(size_t i,double up) const {
        const double cp=std::cos(pitch),sp=std::sin(pitch);
        const double along=support.forwardSlope*cp-sp;
        const double across=support.leftSlope*std::cos(roll)-(cp+support.forwardSlope*sp)*std::sin(roll);
        return (support.elevation-z+support.residual[i]+Axle(i/2)*along+Side(i)*across)/up;
    }

    bool SetWheelTravel() {
        // Solve each hub along chassis up against the sampled support
        // plane. Bottoming out raises the chassis, never clips a tyre.
        const double up=SupportNormal();
        double excess=0;
        for(size_t i=0;i<wheels.size();++i) {
            if(!HasAxle(i/2))continue;
            wheels[i].travel=Stroke(i,up);
            excess = std::max(excess, wheels[i].travel - Travel);
        }
        z += excess*up;
        if (excess>0 && heaveRate<0) {
            shock=std::max(shock,Clamp((-heaveRate-.35)/3.,0.,1.));
            heaveRate=0;
        }
        for(size_t i=0;i<wheels.size();++i) if(HasAxle(i/2)) wheels[i].travel=Clamp(wheels[i].travel-excess,-Travel,Travel);
        return excess>0;
    }
};
