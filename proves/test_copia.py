"""Biblioteca nova amb una còpia d'uns quants àlbums."""
import os
import shutil
import sqlite3
import unittest
from pathlib import Path
from unittest import mock

import test_nucli
from test_carpeta import imatge

from reproductor_musica import copia, escaner, rutes
from reproductor_musica.biblioteca import Biblioteca


def arbre(carpeta):
    """{camí relatiu: contingut} de tots els fitxers, sense les dades del programa."""
    return {os.path.relpath(os.path.join(c, n), carpeta): Path(c, n).read_bytes()
            for c, _, noms in os.walk(carpeta) for n in noms if rutes.SUBCARPETA not in c}


class BibliotecaNova(unittest.TestCase):
    def setUp(self):
        test_nucli.Escaner.setUp(self)
        m = self.musica
        # Música sense empremta: les claus depenen del camí.
        for cami in ("Itàlia/Vivaldi/01 a.mp3", "Itàlia/Vivaldi/Extra/01 b.mp3", "Bach/01 c.mp3", "solt.mp3"):
            (m / cami).parent.mkdir(parents=True, exist_ok=True)
            (m / cami).write_bytes(cami.encode())
        (m / "Itàlia/Vivaldi/notes.txt").write_text("x")
        (m / "solt.txt").write_text("x")
        escaner.escaneja(self.b)
        self.desti = self.d / "nova"
        self.desti.mkdir()
        self.tots = self.b.albums()

    def album(self, final):
        [a] = [a for a in self.tots if a.carpeta.endswith(final)]
        return a

    def pistes_de(self, albums):
        for a in albums:
            a.pistes = self.b.pistes([a])
        return [p for a in albums for p in a.pistes]

    def prepara(self, *albums):
        return copia.prepara(self.b.arrel, self.tots, albums, self.pistes_de)

    def crea(self, *albums, **opcions):
        n = copia.crea(self.b.arrel, str(self.desti), self.prepara(*albums), **opcions)
        nova = Biblioteca(self.desti)
        self.addCleanup(nova.tanca)
        return n, nova

    def test_copia_els_fitxers_i_les_dades(self):
        a, v, bach = self.album("Àlbum"), self.album("Vivaldi"), self.album("Bach")
        imatge(self.d / "x.png")
        p, pv, pb = (self.pistes_de([x])[0] for x in (a, v, bach))
        self.b.desa_correccions([
            ("album", a.clau, "estrelles", "5"), ("album", a.clau, "colleccio", "Caixa"), ("album", a.clau, "caratula", str(self.d / "x.png")),
            ("album", v.clau, "etiquetes", "estiu"), ("pista", pv.clau, "nota", "Bonica"),
            ("album", bach.clau, "nota", "No hi ha d'anar")])
        with self.b.con as con:
            con.execute("UPDATE incorporacio SET data=1000 WHERE clau=?", (v.clau,))
        for x in (v, v, bach):
            self.b.suma_reproduccio(x.clau)
        self.b.crea_llista("Barreja", [(pb.clau, "c"), (pv.clau, "a"), (p.clau, "p")])
        self.b.crea_llista("Només Bach", [(pb.clau, "c")])
        self.b.crea_llista("Automàtica", regles={"text": "x"})
        abans, dades = arbre(self.musica), list(self.b.con.iterdump())

        n, nova = self.crea(a, v)
        self.assertEqual(n, 2)
        self.assertEqual(arbre(self.desti), {
            k: c for k, c in abans.items() if k.startswith(("Àlbum/", "Itàlia/")) and "Extra" not in k})
        nous = {os.path.basename(x.carpeta): x for x in nova.albums()}
        self.assertEqual(nous["Àlbum"].colleccio, "Caixa")
        self.assertEqual((nous["Àlbum"].estrelles, nous["Vivaldi"].etiquetes, nous["Vivaldi"].afegit),
                         ("5", "estiu", 1000))
        self.assertEqual(nous["Vivaldi"].pais, v.pais)
        self.assertEqual({k: x.vegades for k, x in nous.items()}, {"Àlbum": 0, "Vivaldi": 2})
        self.assertTrue(nous["Àlbum"].caratula.startswith(str(rutes.caratules(self.desti))))
        self.assertEqual(nova.pistes([nous["Vivaldi"]])[0].nota, "Bonica")
        self.assertEqual([(nom, nova.contingut_llista(i), r) for i, nom, _, r in nova.llistes()],
                         [("Barreja", [(pv.clau, "a"), (p.clau, "p")], None), ("Automàtica", [], {"text": "x"})])
        with sqlite3.connect(rutes.base_dades(self.desti)) as con:
            text = "\n".join(con.iterdump())
        con.close()
        self.assertNotIn("No hi ha d'anar".replace("'", "''"), text)
        self.assertNotIn(str(self.d), text)
        self.assertFalse(escaner.escaneja(nova), "En obrir-la no s'ha de rellegir res")
        # L'original queda igual, i la còpia n'és independent.
        self.assertEqual((arbre(self.musica), list(self.b.con.iterdump())), (abans, dades))
        shutil.rmtree(self.musica)
        self.assertTrue(all(os.path.isfile(x.fitxer) for x in nova.pistes(nova.albums())))

    def test_album_de_dins_i_fitxers_solts(self):
        self.crea(self.album("Extra"), self.album("musica"))
        self.assertEqual(set(arbre(self.desti)), {"Itàlia/Vivaldi/Extra/01 b.mp3", "solt.mp3"})

    def test_carpeta_compartida(self):
        for n in (1, 2):
            f = self.musica / "Bach" / f"so{n}.flac"
            test_nucli.fes_flac(f, freq=440 * n)
            f.with_suffix(".cue").write_text(
                test_nucli.CUE.format(n=n, nom=f.stem).replace("Disc de prova", f"Disc {'AB'[n - 1]}"))
        escaner.escaneja(self.b)
        self.tots = self.b.albums()
        [a] = [x for x in self.tots if x.titol == "Disc A"]
        self.crea(a)
        self.assertEqual(set(arbre(self.desti)), {"Bach/so1.flac", "Bach/so1.cue"})

    def test_falten_fitxers(self):
        (self.musica / "Bach/01 c.mp3").unlink()
        bach, v = self.album("Bach"), self.album("Vivaldi")
        pla = self.prepara(bach, v)
        self.assertEqual((pla.albums, pla.falten), ([v], [bach]))

    def test_cancellar_o_fallar_no_deixa_res(self):
        (self.desti / ".ocult").write_text("meu")
        a, v = self.album("Àlbum"), self.album("Vivaldi")
        voltes = []
        with self.assertRaises(copia.Cancellada):
            self.crea(a, v, atura=lambda: voltes.append(1) or len(voltes) > 6)
        self.assertEqual(os.listdir(self.desti), [".ocult"])
        for que, error in (("copia_dades", sqlite3.OperationalError), ("albums", OSError)):
            with mock.patch.object(Biblioteca, que, side_effect=error), self.assertRaises(error):
                pla = copia.Pla([a], [], [(a.pistes[0].fitxer, 1)])
                copia.crea(self.b.arrel, str(self.desti), pla)
            self.assertEqual(os.listdir(self.desti), [".ocult"])

    def test_carpetes_que_no_valen(self):
        plena = self.d / "plena"
        plena.mkdir()
        (plena / "x").touch()
        altra = self.d / "altra"
        (altra / "dins").mkdir(parents=True)
        rutes.prepara(altra)
        rutes.base_dades(altra).touch()
        (self.d / "enllac").symlink_to(self.musica)
        for c in (self.musica, self.musica / "Bach", self.d / "enllac", plena, self.d, altra, altra / "dins",
                  self.d / "no hi és"):
            with self.subTest(c), self.assertRaises(ValueError):
                copia.carpeta_valida(self.b.arrel, str(c))
        (self.desti / "lost+found").mkdir()
        self.assertEqual(copia.carpeta_valida(self.b.arrel, str(self.desti)), str(self.desti))

    # --- Afegir a una biblioteca que ja existeix ---
    def afegeix(self, *albums, **opcions):
        pla = copia.prepara_afegir(self.b.arrel, self.tots, albums, self.pistes_de, str(self.desti))
        return pla, copia.afegeix(self.b.arrel, str(self.desti), pla, **opcions)

    def test_afegeix_sense_tocar_el_que_hi_ha(self):
        a, v, bach = self.album("Àlbum"), self.album("Vivaldi"), self.album("Bach")
        [pb] = self.pistes_de([bach])
        imatge(self.d / "x.png")
        self.b.desa_correccions([("album", bach.clau, "caratula", str(self.d / "x.png")),
                                 ("pista", pb.clau, "nota", "Bonica"), ("album", v.clau, "nota", "d'aquí")])
        self.b.crea_llista("Nit", [(pb.clau, "c")])
        with self.b.con as con:
            con.execute("UPDATE incorporacio SET data=1000")
        _, nova = self.crea(v)
        nova.desa_correccions([("album", v.clau, "nota", "d'allà")])
        nova.crea_llista("Seva")
        for b, x in ((self.b, bach), (self.b, v), (nova, v), (nova, v)):
            b.suma_reproduccio(x.clau)
        (self.desti / "Seu").mkdir()
        (self.desti / "Seu/01 seu.mp3").write_bytes(b"seu")
        abans, original = arbre(self.desti), (arbre(self.musica), list(self.b.con.iterdump()))

        pla, n = self.afegeix(v, bach, a)
        self.assertEqual(([m for _, m in pla.motius], pla.albums, n), (["ja hi és"], [bach, a], 2))
        ara = arbre(self.desti)
        self.assertEqual({k: ara[k] for k in abans}, abans)
        self.assertEqual(set(ara) - set(abans), {k for k in original[0] if k.startswith(("Bach/", "Àlbum/"))})
        nous = {os.path.basename(x.carpeta): x for x in nova.albums()}
        self.assertEqual(set(nous), {"Vivaldi", "Seu", "Bach", "Àlbum"})
        self.assertEqual(nous["Vivaldi"].nota, "d'allà")
        self.assertEqual((nous["Vivaldi"].vegades, nous["Bach"].vegades), (2, 1))
        self.assertTrue(os.path.isfile(nous["Bach"].caratula) and "caratules" in nous["Bach"].caratula)
        self.assertEqual(nova.pistes([nous["Bach"]])[0].nota, "Bonica")
        self.assertGreater(nous["Bach"].afegit, nous["Vivaldi"].afegit)  # hi entra com a nou
        self.assertEqual([x[1] for x in nova.llistes()], ["Seva"])
        self.assertFalse(escaner.escaneja(nova))
        self.assertEqual((arbre(self.musica), list(self.b.con.iterdump())), original)
        # Si els fitxers s'han tret de l'altra biblioteca, s'hi pot tornar a afegir.
        shutil.rmtree(self.desti / "Bach")
        self.assertEqual(self.afegeix(bach)[1], 1)

    def test_afegir_xoca_amb_un_fitxer_diferent(self):
        self.crea(self.album("Vivaldi"))
        (self.desti / "Àlbum/Scans").mkdir(parents=True)
        (self.desti / "Àlbum/Scans/front.jpg").write_bytes(b"y")
        (self.desti / "Àlbum/Scans/back.jpg").write_bytes(b"x")
        abans = arbre(self.desti)
        pla, n = self.afegeix(self.album("Àlbum"))
        self.assertEqual((n, pla.albums, len(pla.motius)), (0, [], 1))
        self.assertIn("front.jpg", pla.motius[0][1])
        self.assertEqual(arbre(self.desti), abans)
        (self.desti / "Àlbum/Scans/front.jpg").write_bytes(b"x")  # iguals: s'aprofiten
        self.assertEqual(self.afegeix(self.album("Àlbum"))[1], 1)

    def test_compara_el_contingut_encara_que_la_data_no_canvii(self):
        a, b = self.d / "a", self.d / "b"
        gran = b"x" * (copia._TROS + 1)
        a.write_bytes(gran)
        for contingut, esperat in ((gran, True), (gran[:-1] + b"y", False), (gran, True), (gran[:-1], False)):
            b.write_bytes(contingut)
            os.utime(b, (1000, 1000))
            self.assertIs(copia._iguals(str(a), str(b)), esperat)
        self.assertFalse(copia._iguals(str(a), str(self.d)))
        self.assertFalse(copia._iguals(str(a), str(self.d / "no hi és")))

    def test_cancellar_o_fallar_en_afegir_conserva_la_biblioteca(self):
        a, v = self.album("Àlbum"), self.album("Vivaldi")
        imatge(self.d / "x.png")
        self.b.desa_correccions([("album", a.clau, "caratula", str(self.d / "x.png"))])
        _, nova = self.crea(v)

        def estat():
            return (arbre(self.desti), list(nova.con.iterdump()), sorted(str(c) for c in rutes.caratules(
                self.desti).glob("*")), sorted(c for c, _, _ in os.walk(self.desti) if rutes.SUBCARPETA not in c))
        abans, voltes = estat(), []
        with self.assertRaises(copia.Cancellada):
            self.afegeix(a, atura=lambda: voltes.append(1) or len(voltes) > 6)
        self.assertEqual(estat(), abans)
        bo = shutil.copyfile
        with mock.patch.object(shutil, "copyfile", side_effect=lambda *c: bo(*c) and [][0]), \
                self.assertRaises(IndexError):
            self.afegeix(a)
        self.assertEqual(estat(), abans)

    def test_biblioteques_que_no_valen(self):
        _, nova = self.crea(self.album("Vivaldi"))
        for c in (self.musica, self.musica / "Bach", self.d, self.d / "no hi és"):
            with self.subTest(c), self.assertRaises(ValueError):
                copia.biblioteca_valida(self.b.arrel, str(c))
        self.assertEqual(copia.biblioteca_valida(self.b.arrel, str(rutes.dades(self.desti))), str(self.desti))
        nova.con.execute("PRAGMA user_version=1")
        with self.assertRaises(ValueError):
            copia.biblioteca_valida(self.b.arrel, str(self.desti))
        self.assertEqual(len(nova.albums()), 1)


if __name__ == "__main__":
    unittest.main()
