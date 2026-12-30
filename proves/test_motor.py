"""Proves del motor sense so: compta les mostres que arriben a la sortida."""
import tempfile
import unittest
from pathlib import Path

from test_nucli import fes_flac  # també prepara el camí d'importació
from gi.repository import GLib, Gst

from reproductor_musica.biblioteca import Pista
from reproductor_musica.motor import ATURAT, PAUSA, SONANT, Motor

S = Gst.SECOND


class ProvaMotor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        cls.f = [str(Path(cls.dir.name) / f"à {i}.flac") for i in (1, 2)]
        fes_flac(cls.f[0], 4)
        fes_flac(cls.f[1], 2, 660)

    @classmethod
    def tearDownClass(cls):
        cls.dir.cleanup()

    def setUp(self):
        Gst.init(None)
        sortida = Gst.parse_bin_from_description(
            "audioconvert ! audio/x-raw,format=S16LE,channels=2 ! "
            "fakesink name=k sync=true signal-handoffs=true", True)
        self.mostres, self.pistes = 0, []
        sortida.get_by_name("k").connect("handoff", self._rep)
        self.m = Motor(sortida)
        self.m.connect("pista", lambda m: self.pistes.append(m.index))
        a, b = self.f
        self.cua = [Pista(1, "u", a, S, 0, S), Pista(2, "dos", a, S, S, 2 * S),
                    Pista(3, "tres", a, 2 * S, 2 * S, None), Pista(1, "b", b, 2 * S)]
        self.addCleanup(self.m.atura)

    def _rep(self, _k, buf, _pad):
        self.mostres += buf.get_size() // 4

    def espera(self, condicio, segons=10):
        bucle, ok = GLib.MainLoop(), []

        def mira():
            if condicio():
                ok.append(1)
                bucle.quit()
                return False
            return True
        GLib.timeout_add(20, mira)
        limit = GLib.timeout_add(int(segons * 1000), bucle.quit)
        bucle.run()
        if ok:
            GLib.source_remove(limit)
        self.assertTrue(ok, f"temps esgotat: índex {self.m.index}, estat {self.m.estat}")

    def test_moure_el_que_sona(self):
        """El fitxer obert continua sonant, i després es torna a obrir pel camí nou."""
        vell = Path(self.dir.name) / "moure.flac"
        nou = vell.with_name("mogut.flac")
        fes_flac(vell, 4)
        p = [Pista(1, "u", str(vell), S, 0, S), Pista(2, "dos", str(vell), 3 * S, S, None)]
        errors = []
        self.m.connect("error", lambda _m, e: errors.append(e))
        self.m.reprodueix(p)
        self.espera(lambda: self.m.posicio() > S // 5)
        vell.rename(nou)
        for x in p:
            x.fitxer = str(nou)
        self.m.fitxers_moguts()
        self.m.seguent()
        self.espera(lambda: self.m.index == 1 and self.m.posicio() > S // 5)
        self.m.atura()
        self.m.commuta()
        self.espera(lambda: self.m.posicio() > S // 5)
        self.assertEqual((errors, self.m.estat), ([], SONANT))

    def test_treu_de_la_cua(self):
        a, b = self.f
        self.m.cua, self.m.index = list(self.cua), 3
        self.m.treu({a})
        self.assertEqual((self.m.cua, self.m.pista), (self.cua[3:], self.cua[3]))
        self.m.treu({b})
        self.assertEqual((self.m.cua, self.m.pista, self.m.estat), ([], None, ATURAT))

    def test_sense_talls_ni_mostres_perdudes(self):
        self.m.reprodueix(self.cua)
        self.espera(lambda: self.m.estat == ATURAT, 12)
        self.assertEqual(self.pistes, [0, 1, 2, 3])
        self.assertEqual(self.mostres, 6 * 44100)

    def test_comenca_al_mig(self):
        self.m.reprodueix(self.cua[:3], 2)
        self.espera(lambda: self.m.estat == ATURAT)
        self.assertEqual(self.pistes, [2])
        self.assertAlmostEqual(self.mostres, 2 * 44100, delta=4500)

    def test_salts_i_pausa(self):
        self.m.reprodueix(self.cua, 1)
        self.espera(lambda: self.m.posicio() > 0.3 * S)
        self.m.commuta()
        self.assertEqual(self.m.estat, PAUSA)
        self.m.busca(int(0.8 * S))
        self.espera(lambda: not self.m._saltant)
        self.assertAlmostEqual(self.m.posicio() / S, 0.8, delta=0.05)
        self.m.anterior()
        self.espera(lambda: self.m.posicio() > 0.1 * S)
        self.assertEqual((self.m.index, self.m.estat), (0, SONANT))
        for _ in range(3):  # salts ràpids, l'últim a un altre fitxer
            self.m.seguent()
        self.espera(lambda: self.m.index == 3 and self.m.posicio() > 0.2 * S)
        self.m.anterior()
        self.espera(lambda: self.m.index == 2 and self.m.posicio() > 0.2 * S)

    def test_salt_quan_el_fitxer_seguent_ja_esta_encadenat(self):
        self.m.reprodueix(self.cua, 2)
        self.espera(lambda: self.m._encadenats)
        self.m.busca(0)
        self.espera(lambda: self.m.posicio() > 0.1 * S)
        self.assertEqual(self.m.index, 2)

    def test_cua_desordenada(self):
        u, dos, tres, b = self.cua
        self.m.reprodueix([dos, tres, u, b, dos])
        self.espera(lambda: self.m.estat == ATURAT, 14)
        self.assertEqual(self.pistes, [0, 1, 2, 3, 4])

    def test_salt_a_prop_del_final_en_cua_desordenada(self):
        u, dos, tres, b = self.cua
        for cua in ([dos, u], [tres, dos], [tres, b], [b, dos]):
            self.m.reprodueix(cua)
            self.espera(lambda: self.m.posicio() > 0.1 * S)
            self.m.busca(cua[0].durada_ns - int(0.4 * S))
            self.espera(lambda: self.m.index == 1 and self.m.posicio() > 0.2 * S, 4)

    def test_prepara_en_pausa(self):
        self.m.prepara(self.cua, 1, int(0.6 * S))
        self.assertAlmostEqual(self.m.posicio() / S, 0.6, delta=0.01)
        self.espera(lambda: not self.m._carregant and not self.m._saltant)
        self.assertEqual((self.m.index, self.m.estat, self.pistes), (1, PAUSA, [1]))
        self.assertAlmostEqual(self.m.posicio() / S, 0.6, delta=0.05)
        self.m.commuta()
        self.espera(lambda: self.m.index == 2)
        self.assertEqual(self.m.estat, SONANT)

    def test_error(self):
        errors = []
        self.m.connect("error", lambda _m, t: errors.append(t))
        self.m.reprodueix([Pista(1, "x", "/no/existeix.flac", S)])
        self.espera(lambda: errors)
        self.assertEqual(self.m.estat, ATURAT)


if __name__ == "__main__":
    unittest.main()
