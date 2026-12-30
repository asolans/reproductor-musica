"""Finestra petita que substitueix la principal quan es tanca mentre hi ha una pista carregada."""
from gi.repository import Adw, Gio, GLib, Gtk

from .controls import Botons, Progres
from .ginys import Imatge, etiqueta


class Miniatura(Adw.ApplicationWindow):
    """La finestra principal continua existint, amagada: aquí només hi ha els controls."""

    def __init__(self, finestra):
        super().__init__(application=finestra.get_application(), title="Reproductor de música",
                         default_width=420, resizable=False,
                         height_request=1)  # si no, libadwaita n'imposa 200 i queda un buit
        self.finestra, motor = finestra, finestra.motor
        # Amb els mateixos noms que a la finestra principal, hi valen les mateixes dreceres.
        for nom, funcio in (("commuta", motor.commuta), ("seguent", motor.seguent),
                            ("anterior", motor.anterior), ("amplia", finestra.amplia),
                            ("surt", finestra.surt)):
            a = Gio.SimpleAction(name=nom)
            a.connect("activate", lambda _a, _p, f=funcio: f())
            self.add_action(a)

        self.imatge = Imatge(finestra.caratules, 112)
        self.titol = etiqueta("", "heading", linies=2, max_width_chars=1, hexpand=True)
        self.compositor = etiqueta("", "dim-label", "caption", max_width_chars=1, hexpand=True)
        botons = Botons(motor)
        amplia = Gtk.Button(label="Amplia", action_name="win.amplia", valign=Gtk.Align.CENTER,
                            tooltip_text="Torna a la biblioteca", hexpand=True, halign=Gtk.Align.END)
        surt = Gtk.Button(label="Surt", action_name="win.surt", valign=Gtk.Align.CENTER,
                          tooltip_text="Atura la música i tanca el programa (Ctrl+Q)")
        accions = Gtk.Box(spacing=6, vexpand=True, valign=Gtk.Align.END)
        for w in (botons, amplia, surt):
            accions.append(w)
        textos = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        for w in (self.titol, self.compositor, accions):
            textos.append(w)
        dalt = Gtk.Box(spacing=14)
        dalt.append(self.imatge)
        dalt.append(textos)
        cos = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin_top=14, margin_bottom=8,
                      margin_start=14, margin_end=14)
        cos.append(dalt)
        cos.append(Progres(motor))

        self.avis = Adw.Banner(button_label="Entesos")
        self.avis.connect("button-clicked", lambda b: b.set_revealed(False))
        tot = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        tot.append(self.avis)
        tot.append(Gtk.WindowHandle(child=cos))  # sense capçalera, s'arrossega per qualsevol lloc buit
        self.set_content(tot)
        self.set_focus(botons.commuta)
        self.connect("close-request", self._tanca)

    def mostra(self, pista):
        self.imatge.posa(pista.album)
        self.titol.set_label(f"{pista.obra}: {pista.nom}" if pista.obra else pista.nom)
        self.titol.set_tooltip_text(pista.titol)
        self.compositor.set_label(pista.compositor or pista.album.titol)

    def avisa(self, text):
        self.avis.set_title(GLib.markup_escape_text(text))
        self.avis.set_revealed(True)

    def _tanca(self, *_):
        self.finestra.surt()  # en tancar-se, la principal destrueix també aquesta
        return True
