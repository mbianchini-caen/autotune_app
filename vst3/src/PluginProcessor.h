#pragma once

#include <juce_audio_utils/juce_audio_utils.h>

#include "PitchDetector.h"
#include "PitchShifter.h"

class AutotuneProcessor : public juce::AudioProcessor
{
public:
    AutotuneProcessor();

    void prepareToPlay (double sampleRate, int samplesPerBlock) override;
    void releaseResources() override {}
    void processBlock (juce::AudioBuffer<float>&, juce::MidiBuffer&) override;

    juce::AudioProcessorEditor* createEditor() override;
    bool hasEditor() const override { return true; }

    const juce::String getName() const override { return "Autotune"; }
    bool acceptsMidi() const override { return false; }
    bool producesMidi() const override { return false; }
    double getTailLengthSeconds() const override { return 0.0; }

    int getNumPrograms() override { return 1; }
    int getCurrentProgram() override { return 0; }
    void setCurrentProgram (int) override {}
    const juce::String getProgramName (int) override { return {}; }
    void changeProgramName (int, const juce::String&) override {}

    void getStateInformation (juce::MemoryBlock&) override;
    void setStateInformation (const void*, int) override;

    bool isBusesLayoutSupported (const BusesLayout& layouts) const override;

    juce::AudioProcessorValueTreeState apvts;

    // For the editor's readout (audio thread writes, UI thread reads).
    std::atomic<float> detectedMidi { -1.0f };
    std::atomic<float> currentShiftSemis { 0.0f };

private:
    static juce::AudioProcessorValueTreeState::ParameterLayout createLayout();

    PitchDetector detector;
    std::vector<PitchShifter> shifters;     // one per channel
    juce::AudioBuffer<float> monoScratch;   // mono analysis signal for the detector
    juce::AudioBuffer<float> dryScratch;    // pre-shift copy for the dry/wet mix

    float smoothedShift = 0.0f;
    float shiftAlpha = 1.0f;
    double currentSampleRate = 44100.0;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR (AutotuneProcessor)
};
