"""Titoli puliti per i MIDI di Lakh.

1. abbinamento Lakh -> Million Song Dataset (match_scores.json + unique_tracks.txt): artista e titolo veri;
2. altrimenti dal nome del file, ripulito, riconoscendo gli artisti noti del MSD anche se scritti male
   ("rossivasco" -> Vasco Rossi, "divers midi/Dire Straits Brothers in arms[1]" -> Dire Straits, Brothers In Arms).

Uso: python titoli.py RAW_DIR OUT.json      (md5 -> [artista, titolo, qualita'])
"""
import json
import os
import re
import sys
from collections import Counter

from da_lakh import GENERICHE, pulisci


def chiave(s):
    return re.sub(r'[^a-z0-9]', '', s.lower())


def lettere(s):
    return ''.join(sorted(chiave(s)))


def main(raw, out):
    tracce = {}
    artisti = Counter()
    for l in open(os.path.join(raw, 'unique_tracks.txt'), encoding='utf-8', errors='replace'):
        p = l.rstrip('\n').split('<SEP>')
        if len(p) == 4:
            tracce[p[0]] = (p[2], p[3])
            artisti[p[2]] += 1
    # 1. abbinamenti sicuri
    best = {}
    for tid, m in json.load(open(os.path.join(raw, 'match_scores.json'))).items():
        for md5, sc in m.items():
            if tid in tracce and sc > best.get(md5, (0,))[0]:
                best[md5] = (sc, tracce[tid])
    res = {md5: [a, t, 'msd'] for md5, (sc, (a, t)) in best.items()}
    # dizionario artisti (quelli con almeno 3 brani nel MSD): per nome e per lettere
    per_chiave, per_lettere = {}, {}
    for a, n in artisti.items():
        if n >= 3 and len(chiave(a)) >= 4:
            per_chiave.setdefault(chiave(a), a)
            per_lettere.setdefault(lettere(a), a)
    # 2. dai nomi dei file
    paths = json.load(open(os.path.join(raw, 'md5_to_paths.json')))
    for md5, ps in paths.items():
        if md5 in res:
            continue
        migliore = None
        for p in ps:
            parti = p.split('/')
            if '~' in parti[-1]:
                continue
            nome = re.sub(r'\[\d+\]|\(\d+\)', '', pulisci(parti[-1])).strip()
            nome = re.sub(r'(\s+[A-Za-z]{1,6})?(\s+[A-Za-z]+)?\s+\d{10,}$', '', nome).strip()
            cart = parti[-2] if len(parti) > 1 else ''
            a = None
            if cart and not GENERICHE.match(cart) and not re.search(r'midi|divers|sure\.|\.com|songs|theme', cart, re.I):
                c = pulisci(cart)
                a = per_chiave.get(chiave(c)) or per_lettere.get(lettere(c))
            if not a:
                # artista noto all'inizio del nome file: "Dire Straits Brothers in arms"
                w = nome.split()
                for k in range(min(4, len(w) - 1), 0, -1):
                    cand = per_chiave.get(chiave(' '.join(w[:k])))
                    if cand:
                        a, nome = cand, ' '.join(w[k:])
                        break
            if not a or len(nome) < 2 or re.fullmatch(r'[A-Z0-9_]{3,10}|\w*\d{2,}\w*', nome):
                continue
            q = (len(nome.split()) >= 2, len(nome))
            if migliore is None or q > migliore[0]:
                migliore = (q, [a, nome.title() if nome.islower() or nome.isupper() else nome, 'nome'])
        if migliore:
            res[md5] = migliore[1]
    json.dump(res, open(out, 'w', encoding='utf-8'), ensure_ascii=False)
    print(len(res), 'titoli |', sum(v[2] == 'msd' for v in res.values()), 'dal MSD')


if __name__ == '__main__':
    main(*sys.argv[1:])
