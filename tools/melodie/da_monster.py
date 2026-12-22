"""Monster MIDI Dataset (projectlosangeles, CC BY-NC-SA): 2,3 milioni di MIDI, 323k con artista e titolo.

Legge i MIDI direttamente dallo zip (niente estrazione: 14 GB compressi). Solo quelli con titolo.
Uso: PROCESSI=4 python da_monster.py MONSTER.zip TITOLI.json MODELLI.pkl OUT.jsonl [quanti]
"""
import json
import os
import pickle
import sys
import zipfile
from multiprocessing import Pool

from melodia_midi import da_midi_modello

Z = M = None


def init(zpath, mpath):
    global Z, M
    Z = zipfile.ZipFile(zpath)
    M = pickle.load(open(mpath, 'rb'))      # file nostro (addestra.py), non scaricato


def lavora(arg):
    md5, a, t, g = arg
    try:
        b = Z.read('MIDIs/%s/%s.mid' % (md5[0], md5))
        r = da_midi_modello(b, M, t)
    except Exception:
        return None
    if r:
        r.update(id='mon:' + md5, artista=a, titolo=t, genere=g, sezione='ritornello?', fonte='monster')
    return r


def main(zpath, titoli, modelli, out, quanti=None):
    tit = json.load(open(titoli, encoding='utf-8'))
    fatti = set()
    if os.path.exists(out):
        for l in open(out, encoding='utf-8'):
            fatti.add(json.loads(l)['id'][4:])
    lavori = sorted((k, *v) for k, v in tit.items() if v[1] and k not in fatti)
    if quanti:
        lavori = lavori[:int(quanti)]
    n = 0
    with Pool(int(os.environ.get('PROCESSI', '4')), init, (zpath, modelli)) as pool, open(out, 'a', encoding='utf-8') as fo:
        for i, r in enumerate(pool.imap_unordered(lavora, lavori, chunksize=32)):
            if r:
                fo.write(json.dumps(r, ensure_ascii=False) + '\n')
                n += 1
            if i % 5000 == 0:
                fo.flush()
                print(i, n, flush=True)
    print('fatto', n, 'su', len(lavori))


if __name__ == '__main__':
    main(*sys.argv[1:])
