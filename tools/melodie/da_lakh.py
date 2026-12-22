"""Lakh MIDI: 178k file, nomi originali in md5_to_paths.json ("Artista/Titolo.mid").

Uso: python da_lakh.py RAW_DIR OUT.jsonl [quanti]
"""
import json
import os
import re
import sys
from multiprocessing import Pool

import pickle

from melodia_midi import da_midi_modello

MODELLI = None

GENERICHE = re.compile(r'^([a-z0-9]|\d+s|various( artists)?|misc.*|midi.*|unknown|songs?|music|new|top.*|pop|rock|tv|movies?|classical|country|jazz|xmas|christmas|.*~\d+)$', re.I)


def pulisci(s):
    s = re.sub(r'\.(mid|midi|kar|rmi)$', '', s, flags=re.I)
    s = re.sub(r'[-_ ]?\(?\d{1,2}\)?$', '', s)          # "Cherish-2" -> "Cherish"
    s = s.replace('_', ' ').replace('-', ' ')
    return re.sub(r'\s+', ' ', s).strip()


def titolo(paths):
    """Il percorso migliore: cartella che sembra un artista + nome file che sembra un titolo."""
    best = None
    for p in paths:
        parti = p.split('/')
        nome = pulisci(parti[-1])
        artista = parti[-2] if len(parti) > 1 else ''
        if '~' in parti[-1] or len(nome) < 2:
            continue
        cand = ('' if GENERICHE.match(artista) else pulisci(artista), nome)
        # "Sagitaire - Shout (Airscape Mix).mid" nel nome file
        m = re.match(r'^(.+?)\s+-\s+(.+)$', re.sub(r'\.(mid|midi|kar)$', '', parti[-1], flags=re.I))
        if m and not cand[0]:
            cand = (pulisci(m.group(1)), pulisci(m.group(2)))
        punti = (bool(cand[0]), ' ' in nome, len(nome))
        if best is None or punti > best[0]:
            best = (punti, cand)
    return best[1] if best else ('', '')


def lavora(arg):
    global MODELLI
    md5, path, paths, mp = arg
    if MODELLI is None:
        MODELLI = pickle.load(open(mp, 'rb'))
    a, t = titolo(paths)
    try:
        r = da_midi_modello(path, MODELLI, t)
    except Exception:
        return None
    if not r:
        return None
    r.update(id='lmd:' + md5, artista=a, titolo=t, sezione='ritornello?', fonte='lakh', altri_nomi=paths[:5])
    return r


def main(raw, out, quanti=None):
    paths = json.load(open(os.path.join(raw, 'md5_to_paths.json')))
    lavori = []
    for root, _d, files in os.walk(os.path.join(raw, 'lmd', 'lmd_full')):
        for f in files:
            md5 = f.split('.')[0]
            lavori.append((md5, os.path.join(root, f), paths.get(md5, []), os.path.join(os.path.dirname(out), 'modelli3.pkl')))
    lavori.sort()
    if quanti:
        lavori = lavori[:int(quanti)]
    n = 0
    with Pool(int(os.environ.get('PROCESSI', '4'))) as pool, open(out, 'w', encoding='utf-8') as fo:
        for i, r in enumerate(pool.imap_unordered(lavora, lavori, chunksize=64)):
            if r:
                fo.write(json.dumps(r, ensure_ascii=False) + '\n')
                n += 1
            if i % 5000 == 0:
                print(i, n, flush=True)
    print('fatto', n, 'su', len(lavori))


if __name__ == '__main__':
    main(*sys.argv[1:])
