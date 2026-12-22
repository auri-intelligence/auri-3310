"""Chiedi un brano: scrivi il titolo (anche a meta', anche solo l'artista) e il Compositore scrive il ritornello.

Le note vengono dall'archivio sulla microSD (auri/ritornelli.py), non dall'AI: un modello piccolo le
inventerebbe. Se il titolo non basta, il telefono chiede quale brano intendi.
"""
from auri import keys
from auri.ui import App, Menu, TextView, header, snake_load
from auri.ritornelli import Archivio
from apps.suonerie import Testo

MAX_TESTO = 30

# Il cervello qui ha un solo compito: dalla frase di chi scrive al nome del brano. Le note no.
COMPITO = ("Ricevi la richiesta di una canzone, scritta male o descritta a parole. Rispondi SOLO con "
           "artista e titolo della canzone, separati da ' - '. Niente altro. Se non sai il titolo, "
           "rispondi solo con le parole chiave piu' utili per cercarla.",
           (('quella di vasco sugli angeli', 'Vasco Rossi - Gli angeli'),
            ('la canzone di natale con le campanelle', 'James Lord Pierpont - Jingle Bells'),
            ('despasito', 'Luis Fonsi - Despacito'),
            ('beethoven elisa', 'Beethoven - Per Elisa')))


class Pensa(App):
    """L'AI riscrive la richiesta come 'artista - titolo'; poi si cerca di nuovo nell'archivio."""

    def __init__(self, sys, testo, fatto):
        super().__init__(sys)
        from auri.cervello import Cervello
        self.title = 'Che brano?'
        self.b = Cervello(sys)
        self.fatto = fatto
        self.b.chiedi(testo, COMPITO)

    def tick(self, now):
        self.b.poll()
        if self.b.done and not self.b.in_attesa_di_cervello():
            self.sys.pop()
            self.fatto((self.b.text or '').strip())
        return True

    def on_key(self, k):
        if k == keys.C:
            self.b.ferma()
            self.sys.pop()

    def draw(self, g):
        header(g, self.title)
        snake_load(g, self.sys.hal.ticks_ms(), 25, 'Ci penso...')


def archivio(sys):
    f = getattr(sys.hal, 'ritornelli_dir', None)
    d = f() if f else None
    a = Archivio(d) if d else None
    return a if a and a.presente() else None


def cervello_ok(sys):
    try:
        from auri.cervello import Cervello
        return Cervello(sys).motore() is not None
    except Exception:
        return False


def etichetta(r):
    # il menu ha 14 colonne: titolo prima, poi l'artista finche' ci sta
    t = r['titolo']
    return (t + ' - ' + r['artista']) if len(t) < 12 else t


def chiedi(sys, apri, testo=''):
    """apri(note, bpm, titolo) riceve il ritornello scelto."""
    arc = archivio(sys)
    if arc is None:
        sys.push(TextView(sys, 'Che brano?', "Manca l'archivio dei ritornelli sulla microSD."))
        return

    def cerca(s, pensato=False):
        ris, ignorate = arc.cerca(s)
        if not ris or (ignorate and not pensato and cervello_ok(sys)):
            if not pensato and cervello_ok(sys):
                # non e' un titolo che conosco: lo chiedo all'AI, che sa di cosa si parla
                sys.push(Pensa(sys, s, lambda r: cerca(r, True) if r else non_trovato(s, ignorate)))
                return
        if not ris:
            non_trovato(s, ignorate)
            return
        if ignorate:
            sys.toast('Ignoro: ' + ' '.join(ignorate))

        def scegli(r):
            def go():
                sys.pop()
                apri(r['note'], r['bpm'], r['titolo'])
            return go
        if len(ris) == 1:
            apri(ris[0]['note'], ris[0]['bpm'], ris[0]['titolo'])
            return
        # piu' brani possibili: il telefono chiede quale
        sys.push(Menu(sys, 'Intendi?', [(etichetta(r), scegli(r)) for r in ris]))

    def non_trovato(s, ignorate):
        sys.toast('Non lo trovo' + ((': ' + ignorate[0]) if ignorate else ''))
        chiedi(sys, apri, s)              # si riscrive senza perdere quello che c'era

    sys.push(Testo(sys, 'Che brano?', testo, MAX_TESTO, 'Titolo o artista', lambda s: len(s.strip()) >= 2, cerca))
