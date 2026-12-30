"""Agrupa pistes consecutives en obres a partir dels títols."""
import re

from .text import normalitza

_ROMA = r"(?=[IVXL])(?:XL|L?X{0,3})(?:IX|IV|V?I{0,3})"
_ORDINAL = re.compile(rf"({_ROMA}|\d{{1,2}})\.\s+\S")
_SEPARADOR = re.compile(r"(?::|\s[-–—])\s+")
_CATALEG = re.compile(
    r"\b(BWV|HWV|TWV|LWV|BuxWV|KV?|RV|WoO|Hob|SWV|Wq|Z|D|H|B)\b\.?\s*(\d\w*(?:[:.]\d+)*)")
_VALORS = {"I": 1, "V": 5, "X": 10, "L": 50}


def _numero(text):
    if text.isdigit():
        return int(text)
    valors = [_VALORS[c] for c in text]
    return sum(-v if v < max(valors[i:]) else v for i, v in enumerate(valors))


def _normal(text):
    return normalitza(re.sub(r"\([^)]*\)", " ", text))


def _candidats(titol, compositor):
    """Possibles talls (clau, obra, moviment, ordinal), del més probable al menys."""
    talls = []
    for m in _SEPARADOR.finditer(titol):
        obra, resta = titol[:m.start()].strip(), titol[m.end():].strip()
        clau = _normal(obra)
        if not resta or not clau or set(clau.split()) <= set(_normal(compositor).split()):
            continue
        o = _ORDINAL.match(resta)
        cataleg = _CATALEG.search(obra)
        claus = {clau} | ({cataleg[0].casefold().replace(" ", "")} if cataleg else set())
        talls.append((claus, obra, resta, _numero(o[1]) if o else None))
    ambs = [t for t in talls if t[3] is not None]
    # El primer tall seguit d'un número de moviment és el bo; si no, el més llarg.
    return ambs[:1] or talls[::-1]


def agrupa(titols, compositors):
    """Retorna una llista [(índexs, títol de l'obra, [moviments])] i omet les pistes soltes."""
    cands = [_candidats(t, c or "") for t, c in zip(titols, compositors)]
    grups, i = [], 0
    while i < len(titols):
        millor = None
        for claus, obra, resta, ordinal in cands[i]:
            moviments, j, darrer, vistes = [resta], i + 1, ordinal, set(claus)
            while j < len(titols):
                seguent = next((c for c in cands[j] if c[0] & vistes), None)
                sol = _ORDINAL.match(titols[j])
                if seguent:
                    vistes |= seguent[0]
                    moviments.append(seguent[2])
                    darrer = seguent[3]
                elif sol and darrer is not None and _numero(sol[1]) == darrer + 1:
                    moviments.append(titols[j])
                    darrer += 1
                else:
                    break
                j += 1
            if len(moviments) > 1:
                millor = (range(i, j), obra, moviments)
                break
        if millor:
            grups.append(millor)
            i = millor[0].stop
        else:
            i += 1
    return grups
