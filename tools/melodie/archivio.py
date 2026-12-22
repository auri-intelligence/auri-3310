"""Unisce tutte le fonti, toglie i doppioni e scrive l'archivio dei ritornelli per la microSD.

Per ogni brano (artista + titolo normalizzati) resta UNA melodia, la migliore:
  trascritta a mano (Hooktheory ritornello, BiMMuDa) > dal MIDI con fiducia piu' alta.
Le versioni "Live", "Remix", "(feat. ...)" finiscono sotto lo stesso brano.

Formato (pensato per l'ESP32: poca RAM, microSD lenta, si legge solo quello che serve):
  ritornelli/
    info.txt                       quanti brani, data, fonti
    dati/NNN.tsv                   1000 brani per file: artista \t titolo \t bpm \t note \t fonte \t fiducia
    idx/PP.tsv                     parola \t id,id,id...   (PP = prime due lettere della parola)
L'id e' il numero del brano: file dati/(id // 1000), riga id % 1000.

Uso: python archivio.py OUT_DIR file1.jsonl file2.jsonl ...
"""
import json
from collections import Counter
from consenso import scegli
import os
import re
import sys
import time
import unicodedata
from collections import defaultdict

MANO = {'hooktheory': 3, 'bimmuda': 3}
VUOTE = set('the a an of and il lo la i gli le un una di da in con per e o feat ft featuring vs'.split())


def norm(s):
    s = unicodedata.normalize('NFD', s.lower())
    s = ''.join(c for c in s if not unicodedata.combining(c))
    return re.sub(r'\s+', ' ', re.sub(r'[^a-z0-9]+', ' ', s)).strip()


VERSIONI = re.compile(r'\b(live|karaoke|remix|remixed|version|versione|instrumental|strumentale|edit|mix|cover|'
                      r'remaster|remastered|demo|acoustic|acustica|unplugged|radio|extended|reprise|medley|'
                      r'anthology|tribute|tributo|base|midi|kar|gm|xg|gs|by|from|in the style of)\b|\b(19|20)\d\d\b', re.I)


def titolo_pulito(t):
    """Toglie dal titolo da mostrare le parentesi e le code che indicano una versione: 'Song (Live 2005)' -> 'Song'."""
    t = re.sub(r'\s*[\(\[][^\)\]]*[\)\]]', lambda m: '' if VERSIONI.search(m.group(0)) else m.group(0), t)
    parti = re.split(r'\s+-\s+', t)
    while len(parti) > 1 and VERSIONI.search(parti[-1]):
        parti.pop()
    t = ' - '.join(parti)
    t = re.sub(r'\s+(karaoke|live|instrumental|remix|kar|midi)\s*$', '', t, flags=re.I)
    t = re.sub(r'\s+(ft\.?|feat\.?|featuring)\s+.*$', '', t, flags=re.I)        # il feat. sta nell'artista
    return t.strip() or t


def artista_pulito(a):
    """'Giusy Ferreri X Factor' -> 'Giusy Ferreri'; 'Vasco Rossi (Live)' -> 'Vasco Rossi'."""
    a = re.sub(r'\s*[\(\[][^\)\]]*[\)\]]', '', a)
    a = re.sub(r'\s+(x ?factor|amici( di maria)?|sanremo( \d{4})?|festival.*|karaoke|live|tribute|cover band|midi)\s*$', '', a,
               flags=re.I)
    return a.strip() or a


def versione_strana(t):
    return bool(VERSIONI.search(t))


def base_titolo(t):
    """'Despacito (Remix)' / 'Song - Live 1999' / 'Song feat. X' -> 'despacito' / 'song'."""
    t = re.sub(r'\(.*?\)|\[.*?\]', ' ', titolo_pulito(t))
    t = re.split(r'\s+-\s+|\s+feat\.?\s|\s+ft\.?\s', t, flags=re.I)[0]
    return norm(t)


def base_artista(a):
    a = re.split(r'\s+(feat\.?|ft\.?|featuring|with|&|and|e|x|,)\s+', a, flags=re.I)[0]
    a = norm(a)
    return a[4:] if a.startswith('the ') else a


def punteggio(x):
    if x['fonte'] in MANO and x.get('sezione', 'chorus') == 'chorus':
        return (2, 1.0)
    return (1, float(x.get('fiducia') or 0))


def bella(s):
    """Titoli tutti maiuscoli o minuscoli -> Iniziali Maiuscole."""
    return s.title() if (s.isupper() or s.islower()) and len(s) > 3 else s


def main(out, *files):
    gruppi = {}
    letti = 0
    tl = os.environ.get('TITOLI_LAKH')
    titoli_lakh = json.load(open(tl, encoding='utf-8')) if tl else None
    for f in files:
        for l in open(f, encoding='utf-8'):
            x = json.loads(l)
            if not x.get('note') or not x.get('titolo'):
                continue
            if x['fonte'] == 'hooktheory' and x.get('sezione') != 'chorus':
                continue
            if x['fonte'] == 'lakh' and titoli_lakh is not None:
                t = titoli_lakh.get(x['id'][4:])
                if not t:
                    continue
                x['artista'], x['titolo'] = t[0], t[1]
            letti += 1
            k = (base_artista(x.get('artista', '')), base_titolo(x['titolo']))
            if not k[1]:
                continue
            gruppi.setdefault(k, []).append(x)
    MIN = float(os.environ.get('FIDUCIA_MIN', '0.3'))
    scelti, scartati = [], 0
    for k, xs in gruppi.items():
        mano = [x for x in xs if punteggio(x)[0] == 2]
        if mano:
            scelti.append(dict(mano[0], versioni=len(xs)))
            continue
        note, x, sost = scegli(xs)
        fid = max(float(x.get('fiducia') or 0), min(1.0, sost))
        if fid < MIN:
            scartati += 1
            continue
        x = dict(x, note=note, fiducia=fid, versioni=len(xs))
        # titolo da mostrare: il piu' frequente tra le versioni, preferendo quelli senza 'live', 'karaoke'...
        tt = Counter(titolo_pulito(y['titolo']) for y in xs if not versione_strana(y['titolo'])) or \
            Counter(titolo_pulito(y['titolo']) for y in xs)
        x['titolo'] = tt.most_common(1)[0][0]
        scelti.append(x)
    print('scartati per fiducia bassa', scartati)
    # i piu' famosi = quelli con piu' versioni MIDI in giro (fuori dall'archivio per il telefono)
    # fama: punti Billboard Hot 100 (101 - posizione, sommati su tutte le settimane) + quante versioni MIDI esistono
    import csv
    import math
    punti = defaultdict(float)
    bb = os.environ.get('BILLBOARD')
    if bb:
        for r in csv.DictReader(open(bb, encoding='utf-8')):
            punti[(base_artista(r['performer']), base_titolo(r['title']))] += 101 - int(r['current_week'])
    it = os.environ.get('ITALIA')
    if it:  # numeri uno in Italia (Wikipedia): una settimana in vetta vale come 4 settimane da n.1 in USA
        for a, t, n in json.load(open(it, encoding='utf-8')):
            punti[(base_artista(a), base_titolo(t))] += 400 * n

    def fama(x):
        k = (base_artista(x.get('artista', '')), base_titolo(x['titolo']))
        p = punti.get(k, 0)
        x['bb'] = int(p)
        return math.log1p(p) + 1.5 * math.log1p(x['versioni'])
    famosi = sorted(scelti, key=lambda x: -fama(x))[:int(os.environ.get('FAMOSI', '1000'))]
    with open(os.path.join(os.path.dirname(os.path.abspath(out)), 'famosi.json'), 'w', encoding='utf-8') as fo:
        json.dump([{'i': x.get('id'), 'a': bella(artista_pulito(x.get('artista', ''))), 't': bella(titolo_pulito(x['titolo'])), 'n': x['note'],
                    'b': x['bpm'], 'f': x['fonte'], 'v': x['versioni'], 'p': x.get('bb', 0),
                    'c': round(float(x.get('fiducia') or 1), 2) if x['fonte'] not in MANO else 1.0}
                   for x in famosi], fo, ensure_ascii=False)
    brani = sorted(scelti, key=lambda x: (norm(x.get('artista', '')), norm(x['titolo'])))
    os.makedirs(os.path.join(out, 'dati'), exist_ok=True)
    os.makedirs(os.path.join(out, 'idx'), exist_ok=True)
    indice = defaultdict(set)
    for i in range(0, len(brani), 1000):
        with open(os.path.join(out, 'dati', '%03d.tsv' % (i // 1000)), 'w', encoding='utf-8', newline='\n') as fo:
            for j, x in enumerate(brani[i:i + 1000]):
                a, t = bella(artista_pulito(x.get('artista', '')).strip()), bella(titolo_pulito(x['titolo']).strip())
                fo.write('%s\t%s\t%d\t%s\t%s\t%.2f\n' % (a.replace('\t', ' '), t.replace('\t', ' '), x['bpm'], x['note'],
                                                       x['fonte'], 1.0 if punteggio(x)[0] == 2 else punteggio(x)[1]))
                for w in set(norm(a + ' ' + t).split()):
                    if len(w) >= 2 and w not in VUOTE:
                        indice[w].add(i + j)
    per_pref = defaultdict(list)
    for w, ids in indice.items():
        per_pref[w[:2]].append((w, ids))
    for p, ws in per_pref.items():
        with open(os.path.join(out, 'idx', p + '.tsv'), 'w', encoding='utf-8', newline='\n') as fo:
            for w, ids in sorted(ws):
                fo.write(w + '\t' + ','.join(map(str, sorted(ids))) + '\n')
    fonti = defaultdict(int)
    for x in brani:
        fonti[x['fonte']] += 1
    with open(os.path.join(out, 'info.txt'), 'w', encoding='utf-8', newline='\n') as fo:
        fo.write('brani %d\ncreato %s\n' % (len(brani), time.strftime('%Y-%m-%d')))
        for k, v in sorted(fonti.items()):
            fo.write('fonte %s %d\n' % (k, v))
    print('letti', letti, '-> brani unici', len(brani), dict(fonti), '| parole', len(indice))


if __name__ == '__main__':
    main(*sys.argv[1:])
