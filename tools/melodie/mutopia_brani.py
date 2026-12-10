"""Dai MIDI di Mutopia alle suonerie della pagina suonerie.html (firmware/web/suonerie-mutopia.js).

  python mutopia_brani.py D:/auri-melodie/mutopia ../../firmware/web/suonerie-mutopia.js
Per ogni brano il modello sceglie la finestra più "da ritornello" (max 100 note, come il Compositore).
Restano solo i brani in pubblico dominio o CC BY / CC BY-SA, con fonte e licenza.
"""
import json
import os
import pickle
import re
import sys
from concurrent.futures import ProcessPoolExecutor

from melodia_midi import da_midi_modello

M = None
TOKEN = re.compile(r'^(-|[a-g]#?[4-7]):(1|2|4|8|16|32)\.?$')


def init():
    global M
    M = pickle.load(open('D:/auri-melodie/modelli3.pkl', 'rb'))


def uno(a):
    f, titolo = a
    try:
        r = da_midi_modello(f, M, titolo, secondi=20)
    except Exception:
        return None
    if not r or not r.get('note'):
        return None
    tok = [t for t in r['note'].split() if TOKEN.match(t)][:100]
    while tok and tok[-1].startswith('-'):
        tok.pop()
    if sum(1 for t in tok if not t.startswith('-')) < 8:
        return None
    return ' '.join(tok), int(max(40, min(300, r['bpm'])))


def corto(autore):
    autore = re.sub(r'\s*\(.*?\)', '', autore).strip()
    return autore[:40]


def main(d, out):
    cat = json.load(open(d + '/catalogo.json', encoding='utf-8'))
    lav = []
    for i, c in enumerate(cat):
        f = d + '/midi/%05d.mid' % i
        if c['licenza'] in ('pd', 'cc-by', 'cc-by-sa') and os.path.exists(f):
            lav.append((i, f, c['titolo']))
    res = []
    with ProcessPoolExecutor(max(1, os.cpu_count() - 2), initializer=init) as ex:
        for (i, f, t), r in zip(lav, ex.map(uno, [(f, t) for i, f, t in lav], chunksize=8)):
            if r:
                c = cat[i]
                res.append(['m%d' % i, c['titolo'][:60], corto(c['autore']), c['licenza'], r[1], r[0], c['mid']])
    with open(out, 'w', encoding='utf-8') as fo:
        fo.write('// Generato da tools/melodie/mutopia_brani.py: temi estratti dai MIDI del Mutopia Project\n'
                 '// (https://www.mutopiaproject.org), ciascuno con la sua licenza: pd = pubblico dominio,\n'
                 '// cc-by / cc-by-sa = Creative Commons (le suonerie derivate restano sotto la stessa licenza).\n'
                 '// [id, titolo, autore, licenza, bpm, note, fonte]\nwindow.BRANI_MUTOPIA = ')
        json.dump(res, fo, ensure_ascii=False, separators=(',', ':'))
        fo.write(';\n')
    print('suonerie', len(res), 'su', len(lav))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
