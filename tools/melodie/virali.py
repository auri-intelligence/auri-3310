"""Brani virali TikTok/Instagram: lista -> cerca nelle nostre fonti -> virali.json (+ chi manca).
Uso: TITOLI_LAKH=.. python virali.py lista1.json lista2.json ... -- fonte1.jsonl fonte2.jsonl ..."""
import json, os, re, sys
from collections import defaultdict
from archivio import base_artista, base_titolo, punteggio, titolo_pulito, artista_pulito, bella
from consenso import scegli

def main(args):
    i = args.index('--')
    liste, fonti = args[:i], args[i + 1:]
    voluti = []
    for f in liste:
        for a, t in json.load(open(f, encoding='utf-8')):
            a = re.split(r',\s*', a.replace('\xa0', ' '))[0]
            k = (base_artista(a), base_titolo(t))
            if k not in [v[0] for v in voluti]:
                voluti.append((k, a, titolo_pulito(t)))
    tl = json.load(open(os.environ['TITOLI_LAKH'], encoding='utf-8'))
    chiavi = {v[0] for v in voluti}
    g = defaultdict(list)
    for f in fonti:
        for l in open(f, encoding='utf-8'):
            x = json.loads(l)
            if x['fonte'] == 'hooktheory' and x.get('sezione') != 'chorus':
                continue
            if x['fonte'] == 'lakh':
                t = tl.get(x['id'][4:])
                if not t:
                    continue
                x['artista'], x['titolo'] = t[0], t[1]
            k = (base_artista(x.get('artista', '')), base_titolo(x.get('titolo', '')))
            if k in chiavi and x.get('note'):
                g[k].append(x)
    out, manca = [], []
    for k, a, t in voluti:
        xs = g.get(k)
        if not xs:
            manca.append((a, t))
            out.append({'a': a, 't': t, 'n': '', 'b': 120, 'f': 'manca', 'c': 0, 'v': 0, 'i': 'v:' + a + '-' + t})
            continue
        mano = [x for x in xs if punteggio(x)[0] == 2]
        if mano:
            x, n, c = mano[0], mano[0]['note'], 1.0
        else:
            n, x, s = scegli(xs)
            c = float(x.get('fiducia') or 0)
        out.append({'a': a, 't': t, 'n': n, 'b': x['bpm'], 'f': x['fonte'], 'c': round(c, 2), 'v': len(xs), 'i': x.get('id')})
    json.dump(out, open('D:/auri-melodie/virali/virali.json', 'w', encoding='utf-8'), ensure_ascii=False)
    json.dump(manca, open('D:/auri-melodie/virali/mancanti.json', 'w', encoding='utf-8'), ensure_ascii=False)
    print('virali', len(voluti), '| trovati', len(voluti) - len(manca), '| mancano', len(manca))
    for o in out:
        if o['f'] != 'manca':
            print('  ok', o['f'], o['c'], o['a'], '-', o['t'])

if __name__ == '__main__':
    main(sys.argv[1:])
