"""Lectura tolerant de fitxers .cue."""
import re
from dataclasses import dataclass, field

NS = 1_000_000_000
_FILE = re.compile(r"FILE\s+(.+?)(?:\s+(?:WAVE|MP3|AIFF|FLAC|BINARY|MOTOROLA))?\s*$", re.I)
_INDEX = re.compile(r"INDEX\s+(\d+)\s+(\d+):(\d+):(\d+)", re.I)
_TRACK = re.compile(r"TRACK\s+(\d+)\s+(\w+)", re.I)
_CAMP = re.compile(r"(TITLE|PERFORMER|SONGWRITER|REM\s+[A-Z_]+)\s+(.+)$", re.I)


@dataclass
class PistaCue:
    numero: int
    fitxer: str
    camps: dict = field(default_factory=dict)
    inici_ns: int | None = None


@dataclass
class Cue:
    camps: dict = field(default_factory=dict)
    pistes: list = field(default_factory=list)

    @property
    def fitxers(self):
        return list(dict.fromkeys(p.fitxer for p in self.pistes))


def descodifica(dades: bytes) -> str:
    if dades.startswith((b"\xff\xfe", b"\xfe\xff")):
        return dades.decode("utf-16", "replace")
    try:
        return dades.decode("utf-8-sig")
    except UnicodeDecodeError:
        return dades.decode("cp1252", "replace")


def sense_cometes(text: str) -> str:
    """Treu les cometes que envolten el valor, encara que estiguin mal tancades."""
    text = text.strip()
    if text.startswith('"'):
        text = text[1:]
        if text.endswith('"') or (text.endswith("”") and "“" not in text):
            text = text[:-1]
    elif text.startswith("“") and (text.endswith(('"', "”")) or "”" not in text):
        text = text[1:].rstrip('"”')
    return text.strip()


def llegeix(text: str) -> Cue:
    cue, fitxer, pista = Cue(), "", None
    for linia in text.splitlines():
        linia = linia.strip()
        if m := _TRACK.match(linia):
            pista = None
            if m[2].upper() == "AUDIO":
                pista = PistaCue(int(m[1]), fitxer)
                cue.pistes.append(pista)
        elif m := _INDEX.match(linia):
            if pista and int(m[1]) == 1:
                # El FILE pot canviar entre l'INDEX 00 i l'INDEX 01.
                pista.fitxer = fitxer
                marcs = (int(m[2]) * 60 + int(m[3])) * 75 + int(m[4])
                pista.inici_ns = marcs * NS // 75
        elif linia[:5].upper() == "FILE " and (m := _FILE.match(linia)):
            fitxer = sense_cometes(m[1])
        elif m := _CAMP.match(linia):
            clau = m[1].upper().split()[-1].lower()
            clau = "composer" if clau == "songwriter" else clau
            valor = sense_cometes(m[2])
            if valor:
                (pista.camps if pista else cue.camps)[clau] = valor
    cue.pistes = [p for p in cue.pistes if p.inici_ns is not None]
    return cue


def llegeix_fitxer(cami) -> Cue:
    with open(cami, "rb") as f:
        return llegeix(descodifica(f.read()))
