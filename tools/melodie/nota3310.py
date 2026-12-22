"""Da una melodia qualsiasi (altezze MIDI + inizio/durata in battiti) al formato del Compositore del 3310.

Formato: "e6:8 d#6:4. -:16" = nota+ottava : frazione dell'intero, "." aggiunge meta', "-" e' la pausa.
Il 3310 ha tre ottave (5, 6, 7 nel nostro formato): la melodia si sposta di ottave intere per starci,
e le poche note che escono si ripiegano dentro.
"""
NOMI = ('c', 'c#', 'd', 'd#', 'e', 'f', 'f#', 'g', 'g#', 'a', 'a#', 'b')
LO, HI = 60 + 12, 60 + 12 * 4 - 1          # c5 .. b7 in MIDI (c5 del 3310 = MIDI 72)
# durate possibili in battiti (semiminima = 1): intero, meta', ... e le puntate
DURATE = sorted([(4 / d, '%d' % d) for d in (1, 2, 4, 8, 16, 32)] +
                [(6 / d, '%d.' % d) for d in (1, 2, 4, 8, 16, 32)], reverse=True)
SECONDI = 30


def _spezza(beats):
    """Una durata in battiti -> lista di durate del 3310 (la piu' lunga che ci sta, poi il resto)."""
    out = []
    while beats > 1 / 16 + 1e-6:
        for b, s in DURATE:
            if b <= beats + 1e-6:
                out.append(s)
                beats -= b
                break
        else:
            break              # resto piu' corto di un trentaduesimo: si arrotonda via
    return out


def _ottava(pitches):
    """Di quante ottave spostare la melodia perche' stia piu' possibile in c5..b7."""
    best, sh = -1, 0
    for k in range(-6, 7):
        n = sum(LO <= p + 12 * k <= HI for p in pitches)
        # a parita', preferisci la zona centrale (ottava 6): suona meglio sul cicalino
        score = n * 100 - abs(sorted(pitches)[len(pitches) // 2] + 12 * k - 84)
        if score > best:
            best, sh = score, k
    return sh


def converti(notes, bpm, secondi=SECONDI):
    """notes: lista di (midi, inizio_battiti, durata_battiti), monofonica. -> (stringa, bpm intero)."""
    notes = sorted((n for n in notes if n[2] > 0), key=lambda n: (n[1], -n[0]))
    # griglia di sedicesimi: i MIDI suonati a mano hanno inizi e durate imprecisi
    q = []
    for p, s, d in notes:
        s2 = round(s * 4) / 4
        if q and q[-1][1] == s2:
            continue                       # due note sullo stesso sedicesimo: resta la prima (la piu' acuta)
        q.append((p, s2, max(0.25, round(d * 4) / 4)))
    notes = q
    if not notes:
        return '', 0
    bpm = max(40, min(300, int(round(bpm))))
    t0 = notes[0][1]
    maxb = secondi * bpm / 60
    sh = _ottava([n[0] for n in notes])
    toks, t = [], t0
    for i, (p, s, d) in enumerate(notes):
        if s - t0 >= maxb:
            break
        # monofonica: una nota finisce dove comincia la successiva
        if i + 1 < len(notes):
            d = min(d, notes[i + 1][1] - s)
        if s > t + 1 / 16:
            toks += ['-:' + x for x in _spezza(s - t)]
        p += 12 * sh
        while p < LO:
            p += 12
        while p > HI:
            p -= 12
        nome = NOMI[p % 12] + str(p // 12 - 1)
        ds = _spezza(max(d, 1 / 8))
        toks += [nome + ':' + x for x in ds]
        t = max(t, s) + max(d, 1 / 8)
    return ' '.join(toks), bpm
