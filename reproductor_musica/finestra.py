"""Finestra principal: graella, llista, cerca i barra de reproducció."""
import json
import logging
import os
import re
import shutil
import sqlite3
import threading

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, GObject, Gtk  # noqa: E402

from . import ajuda, copia, esborra, escaner, rutes, trasllat  # noqa: E402
from .biblioteca import Biblioteca  # noqa: E402
from .caratules import Caratules  # noqa: E402
from .controls import Botons, Progres  # noqa: E402
from .categories import AMBITS, compleix, estrelles  # noqa: E402
from .colleccio import (  # noqa: E402
    ORDRES_ALBUM, Colleccio, Grup, canvis_ajunta, canvis_colleccio, canvis_estrelles, carrega_pistes, claus_cd,
    interval, ordena_albums)
from .colleccions import Agrupa, PaginaColleccio, Reanomena  # noqa: E402
from .disc import PaginaDisc  # noqa: E402
from .editor import EditorAlbums, EditorNota, EditorPistes  # noqa: E402
from .escoltes import Escolta  # noqa: E402
from .filtres import Filtres  # noqa: E402
from .ginys import GENERICA, NOTA, Imatge, etiqueta, plural  # noqa: E402
from .inici import Benvinguda, tria_carpeta  # noqa: E402
from .llista import Llista  # noqa: E402
from .llistes import Entrada, Llistes, PaginaLlista, TriaLlista, contingut  # noqa: E402
from .menus import clic_amb_tecles, menu_contextual, opcions_albums  # noqa: E402
from .miniatura import Miniatura  # noqa: E402
from .models import Model  # noqa: E402
from .motor import ATURAT, PAUSA, Motor  # noqa: E402
from .mpris import Mpris  # noqa: E402
from .text import normalitza  # noqa: E402

log = logging.getLogger(__name__)


class Barra(Gtk.Box):
    """Controls de reproducció, a la part inferior de la finestra."""

    def __init__(self, finestra):
        super().__init__(spacing=14)
        self.add_css_class("barra")
        self.finestra, self.motor = finestra, finestra.motor

        esquerra = Gtk.Box(spacing=10, hexpand=True, width_request=200)
        self.imatge = Imatge(finestra.caratules, 48, "caratula-petita")
        self.imatge.set_valign(Gtk.Align.CENTER)
        esquerra.append(self.imatge)
        textos = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER)
        self.titol = etiqueta("", "heading")
        self.detall = etiqueta("", "dim-label", "caption")
        textos.append(self.titol)
        textos.append(self.detall)
        esquerra.append(textos)
        clic = Gtk.GestureClick()
        clic.connect("released", lambda *_: finestra.mostra_album_actual())
        esquerra.add_controller(clic)

        centre = Gtk.Box(spacing=6, hexpand=True)
        centre.append(Botons(self.motor))
        centre.append(Progres(self.motor))

        volum = Gtk.ScaleButton(icons=["audio-volume-muted-symbolic", "audio-volume-high-symbolic",
                                       "audio-volume-low-symbolic", "audio-volume-medium-symbolic"],
                                tooltip_text="Volum", valign=Gtk.Align.CENTER,
                                adjustment=Gtk.Adjustment(upper=1, step_increment=.05, page_increment=.1))
        volum.connect("value-changed", self._volum)
        valor = float(finestra.biblioteca.config("volum", 1))
        volum.set_value(valor)
        self.motor.volum(valor)
        self.volum = volum
        self.nota = Gtk.Button(icon_name=NOTA, action_name="win.nota", valign=Gtk.Align.CENTER,
                               tooltip_text="Nota de la pista que sona (Ctrl+N)")
        self.nota.add_css_class("flat")
        self.afegir = Gtk.Button(icon_name="list-add-symbolic", action_name="win.llista-actual",
                                 tooltip_text="Afegeix a una llista la pista que sona (Ctrl+L)",
                                 valign=Gtk.Align.CENTER)
        self.afegir.add_css_class("flat")
        for w in (esquerra, centre, self.afegir, self.nota, volum):
            self.append(w)

    def _volum(self, _b, valor):
        self.motor.volum(valor)

    def mostra(self, pista):
        album = pista.album
        self.imatge.posa(album)
        self.titol.set_label(f"{pista.obra}: {pista.nom}" if pista.obra else pista.nom)
        self.titol.set_tooltip_text(pista.titol)
        (self.nota.add_css_class if pista.nota else self.nota.remove_css_class)("amb-nota")
        self.detall.set_label(" · ".join(x for x in (pista.compositor, album.titol) if x))


class Finestra(Adw.ApplicationWindow):
    """Treballa amb una sola carpeta de música; per canviar-la se n'obre una altra."""

    def __init__(self, app, biblioteca):
        super().__init__(application=app, title="Reproductor de música",
                         default_width=1180, default_height=780, width_request=760, height_request=420)
        self.biblioteca, self.carpeta = biblioteca, biblioteca.arrel
        self.caratules = Caratules(self.carpeta)
        self.motor = Motor()
        self.escolta = Escolta()  # el que s'ha sentit del disc que sona, per comptar-ne les reproduccions
        self.colleccio = Colleccio()
        self._per_reprendre = True  # encara no s'ha recuperat el que sonava l'últim cop
        self._cua_desada = None
        self.miniatura = None    # es crea el primer cop que cal
        self._sortint = False    # tancar de debò, i no passar a miniatura
        self._posa_mida()
        self._escanejant = self._tancant = self._torna_a_escanejar = False
        self._copia = None       # (fil, senyal per aturar-lo) mentre es copien àlbums a una altra biblioteca
        self._en_espera = []     # funcions que han d'esperar que s'aturi l'escaneig
        self._pendents = {}      # vista -> (dades, objectes tocats) encara per mostrar
        self._triats = set()     # claus dels àlbums seleccionats a la graella
        self._amb_tecles = False  # la selecció ha començat amb el teclat, i no amb el botó
        self._ancora = None      # clau de l'àlbum on comença l'interval de Maj+clic
        self._cel_les = {}       # caixa visible -> àlbum o col·lecció
        self._filtrats = set()   # id() dels àlbums que passen la cerca i els filtres
        self._carrega_num = 0    # descarta les càrregues que ja són velles

        self.model_albums = Model()
        self.graella = Gtk.GridView(model=Gtk.NoSelection(model=self.model_albums),
                                    factory=self.fabrica(self._cel_les), single_click_activate=True,
                                    min_columns=2, max_columns=14)
        self.graella.add_css_class("albums")
        self.graella.connect("activate", lambda _g, i: self._activa_album(self.model_albums.dades[i]))
        menu_contextual(self.graella, self._cel_les.get, self._opcions_album)
        clic_amb_tecles(self.graella, self._cel_les.get, self._clic_seleccio,
                        lambda: self.seleccio.set_active(False))
        # A la finestra i abans que ningú: la graella es queda Ctrl+A encara que no en faci res.
        tecles = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        tecles.connect("key-pressed", self._tecla_seleccio)
        self.add_controller(tecles)
        self.llista = Llista(self)
        self.llista.connect("ordre", lambda *_: self.filtra())
        self.llista.connect("seleccio", lambda *_: self._estat_edicio())

        self.vistes = Adw.ViewStack()
        self.vistes.add_titled_with_icon(
            Gtk.ScrolledWindow(child=self.graella, hscrollbar_policy=Gtk.PolicyType.NEVER),
            "albums", "Àlbums", "view-grid-symbolic")
        self.vistes.add_titled_with_icon(self.llista, "pistes", "Pistes", "view-list-symbolic")
        self.llistes = Llistes(self)
        self.vistes.add_titled_with_icon(self.llistes, "llistes", "Llistes", "view-list-ordered-symbolic")
        self.vistes.connect("notify::visible-child", lambda *_: self._canvi_vista())

        self.pila = Gtk.Stack()
        self.pila.add_named(self.vistes, "vistes")
        self.res = Adw.StatusPage(icon_name="system-search-symbolic", title="Cap resultat")
        self.pila.add_named(self.res, "res")
        self.buit = Adw.StatusPage(icon_name=GENERICA)
        tria = Gtk.Button(label="Canvia la carpeta de música", halign=Gtk.Align.CENTER,
                          action_name="win.tria-carpeta")
        tria.add_css_class("pill")
        self.buit.set_child(tria)
        self.pila.add_named(self.buit, "buit")

        self._aplicant = False
        self._avis = None        # l'últim avís amb «Desfés»
        self._ordre = self.biblioteca.config("ordre", "compositor")
        if self._ordre not in ORDRES_ALBUM:
            self._ordre = "compositor"
        self._invers = self.biblioteca.config("invers") == "1"
        self.barra = Barra(self)
        self._accions(app)
        capcalera = Adw.HeaderBar(title_widget=Adw.ViewSwitcher(
            stack=self.vistes, policy=Adw.ViewSwitcherPolicy.WIDE))
        self.entrada = Gtk.SearchEntry(hexpand=True, search_delay=150)
        self.entrada.connect("search-changed", lambda *_: self.filtra())
        self.cerca = Gtk.SearchBar(child=Adw.Clamp(child=self.entrada, maximum_size=560))
        self.cerca.connect_entry(self.entrada)
        self.lupa = lupa = Gtk.ToggleButton(icon_name="system-search-symbolic", tooltip_text="Cerca (Ctrl+F)")
        lupa.bind_property("active", self.cerca, "search-mode-enabled",
                           GObject.BindingFlags.BIDIRECTIONAL)
        capcalera.pack_start(lupa)
        ordres, sentit = Gio.Menu(), Gio.Menu()
        for clau, (nom, *_) in ORDRES_ALBUM.items():
            ordres.append(nom, f"win.ordre::{clau}")
        sentit.append("Ordre invers", "win.invers")
        menu_ordre = Gio.Menu()
        menu_ordre.append_section("Ordena els àlbums per", ordres)
        menu_ordre.append_section(None, sentit)
        self.boto_ordre = Gtk.MenuButton(icon_name="view-sort-descending-symbolic",
                                         menu_model=menu_ordre, tooltip_text="Ordre dels àlbums")
        capcalera.pack_start(self.boto_ordre)
        self.quants_cd = Gtk.Label(visible=False, margin_start=6, css_classes=["dim-label", "numeric"])
        capcalera.pack_start(self.quants_cd)
        menu = Gio.Menu()
        menu.append("Actualitza la biblioteca", "win.actualitza")
        menu.append("Desfés l'últim canvi de carpeta", "win.desfes-trasllat")
        menu.append("Canvia la carpeta de música…", "win.tria-carpeta")
        programa = Gio.Menu()
        programa.append("Dreceres de teclat", "win.dreceres")
        programa.append("Quant a", "win.quant-a")
        menu.append_section(None, programa)
        sortida = Gio.Menu()
        sortida.append("Surt", "win.surt")
        menu.append_section(None, sortida)
        capcalera.pack_end(Gtk.MenuButton(icon_name="open-menu-symbolic", menu_model=menu,
                                          tooltip_text="Menú principal", primary=True))
        capcalera.pack_end(Gtk.Button(icon_name="application-exit-symbolic", action_name="win.surt",
                                      tooltip_text="Atura la música i tanca el programa (Ctrl+Q)"))
        self.boto_edita = Gtk.Button(icon_name="document-edit-symbolic", action_name="win.edita",
                                     tooltip_text="Edita les pistes seleccionades (Ctrl+E)")
        capcalera.pack_end(self.boto_edita)
        self.boto_llista = Gtk.Button(icon_name="list-add-symbolic", action_name="win.llista-seleccio",
                                      tooltip_text="Afegeix a una llista les pistes seleccionades")
        capcalera.pack_end(self.boto_llista)
        self.boto_nota = Gtk.Button(icon_name=NOTA, action_name="win.nota-seleccio",
                                    tooltip_text="Nota de la pista seleccionada")
        capcalera.pack_end(self.boto_nota)
        self.seleccio = Gtk.ToggleButton(icon_name="selection-mode-symbolic",
                                         tooltip_text="Selecciona àlbums (Ctrl+clic, Maj+clic o Ctrl+A)")
        self.seleccio.connect("toggled", lambda *_: self._mode_seleccio())
        capcalera.pack_end(self.seleccio)
        self.filtres = Filtres(lambda camp: self.colleccio.recompte(
            camp, self.entrada.get_text(), self.filtres.triats), self.biblioteca.config("ambit", ""))
        self._ambit = self.filtres.triats["ambit"]
        self.filtres.connect("canvi", lambda *_: self._canvi_filtres())
        self.filtres.connect("desa", lambda *_: TriaLlista(self, [], self.regles()).present(self))
        self.progres = Gtk.ProgressBar(visible=False)
        self.progres.add_css_class("osd")
        vista = Adw.ToolbarView(content=self.pila)
        self.avis_copia = Adw.Banner(button_label="Cancel·la")
        self.avis_copia.connect("button-clicked", lambda *_: self._cancela_copia())
        for w in (capcalera, self.cerca, self.filtres, self.progres, self.avis_copia):
            vista.add_top_bar(w)
        self.recompte = etiqueta("", hexpand=True)
        peu = Gtk.Box(spacing=10, margin_top=8, margin_bottom=8, margin_start=16, margin_end=16)
        peu.append(self.recompte)
        tots = Gtk.Button(label="Tots")
        tots.connect("clicked", lambda *_: self._tria_tots())
        peu.append(tots)
        peu.append(Gtk.Button(label="Afegeix a una llista", action_name="win.llista-seleccio"))
        self.edita_albums = Gtk.Button(label="Edita", action_name="win.edita")
        self.edita_albums.add_css_class("suggested-action")
        peu.append(self.edita_albums)
        vista.add_bottom_bar(peu)
        vista.set_reveal_bottom_bars(False)
        self.vista_inici = vista
        self.inici = Adw.NavigationPage(title="Biblioteca", child=vista)
        self.navegacio = Adw.NavigationView()
        self.navegacio.add(self.inici)
        self.navegacio.connect("notify::visible-page", lambda *_: self._canvi_pagina())
        self.navegacio.connect("popped", self._pagina_tancada)

        self.avisos = Adw.ToastOverlay(child=self.navegacio)
        self.exterior = Adw.ToolbarView(content=self.avisos, reveal_bottom_bars=False,
                                        bottom_bar_style=Adw.ToolbarStyle.RAISED)
        self.exterior.add_bottom_bar(self.barra)
        self.set_content(self.exterior)

        self.vistes.set_visible_child_name(self.biblioteca.config("vista", "albums"))
        self._estat_edicio()
        self.motor.connect("pista", self._canvi_pista)
        self.motor.connect("estat", self._canvi_estat)
        self.motor.connect("posicio", self._canvi_posicio)
        self.motor.connect("error", lambda _m, text: self.avisa(text))
        self.mpris = Mpris(self)
        self.connect("close-request", self._en_tancar)
        trasllat.recupera(biblioteca)
        self._estat_trasllat()
        self.carrega()
        self.actualitza()

    # --- Construcció ---
    def _accions(self, app):
        ordre = Gio.SimpleAction.new_stateful("ordre", GLib.VariantType("s"), GLib.Variant("s", self._ordre))
        ordre.connect("activate", self._canvi_ordre)
        invers = Gio.SimpleAction.new_stateful("invers", None, GLib.Variant("b", self._invers))
        invers.connect("activate", self._canvi_ordre)
        self.add_action(ordre)
        self.add_action(invers)
        for nom, funcio, tecles in (
                ("actualitza", self.actualitza, ["F5"]),
                ("tria-carpeta", lambda: tria_carpeta(self, self.carpeta), []),
                ("desfes-trasllat", self._desfes_trasllat, []),
                ("dreceres", lambda: self._ajuda(ajuda.dreceres), ["F1", "<Control>question"]),
                ("quant-a", lambda: self._ajuda(ajuda.quant_a), []),
                ("cerca", self._obre_cerca, ["<Control>f"]),
                ("tot", lambda: self._salta_ambit("tot"), ["<Control>1", "<Control>KP_1"]),
                ("classica", lambda: self._salta_ambit("classica"), ["<Control>2", "<Control>KP_2"]),
                ("popular", lambda: self._salta_ambit("popular"), ["<Control>3", "<Control>KP_3"]),
                ("edita", self._edita, ["<Control>e"]),
                ("nota", self._nota_actual, ["<Control>n"]),
                ("nota-seleccio", self._nota_seleccio, []),
                ("llista-actual", self._llista_actual, ["<Control>l"]),
                ("llista-seleccio", self._llista_seleccio, []),
                ("commuta", self.motor.commuta, ["<Control>space"]),
                ("seguent", self.motor.seguent, ["<Control>Right"]),
                ("anterior", self.motor.anterior, ["<Control>Left"]),
                ("tanca", self.close, ["<Control>w"]),
                ("surt", self.surt, ["<Control>q"])):
            a = Gio.SimpleAction(name=nom)
            a.connect("activate", lambda _a, _p, f=funcio: f())
            self.add_action(a)
            app.set_accels_for_action(f"win.{nom}", tecles)

    def fabrica(self, cel_les):
        """Pinta els àlbums i les col·leccions d'una graella. cel_les: s'hi apunta què mostra cada caixa."""
        f = Gtk.SignalListItemFactory()

        def prepara(_f, item):
            caixa = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, width_request=180,
                            halign=Gtk.Align.CENTER)
            caixa.imatge = Imatge(self.caratules, 180)
            caixa.titol = etiqueta("", "heading", margin_top=6, max_width_chars=1, hexpand=True)
            caixa.compositor = etiqueta("", max_width_chars=1)
            caixa.titol.add_css_class("titol-album")
            caixa.interpret = etiqueta("", "dim-label", "caption", max_width_chars=1)
            # Sempre hi és, encara que sigui buit: així totes les files fan la mateixa alçada.
            caixa.estrelles = etiqueta("", "caption", "estrelles-album")
            caixa.estrelles.set_hexpand(True)
            caixa.vegades = etiqueta("", "dim-label", "caption")
            peu = Gtk.Box(spacing=6)
            peu.append(caixa.estrelles)
            peu.append(caixa.vegades)
            for w in (caixa.imatge, caixa.titol, caixa.compositor, caixa.interpret, peu):
                caixa.append(w)
            item.set_child(caixa)

        def lliga(_f, item):
            caixa, a = item.get_child(), item.get_item().dada
            caixa.imatge.posa(a)
            cel_les[caixa] = a
            grup = isinstance(a, Grup)
            (caixa.add_css_class if grup else caixa.remove_css_class)("pila-cd")
            self._pinta_triat(caixa, a)
            caixa.titol.set_label(a.titol)
            caixa.compositor.set_label(a.compositor)
            # Les col·leccions no tenen estrelles: al seu lloc hi diu quants CD són.
            quants = (f"{a.cd} de " if a.cd < a.total else "") + plural(a.total, "CD", "CD") if grup else ""
            caixa.estrelles.set_label(quants or estrelles(a.estrelles))
            caixa.vegades.set_label(f"▶\ufe0e {a.vegades}" if a.vegades else "")
            # Els instruments entre parèntesis allarguen massa el text de la graella.
            caixa.interpret.set_label(re.sub(r"\s*\([^)]*\)", "", a.interpret))
            cops = f"Reproduccions: {a.vegades}" if a.vegades else ""
            caixa.set_tooltip_text("\n".join(x for x in (a.titol, a.compositor, a.interpret, quants, cops) if x))

        f.connect("setup", prepara)
        f.connect("bind", lliga)
        def deslliga(_f, item):
            item.get_child().imatge.posa(None)
            cel_les.pop(item.get_child(), None)

        f.connect("unbind", deslliga)
        return f

    # --- Biblioteca ---
    def carrega(self):
        """Mostra els àlbums de seguida i llegeix les pistes en segon pla."""
        self._carrega_num += 1
        nova = Colleccio(self.biblioteca.albums())
        if not self.colleccio.albums:
            # Objectes a part: els de «nova» els omple l'altre fil.
            self.colleccio = Colleccio(self.biblioteca.albums())
            self.filtra()
        threading.Thread(target=self._carrega_pistes, args=(self._carrega_num, nova), daemon=True).start()

    def _carrega_pistes(self, numero, nova):
        try:
            b = Biblioteca(self.carpeta)  # cada fil necessita la seva connexió
            try:
                carrega_pistes(b, nova.albums)
            finally:
                b.tanca()
        except Exception as e:
            log.exception("No s'han pogut llegir les pistes")
            GLib.idle_add(self.avisa, str(e))
            return
        GLib.idle_add(self._pistes_a_punt, numero, nova)

    def _pistes_a_punt(self, numero, nova):
        if self._tancant or numero != self._carrega_num:
            return False
        self.colleccio = nova
        self.filtres.poda(nova.valors)
        self._triats &= {a.clau for a in nova.albums}
        self._compta()
        self.motor.renova({p.clau: p for p in nova.pistes()})
        self.filtra()
        self._refresca_oberts()
        if self._per_reprendre and nova.albums:
            self._repren()
        return False

    def carrega_album(self, album):
        """Per obrir un disc abans que s'acabi la càrrega en segon pla."""
        carrega_pistes(self.biblioteca, [album])

    def pistes_de(self, albums):
        for a in albums:
            if a.pistes is None:
                self.carrega_album(a)
        return [p for a in albums for p in a.pistes]

    def _canvi_filtres(self):
        ambit = self.filtres.triats["ambit"]
        canvia, self._ambit = ambit != self._ambit, set(ambit)
        if canvia:
            self.biblioteca.desa_config("ambit", next(iter(ambit), ""))
        self.filtra()
        if canvia:  # és una altra música: es comença per dalt
            self.graella.get_vadjustment().set_value(0)
            self.llista.get_vadjustment().set_value(0)

    def _salta_ambit(self, clau):
        """Des del teclat: mostra la biblioteca amb tota la música, la clàssica o la popular."""
        self.navegacio.pop_to_page(self.inici)
        if self.vistes.get_visible_child() is self.llistes:
            self.vistes.set_visible_child_name("albums")
        self.filtres.posa_ambit(clau)

    def filtra(self, tocades=()):
        if self._aplicant:
            return
        albums, pistes = self.colleccio.cerca(self.entrada.get_text(), *self.llista.ordre,
                                              self.filtres.triats)
        filtrat = bool(self.entrada.get_text().strip()) or any(self.filtres.triats.values())
        self.filtres.desa.set_visible(filtrat)
        # A «Llistes» no es veuen ni la cerca ni els filtres: s'hi mostra el total.
        self._mostra_quants_cd(albums if filtrat and self.vistes.get_visible_child() is not self.llistes else None)
        self._filtrats = {id(a) for a in albums}
        albums, tocades = self.colleccio.agrupa(albums, tocades)
        albums = ordena_albums(albums, self._ordre, self._invers)
        for nom, dades in (("albums", albums), ("pistes", pistes)):
            _, abans = self._pendents.get(nom, (None, set()))
            self._pendents[nom] = dades, abans | set(tocades)
        self._omple_vista()
        ambit = {"ambit": self.filtres.triats["ambit"]}
        quants = plural(sum(compleix(a, ambit) for a in self.colleccio.albums), "àlbum", "àlbums")
        nom = next((n.lower() for clau, n in AMBITS if clau in ambit["ambit"]), None)
        self.res.set_description("Prova-ho amb menys paraules o menys filtres" + (
            f".\nAra només es mira la música {nom}: amb «Tot», es mira tota." if nom else ""))
        self.entrada.set_placeholder_text(f"Cerca entre {quants}: compositor, obra, intèrpret…")
        if not self.colleccio.albums:
            self.buit.set_title("S'està llegint la música…" if self._escanejant else "No hi ha música")
            self.buit.set_description(GLib.markup_escape_text(self.carpeta))
            self.pila.set_visible_child_name("buit")
        else:
            hi_ha = albums or self.vistes.get_visible_child() is self.llistes
            self.pila.set_visible_child_name("vistes" if hi_ha else "res")

    def _mostra_quants_cd(self, filtrats=None):
        tots = self.colleccio.albums
        total = plural(sum(a.cd for a in tots), "CD", "CD")
        text = f"La biblioteca té {total} en {plural(len(tots), 'àlbum', 'àlbums')}"
        if filtrats is not None:
            cd = sum(a.cd for a in filtrats)
            total = f"{cd:,} de ".replace(",", ".") + total
            text = f"A la vista: {plural(cd, 'CD', 'CD')} en {plural(len(filtrats), 'àlbum', 'àlbums')}\n{text}"
        self.quants_cd.set_label(total)
        self.quants_cd.set_tooltip_text(text)
        self.quants_cd.set_visible(bool(tots))

    def _canvi_ordre(self, accio, clau):
        if clau:
            self._posa_ordre(clau.unpack(), False)
        else:
            self._posa_ordre(self._ordre, not self._invers)

    def _posa_ordre(self, ordre, invers):
        self._ordre, self._invers = ordre, invers
        self.lookup_action("ordre").set_state(GLib.Variant("s", self._ordre))
        self.lookup_action("invers").set_state(GLib.Variant("b", self._invers))
        self.biblioteca.desa_config("ordre", self._ordre)
        self.biblioteca.desa_config("invers", int(self._invers))
        self.filtra()
        self.graella.get_vadjustment().set_value(0)

    def _omple_vista(self):
        """Només s'omple la vista visible; l'altra, quan s'hi canvia."""
        nom = self.vistes.get_visible_child_name()
        if nom in self._pendents:
            model = self.model_albums if nom == "albums" else self.llista.model
            model.posa(*self._pendents.pop(nom))

    def _canvi_vista(self):
        self.filtra()
        self._estat_edicio()

    def actualitza(self):
        if self._escanejant:
            self._torna_a_escanejar = True
            return
        self._escanejant = True
        if not self.colleccio.albums:
            self.filtra()
        threading.Thread(target=self._escaneja, daemon=True).start()

    def _escaneja(self):
        canvis, error, b = False, None, None
        try:
            b = Biblioteca(self.carpeta)
            canvis = escaner.escaneja(
                b, lambda fet, total: GLib.idle_add(self._progres, fet / total),
                lambda: self._tancant or self._torna_a_escanejar)
        except Exception as e:
            log.exception("Error d'escaneig")
            error = str(e)
        finally:
            if b:
                b.tanca()
        GLib.idle_add(self._fi_escaneig, canvis, error)

    def _progres(self, fraccio):
        self.progres.set_visible(self._escanejant)
        self.progres.set_fraction(fraccio)
        return False

    def _fi_escaneig(self, canvis, error):
        if self._tancant:
            return False
        self._escanejant = False
        self.progres.set_visible(False)
        espera, self._en_espera = self._en_espera, []
        for funcio in espera:
            funcio()
        if canvis:
            self.carrega()
        elif not self.colleccio.albums:
            self.filtra()
        if error:
            self.avisa(error)
        if self._torna_a_escanejar:
            self._torna_a_escanejar = False
            self.actualitza()
        return False

    # --- Edició ---
    def aplica(self, canvis, missatge):
        """Desa correccions, refresca el que es veu i ofereix desfer-ho."""
        if not canvis:
            return
        try:
            desfer = self.biblioteca.desa_correccions(canvis)
        except OSError as e:  # la caràtula triada no es pot copiar
            self.avisa(f"No s'ha pogut desar: {e.strerror}")
            return
        tocats = self.colleccio.rellegeix(self.biblioteca, {c[1] for c in canvis})
        self.filtres.poda(self.colleccio.valors)
        if not self.colleccio.completa:
            self.carrega()  # la càrrega en curs havia llegit les dades d'abans
        self.filtra(tocats)
        self._refresca_oberts()
        self._avisa_desfer(missatge, None if missatge == "Desfet" else lambda: self.aplica(desfer, "Desfet"))

    def valora(self, albums, quantes):
        self.aplica(canvis_estrelles(albums, quantes),
                    f"Valoració: {estrelles(quantes)}" if quantes else "Valoració treta")

    # --- Col·leccions de CD ---
    def demana_agrupar(self, albums):
        Agrupa(self, albums).present(self)

    def demana_nom(self, nom):
        Reanomena(self, nom).present(self)

    def agrupa(self, albums, nom):
        """Posa els àlbums en una col·lecció; sense nom, els en treu."""
        nom = self._nom_existent(nom, albums)
        canvis = canvis_colleccio(albums, nom)
        quants = plural(len(canvis), "àlbum", "àlbums")
        self.aplica(canvis, f"{quants} a la col·lecció «{nom}»" if nom else f"{quants} fora de la col·lecció")
        self.seleccio.set_active(False)

    def reanomena_colleccio(self, vell, nom):
        albums = self.colleccio.de_colleccio(vell)
        self.aplica(canvis_colleccio(albums, self._nom_existent(nom, albums)), "Col·lecció reanomenada")

    def desfes_colleccio(self, nom):
        self.aplica(canvis_colleccio(self.colleccio.de_colleccio(nom), ""),
                    f"Col·lecció «{nom}» desfeta: els àlbums es conserven")

    def separa_cd(self, album):
        """Cada CD de l'àlbum passa a ser-ne un, dins d'una col·lecció."""
        self.pistes_de([album])
        self._reparteix_cd(album.carpeta, lambda: self.biblioteca.canvis_separa(album, claus_cd(album)),
                           f"«{album.titol}» ara és una col·lecció")

    def ajunta_cd(self, nom):
        """El contrari: tots els CD de la caixa passen a ser discos d'un sol àlbum."""
        albums = self.colleccio.de_colleccio(nom)
        self._reparteix_cd(albums[0].carpeta, lambda: canvis_ajunta(albums), f"«{nom}» ara és un sol àlbum")

    def _reparteix_cd(self, carpeta, canvis, missatge, es_pot_desfer=True):
        """Desa la tria i torna a llegir la carpeta, que és qui reparteix els CD en àlbums."""
        def fes():
            desfer = self.biblioteca.desa_correccions(canvis())
            self.biblioteca.torna_a_llegir([carpeta])
            self.seleccio.set_active(False)
            self._avisa_desfer(missatge, (lambda: self._reparteix_cd(carpeta, lambda: desfer, "Desfet", False))
                               if es_pot_desfer else None)
            self.actualitza()
        self._sense_escanejar(fes)

    def _nom_existent(self, nom, albums):
        """Si una altra col·lecció es diu igual, llevat d'accents i majúscules, val el nom que ja té."""
        nom, seus = " ".join(nom.split()), {id(a) for a in albums}
        return next((a.colleccio for a in self.colleccio.albums if a.colleccio and id(a) not in seus
                     and normalitza(a.colleccio) == normalitza(nom)), nom)

    def es_veu(self, album):
        """Si passa la cerca i els filtres actuals."""
        return id(album) in self._filtrats

    def obre_colleccio(self, nom):
        for pagina in self.navegacio.get_navigation_stack():
            if isinstance(pagina, PaginaColleccio) and pagina.nom == nom:
                self.navegacio.pop_to_page(pagina)
                return
        self.navegacio.push(PaginaColleccio(self, nom))

    def _refresca_colleccio(self, pagina):
        if not pagina.refresca():
            self.navegacio.pop()

    def _avisa_desfer(self, missatge, desfes=None):
        avis = Adw.Toast(title=GLib.markup_escape_text(missatge), timeout=8)
        if desfes:
            avis.set_button_label("Desfés")
            avis.connect("button-clicked", lambda *_: desfes())
        # L'avís anterior es retira: si fes cua, oferiria desfer una cosa que ja no és l'última.
        if self._avis:
            self._avis.dismiss()
        self._avis = avis
        self.avisos.add_toast(avis)

    # --- Moure carpetes ---
    def _sense_escanejar(self, funcio):
        """L'escaneig no ha de trobar les carpetes a mig moure: si n'hi ha un en curs, s'atura abans."""
        if self._escanejant:
            self._torna_a_escanejar = True
            self._en_espera.append(funcio)
        else:
            funcio()

    def mou_albums(self, albums):
        dialeg = Gtk.FileDialog(title="On els vols posar?" if len(albums) > 1 else "On el vols posar?",
                                accept_label="Mou aquí", modal=True,
                                initial_folder=Gio.File.new_for_path(os.path.dirname(albums[0].carpeta)
                                                                     if albums[0].carpeta != self.carpeta
                                                                     else self.carpeta))

        def triada(d, resultat):
            try:
                desti = d.select_folder_finish(resultat).get_path()
            except GLib.Error:
                return  # cancel·lat
            if desti:
                self.proposa_trasllat(albums, desti)
        dialeg.select_folder(self, None, triada)

    def proposa_trasllat(self, albums, desti):
        """Demana confirmació amb el detall del que es mourà i del que no."""
        try:
            pla = trasllat.prepara(self.carpeta, self.colleccio.albums, albums, desti)
            desti = trasllat.carpeta_valida(self.carpeta, desti)
        except ValueError as e:
            self.avisa(str(e))
            return

        def linies(titol, files):
            return [titol, *(f"• {x}" for x in files)] if files else []
        fora = [f"{self.biblioteca.relatiu(c)}: {motiu}" for c, motiu in pla.motius]
        d = Adw.AlertDialog(close_response="cancela", prefer_wide_layout=True)
        if not pla.moviments:
            d.set_heading("No es pot moure")
            text = linies("", fora)[1:]
            d.add_response("cancela", "Entesos")
        else:
            nom = "la carpeta de música" if desti == self.carpeta else f"«{self.biblioteca.relatiu(desti)}»"
            d.set_heading(f"Vols moure {plural(len(pla.moviments), 'carpeta', 'carpetes')} a {nom}?")
            d.set_body("Cada carpeta es mou sencera. Es conserven les correccions, les notes, les estrelles i les "
                       "llistes. L'època i el país que surten del nom de les carpetes es tornaran a deduir.")
            text = linies("Es mouran:", [self.biblioteca.relatiu(v) for v, _ in pla.moviments])
            text += ([""] if fora else []) + linies("No es mouran:", fora)
            d.add_response("cancela", "Cancel·la")
            d.add_response("mou", "Mou")
            d.set_response_appearance("mou", Adw.ResponseAppearance.SUGGESTED)
            d.set_default_response("mou")
        noms = etiqueta("\n".join(text), "caption", linies=0, margin_top=8, margin_bottom=8,
                        margin_start=10, margin_end=10)
        d.set_extra_child(Gtk.ScrolledWindow(child=noms, css_classes=["card"], propagate_natural_height=True,
                                             max_content_height=220, hscrollbar_policy=Gtk.PolicyType.NEVER))
        d.connect("response", lambda _d, r: self._sense_escanejar(
            lambda: self._trasllada(lambda: trasllat.mou(self.biblioteca, pla.moviments), "moguda", "mogudes"))
            if r == "mou" else None)
        d.present(self)

    def _desfes_trasllat(self):
        self._sense_escanejar(lambda: self._trasllada(
            lambda: trasllat.desfes(self.biblioteca), "tornada al seu lloc", "tornades al seu lloc", False))

    def _trasllada(self, accio, una, moltes, es_pot_desfer=True):
        fets, error = accio()
        self._estat_trasllat()
        if fets:
            trasllat.reubica(self.carpeta, self.colleccio.albums, self.motor.cua, fets)
            self.motor.fitxers_moguts()
            self._triats.clear()
            self._compta()
            self.seleccio.set_active(False)
            self._desa_sessio()
            self.filtra()
            self._refresca_oberts()
            self.llistes.refresca()
            self._avisa_desfer(f"{plural(len(fets), 'carpeta ' + una, 'carpetes ' + moltes)}",
                               self._desfes_trasllat if es_pot_desfer else None)
            self.carrega()  # una càrrega en curs portaria els camins vells
            self.actualitza()
        if error:
            self.avisa(f"No s'ha pogut moure tot. {error}")

    def _estat_trasllat(self):
        self.lookup_action("desfes-trasllat").set_enabled(bool(trasllat.ultim(self.biblioteca)))

    # --- Copiar àlbums a una altra biblioteca, nova o existent ---
    def _tria_externa(self, titol, inicial, funcio):
        if self._copia:
            self.avisa("Encara s'estan copiant àlbums. Espera que acabi o cancel·la-ho")
            return
        dialeg = Gtk.FileDialog(title=titol, accept_label="Tria", modal=True,
                                initial_folder=Gio.File.new_for_path(inicial))

        def triada(d, resultat):
            try:
                desti = d.select_folder_finish(resultat).get_path()
            except GLib.Error:
                return  # cancel·lat
            if desti:
                funcio(desti)
        dialeg.select_folder(self, None, triada)

    def copia_albums(self, albums):
        self._tria_externa("Tria o crea una carpeta buida per a la biblioteca nova", os.path.dirname(self.carpeta),
                           lambda desti: self.proposa_copia(albums, desti))

    def afegeix_a_externa(self, albums):
        ultima = self.biblioteca.config("biblioteca_externa", "")
        self._tria_externa("Tria la biblioteca on els vols afegir",
                           ultima if os.path.isdir(ultima) else os.path.dirname(self.carpeta),
                           lambda desti: self.proposa_copia(albums, desti, True))

    def proposa_copia(self, albums, desti, afegint=False):
        """Demana confirmació amb el que ocuparà la còpia. afegint: la biblioteca ja existeix."""
        try:
            if afegint:
                desti = copia.biblioteca_valida(self.carpeta, desti)
                pla = copia.prepara_afegir(self.carpeta, self.colleccio.albums, albums, self.pistes_de, desti)
            else:
                desti = copia.carpeta_valida(self.carpeta, desti)
                pla = copia.prepara(self.carpeta, self.colleccio.albums, albums, self.pistes_de)
            lliure = shutil.disk_usage(desti).free
        except ValueError as e:
            self.avisa(str(e))
            return
        except (OSError, sqlite3.Error) as e:
            self.avisa(f"No es pot llegir la carpeta: {getattr(e, 'strerror', None) or e}")
            return
        fora = [f"{a.titol}: {motiu}" for a, motiu in (*pla.motius, *((a, "hi falten fitxers") for a in pla.falten))]
        mida, lliure_text = GLib.format_size(pla.mida), GLib.format_size(lliure)
        if pla.albums and pla.mida >= lliure:
            self.avisa(f"No hi cap: calen {mida} i només n'hi ha {lliure_text} de lliures")
            return
        d = Adw.AlertDialog(close_response="cancela", prefer_wide_layout=True)
        if not pla.albums:
            d.set_heading("No hi ha res per copiar")
            d.add_response("cancela", "Entesos")
        else:
            quants = plural(len(pla.albums), "àlbum", "àlbums")
            d.set_heading(f"Vols afegir {quants} a l'altra biblioteca?" if afegint else
                          f"Vols crear una biblioteca nova amb {quants}?")
            d.set_body(
                f"{plural(len(pla.fitxers), 'fitxer es copiarà', 'fitxers es copiaran')} a «{desti}» "
                f"({mida}; n'hi ha {lliure_text} de lliures). Els originals no es toquen.\n\n"
                + ("També s'hi copiaran les correccions, les notes, les etiquetes i les estrelles. "
                   "El que ja hi ha en aquella biblioteca no canviarà, i les llistes tampoc." if afegint else
                   "També s'hi copiaran les correccions, les notes, les etiquetes, les estrelles i les llistes. "
                   "Després, les dues biblioteques seran independents."))
            d.add_response("cancela", "Cancel·la")
            d.add_response("copia", "Afegeix" if afegint else "Crea-la")
            d.set_response_appearance("copia", Adw.ResponseAppearance.SUGGESTED)
            d.set_default_response("copia")
        if fora:
            noms = etiqueta("\n".join(["No es copiaran:", *(f"• {x}" for x in fora)]), "caption", linies=0,
                            margin_top=8, margin_bottom=8, margin_start=10, margin_end=10)
            d.set_extra_child(Gtk.ScrolledWindow(child=noms, css_classes=["card"], propagate_natural_height=True,
                                                 max_content_height=180, hscrollbar_policy=Gtk.PolicyType.NEVER))
        d.connect("response", lambda _d, r: self._comenca_copia(desti, pla, afegint, albums) if r == "copia" else None)
        d.present(self)

    def _comenca_copia(self, desti, pla, afegint, albums):
        if self._copia:
            return
        if self._triats == {a.clau for a in albums}:  # si no, la selecció era per a una altra cosa
            self.seleccio.set_active(False)
        atura = threading.Event()
        fil = threading.Thread(target=self._fes_copia, args=(desti, pla, atura, afegint), daemon=True)
        self._copia = fil, atura
        self.avis_copia.set_button_label("Cancel·la")
        self._progres_copia(atura, 0, afegint)
        self.avis_copia.set_revealed(True)
        fil.start()

    def _fes_copia(self, desti, pla, atura, afegint):
        total, ultim, quants, error = max(1, pla.mida), 0, None, None

        def progres(fet):
            nonlocal ultim
            if (ara := min(100, fet * 100 // total)) != ultim:
                ultim = ara
                GLib.idle_add(self._progres_copia, atura, ara, afegint)
        try:
            quants = (copia.afegeix if afegint else copia.crea)(self.carpeta, desti, pla, progres, atura.is_set)
        except copia.Cancellada:
            pass
        except Exception as e:
            log.exception("No s'han pogut copiar els àlbums")
            error = getattr(e, "strerror", None) or str(e)
        GLib.idle_add(self._fi_copia, desti, len(pla.albums), quants, error, afegint)

    def _progres_copia(self, atura, percentatge, afegint):
        if atura.is_set():
            return False
        if percentatge == 100:
            self.avis_copia.set_title("S'estan llegint els àlbums copiats…")
            if afegint:  # ja són a l'altra biblioteca: no hi ha res per cancel·lar
                self.avis_copia.set_button_label(None)
        else:
            self.avis_copia.set_title(("S'estan afegint els àlbums" if afegint else "S'està creant la biblioteca nova")
                                      + f": {percentatge} %")
        return False

    def _cancela_copia(self):
        if self._copia:
            self._copia[1].set()
            self.avis_copia.set_title("S'està cancel·lant…")

    def _fi_copia(self, desti, previstos, quants, error, afegint):
        if self._tancant:
            return False
        self._copia = None
        self.avis_copia.set_revealed(False)
        if error:
            self.avisa(f"No s'han pogut copiar els àlbums. {error}")
            return False
        if quants is None:
            self.avisa("S'ha cancel·lat i s'ha tret el que s'havia copiat")
            return False
        self.biblioteca.desa_config("biblioteca_externa", desti)
        hi_ha = plural(quants, "àlbum", "àlbums") + (f" dels {previstos} previstos" if quants < previstos else "")
        if not self.get_visible():  # en miniatura no hi ha lloc per preguntar res
            self.avisa(f"S'han copiat {hi_ha} a «{desti}»")
            return False
        d = Adw.AlertDialog(
            heading="Els àlbums ja són a l'altra biblioteca" if afegint else "La biblioteca nova està a punt",
            body=f"S'han copiat {hi_ha} a «{desti}».\n\nPer canviar de biblioteca quan vulguis, fes servir «Canvia la "
                 "carpeta de música…», al menú principal.",
            default_response="queda", close_response="queda")
        d.add_response("queda", "Continua aquí")
        d.add_response("obre", "Obre l'altra" if afegint else "Obre la nova")

        def resposta(_d, r):
            if r == "obre" and (text := self.get_application().obre(desti)):
                self.avisa(text)
        d.connect("response", resposta)
        d.present(self)
        return False

    def creant_copia(self):
        return bool(self._copia) and not self._copia[1].is_set()

    def _pregunta_sortir(self):
        self.amplia()
        d = Adw.AlertDialog(heading="Encara s'estan copiant àlbums",
                            body="Si surts ara, es cancel·larà i es traurà el que s'havia copiat.",
                            default_response="espera", close_response="espera")
        d.add_response("espera", "Continua copiant")
        d.add_response("surt", "Cancel·la i surt")
        d.set_response_appearance("surt", Adw.ResponseAppearance.DESTRUCTIVE)

        def resposta(_d, r):
            if r == "surt":
                self._cancela_copia()
                self.surt()
        d.connect("response", resposta)
        d.present(self)

    # --- Esborrar àlbums ---
    def esborra_albums(self, albums):
        """Demana confirmació amb el detall del que anirà a la paperera."""
        pistes = self.pistes_de(albums)
        try:
            pla = esborra.prepara(self.carpeta, albums)
        except OSError as e:
            self.avisa(f"No es pot llegir la carpeta: {e.strerror}")
            return
        if not pla.camins:
            self.avisa("No es troben els fitxers. Actualitza la biblioteca (F5)")
            return
        un = len(albums) == 1
        quins = "de l'àlbum" if un else "d'aquests àlbums"
        cos = [f"{plural(pla.fitxers, 'fitxer anirà', 'fitxers aniran')} a la paperera "
               f"({GLib.format_size(pla.mida)})."]
        if pla.compartida:
            cos.append("A la mateixa carpeta hi ha altra música, que no es tocarà.")
        cos.append("Les notes, les estrelles, les etiquetes, les correccions i el recompte de reproduccions "
                   f"{quins} s'esborraran del tot: això no es pot desfer.")
        noms = etiqueta("\n".join(os.path.relpath(c, self.carpeta) for c in pla.camins), "caption", linies=0,
                        margin_top=8, margin_bottom=8, margin_start=10, margin_end=10)
        d = Adw.AlertDialog(
            heading=f"Vols esborrar «{albums[0].titol}»?" if un else
            f"Vols esborrar {plural(len(albums), 'àlbum', 'àlbums')}?",
            body="\n\n".join(cos), default_response="cancela", close_response="cancela",
            prefer_wide_layout=True,
            extra_child=Gtk.ScrolledWindow(child=noms, css_classes=["card"], propagate_natural_height=True,
                                           max_content_height=180, hscrollbar_policy=Gtk.PolicyType.NEVER))
        d.add_response("cancela", "Cancel·la")
        d.add_response("esborra", "Mou a la paperera")
        d.set_response_appearance("esborra", Adw.ResponseAppearance.DESTRUCTIVE)
        d.connect("response", lambda _d, r: self._esborra(albums, pistes, pla) if r == "esborra" else None)
        d.present(self)

    def _esborra(self, albums, pistes, pla):
        self.motor.treu({p.fitxer for p in pistes})
        if not self.motor.pista:
            self.exterior.set_reveal_bottom_bars(False)
        error = esborra.a_la_paperera(pla)
        # Si alguna cosa ha fallat, els àlbums que encara tenen àudio conserven totes les dades.
        fora = [a for a in albums if esborra.falten(a)]
        self.biblioteca.oblida(fora)
        treure = {id(a) for a in fora}
        self.colleccio.albums = [a for a in self.colleccio.albums if id(a) not in treure]
        self._triats -= {a.clau for a in fora}
        self._compta()
        if not self._triats:
            self.seleccio.set_active(False)
        self._desa_sessio()
        self.filtra()
        self._refresca_oberts()
        self.mpris.refresca()
        self.llistes.refresca()
        if self._avis:  # un «Desfés» anterior podria tornar a escriure dades del que s'ha esborrat
            self._avis.dismiss()
            self._avis = None
        if error:
            self.avisa(f"No s'ha pogut moure tot a la paperera: {error}")
        else:
            self.avisa(f"{plural(len(fora), 'àlbum mogut', 'àlbums moguts')} a la paperera")
        self.carrega()  # una càrrega en curs podria portar encara els àlbums esborrats
        self.actualitza()

    # --- Llistes d'escolta ---
    def llistes_canviades(self, missatge, desfes=None, refresca_pagina=True):
        self.llistes.refresca()
        pagina = self.navegacio.get_visible_page()
        if refresca_pagina and isinstance(pagina, PaginaLlista) and not pagina.refresca():
            self.navegacio.pop()

        def torna():
            desfes()
            self.llistes_canviades("Desfet")
        self._avisa_desfer(missatge, torna if desfes else None)

    def regles(self):
        """La cerca, els filtres i l'ordre actuals, per desar-los com a llista automàtica."""
        per_pistes = self.vistes.get_visible_child() is self.llista
        ordre, invers = self.llista.ordre if per_pistes else (self._ordre, self._invers)
        return {"text": " ".join(self.entrada.get_text().split()),
                "filtres": {c: sorted(v) for c, v in self.filtres.triats.items() if v},
                "vista": "pistes" if per_pistes else "albums", "ordre": ordre, "invers": invers}

    def aplica_regles(self, regles):
        """Posa a la biblioteca la cerca, els filtres i l'ordre d'una llista automàtica."""
        ordre, invers = regles.get("ordre"), bool(regles.get("invers"))
        self._aplicant = True  # cada pas demanaria filtrar; n'hi ha prou de fer-ho al final
        try:
            if regles.get("vista") == "pistes":
                self.vistes.set_visible_child_name("pistes")
                self.llista.posa_ordre(ordre, invers)
            else:
                self.vistes.set_visible_child_name("albums")
                if ordre in ORDRES_ALBUM:
                    self._posa_ordre(ordre, invers)
            self.cerca.set_search_mode(bool(regles.get("text")))
            self.entrada.set_text(regles.get("text", ""))
            self.filtres.posa_tots(regles.get("filtres", {}))
        finally:
            self._aplicant = False
        self.filtra()
        self.navegacio.pop_to_page(self.inici)

    def entrades(self, id_llista):
        regles = next((r for i, _, _, r in self.biblioteca.llistes() if i == id_llista), None)
        if regles:
            pistes = self.colleccio.pistes_regles(regles)
            return [Entrada(clau, text, p) for p, (clau, text) in zip(pistes, contingut(pistes))]
        per_clau = {p.clau: p for p in self.colleccio.pistes()}
        return [Entrada(clau, text, per_clau.get(clau))
                for clau, text in self.biblioteca.contingut_llista(id_llista)]

    def tria_llista(self, pistes):
        TriaLlista(self, pistes).present(self)

    def obre_llista(self, id_llista):
        self.navegacio.push(PaginaLlista(self, id_llista))

    def reprodueix_llista(self, id_llista):
        self.reprodueix_entrades(self.entrades(id_llista), 0)

    def reprodueix_entrades(self, entrades, posicio):
        """Sona a partir de la posició; les pistes que no es troben se salten."""
        cua = [e.pista for e in entrades if e.pista]
        index = sum(1 for e in entrades[:posicio] if e.pista)
        if index < len(cua):
            self.motor.reprodueix(cua, index)
        else:
            self.avisa("No hi ha cap pista per reproduir")

    def _llista_actual(self):
        if self.motor.pista and not self.get_visible_dialog():
            TriaLlista(self, [self.motor.pista]).present(self)

    def _llista_seleccio(self):
        if self.vistes.get_visible_child() is self.llista:
            pistes = self.llista.triades()
        else:
            albums = [a for a in ordena_albums(self.colleccio.albums, self._ordre, self._invers)
                      if a.clau in self._triats]
            pistes = self.pistes_de(albums)
        if pistes and not self.get_visible_dialog():
            TriaLlista(self, pistes).present(self)

    def _refresca_oberts(self):
        """Torna a pintar la fitxa oberta i la barra amb les dades actuals."""
        pagina = self.navegacio.get_visible_page()
        if isinstance(pagina, PaginaDisc):
            if album := self.colleccio.troba(pagina.album.clau):
                pagina.posa(album)
            else:
                self.navegacio.pop()
        elif isinstance(pagina, PaginaLlista):
            pagina.refresca()
        elif isinstance(pagina, PaginaColleccio):
            self._refresca_colleccio(pagina)
        if self.motor.pista:
            self._mostra_pista()
            self.mpris.refresca()
        self._marca()

    def _edita(self):
        pagina = self.navegacio.get_visible_page()
        if self.get_visible_dialog():
            return
        if isinstance(pagina, PaginaDisc):
            pagina.edita()
        elif pagina is not self.inici:
            return
        elif self.vistes.get_visible_child() is self.llista:
            if self.llista.quantes:
                EditorPistes(self, self.llista.triades()).present(self)
        elif self._triats:
            EditorAlbums(self, [a for a in self.colleccio.albums if a.clau in self._triats]).present(self)

    def _nota_actual(self):
        if self.motor.pista and not self.get_visible_dialog():
            EditorNota(self, "pista", self.motor.pista).present(self)

    def _nota_seleccio(self):
        if self.llista.quantes == 1 and not self.get_visible_dialog():
            EditorNota(self, "pista", self.llista.triades()[0]).present(self)

    def _estat_edicio(self):
        a_la_llista = self.vistes.get_visible_child() is self.llista
        a_les_llistes = self.vistes.get_visible_child() is self.llistes
        a_la_graella = not a_la_llista and not a_les_llistes
        self.boto_edita.set_visible(a_la_llista)
        self.boto_llista.set_visible(a_la_llista)
        self.lookup_action("llista-seleccio").set_enabled(
            self.llista.quantes > 0 if a_la_llista else a_la_graella and bool(self._triats))
        self.lupa.set_visible(not a_les_llistes)
        self.cerca.set_visible(not a_les_llistes)
        # N'hi ha prou d'escriure per cercar.
        self.cerca.set_key_capture_widget(None if a_les_llistes else self.vista_inici)
        self.filtres.set_visible(not a_les_llistes)
        self.boto_nota.set_visible(a_la_llista)
        self.lookup_action("nota-seleccio").set_enabled(a_la_llista and self.llista.quantes == 1)
        self.seleccio.set_visible(a_la_graella)
        self.boto_ordre.set_visible(a_la_graella)
        self.vista_inici.set_reveal_bottom_bars(a_la_graella and self.seleccio.get_active())
        self._estat_accio()

    def _estat_accio(self):
        al_disc = isinstance(self.navegacio.get_visible_page(), PaginaDisc)
        a_la_llista = self.vistes.get_visible_child() is self.llista
        self.lookup_action("edita").set_enabled(
            al_disc or (self.llista.quantes > 0 if a_la_llista else
                        self.vistes.get_visible_child() is not self.llistes and bool(self._triats)))

    def _canvi_pagina(self):
        pagina = self.navegacio.get_visible_page()
        if isinstance(pagina, PaginaColleccio):
            # Mentre era a sota, els discos poden haver canviat. Més tard: ara encara s'hi està navegant.
            GLib.idle_add(lambda: self._refresca_colleccio(pagina)
                          if self.navegacio.get_visible_page() is pagina else None)
        self._estat_accio()
        self._marca()

    def _pagina_tancada(self, _navegacio, pagina):
        """Allibera la pàgina quan s'acaba l'animació de sortida."""
        if not pagina.get_mapped():
            GLib.idle_add(pagina.allibera)
            return

        def fora(_p):
            pagina.disconnect(senyal)
            GLib.idle_add(pagina.allibera)
        senyal = pagina.connect("unmap", fora)

    # Selecció d'àlbums a la graella
    def _mode_seleccio(self):
        if not self.seleccio.get_active():
            self._triats.clear()
            self._ancora = None
            self._amb_tecles = False
        self._compta()

    def _activa_album(self, album):
        if not self.seleccio.get_active():
            if isinstance(album, Grup):
                self.obre_colleccio(album.titol)
            else:
                self.obre_album(album)
        elif self._amb_tecles and not self._es_triat(album):
            self.seleccio.set_active(False)  # un clic fora de la selecció la treu
        else:
            self._commuta_album(album)

    def _selecciona_amb_tecles(self):
        if not self.seleccio.get_active():
            self._amb_tecles = True
            self.seleccio.set_active(True)

    @staticmethod
    def _claus(elements):
        """Les claus dels àlbums. D'una col·lecció, només els que passen la cerca i els filtres."""
        return {a.clau for x in elements for a in x.membres}

    def _es_triat(self, element):
        return self._claus([element]) <= self._triats

    def _commuta_album(self, album):
        claus = self._claus([album])
        self._triats = self._triats - claus if claus <= self._triats else self._triats | claus
        self._ancora = album.clau
        self._compta()

    def _clic_seleccio(self, album, ctrl, maj):
        """Ctrl+clic: marca o desmarca. Maj+clic: tria l'interval; amb Ctrl, l'afegeix al que hi ha."""
        self._selecciona_amb_tecles()
        # El focus surt de la cerca: si no, Ctrl+A i Esc hi anirien a parar.
        for caixa, a in self._cel_les.items():
            if a is album:
                caixa.get_parent().grab_focus()
                break
        if not maj:
            self._commuta_album(album)
            return
        claus = [a.clau for a in self.model_albums.dades]
        if self._ancora not in claus:
            self._ancora = album.clau
        tram = interval(claus, self._ancora, album.clau)
        tram = self._claus(x for x in self.model_albums.dades if x.clau in tram)
        self._triats = self._triats | tram if ctrl else tram
        self._compta()

    def _tecla_seleccio(self, _c, tecla, _codi, estat):
        """Ctrl+A tria tots els àlbums que es veuen i Esc surt de la selecció."""
        focus = self.get_focus()
        if (self.navegacio.get_visible_page() is not self.inici or self.get_visible_dialog()
                or self.vistes.get_visible_child_name() != "albums"
                or isinstance(focus, Gtk.Editable) or focus and focus.get_ancestor(Gtk.Popover)):
            return False
        mods = estat & Gtk.accelerator_get_default_mod_mask()
        if tecla == Gdk.KEY_Escape and not mods and self.seleccio.get_active():
            self.seleccio.set_active(False)
            return True
        if Gdk.keyval_to_lower(tecla) == Gdk.KEY_a and mods == Gdk.ModifierType.CONTROL_MASK \
                and self.model_albums.dades:
            self._selecciona_amb_tecles()
            self._triats |= self._claus(self.model_albums.dades)
            self._compta()
            return True
        return False

    def _opcions_album(self, album):
        """Si l'àlbum és un dels seleccionats, el menú val per a tots."""
        if not self._es_triat(album):
            return opcions_albums(self, album.membres, album.titol if isinstance(album, Grup) else "")
        albums = ordena_albums(self.colleccio.albums, self._ordre, self._invers)
        return opcions_albums(self, [a for a in albums if a.clau in self._triats])

    def _tria_tots(self):
        """Selecciona tots els àlbums que es veuen amb la cerca i els filtres actuals."""
        visibles = self._claus(self.model_albums.dades)
        self._triats = self._triats - visibles if visibles <= self._triats else self._triats | visibles
        self._compta()

    def _pinta_triat(self, caixa, album):
        (caixa.add_css_class if self._es_triat(album) else caixa.remove_css_class)("triat")

    def _compta(self):
        for caixa, album in self._cel_les.items():
            self._pinta_triat(caixa, album)
        self.recompte.set_label(plural(len(self._triats), "àlbum seleccionat", "àlbums seleccionats"))
        self._estat_edicio()

    def filtra_per(self, camp, valor, album):
        """Torna a la graella amb només aquest filtre. Si l'àlbum no hi sortiria, es passa a «Tot»."""
        self.entrada.set_text("")
        self.vistes.set_visible_child_name("albums")
        ambit = {"ambit": self.filtres.triats["ambit"]}
        self.filtres.posa_tots({camp: [valor], **(ambit if compleix(album, ambit) else {})})
        self.navegacio.pop_to_page(self.inici)

    def _obre_cerca(self):
        self.navegacio.pop_to_page(self.inici)
        if self.vistes.get_visible_child() is self.llistes:
            self.vistes.set_visible_child_name("pistes")
        self.cerca.set_search_mode(True)
        self.entrada.grab_focus()

    # --- Navegació i reproducció ---
    def obre_album(self, album):
        self.navegacio.push(PaginaDisc(self, album))

    def mostra_album_actual(self):
        p, pagina = self.motor.pista, self.navegacio.get_visible_page()
        if not p or (isinstance(pagina, PaginaDisc) and pagina.album.clau == p.album.clau):
            return
        self.navegacio.pop_to_page(self.inici)
        if album := self.colleccio.troba(p.album.clau):
            self.obre_album(album)

    def _canvi_pista(self, motor):
        self._per_reprendre = False
        self.escolta.pista(motor.pista)
        self._desa_sessio()
        self._mostra_pista()
        self.exterior.set_reveal_bottom_bars(True)
        self._marca()

    def _mostra_pista(self):
        self.barra.mostra(self.motor.pista)
        if self.miniatura:
            self.miniatura.mostra(self.motor.pista)

    def _canvi_posicio(self, motor, posicio, _durada):
        p = motor.pista
        if not p or not self.escolta.avanca(p, posicio):
            return
        try:
            p.album.vegades = self.biblioteca.suma_reproduccio(p.album.clau)
        except sqlite3.Error as e:
            log.warning("No s'ha pogut comptar la reproducció: %s", e)
            return
        self._desa_sessio()  # que no es torni a comptar si el programa es tanca malament
        tocats = self.colleccio.posa_reproduccions(p.album.clau, p.album.vegades)
        if not self.colleccio.completa:
            self.carrega()  # la càrrega en curs pot haver llegit el recompte d'abans
        self.filtra(tocats)
        pagina = self.navegacio.get_visible_page()
        if isinstance(pagina, PaginaDisc) and pagina.album.clau == p.album.clau:
            pagina.album.vegades = p.album.vegades
            pagina.mostra_reproduccions()
        elif isinstance(pagina, PaginaColleccio):
            pagina.refresca()

    def _canvi_estat(self, motor):
        self._marca()
        if motor.estat == ATURAT:
            self.escolta.atura()
        if motor.estat == PAUSA:
            self._desa_sessio()

    # Continuar on es va deixar
    def _desa_sessio(self):
        """Desa la cua (només si ha canviat), la pista i el punt on és."""
        m = self.motor
        if self._per_reprendre:
            return
        sona = m.pista is not None and m.estat != ATURAT
        try:
            claus = [p.clau for p in m.cua] if sona else []
            if claus != self._cua_desada:
                self.biblioteca.desa_config("cua", json.dumps(claus))
                self._cua_desada = claus
            self.biblioteca.desa_config("escolta", json.dumps(self.escolta.estat()))
            self.biblioteca.desa_config("sona", json.dumps([m.index, m.posicio()] if sona else None))
        except sqlite3.Error as e:
            log.warning("No s'ha pogut desar el que sona: %s", e)

    def _repren(self):
        self._per_reprendre = False
        claus = json.loads(self.biblioteca.config("cua", "[]"))
        sona = json.loads(self.biblioteca.config("sona", "null"))
        escolta = json.loads(self.biblioteca.config("escolta", "[0, false]"))
        if not sona or not 0 <= sona[0] < len(claus):
            return
        per_clau = {p.clau: p for p in self.colleccio.pistes()}
        actual = per_clau.get(claus[sona[0]])
        if actual and os.path.isfile(actual.fitxer):
            abans = sum(c in per_clau for c in claus[:sona[0]])
            self.motor.prepara([per_clau[c] for c in claus if c in per_clau], abans, sona[1])
            self.escolta.recupera(escolta)  # continua la d'abans: el disc no es compta dos cops

    def _marca(self):
        self.llista.marca()
        pagina = self.navegacio.get_visible_page()
        if isinstance(pagina, (PaginaDisc, PaginaLlista)):
            pagina.marca()

    def obre_fitxer(self, cami):
        Gtk.FileLauncher(file=Gio.File.new_for_path(cami)).launch(self, None, self._obert)

    def _obert(self, llancador, resultat):
        try:
            llancador.launch_finish(resultat)
        except GLib.Error as e:
            if not e.matches(Gtk.dialog_error_quark(), Gtk.DialogError.DISMISSED):
                self.avisa(f"No es pot obrir: {e.message}")

    def avisa(self, text):
        if self.miniatura and self.miniatura.get_visible():
            self.miniatura.avisa(text)
            return
        self.avisos.add_toast(Adw.Toast(title=GLib.markup_escape_text(text), timeout=5))

    def _ajuda(self, dialeg):
        if not self.get_visible_dialog():
            dialeg().present(self)

    def _posa_mida(self):
        try:
            amplada, alcada = map(int, self.biblioteca.config("mida", "").split("x"))
        except ValueError:
            pass  # primera vegada
        else:
            self.set_default_size(amplada, alcada)
        if self.biblioteca.config("maximitzada") == "1":
            self.maximize()

    def _desa_mida(self):
        self.biblioteca.desa_config("mida", "{}x{}".format(*self.get_default_size()))
        self.biblioteca.desa_config("maximitzada", int(self.is_maximized()))

    # --- Miniatura i tancament ---
    def miniaturitza(self):
        self._desa_mida()  # amagada, ja no se sabria si estava maximitzada
        if not self.miniatura:
            self.miniatura = Miniatura(self)
            self.miniatura.mostra(self.motor.pista)
        if self.biblioteca.config("avis_miniatura") != "1":
            self.miniatura.avisa("Continua sonant en miniatura. Per sortir, Ctrl+Q")
            self.biblioteca.desa_config("avis_miniatura", 1)
        self.miniatura.present()
        self.set_visible(False)

    def amplia(self):
        """Torna a la finestra gran, si estava en miniatura, i la porta al davant."""
        self.present()
        if self.miniatura:
            self.miniatura.set_visible(False)

    def surt(self):
        """Tanca de debò, sense passar per la miniatura."""
        self._sortint = True
        self.close()
        self._sortint = False  # si hi havia un diàleg obert, només s'ha tancat el diàleg

    def _en_tancar(self, *_):
        # Amb un diàleg obert no s'arriba aquí: libadwaita tanca primer el diàleg.
        if self.motor.pista and not self._sortint:
            self.miniaturitza()
            return True
        if self.creant_copia():
            self._pregunta_sortir()
            return True
        self._tanca()
        return False

    def _tanca(self):
        self._desa_sessio()  # abans d'aturar, que és quan encara se sap el punt
        self._tancant = True
        if self._copia:  # cancel·lada: s'espera que acabi de treure el que havia copiat
            self._copia[0].join(20)
        self.motor.atura()
        self.mpris.tanca()
        self.caratules.tanca()
        self.biblioteca.desa_config("volum", self.barra.volum.get_value())
        self.biblioteca.desa_config("vista", self.vistes.get_visible_child_name())
        if self.get_visible():
            self._desa_mida()
        if self.miniatura:
            self.miniatura.destroy()
        # En tancar l'última connexió, SQLite ho deixa tot en un sol fitxer.
        self.biblioteca.tanca()


class Aplicacio(Adw.Application):
    def __init__(self, id_app="cat.reproductor.Musica"):
        super().__init__(application_id=id_app)

    def do_startup(self):
        Adw.Application.do_startup(self)
        css = Gtk.CssProvider()
        css.load_from_path(__file__.replace("finestra.py", "estil.css"))
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    def do_activate(self):
        for finestra in self.get_windows():
            if isinstance(finestra, Finestra):
                finestra.amplia()
                return
        if finestra := self.get_active_window():
            finestra.present()
            return
        carpeta, error = rutes.carpeta_desada(), None
        if carpeta and rutes.te_dades(carpeta):
            error = self.obre(carpeta)
            if not error:
                return
        Benvinguda(self, carpeta, error).present()

    def obre(self, carpeta):
        """Obre la biblioteca d'aquesta carpeta, i la crea si cal, en lloc de la que hi hagi oberta.

        Retorna el text de l'error, si n'hi ha; aleshores no canvia res.
        """
        if any(isinstance(f, Finestra) and f.creant_copia() for f in self.get_windows()):
            return "Encara s'estan copiant àlbums. Espera que acabi o cancel·la-ho abans de canviar"
        try:
            rutes.prepara(carpeta)
            biblioteca = Biblioteca(carpeta)
            rutes.recorda_carpeta(carpeta)
        except (OSError, sqlite3.Error) as e:
            log.warning("No es pot obrir %s: %s", carpeta, e)
            return f"No es pot llegir i escriure a «{carpeta}»: {getattr(e, 'strerror', None) or e}"
        self.hold()  # sense cap finestra, l'aplicació es tancaria
        for f in self.get_windows():
            if isinstance(f, Finestra):
                f.surt()
            elif not isinstance(f, Miniatura):  # la miniatura se'n va amb la seva finestra
                f.close()
        Finestra(self, biblioteca).present()
        self.release()
        return None
