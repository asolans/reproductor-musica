"""Proves de quan es compta una reproducció."""
import unittest

import test_nucli  # noqa: F401  prepara el camí d'importació

from reproductor_musica.biblioteca import Album, Pista
from reproductor_musica.escoltes import Escolta

S = 1_000_000_000


def album(clau, *cds):
    """cds: les durades, en segons, de les pistes de cada CD."""
    a = Album(clau, "/" + clau, clau=clau)
    a.pistes = [Pista(i, "p", "f", d * S, disc=n, clau=f"{clau}{n}.{i}", album=a)
                for n, durades in enumerate(cds, 1) for i, d in enumerate(durades, 1)]
    return a


class Escoltes(unittest.TestCase):
    def setUp(self):
        self.e = Escolta()

    def sona(self, p, des=0, fins=None):
        """Quants cops es compta mentre sona aquest tros."""
        self.e.pista(p)
        fins = p.durada_ns // S if fins is None else fins
        return sum(self.e.avanca(p, x * S // 5) for x in range(des * 5, fins * 5 + 1))

    def test_un_sol_cop_a_la_meitat(self):
        a = album("a", [10, 10, 10])
        self.assertEqual([self.sona(p) for p in a.pistes], [0, 1, 0])

    def test_un_tast_o_una_pista_solta_no_compten(self):
        a, b = album("a", [10] * 4), album("b", [10] * 4)
        self.assertEqual([self.sona(p) for p in (a.pistes[0], b.pistes[0], a.pistes[1], b.pistes[1])], [0] * 4)

    def test_els_salts_no_sumen(self):
        p = album("a", [100]).pistes[0]
        self.e.pista(p)
        self.assertFalse(any(self.e.avanca(p, x * S) for x in (0, 1, 90, 91, 5, 6)))
        self.assertEqual(self.e.sentit, 3 * S)

    def test_en_una_capsa_n_hi_ha_prou_amb_un_cd(self):
        a = album("a", [10], [10], [10])
        self.assertEqual([self.sona(p) for p in a.pistes], [1, 0, 0])

    def test_tornar_a_posar_lo_compta(self):
        a, b = album("a", [10, 10]), album("b", [10])
        self.assertEqual([self.sona(p) for p in a.pistes * 2], [1, 0, 1, 0])
        self.assertEqual((self.sona(b.pistes[0]), self.sona(a.pistes[1])), (1, 1))
        self.e.atura()
        self.assertEqual(self.sona(a.pistes[1]), 1)

    def test_continua_despres_de_tancar(self):
        a = album("a", [10])
        self.assertEqual(self.sona(a.pistes[0], 0, 4), 0)
        abans, self.e = self.e.estat(), Escolta()
        self.e.pista(a.pistes[0])
        self.e.recupera(abans)
        self.assertTrue(any(self.e.avanca(a.pistes[0], x * S // 5) for x in range(20, 31)))


if __name__ == "__main__":
    unittest.main()
