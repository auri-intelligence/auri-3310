"""Il collaudo della tastiera con fili in ordine casuale (matrice elettrica finta).  py tools/test_collaudo.py"""
import builtins
import os
import random
import sys
import time
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'firmware'))
ora = [0]
time.ticks_ms = lambda: ora[0]
time.ticks_add = lambda a, b: a + b
time.ticks_diff = lambda a, b: a - b
time.sleep_us = lambda n: None
CHIUSI = set()           # contatti chiusi: coppie di GPIO
LIVELLO = {}


class Pin:
    OPEN_DRAIN, PULL_UP = 7, 3

    def __init__(self, n, mode=None, pull=None, value=1):
        self.n = n
        LIVELLO[n] = value

    def __call__(self, v=None):
        if v is not None:
            LIVELLO[self.n] = v
            return None
        return 0 if not LIVELLO[self.n] or any(self.n in c and not all(LIVELLO[p] for p in c) for c in CHIUSI) else 1


sys.modules['machine'] = types.SimpleNamespace(Pin=Pin)
import collaudo  # noqa: E402
from hal import board  # noqa: E402


def prova(seme, rotto=None):
    rnd = random.Random(seme)
    gpio = list(board.KEY_ROWS + board.KEY_COLS)
    rnd.shuffle(gpio)
    posti = [(r, c) for r in gpio[:4] for c in gpio[4:]]
    rnd.shuffle(posti)
    vero = dict(zip(collaudo.TASTI, posti))
    CHIUSI.clear()
    detto = []

    def stampa(*a, **k):
        t = ' '.join(str(x) for x in a)
        detto.append(t)
        if t.startswith('Tieni premuto'):
            k = t.split()[-1]
            CHIUSI.clear()
            if k != rotto:
                CHIUSI.add(vero[k])
        elif 'Lascia' in t:
            CHIUSI.clear()
    time.sleep_ms = lambda ms: ora.__setitem__(0, ora[0] + ms)
    vera, builtins.print = builtins.print, stampa
    try:
        out = collaudo.tasti()
    finally:
        builtins.print = vera
    return vero, out, detto


for seme in range(30):
    vero, (r, c, m), _ = prova(seme)
    letta = {m[i][j]: {r[i], c[j]} for i in range(4) for j in range(4)}
    assert letta == {k: set(v) for k, v in vero.items()}, seme
print('ok  30 cablaggi a caso: righe, colonne e tasti ritrovati tutti')
_, out, detto = prova(1, rotto='5')
assert out is None and any('non sentiti: 5' in x for x in detto), detto
print('ok  un filo staccato viene detto, senza una mappa sbagliata')
try:
    collaudo.deduci({'1': (1, 2), '2': (2, 3), '3': (1, 3)})
    raise AssertionError('triangolo accettato')
except ValueError:
    print('ok  contatti impossibili rifiutati')
