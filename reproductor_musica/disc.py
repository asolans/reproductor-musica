"""Fitxa d'un àlbum: dades, caràtula i pistes agrupades per disc i obra."""
import time

from gi.repository import Adw, Gtk

from .categories import CATEGORIES, valors
from .editor import EditorAlbums, EditorNota, EditorPistes
from .ginys import NOTA, Estrelles, Imatge, boto, desmunta, etiqueta, plural, temps
from .llistes import TriaLlista
from .menus import menu_contextual, opcions_pistes
from .motor import ATURAT


class PaginaDisc(Adw.NavigationPage):
    def __init__(self, finestra, album):
        super().__init__(title=album.titol)
        self.finestra = finestra
        self.cos = Gtk.Box()
        self.seleccio = Gtk.ToggleButton(icon_name="selection-mode-symbolic",
                                         tooltip_text="Selecciona pistes per editar-les")
        self.seleccio.connect("toggled", lambda *_: self._mode_seleccio())
        capcalera = Adw.HeaderBar()
        capcalera.pack_end(boto("document-edit-symbolic", "Edita l'àlbum (Ctrl+E)", self.edita))
        capcalera.pack_end(self.seleccio)

        self.recompte = etiqueta("", hexpand=True)
        self.boto_edita = Gtk.Button(label="Edita")
        self.boto_edita.add_css_class("suggested-action")
        self.boto_edita.connect("clicked", lambda *_: self.edita())
        totes = Gtk.Button(label="Totes")
        totes.connect("clicked", lambda *_: self._marca_totes())
        peu = Gtk.Box(spacing=10, margin_top=8, margin_bottom=8, margin_start=16, margin_end=16)
        self.boto_llista = Gtk.Button(label="Afegeix a una llista")
        self.boto_llista.connect("clicked", lambda *_: self.afegeix_llista(self._triades()))
        for w in (self.recompte, totes, self.boto_llista, self.boto_edita):
            peu.append(w)
        self.vista = Adw.ToolbarView(content=self.cos, reveal_bottom_bars=False)
        self.vista.add_top_bar(capcalera)
        self.vista.add_bottom_bar(peu)
        self.set_child(self.vista)
        self.posa(album)

    def allibera(self):
        desmunta(self)

    def posa(self, album):
        """Mostra l'àlbum; també serveix per refrescar-lo després d'una edició."""
        self.album = album
        if album.pistes is None:
            self.finestra.carrega_album(album)
        self.pistes = album.pistes
        self.set_title(album.titol)
        self._files, self._caselles = {}, {}
        while fill := self.cos.get_first_child():
            self.cos.remove(fill)
        self.cos.append(Gtk.ScrolledWindow(child=self._fitxa(), width_request=300,
                                           hscrollbar_policy=Gtk.PolicyType.NEVER))
        self.cos.append(Gtk.ScrolledWindow(child=Adw.Clamp(child=self._llista(), maximum_size=900),
                                           hexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER))
        self._mode_seleccio()
        self.marca()

    def _fitxa(self):
        album = self.album
        fitxa = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, valign=Gtk.Align.START,
                        margin_top=18, margin_bottom=24, margin_start=24, margin_end=12)
        imatge = Imatge(self.finestra.caratules, 260)
        imatge.posa(album)
        fitxa.append(imatge)
        fitxa.append(etiqueta(album.titol, "title-3", linies=0, margin_top=10))
        if album.compositor:
            fitxa.append(etiqueta(album.compositor, "heading", linies=0))
        if album.interpret:
            fitxa.append(etiqueta(album.interpret, linies=0))
        if album.director and album.director != album.interpret:
            fitxa.append(etiqueta(f"Direcció: {album.director}", linies=0))
        peces = [album.data, plural(len(self.pistes), "pista", "pistes"),
                 temps(sum(p.durada_ns for p in self.pistes))]
        fitxa.append(etiqueta(" · ".join(x for x in peces if x), "dim-label", "caption", linies=0))
        if album.colleccio:
            b = Gtk.Button(child=etiqueta(album.colleccio, max_width_chars=26), halign=Gtk.Align.START,
                           tooltip_text="Mostra la col·lecció")
            b.add_css_class("pastilla")
            b.connect("clicked", lambda *_: self.finestra.obre_colleccio(album.colleccio))
            fitxa.append(b)
        if album.afegit:
            fitxa.append(etiqueta(f"Incorporat el {time.strftime('%d/%m/%Y', time.localtime(album.afegit))}",
                                  "dim-label", "caption"))
        self.reproduccions = etiqueta("", "dim-label", "caption",
                                      tooltip_text="Es compta quan s'ha sentit la meitat d'un CD")
        self.mostra_reproduccions()
        fitxa.append(self.reproduccions)
        fitxa.append(Estrelles(int(album.estrelles or 0), lambda n: self.finestra.valora([album], n)))
        pastilles = Adw.WrapBox(child_spacing=6, line_spacing=6, margin_top=4)
        for camp in (c for c, _ in CATEGORIES if c not in ("compositor", "estrelles")):  # ja surten a dalt
            for v in filter(None, valors(album, camp)):
                b = Gtk.Button(child=etiqueta(v, max_width_chars=26), tooltip_text="Mostra els àlbums semblants")
                b.add_css_class("pastilla")
                b.connect("clicked", lambda _b, c=camp, x=v: self.finestra.filtra_per(c, x, self.album))
                pastilles.append(b)
        if pastilles.get_first_child():
            fitxa.append(pastilles)
        repro = Gtk.Button(child=Adw.ButtonContent(icon_name="media-playback-start-symbolic",
                                                   label="Reprodueix"),
                           halign=Gtk.Align.START, margin_top=10)
        repro.add_css_class("suggested-action")
        repro.add_css_class("pill")
        repro.connect("clicked", lambda *_: self._reprodueix(0))
        fitxa.append(repro)
        for i, cami in enumerate(album.llibrets):
            text = "Obre el llibret" + (f" {i + 1}" if len(album.llibrets) > 1 else "")
            b = Gtk.Button(child=Adw.ButtonContent(icon_name="x-office-document-symbolic", label=text),
                           halign=Gtk.Align.START, tooltip_text=cami)
            b.add_css_class("flat")
            b.connect("clicked", lambda _b, c=cami: self.finestra.obre_fitxer(c))
            fitxa.append(b)
        nota = Gtk.Button(child=Adw.ButtonContent(
            icon_name=NOTA, label="Edita la nota" if album.nota else "Escriu una nota"), halign=Gtk.Align.START)
        nota.add_css_class("flat")
        nota.connect("clicked", lambda *_: self.edita_nota("album", album))
        carpeta = Gtk.Button(child=Adw.ButtonContent(icon_name="folder-open-symbolic", label="Obre la carpeta"),
                             halign=Gtk.Align.START, tooltip_text=album.carpeta)
        carpeta.add_css_class("flat")
        carpeta.connect("clicked", lambda *_: self.finestra.obre_fitxer(album.carpeta))
        fitxa.append(carpeta)
        fitxa.append(nota)
        llista = Gtk.Button(child=Adw.ButtonContent(icon_name="list-add-symbolic", label="Afegeix a una llista"),
                            halign=Gtk.Align.START)
        llista.add_css_class("flat")
        llista.connect("clicked", lambda *_: self.afegeix_llista(self.pistes))
        fitxa.append(llista)
        mou = Gtk.Button(child=Adw.ButtonContent(icon_name="folder-symbolic", label="Mou a una altra carpeta…"),
                         halign=Gtk.Align.START)
        mou.add_css_class("flat")
        mou.connect("clicked", lambda *_: self.finestra.mou_albums([album]))
        fitxa.append(mou)
        esborra = Gtk.Button(child=Adw.ButtonContent(icon_name="user-trash-symbolic", label="Esborra l'àlbum…"),
                             halign=Gtk.Align.START)
        esborra.add_css_class("flat")
        esborra.connect("clicked", lambda *_: self.finestra.esborra_albums([album]))
        fitxa.append(esborra)
        if album.nota:
            fitxa.append(etiqueta(album.nota, "nota", linies=0, selectable=True, focusable=False,
                                  margin_top=4))
        return fitxa

    def mostra_reproduccions(self):
        self.reproduccions.set_label(f"Reproduccions: {self.album.vegades}")

    def _llista(self):
        self.llista = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, valign=Gtk.Align.START,
                                  margin_top=18, margin_bottom=24, margin_start=12, margin_end=24)
        self.llista.add_css_class("boxed-list")
        self.llista.connect("row-activated", self._activa)
        menu_contextual(self.llista, lambda w: getattr(w, "index_pista", None), self._opcions)
        diversos_discos = len({p.disc for p in self.pistes}) > 1
        # El que és igual a tot l'àlbum ja surt a la fitxa: no cal repetir-ho a cada pista.
        varia_compositor = len({p.compositor for p in self.pistes}) > 1
        varia_interpret = len({p.interpret for p in self.pistes}) > 1
        disc, obra = None, ("", None)
        for i, p in enumerate(self.pistes):
            if p.disc != disc:
                disc, obra = p.disc, ("", None)
                if diversos_discos:
                    self._capcalera(f"Disc {disc}", "title-4")
            if (p.obra, p.obra_id) != obra:
                obra = (p.obra, p.obra_id)
                if p.obra:
                    self._capcalera(p.obra, "heading")
            caixa = Gtk.Box(spacing=10, margin_top=9, margin_bottom=9, margin_end=12,
                            margin_start=24 if p.obra else 12)
            casella = Gtk.CheckButton(visible=False, valign=Gtk.Align.CENTER)
            casella.connect("toggled", lambda *_: self._compta())
            self._caselles[i] = casella
            caixa.append(casella)
            caixa.append(etiqueta(str(p.numero or ""), "dim-label", "numeric", "pista-numero"))
            textos = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True, spacing=2,
                             valign=Gtk.Align.CENTER)
            textos.append(etiqueta(p.nom, "pista-titol", linies=2, tooltip_text=p.titol))
            detall = [x for x, mostra in ((p.compositor, varia_compositor),
                                          (p.interpret, varia_interpret)) if x and mostra]
            if detall:
                textos.append(etiqueta(" · ".join(detall), "dim-label", "caption",
                                       tooltip_text="\n".join(detall)))
            if p.nota:
                textos.append(etiqueta(" ".join(p.nota.split()), "nota-pista", "caption", tooltip_text=p.nota))
            caixa.append(textos)
            nota = boto(NOTA, "Edita la nota" if p.nota else "Escriu una nota",
                        lambda p=p: self.edita_nota("pista", p), "flat", "boto-nota")
            if p.nota:
                nota.add_css_class("amb-nota")
            caixa.append(nota)
            durada = Gtk.Label(label=temps(p.durada_ns), valign=Gtk.Align.CENTER)
            durada.add_css_class("dim-label")
            durada.add_css_class("numeric")
            caixa.append(durada)
            fila = Gtk.ListBoxRow(child=caixa)
            fila.index_pista = i
            self._files[p.clau] = fila
            self.llista.append(fila)
        return self.llista

    def _capcalera(self, text, classe):
        e = etiqueta(text, classe, linies=0, margin_top=12, margin_bottom=8, margin_start=12, margin_end=12)
        self.llista.append(Gtk.ListBoxRow(child=e, activatable=False, focusable=False))

    # --- Reproducció ---
    def _activa(self, _llista, fila):
        if self.seleccio.get_active():
            casella = self._caselles[fila.index_pista]
            casella.set_active(not casella.get_active())
        else:
            self._reprodueix(fila.index_pista)

    def _reprodueix(self, index):
        if self.pistes:
            self.finestra.motor.reprodueix(self.pistes, index)

    def marca(self):
        m = self.finestra.motor
        actual = m.pista.clau if m.pista and m.estat != ATURAT else None
        for clau, fila in self._files.items():
            (fila.add_css_class if clau == actual else fila.remove_css_class)("sona")

    # --- Edició ---
    def _opcions(self, i):
        pista, triades = self.pistes[i], self._triades()
        return opcions_pistes(self.finestra, triades if pista in triades else [pista],
                              lambda: self._reprodueix(i), mostra_album=False)

    def _mode_seleccio(self):
        actiu = self.seleccio.get_active()
        self.vista.set_reveal_bottom_bars(actiu)
        for c in self._caselles.values():
            c.set_visible(actiu)
            if not actiu:
                c.set_active(False)
        self._compta()

    def _marca_totes(self):
        valor = not all(c.get_active() for c in self._caselles.values())
        for c in self._caselles.values():
            c.set_active(valor)

    def _triades(self):
        return [self.pistes[i] for i, c in self._caselles.items() if c.get_active()]

    def _compta(self):
        n = len(self._triades())
        self.recompte.set_label(plural(n, "pista seleccionada", "pistes seleccionades"))
        self.boto_edita.set_sensitive(n > 0)
        self.boto_llista.set_sensitive(n > 0)

    def afegeix_llista(self, pistes):
        if pistes:
            TriaLlista(self.finestra, pistes).present(self.finestra)

    def edita_nota(self, ambit, element):
        EditorNota(self.finestra, ambit, element).present(self.finestra)

    def edita(self):
        if not self.seleccio.get_active():
            EditorAlbums(self.finestra, [self.album]).present(self.finestra)
        elif triades := self._triades():
            EditorPistes(self.finestra, triades).present(self.finestra)
