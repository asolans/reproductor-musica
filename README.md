# Reproductor de música

Reproductor i gestor de música per a Linux, centrat en la biblioteca i les caràtules. Està pensat
per a col·leccions grans de discos, sobretot de música clàssica, i llegeix els fitxers `.cue`
sense haver de partir el disc. La interfície és en català.

**Versió 0.9.** Encara s'ha de provar a fons amb una col·lecció completa.

## Què fa

- Mostra la música en una graella de caràtules o en una llista de pistes que es pot ordenar.
- Reprodueix seguit els discos en un sol fitxer amb `.cue` i en mostra cada pista per separat.
- Permet corregir les dades dels àlbums i les pistes, i afegir-hi notes, etiquetes i estrelles.
- Filtra per compositor, època, país, gènere, etiquetes i valoració.
- Té llistes d'escolta fetes a mà i llistes automàtiques, que s'omplen soles segons uns filtres.
- Mou àlbums de carpeta i n'envia a la paperera, sempre amb confirmació.
- Respon a les tecles multimèdia i té un mode miniatura.

**No modifica mai el contingut dels fitxers de música.** Les correccions només es veuen en aquest programa.

## Què necessita

Està fet i provat amb Debian 13 i GNOME: Python 3.13, GTK 4.18, libadwaita 1.7 i GStreamer 1.26. No s'ha
provat amb versions anteriors ni en altres distribucions.

A Debian, les dependències s'instal·len així:

```sh
sudo apt install python3-gi python3-mutagen gir1.2-gtk-4.0 gir1.2-adw-1 \
  gir1.2-gstreamer-1.0 gstreamer1.0-plugins-base gstreamer1.0-plugins-good gstreamer1.0-libav
```

## Instal·lació

Baixa el codi i, des de la seva carpeta, obre el programa:

```sh
./reproductor
```

Per tenir-lo al menú d'aplicacions:

```sh
./installa
```

El llançador apunta a la carpeta del codi: si la canvies de lloc, torna a executar `./installa`. El nom
de la carpeta no pot contenir cap `%`. Per treure'l del menú, executa `./installa --treu`.

Si la finestra surt en blanc, prova `GSK_RENDERER=cairo ./reproductor`.

## Com es fa servir

El primer cop, el programa demana quina és la carpeta de música i la llegeix. Prem `F1` per veure
totes les dreceres de teclat.

### On es desen les dades

Tot el que hi afegeixes es desa a `_reproductor-musica/`, dins de la carpeta de música. Per canviar
d'ordinador o fer una còpia de seguretat, tanca el programa i copia la carpeta de música sencera.

A cada ordinador només es recorda on és aquesta carpeta, a `~/.config/reproductor-musica/carpeta`.

## Desenvolupament

Les proves s'executen amb:

```sh
python3 -m unittest discover -s proves
```

El disseny, les decisions preses i el funcionament intern són a [PROJECTE.md](PROJECTE.md).

## Llicència

Copyright © 2026 Angel Solans

Programa lliure sota la [Llicència Pública General de GNU](LICENSE), versió 3 o qualsevol de posterior.
Es distribueix sense cap garantia.
