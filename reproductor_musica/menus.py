"""Menús amb el botó dret (o Maj+F10) sobre àlbums i pistes."""
import os

from gi.repository import Adw, Gdk, Gio, GLib, Graphene, Gtk

from .colleccio import es_caixa
from .editor import EditorAlbums, EditorNota, EditorPistes
from .ginys import Estrelles, plural


def _busca(w, giny, troba):
    """La dada del lloc clicat: de la peça mateixa, d'una de dins o d'una que la conté."""
    while w and w is not giny:
        dins = w
        while dins:
            if (dada := troba(dins)) is not None:
                return dada
            dins = dins.get_first_child()
        w = w.get_parent()
    return None


def menu_contextual(giny, troba, opcions):
    """Un sol controlador per a tota la llista, encara que tingui milers de files.

    troba(peça) -> dada o None; opcions(dada) -> llista de (text, funció).

    Sense separadors: GTK els afegeix quan el menú ja és obert, i aleshores surt tallat o GNOME el
    tanca. Cal obrir-lo dins del mateix clic, perquè més tard GNOME tampoc no l'accepta.
    """
    def mostra(dada, x, y):
        model, accions = Gio.Menu(), Gio.SimpleActionGroup()
        for i, (text, funcio) in enumerate(opcions(dada)):
            accio = Gio.SimpleAction(name=f"a{i}")
            accio.connect("activate", lambda _a, _p, f=funcio: f())
            accions.add_action(accio)
            model.append(text, f"menu.a{i}")
        menu = Gtk.PopoverMenu(menu_model=model, has_arrow=False, halign=Gtk.Align.START)
        menu.insert_action_group("menu", accions)
        menu.set_parent(giny)
        zona = Gdk.Rectangle()
        zona.x, zona.y, zona.width, zona.height = int(x), int(y), 1, 1
        menu.set_pointing_to(zona)
        # L'acció s'executa després de «closed»: si es tragués ara, es perdria.
        menu.connect("closed", lambda m: GLib.idle_add(m.unparent))
        menu.popup()

    def clicat(gest, _n, x, y):
        dada = _busca(giny.pick(x, y, Gtk.PickFlags.DEFAULT), giny, troba)
        if dada is not None:
            gest.set_state(Gtk.EventSequenceState.CLAIMED)
            mostra(dada, x, y)

    def teclat(*_):
        focus = giny.get_root().get_focus()
        dada = _busca(focus, giny, troba)
        if dada is None:
            return False
        _, punt = focus.compute_point(giny, Graphene.Point().init(24, focus.get_height() / 2))
        mostra(dada, punt.x, punt.y)
        return True
    gest = Gtk.GestureClick(button=Gdk.BUTTON_SECONDARY)
    gest.connect("pressed", clicat)
    giny.add_controller(gest)
    tecles = Gtk.ShortcutController()
    tecles.add_shortcut(Gtk.Shortcut.new(Gtk.ShortcutTrigger.parse_string("<Shift>F10|Menu"),
                                         Gtk.CallbackAction.new(teclat)))
    giny.add_controller(tecles)


def clic_amb_tecles(giny, troba, funcio, al_buit):
    """Crida funcio(dada, ctrl, maj) amb Ctrl+clic i Maj+clic; el clic normal segueix el seu camí.

    Un clic normal on no hi ha res crida al_buit().
    """
    def clicat(gest, _n, x, y):
        estat = gest.get_current_event_state()
        ctrl, maj = (bool(estat & m) for m in (Gdk.ModifierType.CONTROL_MASK, Gdk.ModifierType.SHIFT_MASK))
        if not (ctrl or maj):
            return
        dada = _busca(giny.pick(x, y, Gtk.PickFlags.DEFAULT), giny, troba)
        if dada is not None:
            # Es reclama abans que la graella el rebi: si no, també obriria l'àlbum.
            gest.set_state(Gtk.EventSequenceState.CLAIMED)
            funcio(dada, ctrl, maj)

    def deixat(gest, _n, x, y):  # en deixar-lo anar: si s'arrossega per desplaçar la llista, no compta
        if gest.get_current_event_state() & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.SHIFT_MASK):
            return
        if _busca(giny.pick(x, y, Gtk.PickFlags.DEFAULT), giny, troba) is None:
            al_buit()
    gest = Gtk.GestureClick(button=Gdk.BUTTON_PRIMARY, propagation_phase=Gtk.PropagationPhase.CAPTURE)
    gest.connect("pressed", clicat)
    gest.connect("released", deixat)
    giny.add_controller(gest)


def _nota(finestra, ambit, element):
    return ("Edita la nota…" if element.nota else "Escriu una nota…",
            lambda: EditorNota(finestra, ambit, element).present(finestra))


def _valora(finestra, albums):
    """Tria les estrelles d'un o més àlbums. És un diàleg perquè al menú serien sis línies més."""
    comunes = {int(a.estrelles or 0) for a in albums}
    d = Adw.AlertDialog(heading="Valora l'àlbum" if len(albums) == 1 else
                        f"Valora {plural(len(albums), 'àlbum', 'àlbums')}",
                        body=albums[0].titol if len(albums) == 1 else "", close_response="cancela")

    def tria(n):
        d.close()
        finestra.valora(albums, n)
    estrelles = Estrelles(comunes.pop() if len(comunes) == 1 else 0, tria)
    estrelles.set_halign(Gtk.Align.CENTER)
    d.set_extra_child(estrelles)
    d.add_response("cancela", "Cancel·la")
    if any(a.estrelles for a in albums):
        d.add_response("treu", "Treu la valoració")
    d.connect("response", lambda _d, r: finestra.valora(albums, 0) if r == "treu" else None)
    d.present(finestra)


def opcions_albums(finestra, albums, colleccio=""):
    """colleccio: el nom, si el menú és el d'una col·lecció de CD i els àlbums són els que se'n veuen."""
    un = albums[0] if len(albums) == 1 else None
    quins = "l'àlbum" if un else plural(len(albums), "àlbum", "àlbums")
    opcions = [("Reprodueix", lambda: finestra.motor.reprodueix(finestra.pistes_de(albums))),
               (f"Edita {quins}…", lambda: EditorAlbums(finestra, albums).present(finestra))]
    if colleccio:
        edita = ("Edita la col·lecció…", lambda: finestra.edita_colleccio(colleccio))
        # «Edita 3 àlbums…» només té sentit si hi ha un filtre i no es veuen tots.
        opcions[1:1 if len(albums) < len(finestra.colleccio.de_colleccio(colleccio)) else 2] = [edita]
    opcions.append(("Valora…", lambda: _valora(finestra, albums)))
    if un:
        opcions.append(_nota(finestra, "album", un))
    opcions.append(("Afegeix a una llista…", lambda: finestra.tria_llista(finestra.pistes_de(albums))))
    if colleccio:
        opcions.append(("Desfés la col·lecció", lambda: finestra.desfes_colleccio(colleccio)))
        if es_caixa(finestra.colleccio.de_colleccio(colleccio)):
            opcions.append(("Converteix en un sol àlbum", lambda: finestra.ajunta_cd(colleccio)))
    else:
        opcions.append(("Agrupa com a col·lecció…", lambda: finestra.demana_agrupar(albums)))
        if any(a.colleccio for a in albums):
            opcions.append(("Treu de la col·lecció", lambda: finestra.agrupa(albums, "")))
        if un and un.cd > 1 and not un.caixa and un.carpeta != finestra.carpeta:
            opcions.append((f"Converteix els {un.cd} CD en una col·lecció", lambda: finestra.separa_cd(un)))
    if un:
        opcions.append(("Obre la carpeta", lambda: finestra.obre_fitxer(un.carpeta)))
    opcions.append(("Mou a una altra carpeta…", lambda: finestra.mou_albums(albums)))
    opcions.append((f"Crea una biblioteca nova amb {quins}…", lambda: finestra.copia_albums(albums)))
    opcions.append(("Afegeix a una altra biblioteca…", lambda: finestra.afegeix_a_externa(albums)))
    opcions.append((f"Esborra {quins}…", lambda: finestra.esborra_albums(albums)))
    return opcions


def opcions_pistes(finestra, pistes, reprodueix, mostra_album=True):
    una = pistes[0] if len(pistes) == 1 else None
    quines = "la pista" if una else plural(len(pistes), "pista", "pistes")
    opcions = [("Reprodueix", reprodueix),
               (f"Edita {quines}…", lambda: EditorPistes(finestra, pistes).present(finestra))]
    if una:
        opcions.append(_nota(finestra, "pista", una))
    opcions.append(("Afegeix a una llista…", lambda: finestra.tria_llista(pistes)))
    if una:
        if mostra_album:
            opcions.append(("Mostra l'àlbum", lambda: finestra.obre_album(una.album)))
        opcions.append(("Obre la carpeta", lambda: finestra.obre_fitxer(os.path.dirname(una.fitxer))))
    return opcions
