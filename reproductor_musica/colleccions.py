"""Col·leccions de CD: el diàleg per agrupar-los i la pàgina amb els CD d'una col·lecció."""
from gi.repository import Adw, Gtk

from .colleccio import de_la_mateixa_carpeta, nom_proposat
from .editor import boto_valors
from .ginys import boto, desmunta, etiqueta, plural
from .menus import menu_contextual, opcions_albums
from .models import Model


class Agrupa(Adw.AlertDialog):
    """Posa els àlbums en una col·lecció, nova o existent."""

    def __init__(self, finestra, albums):
        un = albums[0] if len(albums) == 1 else None
        super().__init__(heading="Agrupa com a col·lecció", close_response="cancela", default_response="agrupa",
                         body=f"«{un.titol}»" if un else plural(len(albums), "àlbum", "àlbums"))
        carpeta, veins = de_la_mateixa_carpeta(finestra.carpeta, finestra.colleccio.albums, un) if un else ("", [])
        self.nom = Adw.EntryRow(title="Nom de la col·lecció", activates_default=True,
                                text=nom_proposat(finestra.carpeta, finestra.colleccio.albums, albums))
        self.nom.add_suffix(boto_valors(self.nom, "colleccio", finestra.colleccio))
        grup = Adw.PreferencesGroup(width_request=380)
        grup.add(self.nom)
        self.tots = Adw.SwitchRow(title="Tots els àlbums de la carpeta", use_markup=False,
                                  subtitle=f"{carpeta} ({plural(len(veins), 'àlbum', 'àlbums')})")
        if len(veins) > 1:
            grup.add(self.tots)
        self.set_extra_child(grup)
        self.add_response("cancela", "Cancel·la")
        self.add_response("agrupa", "Agrupa")
        self.set_response_appearance("agrupa", Adw.ResponseAppearance.SUGGESTED)

        def estat(*_):
            self.set_response_enabled("agrupa", bool(self.nom.get_text().strip()))

        def commuta(*_):
            if self.tots.get_active() and not self.nom.get_text().strip():
                self.nom.set_text(carpeta)
        self.nom.connect("changed", estat)
        self.tots.connect("notify::active", commuta)
        self.connect("response", lambda d, r: finestra.agrupa(
            veins if d.tots.get_active() else albums, d.nom.get_text()) if r == "agrupa" else None)
        estat()


class Reanomena(Adw.AlertDialog):
    def __init__(self, finestra, nom):
        super().__init__(heading="Reanomena la col·lecció", close_response="cancela", default_response="desa")
        self.nom = Gtk.Entry(text=nom, activates_default=True, width_chars=36)
        self.set_extra_child(self.nom)
        self.add_response("cancela", "Cancel·la")
        self.add_response("desa", "Desa")
        self.set_response_appearance("desa", Adw.ResponseAppearance.SUGGESTED)
        self.nom.connect("changed", lambda e: self.set_response_enabled("desa", bool(e.get_text().strip())))
        self.connect("response", lambda d, r: finestra.reanomena_colleccio(nom, d.nom.get_text())
                     if r == "desa" else None)


class PaginaColleccio(Adw.NavigationPage):
    """Els CD d'una col·lecció. Si hi ha una cerca o filtres, d'entrada només els que hi surten."""

    def __init__(self, finestra, nom):
        super().__init__(title=nom)
        self.finestra, self.nom = finestra, nom
        self._claus = set()       # per retrobar-la si li canvien el nom
        self._tots = False
        self._pintats = {}        # id() -> el que es veu de cada àlbum
        self.model = Model()
        cel_les = {}
        graella = Gtk.GridView(model=Gtk.NoSelection(model=self.model), factory=finestra.fabrica(cel_les),
                               single_click_activate=True, min_columns=2, max_columns=14)
        graella.add_css_class("albums")
        model = self.model
        graella.connect("activate", lambda _g, i: finestra.obre_album(model.dades[i]))
        menu_contextual(graella, cel_les.get, lambda a: opcions_albums(finestra, [a]))
        self.titol = etiqueta(nom, "title-2", linies=2)
        self.detall = etiqueta("", "dim-label")
        textos = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, hexpand=True,
                         valign=Gtk.Align.CENTER)
        textos.append(self.titol)
        textos.append(self.detall)
        self.commuta = Gtk.Button(valign=Gtk.Align.CENTER)
        self.commuta.connect("clicked", lambda *_: self._commuta())
        repro = Gtk.Button(child=Adw.ButtonContent(icon_name="media-playback-start-symbolic", label="Reprodueix"),
                           valign=Gtk.Align.CENTER)
        repro.add_css_class("suggested-action")
        repro.connect("clicked", lambda *_: self._reprodueix())
        dalt = Gtk.Box(spacing=12, margin_top=12, margin_bottom=6, margin_start=30, margin_end=30)
        for w in (textos, self.commuta, repro):
            dalt.append(w)
        capcalera = Adw.HeaderBar()
        capcalera.pack_end(boto("document-edit-symbolic", "Reanomena la col·lecció",
                                lambda: Reanomena(finestra, self.nom).present(finestra)))
        vista = Adw.ToolbarView(content=Gtk.ScrolledWindow(child=graella, hscrollbar_policy=Gtk.PolicyType.NEVER))
        vista.add_top_bar(capcalera)
        vista.add_top_bar(dalt)
        self.set_child(vista)
        self.refresca()

    def allibera(self):
        desmunta(self)

    def refresca(self):
        """Retorna False si la col·lecció ja no existeix."""
        colleccio = self.finestra.colleccio
        tots = colleccio.de_colleccio(self.nom)
        if not tots:
            noms = {a.colleccio for a in colleccio.albums if a.clau in self._claus}
            if len(noms) != 1 or not (nom := noms.pop()):
                return False
            self.nom = nom
            tots = colleccio.de_colleccio(nom)
        self._claus = {a.clau for a in tots}
        self.set_title(self.nom)
        self.titol.set_label(self.nom)
        visibles = [a for a in tots if self.finestra.es_veu(a)]
        filtrat = len(visibles) < len(tots)
        mostra = tots if self._tots else visibles
        total = plural(sum(a.cd for a in tots), "CD", "CD")
        self.detall.set_label(total if mostra is tots or not filtrat else
                              f"{sum(a.cd for a in visibles)} de {total}, amb la cerca o els filtres actuals")
        self.commuta.set_visible(filtrat)
        self.commuta.set_label("Només els filtrats" if self._tots else "Mostra'ls tots")
        # Un àlbum editat és el mateix objecte: cal dir quins s'han de tornar a dibuixar.
        pintats, self._pintats = self._pintats, {id(a): (a.titol, a.compositor, a.interpret, a.estrelles, a.vegades,
                                                         a.caratula, a.incrustada) for a in mostra}
        self.model.posa(mostra, {i for i, estat in self._pintats.items() if pintats.get(i, estat) != estat})
        return True

    def _commuta(self):
        self._tots = not self._tots
        self.refresca()

    def _reprodueix(self):
        if self.model.dades:
            self.finestra.motor.reprodueix(self.finestra.pistes_de(self.model.dades))
