"""Vista de llista: totes les pistes en columnes ordenables."""
from gi.repository import GObject, Gtk

from .colleccio import any_de
from .ginys import temps
from .menus import menu_contextual, opcions_pistes
from .models import Model
from .motor import ATURAT

# (clau d'ordenació, títol, valor, amplada, s'eixampla)
COLUMNES = (
    ("titol", "Títol", lambda p: p.nom, 200, True),
    ("obra", "Obra", lambda p: p.obra, 170, True),
    ("compositor", "Compositor", lambda p: p.compositor, 160, False),
    ("interpret", "Intèrprets", lambda p: p.interpret, 170, False),
    ("album", "Àlbum", lambda p: p.album.titol, 170, False),
    ("any", "Any", lambda p: any_de(p.album), 60, False),
    ("durada", "Durada", lambda p: temps(p.durada_ns), 76, False),
    ("vegades", "Cops (disc)", lambda p: str(p.album.vegades or ""), 96, False),
)


class Llista(Gtk.ScrolledWindow):
    __gsignals__ = {
        "ordre": (GObject.SignalFlags.RUN_FIRST, None, ()),
        "seleccio": (GObject.SignalFlags.RUN_FIRST, None, ()),
    }

    def __init__(self, finestra):
        super().__init__()
        self.finestra = finestra
        self.model = Model()
        self.seleccio = Gtk.MultiSelection(model=self.model)
        self.seleccio.connect("selection-changed", lambda *_: self.emit("seleccio"))
        self.model.connect("items-changed", lambda *_: self.emit("seleccio"))
        self.vista = Gtk.ColumnView(model=self.seleccio, show_row_separators=False,
                                    reorderable=True, vexpand=True)
        self.vista.add_css_class("data-table")
        self._vives = set()  # cel·les visibles, per marcar la pista que sona
        self._claus = {}
        for clau, titol, valor, amplada, creix in COLUMNES:
            c = Gtk.ColumnViewColumn(title=titol, factory=self._fabrica(clau, valor), resizable=True,
                                     fixed_width=amplada, expand=creix)
            # L'ordre es calcula en Python d'un sol cop; això només activa la capçalera.
            c.set_sorter(Gtk.CustomSorter())
            self._claus[c] = clau
            self.vista.append_column(c)
        self.vista.get_sorter().connect("changed", lambda *_: self.emit("ordre"))
        self.vista.connect("activate", lambda _v, i: finestra.motor.reprodueix(self.model.dades, i))
        menu_contextual(self.vista, lambda w: getattr(w, "pista", None), self._opcions)
        self.set_child(self.vista)

    def _fabrica(self, clau, valor):
        f = Gtk.SignalListItemFactory()

        def prepara(_f, item):
            # Se'n creen més d'un miler cada cop: els mètodes són més ràpids que els arguments.
            text = Gtk.Inscription.new(None)
            text.set_text_overflow(Gtk.InscriptionOverflow.ELLIPSIZE_END)
            text.set_hexpand(True)
            if clau in ("any", "durada", "vegades"):
                text.set_xalign(1)
            item.set_child(text)

        def lliga(_f, item):
            p, giny = item.get_item().dada, item.get_child()
            text = valor(p)
            giny.set_text(text)
            if len(text) > 20 or giny.get_has_tooltip():
                giny.set_tooltip_text(text if len(text) > 20 else None)
            giny.pista = p
            self._vives.add(giny)
            self._pinta(giny)

        def deslliga(_f, item):
            self._vives.discard(item.get_child())

        f.connect("setup", prepara)
        f.connect("bind", lliga)
        f.connect("unbind", deslliga)
        return f

    def _opcions(self, pista):
        i = self.model.dades.index(pista)
        if not self.seleccio.is_selected(i):
            self.seleccio.select_item(i, True)
        return opcions_pistes(self.finestra, self.triades(),
                              lambda: self.finestra.motor.reprodueix(self.model.dades, i))

    def _pinta(self, giny):
        m = self.finestra.motor
        sona = m.pista is not None and m.estat != ATURAT and giny.pista.clau == m.pista.clau
        if sona != giny.has_css_class("sona-text"):
            (giny.add_css_class if sona else giny.remove_css_class)("sona-text")

    def marca(self):
        for giny in self._vives:
            self._pinta(giny)

    @property
    def ordre(self):
        """(columna o None, descendent?)"""
        s = self.vista.get_sorter()
        return (self._claus.get(s.get_primary_sort_column()),
                s.get_primary_sort_order() == Gtk.SortType.DESCENDING)

    def posa_ordre(self, clau, descendent):
        columna = next((c for c, k in self._claus.items() if k == clau), None)
        self.vista.sort_by_column(columna, Gtk.SortType.DESCENDING if descendent else Gtk.SortType.ASCENDING)

    def triades(self):
        s = self.seleccio.get_selection()
        return [self.model.dades[s.get_nth(i)] for i in range(s.get_size())]

    @property
    def quantes(self):
        return self.seleccio.get_selection().get_size()
