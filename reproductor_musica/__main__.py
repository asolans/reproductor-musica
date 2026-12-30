import logging
import sys

from .finestra import Aplicacio

logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")
sys.exit(Aplicacio().run(sys.argv))
