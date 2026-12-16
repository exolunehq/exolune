"""Verify the V9 aisle-to-pilot transfer against the packed shuttle.

python tools/characters/check_v9_transfer.py
CPU only. Requires NumPy and MSVC, no game executable or character bank.
"""
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

import numpy as np

from check_v9_posture import NEAR, TAN_X, TAN_Y
from check_v9_station import chr1, clearance, intersections, length, read_station, require

sys.path.insert(0, str(chr1.ROOT / "tools"))
from city.check_batch_walk import compile_cpu_probe


PROBE = r"""
#include "V9Transfer.h"
#include "V9Armrest.h"
#include "PlayerBody.h"
#include <cstdio>

void Emit(const V9Transfer::Pose& p) {
    using namespace V9Armrest;
    const auto local=Pivot+Rotate(p.eye-Pivot,Axis,-Angle(p.open));
    std::printf("%.17g %.17g %.17g %.17g %.17g %.17g %.17g %.17g %.17g %.17g %.17g %.17g %.17g\n",
                p.eye.x,p.eye.y,p.eye.z,p.foot.x,p.foot.y,p.foot.z,p.yaw,p.pitch,p.heading,p.load,
                local.x,local.y,local.z);
}

int main() {
    using namespace V9Cabin;
    const auto aisle=V9Cabin::Sample(0.,PilotStandY,Ground,false,0.);
    if(aisle.blocked || !aisle.support || !aisle.inside || aisle.floor+Walker::Eye>aisle.ceiling)return 1;
    V9Station::GripCycle grip;
    grip.Sit();
    const double pitch=grip.Pitch(0.);
    const auto pose=V9Station::ResolvePosture(0.,pitch,{},0.,grip.Lift());
    // World +Z forward, +Y up, then back to the VSX axes of CabinLocal.
    const auto eye=V9Station::EyePosition(pose,{},{0.,0.,1.},{0.,1.,0.});
    constexpr int steps=720, frames=120;
    std::printf("%d %d\n",steps+1,frames+1);
    std::printf("%.17g %.17g %.17g %.17g %.17g %.17g %.17g %.17g %.17g %.17g\n",
                PilotStandY,aisle.floor,Walker::Eye,Detail::Head,-eye.x,-eye.z,eye.y,pitch,
                V9Station::Pelvis.y,V9Transfer::Duration);
    for(bool leaving : {false,true})
        for(int i=0;i<=steps;++i)Emit(V9Transfer::Sample(double(i)/steps,leaving));

    auto sweep=[=](bool entering,V9Transfer::Pose standing,V9Transfer::Pose pilot,
                   double mouseX=0.,double mouseY=0.) {
        V9Transfer::Cycle c;
        c.Start(entering,standing,pilot);
        const double dt=(c.lead+V9Transfer::Duration)/frames;
        for(int i=0;i<=frames;++i){
            Emit(c.Current());
            c.Advance(dt,mouseX*dt,mouseY*dt);
        }
    };
    // Find both walkable edges, including the rounded seat ends, then
    // start a transfer while leaning forward from each admissible column.
    for(double y : {PilotBack+Radius+.0001,PilotStandY,PilotBack+.50,PilotBack+1.119}){
        double lo=0.,hi=.4;
        for(int k=0;k<16;++k){
            const double x=.5*(lo+hi);
            if(V9Cabin::Sample(x,y,Ground,true,1.).blocked)hi=x;
            else lo=x;
        }
        for(double x : {-lo,0.,lo})for(double yaw : {-.65,0.,.65})for(double look : {0.,-1.08}){
            auto a=V9Transfer::Sample(0.);
            const Vec3d gaze={-std::sin(yaw)*std::cos(look),-std::cos(yaw)*std::cos(look),std::sin(look)};
            a.foot={x,y,Deck};
            a.eye=a.foot+Vec3d{0.,0.,Walker::Eye}+PlayerBodyFrame::Lean(gaze,{0.,0.,1.},{},0.);
            a.yaw=a.heading=yaw;
            a.pitch=look;
            sweep(true,a,V9Transfer::Sample(1.));
        }
    }
    // At the shoulder the head advances under the pane when looking down
    // or right. Include that motion in the swept clearance.
    for(double x : {-1.,0.,1.})for(double y : {-1.,0.,1.})
        if(x!=0. || y!=0.)for(bool leaving : {false,true})
            sweep(!leaving,V9Transfer::Sample(0.,leaving),V9Transfer::Sample(1.,leaving),x,y);
    for(double yaw : {-1.72,-.84,0.,.84,1.72})for(double look : {-1.50,0.,1.30}){
        auto b=V9Transfer::Sample(1.,true);
        b.yaw=yaw;
        b.pitch=look;
        V9Station::LimitLook(b.yaw,b.pitch);
        const auto offset=V9Transfer::AtRest(b.yaw,b.pitch).eye;
        b.eye=V9Station::Pelvis+Vec3d{offset.x,-offset.z,offset.y};
        sweep(false,V9Transfer::Sample(0.,true),b);
    }
}
"""


def sample():
    with tempfile.TemporaryDirectory() as work:
        exe = compile_cpu_probe(Path(work), PROBE)
        lines = subprocess.check_output([exe], cwd=work, text=True).splitlines()
    n, m = map(int, lines[0].split())
    rows = np.loadtxt(lines[2:])
    require(np.isfinite(rows).all(), "Non-finite transfer pose")
    return np.fromstring(lines[1], sep=" "), rows[:n], rows[n:2*n], rows[2*n:].reshape(-1, m, 13)


def check_motion(reference, path, leaving):
    y, deck, height, _, x1, y1, z1, pitch, _, duration = reference
    expected = [0., y, deck+height, 0., y, deck]
    require(length(path[0, :6]-expected) < 1e-6, "Transfer misses the walking eye or aisle")
    require(length(path[-1, :3]-[x1, y1, z1]) < 1e-6, "Transfer misses the pilot eye at grip release")
    angles = np.unwrap(path[:, 6:9], axis=0)
    require(abs(np.cos(angles[0, 0])-(-1. if leaving else 1.)) < 1e-6, "Wrong aisle direction")
    require(abs(angles[-1, 1]-pitch) < 1e-6 and np.cos(angles[-1, 0]) > .999999,
            "Pilot gaze jumps at grip release")
    load = path[:, 9]
    require(load[0] == 0. and load[-1] == 1. and np.diff(load).min() >= -1e-8, "Invalid seat load")
    # Limit travel to a walk, rotation to half a turn per second. Both
    # ends must ease into the stationary poses, including on the way out.
    dt = duration/(len(path)-1)
    speed = length(np.diff(path[:, :3], axis=0))/dt
    turn = np.abs(np.diff(angles, axis=0))/dt
    require(speed.max() < 2. and speed[[0, -1]].max() < .03, "Eye jumps during transfer")
    require(turn.max() < np.pi and turn[[0, -1]].max() < np.deg2rad(5), "Gaze or body heading jumps")


def swept_gap(triangles, path, cap=.32):
    """Lower bound for each segment, including the space between probe points."""
    # Query in units where the requested range matches the station
    # helper's 16 cm search radius. Keep gaps in metres.
    scale = .16/cap
    half_step = .5*length(np.diff(path, axis=-2)).max()
    path = path.reshape(-1, 3)
    keep = (triangles.min(axis=1) < path.max(axis=0)+cap) & (triangles.max(axis=1) > path.min(axis=0)-cap)
    triangles = triangles[keep.all(axis=1)]
    low, high = triangles.min(axis=1), triangles.max(axis=1)
    gap = cap
    for i in range(0, len(path), 16):
        span = path[i:i+16]
        keep = (low < span.max(axis=0)+cap) & (high > span.min(axis=0)-cap)
        close = triangles[keep.all(axis=1)]*scale
        if len(close):
            gap = min(gap, min(clearance(close, p) for p in span*scale)/scale)
    # Every point on a chord lies within half a step of an endpoint.
    return gap - half_step


def check_geometry(path, reference, variants):
    # Test the eye in the moving carrier's coordinates as well as the hull's.
    carrier_paths = (path[:, 10:], variants[:, :, 10:])
    variants = variants[:, :, :3]
    eye, foot = path[:, :3], path[:, 3:6]
    aisle_y, deck, _, head, _, _, _, _, pelvis_y, _ = reference
    asset = chr1.ROOT / "assets/vaisseau/navette/vaisseau.vsx"
    station, _, slots, pivots = read_station(asset)
    # The seated station crop omits the roof and the approach from the aisle.
    data = asset.read_bytes()
    nv, ni = struct.unpack_from("<2I", data, 8)
    verts = np.frombuffer(data, "<15f", nv, 28)
    faces = np.frombuffer(data, "<u4", ni, 28+60*nv).reshape(-1, 3)
    fixed = verts[faces[(verts[faces, 14] == 0).all(axis=1)], :3]
    # Keep the whole approach including the first passenger row.
    points = np.vstack((eye, variants.reshape(-1, 3), foot))
    keep = (fixed.max(axis=1) > points.min(axis=0)-.4).all(axis=1)
    keep &= (fixed.min(axis=1) < points.max(axis=0)+.4).all(axis=1)
    fixed = fixed[keep].astype(float)
    radius = max(head, NEAR*np.sqrt(1+TAN_X**2+TAN_Y**2))
    gap = swept_gap(fixed, eye)
    require(gap > radius, f"Camera clips the cabin, clearance bound {gap*1000:.1f} mm")
    varied = swept_gap(fixed, variants, cap=.16)
    require(varied > radius, f"Off-axis transfer clips the cabin, clearance bound {varied*1000:.1f} mm")
    pod = station[(slots == 95).all(axis=1)]
    require(len(pod) and all(swept_gap(pod, eyes) > radius for eyes in carrier_paths),
            "Camera enters the moving armrest")
    # The stick and lever rotate rigidly about their packed pivots. A sphere
    # enclosing each control covers every combination of input angles.
    for slot, pivot in enumerate(pivots, 1):
        reach = length(station[(slots == slot).all(axis=1)]-pivot).max()
        for centres in ((eye, variants) if slot == 1 else carrier_paths):
            half_step = .5*length(np.diff(centres, axis=-2)).max()
            require(length(centres-pivot).min()-half_step > reach+radius, f"Camera enters control {slot}")
    # A high eye could clear the headrest while walking through the chair.
    # Project the real shell, cushions and trim below it onto the deck.
    low, high = fixed.min(axis=1), fixed.max(axis=1)
    back = (low[:, 1] > pelvis_y) & (high[:, 1] < aisle_y) & (high[:, 2] > deck+.66) & (low[:, 2] < 0.)
    require(back.any(), "Missing V9 backrest")
    flat = [1, 1, 0]
    around = swept_gap(fixed[back]*flat, eye*flat)
    require(around > head, f"Transfer cuts across the pilot backrest, clearance bound {around*1000:.1f} mm")
    # Follow the scripted stance centre, independent of the animated boots.
    # Ignore the 11 mm rubber toe pads when projecting the low fixtures.
    obstacles = (high[:, 2] > deck+.02) & (low[:, 2] < deck+.90)
    stance = swept_gap(fixed[obstacles]*flat, foot*flat)
    require(stance > .10, "Stance crosses a seat base or armrest")
    floor = fixed[(low[:, 2] > deck-.001) & (high[:, 2] < deck+.001)]
    for point in foot:
        hits = intersections(floor, point, [0., 0., 1.])
        require((np.abs(hits) < .001).any(), f"Stance off the packed deck at {point}")
    return gap, around, stance


def main():
    reference, board, leave, variants = sample()
    check_motion(reference, board, False)
    check_motion(reference, leave, True)
    require(np.allclose(board[:, :6], leave[:, :6], rtol=0., atol=1e-6), "Exit takes a different path")
    gap, around, stance = check_geometry(board, reference, variants)
    print(f"V9 transfer passed ({len(board)} poses each way, {len(variants)} extra paths). "
          f"Nominal clearance lower bounds in mm "
          f"for eye {gap*1000:.1f}, projected backrest {around*1000:.1f}, stance {stance*1000:.1f}.")


if __name__ == "__main__":
    main()
