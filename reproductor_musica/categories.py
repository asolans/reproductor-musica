"""Categories fixes i etiquetes lliures dels àlbums."""
from .text import clau_ordre, normalitza

CATEGORIES = (("compositor", "Compositor"), ("epoca", "Època"), ("pais", "País"), ("genere", "Gènere"),
              ("etiquetes", "Etiquetes"), ("estrelles", "Estrelles"))
_SENSE = {"compositor": "Sense compositor", "estrelles": "Sense valorar"}
AMB_NOTES = "amb notes"
POPULAR = "Popular"  # l'època que separa la música popular de la clàssica, que és tota la resta
AMBITS = (("classica", "Clàssica"), ("popular", "Popular"))

EPOQUES = ("Edat mitjana", "Renaixement", "Barroc", "Classicisme", "Romanticisme", "Segle XX",
           "Contemporània")
PAISOS = (
    "Alemanya", "Anglaterra", "Argentina", "Armènia", "Austràlia", "Àustria", "Bèlgica", "Bohèmia",
    "Brasil", "Canadà", "Catalunya", "Colòmbia", "Cuba", "Dinamarca", "Escòcia", "Espanya",
    "Estats Units", "Estònia", "Finlàndia", "Flandes", "França", "Geòrgia", "Grècia", "Holanda",
    "Hongria", "Índia", "Irlanda", "Islàndia", "Israel", "Itàlia", "Japó", "Letònia", "Lituània",
    "Mèxic", "Noruega", "Països Baixos", "País Basc", "País Valencià", "Perú", "Polònia", "Portugal",
    "Regne Unit", "Romania", "Rússia", "Suècia", "Suïssa", "Turquia", "Txèquia", "Ucraïna",
    "Uruguai", "Veneçuela", "Xile", "Xina")
_CONEGUTS = {normalitza(v): (camp, v) for camp, valors in (("epoca", EPOQUES), ("pais", PAISOS))
             for v in valors}
_CONEGUTS |= {"medieval": ("epoca", "Edat mitjana"), "contemporania": ("epoca", "Contemporània"),
              "contemporani": ("epoca", "Contemporània"), "estats units d america": ("pais", "Estats Units")}


def de_carpetes(noms):
    """Època i país a partir dels noms de les carpetes que contenen l'àlbum."""
    trobat = {}
    for nom in noms:
        if parella := _CONEGUTS.get(normalitza(nom)):
            trobat[parella[0]] = parella[1]
    return trobat


def separa(text):
    """Etiquetes d'un text separat per comes, sense repeticions."""
    vistes = {}
    for e in text.split(","):
        if e := " ".join(e.split()):
            vistes.setdefault(normalitza(e) or e, e)
    return list(vistes.values())


def ajunta(etiquetes):
    return ", ".join(sorted(separa(",".join(etiquetes)), key=clau_ordre))


def valors(album, camp):
    """Valors d'un àlbum en una categoria; '' vol dir sense classificar."""
    if camp == "nota":
        return [AMB_NOTES] if album.nota or any(p.nota for p in album.pistes or ()) else [""]
    if camp == "ambit":
        return ["popular" if normalitza(album.epoca) == normalitza(POPULAR) else "classica"]
    if camp == "compositor":  # el de l'àlbum és un resum: compten els de les pistes
        return list(dict.fromkeys(p.compositor for p in album.pistes or ())) or [""]
    text = getattr(album, camp)
    return (separa(text) if camp == "etiquetes" else [text] if text else []) or [""]


def compleix(album, filtres):
    """Qualsevol valor dins d'una categoria, totes les categories, i totes les etiquetes."""
    for camp, triats in filtres.items():
        if triats:
            te = valors(album, camp)
            if not (all if camp == "etiquetes" else any)(t in te for t in triats):
                return False
    return True


def estrelles(valor):
    return "★" * int(valor or 0)


def nom_valor(camp, valor):
    """Com es mostra un valor de la categoria."""
    if not valor:
        return _SENSE.get(camp, "Sense classificar")
    return estrelles(valor) if camp == "estrelles" else valor


def descriu_regles(regles):
    """Text que resumeix una llista automàtica."""
    parts = [f"«{regles['text']}»"] if regles.get("text") else []
    filtres = regles.get("filtres", {})
    parts += [nom for clau, nom in AMBITS if clau in filtres.get("ambit", ())]
    for camp, nom in CATEGORIES:
        if triats := filtres.get(camp):
            junts = " i " if camp == "etiquetes" else " o "
            parts.append(f"{nom}: " + junts.join(nom_valor(camp, v) if v else nom_valor(camp, v).lower()
                                                    for v in ordena(camp, triats)))
    if filtres.get("nota"):
        parts.append("Amb notes")
    return " · ".join(parts)


def ordena(camp, noms):
    """Les èpoques, per cronologia; les estrelles, de més a menys; la resta, alfabèticament.

    Sense classificar, al final.
    """
    if camp == "estrelles":
        return sorted(noms, reverse=True)
    def clau(v):
        cronologic = EPOQUES.index(v) if camp == "epoca" and v in EPOQUES else len(EPOQUES)
        return (v == "", cronologic, clau_ordre(v))
    return sorted(noms, key=clau)
