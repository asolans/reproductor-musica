"""On viuen les dades: tot dins de la carpeta de música, perquè es pugui moure sencera.

A l'ordinador només es recorda quina és aquesta carpeta.
"""
import os
from pathlib import Path

NOM = "reproductor-musica"
# Visible, i no oculta: així no s'oblida en copiar el contingut de la carpeta de música.
SUBCARPETA = "_reproductor-musica"


def dades(arrel):
    return Path(arrel) / SUBCARPETA


def base_dades(arrel):
    return dades(arrel) / "biblioteca.db"


def miniatures(arrel):
    return dades(arrel) / "miniatures"


def caratules(arrel):
    """Caràtules triades per l'usuari."""
    return dades(arrel) / "caratules"


def te_dades(arrel):
    return base_dades(arrel).is_file()


def prepara(arrel):
    """Crea la subcarpeta de dades. Només s'ha de cridar quan l'usuari tria la carpeta: si es fes
    en obrir, amb el disc desconnectat es crearia una biblioteca buida al punt de muntatge."""
    dades(arrel).mkdir(exist_ok=True)


def carpeta_triada(cami):
    """Si s'ha triat la mateixa subcarpeta de dades, la carpeta de música és la que la conté."""
    cami = os.path.abspath(cami)
    return os.path.dirname(cami) if os.path.basename(cami) == SUBCARPETA else cami


def _record():
    valor = os.environ.get("XDG_CONFIG_HOME", "")
    base = Path(valor) if valor.startswith("/") else Path.home() / ".config"
    return base / NOM / "carpeta"


def carpeta_desada():
    """La carpeta de música d'aquest ordinador, o None si encara no se n'ha triat cap."""
    try:
        return os.fsdecode(_record().read_bytes()) or None
    except OSError:
        return None


def recorda_carpeta(arrel):
    f = _record()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(os.fsencode(arrel))
