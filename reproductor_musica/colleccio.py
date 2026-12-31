"""La biblioteca en memòria: cerca, ordenació i edició. No depèn de la interfície."""
import os
import re
from collections import Counter, defaultdict

from .biblioteca import CAMPS_PROPIS, resum_compositors
from .categories import ajunta, compleix, separa, valors
from .text import clau_ordre, normalitza


def any_de(album):
    m = re.search(r"\d{4}", album.data or "")
    return m[0] if m else ""


def ordre_album(a):
    """Per compositor i títol; els àlbums sense compositor, per intèrpret."""
    return clau_ordre(a.compositor or a.interpret), clau_ordre(a.titol), a.clau


# Ordre dels àlbums: clau -> (nom, valor, descendent d'entrada). Un valor buit va al final.
ORDRES_ALBUM = {
    "compositor": ("Compositor", lambda a: clau_ordre(a.compositor or a.interpret), False),
    "titol": ("Títol", lambda a: clau_ordre(a.titol), False),
    "interpret": ("Intèrprets", lambda a: clau_ordre(a.interpret), False),
    "any": ("Any", any_de, False),
    "estrelles": ("Estrelles", lambda a: int(a.estrelles or 0), True),
    "afegit": ("Incorporats recentment", lambda a: a.afegit, True),
    "vegades": ("Més reproduïts", lambda a: a.vegades, True),
}


def ordena_albums(albums, ordre, invers=False):
    _, valor, descendent = ORDRES_ALBUM[ordre]
    buits = [a for a in albums if valor(a) in ("", 0, ("",))]
    plens = [a for a in albums if valor(a) not in ("", 0, ("",))]
    return sorted(plens, key=valor, reverse=descendent != invers) + buits


def interval(claus, ancora, clau):
    """Les claus entre l'àncora i la clau, totes dues incloses; sense àncora, només la clau."""
    if ancora not in claus or clau not in claus:
        return {clau}
    i, j = sorted((claus.index(ancora), claus.index(clau)))
    return set(claus[i:j + 1])


ORDRES = {
    "compositor": lambda p: clau_ordre(p.compositor),
    "obra": lambda p: clau_ordre(p.obra),
    "titol": lambda p: clau_ordre(p.nom),
    "interpret": lambda p: clau_ordre(p.interpret),
    "album": lambda p: clau_ordre(p.album.titol),
    "any": lambda p: any_de(p.album),
    "durada": lambda p: p.durada_ns,
    "vegades": lambda p: p.album.vegades,
}


def _indexa(album):
    # El compositor de l'àlbum és un resum de tots: només compta si l'ha escrit l'usuari.
    compositor = album.compositor if "compositor" in album.corregits else ""
    comu = normalitza(" ".join((album.titol, compositor, album.interpret, album.director,
                                any_de(album), album.genere, album.epoca, album.pais,
                                album.etiquetes, album.nota, album.colleccio)))
    for p in album.pistes:
        p.cerca = " ".join((normalitza(p.titol), normalitza(p.obra), normalitza(p.compositor),
                            normalitza(p.interpret), normalitza(p.nota), comu))


def carrega_pistes(biblioteca, albums):
    """Omple album.pistes. Es pot cridar des d'un fil, amb una connexió pròpia."""
    for a in albums:
        a.pistes = []
    for p in biblioteca.pistes(albums):
        p.album.pistes.append(p)
    for a in albums:
        _indexa(a)


def ordre_cd(a):
    """L'ordre dins d'una col·lecció: el de les carpetes, amb els nombres en ordre numèric."""
    return clau_ordre(a.carpeta), a.disc, clau_ordre(a.titol), a.clau


class Grup:
    """Una col·lecció de CD, que a la graella ocupa el lloc d'un sol àlbum i en té els mateixos camps."""
    estrelles = ""  # cada CD té les seves

    def __init__(self, nom):
        self.titol, self.clau = nom, f"colleccio:{nom}"
        self.membres = []  # els àlbums que passen la cerca i els filtres
        self._estat = None

    def posa(self, tots, membres):
        """tots: els àlbums de la col·lecció, en ordre. Retorna True si s'ha de tornar a dibuixar."""
        compositors = {a.compositor for a in tots} - {""}
        interprets = {a.interpret for a in tots} - {""}
        portada = next((a for a in tots if a.caratula), tots[0])
        self.membres = membres
        self.compositor = compositors.pop() if len(compositors) == 1 else resum_compositors(
            [p.compositor for a in tots for p in a.pistes or () if p.compositor]) or (
            "Diversos compositors" if compositors else "")
        self.interpret = interprets.pop() if len(interprets) == 1 else (
            "Diversos intèrprets" if interprets else "")
        self.caratula, self.incrustada = portada.caratula, portada.incrustada
        # Primer, la que s'hagi triat per a la col·lecció. Si no, la de la caixa, llevat que s'hagi canviat la del primer CD.
        triada = next((a.caratula_caixa for a in tots if a.caratula_caixa and "caratula_caixa" in a.corregits), "")
        if triada or tots[0].caratula_caixa and "caratula" not in tots[0].corregits:
            self.caratula, self.incrustada = triada or tots[0].caratula_caixa, False
        self.data = min(filter(None, map(any_de, tots)), default="")
        self.afegit = max(a.afegit for a in tots)
        self.vegades = sum(a.vegades for a in tots)
        self.total, self.cd = sum(a.cd for a in tots), sum(a.cd for a in membres)
        estat = (self.compositor, self.interpret, self.caratula, self.incrustada, self.vegades, self.total, self.cd)
        canvia, self._estat = estat != self._estat, estat
        return canvia


def de_la_mateixa_carpeta(arrel, albums, album):
    """(nom de la carpeta que conté l'àlbum, àlbums que hi ha a dins); sense nom si és la de música."""
    base = album.carpeta
    if sum(a.carpeta == base for a in albums) < 2:  # si n'hi ha uns quants a la mateixa, és aquella
        base = os.path.dirname(base)
    if album.carpeta == arrel or base == arrel:
        return "", []
    return os.path.basename(base), [a for a in albums if a.carpeta == base or a.carpeta.startswith(base + os.sep)]


def nom_proposat(arrel, albums, triats):
    """El de la col·lecció que ja tenen o, si són tots els d'una carpeta, el de la carpeta."""
    noms = {a.colleccio for a in triats} - {""}
    if noms:
        return noms.pop() if len(noms) == 1 else ""
    nom, veins = de_la_mateixa_carpeta(arrel, albums, triats[0])
    return nom if len(triats) > 1 and {id(a) for a in veins} == {id(a) for a in triats} else ""


class Colleccio:
    def __init__(self, albums=()):
        self.albums = sorted(albums, key=ordre_album)
        self._grups = {}  # nom -> Grup: es conserven perquè la graella no es torni a dibuixar sencera

    def de_colleccio(self, nom):
        """Els àlbums d'una col·lecció de CD, en ordre."""
        return sorted((a for a in self.albums if a.colleccio == nom), key=ordre_cd)

    def agrupa(self, albums, tocades=()):
        """Posa un sol Grup en lloc dels àlbums de cada col·lecció.

        Retorna (àlbums i grups, id() dels que s'han de tornar a dibuixar).
        """
        tots, visibles, solts = defaultdict(list), defaultdict(list), []
        for a in self.albums:
            if a.colleccio:
                tots[a.colleccio].append(a)
        for a in albums:
            (visibles[a.colleccio] if a.colleccio else solts).append(a)
        tocades = set(tocades)
        for nom, membres in visibles.items():
            grup = self._grups.setdefault(nom, Grup(nom))
            if grup.posa(sorted(tots[nom], key=ordre_cd), sorted(membres, key=ordre_cd)):
                tocades.add(id(grup))
            solts.append(grup)
        if visibles:
            solts.sort(key=ordre_album)
        self._grups = {nom: g for nom, g in self._grups.items() if nom in tots}
        return solts, tocades

    @property
    def completa(self):
        return all(a.pistes is not None for a in self.albums)

    def pistes(self):
        return [p for a in self.albums for p in a.pistes or ()]

    def troba(self, clau):
        return next((a for a in self.albums if a.clau == clau), None)

    def cerca(self, text, columna=None, descendent=False, filtres=None):
        """Retorna (àlbums, pistes) que contenen totes les paraules i passen els filtres."""
        paraules = normalitza(text).split()
        albums = [a for a in self.albums if compleix(a, filtres or {})]
        pistes = [p for a in albums for p in a.pistes or ()]
        if filtres and filtres.get("nota"):
            pistes = [p for p in pistes if p.nota or p.album.nota]
        compositors = (filtres or {}).get("compositor")
        if compositors:
            pistes = [p for p in pistes if p.compositor in compositors]
        if paraules:
            pistes = [p for p in pistes if all(x in p.cerca for x in paraules)]
        if paraules or compositors:
            trobats = {id(p.album) for p in pistes}
            albums = [a for a in albums if id(a) in trobats]
        if columna:
            pistes.sort(key=ORDRES[columna], reverse=descendent)
        return albums, pistes

    def pistes_regles(self, regles):
        """Pistes d'una llista automàtica, en l'ordre que hi havia en desar-la."""
        ordre, invers = regles.get("ordre"), bool(regles.get("invers"))
        per_pistes = regles.get("vista") == "pistes"
        albums, pistes = self.cerca(regles.get("text", ""), ordre if per_pistes and ordre in ORDRES else None,
                                    invers, regles.get("filtres"))
        if per_pistes or ordre not in ORDRES_ALBUM:
            return pistes
        grups = {id(a): [] for a in albums}
        for p in pistes:
            grups[id(p.album)].append(p)
        return [p for a in ordena_albums(albums, ordre, invers) for p in grups[id(a)]]

    def recompte(self, camp, text="", filtres=None):
        """Quants àlbums hi ha per a cada valor de la categoria, amb la resta de filtres posats."""
        # Les etiquetes se sumen: el recompte ja té en compte les triades.
        altres = {c: v for c, v in (filtres or {}).items() if c != camp or c == "etiquetes"}
        albums, pistes = self.cerca(text, filtres=altres)
        if camp == "compositor":  # només els de les pistes que es veurien
            return Counter(c for c, _ in {(p.compositor, id(p.album)) for p in pistes})
        return Counter(v for a in albums for v in valors(a, camp))

    def valors(self, camp):
        if camp == "compositor":
            return {p.compositor for p in self.pistes()} - {""}
        return {v for a in self.albums for v in valors(a, camp)} - {""}

    def posa_reproduccions(self, clau, vegades):
        """Actualitza el recompte de l'àlbum. Retorna els objectes tocats, com «rellegeix»."""
        tocats = [a for a in self.albums if a.clau == clau]
        for a in tocats:
            a.vegades = vegades
        return {id(x) for a in tocats for x in (a, *(a.pistes or ()))}

    def rellegeix(self, biblioteca, claus):
        """Actualitza, sense canviar els objectes, els àlbums amb alguna d'aquestes claus."""
        tocats = {a.id: a for a in self.albums
                  if a.clau in claus or any(p.clau in claus for p in a.pistes or ())}
        nous = biblioteca.albums(tocats)
        carrega_pistes(biblioteca, nous)
        for nou in nous:
            vell = tocats[nou.id]
            velles = {p.clau: p for p in vell.pistes or ()}
            pistes = []
            for p in nou.pistes:
                p.album = vell
                if objecte := velles.get(p.clau):
                    for camp in p.__slots__:
                        setattr(objecte, camp, getattr(p, camp))
                    p = objecte
                pistes.append(p)
            vell.__dict__.update({**nou.__dict__, "pistes": pistes})
        self.albums.sort(key=ordre_album)
        return {id(x) for a in tocats.values() for x in (a, *a.pistes)}


# --- Canvis que demana l'editor --------------------------------------------

def canvis_pistes(pistes, valors):
    return [("pista", p.clau, camp, valor) for p in pistes for camp, valor in valors.items()]


def canvis_album(album, valors):
    canvis = [("album", album.clau, camp, valor) for camp, valor in valors.items()]
    # Si totes les pistes comparteixen compositor o intèrpret, segueixen el de l'àlbum.
    for camp in ("compositor", "interpret"):
        if camp in valors and len({getattr(p, camp) for p in album.pistes or ()}) == 1:
            canvis += canvis_pistes(album.pistes, {camp: valors[camp]})
    return canvis


def canvis_etiquetes(albums, afegeix="", treu=""):
    fora = {normalitza(e) for e in separa(treu)}
    canvis = []
    for a in albums:
        noves = ajunta([e for e in separa(a.etiquetes) if normalitza(e) not in fora] + separa(afegeix))
        if noves != a.etiquetes:
            canvis.append(("album", a.clau, "etiquetes", noves or None))
    return canvis


def canvis_estrelles(albums, quantes):
    """quantes: d'1 a 5, o 0 per treure la valoració."""
    nou = str(quantes) if quantes else ""
    return [("album", a.clau, "estrelles", nou or None) for a in albums if a.estrelles != nou]


def canvis_colleccio(albums, nom, reanomena=False):
    """Posa els àlbums a la col·lecció; sense nom, els en treu, encara que surti de les carpetes.

    Si no es tracta de canviar-li el nom, la caràtula triada per a l'antiga no va amb els àlbums.
    """
    canviats = [a for a in albums if a.colleccio != nom]
    return [("album", a.clau, "colleccio", None if nom == a.caixa else nom) for a in canviats] + [
        ("album", a.clau, "caratula_caixa", None) for a in canviats
        if not reanomena and "caratula_caixa" in a.corregits]


def es_caixa(albums):
    """Els àlbums són els CD d'una sola carpeta, que també es poden llegir com un sol àlbum?"""
    return bool(albums) and bool(albums[0].caixa) and len({(a.carpeta, a.caixa) for a in albums}) == 1


def canvis_ajunta(albums):
    """Perquè els CD d'una caixa, en ordre, siguin un sol àlbum. Si s'ha canviat el nom de la col·lecció, l'hereta."""
    canvis, nom = [], albums[0].colleccio
    for a in albums:
        canvis.append(("album", a.clau, "separa", "0"))
        if "colleccio" in a.corregits:
            canvis.append(("album", a.clau, "colleccio", None))
    if "titol" in albums[0].corregits or nom != albums[0].caixa:
        canvis.append(("album", albums[0].clau, "titol", nom or albums[0].caixa))
    return canvis


def claus_cd(album):
    """La clau de la primera pista de cada CD: la que tindria si fos un àlbum."""
    claus = {}
    for p in album.pistes:
        claus.setdefault(p.disc, p.clau)
    return list(claus.values())


def canvi_nota(ambit, element, text):
    text = text.strip()
    return [] if text == element.nota else [(ambit, element.clau, "nota", text or None)]


def restaura(ambit, elements):
    """Treu les correccions. Les etiquetes, les notes, les estrelles i les col·leccions, no: es perdria el que ha escrit l'usuari."""
    return [(ambit, x.clau, camp, None) for x in elements for camp in x.corregits
            if camp not in CAMPS_PROPIS]
