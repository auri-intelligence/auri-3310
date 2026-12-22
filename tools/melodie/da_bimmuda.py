"""BiMMuDa: melodie vocali trascritte a mano dei primi 5 brani Billboard di ogni anno 1950-2022 (CC BY 4.0).

Uso: python da_bimmuda.py BIMMUDA_DIR OUT.jsonl     (tiene le melodie etichettate 'chorus')
"""
import csv
import json
import os
import sys

from melodia_midi import leggi, skyline
from nota3310 import converti


def main(d, out):
    canzoni = {}
    for r in csv.DictReader(open(os.path.join(d, 'metadata', 'bimmuda_per_song_metadata.csv'), encoding='utf-8-sig')):
        if r['Position'].isdigit():
            canzoni['%s_%02d' % (r['Year'], int(r['Position']))] = r
    n = 0
    with open(out, 'w', encoding='utf-8') as f:
        for r in csv.DictReader(open(os.path.join(d, 'metadata', 'bimmuda_per_melody_metadata.csv'), encoding='utf-8-sig')):
            mid = r['Melody ID']
            if r['Type'].strip().lower() != 'chorus':
                continue
            anno, pos, _ = mid.split('_')
            if not pos.isdigit():
                continue
            c = canzoni.get('%s_%s' % (anno, pos))
            p = os.path.join(d, 'bimmuda_dataset', anno, str(int(pos)), mid + '.mid')
            if not c or not os.path.exists(p):
                continue
            voci, _nomi, bpm, _bpb = leggi(p)
            notes = skyline([x for v in voci.values() for x in v])
            try:
                bpm = float(c['BPM 1']) or bpm
            except ValueError:
                pass
            s, bpm = converti(notes, bpm)
            if s:
                f.write(json.dumps({'id': 'bim:' + mid, 'artista': c['Artist'], 'titolo': c['Title'], 'anno': int(anno),
                                    'sezione': 'chorus', 'bpm': bpm, 'note': s, 'fonte': 'bimmuda'}, ensure_ascii=False) + '\n')
                n += 1
    print(n, 'ritornelli')


if __name__ == '__main__':
    main(*sys.argv[1:])
