"""Interface CustomTkinter du voice changer."""
import threading
import traceback
from pathlib import Path
from tkinter import filedialog

import customtkinter as ctk

from audio import BLOCK_TIME, AudioRouter, list_devices, refresh_devices
from engine import RVC_DIR, Engine


class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("dark")
        self.title("Voice Changer RVC")
        self.resizable(False, False)
        self.router = AudioRouter()
        self.pth_path = self.index_path = ""
        self.engine = self.loaded = None
        self.grid_columnconfigure(1, weight=1)
        self.row = 0

        self.input_menu = self.menu("Microphone")
        self.output_menu = self.menu("Sortie")
        self.refresh_button = ctk.CTkButton(self, text="Actualiser les périphériques", command=self.reload_devices,
                                            fg_color="transparent", border_width=1)
        self.place_row(None, self.refresh_button)

        self.file_picker("Modèle .pth", "pth_path", "assets/weights", "*.pth")
        self.file_picker("Index (optionnel)", "index_path", "assets/indices", "*.index")

        self.pitch = self.slider("Pitch (demi-tons)", -12, 12, 24, 0, "{:+.0f}",
                                 lambda value: self.engine and self.engine.set_pitch(value))
        self.index_rate = self.slider("Index rate", 0, 1, 100, 0, "{:.2f}",
                                      lambda value: self.engine and self.engine.set_index_rate(value))
        self.slider("Seuil de bruit (dB)", -60, 0, 60, -60, "{:.0f}",
                    lambda value: setattr(self.router, "threshold_db", value))

        self.button = ctk.CTkButton(self, text="Démarrer", height=44, command=self.toggle)
        self.place_row(None, self.button)
        self.status = ctk.CTkLabel(self, text="● Arrêté", text_color="gray")
        self.place_row(None, self.status)
        ctk.CTkLabel(self, text="Sans modèle, la voix passe telle quelle.",
                     text_color="gray").grid(row=self.row, column=0, columnspan=3, pady=(0, 10))

        self.reload_devices()
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.poll()

    def place_row(self, label, widget, extra=None):
        if label:
            ctk.CTkLabel(self, text=label).grid(row=self.row, column=0, sticky="w", padx=16, pady=6)
            widget.grid(row=self.row, column=1, sticky="ew", padx=(0, 8), pady=6)
        else:
            widget.grid(row=self.row, column=0, columnspan=3, sticky="ew", padx=16, pady=6)
        if extra:
            extra.grid(row=self.row, column=2, padx=(0, 16))
        self.row += 1

    def menu(self, label):
        widget = ctk.CTkOptionMenu(self, width=340, dynamic_resizing=False, values=[""])
        self.place_row(label, widget)
        widget.grid(columnspan=2, padx=(0, 16))
        return widget

    def file_picker(self, label, attribute, folder, pattern):
        name = ctk.CTkLabel(self, text="Aucun fichier", anchor="w", text_color="gray")

        def browse():
            path = filedialog.askopenfilename(initialdir=RVC_DIR / folder, filetypes=[(pattern, pattern)])
            if path:
                setattr(self, attribute, path)
                name.configure(text=Path(path).name)

        self.place_row(label, name, ctk.CTkButton(self, text="Parcourir", width=90, command=browse))

    def slider(self, label, low, high, steps, start, fmt, on_change=None):
        value_label = ctk.CTkLabel(self, text=fmt.format(start), width=50)

        def changed(value):
            value_label.configure(text=fmt.format(value))
            if on_change:
                on_change(value)

        widget = ctk.CTkSlider(self, from_=low, to=high, number_of_steps=steps, command=changed)
        widget.set(start)
        self.place_row(label, widget, value_label)
        return widget

    def reload_devices(self):
        refresh_devices()
        self.inputs, self.outputs = list_devices("input"), list_devices("output")
        for menu, devices, preferred in ((self.input_menu, self.inputs, ("Micro",)),
                                         (self.output_menu, self.outputs, ("CABLE Input", "Voicemeeter Input"))):
            names = list(devices) or ["Aucun périphérique"]
            menu.configure(values=names)
            menu.set(next((n for word in preferred for n in names if word.lower() in n.lower()), names[0]))

    def toggle(self):
        if self.router.stream:
            self.stop()
            return
        self.button.configure(state="disabled", text="Chargement du modèle…")
        self.loaded = None
        paths = (self.pth_path, self.index_path)

        def load():  # hors du fil de l'interface : le premier chargement prend plusieurs secondes
            try:
                if not paths[0]:
                    self.loaded = (None,)
                elif self.engine and self.engine.paths == paths:
                    self.engine.reset()
                    self.loaded = (self.engine,)
                else:
                    self.loaded = (Engine(*paths),)
            except Exception as error:
                traceback.print_exc()
                self.loaded = error

        self.loader = threading.Thread(target=load, daemon=True)
        self.loader.start()
        self.after(100, self.finish_start)

    def finish_start(self):
        if self.loader.is_alive():
            self.after(100, self.finish_start)
            return
        self.button.configure(state="normal")
        try:
            if isinstance(self.loaded, Exception):
                raise self.loaded
            engine = self.loaded[0]
            if engine:
                self.engine = engine
                engine.set_pitch(self.pitch.get())
                engine.set_index_rate(self.index_rate.get())
            self.router.process = engine.process if engine else (lambda mono: mono)
            self.router.start(self.inputs[self.input_menu.get()], self.outputs[self.output_menu.get()],
                              engine and engine.samplerate)
        except Exception as error:  # KeyError (aucun périphérique) ou refus de PortAudio
            self.stop(f"Impossible de démarrer : {error}\nPériphérique peut-être occupé (Voicemeeter ?) : essaie-en un autre.")
            return
        self.button.configure(text="Arrêter", fg_color="#b33a3a", hover_color="#8f2e2e")
        for widget in (self.input_menu, self.output_menu, self.refresh_button):
            widget.configure(state="disabled")

    def stop(self, error=None):
        self.router.stop()
        theme = ctk.ThemeManager.theme["CTkButton"]
        self.button.configure(text="Démarrer", fg_color=theme["fg_color"], hover_color=theme["hover_color"])
        for widget in (self.input_menu, self.output_menu, self.refresh_button):
            widget.configure(state="normal")
        self.status.configure(text=f"● {error or 'Arrêté'}", text_color="#e06666" if error else "gray",
                              wraplength=460)

    def poll(self):
        if self.router.active:
            slow = self.router.process_ms > BLOCK_TIME * 1000
            self.status.configure(text=f"● En direct  ·  latence ≈ {self.router.latency_ms():.0f} ms"
                                       f"  ·  calcul {self.router.process_ms:.0f} ms" + ("  (trop lent)" if slow else ""),
                                  text_color="#e0a030" if slow else "#4cc27a")
        elif self.router.stream:
            self.stop(self.router.error or "Flux audio interrompu (périphérique débranché ?)")
        self.after(200, self.poll)

    def close(self):
        self.router.stop()
        self.destroy()


if __name__ == "__main__":
    App().mainloop()
