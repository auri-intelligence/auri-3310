"""Modello 3: sceglie traccia E ritornello insieme, e si misura sul percorso completo.

Il modello 2 era provato solo sulla traccia giusta e sui brani dove il ritornello c'e': in uso vero
gli errori si sommano. Qui ogni candidato e' (traccia, finestra) con le caratteristiche di entrambe;
un solo ranker li ordina tutti. La prova e' su titoli mai visti, su TUTTI i MIDI.

Uso: python addestra3.py D:/auri-melodie
"""
import json
import os
import pickle
import random
import sys
import zipfile
from multiprocessing import Pool

import numpy as np
from lightgbm import LGBMClassifier, LGBMRanker

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import analisi as an  # noqa: E402
from banco import norm, somiglianza  # noqa: E402
from melodia_midi import skyline  # noqa: E402
from nota3310 import converti  # noqa: E402

MAX_TRACCE = 8


def candidati(voci, info, testi, tutte, bpb, titolo):
    """-> lista di (chiave traccia, t0, caratteristiche) per tutte le tracce plausibili."""
    tr = an.feat_tracce(voci, info)
    tr = sorted(tr, key=lambda kf: -len(voci[kf[0]]))[:MAX_TRACCE]
    if not tr:
        return []
    rt = an.relative([f for _k, f in tr])
    out = []
    for (k, _f), ftr in zip(tr, rt):
        mel = skyline([n[:3] for n in voci[k]])
        fin = an.feat_finestre(mel, bpb, testi, tutte, titolo)
        if not fin:
            continue
        rf = an.relative([f for _t, f in fin])
        for (t0, _f2), fw in zip(fin, rf):
            out.append((k, t0, np.concatenate([fw, ftr, [len(tr)]])))
    return out


def init(zpath):
    global ZIP
    ZIP = zipfile.ZipFile(zpath)


def esempio(c):
    try:
        b = ZIP.read(c['zip']) if 'zip' in c else c['path']
        voci, info, testi, tutte, bpm, bpb = an.leggi(b)
    except Exception:
        return None
    cs = candidati(voci, info, testi, tutte, bpb, c['titolo'])
    if not cs:
        return None
    mels = {}
    X, Y = [], []
    for k, t0, f in cs:
        if k not in mels:
            mels[k] = skyline([n[:3] for n in voci[k]])
        ns = [n for n in mels[k] if n[1] >= t0]
        X.append(f)
        Y.append(somiglianza(c['vero'], converti(ns, bpm, 30)[0]))
    return {'titolo': norm(c['titolo']), 'X': np.array(X, dtype=np.float32), 'Y': np.array(Y, dtype=np.float32)}


def main(d):
    cache = os.path.join(d, 'esempi3.pkl')
    if os.path.exists(cache):
        es = pickle.load(open(cache, 'rb'))
    else:
        lakh = json.load(open(os.path.join(d, 'banco_coppie.json')))
        for c in lakh:
            c['path'] = c['path'].replace('../../tmp/melodie', 'C:/git/nokia-auri-3310/tmp/melodie')
        mon = json.load(open(os.path.join(d, 'banco_coppie_monster.json')))
        with Pool(int(os.environ.get('PROCESSI', '8')), init, (os.path.join(d, 'raw', 'monster.zip'),)) as p:
            es = [e for e in p.imap_unordered(esempio, lakh + mon, chunksize=8) if e]
        pickle.dump(es, open(cache, 'wb'))
    titoli = sorted({e['titolo'] for e in es})
    random.seed(7)
    random.shuffle(titoli)
    prova = set(titoli[:len(titoli) // 5])
    tr = [e for e in es if e['titolo'] not in prova]
    te = [e for e in es if e['titolo'] in prova]
    print('MIDI', len(es), '| addestramento', len(tr), '| prova', len(te), '| candidati medi %.0f'
          % np.mean([len(e['Y']) for e in es]))

    def fit(ins):
        ins = [e for e in ins if e['Y'].max() >= 0.6]       # imparare solo dove la risposta esiste
        X = np.vstack([e['X'] for e in ins])
        Y = np.concatenate([np.minimum(4, (e['Y'] * 5).astype(int)) for e in ins])
        return LGBMRanker(n_estimators=800, learning_rate=0.05, num_leaves=63, min_child_samples=50,
                          verbose=-1).fit(X, Y, group=[len(e['Y']) for e in ins])
    m = fit(tr)
    ok = esiste = 0
    pun = []
    for e in te:
        s = m.predict(e['X'])
        o = np.argsort(-s)
        giusto = e['Y'][o[0]] >= 0.6
        ok += giusto
        esiste += e['Y'].max() >= 0.6
        pun.append((float(s[o[0]] - s[o[1]]) if len(o) > 1 else 1.0, giusto))
    n = len(te)
    print('PERCORSO COMPLETO su titoli mai visti: giusto %.1f%% | la risposta esiste nel MIDI %.1f%% | '
          'giusto quando esiste %.1f%%' % (100 * ok / n, 100 * esiste / n, 100 * ok / max(1, esiste)))
    pun.sort(key=lambda x: -x[0])
    for q in (0.25, 0.5, 0.75):
        p = pun[:int(len(pun) * q)]
        print('  tenendo il %d%% piu sicuro: giusto %.1f%% (soglia stacco %.2f)'
              % (100 * q, 100 * np.mean([g for _s, g in p]), p[-1][0]))
    # verificatore: dal candidato migliore stima se e' davvero il ritornello (anche: il MIDI ha la melodia?)
    def vfeat(m, e):
        sc = m.predict(e['X'])
        o = np.argsort(-sc)
        top = [sc[o[0]], sc[o[0]] - (sc[o[1]] if len(o) > 1 else sc[o[0]] - 5), sc.mean(), sc.std(), len(sc)]
        return np.concatenate([top, e['X'][o[0]]]), float(e['Y'][o[0]] >= 0.6)

    def dati_verifica(ins):
        # ranker addestrato su meta' dei titoli, punteggi sull'altra meta' (niente punteggi 'gia' visti')
        ts = sorted({e['titolo'] for e in ins})
        random.seed(3)
        random.shuffle(ts)
        meta = set(ts[:len(ts) // 2])
        A = [e for e in ins if e['titolo'] in meta]
        B = [e for e in ins if e['titolo'] not in meta]
        mA, mB = fit(A), fit(B)
        r = [vfeat(mB, e) for e in A] + [vfeat(mA, e) for e in B]
        return np.array([x for x, _y in r]), np.array([y for _x, y in r])
    Xv, Yv = dati_verifica(tr)
    ver = LGBMClassifier(n_estimators=400, learning_rate=0.05, num_leaves=31, verbose=-1).fit(Xv, Yv)
    pv = []
    for e in te:
        x, y = vfeat(m, e)
        pv.append((ver.predict_proba([x])[0, 1], y))
    pv.sort(key=lambda t: -t[0])
    print('VERIFICATORE (titoli mai visti):')
    for q in (0.1, 0.2, 0.3, 0.4, 0.5):
        p = pv[:int(len(pv) * q)]
        print('  tenendo il %d%% dei MIDI: giusto %.1f%% (soglia %.2f)' % (100 * q, 100 * np.mean([y for _p, y in p]), p[-1][0]))
    Xv, Yv = dati_verifica(es)
    ver = LGBMClassifier(n_estimators=400, learning_rate=0.05, num_leaves=31, verbose=-1).fit(Xv, Yv)
    pickle.dump({'congiunto': fit(es), 'verifica': ver}, open(os.path.join(d, 'modelli3.pkl'), 'wb'))
    print('salvato modelli3.pkl')


if __name__ == '__main__':
    main(*sys.argv[1:])
