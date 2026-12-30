"""Proves del lector de .cue, l'escàner i les obres. No necessiten música real."""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import gi  # noqa: E402

gi.require_version("Gst", "1.0")
from gi.repository import Gst  # noqa: E402

from reproductor_musica import cue, escaner, rutes  # noqa: E402
from reproductor_musica.biblioteca import Biblioteca  # noqa: E402
from reproductor_musica.obres import agrupa  # noqa: E402

CUE = '''PERFORMER "Algú, Una Altra (dir.)"
TITLE "Disc de prova (Disc {n})"
FILE "{nom}.wav" WAVE
  TRACK 01 AUDIO
    TITLE "Sonata, Op. 1 - I. Allegro"
    INDEX 01 00:00:00
  TRACK 02 AUDIO
    TITLE "II. Adagio"
    INDEX 00 00:00:70
    INDEX 01 00:01:15
'''


def fes_flac(cami, segons=2, freq=440):
    Gst.init(None)
    p = Gst.parse_launch(
        f"audiotestsrc num-buffers={segons * 10} samplesperbuffer=4410 freq={freq} volume=0.1 ! "
        "audio/x-raw,rate=44100,channels=2,format=S16LE ! flacenc ! filesink name=s")
    p.get_by_name("s").set_property("location", str(cami))
    p.set_state(Gst.State.PLAYING)
    m = p.get_bus().timed_pop_filtered(20 * Gst.SECOND, Gst.MessageType.EOS | Gst.MessageType.ERROR)
    p.set_state(Gst.State.NULL)
    assert m and m.type == Gst.MessageType.EOS


class Cue(unittest.TestCase):
    def test_codificacions(self):
        for codi in ("utf-8", "utf-8-sig", "cp1252", "utf-16"):
            self.assertEqual(cue.descodifica("Réunies “x”".encode(codi)), "Réunies “x”", codi)

    def test_cometes(self):
        casos = {'"La Follia"': "La Follia", '"La Follia': "La Follia", '"La Follia”': "La Follia",
                 '"No. 12 “La Follia”"': "No. 12 “La Follia”", '"No. 12 “La Follia”': "No. 12 “La Follia”",
                 "“La Follia”": "La Follia", '"Choeur \'Vents""': "Choeur 'Vents\""}
        for text, esperat in casos.items():
            self.assertEqual(cue.sense_cometes(text), esperat, text)

    def test_index(self):
        c = cue.llegeix(CUE.format(n=1, nom="a"))
        self.assertEqual([p.inici_ns for p in c.pistes], [0, 1_200_000_000])


class Obres(unittest.TestCase):
    def test_casos(self):
        titols = ["Q, Z.6: or, El nom llarg, Z.6 (1690) - 1. Air", "Q, Z.6 - 2. Dansa", "Solta",
                  "Trio - I. A", "II. B", "III. C", "I. D"]
        self.assertEqual([(list(i), m) for i, _, m in agrupa(titols, [""] * 7)],
                         [([0, 1], ["1. Air", "2. Dansa"]), ([3, 4, 5], ["I. A", "II. B", "III. C"])])

    def test_no_agrupa_pel_compositor(self):
        self.assertEqual(agrupa(["Bach: Aria", "Bach: Fuga"], ["J. S. Bach"] * 2), [])


class Escaner(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.d)
        self.musica = self.d / "musica"
        for n in (1, 2):
            c = self.musica / "Àlbum" / f"CD {n}"
            c.mkdir(parents=True)
            fes_flac(c / f"so{n}.flac")
            (c / f"so{n}.cue").write_text(CUE.format(n=n, nom=f"so{n}"))
        orig = self.musica / "Àlbum" / "Orig. cue"
        orig.mkdir()
        (orig / "vell.cue").write_text(CUE.format(n=1, nom="CD"))
        (self.musica / "Àlbum" / "Scans").mkdir()
        for n in ("back.jpg", "front.jpg"):
            (self.musica / "Àlbum" / "Scans" / n).write_bytes(b"x")
        rutes.prepara(self.musica)
        self.b = Biblioteca(self.musica)
        self.addCleanup(self.b.tanca)

    def test_album(self):
        self.assertTrue(escaner.escaneja(self.b))
        [a] = self.b.albums()
        self.assertEqual((a.titol, a.director, a.cd), ("Disc de prova", "Una Altra", 2))
        self.assertTrue(a.caratula.endswith("front.jpg"))
        ps = self.b.pistes([a])
        self.assertEqual([(p.disc, p.numero, p.moviment) for p in ps],
                         [(1, 1, "I. Allegro"), (1, 2, "II. Adagio"), (2, 1, "I. Allegro"), (2, 2, "II. Adagio")])
        self.assertEqual([p.durada_ns for p in ps[:2]], [1_200_000_000, 800_000_000])
        self.assertIsNone(ps[1].final_ns)

    def test_troba_audio_tolera_puntuacio(self):
        casos = [("Iris - Niquet.flac", ["Iris - Niquet..flac"], "Iris - Niquet..flac"),
                 ("Iris_Niquet.wav", ["Altre.flac", "Iris - Niquet.flac"], "Iris - Niquet.flac"),
                 ("a.b.flac", ["a-b.flac", "a.b.flac"], "a.b.flac"),  # l'exacte passa davant
                 ("a b.flac", ["a-b.flac", "a.b.flac"], None),  # ambigu
                 ("Disc 1.flac", ["Disc 2.flac"], None),
                 ("….flac", ["!.flac"], None)]
        for nom, audios, esperat in casos:
            self.assertEqual(escaner._troba_audio(nom, audios), esperat, nom)

    def test_cue_amb_puntuacio_diferent(self):
        cd = self.musica / "Àlbum" / "CD 1"
        (cd / "so1.flac").rename(cd / "so1..flac")
        with self.assertNoLogs(escaner.log, "WARNING"):  # tampoc per «Orig. cue»
            escaner.escaneja(self.b)
        self.assertEqual(len(self.b.pistes(self.b.albums())), 4)

    def test_avisa_si_omet_un_cue(self):
        cd = self.musica / "Àlbum" / "CD 1"
        (cd / "so1.flac").rename(cd / "diferent.flac")
        with self.assertLogs(escaner.log, "WARNING") as registre:
            escaner.escaneja(self.b)
        self.assertEqual(len(registre.output), 1)
        self.assertIn("so1.cue", registre.output[0])

    def test_incremental(self):
        escaner.escaneja(self.b)
        self.assertFalse(escaner.escaneja(self.b))
        shutil.rmtree(self.musica / "Àlbum")
        self.assertTrue(escaner.escaneja(self.b))
        self.assertEqual(self.b.albums(), [])

    def test_carpeta_desconnectada_no_esborra(self):
        escaner.escaneja(self.b)
        self.musica.rename(self.d / "desconnectada")
        with self.assertRaises(FileNotFoundError):
            escaner.escaneja(self.b)
        self.assertEqual(len(self.b.albums()), 1)


if __name__ == "__main__":
    unittest.main()
