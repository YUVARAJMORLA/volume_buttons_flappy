"""Procedural retro sound effects for Flappy Earphone using pygame.mixer."""

from __future__ import annotations

import array
import math
from typing import Optional

import pygame

SAMPLE_RATE = 44100


def _make_tone(
    freq_start: float,
    freq_end: float,
    duration_s: float,
    volume: float = 0.25,
    wave: str = "sine",
) -> pygame.mixer.Sound:
    """Generate a mono 16-bit PCM sound with linear frequency sweep and decay."""
    n_samples = max(1, int(SAMPLE_RATE * duration_s))
    buf = array.array("h")
    phase = 0.0
    for i in range(n_samples):
        t = i / n_samples
        freq = freq_start + (freq_end - freq_start) * t
        phase += 2.0 * math.pi * freq / SAMPLE_RATE
        if wave == "square":
            val = 1.0 if math.sin(phase) >= 0 else -1.0
        elif wave == "triangle":
            val = 2.0 * abs(2.0 * ((phase / (2.0 * math.pi)) % 1.0) - 1.0) - 1.0
        else:
            val = math.sin(phase)

        # Smooth attack and exponential-like decay
        env = min(1.0, i / (SAMPLE_RATE * 0.008)) * (1.0 - t) ** 1.3
        sample = int(max(-32767, min(32767, val * env * volume * 32767)))
        buf.append(sample)
    return pygame.mixer.Sound(buffer=buf)


class SoundBank:
    """Holds synthesized game sounds and supports muting."""

    def __init__(self) -> None:
        self.muted = False
        self.enabled = False
        self.flap_up: Optional[pygame.mixer.Sound] = None
        self.dive_down: Optional[pygame.mixer.Sound] = None
        self.score: Optional[pygame.mixer.Sound] = None
        self.pause: Optional[pygame.mixer.Sound] = None
        self.hit: Optional[pygame.mixer.Sound] = None

        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(frequency=SAMPLE_RATE, size=-16, channels=1, buffer=512)
            self.flap_up = _make_tone(340, 620, 0.10, volume=0.22, wave="triangle")
            self.dive_down = _make_tone(420, 190, 0.10, volume=0.20, wave="triangle")
            self.score = _make_tone(660, 990, 0.14, volume=0.22, wave="sine")
            self.pause = _make_tone(520, 520, 0.09, volume=0.18, wave="sine")
            self.hit = _make_tone(200, 70, 0.24, volume=0.30, wave="square")
            self.enabled = True
        except pygame.error:
            self.enabled = False

    def play(self, sound: Optional[pygame.mixer.Sound]) -> None:
        if self.enabled and not self.muted and sound is not None:
            sound.play()
