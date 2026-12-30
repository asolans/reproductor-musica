"""Controls de reproducció que comparteixen la barra de la finestra i la miniatura."""
from gi.repository import GLib, Gtk

from .ginys import boto, etiqueta, temps
from .motor import SONANT


class Botons(Gtk.Box):
    """Anterior, reprodueix o pausa, i següent."""

    def __init__(self, motor):
        super().__init__(spacing=6)
        self.append(boto("media-skip-backward-symbolic", "Pista anterior", motor.anterior, "flat"))
        self.commuta = boto("media-playback-start-symbolic", "Reprodueix", motor.commuta, "circular")
        self.append(self.commuta)
        self.append(boto("media-skip-forward-symbolic", "Pista següent", motor.seguent, "flat"))
        motor.connect("estat", self._estat)
        self._estat(motor)

    def _estat(self, m):
        sona = m.estat == SONANT
        self.commuta.set_icon_name(f"media-playback-{'pause' if sona else 'start'}-symbolic")
        self.commuta.set_tooltip_text("Pausa" if sona else "Reprodueix")


class Progres(Gtk.Box):
    """Temps passat, barra per moure's per la pista i durada."""

    def __init__(self, motor):
        super().__init__(spacing=6, hexpand=True)
        self.motor = motor
        self._arrossega = 0  # temporitzador mentre l'usuari mou la barra
        self.passat = etiqueta("0:00", "numeric", "caption", width_chars=6)
        self.passat.set_xalign(1)
        self.escala = Gtk.Scale(hexpand=True, width_request=160, valign=Gtk.Align.CENTER)
        self.escala.set_range(0, 1)
        self.escala.connect("change-value", self._mou)
        self.total = etiqueta("0:00", "numeric", "caption", width_chars=6)
        for w in (self.passat, self.escala, self.total):
            self.append(w)
        motor.connect("posicio", self._posicio)
        if motor.pista:  # en pausa no arribaria cap avís de posició
            self._posicio(motor, motor.posicio(), motor.pista.durada_ns)

    def _mou(self, _e, _tipus, valor):
        # El salt es fa quan el cursor s'atura un moment, no a cada píxel.
        if self._arrossega:
            GLib.source_remove(self._arrossega)
        self._arrossega = GLib.timeout_add(120, self._salta)
        self.passat.set_label(temps(max(0, valor) * 1e9))
        return False

    def _salta(self):
        self._arrossega = 0
        self.motor.busca(int(self.escala.get_value() * 1e9))
        return False

    def _posicio(self, _m, pos, durada):
        if self._arrossega:
            return
        self.escala.set_range(0, max(1, durada / 1e9))
        self.escala.set_value(pos / 1e9)
        self.passat.set_label(temps(pos))
        self.total.set_label(temps(durada))
