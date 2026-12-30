"""Porta àlbums a la paperera. És l'única part del programa que treu fitxers de música.

Una carpeta només hi va sencera si no conté cap àudio d'un altre àlbum; si en conté, només se'n
treuen els àudios de l'àlbum, els seus .cue i les subcarpetes que són només seves.
"""
import os
from dataclasses import dataclass, field

from gi.repository import Gio, GLib

from . import cue, rutes
from .escaner import AUDIO, _ext, _troba_audio

_LLISTES = {".m3u", ".m3u8", ".pls", ".cue"}  # el sistema les classifica com a àudio


@dataclass
class Pla:
    camins: list = field(default_factory=list)  # carpetes i fitxers que aniran a la paperera
    fitxers: int = 0
    mida: int = 0
    compartida: bool = False  # hi ha carpetes amb altra música, que es queden


def _es_audio(nom):
    """També els formats que el programa no llegeix: no s'han d'endur sense voler."""
    ext = _ext(nom)
    if ext in AUDIO:
        return True
    tipus = Gio.content_type_guess(nom, None)[0] or ""
    return ext not in _LLISTES and tipus.startswith(("audio/", "video/"))


def _falla(error):
    raise error  # sense saber què hi ha a dins, no es pot dir que la carpeta sigui només de l'àlbum


def cues_de(carpeta, noms, seus):
    """Els .cue que només parlen d'àudios de l'àlbum."""
    audios = sorted(n for n in noms if _ext(n) in AUDIO)
    for nom in noms:
        if _ext(nom) != ".cue":
            continue
        reals = [_troba_audio(f, audios) for f in cue.llegeix_fitxer(os.path.join(carpeta, nom)).fitxers]
        if reals and all(r and os.path.join(carpeta, r) in seus for r in reals):
            yield nom


def prepara(arrel, albums):
    """Calcula què s'hauria de treure, sense tocar res. Els àlbums han de tenir les pistes carregades."""
    seus = {p.fitxer for a in albums for p in a.pistes}
    pla, fets = Pla(), []
    for base in sorted({a.carpeta for a in albums}):
        if any(base == f or base.startswith(f + os.sep) for f in fets):
            continue  # ja s'ha mirat des de la carpeta que la conté
        fets.append(base)
        contingut, amb_seus, amb_altres = {}, set(), {arrel}
        for carpeta, subs, noms in os.walk(base, onerror=_falla):
            contingut[carpeta] = subs, noms
            for conjunt, hi_es in ((amb_seus, any(os.path.join(carpeta, n) in seus for n in noms)),
                                   (amb_altres, any(_es_audio(n) and os.path.join(carpeta, n) not in seus
                                                    for n in noms))):
                c = carpeta
                while hi_es and c not in conjunt and c.startswith(base):
                    conjunt.add(c)
                    c = os.path.dirname(c)

        def reparteix(carpeta):
            subs, noms = contingut[carpeta]
            if carpeta not in amb_seus:
                return
            if carpeta not in amb_altres:
                pla.camins.append(carpeta)
                for c, (_, dins) in contingut.items():
                    if c == carpeta or c.startswith(carpeta + os.sep):
                        compta(os.path.join(c, n) for n in dins)
                return
            pla.compartida = True
            solts = [n for n in noms if os.path.join(carpeta, n) in seus]
            solts = [os.path.join(carpeta, n) for n in solts + list(cues_de(carpeta, noms, seus))]
            pla.camins += solts
            compta(solts)
            for s in sorted(subs):
                if not s.startswith(".") and s != rutes.SUBCARPETA and os.path.join(carpeta, s) in contingut:
                    reparteix(os.path.join(carpeta, s))

        def compta(camins):
            for c in camins:
                pla.fitxers += 1
                pla.mida += os.lstat(c).st_size
        reparteix(base)
    return pla


def a_la_paperera(pla):
    """Retorna el text de l'error, si n'hi ha. Mai no esborra del tot, encara que no hi hagi paperera."""
    for cami in pla.camins:
        try:
            Gio.File.new_for_path(cami).trash(None)
        except GLib.Error as e:
            if e.matches(Gio.io_error_quark(), Gio.IOErrorEnum.NOT_SUPPORTED):
                return "Aquest disc no té paperera"
            return e.message
    return None


def falten(album):
    """Ja no queda cap àudio de l'àlbum?"""
    return not any(os.path.lexists(p.fitxer) for p in album.pistes)
