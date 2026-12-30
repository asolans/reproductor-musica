"""Decideix quan s'ha reproduït un disc. No depèn de la interfície ni del motor."""

_PAS_MAXIM = 2_000_000_000  # entre dos avisos de posició seguits; si n'hi ha més, és un salt


class Escolta:
    """Una escolta és el temps que sona un àlbum fins que en sona un altre o s'atura la música.

    Compta un sol cop, quan ja s'ha sentit la meitat del CD que sona. Els trossos saltats no hi sumen.
    """

    def __init__(self):
        self._album, self._pos = None, None
        self.sentit, self.comptada = 0, False

    def atura(self):
        self.__init__()

    def pista(self, p):
        """Comença a sonar una pista. Si el disc ja s'ha comptat i torna a la primera, és una escolta nova."""
        a = self._album
        mateix = a is not None and (a is p.album or a.clau == p.album.clau)
        if not mateix or (self.comptada and p.album.pistes and p.clau == p.album.pistes[0].clau):
            self.sentit, self.comptada = 0, False
        self._album, self._pos = p.album, None

    def avanca(self, p, posicio):
        """Posició actual dins de la pista. Retorna True just quan l'escolta s'ha de comptar."""
        if self._pos is not None and 0 < posicio - self._pos <= _PAS_MAXIM:
            self.sentit += posicio - self._pos
        self._pos = posicio
        if self.comptada:
            return False
        cd = sum(x.durada_ns for x in p.album.pistes or (p,) if x.disc == p.disc)
        self.comptada = self.sentit > 0 and self.sentit * 2 >= cd
        return self.comptada

    # Per continuar la mateixa escolta després de tancar el programa
    def estat(self):
        return [self.sentit, self.comptada]

    def recupera(self, estat):
        self.sentit, self.comptada = estat
