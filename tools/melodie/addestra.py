"""Addestra i due modelli che leggono i MIDI: quale traccia e' la melodia, quale finestra e' il ritornello.

Esempi: le coppie Hooktheory-Lakh di banco.py (la melodia vera del ritornello e' nota).
Uso: python addestra.py OUT_DIR       (usa OUT_DIR/banco_coppie.json, salva OUT_DIR/modelli.pkl)
"""
import json
import os
import pickle
import random
import sys
from multiprocessing import Pool

from sklearn.ensemble import HistGradientBoostingClassifier

import analisi as an
from banco import somiglianza
from melodia_midi import skyline
from nota3310 import converti


def esempi(c):
    try:
        voci, info, testi, tutte, bpm, bpb = an.leggi(c['path'])
    except Exception:
        return None
    voci3 = {k: [n[:3] for n in v] for k, v in voci.items()}
    tr = an.feat_tracce(voci, info)
    if not tr:
        return None
    sims = {k: somiglianza(c['vero'], converti(skyline(voci3[k]), bpm, 100000)[0]) for k, _f in tr}
    kbest = max(sims, key=sims.get)
    mel = skyline(voci3[kbest])
    L = bpb * an.BATTUTE
    fin = []
    for t0, f in an.feat_finestre(mel, bpb, testi, tutte, c['titolo']):
        ns = [n for n in mel if t0 <= n[1]]
        fin.append((f, somiglianza(c['vero'], converti(ns, bpm, 30)[0])))
    return {'md5': c['md5'], 'tracce': [(f, sims[k], k == kbest) for k, f in tr], 'finestre': fin,
            'tetto': sims[kbest]}


def main(d):
    cache = os.path.join(d, 'banco_esempi.pkl')
    if os.path.exists(cache):
        es = pickle.load(open(cache, 'rb'))
    else:
        cs = json.load(open(os.path.join(d, 'banco_coppie.json')))
        with Pool() as p:
            es = [e for e in p.map(esempi, cs, chunksize=4) if e]
        pickle.dump(es, open(cache, 'wb'))
    random.seed(7)
    random.shuffle(es)
    n = len(es)
    tr, te = es[:int(n * 0.75)], es[int(n * 0.75):]

    def XY_tracce(xs):
        X, Y = [], []
        for e in xs:
            if e['tetto'] < 0.6:
                continue
            for f, s, best in e['tracce']:
                X.append(f)
                Y.append(1 if best else 0)
        return X, Y

    def XY_fin(xs):
        X, Y = [], []
        for e in xs:
            if e['tetto'] < 0.6:
                continue
            for f, s in e['finestre']:
                X.append(f)
                Y.append(1 if s >= 0.6 else 0)
        return X, Y

    mt = HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05).fit(*XY_tracce(tr))
    mf = HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05).fit(*XY_fin(tr))

    # valutazione sul gruppo mai visto: traccia scelta + finestra scelta, con il "tetto" (melodia presente)
    ok_t = ok_f = tot = 0
    for e in te:
        if e['tetto'] < 0.6:
            continue
        tot += 1
        pt = mt.predict_proba([f for f, _s, _b in e['tracce']])[:, 1]
        i = max(range(len(pt)), key=lambda j: pt[j])
        ok_t += e['tracce'][i][2] or e['tracce'][i][1] >= 0.6
        if e['finestre']:
            pf = mf.predict_proba([f for f, _s in e['finestre']])[:, 1]
            j = max(range(len(pf)), key=lambda j: pf[j])
            ok_f += e['finestre'][j][1] >= 0.6
    print('esempi', n, '| di prova con melodia presente', tot)
    print('traccia giusta %.1f%% | finestra giusta (sulla traccia giusta) %.1f%%' % (100 * ok_t / tot, 100 * ok_f / tot))
    # modello finale su tutti gli esempi
    mt = HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05).fit(*XY_tracce(es))
    mf = HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05).fit(*XY_fin(es))
    pickle.dump({'tracce': mt, 'finestre': mf}, open(os.path.join(d, 'modelli.pkl'), 'wb'))


if __name__ == '__main__':
    main(sys.argv[1])
