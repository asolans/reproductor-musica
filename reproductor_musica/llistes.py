"""Llistes d'escolta fetes a mà."""
from gi.repository import Adw, Gdk, GLib, GObject, Gtk

from .categories import descriu_regles
from .ginys import Imatge, boto, desmunta, etiqueta, plural, temps
from .menus import menu_contextual, opcions_pistes
from .models import Model
from .motor import ATURAT
from .text import clau_ordre, normalitza


ICONA_AUTO = "view-refresh-symbolic"


class Entrada:
    """Una posició de la llista. La mateixa pista hi pot sortir més d'un cop."""

    def __init__(self, clau, descripcio, pista=None):
        self.clau, self.descripcio, self.pista = clau, descripcio, pista


def descriu(p):
    """Text que es desa amb la pista, per reconèixer-la si algun dia el fitxer no hi és."""
    nom = f"{p.obra}: {p.nom}" if p.obra else p.nom
    return " · ".join(x for x in (nom, p.compositor, p.album.titol) if x)


def contingut(pistes):
    return [(p.clau, descriu(p)) for p in pistes]


def mou(elements, quins, desti):
    """Porta els elements de les posicions «quins» just abans de la posició «desti»."""
    quins = set(quins)
    abans = [e for i, e in enumerate(elements) if i < desti and i not in quins]
    despres = [e for i, e in enumerate(elements) if i >= desti and i not in quins]
    return abans + [e for i, e in enumerate(elements) if i in quins] + despres


def ordenades(finestra):
    return sorted(finestra.biblioteca.llistes(), key=lambda x: clau_ordre(x[1]))


def nom_valid(finestra, nom, excepte=None):
    return bool(normalitza(nom)) and all(
        normalitza(n) != normalitza(nom) for i, n, *_ in finestra.biblioteca.llistes() if i != excepte)


class TriaLlista(Adw.Dialog):
    """Afegeix pistes a una llista existent o nova, o desa unes regles com a llista automàtica."""

    def __init__(self, finestra, pistes, regles=None):
        super().__init__(title="Llista automàtica" if regles else "Afegeix a una llista" if pistes
                         else "Llista nova", content_width=440)
        self.finestra, self.pistes, self.regles = finestra, pistes, regles
        pagina = Adw.PreferencesPage()
        nova = Adw.PreferencesGroup(
            description=GLib.markup_escape_text(descriu_regles(regles)) if regles
            else plural(len(pistes), "pista", "pistes") if pistes else "")
        self.nom = Adw.EntryRow(title="Nom de la llista nova")
        self.crea = Gtk.Button(label="Crea", valign=Gtk.Align.CENTER, sensitive=False)
        self.crea.add_css_class("suggested-action")
        self.crea.connect("clicked", lambda *_: self._crea())
        self.nom.connect("changed", lambda *_: self.crea.set_sensitive(
            nom_valid(finestra, self.nom.get_text())))
        self.nom.connect("entry-activated", lambda *_: self._crea())
        self.nom.add_suffix(self.crea)
        nova.add(self.nom)
        pagina.add(nova)
        llistes = [x for x in ordenades(finestra) if bool(x[3]) == bool(regles)]
        if (pistes or regles) and llistes:
            g = Adw.PreferencesGroup(title="O substitueix els filtres d'una altra" if regles
                                     else "Les teves llistes")
            for id_llista, nom, n, velles in llistes:
                fila = Adw.ActionRow(title=nom, use_markup=False, activatable=True,
                                     subtitle=descriu_regles(velles) if velles
                                     else plural(n, "pista", "pistes"))
                fila.add_suffix(Gtk.Image(icon_name="document-save-symbolic" if regles else "list-add-symbolic"))
                fila.connect("activated", lambda _f, i=id_llista, x=nom, r=velles:
                             self._substitueix(i, x, r) if regles else self._afegeix(i, x))
                g.add(fila)
            pagina.add(g)
        vista = Adw.ToolbarView(content=pagina)
        vista.add_top_bar(Adw.HeaderBar())
        self.set_child(vista)
        self.connect("closed", lambda d: GLib.idle_add(desmunta, d))

    def _crea(self):
        nom = " ".join(self.nom.get_text().split())
        if not nom_valid(self.finestra, nom):
            return
        b = self.finestra.biblioteca  # «Desfés» es pot prémer quan el diàleg ja s'ha alliberat
        id_llista = b.crea_llista(nom, contingut(self.pistes), regles=self.regles)
        self.close()
        self.finestra.llistes_canviades(f"Llista «{nom}» creada", lambda: b.esborra_llista(id_llista))

    def _substitueix(self, id_llista, nom, velles):
        b = self.finestra.biblioteca
        b.desa_regles(id_llista, self.regles)
        self.close()
        self.finestra.llistes_canviades(f"Filtres de «{nom}» canviats",
                                        lambda: b.desa_regles(id_llista, velles))

    def _afegeix(self, id_llista, nom):
        b = self.finestra.biblioteca
        abans = b.contingut_llista(id_llista)
        b.desa_contingut(id_llista, abans + contingut(self.pistes))
        self.close()
        self.finestra.llistes_canviades(
            f"{plural(len(self.pistes), 'pista afegida', 'pistes afegides')} a «{nom}»",
            lambda: b.desa_contingut(id_llista, abans))


class Llistes(Gtk.ScrolledWindow):
    """Pestanya amb totes les llistes."""

    def __init__(self, finestra):
        super().__init__(hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.finestra = finestra
        self.pila = Gtk.Stack()
        self.buit = Adw.StatusPage(
            icon_name="view-list-ordered-symbolic", title="Encara no hi ha cap llista",
            description="Crea'n una aquí, afegeix-hi música des d'un disc o des de «Pistes», "
                        "o posa filtres i prem «Desa com a llista»")
        b = Gtk.Button(label="Llista nova", halign=Gtk.Align.CENTER)
        b.add_css_class("pill")
        b.connect("clicked", lambda *_: self.nova())
        self.buit.set_child(b)
        self.caixa = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18, margin_top=18,
                             margin_bottom=24, margin_start=24, margin_end=24)
        b = Gtk.Button(child=Adw.ButtonContent(icon_name="list-add-symbolic", label="Llista nova"),
                       halign=Gtk.Align.END)
        b.connect("clicked", lambda *_: self.nova())
        self.caixa.append(b)
        self.files = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        self.files.add_css_class("boxed-list")
        self.files.connect("row-activated", lambda _l, f: finestra.obre_llista(f.id_llista))
        self.caixa.append(self.files)
        self.pila.add_named(self.buit, "buit")
        self.pila.add_named(Adw.Clamp(child=self.caixa, maximum_size=700), "llistes")
        self.set_child(self.pila)
        self.refresca()

    def nova(self):
        TriaLlista(self.finestra, []).present(self.finestra)

    def refresca(self):
        self.files.remove_all()
        llistes = ordenades(self.finestra)
        for id_llista, nom, n, regles in llistes:
            fila = Adw.ActionRow(title=nom, use_markup=False, activatable=True,
                                 subtitle=f"Automàtica · {descriu_regles(regles)}" if regles
                                 else plural(n, "pista", "pistes"))
            fila.id_llista = id_llista
            fila.add_prefix(Gtk.Image(icon_name=ICONA_AUTO if regles else "view-list-ordered-symbolic"))
            fila.add_suffix(boto("media-playback-start-symbolic", "Reprodueix",
                                 lambda i=id_llista: self.finestra.reprodueix_llista(i), "flat"))
            fila.add_suffix(Gtk.Image(icon_name="go-next-symbolic"))
            self.files.append(fila)
        self.pila.set_visible_child_name("llistes" if llistes else "buit")


class PaginaLlista(Adw.NavigationPage):
    """Contingut d'una llista. Les fetes a mà es poden ordenar i retallar; les automàtiques, no."""

    def __init__(self, finestra, id_llista):
        super().__init__(title="Llista")
        self.finestra, self.id_llista = finestra, id_llista
        self.model = Model()
        self.seleccio = Gtk.MultiSelection(model=self.model)
        self._vives = {}  # fila visible -> entrada
        self._creades = []  # (fila, controladors), per alliberar-les en tancar
        self.vista = Gtk.ListView(model=self.seleccio, factory=self._fabrica())
        self.vista.add_css_class("llista-escolta")
        self.vista.connect("activate", lambda _v, i: self.reprodueix(i))
        tecles = Gtk.ShortcutController()
        for tecla, funcio in (("Delete", self.treu), ("<Alt>Up", lambda: self._desplaca(-1)),
                              ("<Alt>Down", lambda: self._desplaca(1))):
            tecles.add_shortcut(Gtk.Shortcut.new(
                Gtk.ShortcutTrigger.parse_string(tecla),
                Gtk.CallbackAction.new(lambda *_, f=funcio: f() or True)))
        self.vista.add_controller(tecles)
        menu_contextual(self.vista, self._vives.get, self._opcions)

        capcalera = Adw.HeaderBar()
        capcalera.pack_start(boto("media-playback-start-symbolic", "Reprodueix la llista",
                                  lambda: self.reprodueix(0)))
        capcalera.pack_end(boto("user-trash-symbolic", "Esborra la llista", self._esborra))
        capcalera.pack_end(boto("document-edit-symbolic", "Canvia el nom", self._reanomena))
        self.boto_treu = boto("list-remove-symbolic", "Treu de la llista la selecció (Supr)", self.treu)
        capcalera.pack_end(self.boto_treu)
        capcalera.pack_end(boto("list-add-symbolic", "Afegeix la selecció, o tota la llista, a una altra llista",
                                self._copia))
        self.boto_filtres = boto("system-search-symbolic", "Obre aquests filtres a la biblioteca per canviar-los",
                                 lambda: finestra.aplica_regles(self.regles))
        capcalera.pack_end(self.boto_filtres)
        self.titol = Adw.WindowTitle()
        capcalera.set_title_widget(self.titol)
        self.pila = Gtk.Stack()
        self.pila.add_named(Gtk.ScrolledWindow(
            child=Adw.ClampScrollable(child=self.vista, maximum_size=900),
            hscrollbar_policy=Gtk.PolicyType.NEVER), "pistes")
        self.buit = Adw.StatusPage(icon_name="view-list-ordered-symbolic", title="La llista és buida")
        self.pila.add_named(self.buit, "buit")
        vista = Adw.ToolbarView(content=self.pila)
        vista.add_top_bar(capcalera)
        self.set_child(vista)
        self.seleccio.connect("selection-changed", lambda *_: self._estat())
        self.refresca()

    def allibera(self):
        self.vista.set_model(None)  # abans, perquè les files es deslliguin amb la pàgina sencera
        for fila, *controls in self._creades:  # els controladors retenen la fila, i ella la pàgina
            for c in controls:
                fila.remove_controller(c)
            fila.__dict__.clear()
        desmunta(self)

    def refresca(self):
        """Torna a llegir la llista. Retorna False si ja no existeix."""
        dades = next((x for x in self.finestra.biblioteca.llistes() if x[0] == self.id_llista), None)
        if dades is None:
            return False
        _, self.nom, _, self.regles = dades
        self.boto_treu.set_visible(not self.regles)
        self.boto_filtres.set_visible(bool(self.regles))
        self.buit.set_description("Ara no hi ha cap pista que compleixi els filtres" if self.regles
                                  else "Afegeix-hi música des d'un disc o des de «Pistes»")
        self._mostra(self.finestra.entrades(self.id_llista))
        return True

    def _mostra(self, entrades):
        self.model.posa(entrades)
        total = temps(sum(e.pista.durada_ns for e in entrades if e.pista))
        falten = sum(e.pista is None for e in entrades) if self.finestra.colleccio.completa else 0
        self.set_title(self.nom)
        self.titol.set_title(self.nom)
        self.titol.set_subtitle(" · ".join([plural(len(entrades), "pista", "pistes"), total]
                                           + ([f"{falten} no es troben"] if falten else [])
                                           + ([descriu_regles(self.regles)] if self.regles else [])))
        self.pila.set_visible_child_name("pistes" if entrades else "buit")
        self._estat()

    def _estat(self):
        self.boto_treu.set_sensitive(self.seleccio.get_selection().get_size() > 0)

    def _posicions(self):
        s = self.seleccio.get_selection()
        return [s.get_nth(i) for i in range(s.get_size())]

    # --- Files ---
    def _fabrica(self):
        f = Gtk.SignalListItemFactory()

        def prepara(_f, item):
            fila = Gtk.Box(spacing=12, margin_top=6, margin_bottom=6)
            fila.imatge = Imatge(self.finestra.caratules, 40, "caratula-petita")
            fila.imatge.set_valign(Gtk.Align.CENTER)
            textos = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True, valign=Gtk.Align.CENTER)
            fila.titol = etiqueta("", "pista-titol")
            fila.detall = etiqueta("", "dim-label", "caption")
            textos.append(fila.titol)
            textos.append(fila.detall)
            fila.durada = Gtk.Label(css_classes=["dim-label", "numeric"])
            fila.nansa = Gtk.Image(icon_name="list-drag-handle-symbolic", css_classes=["dim-label"])
            for w in (fila.imatge, textos, fila.durada, fila.nansa):
                fila.append(w)
            fila.item = item
            origen = Gtk.DragSource(actions=Gdk.DragAction.MOVE)
            origen.connect("prepare", self._comenca_arrossega, fila)
            fila.add_controller(origen)
            desti = Gtk.DropTarget.new(GObject.TYPE_INT, Gdk.DragAction.MOVE)
            desti.connect("motion", self._passa, fila)
            desti.connect("leave", lambda _d: self._linia(fila, None))
            desti.connect("drop", self._deixa, fila)
            fila.add_controller(desti)
            self._creades.append((fila, origen, desti))
            item.set_child(fila)

        def lliga(_f, item):
            fila, e = item.get_child(), item.get_item().dada
            p = e.pista
            fila.imatge.posa(p.album if p else None)
            fila.titol.set_label((f"{p.obra}: {p.nom}" if p.obra else p.nom) if p else e.descripcio)
            fila.detall.set_label(" · ".join(x for x in (p.compositor, p.album.titol) if x) if p
                                  else "No es troba el fitxer")
            fila.durada.set_label(temps(p.durada_ns) if p else "")
            fila.nansa.set_visible(not self.regles)
            fila.set_opacity(1 if p else .5)
            fila.set_tooltip_text(e.descripcio)
            self._vives[fila] = e
            self._pinta(fila, e)

        def deslliga(_f, item):
            item.get_child().imatge.posa(None)
            self._vives.pop(item.get_child(), None)

        f.connect("setup", prepara)
        f.connect("bind", lliga)
        f.connect("unbind", deslliga)
        return f

    def _pinta(self, fila, e):
        m = self.finestra.motor
        sona = m.pista is not None and m.estat != ATURAT and e.clau == m.pista.clau
        (fila.add_css_class if sona else fila.remove_css_class)("sona")

    def marca(self):
        for fila, e in self._vives.items():
            self._pinta(fila, e)

    # --- Arrossegar ---
    def _comenca_arrossega(self, _o, _x, _y, fila):
        if self.regles:
            return None
        i = fila.item.get_position()
        if not self.seleccio.is_selected(i):
            self.seleccio.select_item(i, True)
        return Gdk.ContentProvider.new_for_value(GObject.Value(GObject.TYPE_INT, self.id_llista))

    def _linia(self, fila, on):
        for classe in ("deixa-abans", "deixa-despres"):
            (fila.add_css_class if classe == on else fila.remove_css_class)(classe)

    def _passa(self, _d, _x, y, fila):
        self._linia(fila, "deixa-despres" if y > fila.get_height() / 2 else "deixa-abans")
        return Gdk.DragAction.MOVE

    def _deixa(self, _d, valor, _x, y, fila):
        self._linia(fila, None)
        if valor != self.id_llista:
            return False
        self.porta(fila.item.get_position() + (y > fila.get_height() / 2))
        return True

    # --- Canvis ---
    def porta(self, desti):
        """Mou la selecció just abans de la posició «desti»."""
        quins = self._posicions()
        if quins:
            elegides = {id(self.model.dades[i]) for i in quins}
            self._canvia(mou(self.model.dades, quins, desti), None, elegides)

    def _desplaca(self, pas):
        if quins := self._posicions():
            self.porta(max(0, quins[0] - 1) if pas < 0 else min(len(self.model.dades), quins[-1] + 2))

    def treu(self):
        if quins := set(self._posicions()):
            self._canvia([e for i, e in enumerate(self.model.dades) if i not in quins],
                         plural(len(quins), "pista treta", "pistes tretes") + " de la llista")

    def _canvia(self, entrades, missatge, elegides=()):
        if self.regles or entrades == self.model.dades:
            return
        b, id_llista = self.finestra.biblioteca, self.id_llista
        abans = b.contingut_llista(id_llista)
        b.desa_contingut(id_llista, [(e.clau, e.descripcio) for e in entrades])
        self._mostra(entrades)
        for i, e in enumerate(entrades) if elegides else ():
            if id(e) in elegides:
                self.seleccio.select_item(i, False)
        if missatge:
            self.finestra.llistes_canviades(missatge, lambda: b.desa_contingut(id_llista, abans),
                                            refresca_pagina=False)

    def _reanomena(self):
        entrada = Gtk.Entry(text=self.nom, activates_default=True)
        d = Adw.AlertDialog(heading="Nom de la llista", extra_child=entrada, default_response="desa",
                            close_response="cancela")
        d.add_response("cancela", "Cancel·la")
        d.add_response("desa", "Desa")
        d.set_response_appearance("desa", Adw.ResponseAppearance.SUGGESTED)
        entrada.connect("changed", lambda *_: d.set_response_enabled(
            "desa", nom_valid(self.finestra, entrada.get_text(), self.id_llista)))
        d.connect("response", lambda _d, r: self.posa_nom(entrada.get_text()) if r == "desa" else None)
        d.present(self.finestra)

    def posa_nom(self, nom):
        abans, b, id_llista = self.nom, self.finestra.biblioteca, self.id_llista
        b.reanomena_llista(id_llista, " ".join(nom.split()))
        self.finestra.llistes_canviades("Nom canviat", lambda: b.reanomena_llista(id_llista, abans))

    def _esborra(self):
        b, nom, id_llista = self.finestra.biblioteca, self.nom, self.id_llista
        abans = b.contingut_llista(id_llista)
        regles = self.regles
        b.esborra_llista(id_llista)
        self.finestra.llistes_canviades(f"Llista «{nom}» esborrada",
                                        lambda: b.crea_llista(nom, abans, id_llista, regles))

    def _copia(self):
        triades = [self.model.dades[i] for i in self._posicions()] or self.model.dades
        if pistes := [e.pista for e in triades if e.pista]:
            TriaLlista(self.finestra, pistes).present(self.finestra)

    def _opcions(self, entrada):
        i = next(i for i, e in enumerate(self.model.dades) if e is entrada)
        if not self.seleccio.is_selected(i):
            self.seleccio.select_item(i, True)
        triades = [self.model.dades[k].pista for k in self._posicions()]
        pistes = [p for p in triades if p]
        opcions = opcions_pistes(self.finestra, pistes, lambda: self.reprodueix(i)) if pistes else []
        if not self.regles:
            opcions.append(("Treu de la llista", self.treu))
        return opcions

    def reprodueix(self, posicio):
        self.finestra.reprodueix_entrades(self.model.dades, posicio)
