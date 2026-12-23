"""Conversion temps réel : portage de start_vc() et audio_callback() de realtime_gui.py."""
import os
import sys
from pathlib import Path

import numpy as np

from audio import BLOCK_TIME

RVC_DIR = Path(os.environ.get("RVC_DIR", r"C:\RVC"))
CROSSFADE_TIME = 0.05  # valeurs par défaut de RVC
EXTRA_TIME = 2.5


class Engine:
    def __init__(self, pth_path, index_path=""):
        os.chdir(RVC_DIR)  # RVC charge hubert et rmvpe par des chemins relatifs
        if str(RVC_DIR) not in sys.path:
            sys.path.insert(0, str(RVC_DIR))
        import torch
        import torchaudio.transforms as tat

        argv, sys.argv = sys.argv, sys.argv[:1]  # Config() lit la ligne de commande
        try:
            from configs.config import Config

            config = Config()
        finally:
            sys.argv = argv
        from infer import rtrvc

        self.paths = (pth_path, index_path)
        # index_rate=1 à la construction pour charger l'index tout de suite.
        self.rvc = rtrvc.RVC(0, 0, pth_path, index_path, 1 if index_path else 0, config)
        # RVC avale ses exceptions : on vérifie que tout a bien été chargé.
        if getattr(self.rvc, "net_g", None) is None or not hasattr(self.rvc, "tgt_sr"):
            raise RuntimeError("modèle ou index illisible (détail dans la console)")

        self.device = config.device
        self.samplerate = self.rvc.tgt_sr
        zc = self.zc = self.samplerate // 100  # 10 ms
        frames = lambda seconds: int(round(seconds * self.samplerate / zc)) * zc
        self.block = frames(BLOCK_TIME)
        self.block_16k = 160 * self.block // zc
        crossfade = frames(CROSSFADE_TIME)
        self.sola_buffer_size = min(crossfade, 4 * zc)
        self.sola_search = zc
        self.extra = frames(EXTRA_TIME)

        zeros = lambda size: torch.zeros(size, device=self.device, dtype=torch.float32)
        self.input_wav = zeros(self.extra + crossfade + self.sola_search + self.block)
        self.input_wav_16k = zeros(160 * self.input_wav.shape[0] // zc)
        self.sola_buffer = zeros(self.sola_buffer_size)
        self.sola_kernel = torch.ones(1, 1, self.sola_buffer_size, device=self.device)
        self.fade_in = torch.sin(0.5 * np.pi * torch.linspace(0, 1, self.sola_buffer_size, device=self.device)) ** 2
        self.resampler = tat.Resample(self.samplerate, 16000, dtype=torch.float32).to(self.device)
        self.skip_head = self.extra // zc
        self.return_length = (self.block + self.sola_buffer_size + self.sola_search) // zc

        # Premier passage à vide : charge RMVPE et prépare CUDA avant le direct.
        probe = 0.05 * np.sin(2 * np.pi * 220 * np.arange(self.block) / self.samplerate).astype("float32")
        for _ in range(3):
            self.process(probe)
        self.reset()

    def reset(self):
        for buffer in (self.input_wav, self.input_wav_16k, self.sola_buffer,
                       self.rvc.cache_pitch, self.rvc.cache_pitchf):
            buffer.zero_()

    def set_pitch(self, semitones):
        self.rvc.change_key(round(semitones))

    def set_index_rate(self, rate):
        self.rvc.index_rate = rate if self.paths[1] else 0

    def process(self, mono):
        """Un bloc mono float32 à self.samplerate -> le bloc converti, même taille."""
        import librosa
        import torch
        import torch.nn.functional as F

        block, zc = self.block, self.zc
        self.input_wav[:-block] = self.input_wav[block:].clone()
        self.input_wav[-block:] = torch.from_numpy(mono).to(self.device)
        self.input_wav_16k[: -self.block_16k] = self.input_wav_16k[self.block_16k :].clone()
        self.input_wav_16k[-160 * (block // zc + 1) :] = self.resampler(self.input_wav[-block - 2 * zc :])[160:]

        out = self.rvc.infer(self.input_wav_16k, self.block_16k, self.skip_head, self.return_length, "rmvpe")

        # Le volume de la sortie suit celui du micro (rms_mix_rate = 0 dans RVC).
        def envelope(wave):
            rms = librosa.feature.rms(y=wave.cpu().numpy(), frame_length=4 * zc, hop_length=zc)
            rms = torch.from_numpy(rms).to(self.device)
            return F.interpolate(rms[None], size=out.shape[0] + 1, mode="linear", align_corners=True)[0, 0, :-1]

        target = envelope(self.input_wav[self.extra :][: out.shape[0]])
        out *= target / envelope(out).clamp(min=1e-3)

        # SOLA : raccorde deux blocs sans clic (algorithme de DDSP-SVC).
        head = out[None, None, : self.sola_buffer_size + self.sola_search]
        nominator = F.conv1d(head, self.sola_buffer[None, None])
        denominator = torch.sqrt(F.conv1d(head**2, self.sola_kernel) + 1e-8)
        out = out[int(torch.argmax(nominator[0, 0] / denominator[0, 0])) :]
        out[: self.sola_buffer_size] *= self.fade_in
        out[: self.sola_buffer_size] += self.sola_buffer * (1 - self.fade_in)
        self.sola_buffer[:] = out[block : block + self.sola_buffer_size]
        return out[:block].cpu().numpy()
