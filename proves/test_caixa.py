"""Proves de les caixes de molts CD: carpetes CD01, CD02… que es llegeixen com una col·lecció."""
import shutil
import tempfile
import unittest
from pathlib import Path

import test_nucli

from reproductor_musica import copia, esborra, escaner, rutes, trasllat
from reproductor_musica.biblioteca import Biblioteca
from reproductor_musica.colleccio import (
    Colleccio, canvis_ajunta, canvis_colleccio, carrega_pistes, claus_cd, es_caixa)

CUE = '''PERFORMER "Intèrpret {n}"
TITLE "Integral - CD{n}{cua}"
FILE "so.wav" WAVE
  TRACK 01 AUDIO
    TITLE "Trio No.{n} - I. Allegro"
    INDEX 01 00:00:00
  TRACK 02 AUDIO
    TITLE "Trio No.{n} - II. Adagio"
    INDEX 01 00:01:00
'''


class Caixa(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.motlle = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.motlle)
        test_nucli.fes_flac(cls.motlle / "so.flac")
        cls.so = (cls.motlle / "so.flac").read_bytes()

    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.d)
        self.musica = self.d / "musica"
        self.caixa = self.musica / "Barroc" / "La caixa"
        self.musica.mkdir()
        rutes.prepara(self.musica)
        self.b = Biblioteca(self.musica)
        self.addCleanup(self.b.tanca)

    def fes(self, *numeros, nom="CD{n} - Integral", cua=""):
        for n in numeros:
            c = self.caixa / nom.format(n=n)
            c.mkdir(parents=True)
            so = bytearray(self.so)
            so[26:42] = bytes([n]) * 16  # l'empremta de l'àudio
            (c / "so.flac").write_bytes(so)
            (c / "so.cue").write_text(CUE.format(n=n, cua=cua and f" - {cua} {n}"))

    def imatges(self, *camins):
        for cami in camins:
            f = self.caixa / "Scans" / cami
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(b"x")

    def llegeix(self, b=None):
        b = b or self.b
        escaner.escaneja(b)
        self.c = Colleccio(b.albums())
        carrega_pistes(b, self.c.albums)
        return self.c.de_colleccio("La caixa")

    def reparteix(self, canvis):
        desfer = self.b.desa_correccions(canvis)
        self.b.torna_a_llegir([str(self.caixa)])
        return desfer

    def test_es_llegeix_com_una_colleccio(self):
        self.fes(*range(1, 13))
        self.imatges("CD02/CD02 - Back.jpg", "CD02/CD02 - Front.jpg", "Box/Front.jpg", "CD02/notes.pdf", "tot.pdf")
        cds = self.llegeix()
        self.assertEqual([a.disc for a in cds], list(range(1, 13)))  # el 2 abans del 10
        self.assertEqual([(a.titol, a.interpret, a.cd, a.epoca) for a in cds[:2]],
                         [("CD 1 · Trio No.1", "Intèrpret 1", 1, "Barroc"), ("CD 2 · Trio No.2", "Intèrpret 2", 1, "Barroc")])
        self.assertTrue(cds[1].caratula.endswith("CD02 - Front.jpg"))
        self.assertTrue(cds[0].caratula.endswith("Box/Front.jpg"))  # no en té de pròpia
        self.assertEqual([len(a.llibrets) for a in cds[:2]], [1, 2])
        [grup], _ = self.c.agrupa(self.c.albums)
        self.assertEqual((grup.titol, grup.total), ("La caixa", 12))
        self.assertTrue(grup.caratula.endswith("Box/Front.jpg"))
        self.assertFalse(escaner.escaneja(self.b))

    def test_titols_propis(self):
        self.fes(*range(1, 11), cua="Volum")
        self.assertEqual(self.llegeix()[9].titol, "CD 10 · Volum 10")
        shutil.rmtree(self.caixa)
        self.fes(*range(1, 11), nom="CD {n} - Concert {n}")
        self.assertEqual(self.llegeix()[9].titol, "CD 10 · Concert 10")

    def test_pocs_cd_son_un_sol_album(self):
        self.fes(*range(1, 10))
        self.assertEqual(self.llegeix(), [])
        [a] = self.c.albums
        self.assertEqual((a.titol, a.cd, a.caixa), ("Integral", 9, ""))
        self.fes(10)
        self.assertEqual(len(self.llegeix()), 10)

    def test_es_pot_triar(self):
        self.fes(1, 2, 3)
        self.llegeix()
        [a] = self.c.albums
        self.b.desa_correccions([("album", a.clau, "titol", "Els trios"), ("album", a.clau, "epoca", "Segle XX"),
                                 ("album", a.clau, "estrelles", "5")])
        self.llegeix()
        [a] = self.c.albums
        desfer = self.reparteix(self.b.canvis_separa(a, claus_cd(a)))
        self.llegeix()
        cds = self.c.de_colleccio("Els trios")
        self.assertEqual([(x.titol, x.epoca, x.estrelles) for x in cds],
                         [("CD 1 · Trio No.1", "Segle XX", "5"), ("CD 2 · Trio No.2", "Segle XX", ""),
                          ("CD 3 · Trio No.3", "Segle XX", "")])
        self.assertTrue(es_caixa(cds))
        desfes_ajunta = self.reparteix(canvis_ajunta(cds))
        self.llegeix()
        [a] = self.c.albums
        self.assertEqual((a.titol, a.cd, a.colleccio, a.estrelles), ("Els trios", 3, "", "5"))
        self.reparteix(desfes_ajunta)
        self.llegeix()
        self.assertEqual(len(self.c.de_colleccio("Els trios")), 3)
        self.reparteix(desfer)
        self.llegeix()
        self.assertEqual([(x.titol, x.cd, x.colleccio) for x in self.c.albums], [("Els trios", 3, "")])

    def test_una_opera_llarga_pot_ser_un_sol_album(self):
        self.fes(*range(1, 13))
        self.reparteix(canvis_ajunta(self.llegeix()))
        self.llegeix()
        [a] = self.c.albums
        self.assertEqual((a.titol, a.cd), ("Integral", 12))
        self.fes(13)  # i ho continua sent
        self.llegeix()
        self.assertEqual([x.cd for x in self.c.albums], [13])

    def test_treure_de_la_colleccio(self):
        self.fes(*range(1, 11))
        cds = self.llegeix()
        desfer = self.b.desa_correccions(canvis_colleccio(cds[:1], ""))
        self.assertEqual(len(self.llegeix()), 9)
        self.b.desa_correccions(canvis_colleccio([a for a in self.c.albums if not a.colleccio], "La caixa"))
        self.assertEqual(self.b.con.execute("SELECT COUNT(*) FROM correccio WHERE camp='colleccio'").fetchone()[0], 0)
        self.assertEqual(desfer, [("album", cds[0].clau, "colleccio", None)])

    def test_caratula_triada(self):
        self.fes(*range(1, 11))
        self.imatges("Box/Front.jpg")
        cds = self.llegeix()
        automatica = self.c.agrupa(self.c.albums)[0][0].caratula
        meva = self.d / "meva.png"
        meva.write_bytes(b"meva")
        desfer = self.b.desa_correccions([("album", a.clau, "caratula_caixa", str(meva)) for a in cds])
        cds = self.llegeix()
        copiada = Path(self.c.agrupa(self.c.albums)[0][0].caratula)
        self.assertEqual((copiada.read_bytes(), copiada.parent), (b"meva", rutes.caratules(self.musica)))
        self.assertEqual({a.caratula for a in cds}, {automatica})  # la dels CD no canvia
        self.assertEqual({a.caratula_caixa for a in self.b.albums(sense=("caratula_caixa",))}, {automatica})
        # Es conserva en canviar-li el nom i en esborrar-ne CD, però no se'n va amb els que en surten.
        self.assertEqual({c[2] for c in canvis_colleccio(cds, "Nova", True)}, {"colleccio"})
        self.b.desa_correccions(canvis_colleccio(cds[:1], "Una altra"))
        self.llegeix()
        [altra] = self.c.de_colleccio("Una altra")
        self.assertNotIn("caratula_caixa", altra.corregits)
        self.b.oblida(self.c.de_colleccio("La caixa")[:2])
        self.assertTrue(copiada.exists())
        self.b.desa_correccions(desfer)
        self.llegeix()
        self.assertIn(automatica, [g.caratula for g in self.c.agrupa(self.c.albums)[0]])

    def test_esborrar_uns_quants(self):
        self.fes(*range(1, 11))
        self.imatges("Box/Front.jpg")
        cds = self.llegeix()
        pla = esborra.prepara(str(self.musica), cds[:2])
        self.assertEqual(pla.camins, [str(self.caixa / f"CD{n} - Integral") for n in (1, 2)])
        for c in pla.camins:
            shutil.rmtree(c)
        self.b.oblida(cds[:2])
        self.assertEqual([a.disc for a in self.llegeix()], list(range(3, 11)))  # en queden 8 i segueixen separats
        self.assertEqual(esborra.prepara(str(self.musica), self.c.albums).camins, [str(self.caixa)])

    def test_moure(self):
        self.fes(*range(1, 11))
        self.imatges("Box/Front.jpg")
        cds = self.llegeix()
        arrel = str(self.musica)
        self.assertEqual(trasllat.prepara(arrel, cds, cds[:1], arrel).moviments, [])  # un de sol no surt de la caixa
        pla = trasllat.prepara(arrel, cds, cds, arrel)
        fets, error = trasllat.mou(self.b, pla.moviments)
        self.assertEqual((len(fets), error), (1, None))
        trasllat.reubica(arrel, cds, [], fets)
        nou = str(self.musica / "La caixa" / "Scans" / "Box" / "Front.jpg")
        self.assertEqual({a.caratula_caixa for a in (*cds, *self.b.albums())}, {nou})
        self.assertEqual(len(self.llegeix()), 10)

    def test_copiar_uns_quants(self):
        self.fes(*range(1, 11))
        cds = self.llegeix()
        desti = self.d / "nova"
        desti.mkdir()
        pistes_de = lambda albums: [p for a in albums for p in a.pistes]  # noqa: E731
        arrel = str(self.musica)
        pla = copia.prepara(arrel, cds, cds[2:5], pistes_de)
        self.assertEqual(copia.crea(arrel, str(desti), pla), 3)
        afegir = copia.prepara_afegir(arrel, cds, cds[:3], pistes_de, str(desti))
        self.assertEqual([a.disc for a in afegir.albums], [1, 2])
        self.assertEqual(copia.afegeix(arrel, str(desti), afegir), 2)
        nova = Biblioteca(desti)
        self.addCleanup(nova.tanca)
        self.assertEqual([a.disc for a in self.llegeix(nova)], [1, 2, 3, 4, 5])


if __name__ == "__main__":
    unittest.main()
