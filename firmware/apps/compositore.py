"""Compositore: si scrive una suoneria nota per nota, come sul 3310.

Tasti: 1-7 = do re mi fa sol la si, 0 = pausa, 8 = piu' corta, 9 = piu' lunga, * = ottava, # = diesis,
C = cancella l'ultima nota, Navi = opzioni (Suona, Chiedi brano, Brani di Natale, Usa come suoneria, Pubblica, Dal mondo, Cancella tutto).
Pubblica e Dal mondo (apps/suonerie.py) usano lo stesso servizio della classifica mondiale.
A schermo le note si leggono come allora: durata + nota + ottava, es. "8e2" = croma, mi, ottava 2.
I brani di Natale si scrivono da soli una nota alla volta (poi suonano): sono tutti di pubblico dominio.
"""
from auri import keys
from auri.ui import App, Menu, header, softkey
from auri.sound import XMAS, parse

NOTE = 'cdefgab'
DURS = (1, 2, 4, 8, 16, 32)
TYPE_MS = 140          # una nota ogni 140 ms quando un brano si scrive da solo


def tokens(song):
    """'e6:8 d#6:4.' -> [(8, 'e', 6, False), ...] (la pausa ha nota '-')."""
    out = []
    for tok in song.split():
        n, d = tok.split(':')
        dot = d.endswith('.')
        d = int(d.rstrip('.'))
        if n == '-':
            out.append((d, '-', 0, dot))
        else:
            out.append((d, n[:-1], int(n[-1]), dot))
    return out


def song(toks):
    return ' '.join(('-' if n == '-' else '%s%d' % (n, o)) + ':%d%s' % (d, '.' if dot else '')
                    for d, n, o, dot in toks)


def label(tk):
    # come sul 3310: 8e2 (ottava 1-3 = 5-7), "-" per la pausa, il punto dopo la durata
    d, n, o, dot = tk
    if n == '-':
        return '%d%s-' % (d, '.' if dot else '')
    return '%d%s%s%d' % (d, '.' if dot else '', n, max(1, o - 4))


class Compositore(App):
    title = 'Compositore'

    def __init__(self, sys, preset=None):
        super().__init__(sys)
        self.toks = []
        self.queue = []          # note ancora da scrivere da sole
        self.bpm = 140
        self.next = 0
        if preset is not None:
            self.load(preset)

    # --- brani che si scrivono da soli ---
    def load(self, i):
        name, s, bpm = XMAS[i]
        self.toks = []
        self.queue = tokens(s)
        self.bpm = bpm
        self.next = 0
        self.sys.dirty = True

    def open_song(self, s, bpm):
        """Una suoneria di qualcun altro si apre qui e si scrive da sola, come i brani di Natale."""
        self.toks = []
        self.queue = tokens(s)
        self.bpm = bpm
        self.next = 0
        self.sys.dirty = True

    def tick(self, now):
        blink = (now // 400) % 2
        changed = blink != getattr(self, '_blink', None)
        self._blink = blink
        if not self.queue:
            return changed
        if now >= self.next:
            tk = self.queue.pop(0)
            self.toks.append(tk)
            if tk[1] != '-':
                f, _ms = parse(song([tk]), self.bpm)[0]
                self.sys.hal.beep(f, 60, self.sys.settings['volume'])
            self.next = now + TYPE_MS
            if not self.queue:
                self.play()
            return True
        return changed

    def play(self):
        if self.toks:
            self.sys.play(song(self.toks), self.bpm)

    # --- tastiera ---
    def on_key(self, k):
        last = self.toks[-1] if self.toks else None
        if self.queue:
            # un tasto qualsiasi finisce subito di scrivere il brano
            self.toks += self.queue
            self.queue = []
            self.play()
        elif k in '1234567':
            self.toks.append((last[0] if last else 8, NOTE[int(k) - 1], last[2] if last and last[2] else 6, False))
            f, _ms = parse(song(self.toks[-1:]), self.bpm)[0]
            self.sys.hal.beep(f, 120, self.sys.settings['volume'])
        elif k == '0':
            self.toks.append((last[0] if last else 8, '-', 0, False))
        elif k in '89' and last:
            i = DURS.index(last[0])
            i = min(len(DURS) - 1, i + 1) if k == '8' else max(0, i - 1)
            self.toks[-1] = (DURS[i],) + last[1:]
        elif k == keys.STAR and last and last[1] != '-':
            self.toks[-1] = (last[0], last[1], 5 + (last[2] - 4) % 3, last[3])
        elif k == keys.HASH and last and last[1] not in ('-', 'e', 'b'):
            n = last[1][0] if '#' in last[1] else last[1] + '#'
            self.toks[-1] = (last[0], n, last[2], last[3])
        elif k == keys.C and self.toks:
            self.toks.pop()
        elif k == keys.NAVI:
            self.sys.push(self.options())
        else:
            super().on_key(k)
        self.sys.dirty = True

    def options(self):
        def run(f):
            def go():
                self.sys.pop()
                f()
            return go

        def xmas():
            def pick(i):
                def go():
                    self.sys.pop()
                    self.sys.pop()
                    self.load(i)
                return go
            self.sys.push(Menu(self.sys, 'Natale', [(x[0], pick(i)) for i, x in enumerate(XMAS)]))

        def use():
            self.sys.settings.set(my_tune=song(self.toks), my_bpm=self.bpm)
            self.sys.toast('Suoneria salvata')

        def clear():
            self.toks = []

        def publish():
            from apps.suonerie import publish
            publish(self.sys, song(self.toks), self.bpm)

        def chiedi_brano():
            from apps.chiedi_brano import chiedi
            self.sys.pop()
            chiedi(self.sys, lambda note, bpm, titolo: self.open_song(note, bpm))

        def everyone():
            from apps.suonerie import Tutte
            self.sys.push(Tutte(self.sys, self.open_song))

        # l'archivio dei ritornelli sta sulla microSD o sul PC: nel simulatore web la voce non c'e'
        brano = [('Chiedi brano', chiedi_brano)] if hasattr(self.sys.hal, 'ritornelli_dir') else []
        return Menu(self.sys, 'Opzioni', [
            ('Suona', run(self.play))] + brano + [
            ('Brani Natale', xmas),
            ('Usa suoneria', run(use)),
            ('Pubblica', run(publish)),
            ('Dal mondo', run(everyone)),
            ('Cancella', run(clear)),
        ])

    # --- schermo ---
    def draw(self, g):
        header(g, self.title)
        # tre righe di note; si vede sempre la fine (dove si sta scrivendo)
        labs = [label(tk) for tk in self.toks]
        rows, row = [], ''
        for s in labs:
            if len(row) + len(s) + (1 if row else 0) > 13:
                rows.append(row)
                row = s
            else:
                row = (row + ' ' + s) if row else s
        rows.append(row)
        rows = rows[-3:]
        for i, r in enumerate(rows):
            g.text(r, 2, 11 + i * 9)
        # cursore che lampeggia dopo l'ultima nota
        if (self.sys.hal.ticks_ms() // 400) % 2 == 0:
            x = 2 + len(rows[-1]) * 6 + (1 if rows[-1] else 0)
            y = 11 + (len(rows) - 1) * 9
            g.fill_rect(min(x, 82), y, 2, 7)
        softkey(g, 'Opzioni')
