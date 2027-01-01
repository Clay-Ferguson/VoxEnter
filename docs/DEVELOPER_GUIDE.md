# VoxEnter Developer Guide

Everything you need to work on VoxEnter: how to run it from a checkout, how it is built and packaged, and how each part works inside.

Related documents:

- `README.md`, at the top of the project: what the application is, for everyone
- [User Guide](USER_GUIDE.md): how to use it
- [Troubleshooting & Tips](TROUBLESHOOTING.md): fixing problems, with the commands to diagnose them
- `AGENTS.md`, at the top of the project: code conventions, and the full list of deliberate choices that look like mistakes but aren't. Read it before changing anything that seems odd

## Contents

- [Technology Stack](#technology-stack)
- [Running from the Checkout](#running-from-the-checkout)
- [Building and Installing the Package](#building-and-installing-the-package)
- [Code Layout](#code-layout)
- [How It Fits Together](#how-it-fits-together)
- [Audio Capture and Silence Detection](#audio-capture-and-silence-detection)
- [Transcription](#transcription)
- [The Speech Engine](#the-speech-engine)
- [Speech Model](#speech-model)
- [Typing the Text](#typing-the-text)
- [The User Interface](#the-user-interface)
- [Configuration File](#configuration-file)
- [Logging](#logging)

## Technology Stack

| Part | Technology |
|------|------------|
| Language | Python 3.10 or later |
| User interface | PyQt6, with the title bar and border from our own `windowchrome` library |
| Audio capture | `sounddevice` (PortAudio), `numpy` |
| Speech recognition | [faster-whisper](https://github.com/SYSTRAN/faster-whisper), in-process, on the CPU |
| Typing | XDG Remote Desktop Portal, over QtDBus (part of PyQt6) |
| Settings | YAML (`PyYAML`) |
| Dependencies | [uv](https://docs.astral.sh/uv/), with exact versions pinned in `uv.lock` |
| Packaging | a Debian package made with `dpkg-deb` |

There is no build step for the application. Everything Python comes from PyPI as prebuilt wheels, so there is nothing to compile, except `windowchrome`, which is used from a checkout beside this one.

## Running from the Checkout

The [Debian package](#building-and-installing-the-package) is the way to install VoxEnter for everyday use. To run it straight from the checkout while working on it, you need four things.

### 1. uv

[uv](https://docs.astral.sh/uv/) manages the Python environment:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

There is no virtualenv to create by hand: `run.sh` lets uv build and refresh the environment on every launch.

### 2. The system libraries

The PyPI wheels need PortAudio, and the X/xkb libraries that Qt's platform plugin uses:

```bash
sudo apt install libportaudio2 libxcb-cursor0 libxkbcommon-x11-0
```

Without `libxcb-cursor0` in particular, Qt fails with "could not load the Qt platform plugin xcb".

### 3. The `windowchrome` checkout

The title bar and window border, the check boxes' larger, lighter indicator, the look of the text fields and buttons, and the User Guide window come from **[windowchrome](https://github.com/Clay-Ferguson/windowchrome)**, a small reusable PyQt6 library kept in its own repository so several apps can share the same look. It is not on PyPI: `pyproject.toml` resolves it by path, at `../windowchrome`, and the package build copies it from there too, so its checkout belongs beside this one:

```bash
cd ..                      # the directory holding this checkout
git clone https://github.com/Clay-Ferguson/windowchrome.git
```

giving:

```
projects/
├── VoxEnter/              <- this project
└── windowchrome/          <- must sit beside it
```

If it is missing, `./run.sh` fails immediately with an unresolved path dependency.

It is used in place, since uv installs it editable, so an edit there is live here on the next run. Other apps share the library, so don't change it just to suit this one.

### 4. Run it

```bash
./run.sh
```

which is equivalent to:

```bash
uv run python -m voice_typer
```

`run.sh` also looks for uv in its standard install locations when it isn't on `PATH`, and shows a desktop notification if uv is missing and there is no terminal to print to.

### Adding dependencies

```bash
uv add <package>
```

This updates `pyproject.toml` and `uv.lock`. The package build takes its versions from `uv.lock`, so a new dependency is bundled into the `.deb` without further changes, provided it has a prebuilt wheel.

## Building and Installing the Package

```bash
./build.sh
```

`build.sh` runs `packaging/build-deb.sh`, which builds `dist/voxenter_<version>_<arch>.deb`, then asks whether to install it with `sudo apt install --reinstall` (default no). It skips the question when it isn't run from a terminal, so a scripted run only builds. To do the two steps by hand:

```bash
packaging/build-deb.sh
```

```bash
sudo apt install --reinstall ./dist/voxenter_0.1.0_amd64.deb
```

`--reinstall` matters when installing over an earlier build. A rebuild keeps the version from `pyproject.toml`, and apt skips a `.deb` whose version is already installed without looking at its contents.

### Build requirements

- `dpkg-deb`, which every Debian-based system has
- `uv`, which installs the pinned dependencies into the package
- the `windowchrome` checkout beside this one, whose source is copied into the package
- a maintainer name, taken from `git config user.name` and `user.email`. Override it with `VOXENTER_MAINTAINER="Name <email>"`

### What the package installs

| Path | Contents |
|------|----------|
| `/usr/bin/voxenter` | the launcher |
| `/usr/lib/voxenter/voice_typer/` | the app |
| `/usr/lib/voxenter/windowchrome/` | a copy of `../windowchrome` |
| `/usr/lib/voxenter/docs/` | the User Guide, which the app shows, and the guides it links to |
| `/usr/lib/voxenter/vendor/` | faster-whisper and the other bundled dependencies |
| `/usr/lib/voxenter/voxenter-logo.png` | the window and menu icon |
| `/usr/share/applications/com.voxenter.voicetyper.desktop` | the menu entry |

The Python dependencies come from two places:

- **From the distribution:** PyQt6 (`python3-pyqt6`), and the PortAudio library (`libportaudio2`). `apt` installs both.
- **Bundled in `vendor/`:** everything else. faster-whisper and the native libraries under it (CTranslate2, onnxruntime, PyAV, tokenizers) aren't packaged by Debian or Ubuntu, so the exact versions in `uv.lock` are installed as prebuilt wheels for the build machine's `/usr/bin/python3`.

That makes the package large (about 80MB, 420MB installed), architecture-specific, and tied to that Python's minor version. **Build it on the kind of system you are installing it on.** A package built with Python 3.14 won't install on a system with 3.13. This is the system's Python, not the one in `.python-version`, which uv uses only for running from the checkout.

The speech model is not in the package. That is per-user data, downloaded on first launch.

The launcher runs `python3 -I` (isolated mode), so pip-installed packages and `PYTHONPATH` can't interfere. It puts `vendor/` ahead of the system's packages, so the locked versions win over any distribution copy. `postinst` compiles the Python files, since a user can't write `__pycache__` under `/usr/lib`, and `prerm` removes what it compiled.

### The smoke test

Before packing, `build-deb.sh` checks the staged files, using the launcher's interpreter and path order:

- Every import inside `voice_typer` and `windowchrome` that refers to those packages has to name a file that was staged.
- The User Guide has to be there, and every relative link in `docs/` has to lead to a file that was staged.
- Every module except `__main__` has to import. If the build machine's Python has no PyQt6, only the Qt-free ones are tried.
- `faster_whisper` has to import, which loads the compiled libraries most likely not to match.

If the check fails, nothing is packaged.

### Names that must match

`APP_ID` in `voice_typer/__init__.py`, the desktop file's name, and its `StartupWMClass`. If they differ, the dock shows a generic icon.

### Leftovers from the old `setup.sh`

If you installed the desktop entry with the old `setup.sh`, remove `~/.local/share/applications/com.voxenter.voicetyper.desktop`. It takes precedence over the package's and keeps launching the checkout.

## Code Layout

The Qt-free logic is deliberately kept separate from the GUI, so the parts that do the real work are also the parts that are easiest to test headlessly:

| Module | Responsibility | Qt? |
|--------|----------------|-----|
| `voice_typer/config.py` | YAML settings, audio-device enumeration | no |
| `voice_typer/transcribe.py` | load the model, resample, normalize, run faster-whisper, clean up output | no |
| `voice_typer/audio.py` | recording, RMS silence detection, threshold calibration | signals and a timer |
| `voice_typer/keyboard.py` | XDG Remote Desktop Portal keystroke injection (QtDBus) | D-Bus and timers |
| `voice_typer/window.py` | the control window | yes |
| `voice_typer/settings_dialog.py` | the settings dialog (widgets + validation only) | yes |
| `voice_typer/help.py` | the User Guide window | yes |
| `voice_typer/messages.py` | message boxes in the app's window frame | yes |
| `voice_typer/__main__.py` | dependency checks and startup | yes |

Outside the package:

| Path | Purpose |
|------|---------|
| `run.sh` | runs the app from the checkout |
| `build.sh` | builds the Debian package and offers to install it |
| `packaging/` | the package build script and the menu entry |
| `docs/` | the guides. The whole folder is in the package, because the app shows the User Guide from there |
| `pyproject.toml`, `uv.lock` | the dependencies and their pinned versions |

There is no automated test suite.

## How It Fits Together

```
microphone
    │
    ▼
sounddevice, 48kHz mono int16          PortAudio callback thread
    │
    ▼
RMS silence detection (audio.py)       PortAudio callback thread
    │   a finished phrase
    ▼
resample to 16kHz, normalize           one worker thread per phrase
    │
    ▼
faster-whisper, in-process             the same worker thread, on the CPU
    │   text
    ▼
clean up (transcribe.py)               the same worker thread
    │   Qt signal
    ▼
Remote Desktop Portal (keyboard.py)    Qt main thread
    │
    ▼
the application with keyboard focus
```

### Threads

The PortAudio callback and the transcription workers reach the UI through `pyqtSignal`. Neither touches a widget directly. All workers share one model, and CTranslate2's single default worker makes overlapping `transcribe()` calls queue rather than run in parallel.

### Phases

The recorder reports a phase, and the window shows it as its background color:

| Phase | Color | Meaning |
|-------|-------|---------|
| `idle` | the theme's own | listening, or the mic is off |
| `speech-detected` | green `#229954` | sound above the threshold |
| `transcribing` | orange `#CA6F1E` | waiting for whisper. Also shown while the mic starts and while calibrating |
| `typing` | white `#FFFFFF` | sending keystrokes |

### Startup

1. `__main__.py` sets up logging, and checks that PortAudio works and that there is an input device. If not, it prints the problem and exits.
2. The model starts loading on a background thread, so the window can appear immediately.
3. The window appears and turns orange. If auto-adjust is on, it measures the room's background noise.
4. Recording starts and the portal session is opened. This is when the permission dialog appears on first use.

Recording does not wait for the model. A phrase spoken before the model is loaded waits for it, with the window orange, and is typed once it is ready. That is barely noticeable when the model is cached, but on the first launch the wait includes the download, and nothing in the window shows its progress.

## Audio Capture and Silence Detection

`AudioRecorder` in `audio.py` records at 48kHz, mono, int16, in blocks of 1024 frames (about 21ms). For each block it computes the RMS loudness, scaled to 0..1, and compares it with the silence threshold.

| Constant | Value | Meaning |
|----------|-------|---------|
| `DEFAULT_SILENCE_THRESHOLD` (`config.py`) | 0.005 | below this, a block is silence |
| `VOICE_THRESHOLDS` (`config.py`) | low 10, medium 5, high 1 | times the silence threshold, how loud a block must be to count towards confirming speech |
| `SILENCE_DURATION_S` | 1.0 | unbroken silence that ends a phrase |
| `MIN_AUDIO_DURATION_S` | 0.5 | shorter recordings are dropped |
| `MIN_VOICED_DURATION_S` | 0.2 | recordings with less sound than this are dropped |
| `SPEECH_CONFIRM_CHUNKS` | 3 | loud blocks needed to count as speech |
| `MAX_PHRASE_DURATION_S` | 120 | a phrase this long turns the mic off, with a message |

**This state machine is tuned against real microphones.** Changing the constants or the branch structure causes missed or spurious phrases. For the same reason faster-whisper's own voice activity detection is off (`vad_filter=False`): a second pass would second-guess this one.

### Voice sensitivity

The Voice Sensitivity setting keeps small noises, such as a tap on the desk, from counting as speech. A phrase is confirmed as speech only once `SPEECH_CONFIRM_CHUNKS` of its blocks reach the silence threshold times the setting's multiplier. 5 is 14dB and 10 is 20dB.

Sound between the two thresholds doesn't confirm a phrase or turn the window green, but it isn't silence either: it is recorded, and it restarts the silence timer. So a sentence that starts quietly is kept from its first word once a louder part confirms it. If no part is loud enough, the whole phrase is dropped at the end.

The names describe how sensitive the mic is, so Low has the largest multiplier. High is 1: no margin at all.

### Turning the mic off

`_check_auto_off()` in `window.py` runs once a second while the mic is on:

- **Auto-off:** the mic turns off once `mic_auto_off_timeout` seconds have passed since text was last typed, but not while the recorder is busy with a phrase (`AudioRecorder.is_busy()`: hearing, transcribing or typing). Being busy only holds auto-off back. It doesn't restart the timer, so occasional noise can't keep the mic on.
- **The phrase limit:** steady noise, such as a fan, looks like a phrase that never ends. It would keep the mic on and the recording growing in memory. So at `MAX_PHRASE_DURATION_S` the mic turns off and the recording is discarded, even with auto-off disabled. A modal message box says why, and the mic can't be turned on again until it is closed. The mic stays off after that until the user checks the box.

The limit is measured by the amount of audio recorded, not by the clock, which also runs while the computer is suspended.

### Calibration

`NoiseCalibrator` listens to the room for 3 seconds with exactly the recorder's format and block size, since the RMS of a block depends on its length. It ignores the first 0.3 seconds, takes the 95th percentile of the block loudness, and sets the threshold 9dB above it, never below 0.004.

A high percentile is used rather than the average because noise that crosses the threshold even now and then keeps restarting the one-second silence timer, and the phrase never ends. The maximum isn't used either, so a single click during the measurement doesn't push the threshold too high.

The recorder is stopped while calibrating. It would act on the noise being measured, and some devices can't be opened twice.

## Transcription

`transcribe_audio()` in `transcribe.py` handles each phrase in these steps:

1. **Resample** from 48kHz to 16kHz, the rate whisper takes, by linear interpolation.
2. **Normalize** the peak to 80% of full scale, with at most 20x gain. Near-silent audio is left alone.
3. **Transcribe** with faster-whisper.
4. **Clean up** the text:
   - Drop segments starting with `[`, such as `[BLANK_AUDIO]`.
   - Discard the result if its first character isn't a letter or digit, which catches imagined text like `(music)`.
   - Strip punctuation from the end, make the first letter lowercase and add a space, so that phrases join up in continuous dictation.

It returns `None` for every kind of failure, and the reason is only logged. To the user, a failed phrase looks like one with no speech in it.

## The Speech Engine

[faster-whisper](https://github.com/SYSTRAN/faster-whisper) runs OpenAI's Whisper models on CTranslate2, inside the app's own process. The model is loaded once and stays in memory for as long as VoxEnter is open, so each phrase costs only the transcription itself.

| Setting | Value | Why |
|---------|-------|-----|
| `DEVICE` | `cpu` | CTranslate2's GPU support is CUDA-only, so there is no GPU option for Intel or AMD graphics |
| `COMPUTE_TYPE` | `int8` | quantized weights: faster on a CPU, with negligible loss of accuracy |
| `CPU_THREADS` | 4 | |
| `beam_size` | 5 | |
| `language` | `en` | the model is English-only |
| `without_timestamps` | on up to 30 seconds of audio, off past that | whisper hears audio in 30-second windows. With timestamps, each window starts where the last sentence of the one before ended. Without them, long phrases are cut every 30 seconds, mid-word or not |
| `vad_filter` | off | silence detection already happened in `audio.py` |
| `condition_on_previous_text` | off | each phrase is independent |

### Loading

- **`get_model()` loads the model under a lock.** `preload_model()` calls it on a background thread at launch. A phrase that arrives meanwhile waits for that load instead of starting a second one.
- **If loading fails**, the error is logged and the next phrase tries again.
- **`faster_whisper` is imported inside `get_model()`**, not at the top of the module. It pulls in CTranslate2 and onnxruntime, which would delay the window. This also keeps `transcribe.py` cheap to import for headless tests.

### Audio format

Audio is passed as a numpy array, mono float32 at 16kHz. There are no temporary WAV files, no ffmpeg dependency, and nothing spoken is written to disk.

## Speech Model

The model is `base.en`, OpenAI's English-only base model, about 145MB. There is no setting for it in the app.

### Download

It comes from Hugging Face (`Systran/faster-whisper-base.en`) the first time the app starts, and is cached under `~/.cache/huggingface`.

`get_model()` first tries with `local_files_only=True`, and goes to the network only if that fails. Without this, huggingface_hub would contact Hugging Face on every launch even with the model cached. Once the model is there, the app makes no network requests at all.

To force a fresh download, see [Troubleshooting](TROUBLESHOOTING.md#nothing-is-transcribed-or-the-first-utterance-is-slow).

### Changing the model

Set `MODEL_NAME` in `voice_typer/transcribe.py` to any faster-whisper model name, such as `small.en` or `large-v3-turbo`. The new model downloads on the next launch. Larger models make fewer mistakes, but are slower on a CPU.

To dictate in another language, use a multilingual model (a name without `.en`) and change `language="en"` in `transcribe_audio()` as well.

The model's size is also written in the download log message in `transcribe.py`, the package description in `packaging/build-deb.sh`, and these documents.

## Typing the Text

Wayland does not let one application send keystrokes to another directly. `keyboard.py` uses the XDG Remote Desktop Portal instead, which needs neither root nor X11. The protocol is `CreateSession`, `SelectDevices`, `Start`, then `NotifyKeyboardKeysym` for each key press and release.

- **Permission:** the first `Start` shows the desktop's permission dialog. The portal then returns a restore token, saved in the config file, which skips the dialog from then on. If the user refuses, the token is cleared so the next attempt asks again.
- **Lost sessions:** the desktop can close a session, for example after hours of idling. The app then opens a new one with the restore token and types the rest of the text, once per phrase.
- **`_send_key()` waits for each reply on purpose.** Without that wait, key events outrun the compositor and arrive scrambled and truncated.

Rules for QtDBus arguments, each found by experiment:

- `uint32` values must be `QDBusArgument(v, QMetaType.Type.UInt)`. A plain Python int is sent as `int32`, and the portal rejects the message. The rejection is only logged, so the symptom is that nothing gets typed.
- `a{sv}` options must be plain Python dicts. Wrapping the values in `QDBusVariant` crashes xdg-desktop-portal.
- Object paths must be `QDBusObjectPath`, never a string.
- Signal handlers must be `@pyqtSlot` methods of a `QObject`.

## The User Interface

### Main window

`window.py` holds one row: the Enable Mic check box, the recalibrate button (shown only while auto-adjust is on) and the gear. It has minimize and close buttons, but no maximize button.

**The main window must never resize itself.** On Wayland, GNOME's compositor replays an old size on focus changes, and a window that had resized itself would get that size back, with its widgets overlapping. This is why Settings is a separate dialog, and why the recalibrate button keeps its space while hidden. The user can change the width, which is saved on close. The height is fixed.

### Settings dialog

`settings_dialog.py` owns widgets and input validation, and nothing else. It sends validated values out as signals, and the window applies them. Most settings affect a running recorder, so the window is the single owner of both the recorder and the config file.

Its **Help** button opens the User Guide. The button is here, and the app has no menu bar, because the main window is kept small on purpose.

### User Guide window

`help.py` shows `docs/USER_GUIDE.md` with windowchrome's markdown viewer. The file is found beside the package, both in the checkout and under `/usr/lib/voxenter`. The window is a child of the main window, not of the Settings dialog, so it stays open when Settings is closed. `closeEvent()` in `window.py` closes it.

Links between files in `docs/` must stay inside that folder, because the rest of the project isn't installed.

### Window frame

Every window and dialog gets its title bar and border from `windowchrome.apply_frame()`, called before the window is first shown. Show message boxes through `messages.py`, never with `QMessageBox.warning()` and friends, which leave nothing to frame.

- Never call `setContentsMargins()` on a framed window. Put margins on its layout.
- Set the phase color through the window's palette, not a stylesheet. The frame paints over a stylesheet background.
- Put stylesheets on the individual controls. A stylesheet on the window stops its palette from reaching the frame.

`AGENTS.md` gives the reasoning behind these and the other interface choices.

## Configuration File

Settings are in `~/.config/voxenter.yaml`:

| Key | Default | Meaning |
|-----|---------|---------|
| `audio_device` | `null` | microphone name; `null` is the system default |
| `silence_threshold` | `0.005` | overwritten by each calibration |
| `auto_adjust_sensitivity` | `true` | calibrate at every launch |
| `voice_threshold` | `high` | the Voice Sensitivity setting: `low`, `medium` or `high` |
| `mic_auto_off_timeout` | `30` | seconds; `0` turns auto-off off |
| `window_width` | `400` | main window width in pixels |
| `portal_restore_token` | `null` | skips the portal's permission dialog |

Missing keys, and numbers or booleans that can't be read, fall back to the defaults. Don't rename the file: that would lose the restore token and make every user go through the permission dialog again.

Save one setting at a time, with the window's `_save_setting()`. `keyboard.py` writes a new restore token to the file while the window still holds a copy from launch, and saving that whole copy would put the old token back.

## Logging

The log is overwritten on every launch:

- From the checkout: `voice_typer.log` in the project folder
- Installed: `~/.local/state/voxenter/voice_typer.log` (or under `$XDG_STATE_HOME`)

The same lines go to the console. Never log audio or transcribed text, only lengths: what people say is private.

Useful lines when a phrase goes missing or is slow:

| Line | Tells you |
|------|-----------|
| `Model loaded in` | the model is ready, and how long it took, download included |
| `VOICE CONFIRMED` | the loudness that counted as speech, and the threshold, with the voice sensitivity applied |
| `TRIGGERING WHISPER` | the phrase's length, voiced time and peak loudness |
| `SUBMITTING TO WHISPER` … `WHISPER RETURNED` | how long transcription took |
| `Calibration:` | the measured noise and the threshold chosen |

`transcribe.py` also has commented-out `log.debug` calls for diagnosing a quiet microphone. Uncomment them when needed.
