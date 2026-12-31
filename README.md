# Reproductor de música

Reproductor i gestor de música per a Linux, centrat en la biblioteca i les caràtules. Està pensat
per a col·leccions grans de discos, sobretot de música clàssica, i llegeix els fitxers `.cue`
sense haver de partir el disc. La interfície és en català.

**Versió 0.14.** Encara s'ha de provar a fons amb una col·lecció completa.

## Què fa

- Mostra la música en una graella de caràtules o en una llista de pistes que es pot ordenar.
- Reprodueix seguit els discos en un sol fitxer amb `.cue` i en mostra cada pista per separat.
- Permet corregir les dades dels àlbums i les pistes, i afegir-hi notes, etiquetes i estrelles.
- Salta de la música clàssica a la popular, o les mostra juntes, amb un sol clic.
- Filtra per compositor, època, país, gènere, etiquetes i valoració.
- Ordena els àlbums per compositor, títol, intèrprets, any, valoració, data d'incorporació o reproduccions.
- Agrupa les caixes de molts CD en col·leccions, que ocupen una sola caràtula a la graella.
- Compta quantes vegades s'ha reproduït cada disc.
- Té llistes d'escolta fetes a mà i llistes automàtiques, que s'omplen soles segons uns filtres.
- Mou àlbums de carpeta i n'envia a la paperera, sempre amb confirmació.
- Copia els àlbums que triïs a una altra biblioteca, nova o existent, per exemple en un disc extern.
- Respon a les tecles multimèdia i té un mode miniatura.

**No modifica mai el contingut dels fitxers de música.** Les correccions només es veuen en aquest programa.

## Instal·lació

Els paquets són a la pàgina de [versions](https://github.com/asolans/reproductor-musica/releases). Tria'n només un:

### Flatpak: per a qualsevol distribució

Funciona a banda del sistema, amb el seu propi entorn GNOME. Si encara no el tens, es baixa de
Flathub el primer cop i ocupa entre 1 i 2 GB. És per a ordinadors de 64 bits (x86_64).

```sh
flatpak install --user ./reproductor-musica_0.14_x86_64.flatpak
```

Per seguretat, només pot veure la carpeta personal i els discos muntats a `/media`, `/run/media` i `/mnt`.

### Paquet .deb: per a Debian 13 o posterior

Ocupa molt poc, perquè fa servir el GTK i el GStreamer del sistema. `apt` instal·la el que hi falti.

```sh
sudo apt install ./reproductor-musica_0.14_all.deb
```

### Des del codi

Calen Python 3.13, GTK 4.18, libadwaita 1.7 i GStreamer 1.26, o posteriors. A Debian 13:

```sh
sudo apt install python3-gi python3-mutagen gir1.2-gtk-4.0 gir1.2-adw-1 \
  gir1.2-gstreamer-1.0 gstreamer1.0-plugins-base gstreamer1.0-plugins-good gstreamer1.0-libav
```

Baixa el codi i, des de la seva carpeta, obre el programa amb `./reproductor`. Per tenir-lo al menú
d'aplicacions, executa `./installa`; per treure'l, `./installa --treu`. El llançador apunta a la carpeta
del codi: si la canvies de lloc, torna'l a executar. El nom de la carpeta no pot contenir cap `%`.

Si la finestra surt en blanc, prova `GSK_RENDERER=cairo ./reproductor`.

## Com es fa servir

El primer cop, el programa demana quina és la carpeta de música i la llegeix. Prem `F1` per veure
totes les dreceres de teclat.

### On es desen les dades

Tot el que hi afegeixes es desa a `_reproductor-musica/`, dins de la carpeta de música. Per canviar
d'ordinador o fer una còpia de seguretat, tanca el programa i copia la carpeta de música sencera.

A cada ordinador només es recorda on és aquesta carpeta, a `~/.config/reproductor-musica/carpeta`. El
Flatpak ho desa a part, a `~/.var/app/cat.reproductor.Musica/config/`, i per això ho torna a demanar.

## Desenvolupament

Les proves s'executen amb:

```sh
python3 -m unittest discover -s proves
```

Els paquets es fan amb `./paquets/fes-deb` i `./paquets/fes-flatpak`, i queden a `dist/`.

El disseny, les decisions preses i el funcionament intern són a [PROJECTE.md](PROJECTE.md).

## Llicència

Copyright © 2026 Angel Solans

Programa lliure sota la [Llicència Pública General de GNU](LICENSE), versió 3 o qualsevol de posterior.
Es distribueix sense cap garantia.
