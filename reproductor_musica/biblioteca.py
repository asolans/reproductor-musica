"""Base de dades SQLite de la biblioteca.

Viu dins de la carpeta de música i hi desa els camins relatius, perquè la carpeta es pugui moure.
Cap a fora, els camins sempre són absoluts.
"""
import hashlib
import json
import os
import shutil
import sqlite3
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from . import rutes

VERSIO_ESQUEMA = 6
# Taules que es poden refer llegint la música. La resta, mai: és feina de l'usuari.
_DERIVADES = ("pista", "obra", "disc", "album", "carpeta")
CAMPS_ALBUM = ("titol", "compositor", "interpret", "director", "data", "genere", "caratula",
               "epoca", "pais", "etiquetes", "nota", "estrelles", "colleccio",
               "caratula_caixa",  # la que s'ha triat per a la col·lecció: la tenen tots els seus CD
               "separa")  # separa: si els CD de la caixa van separats («1») o són un sol àlbum («0»)
CAMPS_PISTA = ("titol", "obra", "compositor", "interpret", "nota")
CAMPS_PROPIS = ("etiquetes", "nota", "estrelles", "colleccio", "caratula_caixa", "separa")  # els escriu l'usuari: no corregeixen cap dada dels fitxers

CAMPS_IMATGE = ("caratula", "caratula_caixa")  # el valor és el camí d'una còpia de la imatge

ESQUEMA = """
-- Llistes d'escolta. «regles» (JSON) defineix les automàtiques; NULL: feta a mà.
CREATE TABLE IF NOT EXISTS llista(
    id INTEGER PRIMARY KEY AUTOINCREMENT, nom TEXT NOT NULL, regles TEXT);
CREATE TABLE IF NOT EXISTS llista_pista(
    llista_id INTEGER NOT NULL REFERENCES llista(id) ON DELETE CASCADE,
    posicio INTEGER NOT NULL, clau TEXT NOT NULL, descripcio TEXT NOT NULL,
    PRIMARY KEY(llista_id, posicio)) WITHOUT ROWID;
-- Primera data coneguda de cada àlbum: no canvia encara que es copiï a un altre disc.
CREATE TABLE IF NOT EXISTS incorporacio(clau TEXT PRIMARY KEY, data INTEGER NOT NULL) WITHOUT ROWID;
-- Quantes vegades s'ha reproduït cada àlbum.
CREATE TABLE IF NOT EXISTS reproduccio(clau TEXT PRIMARY KEY, vegades INTEGER NOT NULL) WITHOUT ROWID;
-- Correccions de l'usuari. «clau» identifica l'àudio, no la fila: sobreviu als escanejos.
CREATE TABLE IF NOT EXISTS correccio(
    ambit TEXT NOT NULL, clau TEXT NOT NULL, camp TEXT NOT NULL, valor TEXT NOT NULL,
    PRIMARY KEY(ambit, clau, camp)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS config(clau TEXT PRIMARY KEY, valor TEXT);
CREATE TABLE IF NOT EXISTS carpeta(cami TEXT PRIMARY KEY, signatura TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS album(
    id INTEGER PRIMARY KEY,
    carpeta TEXT NOT NULL REFERENCES carpeta(cami) ON DELETE CASCADE,
    clau TEXT NOT NULL,
    titol TEXT NOT NULL, compositor TEXT, interpret TEXT, director TEXT,
    data TEXT, genere TEXT, epoca TEXT, pais TEXT,
    caratula TEXT, incrustada INTEGER NOT NULL DEFAULT 0, llibrets TEXT NOT NULL DEFAULT '[]',
    caixa TEXT NOT NULL DEFAULT '', caratula_caixa TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS disc(
    id INTEGER PRIMARY KEY,
    album_id INTEGER NOT NULL REFERENCES album(id) ON DELETE CASCADE,
    numero INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS obra(
    id INTEGER PRIMARY KEY,
    album_id INTEGER NOT NULL REFERENCES album(id) ON DELETE CASCADE,
    titol TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS pista(
    id INTEGER PRIMARY KEY,
    disc_id INTEGER NOT NULL REFERENCES disc(id) ON DELETE CASCADE,
    obra_id INTEGER REFERENCES obra(id) ON DELETE SET NULL,
    clau TEXT NOT NULL,
    numero INTEGER NOT NULL, titol TEXT NOT NULL, moviment TEXT,
    interpret TEXT, compositor TEXT,
    fitxer TEXT NOT NULL, inici_ns INTEGER NOT NULL,
    final_ns INTEGER,             -- NULL: fins al final del fitxer
    durada_ns INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS album_carpeta ON album(carpeta);
CREATE INDEX IF NOT EXISTS disc_album ON disc(album_id);
CREATE INDEX IF NOT EXISTS obra_album ON obra(album_id);
CREATE INDEX IF NOT EXISTS pista_clau ON pista(clau);
CREATE INDEX IF NOT EXISTS pista_disc ON pista(disc_id);
CREATE INDEX IF NOT EXISTS pista_obra ON pista(obra_id);
"""


@dataclass(slots=True, eq=False)
class Pista:
    numero: int
    titol: str
    fitxer: str
    durada_ns: int
    inici_ns: int = 0
    final_ns: int | None = None
    interpret: str = ""
    compositor: str = ""
    moviment: str = ""
    obra: str = ""
    obra_id: int | None = None
    disc: int = 1
    clau: str = ""
    album: object = None
    corregits: tuple = ()
    nota: str = ""
    cerca: str = ""

    @property
    def nom(self):
        """Títol que es mostra: dins d'una obra, només el moviment."""
        return (self.moviment if self.obra else "") or self.titol


@dataclass(eq=False)
class Album:
    titol: str
    carpeta: str
    compositor: str = ""
    interpret: str = ""
    director: str = ""
    data: str = ""
    genere: str = ""
    epoca: str = ""
    pais: str = ""
    etiquetes: str = ""                         # separades per comes; només les posa l'usuari
    caratula: str = ""
    incrustada: bool = False
    llibrets: list = field(default_factory=list)
    nota: str = ""
    estrelles: str = ""                         # d'"1" a "5"; buit: sense valorar
    colleccio: str = ""                         # nom de la col·lecció de CD on l'ha posat l'usuari
    caixa: str = ""                             # la col·lecció que surt de les carpetes CD01, CD02…
    caratula_caixa: str = ""
    separa: str = ""
    disc: int = 1                               # el número del primer disc
    afegit: int = 0                             # segons des de 1970
    vegades: int = 0                            # quants cops s'ha reproduït
    id: int = 0
    cd: int = 0                                 # quants discos té
    clau: str = ""
    corregits: tuple = ()
    pistes: list | None = None                  # es carreguen quan calen
    discos: dict = field(default_factory=dict)   # número -> [Pista], només en escanejar
    obres: list = field(default_factory=list)    # títols; Pista.obra_id n'és l'índex

    @property
    def membres(self):
        """Els àlbums que representa a la graella: només ell. Vegeu «colleccio.Grup»."""
        return [self]


def resum_compositors(noms):
    compte = Counter(noms).most_common()
    if len(compte) <= 2:
        return ", ".join(dict.fromkeys(noms))
    principal, vegades = compte[0]
    return f"{principal} i altres" if vegades * 2 > len(noms) else "Diversos compositors"


class Biblioteca:
    def __init__(self, arrel):
        """arrel: la carpeta de música, ja preparada amb rutes.prepara."""
        self.arrel = os.path.abspath(arrel)
        self._prefix = os.path.join(self.arrel, "")
        self.con = sqlite3.connect(rutes.base_dades(self.arrel), timeout=30)
        try:
            self._prepara()
        except BaseException:
            self.con.close()
            raise

    def _prepara(self):
        self.con.row_factory = sqlite3.Row
        try:
            self.con.execute("PRAGMA journal_mode=WAL")
        except sqlite3.OperationalError:  # alguns discs de xarxa no l'admeten
            self.con.execute("PRAGMA journal_mode=DELETE")
        self.con.execute("PRAGMA synchronous=NORMAL")
        self.con.execute("PRAGMA foreign_keys=ON")
        if self.con.execute("PRAGMA user_version").fetchone()[0] != VERSIO_ESQUEMA:
            for taula in _DERIVADES:
                self.con.execute(f"DROP TABLE IF EXISTS {taula}")
        self.con.executescript(ESQUEMA)
        self.con.execute(f"PRAGMA user_version={VERSIO_ESQUEMA}")

    def tanca(self):
        self.con.close()

    # Camins: relatius a la base de dades, absoluts a la resta del programa
    def relatiu(self, cami):
        if cami == self.arrel:
            return "."
        return cami.removeprefix(self._prefix)

    def absolut(self, cami):
        if cami == ".":
            return self.arrel
        return self._prefix + cami if cami else ""

    # Configuració
    def config(self, clau, defecte=None):
        fila = self.con.execute("SELECT valor FROM config WHERE clau=?", (clau,)).fetchone()
        return fila[0] if fila else defecte

    def desa_config(self, clau, valor):
        with self.con:
            self.con.execute("INSERT OR REPLACE INTO config VALUES(?,?)", (clau, str(valor)))

    def treu_config(self, clau):
        with self.con:
            self.con.execute("DELETE FROM config WHERE clau=?", (clau,))

    # Escriptura (escàner)
    def signatures(self):
        return {self.absolut(c): s for c, s in self.con.execute("SELECT cami, signatura FROM carpeta")}

    def esborra_carpetes(self, camins):
        with self.con:
            self.con.executemany("DELETE FROM carpeta WHERE cami=?", [(self.relatiu(c),) for c in camins])

    def data_entrada(self):
        """La data dels àlbums que entrin ara: sempre posterior a totes les desades.

        None si la biblioteca és nova: llavors val la de creació de cada fitxer, perquè no quedin
        tots iguals. Després no serveix: un CD baixat ahir i mogut avui aquí conserva la d'ahir.
        """
        ultima = self.con.execute("SELECT MAX(data) FROM incorporacio").fetchone()[0]
        return None if ultima is None else max(int(time.time()), ultima + 1)

    def desa_carpeta(self, cami, signatura, albums):
        c, cami = self.con, self.relatiu(cami)
        with c:
            c.execute("DELETE FROM carpeta WHERE cami=?", (cami,))
            c.execute("INSERT INTO carpeta VALUES(?,?)", (cami, signatura))
            for a in albums:
                c.execute("INSERT OR IGNORE INTO incorporacio VALUES(?,?)", (a.clau, a.afegit))
                a.id = c.execute(
                    "INSERT INTO album(carpeta,clau,titol,compositor,interpret,director,data,genere,epoca,pais,"
                    "caratula,incrustada,llibrets,caixa,caratula_caixa) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (cami, a.clau, a.titol, a.compositor, a.interpret, a.director, a.data, a.genere,
                     a.epoca, a.pais,
                     self.relatiu(a.caratula), a.incrustada,
                     json.dumps([self.relatiu(x) for x in a.llibrets]), a.caixa,
                     self.relatiu(a.caratula_caixa))).lastrowid
                if a.caixa:  # que continuïn separats encara que se n'esborrin o se'n copiïn només uns quants
                    c.execute("INSERT OR IGNORE INTO correccio VALUES('album',?,'separa','1')", (a.clau,))
                obres = [c.execute("INSERT INTO obra(album_id,titol) VALUES(?,?)",
                                   (a.id, o)).lastrowid for o in a.obres]
                for numero, pistes in sorted(a.discos.items()):
                    disc = c.execute("INSERT INTO disc(album_id,numero) VALUES(?,?)",
                                     (a.id, numero)).lastrowid
                    c.executemany(
                        "INSERT INTO pista(clau,disc_id,obra_id,numero,titol,moviment,interpret,"
                        "compositor,fitxer,inici_ns,final_ns,durada_ns) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                        [(p.clau, disc, None if p.obra_id is None else obres[p.obra_id], p.numero, p.titol,
                          p.moviment, p.interpret, p.compositor, self.relatiu(p.fitxer), p.inici_ns, p.final_ns,
                          p.durada_ns) for p in pistes])

    # Correccions de l'usuari
    def _correccions(self, ambit):
        taula = defaultdict(dict)
        for clau, camp, valor in self.con.execute(
                "SELECT clau,camp,valor FROM correccio WHERE ambit=?", (ambit,)):
            taula[clau][camp] = valor
        return taula

    def separats(self):
        """{clau: «1» o «0»} dels CD que se sap si van separats o en un sol àlbum. Per a l'escàner."""
        return dict(self.con.execute("SELECT clau,valor FROM correccio WHERE ambit='album' AND camp='separa'"))

    def canvis_separa(self, album, claus):
        """Correccions perquè cada CD de l'àlbum en sigui un. claus: la de la primera pista de cada CD.

        La classificació corregida passa a tots els CD, i el títol, a la col·lecció.
        """
        fets, canvis = self._correccions("album"), [("album", k, "separa", "1") for k in claus]
        seus = fets.get(album.clau, {})
        for camp in ("compositor", "interpret", "director", "data", "genere", "epoca", "pais", "etiquetes"):
            if camp in seus:
                canvis += [("album", k, camp, seus[camp]) for k in claus if camp not in fets.get(k, {})]
        nom = seus.get("colleccio") or seus.get("titol")
        if nom:
            canvis += [("album", k, "colleccio", nom) for k in claus]
        if "titol" in seus:
            canvis.append(("album", album.clau, "titol", None))
        return canvis

    def torna_a_llegir(self, carpetes):
        """La propera lectura no es fiarà del que hi ha desat d'aquestes carpetes."""
        with self.con:
            self.con.executemany("UPDATE carpeta SET signatura='' WHERE cami=?",
                                 [(self.relatiu(c),) for c in carpetes])

    def desa_correccions(self, canvis):
        """canvis: [(àmbit, clau, camp, valor)]; el valor None treu la correcció.

        Retorna els canvis que ho desfan.
        """
        copies = {v: self._desa_caratula(v) for v in {v for _, _, camp, v in canvis if camp in CAMPS_IMATGE and v}}
        canvis = [(a, k, camp, copies[v] if camp in CAMPS_IMATGE and v else v)
                  for a, k, camp, v in canvis]
        desfer = []
        with self.con as c:
            for ambit, clau, camp, valor in canvis:
                assert camp in (CAMPS_ALBUM if ambit == "album" else CAMPS_PISTA)
                fila = c.execute("SELECT valor FROM correccio WHERE ambit=? AND clau=? AND camp=?",
                                 (ambit, clau, camp)).fetchone()
                desfer.append((ambit, clau, camp, fila[0] if fila else None))
                if valor is None:
                    c.execute("DELETE FROM correccio WHERE ambit=? AND clau=? AND camp=?",
                              (ambit, clau, camp))
                else:
                    c.execute("INSERT OR REPLACE INTO correccio VALUES(?,?,?,?)",
                              (ambit, clau, camp, valor))
        return desfer[::-1]

    def suma_reproduccio(self, clau):
        """Compta una reproducció més de l'àlbum. Retorna quantes en té."""
        with self.con as c:
            c.execute("INSERT INTO reproduccio VALUES(?,1) ON CONFLICT(clau) DO UPDATE SET vegades=vegades+1",
                      (clau,))
        return self.con.execute("SELECT vegades FROM reproduccio WHERE clau=?", (clau,)).fetchone()[0]

    def oblida(self, albums):
        """Treu els àlbums i tot el que l'usuari n'havia escrit. No es pot desfer.

        Si hi ha una altra còpia del mateix àudio, les dades es queden perquè també són seves.
        A les llistes d'escolta, les posicions es conserven com a pistes que no es troben.
        """
        with self.con as c:
            for a in albums:
                c.execute("DELETE FROM album WHERE clau=? AND carpeta=?", (a.clau, self.relatiu(a.carpeta)))
            caratules = set()
            for ambit, claus in (("album", {a.clau for a in albums}),
                                 ("pista", {p.clau for a in albums for p in a.pistes})):
                for clau in claus:
                    if c.execute(f"SELECT 1 FROM {ambit} WHERE clau=?", (clau,)).fetchone():
                        continue
                    caratules |= {f[0] for f in c.execute(
                        "SELECT valor FROM correccio WHERE ambit=? AND clau=? AND camp IN (?,?)",
                        (ambit, clau, *CAMPS_IMATGE))}
                    c.execute("DELETE FROM correccio WHERE ambit=? AND clau=?", (ambit, clau))
                    if ambit == "album":
                        c.execute("DELETE FROM incorporacio WHERE clau=?", (clau,))
                        c.execute("DELETE FROM reproduccio WHERE clau=?", (clau,))
            caratules -= {f[0] for f in c.execute("SELECT valor FROM correccio WHERE camp IN (?,?)", CAMPS_IMATGE)}
        for valor in caratules:  # còpies de les imatges triades a mà
            cami = self.absolut(valor)
            if os.path.dirname(cami) == str(rutes.caratules(self.arrel)) and os.path.isfile(cami):
                os.remove(cami)

    def trasllada(self, vell, nou, ultim):
        """La carpeta «vell» ara és «nou»: en canvia els camins i les claus que en depenen.

        Tot en una sola transacció, amb les dades per desfer-ho (ultim) i la fi de l'anotació.
        """
        v, n = self.relatiu(vell), self.relatiu(nou)

        def dins(camp, prefix):
            """Condició que fa servir els índexs: «0» és el caràcter que va després de «/»."""
            return f"{camp}>=? AND {camp}<?", (prefix + "/", prefix + "0")

        def canvia(taula, camp, abans, despres, on="1", valors=()):
            condicio, limits = dins(camp, abans)
            c.execute(f"UPDATE {taula} SET {camp}=?||substr({camp},?) WHERE {condicio} AND {on}",
                      (despres, len(abans) + 1, *limits, *valors))
        kv, kn = f"cami:{v}", f"cami:{n}"
        with self.con as c:
            # Restes d'uns fitxers que eren al lloc nou i ja no hi són: no s'han de barrejar.
            for taula, on in (("correccio", "ambit='album' AND "), ("correccio", "ambit='pista' AND "),
                              ("incorporacio", ""), ("reproduccio", "")):
                condicio, limits = dins("clau", kn)
                c.execute(f"DELETE FROM {taula} WHERE {on}{condicio}", limits)
            canvia("correccio", "clau", kv, kn, "ambit='album'")
            canvia("correccio", "clau", kv, kn, "ambit='pista'")
            for taula in ("incorporacio", "reproduccio", "llista_pista", "album", "pista"):
                canvia(taula, "clau", kv, kn)
            condicio, limits = dins("cami", v)
            for cami, signatura in c.execute(
                    f"SELECT cami,signatura FROM carpeta WHERE cami=? OR {condicio}", (v, *limits)).fetchall():
                desti = n + cami[len(v):]
                c.execute("INSERT OR REPLACE INTO carpeta VALUES(?,?)", (desti, signatura))
                for i, llibrets in c.execute("SELECT id,llibrets FROM album WHERE carpeta=?", (cami,)).fetchall():
                    nous = [n + x[len(v):] if x.startswith(v + "/") else x for x in json.loads(llibrets)]
                    c.execute("UPDATE album SET carpeta=?,llibrets=? WHERE id=?", (desti, json.dumps(nous), i))
                    canvia("album", "caratula", v, n, "id=?", (i,))
                    canvia("album", "caratula_caixa", v, n, "id=?", (i,))
                    canvia("pista", "fitxer", v, n, "disc_id IN (SELECT id FROM disc WHERE album_id=?)", (i,))
                c.execute("DELETE FROM carpeta WHERE cami=?", (cami,))
            cua = json.loads(self.config("cua", "[]"))
            c.execute("INSERT OR REPLACE INTO config VALUES('cua',?)", (json.dumps(
                [kn + k[len(kv):] if k.startswith(kv + "/") else k for k in cua]),))
            c.execute("INSERT OR REPLACE INTO config VALUES('ultim_trasllat',?)", (json.dumps(ultim),))
            c.execute("DELETE FROM config WHERE clau='trasllat'")

    def _desa_caratula(self, cami):
        """Copia la imatge triada amb les dades: l'original es pot moure o ser fora de la música."""
        if not os.path.isabs(cami):
            return cami  # ja hi és: es desfà un canvi
        with open(cami, "rb") as f:
            imatge = f.read()
        nom = hashlib.sha1(imatge).hexdigest() + os.path.splitext(cami)[1].lower()
        desti = rutes.caratules(self.arrel) / nom
        if not desti.exists():
            desti.parent.mkdir(exist_ok=True)
            provisional = desti.with_name(nom + ".tmp")
            provisional.write_bytes(imatge)
            os.replace(provisional, desti)
        return self.relatiu(str(desti))

    # Llistes d'escolta. El contingut és [(clau de la pista, descripció)]
    def llistes(self):
        """[(id, nom, quantes pistes, regles)]; les regles són None si és feta a mà."""
        return [(i, nom, n, json.loads(regles) if regles else None) for i, nom, n, regles in self.con.execute(
            "SELECT id,nom,(SELECT COUNT(*) FROM llista_pista WHERE llista_id=id),regles FROM llista")]

    def crea_llista(self, nom, contingut=(), id_llista=None, regles=None):
        with self.con as c:
            nou = c.execute("INSERT INTO llista(id,nom,regles) VALUES(?,?,?)",
                            (id_llista, nom, json.dumps(regles) if regles else None)).lastrowid
            self._omple_llista(nou, contingut)
        return nou

    def reanomena_llista(self, id_llista, nom):
        with self.con as c:
            c.execute("UPDATE llista SET nom=? WHERE id=?", (nom, id_llista))

    def desa_regles(self, id_llista, regles):
        with self.con as c:
            c.execute("UPDATE llista SET regles=? WHERE id=?", (json.dumps(regles), id_llista))

    def esborra_llista(self, id_llista):
        with self.con as c:
            c.execute("DELETE FROM llista WHERE id=?", (id_llista,))

    def contingut_llista(self, id_llista):
        return [tuple(f) for f in self.con.execute(
            "SELECT clau,descripcio FROM llista_pista WHERE llista_id=? ORDER BY posicio", (id_llista,))]

    def desa_contingut(self, id_llista, contingut):
        with self.con as c:
            c.execute("DELETE FROM llista_pista WHERE llista_id=?", (id_llista,))
            self._omple_llista(id_llista, contingut)

    def _omple_llista(self, id_llista, contingut):
        self.con.executemany("INSERT INTO llista_pista VALUES(?,?,?,?)",
                             [(id_llista, i, clau, text) for i, (clau, text) in enumerate(contingut)])

    def copia_correccions(self, nova, albums, pistes, creats=None):
        """Copia a una altra biblioteca el que l'usuari ha escrit d'aquests àudios i les reproduccions.

        albums i pistes: conjunts de claus. El que l'altra ja en tingui escrit no es canvia. A la llista
        «creats» s'hi afegeixen les caràtules copiades.
        """
        with nova.con as c:
            for ambit, claus in (("album", albums), ("pista", pistes)):
                for clau, camp, valor in self.con.execute(
                        "SELECT clau,camp,valor FROM correccio WHERE ambit=?", (ambit,)):
                    if clau not in claus:
                        continue
                    if camp in CAMPS_IMATGE and valor:
                        origen, desti = self.absolut(valor), nova.absolut(valor)
                        if not os.path.isfile(origen):
                            continue
                        if not os.path.exists(desti):
                            os.makedirs(os.path.dirname(desti), exist_ok=True)
                            if creats is not None:
                                creats.append(desti)
                            shutil.copyfile(origen, desti)
                    c.execute("INSERT OR IGNORE INTO correccio VALUES(?,?,?,?)", (ambit, clau, camp, valor))
            c.executemany("INSERT OR IGNORE INTO reproduccio VALUES(?,?)",
                          [tuple(f) for f in self.con.execute("SELECT clau,vegades FROM reproduccio")
                           if f[0] in albums])

    def copia_dades(self, nova, albums, pistes):
        """Com «copia_correccions», per a una biblioteca acabada de crear: també les dates i les llistes.

        De les llistes fetes a mà només hi van aquestes pistes, i
        les que quedarien buides no es creen; les automàtiques hi van totes, perquè són regles.
        """
        self.copia_correccions(nova, albums, pistes)
        with nova.con as c:
            c.executemany("INSERT OR REPLACE INTO incorporacio VALUES(?,?)",
                          [f for f in self.con.execute("SELECT clau,data FROM incorporacio") if f[0] in albums])
        for i, nom, _, regles in self.llistes():
            contingut = [f for f in self.contingut_llista(i) if f[0] in pistes]
            if regles or contingut:
                nova.crea_llista(nom, contingut, regles=regles)

    # Lectura
    def albums(self, ids=None, sense=()):
        """Tots els àlbums, o només els que tenen aquests identificadors. sense: correccions que no s'hi apliquen."""
        filtre = "" if ids is None else f" WHERE id IN ({','.join(str(int(i)) for i in ids)})"
        files = self.con.execute(
            "SELECT id,clau,carpeta,titol,compositor,interpret,director,data,genere,epoca,pais,caratula,"
            "incrustada,llibrets,caixa,caixa AS colleccio,caratula_caixa,"
            "COALESCE((SELECT MIN(numero) FROM disc WHERE album_id=album.id),1) AS disc,COALESCE((SELECT i.data FROM incorporacio i "
            "WHERE i.clau=album.clau),0) AS afegit,"
            "COALESCE((SELECT r.vegades FROM reproduccio r WHERE r.clau=album.clau),0) AS vegades,"
            "(SELECT COUNT(*) FROM disc WHERE album_id=album.id) AS cd FROM album" + filtre)
        albums = [Album(**{**dict(f), "carpeta": self.absolut(f["carpeta"]),
                           "caratula": self.absolut(f["caratula"]),
                           "caratula_caixa": self.absolut(f["caratula_caixa"]),
                           "llibrets": [self.absolut(x) for x in json.loads(f["llibrets"])],
                           "incrustada": bool(f["incrustada"])}) for f in files]
        # Si s'ha corregit el compositor d'alguna pista, el de l'àlbum es torna a calcular.
        recalcula = {f[0] for f in self.con.execute(
            "SELECT DISTINCT d.album_id FROM correccio c JOIN pista p ON p.clau=c.clau "
            "JOIN disc d ON d.id=p.disc_id WHERE c.ambit='pista' AND c.camp='compositor'"
            + filtre.replace(" WHERE id", " AND d.album_id"))}
        if recalcula:
            noms = defaultdict(list)
            for p in self.pistes([a for a in albums if a.id in recalcula]):
                noms[p.album.id].append(p.compositor)
            for a in albums:
                if a.id in noms:
                    a.compositor = resum_compositors([n for n in noms[a.id] if n])
        correccions = self._correccions("album")
        for a in albums if correccions else ():
            canvis = {c: v for c, v in correccions.get(a.clau, {}).items() if c not in sense}
            if canvis:
                a.corregits = tuple(canvis)
                for camp, valor in canvis.items():
                    if camp not in CAMPS_IMATGE:
                        setattr(a, camp, valor)
                    elif os.path.isfile(self.absolut(valor)):
                        setattr(a, camp, self.absolut(valor))
                        if camp == "caratula":
                            a.incrustada = False
        return albums

    def pistes(self, albums):
        """Pistes dels àlbums donats, en l'ordre dels àlbums i de cada disc."""
        albums = list(albums)
        per_id = {a.id: (i, a) for i, a in enumerate(albums)}
        consulta = (
            "SELECT p.clau,p.numero,p.titol,p.fitxer,p.durada_ns,p.inici_ns,p.final_ns,p.interpret,"
            "p.compositor,p.moviment,p.obra_id,COALESCE(o.titol,''),d.numero,d.album_id "
            "FROM pista p JOIN disc d ON d.id=p.disc_id LEFT JOIN obra o ON o.id=p.obra_id ")
        ordre = "ORDER BY d.album_id,d.numero,p.id"
        if len(albums) <= 500:
            files = self.con.execute(
                f"{consulta} WHERE d.album_id IN ({','.join('?' * len(albums))}) {ordre}", list(per_id))
        else:
            files = self.con.execute(consulta + ordre)
        files.row_factory = None
        correccions = self._correccions("pista")
        grups = [[] for _ in albums]
        for (clau, numero, titol, fitxer, durada, inici, final, interpret, compositor, moviment,
             obra_id, obra, disc, album_id) in files:
            if album_id not in per_id:
                continue
            i, album = per_id[album_id]
            p = Pista(numero, titol, self._prefix + fitxer, durada, inici, final, interpret or "", compositor or "",
                      moviment or "", obra, obra_id, disc, clau, album)
            if canvis := correccions.get(clau):
                p.corregits = tuple(canvis)
                for camp, valor in canvis.items():
                    setattr(p, camp, valor)
                if "titol" in canvis:
                    p.moviment = p.titol
                if "obra" in canvis:
                    p.obra_id = None
            grups[i].append(p)
        return [p for g in grups for p in g]
