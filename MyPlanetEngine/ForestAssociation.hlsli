#ifndef EXOLUNE_FOREST_ASSOCIATION
#define EXOLUNE_FOREST_ASSOCIATION
// The plant selector and the filtered habitat use the same end-member probabilities.
#ifdef __cplusplus
namespace Association {
#endif
inline float PineShare(float region) { return 0.78f + (0.21f-0.78f)*region; }
inline float DwarfBirchShare(float region) { return 0.72f + (0.22f-0.72f)*region; }
inline float WillowShare(float region) { return 0.68f + (0.24f-0.68f)*region; }
inline float BirchShare(float region) { return 0.79f + (0.18f-0.79f)*region; }
inline float DogwoodShare(float region) { return 0.18f + (0.78f-0.18f)*region; }
inline float PalmShare(float region) { return 0.43f + (0.10f-0.43f)*region; }
inline float PiperFernShare(float region) { return 0.62f + (0.19f-0.62f)*region; }
inline float OliveShare(float region) { return 0.24f + (0.78f-0.24f)*region; }
inline float AcaciaShare(float region) { return 0.32f + (0.87f-0.32f)*region; }
#ifdef __cplusplus
}
#endif
#endif
