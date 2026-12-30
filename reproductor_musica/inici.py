"""Tria de la carpeta de música: primera vegada, canvi d'ubicació o carpeta que no es troba."""
import os

from gi.repository import Adw, Gio, GLib, Gtk

from . import rutes
from .ginys import GENERICA


def tria_carpeta(finestra, inicial=None):
    """Demana la carpeta de música i hi obre la biblioteca. En cas d'error, crida finestra.avisa."""
    app = finestra.get_application()
    if not inicial or not os.path.isdir(inicial):
        inicial = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_MUSIC) or GLib.get_home_dir()
    dialeg = Gtk.FileDialog(title="Tria la carpeta de música", accept_label="Tria",
                            initial_folder=Gio.File.new_for_path(inicial))

    def fet(d, resultat):
        try:
            carpeta = d.select_folder_finish(resultat)
        except GLib.Error:
            return  # cancel·lat
        if carpeta and carpeta.get_path():
            usa_carpeta(app, finestra, carpeta.get_path())
    dialeg.select_folder(finestra, None, fet)


def usa_carpeta(app, finestra, cami):
    cami = rutes.carpeta_triada(cami)

    def obre():
        if error := app.obre(cami):
            finestra.avisa(error)
    if rutes.te_dades(cami) or not rutes.carpeta_desada():
        obre()
        return
    # Ja hi havia una biblioteca en un altre lloc: potser s'ha triat la carpeta equivocada.
    avis = Adw.AlertDialog(
        heading="Carpeta sense dades",
        body=f"A «{cami}» no hi ha dades del reproductor.\n\nSi has mogut la música, tria la carpeta que "
             f"conté «{rutes.SUBCARPETA}». Si comences de nou, les correccions, notes i llistes "
             "que tenies es queden a la carpeta anterior.")
    avis.add_response("cancela", "Cancel·la")
    avis.add_response("crea", "Comença de nou aquí")
    avis.set_close_response("cancela")
    avis.set_default_response("cancela")
    avis.connect("response", lambda _d, resposta: obre() if resposta == "crea" else None)
    avis.present(finestra)


class Benvinguda(Adw.ApplicationWindow):
    """Es mostra quan no hi ha cap carpeta triada o quan la triada no es troba."""

    def __init__(self, app, perduda=None, error=None):
        super().__init__(application=app, title="Reproductor de música",
                         default_width=760, default_height=560)
        self.perduda = perduda
        pagina = Adw.StatusPage(icon_name=GENERICA)
        botons = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, halign=Gtk.Align.CENTER)
        if perduda:
            pagina.set_title("No es pot obrir la biblioteca" if error else "No es troben les dades de la música")
            pagina.set_description(GLib.markup_escape_text(
                error or f"Eren a «{perduda}». Si és en un disc extern, connecta'l i torna-ho a provar. "
                         "Si has mogut la carpeta, indica on és ara."))
            torna = Gtk.Button(label="Torna-ho a provar")
            torna.connect("clicked", lambda *_: self._torna())
            torna.add_css_class("pill")
            torna.add_css_class("suggested-action")
            botons.append(torna)
        else:
            pagina.set_title("On tens la música?")
            pagina.set_description(GLib.markup_escape_text(
                "Tria la carpeta que conté tota la música. Les dades del reproductor es desaran a dins, a "
                f"«{rutes.SUBCARPETA}». Si ja n'hi ha, es faran servir."))
        tria = Gtk.Button(label="Tria la carpeta de música…")
        tria.connect("clicked", lambda *_: tria_carpeta(self, perduda))
        tria.add_css_class("pill")
        if not perduda:
            tria.add_css_class("suggested-action")
        botons.append(tria)
        pagina.set_child(botons)
        vista = Adw.ToolbarView(content=pagina)
        vista.add_top_bar(Adw.HeaderBar())
        self.avisos = Adw.ToastOverlay(child=vista)
        self.set_content(self.avisos)

    def _torna(self):
        if not rutes.te_dades(self.perduda):
            self.avisa("Encara no es troba")
        elif error := self.get_application().obre(self.perduda):
            self.avisa(error)

    def avisa(self, text):
        self.avisos.add_toast(Adw.Toast(title=GLib.markup_escape_text(text), timeout=5))
