#pragma once

#include <cmath>
#include <vector>

/*
    Low-latency time-domain pitch shifter (classic "harmonizer" design).

    A delay line is read by two taps whose delay sweeps linearly so the
    read head moves at `ratio` times the write speed; each tap is windowed
    with a raised-cosine gain and the taps are kept half a window apart,
    so one fades in while the other fades out. Quality is good for the
    small shifts typical of pitch correction (within a few semitones).

    One instance per channel; ratio changes are smoothed internally.
*/
class PitchShifter
{
public:
    void prepare (double sampleRate)
    {
        windowSamples = (float) (0.040 * sampleRate);          // 40 ms sweep window
        const int capacity = 1 << (int) std::ceil (
            std::log2 (windowSamples * 2.0f + 16.0f));
        buffer.assign ((size_t) capacity, 0.0f);
        capacityMask = capacity - 1;
        writePos = 0;
        phase = 0.0f;
        currentRatio = targetRatio = 1.0f;
        // ~5 ms ratio smoothing to avoid zipper noise on parameter jumps.
        ratioAlpha = 1.0f - std::exp (-1.0f / (0.005f * (float) sampleRate));
    }

    void setRatio (float newRatio) { targetRatio = newRatio; }

    int latencySamples() const { return (int) (windowSamples * 0.5f); }

    void process (float* samples, int numSamples)
    {
        for (int i = 0; i < numSamples; ++i)
        {
            buffer[(size_t) (writePos & capacityMask)] = samples[i];

            currentRatio += ratioAlpha * (targetRatio - currentRatio);

            // Sweep phase in [0,1): tap delay = phase * window.
            phase += (1.0f - currentRatio) / windowSamples;
            phase -= std::floor (phase);

            const float frac1 = phase;
            const float frac2 = phase + 0.5f - std::floor (phase + 0.5f);

            samples[i] = readTap (frac1) * tapGain (frac1)
                       + readTap (frac2) * tapGain (frac2);

            ++writePos;
        }
    }

private:
    float readTap (float frac) const
    {
        const float delay = frac * windowSamples + 1.0f;
        const float readPos = (float) writePos - delay;
        const int idx = (int) std::floor (readPos);
        const float t = readPos - (float) idx;
        const float a = buffer[(size_t) (idx & capacityMask)];
        const float b = buffer[(size_t) ((idx + 1) & capacityMask)];
        return a + t * (b - a);
    }

    // Raised-cosine window: full gain mid-sweep, silent at the wrap points.
    static float tapGain (float frac)
    {
        return 0.5f - 0.5f * std::cos (2.0f * 3.14159265358979f * frac);
    }

    std::vector<float> buffer;
    int capacityMask = 0;
    long long writePos = 0;
    float windowSamples = 1024.0f;
    float phase = 0.0f;
    float currentRatio = 1.0f, targetRatio = 1.0f, ratioAlpha = 0.01f;
};
