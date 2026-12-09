"""Messaggi: come il menu Messaggi del 3310 (simulato, nessun SMS vero parte).

Scrivi messaggi col T9 a pressioni multiple e il contatore dei 160 caratteri, Ricevuti, Inviati,
Modelli, Smiley e Messaggi illustrati (i disegni di Natale di apps/auguri.py). Testi nostri, originali.
"""
from auri import keys
from auri.ui import App, Menu, TextView, header, softkey
from auri.gfx import W
from auri.t9 import MultiTap
from auri.sound import NOTIFY

MAX = 160
MODELLI = ('Chiamami', 'Sono in ritardo', 'Ci vediamo alle', 'Dove sei?', 'Sono in riunione', 'Grazie!',
           'Buon compleanno!', 'Ti voglio bene')
SMILEY = (':-)', ':-(', ';-)', ':-D', ':-P', ':-O', ':-*', '<3', 'X-(', '8-)')
RICEVUTI = (
    ('Mamma', 'Hai mangiato? Copriti che fa freddo. Ricarica il telefono!'),
    ('Marco', 'Stasera partita a Snake da me? Porta il caricabatterie'),
    ('Giulia', 'Squillami quando esci :-)'),
    ('Vodafone', 'Il tuo credito residuo e\' di 2.000 lire.'),
)


def _box(sys):
    return sys.hal.load('messaggi', None) or {'inviati': []}


class Scrivi(App):
    """L'editor del 3310: testo su tre righe, contatore in alto a destra, Navi = Opzioni."""

    def __init__(self, sys, text=''):
        super().__init__(sys)
        self.mt = MultiTap(text)

    def on_key(self, k):
        now = self.sys.hal.ticks_ms()
        if k == keys.NAVI:
            self.sys.push(Menu(self.sys, 'Opzioni', self.opzioni()))
            return
        if k == keys.C and not self.mt.text:
            self.sys.pop()
            return
        if len(self.mt.text) >= MAX and k in '0123456789*' and not self.mt.pending(now):
            return
        self.mt.key(k, now)

    def on_long(self, k):
        if not self.mt.long(k):
            super().on_long(k)

    def tick(self, now):
        return True

    def insert(self, s):
        self.mt.text = (self.mt.text + s)[:MAX]

    def opzioni(self):
        sys = self.sys

        def back(f):
            def go():
                sys.pop()
                f()
            return go

        def invia():
            if self.mt.text.strip():
                sys.push(Numero(sys, self.mt.text))

        def modello():
            sys.push(Menu(sys, 'Modelli', [(m, back(lambda m=m: self.insert(m))) for m in MODELLI]))

        def smiley():
            sys.push(Menu(sys, 'Smiley', [(s, back(lambda s=s: self.insert(s))) for s in SMILEY]))

        def cancella():
            self.mt.text = ''
        return [('Invia', back(invia)), ('Usa modello', back(modello)), ('Smiley', back(smiley)),
                ('Cancella testo', back(cancella))]

    def draw(self, g):
        txt = self.mt.text
        cnt = '%d/1' % (MAX - len(txt))
        g.text(cnt, W - 6 * len(cnt), 0)
        if self.mt.upper:
            g.text('Abc', 0, 0)
        lines, line = [], ''
        for ch in txt:
            line += ch
            if len(line) == 14:
                lines.append(line)
                line = ''
        lines.append(line)
        show = lines[-3:]
        for i, l in enumerate(show):
            g.text(l, 0, 10 + i * 9)
        if (self.sys.hal.ticks_ms() // 400) % 2:
            g.vline(6 * len(show[-1]), 10 + (len(show) - 1) * 9, 8)
        softkey(g, 'Opzioni')


class Numero(App):
    """Numero del destinatario (solo cifre), poi la busta parte."""

    def __init__(self, sys, text):
        super().__init__(sys)
        self.text, self.num, self.t0 = text, '', None

    def on_key(self, k):
        if self.t0 is not None:
            return
        if k in keys.DIGITS and len(self.num) < 13:
            self.num += k
        elif k == keys.C:
            if self.num:
                self.num = self.num[:-1]
            else:
                self.sys.pop()
        elif k == keys.NAVI and self.num:
            self.t0 = self.sys.hal.ticks_ms()
            box = _box(self.sys)
            box['inviati'] = ([[self.num, self.text]] + box['inviati'])[:10]
            self.sys.hal.save('messaggi', box)

    def tick(self, now):
        if self.t0 is not None and now - self.t0 > 1800:
            self.sys.play(NOTIFY, 180)
            self.sys.pop()
            self.sys.pop()
            self.sys.push(TextView(self.sys, 'Messaggi', 'Messaggio inviato'))
        return True

    def draw(self, g):
        if self.t0 is None:
            header(g, 'Numero:')
            g.text(self.num[-13:], 2, 18)
            softkey(g, 'OK')
            return
        # busta che vola via
        x = 10 + (self.sys.hal.ticks_ms() - self.t0) * 60 // 1800
        g.rect(x, 14, 18, 12)
        for i in range(7):                       # la V della busta
            g.pixel(x + i + 1, 15 + i)
            g.pixel(x + 16 - i, 15 + i)
        g.text_center('Invio messaggio', 32)


def _lettura(sys, chi, testo):
    return lambda: sys.push(TextView(sys, chi, testo))


def menu(sys):
    def scrivi():
        sys.push(Scrivi(sys))

    def ricevuti():
        sys.push(Menu(sys, 'Ricevuti', [(c, _lettura(sys, c, m)) for c, m in RICEVUTI]))

    def inviati():
        inv = _box(sys)['inviati']
        if not inv:
            sys.push(TextView(sys, 'Inviati', 'Nessun messaggio'))
            return
        sys.push(Menu(sys, 'Inviati', [(n, _lettura(sys, n, m)) for n, m in inv]))

    def modelli():
        sys.push(Menu(sys, 'Modelli', [(m, lambda m=m: sys.push(Scrivi(sys, m))) for m in MODELLI]))

    def smiley():
        sys.push(Menu(sys, 'Smiley', [(s, lambda s=s: sys.push(Scrivi(sys, s))) for s in SMILEY]))

    def illustrati():
        from apps.auguri import Auguri
        sys.push(Auguri(sys))
    return Menu(sys, 'Messaggi', [
        ('Scrivi messaggi', scrivi), ('Ricevuti', ricevuti), ('Inviati', inviati), ('Modelli', modelli),
        ('Smiley', smiley), ('Msg illustrati', illustrati),
    ])
