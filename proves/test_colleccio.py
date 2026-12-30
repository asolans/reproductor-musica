"""Proves de les correccions, la cerca, l'ordre i el model de llista."""
import shutil
import sqlite3
import unittest
from unittest import mock

import test_nucli  # el seu Escaner prepara un àlbum de prova amb dos CD

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from reproductor_musica import esborra, escaner, rutes  # noqa: E402
from reproductor_musica.biblioteca import Album, Biblioteca, Pista  # noqa: E402
from reproductor_musica.categories import descriu_regles, ordena  # noqa: E402
from reproductor_musica.colleccio import (  # noqa: E402
    Colleccio, canvi_nota, canvis_album, canvis_estrelles, canvis_etiquetes, canvis_pistes, carrega_pistes,
    ordena_albums, restaura)
from reproductor_musica.llistes import contingut, mou  # noqa: E402
from reproductor_musica.models import Model  # noqa: E402
from reproductor_musica.text import clau_ordre  # noqa: E402


class Colleccions(unittest.TestCase):
    def setUp(self):
        test_nucli.Escaner.setUp(self)
        # Els dos CD de prova tenen el mateix so; en calen de diferents per distingir-ne les pistes.
        for n in (1, 2):
            f = self.musica / "Àlbum" / f"CD {n}" / f"so{n}.flac"
            dades = bytearray(f.read_bytes())
            dades[26:42] = bytes([n]) * 16
            f.write_bytes(dades)
        self.llegeix()

    def llegeix_tots(self):
        escaner.escaneja(self.b)
        self.c = Colleccio(self.b.albums())
        carrega_pistes(self.b, self.c.albums)

    def llegeix(self):
        self.llegeix_tots()
        [self.a] = self.c.albums

    def aplica(self, canvis):
        desfer = self.b.desa_correccions(canvis)
        self.c.rellegeix(self.b, {c[1] for c in canvis})
        return desfer

    def test_correccio_sobreviu_a_moure_la_carpeta(self):
        self.aplica(canvis_pistes(self.a.pistes[:1], {"titol": "Nou", "compositor": "Bach"}))
        self.aplica(canvis_album(self.a, {"titol": "Títol meu"}))
        (self.musica / "Àlbum").rename(self.musica / "Un altre nom")
        self.llegeix()
        self.assertEqual((self.a.titol, self.a.compositor), ("Títol meu", "Bach"))
        self.assertEqual([p.nom for p in self.a.pistes[:2]], ["Nou", "II. Adagio"])

    def test_data_d_incorporacio_es_conserva(self):
        self.assertGreater(self.a.afegit, 1_700_000_000)
        with self.b.con as con:
            con.execute("UPDATE incorporacio SET data=1000")
        self.b.esborra_carpetes([self.a.carpeta])
        shutil.copytree(self.musica / "Àlbum", self.musica / "Còpia")
        shutil.rmtree(self.musica / "Àlbum")
        self.llegeix()
        self.assertEqual(self.a.afegit, 1000)

    def test_edita_els_mateixos_objectes_i_desfa(self):
        p = self.a.pistes[0]
        desfer = self.aplica(canvis_pistes([p], {"titol": "Un"}))
        self.aplica(canvis_pistes([p], {"titol": "Dos"}))
        self.assertIs(self.a.pistes[0], p)
        self.assertEqual((p.nom, p.corregits), ("Dos", ("titol",)))
        self.aplica(desfer)
        self.assertEqual((p.nom, p.corregits), ("I. Allegro", ()))
        self.aplica(canvis_pistes([p], {"obra": ""}))
        self.assertEqual(p.nom, "Sonata, Op. 1 - I. Allegro")
        self.aplica(restaura("pista", [p]))
        self.assertEqual(p.obra, "Sonata, Op. 1")

    def test_compositor_de_l_album_arriba_a_les_pistes(self):
        self.aplica(canvis_album(self.a, {"compositor": "Frédéric Chopin"}))
        self.assertEqual({p.compositor for p in self.a.pistes}, {"Frédéric Chopin"})

    def test_cerca_i_ordre(self):
        self.aplica(canvis_pistes(self.a.pistes[2:3], {"compositor": "Antonín Dvořák"}))
        self.assertEqual(self.c.cerca("DVORAK allegro")[1], self.a.pistes[2:3])
        self.assertEqual(self.c.cerca("una altra adagio")[0], [self.a])
        self.assertEqual(self.c.cerca("res de res"), ([], []))
        self.assertEqual([p.nom for p in self.c.cerca("", "titol", True)[1]],
                         ["II. Adagio"] * 2 + ["I. Allegro"] * 2)

    def test_migracio_conserva_config_i_correccions(self):
        self.b.desa_config("volum", 0.5)
        self.aplica(canvis_pistes(self.a.pistes[:1], {"titol": "Meu"}))
        with sqlite3.connect(rutes.base_dades(self.musica)) as con:
            con.execute("PRAGMA user_version=0")
        con.close()
        self.b.tanca()
        self.b = Biblioteca(self.musica)
        self.addCleanup(self.b.tanca)
        self.assertEqual((self.b.albums(), self.b.config("volum")), ([], "0.5"))
        self.llegeix()
        self.assertEqual(self.a.pistes[0].nom, "Meu")


    def test_notes(self):
        p = self.a.pistes[1]
        desfer = self.aplica(canvi_nota("pista", p, "  Tempo més viu\nque en Bylsma \n"))
        self.assertEqual(p.nota, "Tempo més viu\nque en Bylsma")
        self.assertEqual(self.c.cerca("mes viu bylsma")[1], [p])
        amb = {"nota": {"amb notes"}}
        self.assertEqual(self.c.cerca("", filtres=amb), ([self.a], [p]))
        self.aplica(restaura("pista", [p]))
        (self.musica / "Àlbum").rename(self.musica / "Mogut")
        self.llegeix()
        p = self.a.pistes[1]
        self.assertTrue(p.nota)
        self.assertEqual(canvi_nota("pista", p, p.nota + "\n"), [])
        self.aplica(desfer)
        self.assertEqual((p.nota, self.c.cerca("", filtres=amb)), ("", ([], [])))
        self.aplica(canvi_nota("album", self.a, "Regal"))
        self.assertEqual(self.c.cerca("regal", filtres=amb), ([self.a], self.a.pistes))

    def test_classificacio_i_filtres(self):
        c = self.musica / "Clàssica" / "itàlia" / "Barroc"
        c.mkdir(parents=True)
        (self.musica / "Àlbum" / "CD 2").rename(c / "Un disc")
        self.llegeix_tots()
        a, b = sorted(self.c.albums, key=lambda x: x.pais)
        self.assertEqual((a.pais, a.epoca, b.pais, b.epoca), ("", "", "Itàlia", "Barroc"))
        self.aplica(canvis_etiquetes([a, b], "cotxe,  Nit de  pluja, COTXE"))
        self.aplica(canvis_etiquetes([b], "", "Cotxe") + canvis_album(b, {"epoca": "Classicisme"}))
        self.assertEqual((a.etiquetes, b.etiquetes), ("cotxe, Nit de pluja", "Nit de pluja"))

        def troba(text="", **f):
            return self.c.cerca(text, filtres=f)[0]
        self.assertEqual(troba(pais={"Itàlia"}, epoca={"Barroc", "Classicisme"}), [b])
        self.assertEqual(troba(pais={"Itàlia"}, epoca={"Barroc"}), [])
        self.assertEqual(troba(pais={""}), [a])
        self.assertEqual(troba(etiquetes={"cotxe", "Nit de pluja"}), [a])
        self.assertEqual(troba("PLUJA italia"), [b])
        self.assertEqual(self.c.recompte("pais", "", {"pais": {"Itàlia"}}), {"": 1, "Itàlia": 1})
        self.assertEqual(self.c.recompte("etiquetes", "", {"etiquetes": {"cotxe"}}),
                         {"cotxe": 1, "Nit de pluja": 1})
        self.aplica(restaura("album", [b]))
        self.assertEqual((b.epoca, b.etiquetes), ("Barroc", "Nit de pluja"))

    def test_filtre_per_compositor(self):
        p = self.a.pistes
        self.aplica(canvis_pistes(p[:1], {"compositor": "Bach"}) + canvis_pistes(p[1:3], {"compositor": "Vivaldi"})
                    + canvis_pistes(p[3:], {"compositor": ""}))

        def troba(text="", **f):
            return self.c.cerca(text, filtres=f)
        self.assertEqual(troba(compositor={"Bach"}), ([self.a], p[:1]))
        self.assertEqual(troba(compositor={"Bach", ""}), ([self.a], [p[0], p[3]]))
        self.assertEqual(troba(compositor={"Haydn"}), ([], []))
        self.assertEqual(self.c.recompte("compositor", "", {"compositor": {"Bach"}}),
                         {"Bach": 1, "Vivaldi": 1, "": 1})
        # Només es compten els compositors que donarien algun resultat.
        self.assertEqual(self.c.recompte("compositor", p[0].nom), {"Bach": 1, "Vivaldi": 1})
        self.aplica(canvi_nota("pista", p[0], "Meva"))
        self.assertEqual(troba(compositor={"Vivaldi"}, nota={"amb notes"}), ([], []))
        regles = {"filtres": {"compositor": ["Vivaldi", ""]}, "vista": "albums", "ordre": "titol"}
        self.assertEqual(self.c.pistes_regles(regles), p[1:])
        self.assertEqual(descriu_regles(regles), "Compositor: Vivaldi o sense compositor")

    def test_estrelles(self):
        desfer = self.aplica(canvis_estrelles([self.a], 4))
        self.assertEqual(self.a.estrelles, "4")
        self.assertEqual(canvis_estrelles([self.a], 4), [])
        self.aplica(restaura("album", [self.a]))
        (self.musica / "Àlbum").rename(self.musica / "Mogut")
        self.llegeix()
        self.assertEqual(self.a.estrelles, "4")
        self.assertEqual(self.c.cerca("", filtres={"estrelles": {"4", "5"}})[0], [self.a])
        self.assertEqual(self.c.cerca("", filtres={"estrelles": {""}})[0], [])
        self.assertEqual(self.c.recompte("estrelles"), {"4": 1})
        self.assertEqual(ordena("estrelles", {"", "2", "5"}), ["5", "2", ""])
        self.assertEqual(descriu_regles({"filtres": {"estrelles": ["", "4", "5"]}}),
                         "Estrelles: ★★★★★ o ★★★★ o sense valorar")
        self.aplica(desfer)
        self.assertEqual((self.a.estrelles, canvis_estrelles([self.a], 0)), ("", []))
        x, y, z = (Album(t, "", estrelles=e) for t, e in (("x", "2"), ("y", ""), ("z", "5")))
        self.assertEqual(ordena_albums([x, y, z], "estrelles"), [z, x, y])


class LlistesEscolta(Colleccions):
    # Només les proves pròpies: treu les heretades.
    locals().update({n: None for n in dir(Colleccions) if n.startswith("test_")})

    def test_llista_sobreviu_a_tot(self):
        p = self.a.pistes
        i = self.b.crea_llista("Nit", contingut([p[1], p[0], p[1]]))
        self.assertEqual(self.b.llistes(), [(i, "Nit", 3, None)])
        (self.musica / "Àlbum").rename(self.musica / "Mogut")
        self.llegeix()
        with self.b.con as con:
            con.execute("PRAGMA user_version=0")
        self.b.tanca()
        self.b = Biblioteca(self.musica)
        self.addCleanup(self.b.tanca)
        self.llegeix()
        claus = [c for c, _ in self.b.contingut_llista(i)]
        self.assertEqual(claus, [self.a.pistes[k].clau for k in (1, 0, 1)])
        self.assertIn("II. Adagio", self.b.contingut_llista(i)[0][1])
        abans = self.b.contingut_llista(i)
        self.b.esborra_llista(i)
        self.assertEqual((self.b.llistes(), self.b.contingut_llista(i)), ([], []))
        self.b.crea_llista("Nit", abans, i)
        self.assertEqual(self.b.contingut_llista(i), abans)

    def test_automatica_sempre_al_dia(self):
        regles = {"text": "adagio", "filtres": {"etiquetes": ["nit"]}, "vista": "pistes",
                  "ordre": "titol", "invers": True}
        i = self.b.crea_llista("Auto", regles=regles)
        [(_, _, n, desades)] = self.b.llistes()
        self.assertEqual((n, desades), (0, regles))
        self.assertEqual(self.c.pistes_regles(desades), [])
        self.aplica(canvis_etiquetes([self.a], "nit"))
        self.assertEqual(self.c.pistes_regles(desades), [self.a.pistes[1], self.a.pistes[3]])
        self.b.desa_regles(i, {"filtres": {"pais": [""]}, "ordre": "no existeix"})
        self.assertEqual(self.c.pistes_regles(self.b.llistes()[0][3]), self.a.pistes)
        self.assertEqual(descriu_regles(regles), "«adagio» · Etiquetes: nit")

    def test_automatica_en_ordre_d_albums(self):
        x, y = (Album(t, "", data=d) for t, d in (("A", "2000"), ("B", "1990")))
        for a in (x, y):
            a.pistes = [Pista(n, f"p{n}", "", 1, album=a) for n in (1, 2)]
        c = Colleccio([x, y])
        r = {"vista": "albums", "ordre": "any", "invers": False}
        self.assertEqual(c.pistes_regles(r), y.pistes + x.pistes)
        self.assertEqual(c.pistes_regles({**r, "invers": True}), x.pistes + y.pistes)

    def test_mou(self):
        for quins, desti, esperat in (([0], 5, "bcdea"), ([4], 0, "eabcd"), ([1, 3], 3, "acbde"),
                                      ([1, 2], 2, "abcde"), ([0, 4], 2, "baecd"), ([2], 3, "abcde")):
            self.assertEqual("".join(mou("abcde", quins, desti)), esperat, (quins, desti))


class Esborrar(Colleccions):
    locals().update({n: None for n in dir(Colleccions) if n.startswith("test_")})

    def camins(self, albums):
        pla = esborra.prepara(str(self.musica), albums)
        return sorted(c.removeprefix(f"{self.musica}/") for c in pla.camins), pla

    def test_carpeta_sencera(self):
        camins, pla = self.camins([self.a])
        self.assertEqual((camins, pla.compartida), (["Àlbum"], False))
        self.assertEqual(pla.fitxers, 7)

    def test_mai_l_arrel(self):
        for f in (self.musica / "Àlbum" / "CD 1").iterdir():
            shutil.copy(f, self.musica)
        shutil.rmtree(self.musica / "Àlbum")
        (self.musica / "llista.txt").write_text("meu")
        self.llegeix()
        camins, _ = self.camins([self.a])
        self.assertEqual(camins, ["so1.cue", "so1.flac"])

    def test_carpeta_amb_altra_musica(self):
        base = self.musica / "Àlbum"
        for nom in ("altre.flac", "no_llegit.dsf", "video.mkv"):
            with self.subTest(nom):
                (base / nom).write_bytes((base / "CD 1" / "so1.flac").read_bytes())
                camins, pla = self.camins([self.a])  # tot i no haver-se rellegit encara
                self.assertEqual((camins, pla.compartida), (["Àlbum/CD 1", "Àlbum/CD 2"], True))
                (base / nom).unlink()
        (base / "CD 1" / "altre.mp3").write_bytes(b"x")
        self.assertEqual(self.camins([self.a])[0], ["Àlbum/CD 1/so1.cue", "Àlbum/CD 1/so1.flac", "Àlbum/CD 2"])

    def test_dos_albums_a_la_mateixa_carpeta(self):
        junts = self.musica / "Junts"
        junts.mkdir()
        for n in (1, 2):
            for ext in ("flac", "cue"):
                (self.musica / "Àlbum" / f"CD {n}" / f"so{n}.{ext}").rename(junts / f"so{n}.{ext}")
            c = junts / f"so{n}.cue"
            c.write_text(c.read_text().replace("Disc de prova", f"Obra {'AB'[n - 1]}"))
        shutil.rmtree(self.musica / "Àlbum")
        self.llegeix_tots()
        self.assertEqual(len(self.c.albums), 2)
        self.assertEqual(self.camins(self.c.albums[:1])[0], ["Junts/so1.cue", "Junts/so1.flac"])
        self.assertEqual(self.camins(self.c.albums)[0], ["Junts"])

    def test_un_album_dins_de_la_carpeta_d_un_altre(self):
        dins = self.musica / "Àlbum" / "Bonus"
        dins.mkdir()
        shutil.copy(self.musica / "Àlbum" / "CD 1" / "so1.flac", dins / "bonus.flac")
        (dins / "meu.wma").write_bytes(b"x")
        self.llegeix_tots()
        (dins / "nou.dsf").write_bytes(b"x")
        camins, pla = self.camins(self.c.albums)
        self.assertEqual(camins, ["Àlbum/Bonus/bonus.flac", "Àlbum/Bonus/meu.wma", "Àlbum/CD 1", "Àlbum/CD 2"])
        self.assertEqual(pla.fitxers, 6)

    def test_oblida_tot_menys_les_copies(self):
        shutil.copytree(self.musica / "Àlbum", self.musica / "Còpia")
        imatge = self.d / "x.png"
        imatge.write_bytes(b"imatge")
        self.llegeix_tots()
        a, b = self.c.albums
        self.b.desa_correccions(canvis_estrelles([a], 5) + canvi_nota("pista", a.pistes[1], "Meva")
                                + [("album", a.clau, "caratula", str(imatge))])
        llista = self.b.crea_llista("L", contingut(a.pistes[:1]))

        def queden():
            return [self.b.con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                    for t in ("album", "correccio", "incorporacio")]
        self.b.oblida([a])
        self.assertEqual(queden(), [1, 3, 1])  # l'altra còpia encara fa servir les dades
        self.b.oblida([b])
        self.assertEqual(queden(), [0, 0, 0])
        self.assertEqual(list(rutes.caratules(self.musica).iterdir()), [])
        self.assertEqual(len(self.b.contingut_llista(llista)), 1)

    def test_si_falla_no_esborra_res(self):
        class Fitxer:
            def trash(self, _):
                raise esborra.GLib.Error.new_literal(esborra.Gio.io_error_quark(), "no",
                                                     esborra.Gio.IOErrorEnum.NOT_SUPPORTED)

        class Gio:
            io_error_quark, IOErrorEnum = esborra.Gio.io_error_quark, esborra.Gio.IOErrorEnum

            class File:
                new_for_path = staticmethod(lambda _c: Fitxer())
        _, pla = self.camins([self.a])
        with mock.patch.object(esborra, "Gio", Gio):
            self.assertEqual(esborra.a_la_paperera(pla), "Aquest disc no té paperera")
        self.assertFalse(esborra.falten(self.a))


class Ordre(unittest.TestCase):
    def test_albums(self):
        a, b, c = (Album(t, "", compositor=k, data=d, afegit=n) for t, k, d, n in (
            ("Op. 10", "Bach", "1990-05", 100), ("Op. 2", "Àvila", "", 300), ("Zas", "Bach", "1980", 200)))
        for ordre, esperat in (("compositor", [b, a, c]), ("titol", [b, a, c]), ("any", [c, a, b]),
                               ("afegit", [b, c, a])):
            self.assertEqual(ordena_albums([a, b, c], ordre), esperat, ordre)
        self.assertEqual(ordena_albums([a, b, c], "any", True), [a, c, b])
        self.assertEqual(ordena_albums([a, b, c], "afegit", True), [a, c, b])

    def test_nombres(self):
        self.assertEqual(sorted(["10. Air", "2. Aïllat", "2. air", "Zas", "1"], key=clau_ordre),
                         ["1", "2. Aïllat", "2. air", "10. Air", "Zas"])


class ModelLlista(unittest.TestCase):
    def test_avisa_nomes_del_que_canvia(self):
        m, avisos = Model(), []
        m.connect("items-changed", lambda _m, *x: avisos.append(x))
        a, b, c, d = (object() for _ in range(4))
        m.posa([a, b, c])
        vell = m.get_item(1)
        self.assertIs(vell.dada, b)
        m.posa([a, b, c])
        m.posa([a, b, c], {id(b)})
        self.assertIsNot(m.get_item(1), vell)
        m.posa([a, d, c])
        m.posa([])
        self.assertEqual(avisos, [(0, 0, 3), (1, 1, 1), (1, 1, 1), (0, 3, 0)])
        self.assertIsNone(m.get_item(0))

    def test_tram_gran(self):
        m, mides = Model(), []
        m.posa([object() for _ in range(2000)])
        m.connect("items-changed", lambda m_, *x: mides.append((x, m_.get_n_items())))
        noves = m.dades[:10] + m.dades[:9:-1]
        m.posa(noves)
        self.assertEqual(mides, [((10, 1990, 0), 10), ((10, 0, 1990), 2000)])
        self.assertIs(m.get_item(1999).dada, noves[-1])


if __name__ == "__main__":
    unittest.main()
