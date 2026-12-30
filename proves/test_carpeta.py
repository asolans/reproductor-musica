"""La carpeta de música es pot moure sencera i ho conserva tot."""
import os
import shutil
import sqlite3
import unittest
from unittest import mock

import test_nucli

from reproductor_musica import escaner, rutes
from reproductor_musica.biblioteca import Biblioteca
from reproductor_musica.caratules import miniatura

import gi

gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf  # noqa: E402


def imatge(cami, color=0x336699FF):
    pb = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, 20, 20)
    pb.fill(color)
    pb.savev(str(cami), "png", [], [])


class CarpetaPortatil(unittest.TestCase):
    def setUp(self):
        test_nucli.Escaner.setUp(self)
        # Un format sense empremta: les correccions van lligades al camí.
        (self.musica / "Solt").mkdir()
        shutil.copy("/dev/null", self.musica / "Solt" / "01 peça.mp3")
        shutil.copy("/dev/null", self.musica / "arrel.mp3")
        (self.musica / "Àlbum" / "llibret.pdf").write_bytes(b"x")
        escaner.escaneja(self.b)

    def reobre(self, desti):
        self.b.tanca()
        self.assertEqual(os.listdir(rutes.dades(self.musica)).count("biblioteca.db-wal"), 0)
        shutil.move(self.musica, desti)
        self.musica = desti
        self.b = Biblioteca(desti)
        self.addCleanup(self.b.tanca)

    def test_mou_la_carpeta(self):
        fora = self.d / "fora.png"
        imatge(fora)
        albums = self.b.albums()
        self.assertEqual(len(albums), 3)
        for a in albums:
            self.b.desa_correccions([("album", a.clau, "nota", f"Nota {a.titol}"),
                                     ("album", a.clau, "caratula", str(fora))])
        fora.unlink()
        pistes = self.b.pistes(albums)
        self.b.crea_llista("Nit", [(p.clau, p.nom) for p in pistes])
        mini = miniatura(self.b.arrel, self.b.albums()[0].caratula, False)
        vella = str(self.musica)
        nova = self.d / "un altre disc" / "Música"
        nova.parent.mkdir()
        self.reobre(nova)

        self.assertFalse(escaner.escaneja(self.b), "No s'ha de rellegir res")
        nous = self.b.albums()
        self.assertEqual([a.nota for a in nous], [f"Nota {a.titol}" for a in albums])
        for a in nous:
            self.assertTrue(os.path.isdir(a.carpeta))
            for f in (a.caratula, *a.llibrets):
                self.assertTrue(f.startswith(str(nova)) and os.path.isfile(f), f)
        noves = self.b.pistes(nous)
        self.assertTrue(all(os.path.isfile(p.fitxer) for p in noves))
        self.assertEqual([c for c, _ in self.b.contingut_llista(1)], [p.clau for p in noves])
        self.assertEqual(miniatura(self.b.arrel, nous[0].caratula, False), mini.replace(vella, str(nova)))
        # Cap taula no ha de recordar on era la carpeta.
        with sqlite3.connect(rutes.base_dades(nova)) as con:
            self.assertNotIn(str(self.d), "\n".join(con.iterdump()))
        con.close()

    def test_caratula_es_pot_desfer(self):
        [a] = [x for x in self.b.albums() if x.titol == "Disc de prova"]
        for n, color in ((1, 0xFF0000FF), (2, 0x00FF00FF)):
            imatge(self.d / f"{n}.png", color)
        self.b.desa_correccions([("album", a.clau, "caratula", str(self.d / "1.png"))])
        primera = self.b.albums([a.id])[0].caratula
        desfer = self.b.desa_correccions([("album", a.clau, "caratula", str(self.d / "2.png"))])
        self.assertNotEqual(self.b.albums([a.id])[0].caratula, primera)
        self.b.desa_correccions(desfer)
        self.assertEqual(self.b.albums([a.id])[0].caratula, primera)

    def test_les_dades_no_son_musica(self):
        imatge(self.d / "x.png")
        a = self.b.albums()[0]
        self.b.desa_correccions([("album", a.clau, "caratula", str(self.d / "x.png"))])
        shutil.copy("/dev/null", rutes.dades(self.musica) / "fals.mp3")
        self.assertFalse(escaner.escaneja(self.b))

    def test_disc_desconnectat_no_crea_res(self):
        buida = self.d / "muntatge"
        buida.mkdir()
        self.assertFalse(rutes.te_dades(buida))
        with self.assertRaises(sqlite3.OperationalError):
            Biblioteca(buida)
        self.assertEqual(os.listdir(buida), [])

    def test_recorda_la_carpeta(self):
        with mock.patch.dict(os.environ, XDG_CONFIG_HOME=str(self.d / "config")):
            self.assertIsNone(rutes.carpeta_desada())
            rutes.recorda_carpeta("/mnt/Música meva")
            self.assertEqual(rutes.carpeta_desada(), "/mnt/Música meva")
        self.assertEqual(rutes.carpeta_triada(f"/mnt/M/{rutes.SUBCARPETA}/"), "/mnt/M")


if __name__ == "__main__":
    unittest.main()
