#pragma once

#include <algorithm>
#include <cmath>
#include <vector>

/*
    Real-time monophonic pitch detector based on a simplified YIN
    (cumulative mean normalised difference function).

    The input is decimated by 2 before analysis: vocal fundamentals live
    well below the decimated Nyquist, and it cuts the O(N·tau) cost by 4.

    Call pushSamples() from the audio thread; whenever at least `hop`
    new decimated samples have arrived, detect() runs one analysis and
    returns true.
*/
class PitchDetector
{
public:
    static constexpr float minHz = 70.0f;     // ~C#2
    static constexpr float maxHz = 1000.0f;   // ~B5

    void prepare (double sampleRate)
    {
        effectiveRate = (float) sampleRate / 2.0f;
        tauMin = (int) (effectiveRate / maxHz);
        tauMax = (int) (effectiveRate / minHz);

        windowLen = tauMax * 2;               // integration window + max lag
        ring.assign ((size_t) windowLen, 0.0f);
        cmndf.assign ((size_t) tauMax + 1, 1.0f);
        writePos = 0;
        filled = 0;
        sinceLastAnalysis = 0;
        decimPhase = false;
        decimAccum = 0.0f;
        lastHz = 0.0f;
        lastVoiced = false;
    }

    // Feed audio-rate samples (mono). Returns true if a new estimate is ready.
    bool pushSamples (const float* samples, int numSamples)
    {
        bool updated = false;
        for (int i = 0; i < numSamples; ++i)
        {
            // Decimate by 2 with a trivial 2-tap average (enough anti-aliasing
            // for F0 analysis purposes).
            if (! decimPhase)
            {
                decimAccum = samples[i];
                decimPhase = true;
                continue;
            }
            decimPhase = false;

            ring[(size_t) writePos] = 0.5f * (decimAccum + samples[i]);
            writePos = (writePos + 1) % windowLen;
            filled = std::min (filled + 1, windowLen);
            ++sinceLastAnalysis;

            if (filled == windowLen && sinceLastAnalysis >= hop)
            {
                sinceLastAnalysis = 0;
                analyse();
                updated = true;
            }
        }
        return updated;
    }

    bool  isVoiced() const  { return lastVoiced; }
    float frequencyHz() const { return lastHz; }

private:
    static constexpr int hop = 256;               // decimated samples between analyses
    static constexpr float voicedThreshold = 0.30f;

    void analyse()
    {
        // Copy the ring into a linear scratch window, oldest first.
        scratch.resize ((size_t) windowLen);
        for (int i = 0; i < windowLen; ++i)
            scratch[(size_t) i] = ring[(size_t) ((writePos + i) % windowLen)];

        const float* x = scratch.data();
        const int n = tauMax;                      // integration length

        // Difference function + cumulative mean normalisation (YIN steps 2-3).
        float runningSum = 0.0f;
        cmndf[0] = 1.0f;
        int bestTau = -1;
        float bestVal = 1.0e9f;

        for (int tau = 1; tau <= tauMax; ++tau)
        {
            float diff = 0.0f;
            for (int i = 0; i < n; ++i)
            {
                const float d = x[i] - x[i + tau];
                diff += d * d;
            }
            runningSum += diff;
            const float value = (runningSum > 0.0f)
                                    ? diff * (float) tau / runningSum
                                    : 1.0f;
            cmndf[(size_t) tau] = value;

            if (tau >= tauMin)
            {
                // Absolute-threshold rule: take the first dip below threshold.
                if (value < voicedThreshold)
                {
                    bestTau = tau;
                    // Walk down to the local minimum of this dip.
                    while (bestTau + 1 <= tauMax)
                    {
                        float next = computeSingleTau (x, n, bestTau + 1, runningSum, bestTau);
                        if (next < cmndf[(size_t) bestTau])
                        {
                            cmndf[(size_t) (bestTau + 1)] = next;
                            ++bestTau;
                        }
                        else
                            break;
                    }
                    bestVal = cmndf[(size_t) bestTau];
                    break;
                }
                if (value < bestVal)
                {
                    bestVal = value;
                    bestTau = tau;
                }
            }
        }

        if (bestTau < tauMin || bestVal > 2.0f * voicedThreshold)
        {
            lastVoiced = false;
            return;
        }

        // Parabolic interpolation around the minimum for sub-sample accuracy.
        float tauRefined = (float) bestTau;
        if (bestTau > tauMin && bestTau < tauMax)
        {
            const float a = cmndf[(size_t) (bestTau - 1)];
            const float b = cmndf[(size_t) bestTau];
            const float c = cmndf[(size_t) (bestTau + 1)];
            const float denom = a - 2.0f * b + c;
            if (std::abs (denom) > 1.0e-12f)
                tauRefined += 0.5f * (a - c) / denom;
        }

        lastHz = effectiveRate / tauRefined;
        lastVoiced = (lastHz >= minHz && lastHz <= maxHz);
    }

    // Extend the CMNDF by one lag (used while walking down a dip).
    float computeSingleTau (const float* x, int n, int tau, float& runningSum, int /*prevTau*/)
    {
        float diff = 0.0f;
        for (int i = 0; i < n; ++i)
        {
            const float d = x[i] - x[i + tau];
            diff += d * d;
        }
        runningSum += diff;
        return (runningSum > 0.0f) ? diff * (float) tau / runningSum : 1.0f;
    }

    std::vector<float> ring, scratch, cmndf;
    float effectiveRate = 22050.0f;
    int tauMin = 0, tauMax = 0, windowLen = 0;
    int writePos = 0, filled = 0, sinceLastAnalysis = 0;
    bool decimPhase = false;
    float decimAccum = 0.0f;

    float lastHz = 0.0f;
    bool lastVoiced = false;
};
