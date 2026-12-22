"""Archivio dei ritornelli: si scrive un titolo (o un pezzo di titolo, o l'artista) e torna il ritornello.

L'archivio lo prepara il PC (tools/melodie/archivio.py) e sta sulla microSD in /sd/auri/ritornelli:
  idx/PP.tsv      parola \t id,id,...     (PP = prime due lettere)
  dati/NNN.tsv    artista \t titolo \t bpm \t note \t fonte \t fiducia     (1000 brani per file)
Si leggono solo i file che servono: va bene anche con la poca RAM dell'ESP32.
Nel simulatore pubblico l'archivio non c'e' (sono melodie coperte da diritti): l'app lo dice.
"""
ACCENTI = {'à': 'a', 'á': 'a', 'â': 'a', 'ä': 'a', 'ã': 'a', 'å': 'a', 'è': 'e', 'é': 'e', 'ê': 'e', 'ë': 'e',
           'ì': 'i', 'í': 'i', 'î': 'i', 'ï': 'i', 'ò': 'o', 'ó': 'o', 'ô': 'o', 'ö': 'o', 'õ': 'o',
           'ù': 'u', 'ú': 'u', 'û': 'u', 'ü': 'u', 'ñ': 'n', 'ç': 'c', 'ß': 'ss'}
VUOTE = ('the', 'a', 'an', 'of', 'and', 'il', 'lo', 'la', 'i', 'gli', 'le', 'un', 'una', 'di', 'da', 'in',
         'con', 'per', 'e', 'o', 'feat', 'ft', 'featuring', 'vs')
MAX_RIS = 9


def parole(s):
    out, w = [], ''
    for c in s.lower():
        c = ACCENTI.get(c, c)
        if ('a' <= c <= 'z') or ('0' <= c <= '9'):
            w += c
        else:
            if w:
                out.append(w)
            w = ''
    if w:
        out.append(w)
    return out


class Archivio:
    def __init__(self, cartella):
        self.dir = cartella
        self._cache_idx = {}

    def presente(self):
        try:
            open(self.dir + '/info.txt').close()
            return True
        except OSError:
            return False

    def quanti(self):
        try:
            with open(self.dir + '/info.txt') as f:
                for l in f:
                    if l.startswith('brani '):
                        return int(l.split()[1])
        except (OSError, ValueError):
            pass
        return 0

    def _ids(self, w):
        """Id dei brani con una parola che COMINCIA per w (si puo' scrivere a meta')."""
        p = w[:2]
        if len(p) < 2:
            return set()
        out = set()
        try:
            with open(self.dir + '/idx/' + p + '.tsv') as f:
                for l in f:
                    if l.startswith(w):
                        k, ids = l.rstrip('\n').split('\t')
                        if k == w or len(w) >= 3:          # 2 lettere: solo la parola esatta
                            for x in ids.split(','):
                                out.add(int(x))
                    elif l[:len(w)] > w:
                        break                              # il file e' in ordine alfabetico
        except OSError:
            pass
        return out

    def riga(self, i):
        try:
            with open(self.dir + '/dati/%03d.tsv' % (i // 1000)) as f:
                for n, l in enumerate(f):
                    if n == i % 1000:
                        a, t, bpm, note, fonte, fid = l.rstrip('\n').split('\t')
                        return {'id': i, 'artista': a, 'titolo': t, 'bpm': int(bpm), 'note': note,
                                'fonte': fonte, 'fiducia': float(fid)}
        except (OSError, ValueError):
            pass
        return None

    def cerca(self, testo):
        """-> (risultati, parole_ignorate). Tutte le parole devono esserci; se una non c'e' si lascia fuori
        e si dice quale (e' quasi sempre un errore di battitura)."""
        ws = [w for w in parole(testo) if w not in VUOTE] or parole(testo)
        if not ws:
            return [], []
        gruppi = [(w, self._ids(w)) for w in ws]
        trovate = [g for g in gruppi if g[1]]
        ignorate = [w for w, ids in gruppi if not ids]
        if not trovate:
            return [], ignorate
        trovate.sort(key=lambda g: len(g[1]))
        ids = set(trovate[0][1])
        for _w, s in trovate[1:]:
            ids &= s
        ids = sorted(ids)[:200]
        ris = [r for r in (self.riga(i) for i in ids[:60]) if r]
        q = ' '.join(ws)

        def voto(r):
            t = ' '.join(parole(r['titolo']))
            a = ' '.join(parole(r['artista']))
            v = 0
            if t == q:
                v += 50                               # titolo esatto
            elif t.startswith(q):
                v += 20
            if all(w in t.split() for w in ws):
                v += 10                               # tutte le parole nel titolo
            if any(w in a.split() for w in ws):
                v += 5
            return v + 10 * r['fiducia']
        ris.sort(key=voto, reverse=True)
        return ris[:MAX_RIS], ignorate
