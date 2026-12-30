"""Barra de filtres per categories."""
from gi.repository import Adw, GObject, Gtk

from .categories import AMB_NOTES, AMBITS, CATEGORIES, nom_valor, ordena
from .ginys import etiqueta
from .text import normalitza

AMB_CERCA = 12  # a partir de quants valors el desplegable té un camp de cerca


class Filtres(Gtk.Box):
    __gsignals__ = {"canvi": (GObject.SignalFlags.RUN_FIRST, None, ()),
                    "desa": (GObject.SignalFlags.RUN_FIRST, None, ())}

    def __init__(self, recompte, ambit=""):
        """recompte(camp) -> {valor: quants àlbums}; ambit: «classica», «popular» o res per a tot."""
        # Si no hi caben, els botons passen a una altra línia i la finestra es pot estrènyer.
        super().__init__(spacing=12, margin_start=12, margin_end=12, margin_bottom=6)
        botons = Adw.WrapBox(child_spacing=6, line_spacing=6, align=.5, hexpand=True)
        self._recompte = recompte
        self.triats = {camp: set() for camp, _ in CATEGORIES}
        self.triats["nota"] = set()
        self.triats["ambit"] = {ambit} & {clau for clau, _ in AMBITS}
        # A part dels altres botons: així no es mou de lloc quan els filtres s'allarguen.
        self.ambit = Adw.ToggleGroup(valign=Gtk.Align.START, can_shrink=False)
        for tecla, (clau, nom) in enumerate((("tot", "Tot"), *AMBITS), 1):
            self.ambit.add(Adw.Toggle(name=clau, label=nom, tooltip=f"Ctrl+{tecla}"))
        self.append(self.ambit)
        self.append(botons)
        self._botons = {}
        for camp, nom in CATEGORIES:
            b = Gtk.MenuButton(label=nom)
            b.add_css_class("flat")
            b.set_create_popup_func(self._obre, camp)
            self._botons[camp] = b, nom
            botons.append(b)
        self.notes = Gtk.ToggleButton(label="Amb notes", tooltip_text="Només el que té notes teves")
        self.notes.add_css_class("flat")
        self.notes.connect("toggled", self._commuta_notes)
        botons.append(self.notes)
        self.neteja = Gtk.Button(label="Treu tots els filtres", sensitive=False)
        self.neteja.add_css_class("flat")
        self.neteja.connect("clicked", lambda *_: self.buida())
        botons.append(self.neteja)
        self.desa = Gtk.Button(label="Desa com a llista", visible=False,
                               tooltip_text="Crea una llista que s'actualitza sola amb aquesta cerca i filtres")
        self.desa.add_css_class("flat")
        self.desa.connect("clicked", lambda *_: self.emit("desa"))
        botons.append(self.desa)
        self._pinta()
        self.ambit.connect("notify::active-name", lambda g, _p: self.posa_ambit(g.get_active_name()))

    def _obre(self, boto, camp):
        caixa = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        compte = self._recompte(camp)
        noms = ordena(camp, set(compte) | self.triats[camp])
        caselles = []
        treu = Gtk.Button(label="Treu aquest filtre", sensitive=bool(self.triats[camp]))
        treu.add_css_class("flat")
        treu.connect("clicked", self._treu, boto, camp)
        for v in noms:
            linia = Gtk.Box(spacing=12)
            linia.append(etiqueta(nom_valor(camp, v), *(() if v else ("dim-label",)),
                                  hexpand=True, max_width_chars=34))
            linia.append(Gtk.Label(label=str(compte.get(v, 0)), css_classes=["dim-label", "numeric"]))
            c = Gtk.CheckButton(child=linia, active=v in self.triats[camp])
            linia.set_hexpand(True)
            c.connect("toggled", self._tria, camp, v)
            c.connect("toggled", lambda *_: treu.set_sensitive(bool(self.triats[camp])))
            caixa.append(c)
            caselles.append((c, normalitza(nom_valor(camp, v))))
        if not noms:
            caixa.append(etiqueta("Encara no n'hi ha cap", "dim-label"))
        cos = Gtk.ScrolledWindow(
            child=caixa, hscrollbar_policy=Gtk.PolicyType.NEVER, propagate_natural_height=True,
            propagate_natural_width=True, max_content_height=420, min_content_width=220)
        dins, cos = cos, Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        if len(noms) > AMB_CERCA:
            cerca = Gtk.SearchEntry(placeholder_text="Filtra")

            def filtra(_e):
                paraules = normalitza(cerca.get_text()).split()
                for c, nom in caselles:
                    c.set_visible(all(p in nom for p in paraules))
            cerca.connect("search-changed", filtra)
            dins.set_size_request(320, 420)  # fixa: si no, el desplegable s'encongiria en escriure
            cos.append(cerca)
        cos.append(dins)
        if noms:
            cos.append(treu)
        boto.set_popover(Gtk.Popover(child=cos))

    def _tria(self, casella, camp, valor):
        (self.triats[camp].add if casella.get_active() else self.triats[camp].discard)(valor)
        self._canviat()

    def _treu(self, _b, boto, camp):
        """Buida una sola categoria. Tanca el desplegable: en tornar-lo a obrir, els recomptes són nous."""
        boto.popdown()
        self.triats[camp].clear()
        self._canviat()

    def _commuta_notes(self, boto):
        if boto.get_active() != bool(self.triats["nota"]):
            self._tria(boto, "nota", AMB_NOTES)

    def posa_ambit(self, clau):
        """«classica», «popular» o «tot». La resta de filtres es mantenen."""
        nou = {clau} - {"tot", None}
        if nou != self.triats["ambit"]:
            self.triats["ambit"] = nou
            self._canviat()

    def buida(self):
        """Treu els filtres, però no surt de la clàssica o la popular."""
        self.posa_tots({"ambit": self.triats["ambit"]})

    def posa_tots(self, filtres):
        self.triats = {camp: set(filtres.get(camp, ())) for camp in self.triats}
        self._canviat()

    def poda(self, existents):
        """Oblida els valors que ja no té cap àlbum. existents(camp) -> valors."""
        for camp, v in self.triats.items():
            if v and camp != "ambit":
                v &= set(existents(camp)) | {""}
        self._pinta()

    @staticmethod
    def _text_boto(nom, camp, valor):
        text = nom_valor(camp, valor)
        text = text if valor else text.lower()
        return f"{nom}: {text if len(text) <= 40 else text[:39] + '…'}"

    def _canviat(self):
        self._pinta()
        self.emit("canvi")

    def _pinta(self):
        for camp, (b, nom) in self._botons.items():
            v = self.triats[camp]
            b.set_label(nom if not v else self._text_boto(nom, camp, *v)
                        if len(v) == 1 else f"{nom}: {len(v)}")
            (b.add_css_class if v else b.remove_css_class)("filtre-actiu")
        self.notes.set_active(bool(self.triats["nota"]))
        self.ambit.set_active_name(next(iter(self.triats["ambit"]), "tot"))
        self.neteja.set_sensitive(any(v for camp, v in self.triats.items() if camp != "ambit"))
