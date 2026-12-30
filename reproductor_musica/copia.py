"""Crea una biblioteca nova i independent amb una còpia d'uns quants àlbums.

Els fitxers conserven el camí a partir de la carpeta de música: així hi valen les mateixes claus i
l'època i el país que es dedueixen de les carpetes. La biblioteca original només es llegeix.
"""
import logging
import os
import shutil
from collections import defaultdict
from dataclasses import dataclass, field

from . import esborra, escaner, rutes
from .biblioteca import Biblioteca

_TROS = 4 << 20
_DEL_DISC = {"lost+found", "System Volume Information", "$RECYCLE.BIN"}

log = logging.getLogger(__name__)


class Cancellada(Exception):
    pass


@dataclass
class Pla:
    albums: list = field(default_factory=list)
    falten: list = field(default_factory=list)   # àlbums que no es copien: no se'n troba algun àudio
    fitxers: list = field(default_factory=list)  # [(camí, mida)]

    @property
    def mida(self):
        return sum(m for _, m in self.fitxers)


def carpeta_valida(arrel, desti):
    """El camí de la destinació, o ValueError amb el motiu per no fer-la servir."""
    desti, arrel = os.path.realpath(desti), os.path.realpath(arrel)
    if os.path.commonpath((arrel, desti)) == arrel:
        raise ValueError("La carpeta ha de ser fora de la carpeta de música actual")
    c = desti
    while True:
        if rutes.te_dades(c):
            raise ValueError("Aquesta carpeta ja és d'una altra biblioteca")
        if c == os.path.dirname(c):
            break
        c = os.path.dirname(c)
    try:
        noms = os.listdir(desti)
    except OSError as e:
        raise ValueError(f"No es pot llegir la carpeta: {e.strerror}") from e
    # L'arrel d'un disc acabat de formatar no és mai buida del tot.
    if any(not n.startswith(".") and n not in _DEL_DISC for n in noms) or rutes.SUBCARPETA in noms:
        raise ValueError("La carpeta ha de ser buida: tria'n una altra o crea'n una de nova")
    if not os.access(desti, os.W_OK | os.X_OK):
        raise ValueError("En aquesta carpeta no s'hi pot escriure")
    return desti


def _falla(error):
    raise error


def prepara(arrel, tots, albums, pistes_de):
    """Què s'ha de copiar, sense tocar res. tots: els àlbums de la biblioteca."""
    pla = Pla()
    for a in albums:
        complet = all(os.path.isfile(p.fitxer) for p in pistes_de([a]))
        (pla.albums if complet else pla.falten).append(a)
    triats, bases, veins = {id(a) for a in pla.albums}, {a.carpeta for a in tots}, defaultdict(list)
    for a in tots:
        if id(a) not in triats:
            veins[a.carpeta].append(a)
    per_base = defaultdict(list)
    for a in pla.albums:
        per_base[a.carpeta].append(a)
    camins = set()
    for base, seus in per_base.items():
        audios = {p.fitxer for p in pistes_de(seus)}
        altres = {p.fitxer for p in pistes_de(veins[base])} - audios
        if base == arrel:
            # Solts a la carpeta de música: recórrer-la s'enduria tota la col·lecció.
            carpetes = [(c, os.listdir(c)) for c in sorted({os.path.dirname(f) for f in audios})]
            utils = escaner.AUDIO | escaner.IMATGE | {".cue", ".pdf"}
            carpetes = [(c, [n for n in noms if escaner._ext(n) in utils]) for c, noms in carpetes]
            dades = os.path.join(rutes.dades(arrel), "")
            camins |= {c for a in seus for c in (a.caratula, *a.llibrets)
                       if c.startswith(os.path.join(arrel, "")) and not c.startswith(dades)}
        else:
            carpetes = []
            for c, subs, noms in os.walk(base, onerror=_falla):
                # Els àlbums de dins van a part, si és que s'han triat.
                subs[:] = [s for s in subs if os.path.join(c, s) not in bases and s != rutes.SUBCARPETA]
                carpetes.append((c, noms))
        for c, noms in carpetes:
            fora = set(esborra.cues_de(c, noms, altres)) if altres else ()
            camins |= {os.path.join(c, n) for n in noms if n not in fora} - altres
    # Els enllaços trencats i el que no són fitxers no es poden copiar.
    pla.fitxers = [(c, os.stat(c).st_size) for c in sorted(camins) if os.path.isfile(c)]
    return pla


class _Copia:
    """Recorda què ha creat, per poder-ho treure tot, i només això, si no s'acaba."""

    def __init__(self, arrel, desti, progres, atura):
        self.arrel, self.desti, self.progres, self.atura = arrel, desti, progres, atura
        self.fitxers, self.carpetes, self.dades, self.fet = [], [], False, 0

    def _carpeta(self, cami):
        if not os.path.isdir(cami):
            self._carpeta(os.path.dirname(cami))
            os.mkdir(cami)
            self.carpetes.append(cami)

    def copia(self, origen):
        nou = os.path.join(self.desti, os.path.relpath(origen, self.arrel))
        self._carpeta(os.path.dirname(nou))
        with open(origen, "rb") as d:
            # «x»: en un disc que no distingeix majúscules, dos noms podrien ser el mateix fitxer.
            with open(nou, "xb") as a:
                self.fitxers.append(nou)
                while tros := d.read(_TROS):
                    if self.atura():
                        raise Cancellada
                    a.write(tros)
                    self.fet += len(tros)
                    self.progres(self.fet)
            st = os.fstat(d.fileno())
        try:
            os.utime(nou, ns=(st.st_atime_ns, st.st_mtime_ns))
        except OSError as e:  # alguns discs no ho deixen fer
            log.info("No es pot conservar la data de %s: %s", nou, e)

    def desfes(self):
        if self.dades:
            shutil.rmtree(rutes.dades(self.desti), ignore_errors=True)
        for funcio, camins in ((os.remove, self.fitxers), (os.rmdir, reversed(self.carpetes))):
            for c in camins:
                try:
                    funcio(c)
                except OSError as e:
                    log.warning("No s'ha pogut treure %s: %s", c, e)


def crea(arrel, desti, pla, progres=lambda fet: None, atura=lambda: False):
    """Copia els fitxers i crea la biblioteca. Retorna quants àlbums hi ha quedat.

    Si es cancel·la o falla, treu tot el que ha creat. Es pot cridar des de qualsevol fil.
    """
    desti = carpeta_valida(arrel, desti)
    feina = _Copia(arrel, desti, progres, atura)
    try:
        for origen, _ in pla.fitxers:
            if atura():
                raise Cancellada
            feina.copia(origen)
        # Les dades, al final: mentre no hi són, el programa no la pren per una biblioteca.
        feina.dades = True
        rutes.prepara(desti)
        nova = Biblioteca(desti)
        try:
            vella = Biblioteca(arrel)
            try:
                vella.copia_dades(nova, {a.clau for a in pla.albums},
                                  {p.clau for a in pla.albums for p in a.pistes})
            finally:
                vella.tanca()
            escaner.escaneja(nova, atura=atura)
            if atura():
                raise Cancellada
            return len(nova.albums())
        finally:
            nova.tanca()
    except BaseException:
        feina.desfes()
        raise
