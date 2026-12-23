"""Routage audio : micro -> noise gate -> process() -> sortie."""
import time
import traceback

import numpy as np
import sounddevice as sd

BLOCK_TIME = 0.15  # s ; plus court = moins de latence, mais le calcul doit tenir dans un bloc


def list_devices(kind):
    """{nom: index} des périphériques WASAPI ; kind = "input" ou "output"."""
    apis = sd.query_hostapis()
    return {
        d["name"]: i
        for i, d in enumerate(sd.query_devices())
        if d[f"max_{kind}_channels"] > 0 and "WASAPI" in apis[d["hostapi"]]["name"]
    }


def refresh_devices():
    # PortAudio garde la liste en cache ; même méthode que realtime_gui.py. Flux arrêté uniquement.
    sd._terminate()
    sd._initialize()


def noise_gate(mono, samplerate, threshold_db):
    """Coupe les tranches de 10 ms sous le seuil. -60 dB = désactivé, comme dans RVC."""
    if threshold_db <= -60:
        return mono
    out = mono.copy()
    hop = samplerate // 100
    for start in range(0, len(out), hop):
        frame = out[start : start + hop]
        if 20 * np.log10(np.sqrt(np.mean(frame**2)) + 1e-10) < threshold_db:
            frame[:] = 0
    return out


class AudioRouter:
    def __init__(self):
        self.threshold_db = -60.0
        self.process = lambda mono: mono  # remplacé par Engine.process quand un modèle est chargé
        self.error = None
        self.stream = None
        self.process_ms = 0.0

    def callback(self, indata, outdata, frames, time_info, status):
        start = time.perf_counter()
        if status:
            print(status)
        mono = noise_gate(indata.mean(axis=1), self.samplerate, self.threshold_db)
        try:
            outdata[:] = self.process(mono)[:, None]
        except Exception as error:  # sinon le flux s'arrête sans explication
            traceback.print_exc()
            self.error = str(error)
            raise sd.CallbackAbort
        self.process_ms = (time.perf_counter() - start) * 1000

    def start(self, input_index, output_index, samplerate=None):
        device_in = sd.query_devices(input_index)
        device_out = sd.query_devices(output_index)
        self.samplerate = samplerate or int(device_in["default_samplerate"])
        self.error = None
        self.stream = sd.Stream(
            device=(input_index, output_index),
            samplerate=self.samplerate,
            blocksize=round(self.samplerate * BLOCK_TIME),
            channels=(min(device_in["max_input_channels"], 2), min(device_out["max_output_channels"], 2)),
            dtype="float32",
            # auto_convert : micro et sortie peuvent avoir des fréquences différentes.
            extra_settings=sd.WasapiSettings(auto_convert=True),
            callback=self.callback,
        )
        self.stream.start()

    def stop(self):
        if self.stream:
            self.stream.abort()
            self.stream.close()
            self.stream = None

    @property
    def active(self):
        return bool(self.stream) and self.stream.active

    def latency_ms(self):
        """Même estimation que realtime_gui.py : tampon de sortie annoncé + un bloc (+ le calcul)."""
        return (self.stream.latency[1] + BLOCK_TIME) * 1000 + self.process_ms
