"""Synthesized sound effects for AR Carrom (no audio files needed)."""

import numpy as np

try:
    import sounddevice as sd
    _HAS_AUDIO = True
except Exception:
    sd = None
    _HAS_AUDIO = False

SR = 44100


class SoundFX:
    """Plays short synthesized sounds via sounddevice.

    Sounds: place (striker grabbed), move, flick, coin clack, cushion thud,
    pocket drop, queen chime, foul buzz and win/lose fanfares.
    """

    def __init__(self):
        self._ok = _HAS_AUDIO
        self._ready = False

    @staticmethod
    def _note(freq, dur, vol=0.5, decay=None):
        n = int(SR * dur)
        t = np.arange(n) / SR
        if decay:
            env = np.exp(-t * decay)
        else:
            env = np.minimum(t / 0.01, 1.0)
            env = np.minimum(env, np.clip((dur - t) / 0.04, 0.0, 1.0))
        return (vol * env * np.sin(2 * np.pi * freq * t)).astype(np.float32)

    def _play(self, wave):
        if not self._ok:
            return
        try:
            if not self._ready:
                sd.default.samplerate = SR
                self._ready = True
            sd.play(wave, SR)
        except Exception:
            pass

    def place(self):
        self._play(self._note(520, 0.06, 0.4, 55))

    def move(self):
        self._play(self._note(340, 0.06, 0.35, 45))

    def shoot(self, strength=1.0):
        vol = 0.3 + 0.4 * strength
        wave = np.concatenate([
            self._note(240, 0.04, vol, 90),
            self._note(120, 0.09, vol, 38),
        ])
        self._play(wave)

    def clack(self, strength=1.0):
        vol = 0.2 + 0.6 * min(strength, 1.0)
        freq = 850 + 450 * min(strength, 1.0)
        self._play(self._note(freq, 0.035, vol, 130))

    def wall(self, strength=1.0):
        vol = 0.15 + 0.5 * min(strength, 1.0)
        self._play(self._note(150, 0.06, vol, 55))

    def pocket(self):
        wave = np.concatenate([
            self._note(420, 0.05, 0.5, 60),
            self._note(180, 0.12, 0.6, 26),
        ])
        self._play(wave)

    def queen(self):
        wave = np.concatenate([
            self._note(880, 0.09, 0.45, 30),
            self._note(1174.66, 0.16, 0.5, 24),
        ])
        self._play(wave)

    def foul(self):
        n = int(SR * 0.22)
        t = np.arange(n) / SR
        env = np.exp(-t * 14)
        buzz = (np.sin(2 * np.pi * 95 * t) + 0.5 * np.sin(2 * np.pi * 190 * t)
                + 0.3 * np.sin(2 * np.pi * 285 * t))
        self._play((0.5 * env * buzz).astype(np.float32))

    def win(self):
        notes = [(523.25, 0.12), (659.25, 0.12), (783.99, 0.12),
                 (1046.5, 0.18), (1318.5, 0.45)]
        wave = np.concatenate([self._note(f, d, 0.5, 20) for f, d in notes])
        self._play(wave)

    def lose(self):
        notes = [(392.0, 0.14), (329.63, 0.14), (261.63, 0.3)]
        wave = np.concatenate([self._note(f, d, 0.5, 16) for f, d in notes])
        self._play(wave)

    def reset(self):
        wave = np.concatenate([
            self._note(440, 0.06, 0.4, 40),
            np.zeros(int(SR * 0.04), np.float32),
            self._note(660, 0.07, 0.4, 40),
            np.zeros(int(SR * 0.04), np.float32),
            self._note(880, 0.10, 0.45, 30),
        ])
        self._play(wave)

    def undo(self):
        wave = np.concatenate([
            self._note(520, 0.07, 0.4, 35),
            np.zeros(int(SR * 0.04), np.float32),
            self._note(340, 0.12, 0.45, 28),
        ])
        self._play(wave)

    def quit(self):
        wave = np.concatenate([
            self._note(392, 0.12, 0.4, 20),
            self._note(311, 0.12, 0.4, 20),
            self._note(233, 0.28, 0.45, 12),
        ])
        self._play(wave)
