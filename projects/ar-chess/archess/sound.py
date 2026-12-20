"""Synthesized sound effects for AR Chess (no audio files needed)."""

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

    Sounds: grab (piece caught), drop/move, check, checkmate fanfare, illegal.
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

    def grab(self):
        wave = np.concatenate([
            self._note(560, 0.05, 0.45, 70),
            self._note(190, 0.09, 0.6, 32),
        ])
        self._play(wave)

    def drop(self):
        self._play(self._note(150, 0.10, 0.6, 30))

    def capture(self):
        wave = np.concatenate([
            self._note(820, 0.04, 0.4, 90),
            self._note(240, 0.07, 0.55, 40),
            self._note(140, 0.12, 0.6, 25),
        ])
        self._play(wave)

    def move(self):
        self._play(self._note(220, 0.06, 0.35, 45))

    def check(self):
        wave = np.concatenate([
            self._note(740, 0.09, 0.45, 30),
            np.zeros(int(SR * 0.06), np.float32),
            self._note(988, 0.14, 0.5, 28),
        ])
        self._play(wave)

    def checkmate(self):
        notes = [(523.25, 0.15), (659.25, 0.15), (783.99, 0.15), (1046.5, 0.4)]
        parts = [self._note(f, d, 0.5, 18) for f, d in notes]
        wave = np.concatenate(parts)
        self._play(wave)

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

    def illegal(self):
        n = int(SR * 0.22)
        t = np.arange(n) / SR
        env = np.exp(-t * 14)
        buzz = (np.sin(2 * np.pi * 95 * t) + 0.5 * np.sin(2 * np.pi * 190 * t)
                + 0.3 * np.sin(2 * np.pi * 285 * t))
        self._play((0.5 * env * buzz).astype(np.float32))
