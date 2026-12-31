# VoxEnter: Speech-to-Text Desktop App 🎤

[![Linux](https://img.shields.io/badge/Linux-Desktop-E95420?logo=linux&logoColor=white)](#requirements)
[![PyQt6](https://img.shields.io/badge/PyQt-6-41CD52?logo=qt&logoColor=white)](#architecture)
[![faster-whisper](https://img.shields.io/badge/faster--whisper-CPU-purple)](https://github.com/SYSTRAN/faster-whisper)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE.md)

A lightweight Linux desktop application that provides system-wide voice-to-text input. Speak naturally and your words appear wherever your cursor is focused - in any application! This app runs as a tiny window that you keep open while you work. The window has an Enable Mic checkbox. While it is checked, anything you speak is typed into whatever app has the keyboard focus.

## Features

- **Works in every application** - documents, email, chat, web pages, code editors, terminals
- **Private** - your speech is transcribed on your own computer and never sent anywhere
- **Works offline** - it needs the internet only to download the speech model
- **No GPU needed** - runs entirely on your computer's main processor (CPU)
- **Hands-free** - no key to hold down: it types whenever you pause
- **Shows what it's doing** - the window changes color as it hears you, transcribes and types
- **Adjusts to your room** - measures the background noise at startup and sets the mic's sensitivity to suit
- **Turns the mic off by itself** - after 30 seconds without dictation, or a time you choose

VoxEnter understands English.

## How It Works

1. **Open VoxEnter** - the mic comes on by itself when it is ready
2. **Click where you want the text to go** - in any application
3. **Speak naturally** - after 1 second of silence, your speech is transcribed
4. **Text is typed** wherever your cursor is focused

The window's background tells you what is happening, so you can dictate without looking away from what you are typing into:

| Color | Meaning |
|-------|---------|
| default | idle, listening |
| 🟢 green | sound detected |
| 🟠 orange | transcribing, or getting ready |
| ⬜ white | typing the text out |

The **[User Guide](docs/USER_GUIDE.md)** covers everything else, including choosing a microphone and changing the settings.

## Requirements

- Ubuntu, or another Debian-based Linux, with a desktop that supports the Remote Desktop portal, such as GNOME (Ubuntu's default)
- A microphone
- About 600MB of disk space, including the speech model (145MB), which is downloaded the first time you start VoxEnter

## Installing

VoxEnter installs as a normal Ubuntu package, which you build from this project's folder. The build needs [uv](https://docs.astral.sh/uv/getting-started/installation/), a tool that fetches the Python packages VoxEnter uses, and our `windowchrome` library in a folder beside this one. From this project's folder, download the library once:

```bash
git clone https://github.com/Clay-Ferguson/windowchrome.git ../windowchrome
```

Then build the package, and answer `y` when it offers to install it:

```bash
./build.sh
```

VoxEnter then appears in your applications menu. Build it on the same version of Ubuntu that you will use it on. If the build reports a problem, see [Building and Installing the Package](docs/DEVELOPER_GUIDE.md#building-and-installing-the-package).

## Two Versions of VoxEnter

**This project is the plain VoxEnter, which transcribes entirely on the CPU.** It doesn't need a GPU, and it isn't tied to one release of Ubuntu.

There is also **VoxEnter 2.0**, in the `VoxEnter-Linux` project, which you should find on [the same GitHub account](https://github.com/Clay-Ferguson) as this one. It is nearly identical to use, but transcribes on the GPU. Its transcription is slightly more accurate, but it needs Ubuntu 26.04 or later, and a GPU to run at full speed.

| | VoxEnter (this project) | VoxEnter 2.0 (`VoxEnter-Linux`) |
|---|---|---|
| Runs on | more cross-platform | Ubuntu 26.04 or later |
| Speech engine | `faster-whisper` (Python) | whisper.cpp |
| Transcribes on | CPU | GPU, through Vulkan |
| Accuracy | slightly lower | better |

If you are on Ubuntu 26.04 or later and have a good GPU, use VoxEnter 2.0 instead.

## Documentation

- **[User Guide](docs/USER_GUIDE.md)** - how to use VoxEnter. The app shows it too: click the gear, then **Help**
- **[Troubleshooting & Tips](docs/TROUBLESHOOTING.md)** - what to do when something isn't working
- **[Developer Guide](docs/DEVELOPER_GUIDE.md)** - running from source, packaging, and how everything works inside

## Architecture

VoxEnter is a native Linux desktop application written in **Python**, with a **PyQt6** user interface. It is not a web or Electron app.

| Part | Technology |
|------|------------|
| Language | Python 3.10+ |
| User interface | PyQt6 (Qt widgets), plus `windowchrome`, our own small library for the window frame |
| Audio capture | `sounddevice` (PortAudio) and NumPy |
| Speech recognition | OpenAI's Whisper `base.en` model, run by [faster-whisper](https://github.com/SYSTRAN/faster-whisper) on the CPU |
| Typing into other apps | XDG Remote Desktop Portal, over D-Bus |
| Settings | a YAML file |
| Packaging | a Debian package (`.deb`) |

```
microphone → silence detection → faster-whisper on the CPU → keystrokes into the focused app
```

The app records continuously and treats a second of silence as the end of a phrase. It passes each phrase to faster-whisper, which runs inside the app itself with the model kept in memory, and types the text that comes back. There is no cloud service.

The code is framework-light: plain Python with no compile step. Apart from `windowchrome`, all its Python packages come from PyPI as prebuilt wheels, managed by `uv`.

The [Developer Guide](docs/DEVELOPER_GUIDE.md) has the full details.
