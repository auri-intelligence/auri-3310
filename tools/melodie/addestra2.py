"""Seconda versione dell'addestramento (consigli di ChatGPT + piu' dati):

- esempi da Lakh E da Monster (17k coppie col ritornello vero di Hooktheory);
- divisione per TITOLO: i brani di prova non sono mai visti in addestramento, nemmeno in altre versioni;
- finestre: modello di ORDINAMENTO (LambdaRank) per brano, con caratteristiche relative al brano;
- confronto con il classificatore di prima sullo stesso gruppo di prova.

Uso: PROCESSI=6 python addestra2.py DIR_D [max_monster]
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

import addestra
from analisi import relative
from banco import norm

ZIP = None


def init(zpath):
    global ZIP
    ZIP = zipfile.ZipFile(zpath)


def esempio(c):
    if 'zip' in c:
        try:
            c = dict(c, path=ZIP.read(c['zip']))
        except Exception:
            return None
    e = addestra.esempi(c)
    if e:
        e['titolo'] = norm(c['titolo'])
    return e


def main(d, max_monster=6000):
    cache = os.path.join(d, 'esempi2.pkl')
    if os.path.exists(cache):
        es = pickle.load(open(cache, 'rb'))
    else:
        lakh = json.load(open(os.path.join(d, 'banco_coppie.json')))
        for c in lakh:
            c['path'] = c['path'].replace('../../tmp/melodie', 'C:/git/nokia-auri-3310/tmp/melodie')
        mon = json.load(open(os.path.join(d, 'banco_coppie_monster.json')))
        random.seed(1)
        random.shuffle(mon)
        cs = lakh + mon[:int(max_monster)]
        with Pool(int(os.environ.get('PROCESSI', '4')), init, (os.path.join(d, 'raw', 'monster.zip'),)) as p:
            es = [e for e in p.imap_unordered(esempio, cs, chunksize=8) if e]
        pickle.dump(es, open(cache, 'wb'))
    es = [e for e in es if e['tetto'] >= 0.6 and e['finestre']]
    titoli = sorted({e['titolo'] for e in es})
    random.seed(7)
    random.shuffle(titoli)
    prova = set(titoli[:len(titoli) // 5])
    tr = [e for e in es if e['titolo'] not in prova]
    te = [e for e in es if e['titolo'] in prova]
    print('esempi utili', len(es), '| addestramento', len(tr), '| prova', len(te), '(titoli mai visti)')

    # tracce: classificatore come prima, ma LightGBM e piu' dati
    Xt = [f for e in tr for f, _s, _b in e['tracce']]
    Yt = [int(b) for e in tr for _f, _s, b in e['tracce']]
    mt = LGBMClassifier(n_estimators=400, learning_rate=0.05, num_leaves=31, verbose=-1).fit(Xt, Yt)

    # finestre: A = classificatore assoluto, B = ranker con caratteristiche relative
    Xa = [f for e in tr for f, _s in e['finestre']]
    Ya = [int(s >= 0.6) for e in tr for _f, s in e['finestre']]
    ma = LGBMClassifier(n_estimators=400, learning_rate=0.05, num_leaves=31, verbose=-1).fit(Xa, Ya)
    Xr = np.vstack([relative([f for f, _s in e['finestre']]) for e in tr])
    Yr = [min(4, int(s * 5)) for e in tr for _f, s in e['finestre']]    # rilevanza 0..4 dalla somiglianza
    gr = [len(e['finestre']) for e in tr]
    mr = LGBMRanker(n_estimators=500, learning_rate=0.05, num_leaves=31, verbose=-1).fit(Xr, Yr, group=gr)

    ok_t = ok_a = ok_r = ok_o = 0
    for e in te:
        pt = mt.predict_proba([f for f, _s, _b in e['tracce']])[:, 1]
        i = int(np.argmax(pt))
        ok_t += e['tracce'][i][2] or e['tracce'][i][1] >= 0.6
        fs = [f for f, _s in e['finestre']]
        sa = ma.predict_proba(fs)[:, 1]
        sr = mr.predict(relative(fs))
        ok_a += e['finestre'][int(np.argmax(sa))][1] >= 0.6
        ok_r += e['finestre'][int(np.argmax(sr))][1] >= 0.6
        ok_o += max(s for _f, s in e['finestre']) >= 0.6                   # tetto: la finestra giusta esiste
    n = len(te)
    print('traccia giusta %.1f%%' % (100 * ok_t / n))
    print('ritornello giusto: classificatore %.1f%% | ranker %.1f%% | tetto possibile %.1f%%'
          % (100 * ok_a / n, 100 * ok_r / n, 100 * ok_o / n))

    # modelli finali su tutto
    Xt = [f for e in es for f, _s, _b in e['tracce']]
    Yt = [int(b) for e in es for _f, _s, b in e['tracce']]
    mt = LGBMClassifier(n_estimators=400, learning_rate=0.05, num_leaves=31, verbose=-1).fit(Xt, Yt)
    Xr = np.vstack([relative([f for f, _s in e['finestre']]) for e in es])
    Yr = [min(4, int(s * 5)) for e in es for _f, s in e['finestre']]
    mr = LGBMRanker(n_estimators=500, learning_rate=0.05, num_leaves=31, verbose=-1).fit(
        Xr, Yr, group=[len(e['finestre']) for e in es])
    pickle.dump({'tracce': mt, 'ranker': mr}, open(os.path.join(d, 'modelli2.pkl'), 'wb'))
    print('salvato modelli2.pkl')


if __name__ == '__main__':
    main(*sys.argv[1:])
