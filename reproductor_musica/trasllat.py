"""Canvia de lloc les carpetes dels àlbums, dins de la carpeta de música.

Cada carpeta es mou sencera i sense copiar res. Abans de moure-la s'anota a «config» (trasllat): si
el programa s'interromp entre el disc i la base de dades, «recupera» ho acaba en tornar a obrir.
"""
import json
import os
import sqlite3
from collections import defaultdict
from dataclasses import dataclass, field

from . import rutes


@dataclass
class Pla:
    moviments: list = field(default_factory=list)  # [(carpeta actual, carpeta nova)]
    motius: list = field(default_factory=list)     # [(carpeta que no es pot moure, per què)]


def _dins(cami, carpeta):
    return cami == carpeta or cami.startswith(os.path.join(carpeta, ""))


def carpeta_valida(arrel, desti):
    """El camí de la destinació a partir de l'arrel, o ValueError amb el motiu."""
    relatiu = os.path.relpath(os.path.realpath(desti), os.path.realpath(arrel))
    parts = relatiu.split(os.sep)
    if parts[0] == os.pardir:
        raise ValueError("La carpeta ha de ser dins de la carpeta de música")
    if parts[0] == rutes.SUBCARPETA or any(p.startswith(".") for p in parts if p != "."):
        raise ValueError("En aquesta carpeta no s'hi pot posar música: el programa no la llegeix")
    return arrel if relatiu == "." else os.path.join(arrel, relatiu)


def _obstacle(vell, nou):
    if not os.path.isdir(vell):
        return "no es troba"
    if os.path.lexists(nou):
        return "a la destinació ja n'hi ha una amb aquest nom"
    if not os.path.isdir(os.path.dirname(nou)):
        return f"ja no existeix «{os.path.basename(os.path.dirname(nou))}»"
    return None


def prepara(arrel, tots, albums, desti):
    """Què es pot moure i què no, sense tocar res. tots: els àlbums de la biblioteca."""
    desti = carpeta_valida(arrel, desti)
    triats = {id(a) for a in albums}
    per_carpeta = defaultdict(list)
    for a in tots:
        if id(a) not in triats:
            per_carpeta[a.carpeta].append(a.titol)
    pla, fetes, noms = Pla(), [], set()
    for carpeta in sorted({a.carpeta for a in albums}):
        if any(_dins(carpeta, f) for f in fetes):
            continue  # va amb la carpeta que la conté
        fetes.append(carpeta)
        nou = os.path.join(desti, os.path.basename(carpeta))
        altres = [t for c, titols in per_carpeta.items() if _dins(c, carpeta) for t in titols]
        if carpeta == arrel:
            motiu = "els fitxers són solts a la carpeta de música"
        elif altres:
            motiu = f"també hi ha «{altres[0]}»" + (f" i {len(altres) - 1} més" if altres[1:] else "")
        elif nou == carpeta:
            motiu = "ja hi és"
        elif _dins(desti, carpeta):
            motiu = "la destinació és a dins seu"
        elif nou in noms:
            motiu = "n'hi ha dues amb el mateix nom"
        else:
            motiu = _obstacle(carpeta, nou)
        if motiu:
            pla.motius.append((carpeta, motiu))
        else:
            noms.add(nou)
            pla.moviments.append((carpeta, nou))
    return pla


def ultim(biblioteca):
    """Els moviments de l'últim trasllat, per poder-lo desfer."""
    return [(biblioteca.absolut(v), biblioteca.absolut(n))
            for v, n in json.loads(biblioteca.config("ultim_trasllat", "[]"))]


def _executa(biblioteca, vell, nou, queden):
    """queden: el que valdrà «ultim» quan aquest pas estigui fet."""
    if motiu := _obstacle(vell, nou):
        raise OSError(None, motiu)
    r = biblioteca.relatiu
    queden = [(r(v), r(n)) for v, n in queden]
    biblioteca.desa_config("trasllat", json.dumps([r(vell), r(nou), queden]))
    try:
        os.rename(vell, nou)  # entre discos diferents falla, i no es copia res
    except OSError:
        biblioteca.treu_config("trasllat")
        raise
    try:
        biblioteca.trasllada(vell, nou, queden)
    except BaseException:
        os.rename(nou, vell)
        biblioteca.treu_config("trasllat")
        raise


def _text(error):
    return getattr(error, "strerror", None) or str(error)


def mou(biblioteca, moviments):
    """Retorna (moviments fets, error o None). S'atura al primer error."""
    fets = []
    for vell, nou in moviments:
        try:
            _executa(biblioteca, vell, nou, [*fets, (vell, nou)])
        except (OSError, sqlite3.Error) as e:
            return fets, f"«{os.path.basename(vell)}»: {_text(e)}"
        fets.append((vell, nou))
    return fets, None


def desfes(biblioteca):
    """Torna al seu lloc les carpetes de l'últim trasllat. Les que no poden tornar es deixen on són."""
    pendents, fets, error = ultim(biblioteca), [], None
    for parella in reversed(pendents[:]):
        vell, nou = parella
        try:
            _executa(biblioteca, nou, vell, [p for p in pendents if p != parella])
        except (OSError, sqlite3.Error) as e:
            error = error or f"«{os.path.basename(nou)}»: {_text(e)}"
        else:
            pendents.remove(parella)
            fets.append((nou, vell))
    return fets, error


def recupera(biblioteca):
    """Acaba a la base de dades un trasllat que es va interrompre. Cal cridar-la abans d'escanejar."""
    if not (anotat := biblioteca.config("trasllat")):
        return
    vell, nou, queden = json.loads(anotat)
    vell, nou = biblioteca.absolut(vell), biblioteca.absolut(nou)
    if os.path.isdir(nou) and not os.path.lexists(vell):
        biblioteca.trasllada(vell, nou, queden)
    else:
        biblioteca.treu_config("trasllat")


def reubica(arrel, albums, pistes, moviments):
    """Actualitza els objectes en memòria, sense haver de rellegir-los."""
    totes = {id(p): p for p in (*pistes, *(p for a in albums for p in a.pistes or ()))}.values()
    for vell, nou in moviments:
        claus = [f"cami:{os.path.relpath(c, arrel)}/" for c in (vell, nou)]

        def cami(c):
            return nou + c[len(vell):] if _dins(c, vell) else c

        def clau(k):
            return claus[1] + k[len(claus[0]):] if k.startswith(claus[0]) else k
        for a in albums:
            if _dins(a.carpeta, vell):
                a.carpeta, a.clau, a.caratula = cami(a.carpeta), clau(a.clau), cami(a.caratula)
                a.llibrets, a.caratula_caixa = [cami(x) for x in a.llibrets], cami(a.caratula_caixa)
        for p in totes:
            if _dins(p.fitxer, vell):
                p.fitxer, p.clau = cami(p.fitxer), clau(p.clau)
