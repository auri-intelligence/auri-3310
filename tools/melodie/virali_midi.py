"""MIDI scaricati per i virali -> abbinati per titolo+artista nel nome file -> ritornello (modello 3 + consenso)
-> aggiunti a virali.json. Uso: python virali_midi.py D:/auri-melodie/virali"""
import json, os, pickle, sys
from archivio import base_titolo, norm
from consenso import scegli
from melodia_midi import da_midi_modello

ALIAS = {'Married Life': 'pixar disney', 'Golden': 'kpop demon hunters', 'Me and the Devil': 'soap skin',
         'Nocturne Op. 9 No. 2': 'chopin', 'Push It to the Limit': 'engemann scarface', 'Soda Pop': 'kpop demon',
         'Your Idol': 'kpop demon', 'Little Fairy': 'waltz'}


def main(d):
    M = pickle.load(open('D:/auri-melodie/modelli3.pkl', 'rb'))
    V = json.load(open(os.path.join(d, 'virali.json'), encoding='utf-8'))
    files = os.listdir(os.path.join(d, 'midi'))
    agg = 0
    for v in V:
        if v['n'] and v['f'] != 'onlinesequencer':
            continue
        v['n'] = ''
        t = base_titolo(v['t'])
        a = norm(v['a'] + ' ' + ALIAS.get(v['t'], '')).split()
        if not t or not a:
            continue
        cand = []
        for f in files:
            fn = ' ' + norm(f.replace('_', ' ').replace('+', ' ')) + ' '
            if (' ' + t + ' ') not in fn:
                continue
            if not any(len(w) > 2 and w not in ('the', 'and', 'feat', 'with') and (' ' + w + ' ') in fn for w in a):
                continue
            try:
                r = da_midi_modello(os.path.join(d, 'midi', f), M, v['t'])
            except Exception as e:
                print('errore', f, e)
                continue
            if r:
                r['file'] = f
                cand.append(r)
        if not cand:
            continue
        note, x, sost = scegli(cand)
        v.update(n=note, b=x['bpm'], f='onlinesequencer', c=round(max(float(x['fiducia']), min(1.0, sost)), 2),
                 v=len(cand), i='os:' + x['file'])
        agg += 1
        print('ok', v['a'], '-', v['t'], '| versioni', len(cand), '| fiducia', v['c'])
    json.dump(V, open(os.path.join(d, 'virali.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    print('aggiunti', agg, '| totale con note', sum(1 for v in V if v['n']), 'su', len(V))

if __name__ == '__main__':
    main(sys.argv[1])
