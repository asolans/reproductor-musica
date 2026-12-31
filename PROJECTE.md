# Reproductor-gestor de música

Data: 29 de desembre de 2026 · Equip: Linux, GNOME

## Objectiu
Un reproductor per a Linux centrat en la biblioteca i les caràtules, a la manera
del reproductor clàssic d'Apple a macOS: llista, etiquetatge i classificació,
sense haver de passar sempre per llistes de reproducció.

## Requisits
- Escrit en Python.
- Reprodueix múltiples formats.
- Vista de caràtules i vista de llista ordenable.
- Llegeix bé les etiquetes.
- Llegeix els fitxers `.cue` sense partir el disc.
- Permet etiquetar, classificar i documentar els àudios.
- Llistes d'escolta opcionals.
- Interfície actual.
- Ocupa poc espai al sistema: tot el que es creï o s'instal·li va a `/home`.
- **Una sola carpeta de música, portàtil:** el programa treballa amb una carpeta (i les que té a
  dins) i hi desa tot el que descriu la música. Per canviar d'ordinador, de disc o de lloc n'hi
  ha prou d'endur-se la carpeta i dir al programa on és.
- **Rendiment:** ha de gestionar amb fluïdesa uns 1.000 CD; les proves es fan
  amb 2.000 CD (40.000 pistes) per tenir marge. La música que hi ha ara a `~/Música` és només una mostra de prova.

## Aprenentatges

### Programes
| Programa | Estat | Observacions |
|---|---|---|
| Quod Libet | Instal·lat i provat | Reprodueix bé. No identifica les pistes d'un FLAC amb `.cue` extern |
| Strawberry | Descartat | Interfície antiga i flux de reproducció que no convenç. Llegeix `.cue` |
| Tauon | No provat | Interfície actual i anuncia suport de `.cue`, però gira al voltant de llistes |
| DeaDBeeF | No provat | Llegeix `.cue`, finestra configurable, aspecte sobri |
| Audacious, qmmp | No provats | Lleugers; llegeixen `.cue`, són més reproductors que gestors |

### Instal·lació
- El sistema té molt poc espai; millor instal·lar a la carpeta personal (`~/Apps`).
- No hi ha Flatpak instal·lat. El seu entorn GNOME pot ocupar prop d'1 GB.
- No he trobat cap AppImage oficial de Quod Libet.

### Equip (comprovat el 29 de desembre de 2026)
- Sistema: 12 GB lliures de 22. `/home`: 826 GB lliures.
- Ja hi ha Python 3.13, GTK 4, libadwaita 1.7, GStreamer 1.26 (FLAC, MP3, AAC, Opus),
  SQLite i `mutagen`. No cal instal·lar res.
- `mutagen` probablement va arribar amb Quod Libet: si es desinstal·la, cal comprovar-lo.

### Mostra de prova: 13 àlbums, 17 FLAC amb `.cue`, 264 pistes
- 15 dels 32 `.cue` són còpies en carpetes «Orig. cue» que no apunten a cap FLAC: s'ignoren.
- Molts FLAC sencers porten el títol i el número de la pista 2: per a les pistes mana el `.cue`.
- Hi ha àlbums repartits en carpetes CD1, CD2…: s'agrupen en un sol àlbum.
- Les caràtules tenen noms i carpetes molt variats.

### Fitxers `.cue`
- Cas de prova: Corelli, Sonates op. 5 núm. 7-12 (Brüggen, Bylsma, Leonhardt),
  un sol FLAC i sis pistes.
- `INDEX 01` marca l'inici de cada pista, en format mm:ss:fotogrames (75 per segon).
- `INDEX 00` és la pausa prèvia; altres índexs són subdivisions internes.
- El nom de la línia `FILE` hauria de coincidir amb el del FLAC. Es toleren diferències de majúscules, extensió
  i puntuació (aquesta, només si hi ha un únic candidat); si no es troba l'àudio, el `.cue` s'omet amb un avís.
- Cal admetre UTF-8 i cp1252, i tolerar cometes tipogràfiques mal tancades.

## Proposta

### Disseny
- **La biblioteca és el centre.** Graella de caràtules; en clicar un disc es veuen
  les pistes i sona seguit.
- **Vista de llista** amb columnes: compositor, intèrpret, obra, any.
- **`.cue`:** cada entrada es mostra com una pista normal; el FLAC no es toca.
- **Metadades pròpies** en una base de dades, sense modificar els originals. Les
  correccions de l'usuari es desaran a part de les dades llegides, perquè tornar a
  escanejar no les esborri. En els FLAC van lligades a l'empremta de l'àudio i es conserven
  si es mou o es reanomena la carpeta; en els altres formats, a la ruta del fitxer. El contingut dels fitxers de música i dels `.cue` no
  es modifica mai (decidit el 29 de desembre de 2026): les correccions només es veuen en aquest reproductor.
- **Model de dades:** àlbum → disc → obra → pista. Les obres es proposen a partir dels
  títols i es podran corregir.
- **Rols separats:** compositor, intèrprets i director.
- **Reproducció contínua:** el FLAC sona seguit i només canvia la pista mostrada.
- **Rendiment:** només es rellegeixen les carpetes que han canviat; les miniatures es
  generen en segon pla i la graella només crea els elements visibles.

### On es desa tot
- Codi: aquesta carpeta.
- Llançador i icona: `~/.local/share/applications/` i `~/.local/share/icons/`, posats per `./installa`.
- Dades: `_reproductor-musica/`, dins de la carpeta de música:
  - `biblioteca.db`: correccions, etiquetes, notes, llistes, dates d'incorporació i preferències.
  - `caratules/`: còpia de les caràtules triades a mà.
  - `miniatures/`: es pot esborrar sense perdre res.
- A cada ordinador només es recorda quina és la carpeta: `~/.config/reproductor-musica/carpeta`.

### Tecnologia proposada
- Python 3, GTK4 (PyGObject) i GStreamer: amb GNOME, bona part ja hi deu ser.
- SQLite per a la biblioteca.
- `mutagen` per a les etiquetes.

(La proposta inicial era PySide6 amb libmpv; es canvia per estalviar espai.)

### Fases
1. Llegir una carpeta amb `.cue`, mostrar caràtules i reproduir per pistes.
2. Vista de llista, cerca, edició d'etiquetes (una o moltes pistes), tecles multimèdia i MPRIS.
3. Classificació, notes i llistes opcionals.
4. Acabats: llançador d'escriptori i altres detalls.
5. Publicació: quan estigui més o menys a punt, pujar el programa a GitHub i fer-ne una *release*.

### Dificultat
Mitjana. El més delicat: el model de dades (obra, àlbum, pista, intèrpret, notes),
la reproducció contínua entre pistes d'un `.cue` i la fluïdesa amb col·leccions grans.

## On som (30 de desembre de 2026)
Fases 1, 2 i 3 acabades, incloses les **llistes automàtiques**. La fase 4 també:
llançador, menús amb el botó dret, reprendre on eres, mida de la finestra i ajuda. També hi ha el **mode miniatura**, el **filtre per compositors**, la **valoració amb estrelles**, i es poden **esborrar àlbums**, **canviar-los de carpeta** i **copiar-ne uns quants a una altra biblioteca**, nova o existent. El pas següent és
fer-lo servir amb música real i, després, la fase 5 (publicar-lo).

**Últimes comprovacions**, amb una còpia de les dades i ratolí i teclat simulats:
- Llistes automàtiques: aspecte revisat (també amb la finestra estreta) i mesurades amb 2.000 CD.
- Arrossegar pistes dins d'una llista: una, diverses alhora i fins a la vora, on la llista es desplaça.
- Tecles multimèdia: reprodueix/pausa, següent, anterior i atura.
- «Obre la carpeta» obre el gestor de fitxers a la carpeta del disc.

**Corregit de passada**
- Després de copiar, moure o esborrar els àlbums seleccionats, el mode de selecció quedava activat i un clic no obria el CD.
- Cada disc, llista o diàleg de llistes obert quedava en memòria per sempre. Ara s'allibera en tancar-lo.
- Amb filtres llargs, la finestra no es podia estrènyer: ara els botons passen a una altra línia.
- Els avisos amb «Desfés» feien cua; ara només es veu l'últim.
- Obrir els filtres d'una llista a la biblioteca és el doble de ràpid.

**Per començar el xat vinent**
- [ ] Fer-lo servir uns dies i anotar aquí el que calgui corregir.
- El primer cop que s'obri, el programa demanarà la carpeta de música i la llegirà.
- Els guions de prova i el generador de 2.000 CD eren temporals i no són al projecte; a «Com
  funciona» hi ha com refer la sessió de prova.

**Falta provar a mà:** el teclat i el ratolí físics, i escoltar-ho (les proves es fan sense so).

## Manera de treballar
Tasca ordinària després de cada millora, sense que calgui demanar-ho:
1. Passar totes les proves.
2. Actualitzar aquest document.
3. Fer un commit al repositori local, un per millora. Pujar-lo a GitHub és a part (fase 5).

## Com funciona
- **Llançador:** `./installa` el posa al menú d'aplicacions i `./installa --treu` l'en treu. Si es
  canvia de lloc la carpeta del codi, cal tornar-lo a executar. La carpeta no pot tenir cap `%` al nom.
  Els originals són a `escriptori/`; el nom dels fitxers ha de ser l'identificador de l'aplicació,
  `cat.reproductor.Musica`, perquè GNOME hi associï la finestra.
- Obrir-la: des del menú d'aplicacions o amb `./reproductor`. Si la finestra sortís en blanc: `GSK_RENDERER=cairo ./reproductor`.
- Proves: `python3 -m unittest discover -s proves`. Per provar la interfície sense tocar les
  dades reals, cal canviar `XDG_CONFIG_HOME` i triar una còpia de la música (`cp -rs` la fa amb
  enllaços, sense ocupar espai); per fer captures, `GSK_RENDERER=cairo GDK_DEBUG=no-vsync`.
- Per provar-la sense obrir res a la pantalla: `dbus-run-session` amb `gnome-shell --headless
  --unsafe-mode --virtual-monitor 1400x900` i un `XDG_RUNTIME_DIR` i `XDG_CONFIG_HOME` propis. El ratolí
  i les tecles se simulen amb `org.gnome.Mutter.RemoteDesktop`; cal desactivar `enable-hot-corners`.
  Amb `GDK_DEBUG=no-portals` i `ADW_DISABLE_PORTAL=1` no s'espera 25 s en obrir. El primer cop, el GNOME
  mostra un diàleg de benvinguda que es queda les tecles: es tanca amb Retorn. Cap finestra no té el focus fins que hi ha un
  teclat virtual: cal obrir la sessió de `RemoteDesktop` al principi i mantenir-la oberta.
- Una pàgina tancada es buida (`allibera`, `desmunta`): el que s'hagi de cridar després, com un
  «Desfés», no pot dependre de `self` de la pàgina o del diàleg.
- **Camins:** a la base de dades són relatius a la carpeta de música, i també les claus `cami:` dels
  àudios sense empremta. `Biblioteca` els converteix: a la resta del programa són absoluts.
- **Carpeta de dades:** només es crea quan l'usuari tria la carpeta (`rutes.prepara`). Si en obrir
  no es troba (disc desconnectat o carpeta moguda), es pregunta on és i no es crea res.
- Canviar de carpeta tanca la finestra i n'obre una altra (`Aplicacio.obre`).
- Cal tancar el programa abans de copiar la carpeta: en tancar, SQLite ho deixa tot a `biblioteca.db`.
- **Menús amb el botó dret** (`menus.py`): un sol controlador per llista. S'han d'obrir dins del mateix
  clic i no poden canviar de mida un cop oberts, o GNOME els tanca; per això no tenen separadors.
- **Selecció a la graella:** Ctrl+clic, Maj+clic (interval des de l'últim marcat), Ctrl+Maj+clic, Ctrl+A i Esc.
  La graella no fa servir la selecció de GTK, sinó `Finestra._triats`. Dins de la cerca, Ctrl+A i Esc són del text.
  En començar a copiar els àlbums seleccionats, i després de moure'ls o esborrar-los, se surt del mode de selecció: si no,
  un clic marcaria el CD en lloc d'obrir-lo.
  Un clic en un lloc buit de la graella també en surt. Si la selecció ha començat amb el teclat, també un clic en un CD no
  marcat, i el clic següent ja l'obre; si ha començat amb el botó, aquest clic el marca (`_amb_tecles`).
- **Reprendre on eres:** `config` desa `cua` (claus) i `sona` (posició a la cua i punt) en canviar de
  pista, en pausar i en tancar. En obrir, queda en pausa. Si estava aturat, no es recupera res.
- **Reproducció:** sempre seguida i en ordre; repetir i aleatori, descartats (29 de desembre de 2026).
- **Miniatura** (`miniatura.py`): la ✕ i Ctrl+W amaguen la finestra principal i en mostren una de petita; la
  música no es talla. Si no hi ha cap pista carregada, la ✕ tanca de debò.
  - Es tanca de debò amb «Surt» (botó de la capçalera, menú principal i miniatura), Ctrl+Q, i Alt+F4 a la miniatura. Des del codi, sempre
    amb `Finestra.surt()`: `close()` només passa a miniatura. Per mostrar la finestra gran, `Finestra.amplia()`.
  - Obrir el programa des del menú d'aplicacions torna a la finestra gran.
  - L'avís del primer cop queda desat a `config` (`avis_miniatura`). Els errors es mostren a la finestra visible.
  - Límit de GNOME amb Wayland: el programa no pot posar-la sempre visible ni triar on surt; sempre visible
    ho pot activar l'usuari amb Alt+Espai.
- **Paquets** (`paquets/`): `fes-deb` i `fes-flatpak` els deixen a `dist/`, que no es puja al repositori.
  - El `.deb` depèn del GTK, el GStreamer i el mutagen del sistema: incloure-ho tot serien uns 600 MB.
  - El Flatpak fa servir `org.gnome.Platform` 51 (Python 3.14, GStreamer 1.28) i hi copia el mutagen de l'ordinador.
    Les proves també passen a dins. En canviar d'entorn, cal tornar-les a passar.
  - Per a una versió nova: canviar `__init__.py`, el `metainfo.xml` i els noms dels fitxers al `README`; fer els paquets,
    provar-los, posar l'etiqueta `vX.Y` i crear la *release* a GitHub.
  - Per provar-los, cal copiar `proves/` fora del projecte i posar el codi del paquet a `PYTHONPATH`: si no, `test_nucli` hi
    afegeix la carpeta del projecte i es prova el codi d'aquí. Amb el Flatpak, en una sessió amagada no es carreguen imatges.
    Les del Flatpak s'han de llançar dins de l'aplicació (`flatpak run --command=python3 cat.reproductor.Musica`): amb
    `org.gnome.Platform` sol, fallen les que creen imatges.
  - Versions: 0.9, 0.10, 0.11, 0.12 i 0.13 (30 de desembre de 2026), i 0.14 (31 de desembre). La 0.10 hi afegeix les còpies a una altra biblioteca i els canvis dels filtres.
    La 0.11, el nombre de CD a la capçalera i la correcció de la comparació de fitxers en afegir àlbums a una altra biblioteca.
    La 0.12, el commutador entre clàssica i popular, i la selecció d'àlbums que es treu sola o amb un clic a fora.
    La 0.13, el recompte de reproduccions de cada disc i l'ordre per aquest número.
    La 0.14, les col·leccions de CD: agrupades a mà o detectades soles, amb la seva pàgina, dades comunes i caràtula.
- La versió és a `__init__.py`, i les dreceres que es mostren, a `ajuda.py`.
- Mòduls a `reproductor_musica/`: `rutes` (on és cada cosa), `inici` (tria de la carpeta), `cue` (lector de `.cue`), `obres` (agrupació), `escaner`,
  `biblioteca` (SQLite), `colleccio` (cerca, ordre i edició en memòria), `caratules`
  (miniatures), `motor` (GStreamer), `escoltes` (quan es compta una reproducció), `mpris` (tecles multimèdia) i la interfície:
  `finestra`, `disc`, `llista` (vista de pistes), `llistes` (d'escolta), `filtres`, `editor`, `models`, `ginys`,
  `colleccions` (diàlegs i pàgina de les col·leccions de CD), `esborra` (paperera), `trasllat` (canvis de carpeta), `copia` (còpies a una altra biblioteca), `miniatura` i `controls` (botons i barra de progrés, compartits per la barra i la miniatura).
- Si es canvia la manera de llegir els discos, cal canviar `VERSIO` a `escaner.py`. Si es
  canvien les taules, `VERSIO_ESQUEMA` a `biblioteca.py`: només s'esborren les taules
  de `_DERIVADES`, mai les que contenen feina de l'usuari.
- **Classificació:** època, país i gènere (categories fixes) i etiquetes lliures, per àlbum.
  L'època i el país es dedueixen de les carpetes («Itàlia», «Romanticisme»…) i es poden
  corregir. Les llistes de noms coneguts són a `categories.py`.
- **Nombre de CD:** a l'esquerra de la capçalera. Amb una cerca o filtres, «12 de 340 CD»; a «Llistes», sempre el total.
  - Un àlbum de dos discos compta com a dos; un sense número de disc, com a un. Amb filtres se sumen tots els CD dels
    àlbums que es mostren, encara que la cerca només encerti pistes d'un dels discos.
  - `Biblioteca.albums` ja porta els CD de cada àlbum (`Album.cd`): en filtrar només se sumen, sense tornar a la base de dades.
- **Col·leccions de CD** (`colleccions.py`): els àlbums d'una caixa o edició gran ocupen una sola caràtula a la graella.
  - Es fan a mà, amb «Agrupa com a col·lecció…» al menú del botó dret: els àlbums seleccionats o, des d'un de sol, tots els de la
    seva carpeta. Amb el nom d'una que ja existeix, s'hi afegeixen. «Treu de la col·lecció» i «Desfés la col·lecció» no toquen cap
    fitxer. Les carpetes amb nom propi no s'agrupen soles: `clàssica/Itàlia` té desenes d'àlbums i no és cap col·lecció.
  - Es desa el nom a cada àlbum, com les estrelles (`correccio`, camp `colleccio`): es conserva en moure, i va a les còpies.
  - «Edita la col·lecció…» (també el llapis de la seva pàgina i Ctrl+E) canvia el nom i les dades comunes de tots els CD: compositor,
    intèrprets, direcció, any, època, país, gènere i etiquetes. Val per a tots, encara que hi hagi un filtre; els camps que no es
    toquen es queden com estan. Les dades són de cada CD: la col·lecció no en té de pròpies, i un CD que s'hi afegeixi després no les hereta.
  - A la graella hi ha un `Grup` (`colleccio.py`), amb els mateixos camps que un `Album`. `membres` són els àlbums que representa
    qualsevol dels dos: per a la selecció i els menús s'ha de fer servir sempre això.
  - Amb una cerca o filtres diu «3 de 50 CD» i en obrir-la només es veuen aquests, amb «Mostra'ls tots». El menú i la selecció també
    valen només per als que es veuen, també per esborrar; «Edita la col·lecció…» i desfer, per a tota la col·lecció.
  - La caràtula es tria a «Edita la col·lecció…», i allà mateix es pot tornar a l'automàtica. Es desa a tots els CD (`correccio`, camp
    `caratula_caixa`) i no canvia la de cap. Un CD que en surt o que passa a una altra col·lecció no se l'emporta.
  - Si no se n'ha triat cap, és la de la caixa o la del primer CD que en té; dins, van per l'ordre de les carpetes. Les reproduccions se sumen, la data
    d'incorporació és la de l'última, l'any és el primer, i no té estrelles pròpies (en ordenar per estrelles va al final).
  - «Pistes» i les llistes automàtiques no agrupen res.
- **Caixes de CD** (`CD01`, `CD02`…, o molts discos en una sola carpeta): a partir de 10 CD (`escaner.MOLTS_CD`), cada CD és un àlbum i la
  caixa, una col·lecció amb el nom de la carpeta (`Album.caixa`). Amb menys, són discos d'un sol àlbum.
  - Es pot canviar en cada cas al menú del botó dret: «Converteix en un sol àlbum» (per a una òpera llarga) i «Converteix els N CD
    en una col·lecció». Es desa a `correccio` (camp `separa`), a la clau de cada CD, i es torna a llegir només aquella carpeta.
    En separar, la classificació corregida passa a tots els CD i el títol, a la col·lecció; les notes i les estrelles es queden al primer.
  - En separar-los sols també s'hi anota: si se n'esborren o se'n copien uns quants, encara que en quedin menys de 10, continuen separats.
  - Títol: «CD 3 · …» i el nom propi del CD, si en té. Els noms que es repeteixen són de la caixa: llavors hi van les obres.
  - Les imatges i els PDF d'una carpeta `CD01`, encara que sigui dins de `Scans`, són d'aquell CD. La resta són de la caixa, i
    d'allà surt la caràtula de la col·lecció (`caratula_caixa`) i la dels CD que no en tenen.
  - Tots comparteixen `carpeta`, la de la caixa: es mou sencera, i un CD de sol no se'n pot treure. Esborrar i copiar sí que van CD per CD.
  - Provat amb els 60 CD de Beethoven: es llegeixen en 1 s, i es converteixen en un sol àlbum i a l'inrevés en menys d'1 s.
- **Clàssica i popular:** el commutador «Tot / Clàssica / Popular», a l'esquerra dels filtres, i Ctrl+1, Ctrl+2 i Ctrl+3.
  - És popular l'àlbum amb l'època «Popular» (`categories.POPULAR`, sense mirar majúscules); la resta és clàssica, també la que no té època.
  - Es combina amb la cerca i els altres filtres, i els recomptes en depenen. «Treu tots els filtres» no el toca. Es recorda en tancar (`config`: `ambit`).
  - Per dins és un filtre més (`ambit`): si es desa una llista automàtica, hi queda. Les llistes no canvien amb el commutador.
  - En obrir els filtres d'una llista, el commutador es posa com quan es va desar. En clicar una pastilla de la fitxa d'un disc que
    no hi sortiria, passa a «Tot».
  - L'editor proposa «Popular» com a època, però no es dedueix del nom de les carpetes.
- **Filtres:** dins d'una categoria val qualsevol dels valors triats; entre categories s'han
  de complir totes; de les etiquetes, també totes.
  - **Compositor:** mira el de cada pista, no el resum de l'àlbum. A la vista de pistes i a les llistes
    automàtiques només surten les del compositor triat; el recompte és d'àlbums.
  - Cada desplegable té a baix «Treu aquest filtre», que en buida només la categoria i es tanca. «Treu tots els filtres», sempre a la barra, els buida tots; és en gris si no n'hi ha cap.
  - A partir de 13 valors, qualsevol desplegable té un camp de cerca (`AMB_CERCA`).
- **Estrelles:** d'1 a 5 per àlbum, desades com a camp propi de `correccio` (`estrelles`, text). Es posen a la fitxa o
  amb «Valora…» al menú del botó dret, també a uns quants àlbums alhora. Clicar la valoració actual la treu. Es veuen a la
  graella i serveixen per filtrar, ordenar i fer llistes automàtiques. «Torna a les dades llegides» no les esborra.
- **Reproduccions:** quantes vegades s'ha reproduït cada àlbum (`escoltes.py`; taula `reproduccio`, per la clau de l'àlbum).
  - Es compta un sol cop, quan s'ha sentit la meitat del CD que sona. Una pista solta o un tast no hi sumen, ni els trossos saltats.
    Un àlbum d'uns quants CD compta un cop per escolta, no un per CD.
  - L'escolta s'acaba quan sona un altre àlbum o s'atura la música. Si el disc ja s'ha comptat i es torna a la primera pista, en
    comença una de nova. Pausar o tancar el programa no la talla (`config`: `escolta`).
  - Es veu a la graella, a la fitxa i a la columna «Cops (disc)» de «Pistes». S'hi ordena amb «Més reproduïts» o amb la columna.
  - Es conserva en moure la carpeta i va a les còpies; en afegir a una altra biblioteca, no canvia el que ja hi hagi. S'esborra amb l'àlbum.
  - No hi ha dades d'abans del 30 de desembre de 2026: tots els àlbums comencen a zero.
- **Esborrar àlbums** (`esborra.py`, al menú del botó dret i a la fitxa): és l'única acció que treu fitxers de música.
  - Els fitxers van a la paperera, amb confirmació. Si el disc no en té, no s'esborra res.
  - Les notes, les estrelles, les etiquetes, les correccions i la caràtula triada s'esborren del tot, sense «Desfés»
    (decidit el 30 de desembre de 2026). Si hi ha una altra còpia del mateix àudio, es conserven per a la còpia.
  - Una carpeta només hi va sencera si no conté cap àudio d'un altre àlbum, encara que sigui d'un format que el programa
    no llegeix. Si en conté, només se'n treuen els àudios, els `.cue` i les carpetes de CD de l'àlbum; les imatges es queden.
    La carpeta de música mai no hi va sencera.
  - Si en sona una pista, la música s'atura. A les llistes fetes a mà, les pistes queden com a no trobades.
  - Si alguna cosa falla, els àlbums que encara tenen àudio conserven totes les dades.
- **Canviar de carpeta** (`trasllat.py`, «Mou a una altra carpeta…» al menú del botó dret i a la fitxa): un àlbum o uns quants.
  - Mou la carpeta sencera, sempre dins de la carpeta de música, amb confirmació. No copia res: si la destinació és en un
    altre disc, falla i es queda tot com estava.
  - No es mou si a la destinació n'hi ha una amb el mateix nom, si conté altres àlbums que no s'han triat o si els
    fitxers són solts a la carpeta de música. En un bloc, el diàleg diu quines es mouran i quines no.
  - Es conserva tot també en els formats sense empremta: `Biblioteca.trasllada` canvia les claus `cami:` i els camins. L'època
    i el país deduïts de les carpetes es recalculen; els corregits es mantenen. El que sona no es talla.
  - Per desfer-ho, l'avís o «Desfés l'últim canvi de carpeta» al menú principal, que també val després de tancar el
    programa (`config`: `ultim_trasllat`). Només se'n recorda l'últim.
  - Abans de cada carpeta s'anota el pas a `config` (`trasllat`). Si s'interromp a mitges, `trasllat.recupera` ho acaba en obrir.
  - Si hi ha un escaneig en curs, s'atura abans de moure res (`_sense_escanejar`).
- **Biblioteca nova amb una còpia** (`copia.py`, «Crea una biblioteca nova amb…» al menú del botó dret): un àlbum o uns quants.
  - Copia les carpetes senceres dels àlbums a una carpeta buida, fora de la de música, amb confirmació i mirant si hi cap.
    Els originals es queden on són (decidit el 30 de desembre de 2026). Els àlbums que no s'han triat no s'hi copien, encara que
    comparteixin carpeta o siguin a dins. Si a un àlbum li falta algun àudio, no es copia i el diàleg ho diu.
  - Els fitxers conserven el camí relatiu i la data: hi valen les mateixes claus, també les `cami:`, i en obrir-la no es rellegeix res.
  - `Biblioteca.copia_dades` hi passa les correccions, les notes, les etiquetes, les estrelles, les caràtules triades i les dates
    d'incorporació. De les llistes fetes a mà, només les pistes copiades, i cap de buida; les automàtiques, totes. Les
    preferències (ordre, volum, mida) no hi van.
  - Es fa en segon pla, amb el percentatge i «Cancel·la» a dalt de la biblioteca. Si es cancel·la o falla, només es treu el que
    s'ha creat. Mentrestant no es pot canviar de carpeta, i en sortir es demana què fer.
  - Les dades s'escriuen al final: si l'ordinador s'apaga a mitges, hi queden fitxers copiats però cap biblioteca.
  - En provar diàlegs des d'un guió, cal prémer el botó (`clicked`): emetre `response` deixa el diàleg obert i `surt` només tanca el diàleg.
- **Afegir àlbums a una altra biblioteca** (també a `copia.py`, «Afegeix a una altra biblioteca…» al menú del botó dret):
  copia els àlbums a una biblioteca que ja existeix, al mateix camí relatiu, i no canvia res del que ja hi ha.
  - No es copia un àlbum si ja hi és (mateix àudio), si hi falten fitxers, si al seu lloc n'hi ha un de diferent o si a la mateixa
    carpeta n'hi ha un altre amb el mateix títol. El diàleg diu quins i per què. Els fitxers idèntics s'aprofiten.
  - Per saber si dos fitxers són idèntics es llegeixen sencers cada cop (`copia._iguals`). No s'hi ha de fer servir `filecmp`:
    recorda el resultat vell si el fitxer canvia però conserva la mida i la data.
  - Hi van les correccions, les notes, les etiquetes, les estrelles i les caràtules triades (`Biblioteca.copia_correccions`). Les
    llistes no. Els àlbums hi entren amb la data d'avui, com qualsevol altre de nou.
  - Si es cancel·la o falla durant la còpia, l'altra biblioteca queda com estava. Quan les dades ja hi són, no es desfà: si la
    lectura s'interromp, s'acaba en obrir-la.
  - Si és d'una altra versió de les taules (`VERSIO_ESQUEMA`), cal obrir-la abans: aquí no se sabria quins àlbums té.
  - `config` recorda l'última (`biblioteca_externa`) i el selector de carpetes s'hi obre.
- **Notes:** per àlbum i per pista, com un camp més de `correccio`. Es cerquen i es filtren;
  «Torna a les dades llegides» no les esborra, i tampoc les etiquetes.
- **Llistes d'escolta:** `llista` i `llista_pista`. Cada posició desa la clau de l'àudio i un
  text descriptiu, que es mostra si algun dia el fitxer no es troba. En reproduir, la cua és
  una còpia: els canvis posteriors a la llista no afecten el que ja sona.
- **Llistes automàtiques:** `llista.regles` desa en JSON `text`, `filtres`, `vista` (`albums` o
  `pistes`), `ordre` i `invers`; és NULL a les fetes a mà. Les pistes no es desen: les calcula
  `Colleccio.pistes_regles`.
- **Data d'incorporació:** el moment en què l'escàner troba l'àlbum per primer cop, sempre posterior
  a totes les desades (`Biblioteca.data_entrada`). La de creació del fitxer no serveix: un CD baixat
  ahir i mogut avui a la biblioteca conserva la d'ahir. Només s'usa en llegir una biblioteca nova,
  perquè no quedin tots iguals. Es desa a `incorporacio` i després ja no canvia, ni en etiquetar ni en moure.
- Les correccions, les etiquetes, les notes, les llistes, les dates d'incorporació i les reproduccions només són a `_reproductor-musica/`: una còpia de seguretat de la carpeta de
  música ja les inclou.
- S'usa `playbin` i no `playbin3`, que es penjava en canviar de pista al final d'un disc.

### Rendiment amb 2.000 CD simulats (40.000 pistes)
| Mesura | Resultat |
|---|---|
| Obrir, amb la biblioteca ja llegida | uns 2 s |
| Cercar | 15-350 ms segons els resultats |
| Ordenar, filtrar o editar | 0,3-0,5 s |
| Obrir una llista a mà de 8.000 pistes | 0,2 s |
| Moure'n una pista | 0,1 s |
| Obrir una llista automàtica (de 1.000 a 35.000 pistes) | 0,25-0,35 s |
| Editar un àlbum amb una d'oberta | 0,2-0,3 s |
| Obrir-ne els filtres a la biblioteca | 0,4 s |
| Memòria, mesura anterior | 400-650 MB |
| Memòria, obrint només llistes automàtiques | 200 MB, amb un pic de 360 |

Els fitxers simulats són petits i en memòria: el primer escaneig real serà més lent.

## Pendent
- [x] Comprovar quines dependències ja hi ha instal·lades.
- [x] Decidir la mida de la col·lecció: uns 1.000 CD.
- [x] Escriure la primera versió (fase 1): graella, pistes i reproducció.
- [x] Fase 2: llista ordenable, cerca, edició d'àlbums i pistes, tecles multimèdia i MPRIS.
- [ ] Provar-la amb la col·lecció completa.
- [x] Decidir si cal escriure les correccions dins dels fitxers de música: no, només al reproductor.
- [x] Fase 3, primera part: categories, etiquetes, filtres, ordre dels àlbums i botó per obrir la carpeta.
- [x] Fase 3, segona part: notes per àlbum i per pista.
- [x] Fase 3, tercera part: llistes d'escolta fetes a mà.
- [x] Fase 3, quarta part: llistes automàtiques.
- [x] Totes les dades dins de la carpeta de música, amb camins relatius.
- [x] Fase 4, primera part: llançador d'escriptori amb icona.
- [x] Fase 4, segona part: menús amb el botó dret, reprendre on eres, mida de la finestra, dreceres i «Quant a».
- [x] Prestació: **recol·locar les carpetes dels CD** (30 de desembre de 2026). El comportament és a «Com funciona».
- [x] Prestació: **esborrar àlbums de la col·lecció** (30 de desembre de 2026). El comportament és a «Com funciona».
- [x] Prestació: **filtre per compositors** (30 de desembre de 2026). El comportament és a «Com funciona».
- [x] Prestació: **mode miniatura en tancar la finestra** (30 de desembre de 2026). El comportament és a «Com funciona».
- [x] Prestació: **valorar els àlbums amb estrelles** (30 de desembre de 2026). El comportament és a «Com funciona».
- [x] Prestació: **ordenar i filtrar els àlbums per la seva valoració** (30 de desembre de 2026). El comportament és a «Com funciona».
- [x] Prestació: **treure un filtre des del seu desplegable** (30 de desembre de 2026). El comportament és a «Com funciona».
- [x] Prestació: **botó «Treu tots els filtres» sempre a la barra** (30 de desembre de 2026). El comportament és a «Com funciona».
- [x] Prestació: **crear una biblioteca nova amb una còpia d'uns àlbums** (30 de desembre de 2026). El comportament és a «Com funciona».
- [x] Prestació: **afegir els àlbums seleccionats a una altra biblioteca** (30 de desembre de 2026). El comportament és a «Com funciona».
- [x] Prestació: **nombre de CD a la finestra principal**, total i filtrat (30 de desembre de 2026). El comportament és a «Com funciona».
- [x] Prestació: **commutador entre clàssica i popular** (30 de desembre de 2026). El comportament és a «Com funciona».
- [x] Prestació: **recompte de reproduccions de cada disc, i ordenar-los per aquest número** (30 de desembre de 2026). El comportament és a «Com funciona».
- [x] Prestació: **col·leccions de CD, agrupades a mà** (31 de desembre de 2026). El comportament és a «Com funciona».
- [x] Prestació: **col·leccions detectades soles a partir de les carpetes `CD01`, `CD02`…** (31 de desembre de 2026). El comportament és a «Com funciona».
- [x] Prestació: **editar les dades comunes d'una col·lecció** (31 de desembre de 2026). El comportament és a «Com funciona».
- [x] Prestació: **triar la caràtula d'una col·lecció** (31 de desembre de 2026). El comportament és a «Com funciona».
- [ ] Fase 5: pujar-lo a GitHub i fer-ne una *release*, per tenir-lo disponible. Abans cal:
  - [fet el 30 de desembre de 2026] repositori privat a GitHub, `reproductor-musica`, amb llicència GPL 3 o posterior;
  - decidir quan es fa públic;
  - [fet el 30 de desembre de 2026] repositori git local i `.gitignore`;
  - [fet el 30 de desembre de 2026] `README` amb les dependències i com instal·lar-lo;
  - [fet el 30 de desembre de 2026] format de la *release*: un `.deb` i un Flatpak;
  - provar els paquets en un altre ordinador;
  - tornar a revisar que no s'hi publiqui res personal. El correu i el nom de l'ordinador ja s'han tret de l'historial.
