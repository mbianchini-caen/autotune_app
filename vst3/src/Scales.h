#pragma once

#include <array>
#include <cmath>
#include <vector>

// Note names and scale definitions, mirroring autotune/core.py.
namespace scales
{

inline const std::array<const char*, 12> NOTE_NAMES = {
    "C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"
};

struct ScaleDef
{
    const char* name;
    std::vector<int> intervals;
};

inline const std::vector<ScaleDef>& allScales()
{
    static const std::vector<ScaleDef> defs = {
        { "major",          { 0, 2, 4, 5, 7, 9, 11 } },
        { "minor",          { 0, 2, 3, 5, 7, 8, 10 } },
        { "harmonic_minor", { 0, 2, 3, 5, 7, 8, 11 } },
        { "pentatonic",     { 0, 2, 4, 7, 9 } },
        { "blues",          { 0, 3, 5, 6, 7, 10 } },
        { "chromatic",      { 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11 } },
    };
    return defs;
}

// Bitmask of pitch classes for (root, scale index) — cheap to test per frame.
inline int scaleMask (int root, int scaleIndex)
{
    int mask = 0;
    for (int interval : allScales()[(size_t) scaleIndex].intervals)
        mask |= 1 << ((root + interval) % 12);
    return mask;
}

// Nearest MIDI note (possibly fractional input) whose pitch class is in the mask.
inline int nearestScaleMidi (float midi, int mask)
{
    const int center = (int) std::lround (midi);
    int bestMidi = center;
    float bestDist = 1.0e9f;
    for (int candidate = center - 7; candidate <= center + 7; ++candidate)
    {
        if ((mask >> (((candidate % 12) + 12) % 12)) & 1)
        {
            const float dist = std::abs ((float) candidate - midi);
            if (dist < bestDist)
            {
                bestDist = dist;
                bestMidi = candidate;
            }
        }
    }
    return bestMidi;
}

inline float hzToMidi (float hz)   { return 69.0f + 12.0f * std::log2 (hz / 440.0f); }

} // namespace scales
