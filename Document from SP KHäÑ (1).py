"""NEXORA - sound effects engine.

Nothing has to be installed: the sounds are synthesised by this file itself
(sine waves with a soft envelope), saved once as small .wav files in the
temporary folder of the computer, and played with whatever the system has:

    Windows : winsound            (built into Python, no pip install)
    other   : pygame (if present), else afplay (macOS), paplay / aplay (Linux)

If no player can be found the application simply stays silent.

Usage:
    sound = SoundManager(enabled=True)
    sound.play("click")
    sound.set_enabled(False)
"""

import math
import random
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path

SAMPLE_RATE = 22050

# note frequencies (Hz)
C4, C5, E5, G5, B5, C6, E6 = 261.63, 523.25, 659.25, 783.99, 987.77, 1046.50, 1318.51


# ------------------------------------------------------------------ synthesis
def _tone(freq, duration, volume=0.5, decay=8.0, attack=0.004,
          harmonics=((1, 1.0), (2, 0.28), (3, 0.10)), vibrato=0.0):
    """A plucked / bell-like tone as a list of float samples in [-1, 1]."""
    count = max(1, int(SAMPLE_RATE * duration))
    total = sum(weight for _, weight in harmonics)
    samples = []
    for i in range(count):
        t = i / SAMPLE_RATE
        envelope = min(1.0, t / attack) * math.exp(-decay * t)
        pitch = freq * (1.0 + vibrato * math.sin(2 * math.pi * 5.5 * t))
        value = sum(weight * math.sin(2 * math.pi * pitch * h * t)
                    for h, weight in harmonics) / total
        samples.append(value * envelope * volume)
    fade = min(count, int(0.004 * SAMPLE_RATE))
    for i in range(fade):          # tiny fade-out: no click at the end
        samples[count - 1 - i] *= i / fade
    return samples


def _mix(*parts):
    """Mix (offset_seconds, samples) parts into one list."""
    length = max(int(offset * SAMPLE_RATE) + len(data) for offset, data in parts)
    out = [0.0] * length
    for offset, data in parts:
        start = int(offset * SAMPLE_RATE)
        for i, value in enumerate(data):
            out[start + i] += value
    return out


def _echo(samples, delay, gain, repeats=2):
    parts = [(0.0, samples)]
    for r in range(1, repeats + 1):
        parts.append((delay * r, [v * (gain ** r) for v in samples]))
    return _mix(*parts)


def _whoosh(duration=0.3, volume=0.35):
    """Filtered noise whose brightness rises and falls: a soft swish."""
    rng = random.Random(3)
    count = int(SAMPLE_RATE * duration)
    out, state = [], 0.0
    for i in range(count):
        position = i / count
        alpha = 0.03 + 0.45 * math.sin(math.pi * position) ** 2
        state += alpha * (rng.uniform(-1, 1) - state)
        out.append(state * math.sin(math.pi * position) * volume * 2.2)
    return out


def _square(freq, duration, volume=0.3, decay=7.0):
    count = int(SAMPLE_RATE * duration)
    out = []
    for i in range(count):
        t = i / SAMPLE_RATE
        wave_value = 1.0 if math.sin(2 * math.pi * freq * t) >= 0 else -1.0
        out.append(wave_value * volume * math.exp(-decay * t))
    fade = min(count, int(0.006 * SAMPLE_RATE))
    for i in range(fade):          # tiny fade-out: no click at the end
        out[count - 1 - i] *= i / fade
    return out


def _arpeggio(notes, step, length, volume=0.4, decay=9.0):
    return _mix(*[(i * step, _tone(freq, length, volume, decay)) for i, freq in enumerate(notes)])


SOUND_BUILDERS = {
    "click":      lambda: _mix((0.0, _tone(1250, 0.06, 0.32, 55)), (0.0, _tone(2500, 0.04, 0.10, 70))),
    "hover":      lambda: _tone(2200, 0.03, 0.2, 110),
    "tick":       lambda: _tone(1800, 0.02, 0.18, 140),
    "open":       lambda: _mix((0.0, _tone(E5, 0.22, 0.34, 14)), (0.07, _tone(B5, 0.26, 0.34, 12))),
    "back":       lambda: _mix((0.0, _tone(B5, 0.2, 0.32, 14)), (0.07, _tone(E5, 0.26, 0.32, 12))),
    "toggle_on":  lambda: _mix((0.0, _tone(880, 0.09, 0.34, 18)), (0.06, _tone(1320, 0.12, 0.34, 16))),
    "toggle_off": lambda: _mix((0.0, _tone(1320, 0.09, 0.30, 18)), (0.06, _tone(880, 0.12, 0.30, 16))),
    "success":    lambda: _arpeggio([C5, E5, G5, C6], 0.08, 0.36, 0.34, 9),
    "error":      lambda: _mix((0.0, _square(220, 0.2, 0.26)), (0.11, _square(165, 0.24, 0.26))),
    "whoosh":     lambda: _whoosh(),
    "startup":    lambda: _echo(_mix(
        (0.0, _arpeggio([C5, E5, G5, C6, E6], 0.11, 0.8, 0.34, 4.6)),
        (0.0, _tone(C4, 1.1, 0.16, 2.6, harmonics=((1, 1.0), (2, 0.5))))), 0.18, 0.32),
}


def write_wav(path, samples):
    """Save float samples as a 16-bit mono wav file."""
    frames = bytearray()
    for value in samples:
        value = max(-1.0, min(1.0, value))
        frames += struct.pack("<h", int(value * 32767))
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(SAMPLE_RATE)
        handle.writeframes(bytes(frames))


# ------------------------------------------------------------------- manager
class SoundManager:
    """Creates the sounds on first use and plays them without blocking the GUI."""

    CACHE_NAME = "nexora_sounds_v2"

    def __init__(self, enabled=True, cache_dir=None):
        self.enabled = bool(enabled)
        self.cache_dir = Path(cache_dir) if cache_dir else Path(tempfile.gettempdir()) / self.CACHE_NAME
        self.files = {}
        self.backend = "none"
        self._player = None
        self._pygame = None
        self._pygame_sounds = {}
        self._last_played = {}
        self._winsound = None
        self._prepare_files()
        self._pick_backend()

    # ------------------------------------------------------------- setup
    def _prepare_files(self):
        try:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
        except OSError:
            return
        for name, builder in SOUND_BUILDERS.items():
            path = self.cache_dir / f"{name}.wav"
            try:
                if not path.exists() or path.stat().st_size < 100:
                    write_wav(path, builder())
                self.files[name] = path
            except Exception:
                continue

    def _pick_backend(self):
        if not self.files:
            return
        if sys.platform.startswith("win"):
            try:
                import winsound
                self._winsound = winsound
                self.backend = "winsound"
                return
            except Exception:
                pass
        try:
            import pygame
            pygame.mixer.init(frequency=SAMPLE_RATE, size=-16, channels=1)
            self._pygame = pygame
            self._pygame_sounds = {name: pygame.mixer.Sound(str(path))
                                   for name, path in self.files.items()}
            self.backend = "pygame"
            return
        except Exception:
            self._pygame = None
        for player in ("afplay", "paplay", "aplay"):
            found = shutil.which(player)
            if found:
                self._player = found
                self.backend = player
                return

    # --------------------------------------------------------------- api
    @property
    def names(self):
        return sorted(self.files)

    def set_enabled(self, enabled):
        self.enabled = bool(enabled)
        if not self.enabled:
            self.stop()

    def play(self, name, throttle=0.0):
        """Play a sound by name. `throttle` = minimum seconds between two plays."""
        if not self.enabled or self.backend == "none" or name not in self.files:
            return
        now = time.monotonic()
        if throttle and now - self._last_played.get(name, 0.0) < throttle:
            return
        self._last_played[name] = now
        path = str(self.files[name])
        try:
            if self.backend == "winsound":
                flags = (self._winsound.SND_FILENAME | self._winsound.SND_ASYNC
                         | self._winsound.SND_NODEFAULT)
                self._winsound.PlaySound(path, flags)
            elif self.backend == "pygame":
                self._pygame_sounds[name].play()
            else:
                subprocess.Popen([self._player, path], stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL)
        except Exception:
            pass

    def stop(self):
        try:
            if self.backend == "winsound":
                self._winsound.PlaySound(None, self._winsound.SND_PURGE)
            elif self.backend == "pygame":
                self._pygame.mixer.stop()
        except Exception:
            pass

    def describe(self):
        if self.backend == "none":
            return "Sound engine: no audio player found (the app stays silent)."
        notes = {"winsound": "winsound (built into Windows, nothing to install)",
                 "pygame": "pygame mixer", "afplay": "afplay (macOS)",
                 "paplay": "paplay (Linux)", "aplay": "aplay (Linux)"}
        return f"Sound engine: {notes.get(self.backend, self.backend)}, {len(self.files)} effects."


class NullSound:
    """Same interface as SoundManager, but silent (used if this file is missing)."""

    enabled = False
    backend = "none"
    names = []

    def set_enabled(self, enabled):
        self.enabled = False

    def play(self, name, throttle=0.0):
        pass

    def stop(self):
        pass

    def describe(self):
        return "Sound engine: sound_effects.py was not found."


if __name__ == "__main__":
    manager = SoundManager(enabled=True)
    print(manager.describe())
    for sound_name in ("startup", "click", "open", "back", "toggle_on", "toggle_off",
                       "success", "error", "whoosh"):
        print("playing", sound_name)
        manager.play(sound_name)
        time.sleep(1.4 if sound_name == "startup" else 0.7)
