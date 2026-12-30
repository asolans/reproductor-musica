"""Model de llista per a milers d'elements: només embolcalla els que es veuen."""
import weakref

from gi.repository import Gio, GObject


TRAM_GRAN = 500


class Element(GObject.Object):
    def __init__(self, dada):
        super().__init__()
        self.dada = dada


class Model(GObject.Object, Gio.ListModel):
    def __init__(self):
        super().__init__()
        self.dades = []
        self._vius = weakref.WeakValueDictionary()

    def do_get_item_type(self):
        return Element.__gtype__

    def do_get_n_items(self):
        return len(self.dades)

    def do_get_item(self, i):
        if i >= len(self.dades):
            return None
        dada = self.dades[i]
        element = self._vius.get(id(dada))
        if element is None or element.dada is not dada:
            element = self._vius[id(dada)] = Element(dada)
        return element

    def posa(self, noves, tocades=()):
        """Substitueix les dades avisant només del tram que canvia (conserva el desplaçament).

        tocades: id() dels objectes que són els mateixos però amb contingut nou.
        """
        velles, noves = self.dades, list(noves)

        def igual(a, b):
            return a is b and id(a) not in tocades
        i, a, b = 0, len(velles), len(noves)
        while i < min(a, b) and igual(velles[i], noves[i]):
            i += 1
        while a > i and b > i and igual(velles[a - 1], noves[b - 1]):
            a, b = a - 1, b - 1
        self._vius.clear()  # els elements tocats han de ser objectes nous perquè es tornin a dibuixar
        if a > i and b - i > TRAM_GRAN:
            # En una substitució, GTK demana tots els elements nous per reaprofitar-ne els
            # ginys. Amb desenes de milers és molt lent: val més treure i després afegir.
            self.dades = velles[:i] + velles[a:]
            self.items_changed(i, a - i, 0)
            self.dades = noves
            self.items_changed(i, 0, b - i)
        else:
            self.dades = noves
            if a > i or b > i:
                self.items_changed(i, a - i, b - i)
