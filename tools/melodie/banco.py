"""Banco di prova: quanto e' giusto il ritornello estratto in automatico dai MIDI?

La verita' sono i ritornelli trascritti a mano su Hooktheory. Per i brani che stanno sia in Hooktheory
sia in Lakh si estrae il ritornello dal MIDI e si controlla se contiene la melodia vera:
confronto sugli intervalli (indipendente dalla tonalita') con un allineamento locale.

Uso: python banco.py RAW_DIR HOOKTHEORY.jsonl [quanti]       -> crea/legge banco_coppie.json, stampa il voto
"""
import json
import os
import re
import sys
from multiprocessing import Pool



def norm(s):
    s = re.sub(r'\(.*?\)|\[.*?\]', '', s.lower())
    return re.sub(r'[^a-z0-9]+', ' ', s).strip()


def intervalli(note_3310):
    from nota3310 import NOMI
    ps = []
    for tok in note_3310.split():
        n = tok.split(':')[0]
        if n != '-':
            ps.append(NOMI.index(n[:-1]) + 12 * int(n[-1]))
    # le note ripetute contano una volta: il ritmo dei MIDI spezza le note lunghe
    out = [ps[i + 1] - ps[i] for i in range(len(ps) - 1) if ps[i + 1] != ps[i]]
    return out


try:
    import numpy as _np
    from numba import njit

    @njit(cache=True)
    def _sw(a, b):
        prev = _np.zeros(len(b) + 1, _np.int32)
        best = 0
        for i in range(1, len(a) + 1):
            cur = _np.zeros(len(b) + 1, _np.int32)
            for j in range(1, len(b) + 1):
                d = a[i - 1] - b[j - 1]
                m = 2 if d == 0 else (1 if d == 12 or d == -12 else -1)
                v = max(0, prev[j - 1] + m, prev[j] - 1, cur[j - 1] - 1)
                cur[j] = v
                if v > best:
                    best = v
            prev = cur
        return best
except ImportError:
    _sw = None

_INT = {}


def _int_cache(s):
    r = _INT.get(s)
    if r is None:
        if len(_INT) > 200000:
            _INT.clear()
        r = _INT[s] = intervalli(s)
    return r


def somiglianza(vero, trovato):
    """Allineamento locale (Smith-Waterman) degli intervalli, normalizzato sul pezzo vero (max 24)."""
    a, b = _int_cache(vero)[:24], _int_cache(trovato)
    if _sw is not None:
        if len(a) < 6 or not b:
            return 0.0
        return _sw(_np.array(a, _np.int32), _np.array(b, _np.int32)) / (2 * len(a))
    if len(a) < 6 or not b:
        return 0.0
    prev = [0] * (len(b) + 1)
    best = 0
    for i in range(1, len(a) + 1):
        cur = [0] * (len(b) + 1)
        for j in range(1, len(b) + 1):
            m = 2 if a[i - 1] == b[j - 1] else (1 if abs(a[i - 1] - b[j - 1]) == 12 else -1)
            cur[j] = max(0, prev[j - 1] + m, prev[j] - 1, cur[j - 1] - 1)
            best = max(best, cur[j])
        prev = cur
    return best / (2 * len(a))


def coppie(raw, ht_path):
    from da_lakh import titolo
    out = os.path.join(os.path.dirname(ht_path), 'banco_coppie.json')
    if os.path.exists(out):
        return json.load(open(out))
    ht = {}
    for l in open(ht_path, encoding='utf-8'):
        x = json.loads(l)
        if x['sezione'] == 'chorus':
            ht.setdefault(norm(x['titolo']), []).append(x)
    paths = json.load(open(os.path.join(raw, 'md5_to_paths.json')))
    res = []
    for md5, ps in paths.items():
        a, t = titolo(ps)
        k = norm(t)
        if k in ht and a:
            for x in ht[k]:
                from rapidfuzz import fuzz        # serve solo al banco di prova, non a chi importa somiglianza
                if fuzz.token_set_ratio(norm(a), norm(x['artista'])) >= 80:
                    p = os.path.join(raw, 'lmd', 'lmd_full', md5[0], md5 + '.mid')
                    res.append({'md5': md5, 'path': p, 'artista': x['artista'], 'titolo': x['titolo'], 'vero': x['note']})
                    break
    json.dump(res, open(out, 'w'))
    return res


def prova(c):
    import melodia_midi as mm
    try:
        r = mm.da_midi(c['path'])
    except Exception:
        r = None
    return somiglianza(c['vero'], r['note']) if r else 0.0


def main(raw, ht_path, quanti=600):
    cs = coppie(raw, ht_path)
    cs = cs[:int(quanti)]
    with Pool() as pool:
        voti = pool.map(prova, cs)
    ok = sum(v >= 0.6 for v in voti)
    print('coppie', len(cs), '| ritornello giusto (>=60%%): %d = %.1f%%' % (ok, 100 * ok / max(1, len(cs))),
          '| media %.2f' % (sum(voti) / max(1, len(voti))))
    return voti, cs


if __name__ == '__main__':
    main(*sys.argv[1:])
