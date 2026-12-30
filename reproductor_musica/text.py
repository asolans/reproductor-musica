"""Comparació de textos sense accents, majúscules ni puntuació."""
import re
import unicodedata
from functools import lru_cache


@lru_cache(maxsize=50_000)
def normalitza(text):
    text = unicodedata.normalize("NFKD", text.casefold())
    return " ".join(re.findall(r"\w+", "".join(c for c in text if not unicodedata.combining(c))))


@lru_cache(maxsize=50_000)
def clau_ordre(text):
    """Com normalitza, però amb els nombres en ordre numèric: «2. Air» abans de «10. Air»."""
    return tuple(int(x) if i % 2 else x
                 for i, x in enumerate(re.split(r"(\d+)", normalitza(text), flags=re.ASCII)))
