"""Hooktheory (Sheet Sage): melodie trascritte a mano, divise per sezione (Chorus, Verse...).

Uso: python da_hooktheory.py RAW_DIR OUT.jsonl
Una riga per sezione: id, artista, titolo, sezione, bpm, note nel formato del 3310.
"""
import gzip
import json
import sys

from nota3310 import converti


def main(raw, out):
    semplice = json.load(gzip.open(raw + '/Hooktheory.json.gz'))
    grezzo = json.load(gzip.open(raw + '/Hooktheory_Raw.json.gz'))
    n = 0
    with open(out, 'w', encoding='utf-8') as f:
        for k, v in semplice.items():
            mel = v['annotations'].get('melody') or []
            if not mel:
                continue
            api = (grezzo.get(k) or {}).get('json_api') or {}
            al = v['alignment'].get('refined') or v['alignment'].get('user')
            if not al:
                continue
            b, t = al['beats'], al['times']
            if len(b) < 2 or t[-1] <= t[0]:
                continue
            bpm = 60 * (b[-1] - b[0]) / (t[-1] - t[0])
            notes = [(60 + 12 * m['octave'] + m['pitch_class'], m['onset'], m['offset'] - m['onset']) for m in mel]
            s, bpm = converti(notes, bpm)
            if not s:
                continue
            h = v['hooktheory']
            f.write(json.dumps({
                'id': 'ht:' + k, 'artista': api.get('artist') or h['artist'], 'titolo': api.get('song') or h['song'],
                'sezione': (api.get('section') or '').lower(), 'bpm': bpm, 'note': s, 'fonte': 'hooktheory',
                'youtube': v.get('youtube', {}).get('id')}, ensure_ascii=False) + '\n')
            n += 1
    print(n, 'sezioni')


if __name__ == '__main__':
    main(*sys.argv[1:3])
