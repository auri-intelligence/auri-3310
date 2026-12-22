"""Brani nuovi da file audio che possiedi (comprati, tuoi): voce separata -> note -> ritornello -> 3310.

Uso: python da_audio.py CARTELLA_AUDIO modelli2.pkl OUT.jsonl
I file si chiamano 'Artista - Titolo.mp3' (o .flac, .wav, .m4a). Tutto in locale, niente rete.
Catena: Demucs (separa la voce) -> torchcrepe (altezza della voce ogni 10 ms) -> note
-> stesso ranker dei MIDI per scegliere il ritornello -> nota3310.
"""
import json
import os
import pickle
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import analisi as an  # noqa: E402
from nota3310 import converti  # noqa: E402

ESTENSIONI = ('.mp3', '.flac', '.wav', '.m4a', '.ogg', '.opus', '.aac')


def voce(path):
    """-> (voce mono 16 kHz, mix mono 22 kHz)."""
    import torch
    import librosa
    from demucs.apply import apply_model
    from demucs.pretrained import get_model
    global _DEMUCS
    if '_DEMUCS' not in globals():
        _DEMUCS = get_model('htdemucs')
        _DEMUCS.eval()
    y, sr = librosa.load(path, sr=_DEMUCS.samplerate, mono=False)
    if y.ndim == 1:
        y = np.stack([y, y])
    with torch.no_grad():
        out = apply_model(_DEMUCS, torch.tensor(y)[None], device='cpu', split=True, overlap=0.1)[0]
    v = out[_DEMUCS.sources.index('vocals')].mean(0).numpy()
    return librosa.resample(v, orig_sr=sr, target_sr=16000), librosa.resample(y.mean(0), orig_sr=sr, target_sr=22050)


def note_da_voce(v):
    """F0 ogni 10 ms -> note (midi, inizio s, durata s)."""
    import torch
    import torchcrepe
    x = torch.tensor(v)[None].float()
    f0, per = torchcrepe.predict(x, 16000, 160, 50, 1100, 'full', batch_size=512, device='cpu', return_periodicity=True)
    f0, per = f0[0].numpy(), torchcrepe.filter.median(per, 3)[0].numpy()
    m = np.where(per > 0.45, 69 + 12 * np.log2(np.maximum(f0, 1) / 440), np.nan)
    # mediana mobile per togliere vibrato e salti di un frame
    q = np.full(len(m), np.nan)
    for i in range(len(m)):
        w = m[max(0, i - 3):i + 4]
        w = w[~np.isnan(w)]
        if len(w) >= 4 and not np.isnan(m[i]):
            q[i] = round(float(np.median(w)))
    note, i = [], 0
    while i < len(q):
        if np.isnan(q[i]):
            i += 1
            continue
        j = i
        while j + 1 < len(q) and q[j + 1] == q[i]:
            j += 1
        if j - i + 1 >= 6:  # almeno 60 ms
            note.append((int(q[i]), i * 0.01, (j - i + 1) * 0.01))
        i = j + 1
    return note


def da_audio(path, modelli, secondi=30):
    import librosa
    v, mix = voce(path)
    ns = note_da_voce(v)
    if len(ns) < 20:
        return None
    tempo, beats = librosa.beat.beat_track(y=mix, sr=22050)
    bpm = float(np.atleast_1d(tempo)[0]) or 120
    bt = librosa.frames_to_time(beats, sr=22050)
    if len(bt) < 16:
        bt = np.arange(0, ns[-1][1] + 2, 60 / bpm)

    def a_battiti(t):
        k = np.searchsorted(bt, t) - 1
        k = min(max(k, 0), len(bt) - 2)
        return k + (t - bt[k]) / max(1e-3, bt[k + 1] - bt[k])
    mel = [(p, a_battiti(s), max(0.25, a_battiti(s + d) - a_battiti(s))) for p, s, d in ns]
    on = librosa.onset.onset_detect(y=mix, sr=22050, units='time')
    tutte = [(a_battiti(t), 64, False) for t in on]
    fin = an.feat_finestre(mel, 4, [], tutte, '')
    if not fin:
        return None
    sc = modelli['ranker'].predict(an.relative([f for _t, f in fin]))
    o = sorted(range(len(sc)), key=lambda j: -sc[j])
    stacco = float(sc[o[0]] - sc[o[1]]) if len(o) > 1 else 1.0
    t0 = fin[o[0]][0]
    s, bpm = converti([n for n in mel if n[1] >= t0], bpm, secondi)
    altre = []
    for k in o[1:]:
        if len(altre) >= 2:
            break
        if abs(fin[k][0] - t0) >= 32:
            a, _ = converti([n for n in mel if n[1] >= fin[k][0]], bpm, secondi)
            if a:
                altre.append(a)
    return {'note': s, 'bpm': bpm, 'fiducia': round(1 / (1 + np.exp(-2 * stacco)), 3), 'altre': altre} if s else None


def main(cartella, modelli, out):
    M = pickle.load(open(modelli, 'rb'))
    fatti = set()
    if os.path.exists(out):
        fatti = {json.loads(l)['id'] for l in open(out, encoding='utf-8')}
    with open(out, 'a', encoding='utf-8') as fo:
        for f in sorted(os.listdir(cartella)):
            if not f.lower().endswith(ESTENSIONI) or 'audio:' + f in fatti:
                continue
            nome = os.path.splitext(f)[0]
            artista, _, titolo = nome.partition(' - ')
            if not titolo:
                artista, titolo = '', nome
            try:
                r = da_audio(os.path.join(cartella, f), M)
            except Exception as e:  # file rovinato: si va avanti
                print('errore', f, e)
                continue
            if r:
                r.update(id='audio:' + f, artista=artista.strip(), titolo=titolo.strip(), fonte='audio')
                fo.write(json.dumps(r, ensure_ascii=False) + '\n')
                fo.flush()
                print('ok', f, r['fiducia'])


if __name__ == '__main__':
    main(*sys.argv[1:])
