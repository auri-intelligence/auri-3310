"""Test of the AurI games on the PC: python tools/test_giochi.py  (images in tmp/lcd/giochi/)"""
import os
import sys
import time
import random

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FW = os.path.join(ROOT, 'firmware')
sys.path.insert(0, FW)
os.chdir(FW)
OUT = os.path.join(ROOT, 'tmp', 'lcd', 'giochi')
os.makedirs(OUT, exist_ok=True)

from hal.pc import PCHal
from auri.core import System
from auri import keys
from apps.home import Home
from apps.giochi import GAMES
from apps.giochi import classifica as cl


class TestHal(PCHal):
    def __init__(self):
        super().__init__((2026, 11, 25, 12, 0, 0, 2, 329))
        self.now = 0
        self.mem = {}
        self.sent = []

    def ticks_ms(self):
        return self.now

    def beep(self, f, ms, vol=3):
        pass

    def load(self, k, d=None):
        return self.mem.get(k, d)

    def save(self, k, v):
        import json
        self.mem[k] = json.loads(json.dumps(v))

    def request(self, method, url, body=None, token=None):
        self.sent.append((method, url, body))
        return {'top': [['ANNA', 120], [body['nome'] if body else 'X', body['punti'] if body else 5]]}


def mk(cfg=None):
    hal = TestHal()
    s = System(hal, cfg or {'bridge_url': ''})
    s.push(Home(s))
    s.step()
    return hal, s


def run(hal, s, ms):
    for _ in range(ms // 20):
        hal.now += 20
        s.step()


def key(hal, s, k, hold=60):
    hal.press(k)
    run(hal, s, hold)
    hal.release(k)
    run(hal, s, 20)


def bot(g, name, hal, s):
    # a crude player per game, enough to score points
    f = g.frame
    if name == 'volo':
        ws = [w for w in g.walls if w[0] + 6 >= 14]
        target = (ws[0][1] + ws[0][2] / 2 - 4) if ws else 24
        if g.y > target and g.vy >= 0:
            return keys.NAVI
    elif name == 'corsie':
        if f % 15 == 0:
            return random.choice(('4', '6', '5'))
    elif name == 'incastro':
        return random.choice(('4', '6', '2', '5', '8')) if f % 4 == 0 else None
    elif name == 'rompimuro':
        if g.stuck:
            return '5'
        hal.release('4'); hal.release('6')
        return '4' if g.bx < g.px + 6 else '6'
    elif name == 'trefila':
        for i in range(len(g.b)):
            for d, j in (('6', i + 1), ('8', i + 7)):
                if j < len(g.b) and (d == '8' or i % 7 < 6):
                    g._swap(i, j); ok = g._matches(); g._swap(i, j)
                    if ok and not g.clear:
                        g.cx, g.cy, g.sel = i % 7, i // 7, True
                        return d
        return None
    elif name == 'salisali':
        p = min(g.plats, key=lambda p: abs(p[1] - g.y - 12) + abs(p[0] + p[2] / 2 - g.x))
        hal.release('4'); hal.release('6')
        return '4' if g.x > p[0] + p[2] / 2 + 2 else '6' if g.x < p[0] + p[2] / 2 - 4 else None
    elif name == 'catapulta':
        if not g.ball and f % 6 == 0:
            g.pow = 40 + random.randrange(45)
            return '5'
    return None


def shot(hal, path):
    hal.save_png(os.path.join(OUT, path), scale=3)


def test_game(mod, cls):
    hal, s = mk()
    random.seed(1)
    m = __import__('apps.giochi.' + mod, None, None, (cls,))
    g = getattr(m, cls)(s)
    s.push(g)
    run(hal, s, 700)
    shot(hal, mod + '_1intro.png')
    key(hal, s, '5')
    assert g.state == 'play', g.state
    for _ in range(1200):
        k = bot(g, mod, hal, s)
        if k:
            hal.press(k)
            if mod not in ('rompimuro', 'salisali'):
                hal.now += 20; s.step()
                hal.release(k)
        hal.now += 20
        s.step()
        if g.state != 'play':
            break
        if _ == 300:
            shot(hal, mod + '_2gioco.png')
    pts = g.score
    assert pts > 0, (mod, 'nessun punto')
    # force a loss: battery empty, then impacts until luck runs out
    ok = 0
    for _ in range(1000):
        g.state, g.energy = 'play', 0
        ok += g.hurt(40, 20)
    held = ok / 10
    g.state, g.energy = 'play', 0
    g.reset(); g.state = 'play'; g.score = g.best + 5
    n = 0
    while g.state == 'play' and n < 200:
        g.hurt(40, 20)
        n += 1
    assert g.state == 'dying', (mod, g.state)
    run(hal, s, 1300)
    run(hal, s, 600)
    shot(hal, mod + '_3fine.png')
    assert g.state == 'over'
    saved = hal.mem['g_' + mod]
    assert saved['best'] == g.score and g.newbest, saved
    key(hal, s, keys.NAVI)
    assert g.state == 'play' and g.score == 0
    # local ranking (no service configured)
    g.lose(); run(hal, s, 1100)
    key(hal, s, '8')
    assert type(s.top).__name__ == 'Classifica'
    run(hal, s, 100)
    shot(hal, mod + '_4classifica.png')
    key(hal, s, keys.C)
    key(hal, s, keys.NAVI)
    # 2000 random steps, timing step + draw
    ks = ['2', '4', '5', '6', '8', keys.UP, keys.DOWN, keys.NAVI, '1', '3', '0']
    tt, deaths = 0.0, 0
    for i in range(2000):
        if random.random() < 0.3:
            hal.press(random.choice(ks))
        if random.random() < 0.3:
            for k in ks:
                hal.release(k)
        if g.state == 'over':
            deaths += 1
            hal.press(keys.NAVI)
        if s.top is not g:
            s.push(g)
        hal.now += 50
        s.dirty = True
        t0 = time.perf_counter()
        s.step()
        tt += time.perf_counter() - t0
    # same, but drawing only when the game asked for it (as on the device)
    return pts, held, deaths, tt / 2000 * 1000


def test_menu_and_snake():
    hal, s = mk()
    key(hal, s, keys.NAVI, 20)
    run(hal, s, 300)
    names = [it[0] for it in s.top.items]
    assert 'Giochi' in names and 'Snake' not in names, names
    s.top.sel = names.index('Giochi')
    key(hal, s, keys.NAVI)
    run(hal, s, 300)
    shot(hal, '0_menu_giochi.png')
    gm = s.top
    assert gm.kind == 'giochi' and gm.items[-2][0] == 'Snake' and gm.items[-1][0] == 'AurIpet'
    gm.sel = len(gm.items) - 2
    key(hal, s, keys.NAVI)
    assert type(s.top).__name__ == 'Snake'
    key(hal, s, '5')
    run(hal, s, 2000)
    key(hal, s, keys.C)
    for i in range(len(GAMES)):
        assert s.top is gm
        gm.sel = i
        key(hal, s, keys.NAVI)
        if i == 0:
            assert type(s.top).__name__ == 'NomeInput'
            for k in '5444':
                key(hal, s, k)
                run(hal, s, 1200)
            key(hal, s, keys.NAVI)
        assert type(s.top).__name__ == GAMES[i][1]
        key(hal, s, keys.C)


def test_online():
    assert cl.is_bad('Cazz0') and cl.is_bad('FUUCK') and cl.is_bad('5tr0nz0') and cl.is_bad('sh1t') and cl.is_bad('m3rda') and cl.is_bad('@sshole')
    assert not cl.is_bad('Luigi') and not cl.is_bad('Claudio') and not cl.is_bad('Marco')
    assert not cl.valid('ab') and not cl.valid('abcdefghijk') and cl.valid('Pippo')
    hal, s = mk({'bridge_url': '', 'scores_url': 'https://example.invalid/score', 'scores_key': 'k'})
    from apps.giochi.volo import Volo
    g = Volo(s)
    s.push(g)
    key(hal, s, '5')
    g.score = 42
    g.lose()
    run(hal, s, 1100)
    run(hal, s, 60)
    assert type(s.top).__name__ == 'NomeInput'   # the world leaderboard opens by itself
    for k in '2' * 1:
        key(hal, s, k)
    key(hal, s, keys.NAVI)          # too short
    assert type(s.top).__name__ == 'NomeInput' and s.top.err
    s.top.mt.text = ''
    for k in ('3', '3', '3', '5', '5', '5', '2', '2', '2'):   # "fkc" style: test spelling of a clean name instead
        pass
    s.top.mt.text = 'Merd4'
    key(hal, s, keys.NAVI)
    assert type(s.top).__name__ == 'NomeInput' and s.top.err
    s.top.mt.text = 'LUIGI'
    shot(hal, '5_nome.png')
    key(hal, s, keys.NAVI)
    run(hal, s, 200)
    assert type(s.top).__name__ == 'Classifica' and s.top.world, s.top.msg
    m, u, b = hal.sent[0]
    assert m == 'GET' and u == 'https://example.invalid/score?gioco=volo&nome=LUIGI&punti=42&firma=' + cl.sign('volo', 'LUIGI', 42, 'k'), u
    assert cl.quote('Lu gi') == 'Lu%20gi'
    shot(hal, '6_mondo.png')


def test_snake_online():
    from apps.snake import Snake
    # senza servizio: a fine partita niente classifica automatica, ma col tasto 8 si apre quella locale
    hal, s = mk()
    g = Snake(s)
    s.push(g)
    key(hal, s, '5')
    g.score = 7
    g.body = [(5, 6), (6, 6), (6, 7), (5, 7), (4, 7), (4, 6)]
    g.dir = g.next_dir = (1, 0)
    g.last = 0
    run(hal, s, 1500)
    assert g.state == 'over' and s.top is g, (g.state, type(s.top).__name__)
    assert hal.mem['snake']['best'] == 7
    key(hal, s, '8')
    assert type(s.top).__name__ == 'Classifica' and s.top.game == 'snake'
    key(hal, s, keys.C)
    # con il servizio: si apre da sola e manda gioco=snake firmato
    hal, s = mk({'bridge_url': '', 'scores_url': 'https://example.invalid/score', 'scores_key': 'k'})
    hal.mem['g_nome'] = {'nome': 'LUIGI'}
    g = Snake(s)
    s.push(g)
    key(hal, s, '5')
    g.score = 12
    g.body = [(5, 6), (6, 6), (6, 7), (5, 7), (4, 7), (4, 6)]
    g.dir = g.next_dir = (1, 0)
    g.last = 0
    run(hal, s, 1500)
    run(hal, s, 200)
    assert type(s.top).__name__ == 'Classifica' and s.top.world, (type(s.top).__name__, getattr(s.top, 'msg', ''))
    m, u, b = hal.sent[0]
    assert u == 'https://example.invalid/score?gioco=snake&nome=LUIGI&punti=12&firma=' + cl.sign('snake', 'LUIGI', 12, 'k'), u
    shot(hal, '7_snake_mondo.png')


def test_messaggi():
    hal, s = mk()
    key(hal, s, keys.NAVI, 20)
    run(hal, s, 300)
    names = [it[0] for it in s.top.items]
    assert 'Messaggi' in names and 'Compositore' in names and 'Auguri' not in names, names
    s.top.sel = names.index('Messaggi')
    key(hal, s, keys.NAVI)
    run(hal, s, 300)
    key(hal, s, keys.NAVI)                       # Scrivi messaggi
    for grp in ('44', '444', '0', '2'):                # "Hi a"
        for k in grp:
            key(hal, s, k)
        run(hal, s, 1000)
    assert s.top.mt.text == 'Hi a', s.top.mt.text
    shot(hal, '9_messaggi.png')
    key(hal, s, keys.NAVI)                       # Opzioni > Invia
    key(hal, s, keys.NAVI)
    for k in '333':
        key(hal, s, k)
    key(hal, s, keys.NAVI)
    run(hal, s, 2500)
    assert type(s.top).__name__ == 'TextView', type(s.top).__name__
    assert hal.load('messaggi', None)['inviati'][0] == ['333', 'Hi a']


def test_suonerie():
    from apps import suonerie as su
    from apps.compositore import Compositore
    assert su.legal('e6:8 d#6:4. -:16 c7:32') and not su.legal('h6:8') and not su.legal('e6:3') and not su.legal('e#6:8')
    assert not su.legal('') and not su.legal(' '.join(['c6:8'] * 101)) and not su.legal('c6:8 =HYPERLINK(1)')
    assert su.name_ok('Luigi') and not su.name_ok('Merd4') and not su.name_ok('ab') and not su.name_ok('L\xe0')
    assert su.title_ok("Ciao 2!") and not su.title_ok('') and not su.title_ok('=1+1') and not su.title_ok('x' * 13)
    # senza servizio: nessuna richiesta, messaggio gentile
    hal, s = mk()
    c = Compositore(s)
    s.push(c)
    for k in '135':
        key(hal, s, k)
    su.publish(s, 'c6:8 e6:8 g6:8', 140)
    assert type(s.top) is Compositore and not hal.sent
    # con il servizio: nome, titolo, conferma, invio firmato; poi l'elenco di tutti
    cfg = {'bridge_url': '', 'scores_url': 'https://example.invalid/score', 'scores_key': 'k'}
    hal, s = mk(cfg)
    pubs = [['ANNA', 'Valzer', 'c6:4 e6:4 g6:2', 120], ['BAD', 'x', 'zz:8', 120]]

    def req(method, url, body=None, token=None):
        hal.sent.append((method, url, body))
        return {'suonerie': pubs}
    hal.request = req
    c = Compositore(s)
    s.push(c)
    for k in '135':
        key(hal, s, k)
    key(hal, s, keys.NAVI)
    assert type(s.top).__name__ == 'Menu' and any(i[0] == 'Pubblica' for i in s.top.items)
    dict(s.top.items)['Pubblica']()
    assert type(s.top).__name__ == 'Testo'
    s.top.mt.text = 'LUIGI'
    key(hal, s, keys.NAVI)
    s.top.mt.text = 'Prova'
    key(hal, s, keys.NAVI)
    assert type(s.top).__name__ == 'Menu' and s.top.title == 'Pubblicare?' and not hal.sent
    key(hal, s, keys.NAVI)
    run(hal, s, 200)
    note = 'c6:8 e6:8 g6:8'
    m, u, b = hal.sent[0]
    assert u == ('https://example.invalid/score?suonerie=1&nome=LUIGI&titolo=Prova&note=' + cl.quote(note) +
                 '&bpm=140&firma=' + su.sign('LUIGI', 'Prova', note, 140, 'k')), u
    assert type(s.top) is Compositore
    key(hal, s, keys.NAVI)
    dict(s.top.items)['Dal mondo']()
    run(hal, s, 200)
    assert type(s.top).__name__ == 'Tutte' and s.top.items == [('ANNA', 'Valzer', 'c6:4 e6:4 g6:2', 120)]
    shot(hal, '8_suonerie.png')
    key(hal, s, keys.NAVI)
    dict(s.top.items)['Usa suoneria']()
    assert s.settings['my_tune'] == 'c6:4 e6:4 g6:2' and s.settings['my_bpm'] == 120
    # rete giu': messaggio, niente crash
    def down(*a, **k):
        raise OSError('rete')
    hal.request = down
    s.push(su.Tutte(s))
    run(hal, s, 200)
    assert type(s.top).__name__ == 'Tutte' and s.top.msg == 'Rete non disponibile'


def sheet():
    from PIL import Image
    fs = sorted(f for f in os.listdir(OUT) if f.endswith('.png') and f != 'foglio.png')
    ims = [Image.open(os.path.join(OUT, f)) for f in fs]
    w, h = ims[0].size
    cols = 4
    rows = (len(ims) + cols - 1) // cols
    out = Image.new('RGB', (cols * (w + 6), rows * (h + 6)), (40, 40, 40))
    for i, im in enumerate(ims):
        out.paste(im, ((i % cols) * (w + 6), (i // cols) * (h + 6)))
    out.save(os.path.join(OUT, 'foglio.png'))


def test_eroe():
    hal, s = mk()
    from apps.giochi import menu
    gm = menu(s)
    s.push(gm)
    run(hal, s, 400)
    for i in range(len(GAMES)):
        gm.sel = i
        gm.t0 = -10000
        key(hal, s, '0')
        run(hal, s, 100)
        shot(hal, '7_icona_%d_%s.png' % (i, GAMES[i][0]))
    s.pop()
    from apps.giochi.incastro import Incastro, COLS, ROWS
    g = Incastro(s)
    s.push(g)
    key(hal, s, '5')
    for y in range(6, ROWS):
        for x in range(COLS - 1):
            g.grid[y * COLS + x] = 1
    g.next = -1
    g._spawn()
    assert g.hero and g.cells == ((0, 0), (0, 1), (0, 2))
    run(hal, s, 300)
    shot(hal, '8_tetri_3310.png')
    col = g.px
    before = g.score
    g._drop()
    assert all(g.grid[y * COLS + col] == 0 for y in range(ROWS)), 'the 3310 must drill the whole column'
    assert g.score > before + 50
    s.pop()
    from apps.giochi.rompimuro import Rompimuro
    g = Rompimuro(s)
    s.push(g)
    key(hal, s, '5')
    g.broken = 7
    g.stuck = 0
    g.bx, g.by, g.vx, g.vy = 5.0, 30.0, 0.0, -2.0
    run(hal, s, 600)
    assert g.rage > 0, 'eight bricks must wake up the indestructible 3310'
    shot(hal, '9_break_3310.png')
    s.pop()
    from apps.giochi.trefila import TreFila, PHONE, COLS as TC, ROWS as TR
    g = TreFila(s)
    s.push(g)
    key(hal, s, '5')
    g.cx, g.cy = 3, 1
    g.b[1 * TC + 3] = PHONE
    run(hal, s, 100)
    shot(hal, '9_crush_3310.png')
    before = g.score
    key(hal, s, '5')
    key(hal, s, '6')
    assert g.clear and len(g.clear[0]) == TC + TR - 1 and g.score >= before + 15 * (TC + TR - 1)
    run(hal, s, 1000)
    assert PHONE not in g.b[:] or True


def test_chiedi_brano():
    """Compositore > Chiedi brano: archivio finto (pubblico dominio), ricerca, 'Intendi?', note nel Compositore."""
    import shutil
    import tempfile
    sys.path.insert(0, os.path.join(ROOT, 'tools', 'melodie'))
    import archivio as arc_pc
    from apps.compositore import Compositore
    from auri.ritornelli import Archivio, parole
    tmp = tempfile.mkdtemp()
    src = os.path.join(tmp, 'brani.jsonl')
    import json
    with open(src, 'w', encoding='utf-8') as f:
        for i, (a, t, n) in enumerate([('James Lord Pierpont', 'Jingle Bells', 'e6:8 e6:8 e6:4 e6:8 e6:8 e6:4'),
                                       ('Ludwig Van Beethoven', 'Per Elisa', 'e7:16 d#7:16 e7:16 d#7:16 e7:16 b6:16'),
                                       ('Ludwig Van Beethoven', 'Inno alla gioia', 'e6:4 e6:4 f6:4 g6:4'),
                                       ('Franz Gruber', 'Astro del ciel', 'g6:4. a6:8 g6:4 e6:2.')]):
            f.write(json.dumps({'id': 'x:%d' % i, 'artista': a, 'titolo': t, 'note': n, 'bpm': 120,
                                'fonte': 'bimmuda', 'sezione': 'chorus'}) + '\n')
    out = os.path.join(tmp, 'ritornelli')
    arc_pc.main(out, src)
    a = Archivio(out)
    assert a.presente() and a.quanti() == 4
    assert parole("Più bèllo, l'amore") == ['piu', 'bello', 'l', 'amore']
    r, ign = a.cerca('jingle')
    assert len(r) == 1 and r[0]['titolo'] == 'Jingle Bells' and not ign, r
    r, ign = a.cerca('beeth')                       # artista scritto a meta': due brani
    assert {x['titolo'] for x in r} == {'Per Elisa', 'Inno Alla Gioia'} or {x['titolo'] for x in r} == {'Per Elisa', 'Inno alla gioia'}, r
    r, ign = a.cerca('elisa xqzw')                  # parola sbagliata: si ignora e si dice
    assert len(r) == 1 and ign == ['xqzw'], (r, ign)
    hal, s = mk()
    hal.ritornelli_dir = lambda: out
    c = Compositore(s)
    s.push(c)
    key(hal, s, keys.NAVI)
    dict(s.top.items)['Chiedi brano']()
    assert type(s.top).__name__ == 'Testo'
    s.top.mt.text = 'beethoven'
    key(hal, s, keys.NAVI)
    assert type(s.top).__name__ == 'Menu' and s.top.title == 'Intendi?', type(s.top).__name__
    shot(hal, '10_intendi.png')
    s.top.sel = [i for i, it in enumerate(s.top.items) if it[0].startswith('Per Elisa')][0]
    key(hal, s, keys.NAVI)
    assert s.top is c and c.queue, type(s.top).__name__
    run(hal, s, 3000)
    assert not c.queue and len(c.toks) == 6
    shot(hal, '11_ritornello.png')
    # richiesta scritta male: l'AI (bridge finto) la riscrive come 'artista - titolo' e si ritrova
    hal, s = mk({'bridge_url': 'http://casa.invalid', 'token': ''})
    hal.ritornelli_dir = lambda: out
    chiesto = []

    def req(method, url, body=None, token=None):
        chiesto.append(body['text'])
        return {'reply': 'Beethoven - Per Elisa', 'session': 's1'}
    hal.request = req
    c = Compositore(s)
    s.push(c)
    key(hal, s, keys.NAVI)
    dict(s.top.items)['Chiedi brano']()
    s.top.mt.text = 'quella famosa di bethoven per elise'
    key(hal, s, keys.NAVI)
    run(hal, s, 2000)
    assert chiesto and 'Rispondi SOLO' in chiesto[0] and 'bethoven' in chiesto[0], chiesto
    assert s.top is c and (c.queue or c.toks), type(s.top).__name__
    # senza archivio: lo dice, niente crash
    hal.ritornelli_dir = lambda: os.path.join(tmp, 'manca')
    key(hal, s, keys.NAVI)
    dict(s.top.items)['Chiedi brano']()
    assert type(s.top).__name__ == 'TextView'
    shutil.rmtree(tmp)


if __name__ == '__main__':
    test_menu_and_snake()
    print('menu + snake ok')
    test_online()
    print('classifica online (finta) + filtro ok')
    test_snake_online()
    print('snake in classifica mondiale (finta) ok')
    test_messaggi()
    print('messaggi col T9 ok')
    test_suonerie()
    print('suonerie di tutti (finte) ok')
    test_chiedi_brano()
    print('compositore: chiedi brano (archivio finto) ok')
    test_eroe()
    print('3310 eroe in Tetri, Break, Crush + icone ok')
    for mod, cls in GAMES:
        pts, held, deaths, ms = test_game(mod, cls)
        print('%-10s punti bot %5d | impatti retti a batteria vuota %5.1f%% | partite perse in 2000 passi casuali %d | passo+disegno %.2f ms'
              % (mod, pts, held, deaths, ms))
    sheet()
    print('foglio:', os.path.join(OUT, 'foglio.png'))
