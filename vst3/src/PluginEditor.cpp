#include "PluginEditor.h"
#include "Scales.h"

AutotuneEditor::AutotuneEditor (AutotuneProcessor& p)
    : AudioProcessorEditor (p), processor (p)
{
    auto initLabel = [this] (juce::Label& label, const juce::String& text)
    {
        label.setText (text, juce::dontSendNotification);
        label.setJustificationType (juce::Justification::centredLeft);
        addAndMakeVisible (label);
    };

    initLabel (keyLabel, "Key");
    initLabel (scaleLabel, "Scale");
    initLabel (speedLabel, "Retune Speed");
    initLabel (mixLabel, "Mix");

    int id = 1;
    for (auto* n : scales::NOTE_NAMES)
        keyBox.addItem (n, id++);
    id = 1;
    for (auto& s : scales::allScales())
        scaleBox.addItem (s.name, id++);

    addAndMakeVisible (keyBox);
    addAndMakeVisible (scaleBox);

    for (auto* slider : { &speedSlider, &mixSlider })
    {
        slider->setSliderStyle (juce::Slider::LinearHorizontal);
        slider->setTextBoxStyle (juce::Slider::TextBoxRight, false, 50, 20);
        addAndMakeVisible (*slider);
    }

    readout.setJustificationType (juce::Justification::centred);
    readout.setFont (juce::FontOptions (16.0f, juce::Font::bold));
    addAndMakeVisible (readout);

    keyAttachment   = std::make_unique<ComboAttachment>  (processor.apvts, "key",   keyBox);
    scaleAttachment = std::make_unique<ComboAttachment>  (processor.apvts, "scale", scaleBox);
    speedAttachment = std::make_unique<SliderAttachment> (processor.apvts, "speed", speedSlider);
    mixAttachment   = std::make_unique<SliderAttachment> (processor.apvts, "mix",   mixSlider);

    setSize (380, 240);
    startTimerHz (15);
}

void AutotuneEditor::paint (juce::Graphics& g)
{
    g.fillAll (juce::Colour (0xff1e1e24));
    g.setColour (juce::Colour (0xff7ec8ff));
    g.setFont (juce::FontOptions (20.0f, juce::Font::bold));
    g.drawText ("Autotune", 0, 8, getWidth(), 24, juce::Justification::centred);
}

void AutotuneEditor::resized()
{
    auto area = getLocalBounds().reduced (16).withTrimmedTop (32);
    const int rowH = 30, gap = 8, labelW = 100;

    auto row = [&] (juce::Component& label, juce::Component& control)
    {
        auto r = area.removeFromTop (rowH);
        label.setBounds (r.removeFromLeft (labelW));
        control.setBounds (r);
        area.removeFromTop (gap);
    };

    row (keyLabel, keyBox);
    row (scaleLabel, scaleBox);
    row (speedLabel, speedSlider);
    row (mixLabel, mixSlider);

    readout.setBounds (area.removeFromTop (rowH));
}

void AutotuneEditor::timerCallback()
{
    const float midi = processor.detectedMidi.load();
    if (midi < 0.0f)
    {
        readout.setText ("—", juce::dontSendNotification);
        readout.setColour (juce::Label::textColourId, juce::Colour (0xff8a8a96));
        return;
    }

    const int nearest = (int) std::lround (midi);
    const float shift = processor.currentShiftSemis.load();
    const char* note = scales::NOTE_NAMES[(size_t) (((nearest % 12) + 12) % 12)];
    const int octave = nearest / 12 - 1;

    readout.setText (juce::String (note) + juce::String (octave)
                         + "   (" + juce::String (shift, 2) + " st)",
                     juce::dontSendNotification);
    readout.setColour (juce::Label::textColourId,
                       std::abs (shift) < 0.1f ? juce::Colour (0xff7fd498)
                                               : juce::Colour (0xff7ec8ff));
}
