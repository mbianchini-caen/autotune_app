#pragma once

#include "PluginProcessor.h"

class AutotuneEditor : public juce::AudioProcessorEditor,
                       private juce::Timer
{
public:
    explicit AutotuneEditor (AutotuneProcessor&);

    void paint (juce::Graphics&) override;
    void resized() override;

private:
    void timerCallback() override;

    AutotuneProcessor& processor;

    juce::ComboBox keyBox, scaleBox;
    juce::Slider speedSlider, mixSlider;
    juce::Label keyLabel, scaleLabel, speedLabel, mixLabel, readout;

    using ComboAttachment  = juce::AudioProcessorValueTreeState::ComboBoxAttachment;
    using SliderAttachment = juce::AudioProcessorValueTreeState::SliderAttachment;
    std::unique_ptr<ComboAttachment> keyAttachment, scaleAttachment;
    std::unique_ptr<SliderAttachment> speedAttachment, mixAttachment;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR (AutotuneEditor)
};
