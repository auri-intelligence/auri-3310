"""Suonerie di tutti: le suonerie del Compositore pubblicate online e ascoltabili da chiunque.

Stesso servizio e stesse regole della classifica mondiale dei giochi (apps/giochi/classifica.py): una sola
GET semplice verso scores_url (niente preflight CORS, che Apps Script non sa gestire), firma FNV-1a con
scores_key, nome e titolo filtrati contro le parolacce. Pubblicare e' sempre una scelta: nulla parte da solo.

  elenco:    GET scores_url?suonerie=1                         -> {"suonerie": [[nome, titolo, note, bpm], ...]}
  pubblica:  GET scores_url?suonerie=1&nome=..&titolo=..&note=..&bpm=..&firma=..   (stessa risposta)
"""
from auri import keys
from auri.ui import App, Menu, header, softkey, snake_load
from auri.net import Richiesta
from auri.gfx import W
from auri.t9 import MultiTap
from apps.giochi.classifica import is_bad, quote, player_name

MAX_NOTE = 100            # note per suoneria (il 3310 ne teneva una cinquantina)
MAX_TITOLO = 12
NOTE_OK = ('c', 'c#', 'd', 'd#', 'e', 'f', 'f#', 'g', 'g#', 'a', 'a#', 'b')
DUR_OK = ('1', '2', '4', '8', '16', '32')


def legal(note):
    """Solo notazione del Compositore ('e6:8 d#6:4. -:8'), al massimo MAX_NOTE note: il server ripete il controllo."""
    toks = note.split()
    if not toks or len(toks) > MAX_NOTE:
        return False
    for tok in toks:
        if tok.count(':') != 1:
            return False
        n, d = tok.split(':')
        if d.endswith('.'):
            d = d[:-1]
        if d not in DUR_OK:
            return False
        if n != '-' and not (n[:-1] in NOTE_OK and n[-1:] in '4567' and len(n) > 1):
            return False
    return True


def name_ok(s):
    s = s.strip()
    return 3 <= len(s) <= 10 and _ok(s, ' ._-') and not is_bad(s)


def title_ok(s):
    s = s.strip()
    return 1 <= len(s) <= MAX_TITOLO and _ok(s, " .,!?'_-") and not is_bad(s)


def _ok(s, extra):
    if not s or not (('a' <= s[0].lower() <= 'z') or s[0].isdigit()):
        return False
    for c in s:
        if not (c in extra or 'a' <= c.lower() <= 'z' or c.isdigit()):
            return False
    return True


def sign(nome, titolo, note, bpm, key):
    # FNV-1a come la classifica: ferma solo chi scrive l'indirizzo a mano, il server valida comunque
    h = 2166136261
    for ch in 'suoneria|%s|%s|%s|%d|%s' % (nome, titolo, note, bpm, key):
        h = ((h ^ ord(ch)) * 16777619) & 0xFFFFFFFF
    return '%08x' % h


def url(sys, pub=None):
    base = sys.config.get('scores_url', '')
    q = 'suonerie=1'
    if pub:
        nome, titolo, note, bpm = pub
        q += '&nome=%s&titolo=%s&note=%s&bpm=%d&firma=%s' % (
            quote(nome), quote(titolo), quote(note), bpm, sign(nome, titolo, note, bpm, sys.config.get('scores_key', '')))
    return base + ('&' if '?' in base else '?') + q


def rows(dati):
    out = []
    for r in (dati.get('suonerie') or []) if isinstance(dati, dict) else []:
        try:
            nome, titolo, note, bpm = str(r[0])[:10], str(r[1])[:MAX_TITOLO], str(r[2]), int(r[3])
        except Exception:
            continue
        if legal(note) and 40 <= bpm <= 300:
            out.append((nome, titolo, note, bpm))
    return out


class Testo(App):
    """Una riga di testo T9 (nome o titolo), come il nome della classifica."""

    def __init__(self, sys, title, text, maxlen, hint, check, done):
        super().__init__(sys)
        self.title, self.maxlen, self.hint, self.check, self.done = title, maxlen, hint, check, done
        self.mt = MultiTap(text)
        self.err = ''

    def on_key(self, k):
        now = self.sys.hal.ticks_ms()
        if k == keys.NAVI:
            s = self.mt.text.strip()
            if self.check(s):
                self.sys.pop()
                self.done(s)
            else:
                self.err = 'Non va bene' if s else self.hint
            return
        if k == keys.C and not self.mt.text:
            self.sys.pop()
            return
        if len(self.mt.text) >= self.maxlen and k in '0123456789' and not self.mt.pending(now):
            return
        self.err = ''
        self.mt.key(k, now)

    def on_long(self, k):
        if not self.mt.long(k):
            super().on_long(k)

    def tick(self, now):
        return True

    def draw(self, g):
        header(g, self.title)
        g.rect(0, 13, W, 11)
        txt = self.mt.text[-13:]
        g.text(txt, 2, 15)
        if (self.sys.hal.ticks_ms() // 400) % 2:
            g.vline(2 + 6 * len(txt), 14, 9)
        g.text_center(self.err or self.hint, 27)
        softkey(g, 'OK')


class Rete(App):
    """Aspetta la risposta con lo snake che gira; C esce (il risultato si perde)."""

    def __init__(self, sys, title, link, label, done):
        super().__init__(sys)
        self.title, self.label, self.done = title, label, done
        self.req = Richiesta(sys.hal, 'GET', link) if sys.config.get('scores_url') else None

    def tick(self, now):
        if self.req is None:
            self.sys.pop()
            self.done(None, 'Servizio non attivo')
            return True
        if self.req.poll():
            r, self.req = self.req, None
            self.sys.pop()
            ok = isinstance(r.dati, dict) and not r.errore and not r.dati.get('errore')
            self.done(r.dati if ok else None, '' if ok else ('Rete non disponibile' if r.errore else 'Non accettata'))
        return True

    def on_key(self, k):
        if k == keys.C:
            self.req = None
            self.done = lambda d, e: None
            self.sys.pop()

    def draw(self, g):
        header(g, self.title)
        snake_load(g, self.sys.hal.ticks_ms(), 25, self.label)


def publish(sys, note, bpm):
    """Pubblica: nome -> titolo -> conferma -> invio. Mai automatico."""
    if not legal(note):
        sys.toast('Suoneria vuota' if not note.split() else 'Troppo lunga')
        return
    if not sys.config.get('scores_url'):
        sys.toast('Servizio non attivo')
        return

    def sent(dati, err):
        if err:
            sys.toast(err)
        else:
            sys.toast('Pubblicata!')
            sys.track('suonerie/pubblicata')

    def confirm(nome, titolo):
        def yes():
            sys.pop()
            sys.push(Rete(sys, 'Pubblica', url(sys, (nome, titolo, note, bpm)), 'Invio...', sent))
        sys.push(Menu(sys, 'Pubblicare?', [('Si, pubblica', yes), ('No', sys.pop)]))

    def got_name(nome):
        sys.hal.save('g_nome', {'nome': nome})
        sys.push(Testo(sys, 'Titolo', '', MAX_TITOLO, '1-12 lettere', title_ok, lambda tt: confirm(nome, tt)))

    sys.push(Testo(sys, 'Il tuo nome', player_name(sys), 10, 'da 3 a 10', name_ok, got_name))


class Tutte(App):
    """Elenco delle suonerie pubblicate (le piu' recenti prima): Navi apre Ascolta / Usa / Apri."""
    title = 'Dal mondo'

    def __init__(self, sys, open_in_composer=None):
        super().__init__(sys)
        self.items = []
        self.sel = 0
        self.msg = ''
        self.open = open_in_composer
        self.loaded = False

    def tick(self, now):
        if not self.loaded:
            self.loaded = True
            self.sys.push(Rete(self.sys, self.title, url(self.sys), 'Carico...', self._got))
            return True
        return False

    def _got(self, dati, err):
        self.items = rows(dati) if dati else []
        self.msg = err or ('' if self.items else 'Ancora nessuna')
        self.sys.track('suonerie/elenco' if not err else 'suonerie/errore_rete')
        self.sys.dirty = True

    def on_key(self, k):
        n = len(self.items)
        if n and k in (keys.UP, '2'):
            self.sel = (self.sel - 1) % n
        elif n and k in (keys.DOWN, '8'):
            self.sel = (self.sel + 1) % n
        elif n and k == '5':
            self.listen()
        elif n and k == keys.NAVI:
            self.sys.push(self.options())
        elif k == keys.NAVI or k == keys.C:
            self.sys.pop()
        self.sys.dirty = True

    def listen(self):
        nome, titolo, note, bpm = self.items[self.sel]
        self.sys.play(note, bpm)

    def options(self):
        nome, titolo, note, bpm = self.items[self.sel]
        sys = self.sys

        def run(f):
            def go():
                sys.pop()
                f()
            return go

        def use():
            sys.settings.set(my_tune=note, my_bpm=bpm)
            sys.toast('Suoneria salvata')

        items = [('Ascolta', run(self.listen)), ('Usa suoneria', run(use))]
        if self.open:
            items.append(('Apri', run(lambda: self.open(note, bpm))))
        return Menu(sys, titolo, items)

    def draw(self, g):
        header(g, self.title)
        if not self.items:
            g.text_center(self.msg or '-', 20)
            softkey(g, 'Indietro')
            return
        top = max(0, min(self.sel - 1, len(self.items) - 3))
        for i in range(top, min(top + 3, len(self.items))):
            nome, titolo = self.items[i][:2]
            y = 11 + (i - top) * 9
            nm = nome[:5]
            tt = titolo[:13 - len(nm)]
            line = tt + ' ' * (14 - len(tt) - len(nm)) + nm
            if i == self.sel:
                g.round_fill(0, y - 1, W, 9)
            g.text(line[:14], 1, y, 0 if i == self.sel else 1)
        softkey(g, 'Opzioni')
