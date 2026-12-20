// Shared by cockpit geometry and pilot kinematics. Directions and positions
// use the nominal chassis frame (+X forward, +Y port, +Z up) in metres.
#pragma once
#include "RoverDynamics.h"

namespace RoverMesh {
// One pinned cylinder per corner. Compression changes its angle and the
// overlap of its two sleeves, never their individual length.
constexpr double ShockLower=.156, ShockUpper=.472, ShockTop=1.383;
constexpr double ShockTube=.524, ShockRod=.574;
inline double ShockAngle(double travel){
    return std::atan2(ShockUpper-ShockLower,ShockTop-RoverDynamics::WheelRadius-travel);
}
constexpr float PilotEye[3] = {1.57f, .44f, 2.08f};
constexpr float SeatBase[3] = {1.51f, .44f, .90f};
constexpr float DriverSeat[3] = {1.57f, .44f, 1.36f};
constexpr float EntryX = 1.07f;
constexpr float FloorHeight = 1.024f;
// Tread surfaces and grab rail in the same frame as the moving hull.
constexpr float StepTop[3] = {.364f,.666f,1.004f};
constexpr float StepY[3] = {1.80f,1.51f,1.17f};
constexpr float StepOut=.624f;
constexpr float DoorLift=.50f, DoorOut=.275f, DoorSlide=1.31f;
constexpr float EntryGrip[3]={.710f,.874f,1.84f};

constexpr float SteeringCentre[3] = {2.045f, .44f, 1.710f};
constexpr float SteeringAxis[3] = {-.89100652f, 0, .4539905f};
constexpr float SteeringRadius = .18f;
constexpr float SteeringTurn = .72f;
constexpr float GripRadius = .020f;
constexpr float GripOffset = .030f;
// Pitch just the shafts back 21 degrees from the yoke plane. The wheel
// axis and both hand centres remain fixed as the driver steers.
constexpr double GripPitch = .3665191429188092;
constexpr double GripSocket = .097;

constexpr float PedalCentre[3] = {2.238f, .44f, 1.155f};
constexpr float PedalSpacing = .116f;
constexpr float PedalUp[3] = {.5f, 0, .8660254f};
constexpr float PedalNormal[3] = {-.8660254f, 0, .5f};
}
