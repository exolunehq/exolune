#ifndef EXOLUNE_WIND_GUST_HLSLI
#define EXOLUNE_WIND_GUST_HLSLI
// Both periods divide the 4096 s local-effects clock. The integral carries a released leaf with the same gust.
float WindGust(float t) {
    return 0.94 + 0.24 * sin(t * 0.78539816) + 0.14 * sin(t * 0.19634954);
}
float WindTravel(float t, float age) {
    return 0.94 * age + 0.3055775 * (cos((t-age)*0.78539816) - cos(t*0.78539816))
                      + 0.7130141 * (cos((t-age)*0.19634954) - cos(t*0.19634954));
}
#endif
