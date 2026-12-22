"""Analisi di un MIDI per il modello addestrato: candidati (tracce e finestre) con le loro caratteristiche.

Il modello (addestra.py) impara da Hooktheory quale traccia e' la melodia e quale finestra e' il ritornello.
"""
import re
from bisect import bisect_left

import mido

from melodia_midi import NOMI_MELODIA, NOMI_NO, skyline

BATTUTE = 8


def parole(s):
    return set(w for w in re.sub(r'[^a-z0-9 ]+', ' ', s.lower()).split() if len(w) > 2)


def leggi(path):
    """MIDI -> note per traccia. Usa symusic (C++, ~250 volte piu' veloce di mido); mido se manca.
    path puo' essere un percorso o i byte del file (per leggere dentro gli zip)."""
    try:
        import symusic
    except ImportError:
        return leggi_mido(path)
    try:
        sc = symusic.Score.from_midi(path) if isinstance(path, bytes) else symusic.Score(path)
    except Exception:  # file un po' storti (velocity 250...): mido con clip li accetta
        return leggi_mido(path)
    tpb = sc.ticks_per_quarter or 480
    bpm = sc.tempos[0].qpm if len(sc.tempos) else 120
    bpb = 4
    if len(sc.time_signatures):
        ts = sc.time_signatures[0]
        if ts.time == 0:
            bpb = ts.numerator * 4 / ts.denominator
    voci, info, testi, tutte = {}, {}, [], []
    for ti, tr in enumerate(sc.tracks):
        for ly in tr.lyrics:
            if ly.time > 0:
                testi.append((ly.time / tpb, ly.text))
        if tr.is_drum:
            for n in tr.notes:
                tutte.append((n.time / tpb, n.velocity, True))
            continue
        k = (ti, 0)
        vs = []
        for n in tr.notes:
            vs.append((n.pitch, n.time / tpb, n.duration / tpb, n.velocity))
            tutte.append((n.time / tpb, n.velocity, False))
        if vs:
            voci[k] = vs
            info[k] = (tr.name, tr.program)
    for m in sc.markers:
        if m.time > 0:
            testi.append((m.time / tpb, m.text))
    return voci, info, testi, tutte, bpm or 120, bpb or 4


def leggi_mido(path):
    if isinstance(path, bytes):
        import io
        mid = mido.MidiFile(file=io.BytesIO(path), clip=True)
    else:
        mid = mido.MidiFile(path, clip=True)
    tpb = mid.ticks_per_beat or 480
    bpm, bpb = None, 4
    voci, info, testi, tutte = {}, {}, [], []
    for ti, tr in enumerate(mid.tracks):
        t, aperte, nome, prog = 0, {}, '', {}
        for m in tr:
            t += m.time
            if m.type == 'set_tempo' and bpm is None:
                bpm = mido.tempo2bpm(m.tempo)
            elif m.type == 'time_signature' and t == 0:
                bpb = m.numerator * 4 / m.denominator
            elif m.type == 'track_name':
                nome = m.name
            elif m.type in ('lyrics', 'text') and t > 0:
                testi.append((t / tpb, m.text))
            elif m.type == 'program_change':
                prog[m.channel] = m.program
            elif m.type == 'note_on' and m.velocity > 0:
                aperte[(m.channel, m.note)] = (t, m.velocity)
            elif m.type in ('note_off', 'note_on') and (m.channel, m.note) in aperte:
                s, vel = aperte.pop((m.channel, m.note))
                tutte.append((s / tpb, vel, m.channel == 9))
                if m.channel != 9:
                    voci.setdefault((ti, m.channel), []).append((m.note, s / tpb, (t - s) / tpb, vel))
        for k in voci:
            if k[0] == ti:
                info[k] = (nome, prog.get(k[1], 0))
    return voci, info, testi, tutte, bpm or 120, bpb or 4


def feat_tracce(voci, info):
    fine = max((n[1] + n[2] for v in voci.values() for n in v), default=1) or 1
    medie = {k: sum(n[0] for n in v) / len(v) for k, v in voci.items() if v}
    ordine = sorted(medie, key=lambda k: -medie[k])
    out = []
    for k, v in voci.items():
        if len(v) < 16:
            continue
        nome, prog = info.get(k, ('', 0))
        starts = {round(n[1] * 4) for n in v}
        ps = [n[0] for n in v]
        span = (max(n[1] for n in v) - min(n[1] for n in v)) / fine
        salti = [abs(ps[i + 1] - ps[i]) for i in range(len(ps) - 1)]
        out.append((k, [
            len(starts) / len(v),                       # monofonia
            span,
            medie[k], max(ps) - min(ps),
            ordine.index(k) / max(1, len(ordine) - 1),  # 0 = la piu' acuta
            sum(salti) / max(1, len(salti)),            # salto medio: le voci si muovono per gradi
            sum(s <= 2 for s in salti) / max(1, len(salti)),
            len(v) / fine,                              # densita'
            sum(n[3] for n in v) / len(v),
            1 if NOMI_MELODIA.search(nome or '') else 0,
            1 if NOMI_NO.search(nome or '') else 0,
            prog, 1 if 32 <= prog <= 39 else 0, 1 if 88 <= prog <= 103 else 0, 1 if prog < 8 else 0,
            1 if k[1] == 0 else 0, 1 if k[1] == 3 else 0,
            len(voci),
        ]))
    return out


def relative(fs):
    """Ogni finestra rispetto al suo brano: valori, differenza dalla media, posizione in classifica."""
    import numpy as np
    a = np.array(fs, dtype=float)
    if len(a) == 0:
        return a
    rank = a.argsort(0).argsort(0) / max(1, len(a) - 1)
    return np.hstack([a, a - a.mean(0), rank])


def impronta(ns, bpb):
    return tuple((ns[i + 1][0] - ns[i][0], round((ns[i][1] % bpb) * 4)) for i in range(len(ns) - 1))


def feat_finestre(mel, bpb, testi, tutte, titolo=''):
    """mel: skyline della traccia scelta. -> [(t0, [caratteristiche])]."""
    if not mel:
        return []
    L = bpb * BATTUTE
    fine = mel[-1][1] + mel[-1][2]
    tw = parole(titolo)
    inizi = [b * bpb for b in range(int(fine // bpb))]
    fin = {}
    i0 = 0
    for t0 in inizi:
        while i0 < len(mel) and mel[i0][1] < t0:
            i0 += 1
        j = i0
        while j < len(mel) and mel[j][1] < t0 + L:
            j += 1
        fin[t0] = mel[i0:j]
    imp = {t0: set(impronta(ns, bpb)) for t0, ns in fin.items() if len(ns) >= 6}
    pm = sum(n[0] for n in mel) / len(mel)
    vel_tot = sum(x[1] for x in tutte) / max(1, len(tutte))
    # densita' di tutte le note (arrangiamento pieno) per battuta
    dens = {}
    for s, vel, drum in tutte:
        dens[int(s // bpb)] = dens.get(int(s // bpb), 0) + 1
    dm = sum(dens.values()) / max(1, len(dens))
    tutte = sorted(tutte)
    ts = [x[0] for x in tutte]
    fini = sorted(n[1] + n[2] for n in mel)
    inizi_mel = [n[1] for n in mel]
    out = []
    keys = sorted(imp)
    # somiglianze tra tutte le finestre in un colpo (Jaccard con una moltiplicazione di matrici)
    import numpy as np
    voc = {}
    for t0 in keys:
        for x in imp[t0]:
            voc.setdefault(x, len(voc))
    Mx = np.zeros((len(keys), max(1, len(voc))), dtype=np.float32)
    for r, t0 in enumerate(keys):
        for x in imp[t0]:
            Mx[r, voc[x]] = 1
    inter = Mx @ Mx.T
    cnt = Mx.sum(1)
    jac = inter / np.maximum(1, cnt[:, None] + cnt[None, :] - inter)
    kt = np.array(keys, dtype=np.float64)
    lontane = np.abs(kt[:, None] - kt[None, :]) >= L
    prima_di = (kt[None, :] <= kt[:, None] - L)
    testi = sorted(testi)
    tt = [x[0] for x in testi]
    for r, t0 in enumerate(keys):
        sims = jac[r][lontane[r]]
        r7 = int((sims > 0.7).sum())
        r5 = int((sims > 0.5).sum())
        prima = not bool((jac[r][prima_di[r]] > 0.6).any())
        sims = sims.tolist()
        ns = fin[t0]
        txt = ' '.join(x[1] for x in testi[bisect_left(tt, t0):bisect_left(tt, t0 + L)])
        pw = parole(txt)
        b0 = int(t0 // bpb)
        d_win = sum(dens.get(b, 0) for b in range(b0, b0 + BATTUTE)) / BATTUTE
        v_win = [x[1] for x in tutte[bisect_left(ts, t0):bisect_left(ts, t0 + L)]]
        k = bisect_left(inizi_mel, t0)
        gap = t0 - (max(n[1] + n[2] for n in mel[max(0, k - 8):k]) if k else t0 - 8)
        out.append((t0, [
            r7, r5, max(sims or [0]), sum(sims) / max(1, len(sims)), 1 if prima else 0,
            t0 / fine, (t0 + L) / fine,
            sum(n[0] for n in ns) / len(ns) - pm, max(n[0] for n in ns) - pm,
            len(ns) / L,
            len(tw & pw) / max(1, len(tw)) if tw else 0, 1 if testi else 0,
            d_win / max(1, dm), (sum(v_win) / max(1, len(v_win))) / max(1, vel_tot),
            min(gap, 8), (ns[0][1] - t0),
        ]))
    return out
