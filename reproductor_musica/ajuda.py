"""Dreceres de teclat i informació del programa."""
from gi.repository import Adw, Gtk

from . import __version__
from .ginys import etiqueta

_DRECERES = (
    ("Reproducció", (("Reprodueix o pausa", "<Control>space"), ("Pista següent", "<Control>Right"),
                     ("Pista anterior", "<Control>Left"), ("Nota de la pista que sona", "<Control>n"),
                     ("Afegeix a una llista la pista que sona", "<Control>l"))),
    ("Biblioteca", (("Tota la música", "<Control>1"), ("Només la clàssica", "<Control>2"),
                    ("Només la popular", "<Control>3"),
                    ("Cerca (o comença a escriure)", "<Control>f"), ("Edita el disc, la col·lecció o la selecció", "<Control>e"),
                    ("Menú de l'element", "<Shift>F10"), ("Torna enrere", "Escape"),
                    ("Actualitza la biblioteca", "F5"))),
    ("Selecció d'àlbums", (("Marca o desmarca un àlbum", "Ctrl+clic"), ("Marca un interval", "Maj+clic"),
                           ("Afegeix un interval a la selecció", "Ctrl+Maj+clic"),
                           ("Marca tots els que es veuen", "<Control>a"),
                           ("Surt de la selecció (o clic a fora)", "Escape"))),
    ("Dins d'una llista", (("Treu la selecció", "Delete"), ("Mou amunt", "<Alt>Up"), ("Mou avall", "<Alt>Down"))),
    ("Programa", (("Mostra aquestes dreceres", "F1"), ("Passa a miniatura", "<Control>w"),
                  ("Surt", "<Control>q"))),
)


def dreceres():
    pagina = Adw.PreferencesPage()
    for titol, files in _DRECERES:
        grup = Adw.PreferencesGroup(title=titol)
        for text, tecles in files:
            fila = Adw.ActionRow(title=text)
            # ShortcutLabel no sap mostrar clics.
            fila.add_suffix(etiqueta(tecles, "dim-label") if tecles.endswith("clic") else
                            Gtk.ShortcutLabel(accelerator=tecles, valign=Gtk.Align.CENTER))
            grup.add(fila)
        pagina.add(grup)
    vista = Adw.ToolbarView(content=pagina)
    vista.add_top_bar(Adw.HeaderBar())
    return Adw.Dialog(title="Dreceres de teclat", content_width=520, content_height=620, child=vista)


def quant_a():
    return Adw.AboutDialog(
        application_name="Reproductor de música", application_icon="cat.reproductor.Musica",
        version=__version__, copyright="© 2026 Angel Solans", license_type=Gtk.License.GPL_3_0,
        comments="Escolta, classifica i documenta la teva música. Llegeix els discos amb .cue "
                 "i no modifica mai el contingut dels fitxers de música.")
