"""Diàlegs per corregir les dades d'un àlbum o d'una o més pistes."""
import os

from gi.repository import Adw, Gio, GLib, Gtk

from .biblioteca import CAMPS_PROPIS, Album
from .categories import EPOQUES, PAISOS, POPULAR, ajunta, ordena, separa
from .colleccio import Grup, canvi_nota, canvis_album, canvis_colleccio, canvis_etiquetes, canvis_pistes, restaura
from .ginys import Imatge, etiqueta, plural
from .text import normalitza

_CAMPS_ALBUM = (("titol", "Títol"), ("compositor", "Compositor"), ("interpret", "Intèrprets"),
                ("director", "Direcció"), ("data", "Any"))
_CLASSIFICACIO = (("epoca", "Època"), ("pais", "País"), ("genere", "Gènere"))
_AMB_LLISTA = {"compositor": (), "epoca": (*EPOQUES, POPULAR), "pais": PAISOS, "genere": (), "etiquetes": (), "colleccio": ()}


def boto_valors(fila, camp, colleccio, afegeix=False):
    """Botó amb els valors ja usats, perquè s'escriguin sempre igual."""
    boto = Gtk.MenuButton(icon_name="pan-down-symbolic", valign=Gtk.Align.CENTER,
                          tooltip_text="Tria un valor")
    boto.add_css_class("flat")

    def obre(_b):
        llista = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        for v in ordena(camp, colleccio.valors(camp) | set(_AMB_LLISTA[camp])):
            r = Gtk.ListBoxRow(child=etiqueta(v, margin_top=6, margin_bottom=6, margin_start=6,
                                              margin_end=6, max_width_chars=40))
            r.valor = v
            llista.append(r)
        cerca = Gtk.SearchEntry(placeholder_text="Filtra")
        llista.set_filter_func(lambda r: normalitza(cerca.get_text()) in normalitza(r.valor))
        cerca.connect("search-changed", lambda *_: llista.invalidate_filter())
        caixa = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        caixa.append(cerca)
        caixa.append(Gtk.ScrolledWindow(child=llista, hscrollbar_policy=Gtk.PolicyType.NEVER,
                                        propagate_natural_height=True, max_content_height=280,
                                        min_content_width=240))
        popover = Gtk.Popover(child=caixa)

        def tria(_l, r):
            fila.set_text(ajunta(separa(fila.get_text()) + [r.valor]) if afegeix else r.valor)
            popover.popdown()
        llista.connect("row-activated", tria)
        boto.set_popover(popover)
    boto.set_create_popup_func(obre)
    return boto


class Editor(Adw.Dialog):
    """Només desa els camps que s'han modificat."""

    def __init__(self, finestra, titol, elements, ambit, camps, nota=""):
        super().__init__(title=titol, content_width=520)
        self.finestra, self.elements, self.ambit = finestra, elements, ambit
        self.files, self.extra = {}, {}
        desa = Gtk.Button(label="Desa")
        desa.add_css_class("suggested-action")
        desa.connect("clicked", lambda *_: self.desa())
        cancela = Gtk.Button(label="Cancel·la")
        cancela.connect("clicked", lambda *_: self.close())
        capcalera = Adw.HeaderBar(show_start_title_buttons=False, show_end_title_buttons=False)
        capcalera.pack_start(cancela)
        capcalera.pack_end(desa)
        self.pagina = Adw.PreferencesPage()
        self.grup = Adw.PreferencesGroup(description=nota)
        self._afegeix_camps(self.grup, camps)
        self.pagina.add(self.grup)
        self._mes_grups()
        if any(c not in CAMPS_PROPIS for e in elements for c in e.corregits):
            torna = Gtk.Button(label="Torna a les dades llegides dels fitxers", halign=Gtk.Align.CENTER)
            torna.add_css_class("flat")
            torna.connect("clicked", lambda *_: self._restaura())
            g = Adw.PreferencesGroup()
            g.add(torna)
            self.pagina.add(g)
        vista = Adw.ToolbarView(content=self.pagina)
        vista.add_top_bar(capcalera)
        self.set_child(vista)

    def _mes_grups(self):
        """Per als editors que necessiten més seccions."""

    def _afegeix_camps(self, grup, camps):
        ambit, elements = self.ambit, self.elements
        for camp, nom in camps:
            valors = {getattr(e, "nom" if camp == "titol" and ambit == "pista" else camp) or ""
                      for e in elements}
            comu = len(valors) == 1
            fila = Adw.EntryRow(title=nom if comu else f"{nom} (valors diferents)",
                                text=valors.pop() if comu else "")
            fila.inicial = fila.get_text()
            fila.connect("entry-activated", lambda *_: self.desa())
            if any(camp in e.corregits for e in elements):
                fila.add_suffix(Gtk.Image(icon_name="document-edit-symbolic", tooltip_text="Corregit per tu"))
            if camp in _AMB_LLISTA:
                fila.add_suffix(boto_valors(fila, camp, self.finestra.colleccio, camp == "etiquetes"))
            self.files[camp] = fila
            grup.add(fila)

    def valors(self):
        nous = {c: f.get_text().strip() for c, f in self.files.items() if f.get_text() != f.inicial}
        return {**nous, **self.extra}

    def canvis(self, valors):
        return canvis_pistes(self.elements, valors)

    def desa(self):
        if valors := self.valors():
            self.finestra.aplica(self.canvis(valors), "Canvis desats")
        self.close()

    def _restaura(self):
        self.finestra.aplica(restaura(self.ambit, self.elements), "Correccions retirades")
        self.close()


class EditorNota(Adw.Dialog):
    """Nota d'un àlbum o d'una pista. Es desa en tancar, sigui com sigui."""

    def __init__(self, finestra, ambit, element):
        super().__init__(title="Nota de l'àlbum" if ambit == "album" else "Nota de la pista",
                         content_width=560, content_height=420)
        self.finestra, self.ambit, self.element = finestra, ambit, element
        self._desada = False
        fet = Gtk.Button(label="Fet")
        fet.add_css_class("suggested-action")
        fet.connect("clicked", lambda *_: self.close())
        capcalera = Adw.HeaderBar(show_start_title_buttons=False, show_end_title_buttons=False)
        capcalera.pack_end(fet)
        self.text = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR, top_margin=12, bottom_margin=12,
                                 left_margin=14, right_margin=14, vexpand=True)
        self.text.add_css_class("nota-editor")
        self.text.get_buffer().set_enable_undo(True)
        self.posa(element.nota)
        nom = element.titol if ambit == "album" else (
            f"{element.obra}: {element.nom}" if element.obra else element.nom)
        cos = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, margin_start=18,
                      margin_end=18, margin_bottom=18)
        cos.append(etiqueta(nom, "heading", linies=2))
        cos.append(Gtk.ScrolledWindow(child=self.text, has_frame=True, overflow=Gtk.Overflow.HIDDEN,
                                      css_classes=["card"]))
        vista = Adw.ToolbarView(content=cos)
        vista.add_top_bar(capcalera)
        self.set_child(vista)
        self.set_focus(self.text)
        self.connect("closed", lambda *_: self.desa())

    def posa(self, text):
        b = self.text.get_buffer()
        b.begin_irreversible_action()
        b.set_text(text)
        b.end_irreversible_action()

    def desa(self):
        if self._desada:
            return
        self._desada = True
        b = self.text.get_buffer()
        text = b.get_text(b.get_start_iter(), b.get_end_iter(), False)
        self.finestra.aplica(canvi_nota(self.ambit, self.element, text),
                             "Nota desada" if text.strip() else "Nota esborrada")


class EditorPistes(Editor):
    def __init__(self, finestra, pistes):
        camps = [("titol", "Títol")] if len(pistes) == 1 else []
        camps += [("obra", "Obra"), ("compositor", "Compositor"), ("interpret", "Intèrprets")]
        super().__init__(
            finestra, "Edita la pista" if len(pistes) == 1 else f"Edita {plural(len(pistes), 'pista', 'pistes')}",
            pistes, "pista", camps,
            "Les pistes seguides amb la mateixa obra es mostren agrupades. "
            "Els fitxers de música no es modifiquen.")


class EditorAlbums(Editor):
    """Edita un àlbum, o el que tenen en comú uns quants."""

    def __init__(self, finestra, albums):
        self.un = albums[0] if len(albums) == 1 else None
        super().__init__(finestra, "Edita l'àlbum" if self.un else f"Edita {plural(len(albums), 'àlbum', 'àlbums')}",
                         albums, "album", _CAMPS_ALBUM if self.un else _CAMPS_ALBUM[1:],
                         "Els fitxers de música no es modifiquen.")

    def _mes_grups(self):
        g = Adw.PreferencesGroup(title="Classificació")
        self._afegeix_camps(g, _CLASSIFICACIO)
        self.pagina.add(g)
        if self.un:
            self._afegeix_camps(g, [("etiquetes", "Etiquetes, separades per comes")])
            self._grup_caratula(self.un, "Canvia la caràtula…", self.un.carpeta)
        else:
            self.afegir = Adw.EntryRow(title="Afegeix etiquetes, separades per comes")
            self.treure = Adw.EntryRow(title="Treu etiquetes")
            for fila in (self.afegir, self.treure):
                fila.add_suffix(boto_valors(fila, "etiquetes", self.finestra.colleccio, True))
                g.add(fila)

    def valors(self):
        nous = super().valors()
        if not self.un and (self.afegir.get_text().strip() or self.treure.get_text().strip()):
            nous["etiquetes"] = None  # es calculen àlbum per àlbum
        return nous

    def canvis(self, valors):
        etiquetes = valors.pop("etiquetes", False)
        canvis = []
        for a in self.elements:
            if a.pistes is None:
                self.finestra.carrega_album(a)
            canvis += canvis_album(a, valors)
        if etiquetes is None:
            canvis += canvis_etiquetes(self.elements, self.afegir.get_text(), self.treure.get_text())
        elif etiquetes is not False:
            canvis.append(("album", self.un.clau, "etiquetes", ajunta(separa(etiquetes)) or None))
        return canvis

    def _grup_caratula(self, element, text, carpeta):
        self.imatge = Imatge(self.finestra.caratules, 160)
        self.imatge.posa(element)
        tria = Gtk.Button(label=text, halign=Gtk.Align.CENTER, margin_top=10)
        tria.connect("clicked", lambda *_: self._tria(carpeta))
        g = Adw.PreferencesGroup()
        g.add(self.imatge)
        g.add(tria)
        self.pagina.add(g)
        return g

    def _tria(self, carpeta):
        filtre = Gtk.FileFilter(name="Imatges")
        filtre.add_pixbuf_formats()
        filtre.add_suffix("jfif")
        dialeg = Gtk.FileDialog(title="Tria la caràtula", default_filter=filtre,
                                initial_folder=Gio.File.new_for_path(carpeta))

        def fet(d, resultat):
            try:
                cami = d.open_finish(resultat).get_path()
            except GLib.Error:
                return  # cancel·lat
            if cami:
                self.posa_caratula(cami)
        dialeg.open(self.finestra, None, fet)

    def posa_caratula(self, cami):
        self.extra["caratula"] = cami
        self.imatge.posa(Album("", "", caratula=cami))


class EditorColleccio(EditorAlbums):
    """El nom d'una col·lecció i el que tenen en comú tots els seus CD, encara que ara no es vegin tots."""

    def __init__(self, finestra, nom):
        self.nom, albums = nom, finestra.colleccio.de_colleccio(nom)
        self.un = None  # encara que només en quedi un, s'edita la col·lecció i no el disc
        Editor.__init__(self, finestra, "Edita la col·lecció", albums, "album",
                        (("colleccio", "Nom de la col·lecció"), *_CAMPS_ALBUM[1:]),
                        f"El que canviïs valdrà per a tots els CD ({plural(len(albums), 'àlbum', 'àlbums')}); el que no "
                        "toquis es queda com està. Els fitxers de música no es modifiquen.")

    def _mes_grups(self):
        super()._mes_grups()
        g = self._grup_caratula(self._grup(self.elements), "Canvia la caràtula de la col·lecció…",
                                os.path.commonpath([a.carpeta for a in self.elements]))
        self.automatica = Gtk.Button(label="Torna a la caràtula automàtica", halign=Gtk.Align.CENTER, margin_top=6,
                                     visible=any("caratula_caixa" in a.corregits for a in self.elements))
        self.automatica.add_css_class("flat")
        self.automatica.connect("clicked", lambda *_: self._treu_caratula())
        g.add(self.automatica)

    def _grup(self, albums):
        grup = Grup(self.nom)
        grup.posa(albums, albums)
        return grup

    def posa_caratula(self, cami):
        self.extra["caratula_caixa"] = cami
        self.imatge.posa(Album("", "", caratula=cami))
        self.automatica.set_visible(True)

    def _treu_caratula(self):
        self.extra["caratula_caixa"] = None
        self.automatica.set_visible(False)
        # La que hi haurà en desar: la que surt de les carpetes no és en memòria mentre n'hi ha una de triada.
        self.imatge.posa(self._grup(self.finestra.biblioteca.albums(
            [a.id for a in self.elements], sense=("caratula_caixa",))))

    def canvis(self, valors):
        nom = valors.pop("colleccio", "")  # buit: es queda el que tenia
        canvis = canvis_colleccio(self.elements, self.finestra.nom_existent(nom, self.elements), True) if nom else []
        if "caratula_caixa" in valors:
            cami = valors.pop("caratula_caixa")
            canvis += [("album", a.clau, "caratula_caixa", cami) for a in self.elements]
        return canvis + super().canvis(valors)
