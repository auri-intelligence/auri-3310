"""Solo la fila dei piu' famosi: fama prima, consenso solo sui primi N (minuti invece di ore).
Uso: TITOLI_LAKH=.. BILLBOARD=.. ITALIA=.. python famosi_rapido.py OUT.json N file.jsonl..."""
import csv, json, math, os, sys
from collections import defaultdict, Counter
from archivio import artista_pulito, base_artista, base_titolo, bella, titolo_pulito, versione_strana, MANO, punteggio
from consenso import scegli

ITALIANI = ("Vasco Rossi, Laura Pausini, Eros Ramazzotti, Zucchero, Lucio Battisti, Lucio Dalla, Adriano Celentano, "
            "Mina, Domenico Modugno, Gianni Morandi, Claudio Baglioni, Ligabue, Luciano Ligabue, Jovanotti, Tiziano Ferro, "
            "Max Pezzali, 883, Renato Zero, Fabrizio De Andre, Francesco De Gregori, Antonello Venditti, Raf, Umberto Tozzi, "
            "Toto Cutugno, Al Bano, Ricchi e Poveri, Pooh, Nek, Elisa, Giorgia, Negramaro, Modà, Biagio Antonacci, "
            "Gigi D'Alessio, Marco Mengoni, Emma, Alessandra Amoroso, Annalisa, Mahmood, Blanco, Maneskin, Måneskin, "
            "Fedez, J-Ax, Articolo 31, Gabry Ponte, Eiffel 65, Gigi D'Agostino, Andrea Bocelli, Il Volo, Ultimo, Sfera Ebbasta, "
            "Ghali, Elodie, Angelina Mango, Geolier, Irama, Fiorella Mannoia, Franco Battiato, Edoardo Bennato, Rino Gaetano, "
            "Paolo Conte, Pino Daniele, Riccardo Cocciante, Patty Pravo, Ornella Vanoni, Loredana Berte, Gianna Nannini, "
            "Litfiba, Subsonica, Afterhours, Daniele Silvestri, Cesare Cremonini, Lunapop, Francesco Gabbani, Diodato, "
            "Fabri Fibra, Rovazzi, Fabio Rovazzi, Baby K, Takagi & Ketra, Thegiornalisti, Calcutta, Coez, Achille Lauro, "
            "Matia Bazar, Righeira, Sabrina Salerno, Gazebo, Spagna, Raffaella Carra, Mia Martini, Massimo Ranieri, "
            "Nicola Di Bari, Bobby Solo, Little Tony, Rita Pavone, Caterina Caselli, Gino Paoli, Luigi Tenco, Fred Buscaglione, "
            "Renato Carosone, Nada, Anna Oxa, Eros, Stadio, Pupo, Ivan Graziani, Alice, Mango, Paola e Chiara, Neffa, "
            "Carmen Consoli, Samuele Bersani, Fiorello, Alex Britti, Daniele Groff, Gemelli Diversi, Sottotono, Elio e le Storie Tese")
PAROLE_IT = set("il lo la gli le di che non per una amore cuore vita sei sono mi ti ci tu io noi voi come quando "
                "sempre ancora piu notte sole mare cielo bella bello te me ma del della dei nel nella sul solo "
                "tutto tutti questa questo cosa ho hai siamo voglio vorrei canzone estate domani ieri".split())
PAROLE_EN = set("the you love me my your is are i'm it baby don't of and to in on all be".split())


def main(out, n, *files):
    tl = json.load(open(os.environ['TITOLI_LAKH'], encoding='utf-8'))
    g = defaultdict(list)
    for f in files:
        for l in open(f, encoding='utf-8'):
            x = json.loads(l)
            if not x.get('note') or not x.get('titolo'):
                continue
            if x['fonte'] == 'hooktheory' and x.get('sezione') != 'chorus':
                continue
            if x['fonte'] == 'lakh':
                t = tl.get(x['id'][4:])
                if not t:
                    continue
                x['artista'], x['titolo'] = t[0], t[1]
            k = (base_artista(x.get('artista', '')), base_titolo(x['titolo']))
            if k[1]:
                g[k].append(x)
    punti = defaultdict(float)
    for r in csv.DictReader(open(os.environ['BILLBOARD'], encoding='utf-8')):
        punti[(base_artista(r['performer']), base_titolo(r['title']))] += 101 - int(r['current_week'])
    italia = defaultdict(int)
    artisti_it = set()
    for a, t, w in json.load(open(os.environ['ITALIA'], encoding='utf-8')):
        italia[(base_artista(a), base_titolo(t))] += w
        artisti_it.add(base_artista(a))
    for a in ITALIANI.split(','):
        artisti_it.add(base_artista(a.strip()))

    def italiano(k):
        w = set(k[1].split())
        return k[0] in artisti_it or len(w & PAROLE_IT) >= 1 and not (w & PAROLE_EN)

    def fama(k):
        # 1) numeri uno in Italia, per settimane in vetta; 2) brani italiani per diffusione; 3) il resto in fondo
        if k in italia:
            return (2, italia[k], len(g[k]))
        if italiano(k):
            return (1, math.log1p(punti.get(k, 0)) + 1.5 * math.log1p(len(g[k])), 0)
        return (0, math.log1p(punti.get(k, 0)) + 1.5 * math.log1p(len(g[k])), 0)
    ordine = sorted(g, key=lambda k: fama(k), reverse=True)
    print('numeri uno in Italia trovati in archivio:', sum(k in italia for k in g),
          '| brani italiani:', sum(italiano(k) for k in g))
    L = []
    for k in ordine:
        xs = g[k]
        mano = [x for x in xs if punteggio(x)[0] == 2]
        if mano:
            x, c = mano[0], 1.0
        else:
            note, x, sost = scegli(xs)
            c = max(float(x.get('fiducia') or 0), min(1.0, sost))
            x = dict(x, note=note)
        tt = Counter(titolo_pulito(y['titolo']) for y in xs if not versione_strana(y['titolo'])) or \
            Counter(titolo_pulito(y['titolo']) for y in xs)
        L.append({'i': x.get('id'), 'a': bella(artista_pulito(x.get('artista', ''))), 't': bella(tt.most_common(1)[0][0]),
                  'n': x['note'], 'b': x['bpm'], 'f': x['fonte'], 'v': len(xs), 'p': int(punti.get(k, 0)), 'c': round(c, 2)})
        if len(L) >= int(n):
            break
    json.dump(L, open(out, 'w', encoding='utf-8'), ensure_ascii=False)
    print(len(L), [y['a'] + ' - ' + y['t'] for y in L[:20]])

if __name__ == '__main__':
    main(*sys.argv[1:])
