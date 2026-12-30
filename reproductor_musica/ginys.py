"""Peces petites compartides per la interfície."""
import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk, Pango  # noqa: E402

GENERICA = "audio-x-generic-symbolic"
NOTA = "text-editor-symbolic"


def temps(ns):
    s = int(ns // 1_000_000_000)
    return f"{s // 3600}:{s // 60 % 60:02}:{s % 60:02}" if s >= 3600 else f"{s // 60}:{s % 60:02}"


def plural(n, un, molts):
    return f"1 {un}" if n == 1 else f"{n:,} {molts}".replace(",", ".")


def etiqueta(text="", *classes, linies=1, **props):
    e = Gtk.Label(label=text, xalign=0, **props)
    if linies:
        e.set_ellipsize(Pango.EllipsizeMode.END)
        if linies > 1:
            e.set_wrap(True)
            e.set_lines(linies)
    else:
        e.set_wrap(True)
        e.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
    for c in classes:
        e.add_css_class(c)
    return e


def boto(icona, consell, accio, *classes):
    b = Gtk.Button(icon_name=icona, tooltip_text=consell, valign=Gtk.Align.CENTER)
    b.connect("clicked", lambda *_: accio())
    for c in classes:
        b.add_css_class(c)
    return b


class Estrelles(Gtk.Box):
    """Cinc estrelles per triar. Clicar la valoració actual la treu."""

    def __init__(self, actual, tria):
        """actual: de 0 a 5; tria(n) es crida amb la valoració nova."""
        super().__init__(halign=Gtk.Align.START)
        for n in range(1, 6):
            b = boto("starred-symbolic" if n <= actual else "non-starred-symbolic",
                     "Treu la valoració" if n == actual else plural(n, "estrella", "estrelles"),
                     lambda n=n: tria(0 if n == actual else n), "flat", "circular", "estrella")
            if n <= actual:
                b.add_css_class("plena")
            self.append(b)


def desmunta(pagina):
    """Allibera una pàgina o un diàleg que ja no es veu.

    Els seus botons criden funcions que la retenen a ella, i Python no pot trencar aquest
    cercle passant per GTK: sense això, cada pàgina oberta quedaria en memòria per sempre.
    """
    pagina.set_child(None)
    pagina.__dict__.clear()


class Imatge(Gtk.Image):
    """Caràtula quadrada que es carrega en segon pla."""

    def __init__(self, caratules, mida, classe="caratula"):
        super().__init__(pixel_size=mida, icon_name=GENERICA, overflow=Gtk.Overflow.HIDDEN,
                         halign=Gtk.Align.CENTER, valign=Gtk.Align.START)
        self.add_css_class(classe)
        self._caratules, self._album, self._tasca = caratules, None, None

    def posa(self, album):
        if self._tasca:
            self._tasca.cancel()
            self._tasca = None
        self._album = album
        self.set_from_icon_name(GENERICA)
        if album:
            self._tasca = self._caratules.demana(album, lambda t: self._rep(album, t))

    def _rep(self, album, textura):
        # La cel·la es pot haver reciclat per a un altre àlbum mentre es carregava.
        if album is self._album and textura:
            self.set_from_paintable(textura)
