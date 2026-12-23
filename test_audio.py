"""Autotest du routage, sans matériel : python test_audio.py"""
import numpy as np

from audio import AudioRouter, noise_gate

rate = 48000
loud, quiet = np.full(480, 0.5, "float32"), np.full(480, 0.001, "float32")
signal = np.concatenate([loud, quiet])

assert np.array_equal(noise_gate(signal, rate, -60), signal), "-60 dB doit désactiver le gate"
gated = noise_gate(signal, rate, -40)
assert np.array_equal(gated[:480], loud) and not gated[480:].any()
assert signal[480:].all(), "l'entrée ne doit pas être modifiée"

router = AudioRouter()
router.samplerate = rate
out = np.zeros((960, 2), "float32")
router.callback(np.stack([signal, signal], axis=1), out, 960, None, None)
assert np.allclose(out[:, 0], signal) and np.allclose(out[:, 1], signal)
print("OK")
