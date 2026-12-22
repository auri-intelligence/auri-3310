"""Da un file MIDI qualsiasi al ritornello per il 3310.

1. legge le note per traccia e canale (la batteria, canale 10, si scarta);
2. sceglie la traccia della melodia: nome ("vocal", "melody", "lead", "voce"...) e, se il nome non
   aiuta, un punteggio: acuta ma non troppo, una nota per volta, presente per tutta la canzone;
3. la rende monofonica (in un accordo tiene la nota piu' alta, "skyline");
4. cerca il ritornello: la finestra di 8 battute che torna piu' volte nella canzone (confronto sugli
   intervalli e sul ritmo, cosi' trova anche le ripetizioni trasposte); a parita', la piu' acuta;
5. converte in formato 3310 (nota3310.converti), al massimo 30 secondi.
"""
import re

import mido

from nota3310 import converti

NOMI_MELODIA = re.compile(r'vocal|voice|vox|melod|lead|sing|canto|voce|chant|stimme|tema|theme|solo', re.I)
NOMI_NO = re.compile(r'bass|drum|perc|string|pad|chord|accomp|rhythm|basso|batteria|piano l', re.I)


def leggi(path):
    """-> (note per (traccia, canale): [(pitch, inizio_beat, durata_beat)], nomi, bpm, battiti per battuta)."""
    mid = mido.MidiFile(path, clip=True)
    tpb = mid.ticks_per_beat or 480
    bpm, num = None, 4
    voci, nomi = {}, {}
    for ti, tr in enumerate(mid.tracks):
        t, aperte, nome, prog = 0, {}, '', {}
        for m in tr:
            t += m.time
            if m.type == 'set_tempo' and bpm is None:
                bpm = mido.tempo2bpm(m.tempo)
            elif m.type == 'time_signature' and t == 0:
                num = m.numerator * 4 / m.denominator
            elif m.type == 'track_name':
                nome = m.name
            elif m.type == 'program_change':
                prog[m.channel] = m.program
            elif m.type == 'note_on' and m.velocity > 0 and m.channel != 9:
                aperte[(m.channel, m.note)] = t
            elif m.type in ('note_off', 'note_on') and (m.channel, m.note) in aperte:
                s = aperte.pop((m.channel, m.note))
                voci.setdefault((ti, m.channel), []).append((m.note, s / tpb, (t - s) / tpb))
        for ch in {k[1] for k in voci if k[0] == ti}:
            nomi[(ti, ch)] = (nome, prog.get(ch, 0))
    return voci, nomi, bpm or 120, num or 4


def skyline(notes):
    """Una nota per volta: a parita' di inizio vince la piu' acuta; chi si sovrappone viene accorciato."""
    per_inizio = {}
    for p, s, d in notes:
        k = round(s * 8) / 8
        if k not in per_inizio or p > per_inizio[k][0]:
            per_inizio[k] = (p, k, d)
    out = sorted(per_inizio.values(), key=lambda n: n[1])
    return [(p, s, min(d, out[i + 1][1] - s) if i + 1 < len(out) else d) for i, (p, s, d) in enumerate(out)]


def punteggio(notes, nome, prog, fine):
    if len(notes) < 16:
        return -1e9
    pitches = [n[0] for n in notes]
    media = sum(pitches) / len(pitches)
    starts = {round(n[1] * 8) for n in notes}
    mono = len(starts) / len(notes)                                       # 1 = una nota per volta
    span = (max(n[1] for n in notes) - min(n[1] for n in notes)) / max(fine, 1)
    sc = 0
    sc += 30 * mono
    sc += 20 * span
    sc -= abs(media - 70) * 1.2                                           # le voci stanno intorno a sol4/la4
    sc += 25 if NOMI_MELODIA.search(nome or '') else 0
    sc -= 30 if NOMI_NO.search(nome or '') else 0
    sc -= 20 if 32 <= prog <= 39 else 0                                    # bassi
    sc -= 10 if 88 <= prog <= 103 else 0                                   # pad ed effetti
    sc += 5 if prog in (52, 53, 54, 73, 65, 66, 56, 80, 81) else 0         # voci, flauti, sax, tromba, lead
    return sc


def scegli_melodia(voci, nomi):
    fine = max((n[1] + n[2] for v in voci.values() for n in v), default=0)
    cand = sorted(((punteggio(v, *nomi.get(k, ('', 0)), fine), k) for k, v in voci.items()), reverse=True)
    if not cand or cand[0][0] < -1e8:
        return None
    return skyline(voci[cand[0][1]])


def ritornello(mel, bpb=4, battute=8):
    """La finestra di `battute` battute che si ripete di piu' (intervalli + ritmo). -> note della finestra."""
    if not mel:
        return []
    L = bpb * battute
    t_fine = mel[-1][1]
    if t_fine < L * 1.5:
        return mel
    # impronta di ogni battuta: intervalli tra note consecutive e posizioni nella battuta
    def finestra(t0):
        return [n for n in mel if t0 <= n[1] < t0 + L]

    def impronta(ns):
        return tuple((ns[i + 1][0] - ns[i][0], round((ns[i][1] % bpb) * 4)) for i in range(len(ns) - 1))

    inizi = [b * bpb for b in range(int(t_fine // bpb))]
    imp = {}
    for t0 in inizi:
        ns = finestra(t0)
        if len(ns) >= 8:
            imp[t0] = impronta(ns)
    best, migliore = None, (-1, 0)
    keys = sorted(imp)
    for t0 in keys:
        a = imp[t0]
        sa = set(a)
        rip = 0
        for t1 in keys:
            if abs(t1 - t0) < L:
                continue
            b = imp[t1]
            sim = len(sa & set(b)) / max(1, len(sa | set(b)))
            if sim > 0.7:
                rip += 1
        alt = sum(n[0] for n in finestra(t0)) / max(1, len(finestra(t0)))
        cand = (rip, alt)
        if cand > migliore:
            migliore, best = cand, t0
    if best is None:
        return mel
    return finestra(best)


_MODELLI = None


def da_midi_modello(path, modelli, titolo='', secondi=30):
    """Come da_midi, ma traccia e ritornello li sceglie il modello addestrato (addestra.py)."""
    import analisi as an
    voci, info, testi, tutte, bpm, bpb = an.leggi(path)
    if 'congiunto' in modelli:
        return _modello3(voci, info, testi, tutte, bpm, bpb, modelli, titolo, secondi)
    tr = an.feat_tracce(voci, info)
    if not tr:
        return None
    pt = modelli['tracce'].predict_proba([f for _k, f in tr])[:, 1]
    i = max(range(len(pt)), key=lambda j: pt[j])
    mel = skyline([n[:3] for n in voci[tr[i][0]]])
    fin = an.feat_finestre(mel, bpb, testi, tutte, titolo)
    t0, conf = mel[0][1], 0.0
    altre = []
    if fin and 'ranker' in modelli:
        # modello 2: ordina le finestre del brano; la fiducia e' quanto la prima stacca la seconda
        sc = modelli['ranker'].predict(an.relative([f for _t, f in fin]))
        o = sorted(range(len(sc)), key=lambda j: -sc[j])
        j = o[0]
        stacco = float(sc[o[0]] - sc[o[1]]) if len(o) > 1 else 1.0
        t0, conf = fin[j][0], 1 / (1 + 2.718 ** (-2 * stacco))
        # altre 2 finestre candidate lontane dalla prima (per il consenso tra versioni)
        presi = [t0]
        for k in o[1:]:
            if len(altre) >= 2:
                break
            tk = fin[k][0]
            if all(abs(tk - p) >= bpb * an.BATTUTE for p in presi):
                presi.append(tk)
                a, _b = converti([n for n in mel if n[1] >= tk], bpm, secondi)
                if a:
                    altre.append(a)
    elif fin:
        pf = modelli['finestre'].predict_proba([f for _t, f in fin])[:, 1]
        j = max(range(len(pf)), key=lambda j: pf[j])
        t0, conf = fin[j][0], float(pf[j])
    s, bpm = converti([n for n in mel if n[1] >= t0], bpm, secondi)
    if not s:
        return None
    return {'note': s, 'bpm': bpm, 'fiducia': round(conf * float(pt[i]), 3), 'altre': altre}


def _modello3(voci, info, testi, tutte, bpm, bpb, modelli, titolo, secondi):
    """Modello 3: un ranker su tutte le coppie (traccia, finestra) + verificatore che stima se e' giusto."""
    import numpy as np
    import analisi as an
    from addestra3 import candidati
    cs = candidati(voci, info, testi, tutte, bpb, titolo)
    if not cs:
        return None
    X = np.array([f for _k, _t, f in cs], dtype=np.float32)
    sc = modelli['congiunto'].predict(X)
    o = np.argsort(-sc)
    top = [sc[o[0]], sc[o[0]] - (sc[o[1]] if len(o) > 1 else sc[o[0]] - 5), sc.mean(), sc.std(), len(sc)]
    ver = float(modelli['verifica'].predict_proba([np.concatenate([top, X[o[0]]])])[0, 1])
    mels = {}
    note = []
    presi = []
    for j in o:
        k, t0, _f = cs[j]
        if any(k == pk and abs(t0 - pt) < bpb * an.BATTUTE for pk, pt in presi):
            continue
        if k not in mels:
            mels[k] = skyline([n[:3] for n in voci[k]])
        s, b = converti([n for n in mels[k] if n[1] >= t0], bpm, secondi)
        if s:
            presi.append((k, t0))
            note.append((s, b))
        if len(note) >= 3:
            break
    if not note:
        return None
    return {'note': note[0][0], 'bpm': note[0][1], 'fiducia': round(ver, 3), 'altre': [n for n, _b in note[1:]]}


def da_midi(path, secondi=30):
    voci, nomi, bpm, bpb = leggi(path)
    mel = scegli_melodia(voci, nomi)
    if not mel:
        return None
    rit = ritornello(mel, bpb)
    s, bpm = converti(rit, bpm, secondi)
    return {'note': s, 'bpm': bpm} if s else None


if __name__ == '__main__':
    import sys
    for p in sys.argv[1:]:
        print(p, da_midi(p))
