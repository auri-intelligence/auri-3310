"""Piu' MIDI dello stesso brano: sceglie il ritornello su cui le versioni concordano.
Uso (valutazione): python consenso.py titoli_lakh.json hooktheory.jsonl lakh.jsonl monster.jsonl"""
import json
import sys
from collections import defaultdict

from banco import somiglianza


def _sim(a, b):
    return max(somiglianza(a, b), somiglianza(b, a))


def scegli(cands, maxc=10):
    """cands: versioni MIDI dello stesso brano, ognuna con 'note', 'fiducia' e forse 'altre'.
    Ogni finestra candidata prende un voto da ogni altra versione che ha una finestra simile.
    -> (note scelte, versione da cui vengono, sostegno 0..1)."""
    cs = sorted(cands, key=lambda x: -float(x.get('fiducia') or 0))[:maxc]
    if len(cs) == 1:
        return cs[0]['note'], cs[0], 0.0
    opz = []  # (versione, note, peso a priori)
    for v, x in enumerate(cs):
        f = float(x.get('fiducia') or 0)
        opz.append((v, x['note'], f))
        for k, a in enumerate(x.get('altre') or []):
            opz.append((v, a, f * (0.35 if k == 0 else 0.2)))
    best, bv, bs = opz[0], -1, 0.0
    for v, n, p in opz:
        sost = 0.0
        for u, y in enumerate(cs):
            if u == v:
                continue
            m = max(_sim(n, z) for z in [y['note']] + list(y.get('altre') or []))
            sost += m if m >= 0.5 else 0
        val = p + 0.15 * sost
        if val > bv:
            best, bv, bs = (v, n, p), val, sost / (len(cs) - 1)
    return best[1], cs[best[0]], bs


def main(tl, ht, *midi):
    from archivio import base_artista, base_titolo
    titoli = json.load(open(tl, encoding='utf-8'))
    vero = {}
    for l in open(ht, encoding='utf-8'):
        x = json.loads(l)
        if x.get('sezione') == 'chorus':
            vero.setdefault((base_artista(x['artista']), base_titolo(x['titolo'])), x['note'])
    g = defaultdict(list)
    for f in midi:
        for l in open(f, encoding='utf-8'):
            x = json.loads(l)
            if x['fonte'] == 'lakh':
                t = titoli.get(x['id'][4:])
                if not t:
                    continue
                x['artista'], x['titolo'] = t[0], t[1]
            k = (base_artista(x.get('artista', '')), base_titolo(x.get('titolo', '')))
            if k in vero and x.get('note'):
                g[k].append(x)
    n = ok_f = ok_c = ok_o = 0
    for k, cs in g.items():
        if len(cs) < 2:
            continue
        n += 1
        v = vero[k]
        ok_f += somiglianza(v, max(cs, key=lambda x: float(x.get('fiducia') or 0))['note']) >= 0.6
        ok_c += somiglianza(v, scegli(cs)[0]) >= 0.6
        ok_o += max(somiglianza(v, n) for c in cs for n in [c['note']] + list(c.get('altre') or [])) >= 0.6
    print('brani con 2+ versioni MIDI:', n, '| fiducia max %.1f%% | consenso %.1f%% | tetto %.1f%%' % (
        100 * ok_f / n, 100 * ok_c / n, 100 * ok_o / n))


if __name__ == '__main__':
    main(*sys.argv[1:])
