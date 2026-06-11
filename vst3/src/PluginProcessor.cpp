#include "PluginProcessor.h"
#include "PluginEditor.h"
#include "Scales.h"

namespace
{
constexpr float maxCorrectionSemis = 6.0f;
}

AutotuneProcessor::AutotuneProcessor()
    : AudioProcessor (BusesProperties()
          .withInput ("Input", juce::AudioChannelSet::stereo(), true)
          .withOutput ("Output", juce::AudioChannelSet::stereo(), true)),
      apvts (*this, nullptr, "PARAMS", createLayout())
{
}

juce::AudioProcessorValueTreeState::ParameterLayout AutotuneProcessor::createLayout()
{
    using namespace juce;

    StringArray noteNames;
    for (auto* n : scales::NOTE_NAMES)
        noteNames.add (n);

    StringArray scaleNames;
    for (auto& s : scales::allScales())
        scaleNames.add (s.name);

    AudioProcessorValueTreeState::ParameterLayout layout;
    layout.add (std::make_unique<AudioParameterChoice> ("key",   "Key",   noteNames,  9));   // default A
    layout.add (std::make_unique<AudioParameterChoice> ("scale", "Scale", scaleNames, 0));   // default major
    layout.add (std::make_unique<AudioParameterFloat>  ("speed", "Retune Speed",
                    NormalisableRange<float> (0.0f, 1.0f, 0.01f), 0.5f));
    layout.add (std::make_unique<AudioParameterFloat>  ("mix", "Mix",
                    NormalisableRange<float> (0.0f, 1.0f, 0.01f), 1.0f));
    return layout;
}

bool AutotuneProcessor::isBusesLayoutSupported (const BusesLayout& layouts) const
{
    const auto& in  = layouts.getMainInputChannelSet();
    const auto& out = layouts.getMainOutputChannelSet();
    if (in != out)
        return false;
    return in == juce::AudioChannelSet::mono() || in == juce::AudioChannelSet::stereo();
}

void AutotuneProcessor::prepareToPlay (double sampleRate, int samplesPerBlock)
{
    juce::ignoreUnused (samplesPerBlock);
    currentSampleRate = sampleRate;

    detector.prepare (sampleRate);

    shifters.resize ((size_t) getTotalNumInputChannels());
    for (auto& s : shifters)
        s.prepare (sampleRate);

    monoScratch.setSize (1, samplesPerBlock);
    smoothedShift = 0.0f;

    if (! shifters.empty())
        setLatencySamples (shifters[0].latencySamples());
}

void AutotuneProcessor::processBlock (juce::AudioBuffer<float>& buffer, juce::MidiBuffer&)
{
    juce::ScopedNoDenormals noDenormals;

    const int numChannels = juce::jmin (buffer.getNumChannels(), (int) shifters.size());
    const int numSamples  = buffer.getNumSamples();
    if (numChannels == 0 || numSamples == 0)
        return;

    const int keyIndex   = (int) apvts.getRawParameterValue ("key")->load();
    const int scaleIndex = (int) apvts.getRawParameterValue ("scale")->load();
    const float speed    = apvts.getRawParameterValue ("speed")->load();
    const float mix      = apvts.getRawParameterValue ("mix")->load();

    // Mono analysis signal = channel average.
    monoScratch.setSize (1, numSamples, false, false, true);
    monoScratch.copyFrom (0, 0, buffer, 0, 0, numSamples);
    for (int ch = 1; ch < numChannels; ++ch)
        monoScratch.addFrom (0, 0, buffer, ch, 0, numSamples);
    monoScratch.applyGain (1.0f / (float) numChannels);

    detector.pushSamples (monoScratch.getReadPointer (0), numSamples);

    // Desired correction in semitones for this block.
    float targetShift = 0.0f;
    if (speed > 0.0f && detector.isVoiced())
    {
        const float midi = scales::hzToMidi (detector.frequencyHz());
        const int mask = scales::scaleMask (keyIndex, scaleIndex);
        const int target = scales::nearestScaleMidi (midi, mask);
        targetShift = juce::jlimit (-maxCorrectionSemis, maxCorrectionSemis,
                                    (float) target - midi);
        detectedMidi.store (midi);
    }
    else
    {
        detectedMidi.store (-1.0f);
    }

    // Retune speed → one-pole time constant: 1.0 snaps instantly (~1 ms),
    // low values glide over ~200 ms (natural-sounding correction).
    {
        const float tauSeconds = 0.001f + (1.0f - speed) * (1.0f - speed) * 0.2f;
        const float blockDt = (float) numSamples / (float) currentSampleRate;
        shiftAlpha = 1.0f - std::exp (-blockDt / tauSeconds);
    }
    smoothedShift += shiftAlpha * (targetShift - smoothedShift);
    currentShiftSemis.store (smoothedShift);

    const float ratio = std::pow (2.0f, smoothedShift / 12.0f);

    for (int ch = 0; ch < numChannels; ++ch)
    {
        float* data = buffer.getWritePointer (ch);

        if (mix < 1.0f)
        {
            // Keep a dry copy to blend after shifting.
            monoScratch.setSize (1, numSamples, false, false, true);
            monoScratch.copyFrom (0, 0, data, numSamples);
        }

        shifters[(size_t) ch].setRatio (ratio);
        shifters[(size_t) ch].process (data, numSamples);

        if (mix < 1.0f)
        {
            const float* dry = monoScratch.getReadPointer (0);
            for (int i = 0; i < numSamples; ++i)
                data[i] = mix * data[i] + (1.0f - mix) * dry[i];
        }
    }
}

void AutotuneProcessor::getStateInformation (juce::MemoryBlock& destData)
{
    if (auto xml = apvts.copyState().createXml())
        copyXmlToBinary (*xml, destData);
}

void AutotuneProcessor::setStateInformation (const void* data, int sizeInBytes)
{
    if (auto xml = getXmlFromBinary (data, sizeInBytes))
        apvts.replaceState (juce::ValueTree::fromXml (*xml));
}

juce::AudioProcessorEditor* AutotuneProcessor::createEditor()
{
    return new AutotuneEditor (*this);
}

// JUCE plugin entry point.
juce::AudioProcessor* JUCE_CALLTYPE createPluginFilter()
{
    return new AutotuneProcessor();
}
