"""Miniatures de les caràtules: es generen en segon pla i es desen al disc."""
import hashlib
import logging
import os
import threading
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor

import gi
import mutagen

gi.require_version("Gdk", "4.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, GLib  # noqa: E402

from . import rutes  # noqa: E402

MIDA = 400       # píxels; prou per a 200 punts en pantalles d'alta densitat
EN_MEMORIA = 200  # uns 100 MB com a màxim

log = logging.getLogger(__name__)


def _imatge_incrustada(cami):
    f = mutagen.File(cami)
    if getattr(f, "pictures", None):
        return f.pictures[0].data
    if hasattr(f.tags, "getall"):
        return f.tags.getall("APIC")[0].data
    return bytes(f.tags["covr"][0])


def _genera(origen, incrustada, desti):
    if incrustada:
        flux = GdkPixbuf.PixbufLoader()
        try:
            flux.write(_imatge_incrustada(origen))
        finally:
            flux.close()
        pb = flux.get_pixbuf()
        escala = min(1, MIDA / max(pb.get_width(), pb.get_height()))
        if escala < 1:
            pb = pb.scale_simple(max(1, round(pb.get_width() * escala)),
                                 max(1, round(pb.get_height() * escala)),
                                 GdkPixbuf.InterpType.BILINEAR)
    else:
        pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(origen, MIDA, MIDA, True)
    if pb.get_has_alpha():
        pb = pb.composite_color_simple(pb.get_width(), pb.get_height(),
                                       GdkPixbuf.InterpType.NEAREST, 255, 8, 0xFFFFFF, 0xFFFFFF)
    os.makedirs(os.path.dirname(desti), exist_ok=True)
    provisional = f"{desti}.{os.getpid()}-{threading.get_ident()}.tmp"
    pb.savev(provisional, "jpeg", ["quality"], ["88"])
    os.replace(provisional, desti)


def miniatura(arrel, origen, incrustada):
    """Camí de la miniatura; la crea si cal. Es pot cridar des de qualsevol fil."""
    st = os.stat(origen)
    clau = f"{os.path.relpath(origen, arrel)}\0{incrustada}\0{st.st_mtime_ns}\0{st.st_size}\0{MIDA}"
    nom = hashlib.sha1(clau.encode("utf-8", "surrogateescape")).hexdigest()
    desti = str(rutes.miniatures(arrel) / nom[:2] / f"{nom}.jpg")
    if not os.path.exists(desti):
        _genera(origen, incrustada, desti)
    return desti


class Caratules:
    def __init__(self, arrel):
        self.arrel = arrel
        self._fils = ThreadPoolExecutor(2, thread_name_prefix="caratules")
        self._memoria = OrderedDict()

    def demana(self, album, fet):
        """Crida fet(textura) al fil principal. Retorna un objecte cancel·lable o None."""
        clau = (album.caratula, album.incrustada)
        if not album.caratula:
            fet(None)
            return None
        if clau in self._memoria:
            self._memoria.move_to_end(clau)
            fet(self._memoria[clau])
            return None
        return self._fils.submit(self._carrega, clau, fet)

    def _carrega(self, clau, fet):
        try:
            textura = Gdk.Texture.new_from_filename(miniatura(self.arrel, *clau))
        except Exception as e:  # imatge malmesa: es mostra la caràtula genèrica
            log.warning("Caràtula il·legible %s: %s", clau[0], e)
            textura = None
        GLib.idle_add(self._acaba, clau, fet, textura)

    def _acaba(self, clau, fet, textura):
        if textura:
            self._memoria[clau] = textura
            while len(self._memoria) > EN_MEMORIA:
                self._memoria.popitem(last=False)
        fet(textura)
        return False

    def tanca(self):
        self._fils.shutdown(wait=False, cancel_futures=True)
