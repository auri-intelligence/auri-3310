"""Auguri: i messaggi con disegno di Natale, come quelli che giravano nel 2001 (disegni e frasi nostri, originali).

Il disegno appare riga per riga, la neve cade, la frase si scrive da sola. Su/giu' = altro disegno,
# = altra frase, Navi = invia (busta che parte, tono "SMS" in Morse), C = esci.
"""
from auri import keys
from auri.ui import App, softkey
from auri.gfx import W
from auri.sound import NOTIFY

FRASI = (
    ('Buon Natale!', 'Ti voglio bene :-)'),
    ('Auguri! Pandoro', 'o panettone?'),
    ('Buone feste', 'dal tuo vecchio 3310'),
    ('Tanti auguri', 'come nel 2001!'),
    ('Buon Natale e', 'felice anno nuovo!'),
)
REVEAL_MS = 900
TYPE_MS = 45


def disco(g, cx, cy, r, c=1):
    for y in range(-r, r + 1):
        for x in range(-r, r + 1):
            if x * x + y * y <= r * r + r // 2:
                g.pixel(cx + x, cy + y, c)


def albero(g, ox, oy):
    g.pixel(ox + 36, oy, 1)
    g.hline(ox + 34, oy + 1, 5)
    g.pixel(ox + 36, oy + 2, 1)
    for k, (y0, h) in enumerate(((3, 6), (7, 7), (12, 8))):
        for j in range(h):
            w = 3 + 2 * j + k * 4
            g.hline(ox + 36 - w // 2, oy + y0 + j, w)
    for x, y in ((33, 7), (39, 10), (31, 14), (41, 16), (35, 17), (28, 19), (44, 18)):
        g.pixel(ox + x, oy + y, 0)
    g.fill_rect(ox + 34, oy + 20, 5, 4)
    g.rect(ox + 20, oy + 21, 7, 4)
    g.vline(ox + 23, oy + 21, 4)
    g.rect(ox + 46, oy + 20, 8, 5)
    g.hline(ox + 46, oy + 22, 8)


def pupazzo(g, ox, oy):
    disco(g, ox + 36, oy + 18, 6)
    disco(g, ox + 36, oy + 8, 4)
    disco(g, ox + 36, oy + 18, 5, 0)
    disco(g, ox + 36, oy + 8, 3, 0)
    g.pixel(ox + 35, oy + 7)
    g.pixel(ox + 37, oy + 7)
    g.hline(ox + 37, oy + 9, 3)
    g.fill_rect(ox + 33, oy + 1, 7, 3)
    g.hline(ox + 31, oy + 4, 11)
    g.hline(ox + 32, oy + 12, 9)
    g.vline(ox + 39, oy + 12, 4)
    for y in (16, 19, 22):
        g.pixel(ox + 36, oy + y)
    for i in range(5):
        g.pixel(ox + 26 + i, oy + 15 - i)
        g.pixel(ox + 46 - i, oy + 15 - i)


def cometa(g, ox, oy):
    for i in range(18):
        g.pixel(ox + 10 + i, oy + 2 + i // 3)
        if i % 3 == 0:
            g.pixel(ox + 10 + i, oy + 4 + i // 3)
    g.hline(ox + 28, oy + 8, 5)
    g.vline(ox + 30, oy + 6, 5)
    for x in range(40, 64):
        g.pixel(ox + x, oy + 23 - abs(x - 52) // 4)
    g.rect(ox + 44, oy + 14, 14, 10)
    for j in range(6):
        g.hline(ox + 51 - j - 1, oy + 8 + j, 2 * j + 2)
    g.fill_rect(ox + 49, oy + 18, 3, 6)
    g.rect(ox + 54, oy + 16, 3, 3)
    g.hline(ox, oy + 24, 72)


DISEGNI = (albero, pupazzo, cometa)


class Auguri(App):
    title = 'Auguri'

    def __init__(self, sys, disegno=0, frase=0):
        super().__init__(sys)
        self.d = disegno
        self.f = frase
        self.stato = 'scrivi'
        self.restart()

    def restart(self):
        self.t0 = self.sys.hal.ticks_ms()
        self.stato = 'scrivi'
        self.sys.dirty = True

    def on_key(self, k):
        if k in (keys.UP, keys.DOWN):
            self.d = (self.d + (1 if k == keys.DOWN else -1)) % len(DISEGNI)
            self.restart()
        elif k == keys.HASH:
            self.f = (self.f + 1) % len(FRASI)
            self.restart()
        elif k == keys.NAVI and self.stato == 'scrivi':
            self.stato = 'invio'
            self.t1 = self.sys.hal.ticks_ms()
        elif k == keys.NAVI and self.stato == 'inviato':
            self.restart()
        else:
            super().on_key(k)
        self.sys.dirty = True

    def tick(self, now):
        if self.stato == 'invio' and now - self.t1 > 1400:
            self.stato = 'inviato'
            self.sys.play(NOTIFY, 180)
            self.sys.vibrate(200)
        return True

    def draw(self, g):
        now = self.sys.hal.ticks_ms()
        if self.stato == 'scrivi':
            self.messaggio(g, now - self.t0)
            softkey(g, 'Invia')
        elif self.stato == 'invio':
            self.busta(g, now - self.t1)
        else:
            g.text_center('Messaggio', 12)
            g.text_center('inviato!', 22)
            for i in range(3):
                g.pixel(20 + i * 22, 6 + ((now // 150 + i) % 3))
            softkey(g, 'OK')

    def messaggio(self, g, ms):
        ox, oy = 6, 1
        DISEGNI[self.d](g, ox, oy)
        # rivela il disegno dall'alto verso il basso, come quando arrivava il messaggio
        righe = min(26, ms * 26 // REVEAL_MS)
        if righe < 26:
            g.fill_rect(0, oy + righe, W, 26 - righe, 0)
            g.hline(ox, oy + righe, 72)
        # neve: pochi fiocchi che cadono sul disegno
        for i in range(7):
            x = (i * 37 + 5) % 80 + 2
            y = (ms // (90 + i * 13) + i * 5) % 26
            g.pixel(x, oy + y, 1 - g.get(x, oy + y))
        a, b = FRASI[self.f]
        n = max(0, (ms - REVEAL_MS) // TYPE_MS)
        g.text_small(a[:n], (W - len(a) * 4) // 2, 28)
        if n > len(a):
            b2 = b[:n - len(a)]
            g.text_small(b2, (W - len(b) * 4) // 2, 34)

    def busta(self, g, ms):
        k = min(1.0, ms / 1100)
        x = int(30 + 60 * k * k)
        y = int(16 - 14 * k)
        g.rect(x, y, 22, 14)
        for i in range(8):
            g.pixel(x + i + 1, y + 1 + i * 2 // 3)
            g.pixel(x + 20 - i, y + 1 + i * 2 // 3)
        for i in range(int(k * 5)):
            g.hline(x - 6 - i * 5, y + 7, 3)
        g.text_center('Invio...', 36)
