# VoxEnter User Guide

VoxEnter types what you say. While its microphone is on, your words appear in whatever application you are working in, just as if you had typed them.

## Contents

- [Before You Start](#before-you-start)
- [Installing](#installing)
- [Starting VoxEnter for the First Time](#starting-voxenter-for-the-first-time)
- [Dictating](#dictating)
- [What the Colors Mean](#what-the-colors-mean)
- [The VoxEnter Window](#the-voxenter-window)
- [Settings](#settings)
  - [Input device](#input-device)
  - [Auto-Adjust Mic Sensitivity](#auto-adjust-mic-sensitivity)
  - [Silence threshold](#silence-threshold)
  - [Voice Sensitivity](#voice-sensitivity)
  - [Auto-off timeout](#auto-off-timeout)
- [Getting Good Results](#getting-good-results)
- [If Something Goes Wrong](#if-something-goes-wrong)
- [Your Privacy](#your-privacy)
- [Removing VoxEnter](#removing-voxenter)

## Before You Start

You need:

- Ubuntu, or a similar Linux system
- a microphone
- an internet connection the first time you start it, to download the speech model (145MB)

You don't need a graphics processor (GPU). VoxEnter understands English.

## Installing

VoxEnter installs from a package file with a name like `voxenter_0.1.0_amd64.deb`. The file has to be made for your version of Ubuntu. If you have it, open a terminal in the folder that holds it and run this, with your file's name:

```bash
sudo apt install ./voxenter_0.1.0_amd64.deb
```

If you have the project's source folder instead, see *Installing* in its `README.md` for how to make the package.

VoxEnter then appears in your applications menu.

## Starting VoxEnter for the First Time

1. **Open VoxEnter** from the applications menu. A small window appears and turns orange while it gets ready.
2. **Stay quiet for a few seconds.** Each time it starts, VoxEnter listens to your room for about three seconds to learn how loud the background noise is.
3. **Allow the permission.** The first time only, your desktop asks whether VoxEnter may control it. VoxEnter needs this to type for you, so allow it. If it ever asks again, allow it again.
4. **Try a short phrase.** Click in an empty document and say a few words. The first time only, VoxEnter is also downloading its speech model in the background, so the window may stay orange for a while before your words appear. If the microphone turns off while you wait, check **Enable Mic** to turn it back on.

After that, VoxEnter is ready a few seconds after you open it.

## Dictating

1. Make sure **Enable Mic** is checked.
2. Click where you want the text to go: a document, an email, a chat box, a web page.
3. Speak naturally.
4. Pause for about a second. VoxEnter takes the pause as the end of the phrase, then types it.

Repeat for as long as you like. You can keep talking while VoxEnter works on the previous phrase.

Some things to know:

- **Text goes wherever the cursor is when the typing happens**, not where it was when you spoke. Wait for the text to appear before clicking somewhere else.
- **Phrases are made to join up.** VoxEnter starts each one with a lowercase letter and leaves off the punctuation at its end, so that you can pause mid-sentence. Capitalize the start of your sentences and add the final punctuation yourself. Punctuation inside a phrase is kept.
- **There are no voice commands.** VoxEnter types words. It can't press Enter, start a new line or delete text.
- **The microphone turns itself off** after 30 seconds without any dictation. Check **Enable Mic** to turn it back on. You can [change the time](#auto-off-timeout) or switch this off. It won't turn off while you are talking.
- **You can speak for up to 2 minutes without a pause.** At 2 minutes the microphone turns off, a message tells you so, and what you said in that time is not typed. A pause of about a second is enough to start the 2 minutes again. After you close the message, check **Enable Mic** to continue.

## What the Colors Mean

The window's background shows what VoxEnter is doing, so you can keep your eyes on your work:

| Color | Meaning |
|-------|---------|
| normal | waiting for you to speak, or the microphone is off |
| 🟢 green | it hears something |
| 🟠 orange | it is working out what you said. Also shown while it starts up or measures the room's noise |
| ⬜ white | it is typing |

A brief flash of green from a cough or a mouse click is normal. VoxEnter ignores sounds that aren't speech.

## The VoxEnter Window

- **Enable Mic** turns the microphone on and off.
- **The microphone button** beside the gear measures the room's background noise again. Use it when the noise changes, such as when a fan turns on. It is there only while [Auto-Adjust Mic Sensitivity](#auto-adjust-mic-sensitivity) is on.
- **The gear** opens [Settings](#settings).

**To move the window**, drag its title bar. **To make it wider or narrower**, drag its left or right edge. VoxEnter remembers the width.

**To keep it on top of your other windows**, click it, press **Alt+Space**, and choose *Always on Top*.

**To quit**, close the window. Nothing keeps running in the background.

## Settings

Click the gear to open Settings. Changes are saved as you make them.

**Help**, at the bottom left, opens this guide in a window of its own. You can keep using VoxEnter while the guide is open, and it closes when you quit VoxEnter.

### Input device

The microphone to use. *System Default* follows your system's sound settings. After you choose another one, the microphone turns off, so check **Enable Mic** again.

If you plug in a microphone while VoxEnter is running, restart VoxEnter to see it in the list.

### Auto-Adjust Mic Sensitivity

On by default, and best left on. VoxEnter measures the background noise each time it starts and sets the sensitivity to suit.

### Silence threshold

Shown only when Auto-Adjust is off. This is how loud a sound has to be before VoxEnter listens to it. Typical values are 0.001 to 0.02:

- **Lower** it if VoxEnter misses some of your words.
- **Raise** it if the window stays green while nobody is talking.

**Auto-Calibrate Silence Threshold** measures the room and picks a value for you. Stay quiet while it listens.

### Voice Sensitivity

How easily a sound above the background noise turns the window green:

- **High** reacts to the slightest sound. This is the default.
- **Medium** ignores faint sounds, such as a gentle tap on the desk.
- **Low** needs a normal speaking voice.

Only part of a phrase has to be that loud. VoxEnter then types all of it, including the quieter words before and after. A phrase that is quiet all the way through is ignored.

### Auto-off timeout

How many seconds the microphone stays on without any dictation. Enter 0 to keep it on until you turn it off yourself.

VoxEnter waits for you to finish a phrase before turning the microphone off. The 2-minute limit on speaking without a pause always applies, even if you enter 0.

## Getting Good Results

- Use a good microphone, close to your mouth, in a quiet room.
- Speak in whole phrases rather than single words. VoxEnter uses the surrounding words to work out what you said.
- Pause between phrases, or nothing will be typed.

## If Something Goes Wrong

| Problem | What to do |
|---------|------------|
| VoxEnter doesn't open | It needs a microphone to start. Plug one in and open VoxEnter again. |
| Nothing happens when I speak | Check that **Enable Mic** is still checked, since it turns itself off after a while. Then check that the right microphone is selected in Settings. |
| The window turns orange, but no text ever appears | The speech model may not have downloaded. Check your internet connection, restart VoxEnter, and give it a few minutes. |
| The window stays green | The room is louder than when VoxEnter measured it. Click the microphone button beside the gear and stay quiet for three seconds. |
| A message says the microphone was turned off | VoxEnter heard 2 minutes of sound without a pause. If you were talking, pause for a second between phrases. If not, it is picking up a steady noise, such as a fan: stop the noise. Close the message, check **Enable Mic**, then click the microphone button beside the gear and stay quiet for three seconds. |
| The window turns green at every small noise | Set [Voice Sensitivity](#voice-sensitivity) to Medium or Low. |
| Some of my words are missing | If [Voice Sensitivity](#voice-sensitivity) is on Low or Medium, try a higher setting. Otherwise, click the microphone button beside the gear while the room is quiet. If that doesn't help, turn off Auto-Adjust and lower the silence threshold. |
| The window turns white, but no text appears | Click in the place where you want the text, and try again. If it still doesn't work, turn **Enable Mic** off and on, and allow the permission if your desktop asks. |
| It says the microphone can't be found or opened | Another application may be using it. Close browser tabs and video calls that use the microphone, then restart VoxEnter. |
| Text takes longer than usual to appear | Close other programs that are keeping the computer busy. |

[Troubleshooting & Tips](TROUBLESHOOTING.md) has more help, including commands to run in a terminal.

## Your Privacy

Your speech is turned into text on your own computer and is never sent anywhere. VoxEnter doesn't save recordings of your voice or keep a record of what you say. It uses the internet only to download the speech model.

## Removing VoxEnter

```bash
sudo apt remove voxenter
```

This leaves your settings and the downloaded speech model. To delete those too:

```bash
rm -r ~/.cache/huggingface/hub/models--Systran--faster-whisper-base.en ~/.config/voxenter.yaml
```
