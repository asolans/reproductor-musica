"""MPRIS: tecles multimèdia i controls del GNOME (barra superior, pantalla de bloqueig)."""
import logging
from pathlib import Path

from gi.repository import Gio, GLib

from .caratules import miniatura
from .motor import ATURAT, PAUSA, SONANT

NOM = "org.mpris.MediaPlayer2.reproductor_musica"
CAMI = "/org/mpris/MediaPlayer2"
ARREL, PLAYER = "org.mpris.MediaPlayer2", "org.mpris.MediaPlayer2.Player"
XML = f"""<node><interface name="{ARREL}">
<method name="Raise"/><method name="Quit"/>
<property name="CanQuit" type="b" access="read"/><property name="CanRaise" type="b" access="read"/>
<property name="HasTrackList" type="b" access="read"/><property name="Identity" type="s" access="read"/>
<property name="DesktopEntry" type="s" access="read"/>
<property name="SupportedUriSchemes" type="as" access="read"/>
<property name="SupportedMimeTypes" type="as" access="read"/>
</interface><interface name="{PLAYER}">
<method name="Next"/><method name="Previous"/><method name="Pause"/><method name="PlayPause"/>
<method name="Stop"/><method name="Play"/>
<method name="Seek"><arg direction="in" name="Offset" type="x"/></method>
<method name="SetPosition"><arg direction="in" name="TrackId" type="o"/>
<arg direction="in" name="Position" type="x"/></method>
<method name="OpenUri"><arg direction="in" name="Uri" type="s"/></method>
<signal name="Seeked"><arg name="Position" type="x"/></signal>
<property name="PlaybackStatus" type="s" access="read"/><property name="Rate" type="d" access="read"/>
<property name="MinimumRate" type="d" access="read"/><property name="MaximumRate" type="d" access="read"/>
<property name="Metadata" type="a{{sv}}" access="read"/>
<property name="Volume" type="d" access="readwrite"/><property name="Position" type="x" access="read"/>
<property name="CanGoNext" type="b" access="read"/><property name="CanGoPrevious" type="b" access="read"/>
<property name="CanPlay" type="b" access="read"/><property name="CanPause" type="b" access="read"/>
<property name="CanSeek" type="b" access="read"/><property name="CanControl" type="b" access="read"/>
</interface></node>"""

log = logging.getLogger(__name__)


class Mpris:
    def __init__(self, finestra, nom=NOM):
        self.finestra, self.motor = finestra, finestra.motor
        self.con, self._registres, self._art = None, [], (None, "")
        self._propietari = Gio.bus_own_name(Gio.BusType.SESSION, nom, Gio.BusNameOwnerFlags.NONE,
                                            self._connectat, None, None)
        self.motor.connect("pista", lambda *_: self._avisa("Metadata", "CanGoNext", "CanGoPrevious"))
        self.motor.connect("estat", lambda *_: self._avisa("PlaybackStatus", "CanGoNext", "CanGoPrevious"))
        self.motor.connect("salt", lambda *_: self._emet(
            PLAYER, "Seeked", GLib.Variant("(x)", (self.motor.posicio() // 1000,))))
        finestra.barra.volum.connect("value-changed", lambda *_: self._avisa("Volume"))

    def _connectat(self, con, _nom):
        self.con = con
        for interficie in Gio.DBusNodeInfo.new_for_xml(XML).interfaces:
            self._registres.append(con.register_object(
                CAMI, interficie, self._metode, self._llegeix, self._escriu))

    def tanca(self):
        Gio.bus_unown_name(self._propietari)
        for r in self._registres:
            self.con.unregister_object(r)
        self._registres, self.con = [], None

    def refresca(self):
        self._avisa("Metadata")

    # --- D-Bus ---
    def _metode(self, _con, _emissor, _cami, _interficie, metode, parametres, crida):
        m, p = self.motor, parametres.unpack()
        if metode == "Raise":
            self.finestra.amplia()
        elif metode == "Quit":
            GLib.idle_add(self.finestra.surt)
        elif metode == "Next":
            m.seguent()
        elif metode == "Previous":
            if m.pista:
                m.anterior()
        elif metode == "PlayPause" or (metode == "Play" and m.estat != SONANT) or (
                metode == "Pause" and m.estat == SONANT):
            m.commuta()
        elif metode == "Stop":
            m.atura()
        elif metode == "Seek" and m.pista:
            desti = m.posicio() + p[0] * 1000
            m.seguent() if desti > m.pista.durada_ns else m.busca(desti)
        elif metode == "SetPosition" and m.pista and p[0] == self._id():
            if 0 <= p[1] * 1000 <= m.pista.durada_ns:
                m.busca(p[1] * 1000)
        crida.return_value(None)

    def _llegeix(self, _con, _emissor, _cami, _interficie, propietat):
        return self._valor(propietat)

    def _escriu(self, _con, _emissor, _cami, _interficie, propietat, valor):
        if propietat == "Volume":
            self.finestra.barra.volum.set_value(max(0.0, min(1.0, valor.unpack())))
        return True

    def _valor(self, nom):
        m, V = self.motor, GLib.Variant
        if nom in ("CanQuit", "CanRaise", "CanControl"):
            return V("b", True)
        if nom in ("CanPlay", "CanPause", "CanSeek"):
            return V("b", bool(m.cua))
        if nom == "Metadata":
            return self._metadades()
        return {
            "HasTrackList": lambda: V("b", False),
            "Identity": lambda: V("s", "Reproductor de música"),
            "DesktopEntry": lambda: V("s", "cat.reproductor.Musica"),  # nom del fitxer .desktop
            "SupportedUriSchemes": lambda: V("as", []),
            "SupportedMimeTypes": lambda: V("as", []),
            "PlaybackStatus": lambda: V("s", {SONANT: "Playing", PAUSA: "Paused", ATURAT: "Stopped"}[m.estat]),
            "Rate": lambda: V("d", 1.0),
            "MinimumRate": lambda: V("d", 1.0),
            "MaximumRate": lambda: V("d", 1.0),
            "Volume": lambda: V("d", self.finestra.barra.volum.get_value()),
            "Position": lambda: V("x", m.posicio() // 1000),
            "CanGoNext": lambda: V("b", m.index + 1 < len(m.cua)),
            "CanGoPrevious": lambda: V("b", bool(m.cua)),
        }[nom]()

    def _id(self):
        return f"/cat/reproductor/pista/{self.motor.index}"

    def _metadades(self):
        p, V = self.motor.pista, GLib.Variant
        if not p:
            return V("a{sv}", {"mpris:trackid": V("o", "/org/mpris/MediaPlayer2/TrackList/NoTrack")})
        dades = {
            "mpris:trackid": V("o", self._id()),
            "mpris:length": V("x", p.durada_ns // 1000),
            "xesam:title": V("s", f"{p.obra}: {p.nom}" if p.obra else p.nom),
            "xesam:artist": V("as", [x for x in (p.compositor, p.interpret) if x]),
            "xesam:composer": V("as", [p.compositor] if p.compositor else []),
            "xesam:album": V("s", p.album.titol),
            "xesam:trackNumber": V("i", p.numero),
        }
        clau = (p.album.caratula, p.album.incrustada)
        if clau != self._art[0]:
            uri = ""
            if clau[0]:
                try:
                    uri = Path(miniatura(self.finestra.carpeta, *clau)).as_uri()
                except Exception as e:  # imatge malmesa o desapareguda
                    log.warning("Sense caràtula per a l'MPRIS: %s", e)
            self._art = (clau, uri)
        if self._art[1]:
            dades["mpris:artUrl"] = V("s", self._art[1])
        return V("a{sv}", dades)

    def _avisa(self, *noms):
        canvis = {n: self._valor(n) for n in noms} if self.con else {}
        self._emet("org.freedesktop.DBus.Properties", "PropertiesChanged",
                   GLib.Variant("(sa{sv}as)", (PLAYER, canvis, [])))

    def _emet(self, interficie, senyal, valor):
        if self.con:
            self.con.emit_signal(None, CAMI, interficie, senyal, valor)
