"""Recorre la carpeta de música i en desa els àlbums a la biblioteca."""
import hashlib
import logging
import os
import re
import unicodedata
from collections import defaultdict

import mutagen
from gi.repository import Gio, GLib

from . import cue as lector_cue
from . import rutes
from .biblioteca import Album, Pista, resum_compositors
from .categories import de_carpetes
from .obres import agrupa

VERSIO = "6"  # Cal canviar-la quan canviï la manera de llegir: força un escaneig complet.
AUDIO = {".flac", ".mp3", ".m4a", ".ogg", ".oga", ".opus", ".wav", ".aiff", ".aif",
         ".wv", ".ape", ".mpc", ".wma", ".aac"}
IMATGE = {".jpg", ".jpeg", ".png", ".webp", ".jfif"}
NS = lector_cue.NS

_CARPETA_CD = re.compile(r"(?:cd|dis[ck]|disco)[\s._-]*(\d{1,3})\b", re.I)
_SUFIX_DISC = re.compile(r"\s*[-,]?\s*[(\[]?\b(?:cd|dis[ck])\s*(\d{1,3})\b[)\]]?.*$", re.I)
_DIRECTOR = re.compile(
    r"([^,;:()]+?)\s*\([^()]*\b(?:dir\.|director|conductor)[^()]*\)", re.I)
_BONA = {"front": 50, "cover": 40, "folder": 40, "portada": 40, "caratula": 40}
_DOLENTA = re.compile(r"back|rear|tray|dis[ck]|inlay|inside|matrix|booklet|label|insert|spine|\bcd", re.I)

log = logging.getLogger(__name__)


def _ext(nom):
    return os.path.splitext(nom)[1].lower()


def _arrel_nom(nom):
    return unicodedata.normalize("NFC", os.path.splitext(nom)[0]).casefold()


def _nom_sense_puntuacio(nom):
    return " ".join(re.findall(r"[^\W_]+", _arrel_nom(nom)))


def _data_creacio(cami):
    """Quan es va crear el fitxer en aquest disc; si no se sap, quan es va modificar.

    La de modificació no serveix d'entrada: canvia en etiquetar i es pot conservar en copiar.
    """
    try:
        info = Gio.File.new_for_path(cami).query_info("time::created,time::modified", 0, None)
    except GLib.Error:
        return 0
    return info.get_attribute_uint64("time::created") or info.get_attribute_uint64("time::modified")


def _numero(text, defecte=0):
    m = re.match(r"\s*(\d+)", str(text or ""))
    return int(m[1]) if m else defecte


# --- Etiquetes -------------------------------------------------------------

_MP4 = {"title": "©nam", "artist": "©ART", "albumartist": "aART", "album": "©alb",
        "composer": "©wrt", "date": "©day", "genre": "©gen",
        "tracknumber": "trkn", "discnumber": "disk"}
_ID3 = {"title": "TIT2", "artist": "TPE1", "albumartist": "TPE2", "album": "TALB",
        "composer": "TCOM", "conductor": "TPE3", "date": "TDRC", "genre": "TCON",
        "tracknumber": "TRCK", "discnumber": "TPOS"}


class Etiquetes(dict):
    """Etiquetes amb noms uniformes, durada i si hi ha una imatge incrustada."""

    def __init__(self, cami, arrel):
        super().__init__()
        self.durada_ns, self.imatge, self.identitat = 0, False, f"cami:{os.path.relpath(cami, arrel)}"
        try:
            f = mutagen.File(cami)
        except Exception as e:  # mutagen llança errors propis de cada format
            log.warning("No es pot llegir %s: %s", cami, e)
            return
        if f is None:
            return
        self.durada_ns = int(getattr(f.info, "length", 0) * NS)
        # L'empremta de l'àudio d'un FLAC no canvia si es mou, es reanomena o s'etiqueta.
        if empremta := getattr(f.info, "md5_signature", 0):
            self.identitat = f"md5:{empremta:032x}"
        etiquetes = f.tags
        self.imatge = bool(getattr(f, "pictures", None))
        if etiquetes is None:
            return
        classe = type(f).__name__
        if hasattr(etiquetes, "getall"):  # ID3
            self.imatge = bool(etiquetes.getall("APIC"))
            for clau, marc in _ID3.items():
                if marc in etiquetes:
                    self[clau] = ", ".join(str(x) for x in etiquetes[marc].text)
        elif classe == "MP4":
            self.imatge = bool(etiquetes.get("covr"))
            for clau, atom in _MP4.items():
                if valor := etiquetes.get(atom):
                    valor = valor[0]
                    self[clau] = str(valor[0] if isinstance(valor, tuple) else valor)
        else:
            for clau in {k.lower() for k in etiquetes.keys()}:
                valor = etiquetes[clau]
                valors = valor if isinstance(valor, list) else [valor]
                self[clau.replace("album artist", "albumartist").replace("track", "tracknumber")
                     if clau in ("album artist", "track") else clau] = ", ".join(map(str, valors))


# --- Lectura d'una carpeta d'àlbum -----------------------------------------

def _troba_audio(nom, audios):
    """Troba l'àudio que indica un FILE; tolera majúscules, Unicode, extensió i puntuació."""
    nom = nom.replace("\\", "/").rsplit("/", 1)[-1]
    if nom in audios:
        return nom
    normal = unicodedata.normalize("NFC", nom).casefold()
    for a in audios:
        if unicodedata.normalize("NFC", a).casefold() == normal:
            return a
    for a in audios:
        if _arrel_nom(a) == _arrel_nom(nom):
            return a
    # Sense comptar la puntuació dos noms es poden confondre: només val si n'hi ha un de sol.
    clau = _nom_sense_puntuacio(nom)
    candidats = [a for a in audios if clau and _nom_sense_puntuacio(a) == clau]
    return candidats[0] if len(candidats) == 1 else None


def _pistes_cue(cue, fitxers, etiquetes):
    """Converteix les entrades del .cue en pistes; fitxers: nom del FILE -> camí real."""
    pistes = []
    for i, p in enumerate(cue.pistes):
        cami = fitxers[p.fitxer]
        seguent = cue.pistes[i + 1] if i + 1 < len(cue.pistes) else None
        final = seguent.inici_ns if seguent and seguent.fitxer == p.fitxer else None
        limit = final if final is not None else etiquetes[cami].durada_ns
        pistes.append(Pista(
            p.numero, p.camps.get("title") or f"Pista {p.numero}", cami,
            max(0, limit - p.inici_ns), p.inici_ns, final,
            p.camps.get("performer") or cue.camps.get("performer", ""),
            p.camps.get("composer") or cue.camps.get("composer", ""),
            clau=f"{etiquetes[cami].identitat}#{p.inici_ns}"))
    return pistes


def _unitats(carpeta, noms, arrel):
    """Cada unitat és (camps de l'àlbum, pistes, etiquetes): un .cue o un fitxer solt."""
    audios = sorted(n for n in noms if _ext(n) in AUDIO)
    cues = [n for n in noms if _ext(n) == ".cue"]
    arrels = {_arrel_nom(a) for a in audios}
    # Si dos .cue descriuen el mateix àudio, guanya el que en té el nom.
    cues.sort(key=lambda n: (_arrel_nom(n) not in arrels, n))
    usats = set()
    for nom in cues:
        try:
            c = lector_cue.llegeix_fitxer(os.path.join(carpeta, nom))
        except OSError as e:
            log.warning("No es pot llegir %s: %s", nom, e)
            continue
        reals = {f: _troba_audio(f, audios) for f in c.fitxers}
        perduts = [f for f, r in reals.items() if r is None]
        # Les còpies en carpetes sense àudio («Orig. cue») són normals i no cal avisar-ne.
        if perduts and audios:
            log.warning("S'omet %s: no es troba l'àudio %s",
                        os.path.join(carpeta, nom), ", ".join(f"«{f}»" for f in perduts))
        if not reals or perduts or usats & set(reals.values()):
            continue
        usats |= set(reals.values())
        camins = {f: os.path.join(carpeta, r) for f, r in reals.items()}
        etiquetes = {cami: Etiquetes(cami, arrel) for cami in camins.values()}
        pistes = _pistes_cue(c, camins, etiquetes)
        yield c.camps, pistes, next(iter(etiquetes.values()))
    for nom in audios:
        if nom in usats:
            continue
        cami = os.path.join(carpeta, nom)
        e = Etiquetes(cami, arrel)
        if "cuesheet" in e:
            c = lector_cue.llegeix(e["cuesheet"])
            if len(c.pistes) > 1 and len(c.fitxers) == 1:
                yield c.camps, _pistes_cue(c, {c.fitxers[0]: cami}, {cami: e}), e
                continue
        numero = _numero(e.get("tracknumber")) or _numero(nom)
        yield {}, [Pista(numero, e.get("title") or os.path.splitext(nom)[0], cami, e.durada_ns,
                         interpret=e.get("artist", ""), compositor=e.get("composer", ""),
                         clau=f"{e.identitat}#0")], e


def _tria_caratula(imatges, base, arrels):
    def punts(cami):
        nom = os.path.basename(cami)
        if _arrel_nom(nom) in arrels:
            valor = 45
        else:
            valor = max((v for k, v in _BONA.items() if k in nom.casefold()), default=0)
            if _DOLENTA.search(nom):
                valor -= 100
        return valor + (3 if os.path.dirname(cami) == base else 0)
    if not imatges:
        return "", -1000
    millor = min(imatges, key=lambda c: (-punts(c), len(os.path.basename(c)), c))
    return millor, punts(millor)


def llegeix_carpeta(base, fitxers, arrel):
    """base: carpeta de l'àlbum; fitxers: {carpeta: [noms]}, amb les subcarpetes."""
    contenidores = os.path.relpath(os.path.dirname(base), arrel).split(os.sep)
    classificacio = {} if base == arrel else de_carpetes(contenidores)
    grups, imatges, llibrets, arrels = {}, [], [], set()
    for carpeta, noms in sorted(fitxers.items()):
        imatges += [os.path.join(carpeta, n) for n in noms if _ext(n) in IMATGE]
        llibrets += [os.path.join(carpeta, n) for n in sorted(noms) if _ext(n) == ".pdf"]
        arrels |= {_arrel_nom(n) for n in noms if _ext(n) in AUDIO or _ext(n) == ".cue"}
        m = _CARPETA_CD.match(os.path.basename(carpeta)) if carpeta != base else None
        for camps, pistes, e in _unitats(carpeta, noms, arrel):
            complet = camps.get("title") or e.get("album") or os.path.basename(base)
            titol = _SUFIX_DISC.sub("", complet).strip() or complet
            s = _SUFIX_DISC.search(complet)
            numero = (int(m[1]) if m else _numero(camps.get("discnumber"))
                      or _numero(e.get("discnumber")) or (int(s[1]) if s else 1)) or 1
            # Les carpetes CD1, CD2… són un sol àlbum encara que els títols difereixin.
            clau = "" if m else titol.casefold()
            grups.setdefault(clau, []).append((numero, titol, camps, pistes, e))

    caratula, valor = _tria_caratula(imatges, base, arrels)
    albums = []
    for unitats in grups.values():
        unitats.sort(key=lambda u: (u[0], u[3][0].numero if u[3] else 0))
        _, titol, camps, _, e = unitats[0]
        a = Album(titol, base, llibrets=llibrets, **classificacio)
        for numero, _, camps_u, pistes, _ in unitats:
            # Dos .cue amb el mateix número de disc: el segon passa al número lliure següent.
            while camps_u and numero in a.discos:
                numero += 1
            a.discos.setdefault(numero, []).extend(pistes)
        totes = [p for _, ps in sorted(a.discos.items()) for p in ps]
        for p in totes:
            p.compositor = p.compositor or e.get("composer", "")
        interprets = list(dict.fromkeys(p.interpret for p in totes if p.interpret))
        a.interpret = (camps.get("performer") or e.get("albumartist")
                       or (interprets[0] if len(interprets) == 1 else "")
                       or ("Diversos intèrprets" if interprets else ""))
        a.compositor = resum_compositors([p.compositor for p in totes if p.compositor])
        a.director = e.get("conductor") or ", ".join(
            dict.fromkeys(m[1].strip() for m in _DIRECTOR.finditer(a.interpret)))
        a.data = camps.get("date") or e.get("date", "")
        a.genere = camps.get("genre") or e.get("genre", "")
        a.caratula = caratula
        if valor < 40:
            amb_imatge = next((u[3][0].fitxer for u in unitats if u[4].imatge and u[3]), None)
            if amb_imatge:
                a.caratula, a.incrustada = amb_imatge, True
        for pistes in a.discos.values():
            for indexs, obra, moviments in agrupa([p.titol for p in pistes],
                                                  [p.compositor for p in pistes]):
                for i, moviment in zip(indexs, moviments):
                    pistes[i].obra_id, pistes[i].moviment = len(a.obres), moviment
                a.obres.append(obra)
        if totes:
            a.clau = totes[0].clau
            a.afegit = _data_creacio(totes[0].fitxer)
            albums.append(a)
    return albums


# --- Recorregut ------------------------------------------------------------

def _recorre(arrel):
    """Retorna ({base: {carpeta: [noms]}}, {base: signatura}, errors)."""
    arbre, estats, errors = {}, {}, []
    utils = AUDIO | IMATGE | {".cue", ".pdf"}
    for carpeta, subs, noms in os.walk(arrel, onerror=errors.append):
        subs[:] = sorted(s for s in subs if not s.startswith(".") and s != rutes.SUBCARPETA)
        bons = []
        for n in noms:
            if n.startswith(".") or _ext(n) not in utils:
                continue
            try:
                st = os.stat(os.path.join(carpeta, n))
                n.encode("utf-8")
            except (OSError, UnicodeEncodeError) as e:
                log.warning("S'omet un fitxer de %r: %s", carpeta, e)
                continue
            bons.append(n)
            estats[os.path.join(carpeta, n)] = f"{st.st_size}:{st.st_mtime_ns}"
        arbre[carpeta] = bons
    bases = {}
    for carpeta, noms in arbre.items():
        if any(_ext(n) in AUDIO for n in noms):
            es_cd = carpeta != arrel and _CARPETA_CD.match(os.path.basename(carpeta))
            bases[carpeta] = os.path.dirname(carpeta) if es_cd else carpeta
    conjunt = set(bases.values())
    grups = defaultdict(dict)
    for carpeta, noms in arbre.items():
        base = bases.get(carpeta)
        c = carpeta
        while base is None and c.startswith(arrel):
            if c in conjunt:
                base = c
            elif c == arrel:
                break
            c = os.path.dirname(c)
        if base and noms:
            grups[base][carpeta] = noms
    signatures = {}
    for base, carpetes in grups.items():
        h = hashlib.sha1(VERSIO.encode())
        for carpeta, noms in sorted(carpetes.items()):
            for n in sorted(noms):
                cami = os.path.join(carpeta, n)
                h.update(f"{os.path.relpath(cami, arrel)}\0{estats[cami]}\0".encode("utf-8", "replace"))
        signatures[base] = h.hexdigest()
    return grups, signatures, errors


def escaneja(biblioteca, progres=lambda fet, total: None, atura=lambda: False):
    """Actualitza la biblioteca. Retorna True si hi ha hagut canvis."""
    arrel = biblioteca.arrel
    if not os.path.isdir(arrel):
        raise FileNotFoundError(f"No es troba la carpeta {arrel}")
    grups, signatures, errors = _recorre(arrel)
    antigues = biblioteca.signatures()
    # Si alguna carpeta no s'ha pogut llegir, no s'esborra res: potser és un disc desconnectat.
    sobrants = [] if errors else [c for c in antigues if c not in signatures]
    if sobrants:
        biblioteca.esborra_carpetes(sobrants)
    pendents = [b for b in grups if antigues.get(b) != signatures[b]]
    entrada = biblioteca.data_entrada()
    for i, base in enumerate(pendents):
        if atura():
            break
        try:
            albums = llegeix_carpeta(base, grups[base], arrel)
            if entrada:
                for a in albums:
                    a.afegit = entrada
            biblioteca.desa_carpeta(base, signatures[base], albums)
        except Exception:  # un disc estrany no ha d'aturar tota la biblioteca
            log.exception("Error en llegir %s", base)
        progres(i + 1, len(pendents))
    return bool(sobrants or pendents)
