#ifndef INCIDENT_METER_HLSLI
#define INCIDENT_METER_HLSLI
// Shared response for the scene meter and practical lights on isolated
// draw passes. Units match SceneExposure (sunlit normal illuminance = pi).
float IncidentExposure(float illuminance){
    const float pi=3.14159265359;
    illuminance=max(illuminance,2.e-8);
    const float adaptationLuminance=illuminance*(126000.0/pi)*.18/pi;
    const float key=(1.03-2.0/(2.0+log10(adaptationLuminance+1.0)))/.69;
    return pi/illuminance*min(key,1.0);
}
float PracticalGain(float exposure){
    return min(1.,2./max(1.,exposure));
}
#endif
