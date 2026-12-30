"""Motor de reproducció (GStreamer) amb una cua de pistes.

Les pistes seguides d'un mateix fitxer sonen sense cap salt: el fitxer continua i
només canvia la pista que es mostra. Entre fitxers s'usa «about-to-finish».
"""
from collections import deque
from pathlib import Path

import gi

gi.require_version("Gst", "1.0")
from gi.repository import GLib, GObject, Gst  # noqa: E402

ATURAT, PAUSA, SONANT = "aturat", "pausa", "sonant"
_MARGE_INICI = 3 * Gst.SECOND  # silenci inicial que es pot deixar sonar entre discos


class Motor(GObject.Object):
    __gsignals__ = {
        "pista": (GObject.SignalFlags.RUN_FIRST, None, ()),
        "estat": (GObject.SignalFlags.RUN_FIRST, None, ()),
        "posicio": (GObject.SignalFlags.RUN_FIRST, None, (GObject.TYPE_INT64, GObject.TYPE_INT64)),
        "salt": (GObject.SignalFlags.RUN_FIRST, None, ()),
        "error": (GObject.SignalFlags.RUN_FIRST, None, (str,)),
    }

    def __init__(self, sortida=None):
        super().__init__()
        Gst.init(None)
        self.cua, self.index, self.estat = [], -1, ATURAT
        self._fitxer = None
        self._carregant = self._saltant = False
        self._salt = 0
        self._encadenats = deque()  # índexs de cua dels fitxers ja encadenats
        self._rellotge = 0
        # No feu servir playbin3: amb GStreamer 1.26 es penja (un 10 % de les vegades) si s'atura
        # just quan prepara el fitxer següent. Ho cobreix una prova a test_motor.py.
        self._pb = Gst.ElementFactory.make("playbin")
        # Només àudio: si no, la imatge incrustada d'un FLAC obriria una finestra de vídeo.
        Gst.util_set_object_arg(self._pb, "flags", "audio+soft-volume")
        if sortida:
            self._pb.set_property("audio-sink", sortida)
        self._pb.connect("about-to-finish", self._quasi_final)
        bus = self._pb.get_bus()
        bus.add_signal_watch()
        bus.connect("message", self._missatge)

    # --- Ordres ---
    @property
    def pista(self):
        return self.cua[self.index] if 0 <= self.index < len(self.cua) else None

    def reprodueix(self, pistes, index=0):
        self.cua = list(pistes)
        self._ves(index)

    def prepara(self, pistes, index, dins_pista_ns):
        """Deixa la cua en pausa en aquest punt, a punt per continuar."""
        self.cua = list(pistes)
        self._ves(index, max(0, min(dins_pista_ns, self.cua[index].durada_ns)), PAUSA)

    def renova(self, noves):
        """Canvia les pistes de la cua per les rellegides (clau -> pista) sense aturar el so."""
        def nova(p):
            n = noves.get(p.clau, p)
            return n if (n.fitxer, n.inici_ns, n.final_ns) == (p.fitxer, p.inici_ns, p.final_ns) else p
        self.cua = [nova(p) for p in self.cua]

    def treu(self, fitxers):
        """Treu de la cua les pistes d'aquests fitxers. Si en sona una, s'atura i la cua es buida."""
        if self.pista and self.pista.fitxer in fitxers:
            self.atura()
            self.cua, self.index = [], -1
            return
        if not any(p.fitxer in fitxers for p in self.cua):
            return
        dins, estat, encadenat = self.posicio(), self.estat, bool(self._encadenats)
        abans = sum(p.fitxer in fitxers for p in self.cua[:self.index])
        self.cua = [p for p in self.cua if p.fitxer not in fitxers]
        self.index -= abans
        if encadenat and estat != ATURAT:
            self._ves(self.index, dins, estat)  # el fitxer següent ja estava preparat: es refà

    def fitxers_moguts(self):
        """Cal cridar-la quan s'ha canviat el camí de pistes de la cua. El que sona no es talla."""
        if self._encadenats and self.estat != ATURAT:
            self._ves(self.index, self.posicio(), self.estat)  # el següent s'havia preparat amb el camí vell
        elif self._fitxer and self.pista:
            self._fitxer = self.pista.fitxer

    def commuta(self):
        if self.estat == SONANT:
            self._posa_estat(PAUSA)
            if not self._carregant:
                self._pb.set_state(Gst.State.PAUSED)
        elif self.estat == PAUSA:
            self._posa_estat(SONANT)
            if not self._carregant:
                self._pb.set_state(Gst.State.PLAYING)
        elif self.cua:
            self._ves(max(0, self.index))

    def seguent(self):
        if self.index + 1 < len(self.cua):
            self._ves(self.index + 1)

    def anterior(self):
        if self.posicio() > 3 * Gst.SECOND or self.index <= 0:
            self.busca(0)
        else:
            self._ves(self.index - 1)

    def busca(self, dins_pista_ns):
        if self.pista and self.estat != ATURAT:
            self._ves(self.index, max(0, min(dins_pista_ns, self.pista.durada_ns)), self.estat)

    def atura(self):
        self._descarrega()
        self._posa_estat(ATURAT)

    def volum(self, valor):
        """valor de 0 a 1, amb corba cúbica (més natural a l'oïda)."""
        self._pb.set_property("volume", max(0.0, min(1.0, valor)) ** 3)

    def posicio(self):
        """Posició dins de la pista actual, en nanosegons."""
        p = self.pista
        if not p or self.estat == ATURAT:
            return 0
        if self._carregant or self._saltant:
            return max(0, self._salt - p.inici_ns)
        ok, pos = self._pb.query_position(Gst.Format.TIME)
        return max(0, min(pos - p.inici_ns, p.durada_ns)) if ok else 0

    # --- Interns ---
    def _posa_estat(self, estat):
        if estat == SONANT and not self._rellotge:
            self._rellotge = GLib.timeout_add(200, self._tic)
        elif estat != SONANT and self._rellotge:
            GLib.source_remove(self._rellotge)
            self._rellotge = 0
        if estat != self.estat:
            self.estat = estat
            self.emit("estat")

    def _descarrega(self):
        self._pb.set_state(Gst.State.NULL)  # també buida els missatges pendents
        self._encadenats.clear()
        self._fitxer = None
        self._carregant = self._saltant = False

    def _ves(self, index, dins=0, estat=SONANT):
        canvia = index != self.index or self.estat == ATURAT
        self.index = index
        p = self.cua[index]
        self._salt = p.inici_ns + dins
        if p.fitxer != self._fitxer or self._encadenats:
            self._descarrega()
            self._fitxer = p.fitxer
            self._carregant = True
            self._pb.set_property("uri", Path(p.fitxer).as_uri())
            self._posa_estat(estat)
            self._pb.set_state(Gst.State.PAUSED)
        else:
            self._posa_estat(estat)
            if not self._carregant:
                self._fes_salt()
        # S'avisa sempre: la cua pot ser nova encara que l'índex coincideixi.
        if canvia or dins == 0:
            self.emit("pista")
        self.emit("posicio", dins, p.durada_ns)
        self.emit("salt")

    def _fes_salt(self):
        self._saltant = self._pb.seek_simple(
            Gst.Format.TIME, Gst.SeekFlags.FLUSH | Gst.SeekFlags.ACCURATE, self._salt)
        self._pb.set_state(Gst.State.PLAYING if self.estat == SONANT else Gst.State.PAUSED)

    def _seguida(self, i):
        """La pista i+1 continua la pista i dins del mateix fitxer?"""
        if i + 1 >= len(self.cua):
            return False
        a, b = self.cua[i], self.cua[i + 1]
        return a.fitxer == b.fitxer and a.final_ns is not None and a.final_ns == b.inici_ns

    def _quasi_final(self, pb):
        # S'executa en un fil de GStreamer: només llegeix la cua i hi afegeix el següent.
        cua = self.cua
        i = self._encadenats[-1] if self._encadenats else self.index
        while self._seguida(i):
            i += 1
        if i + 1 < len(cua) and cua[i].final_ns is None and cua[i + 1].inici_ns <= _MARGE_INICI:
            self._encadenats.append(i + 1)
            pb.set_property("uri", Path(cua[i + 1].fitxer).as_uri())

    def _tic(self):
        p = self.pista
        if not p or self._carregant or self._saltant:
            return True
        ok, pos = self._pb.query_position(Gst.Format.TIME)
        if not ok:
            return True
        abans = self.index
        while p.final_ns is not None and pos >= p.final_ns:
            if self._seguida(self.index):
                self.index += 1
                p = self.pista
            elif self.index + 1 < len(self.cua):
                self._ves(self.index + 1)
                return True
            else:
                self.atura()
                return False
        if self.index != abans:
            self.emit("pista")
        self.emit("posicio", max(0, min(pos - p.inici_ns, p.durada_ns)), p.durada_ns)
        return True

    def _missatge(self, _bus, m):
        if m.type == Gst.MessageType.ASYNC_DONE:
            if self._carregant:
                self._carregant = False
                if self._salt:
                    self._fes_salt()
                elif self.estat == SONANT:
                    self._pb.set_state(Gst.State.PLAYING)
            else:
                self._saltant = False
        elif m.type == Gst.MessageType.STREAM_START:
            if self._encadenats and not self._carregant:
                self.index = self._encadenats.popleft()
                self._fitxer = self.pista.fitxer
                self.emit("pista")
        elif m.type == Gst.MessageType.EOS:
            i = self.index
            while self._seguida(i):
                i += 1
            if i + 1 < len(self.cua):
                self._ves(i + 1)
            else:
                self.atura()
        elif m.type == Gst.MessageType.ERROR:
            error, detall = m.parse_error()
            print("GStreamer:", error.message, detall)
            nom = Path(self.pista.fitxer).name if self.pista else ""
            self.atura()
            self.emit("error", f"No es pot reproduir {nom}: {error.message}")
