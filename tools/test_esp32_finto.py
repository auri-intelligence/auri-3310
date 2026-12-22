"""AurI OS sull'ESP32 finto: il codice del Nokia vero (hal/esp32.py) gira su CPython con machine, network,
time (ticks_*), esp32, requests e _thread simulati. La tastiera e' simulata a livello elettrico (matrice
righe/colonne di hal/board.py), il display a livello SPI (comandi e dati del PCD8544 decodificati).

  py tools/test_esp32_finto.py        (immagini del display in tmp/lcd/esp32/)

Trova i crash del codice che il simulatore web non esegue mai (hal/esp32.py) prima di avere l'hardware.
"""
import json
import os
import random
import shutil
import sys
import time as _t
import types
import warnings  # noqa: F401  (prima dei moduli finti)
import threading
try:
    from PIL import Image, PngImagePlugin  # noqa: F401
except ImportError:
    Image = None
if Image:
    Image.init()

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FW = os.path.join(ROOT, 'firmware')
OUT = os.path.join(ROOT, 'tmp', 'lcd', 'esp32')
DATA = os.path.join(ROOT, 'tmp', 'esp32_data')
os.makedirs(OUT, exist_ok=True)
shutil.rmtree(DATA, ignore_errors=True)
os.makedirs(DATA, exist_ok=True)
sys.path.insert(0, FW)

# --- orologio virtuale e modulo time di MicroPython ---
CLK = [0]
tm = types.ModuleType('time')
tm.ticks_ms = lambda: CLK[0]
tm.ticks_us = lambda: CLK[0] * 1000
tm.ticks_add = lambda a, b: a + b
tm.ticks_diff = lambda a, b: a - b
tm.sleep_ms = lambda ms: CLK.__setitem__(0, CLK[0] + int(ms))
tm.sleep_us = lambda us: None
tm.sleep = lambda s: CLK.__setitem__(0, CLK[0] + int(s * 1000))
tm.time = lambda: 1795600000 + CLK[0] // 1000
tm.localtime = lambda s=None: _t.localtime(s if s is not None else tm.time())[:8]
tm.mktime = _t.mktime
sys.modules['utime'] = tm

# --- machine: pin, SPI, PWM, ADC, I2C ---
PINS = {}
PREMUTI = set()          # (riga, colonna) premuti
POWER = [False]
POWER_FINO = [10 ** 12]     # il dito si stacca da solo a quest'ora (serve allo spegnimento)
SPI_LOG = []
STATO = {'dc': 0, 'vib': 0, 'pwm': {}}
import hal.board as board  # noqa: E402


class Pin:
    OUT, IN, PULL_UP, OPEN_DRAIN = 1, 2, 3, 7

    def __init__(self, n, mode=None, pull=None, value=None):
        self.n = n
        self.v = value if value is not None else 1
        PINS[n] = self

    def __call__(self, v=None):
        if v is None:
            return self.value()
        self.v = v
        if self.n == board.LCD_DC:
            STATO['dc'] = v
        if self.n == board.VIBRA:
            STATO['vib'] = v

    def value(self, v=None):
        if v is not None:
            return self(v)
        if self.n in board.KEY_COLS:
            c = board.KEY_COLS.index(self.n)
            for r, rp in enumerate(board.KEY_ROWS):
                if PINS[rp].v == 0 and (r, c) in PREMUTI:
                    return 0
            return 1
        if self.n == board.POWER_KEY:
            return 0 if POWER[0] and CLK[0] < POWER_FINO[0] else 1
        if self.n == board.CHG_DET:
            return 1
        return self.v


class SPI:
    def __init__(self, *a, **k):
        pass

    def write(self, b):
        SPI_LOG.append((STATO['dc'], bytes(b)))


class PWM:
    def __init__(self, pin, freq=1000, duty_u16=0):
        self.pin = pin

    def freq(self, f=None):
        pass

    def duty_u16(self, d=None):
        STATO['pwm'][self.pin.n] = d


class ADC:
    ATTN_11DB = 3

    def __init__(self, pin):
        pass

    def atten(self, a):
        pass

    def read_uv(self):
        return 1950000        # 3,9 V con il partitore 1:2


class I2C:
    def __init__(self, *a, **k):
        pass

    def scan(self):
        return []


import math  # noqa: E402
import struct  # noqa: E402

# --- I2S finto: altoparlante (TX) che registra i campioni, microfono (RX) che produce una voce finta ---
# Tempi veri: un giro di DMA dura quanto i suoi campioni a quella frequenza (orologio virtuale CLK).
AUDIO = {'tx': [], 'tx_rate': [], 'aperti': 0, 'mic': True, 'pin_ok': True, 'eventi': []}


class I2S:
    TX, RX, MONO, STEREO = 0, 1, 0, 1

    def __init__(self, id, sck=None, ws=None, sd=None, mode=0, bits=16, format=0, rate=16000, ibuf=0):
        assert sck.n == board.I2S_BCLK and ws.n == board.I2S_WS, 'clock I2S sui pin sbagliati'
        assert sd.n == (board.I2S_DOUT if mode == I2S.TX else board.I2S_DIN), 'dati I2S sul pin sbagliato'
        assert mode == I2S.TX and bits == 16 or mode == I2S.RX and bits == 32, 'bit per campione inattesi'
        self.mode, self.bits, self.rate, self.cb, self.vivo = mode, bits, rate, None, True
        self.fase = 0
        AUDIO['aperti'] += 1
        assert AUDIO['aperti'] == 1, 'due I2S aperti insieme sullo stesso bus'
        if mode == I2S.TX:
            AUDIO['tx_rate'].append(rate)

    def irq(self, cb):
        self.cb = cb

    def _dopo(self, campioni):
        # il DMA non aspetta il programma: il giro dopo parte quando finisce quello prima (in microsecondi)
        t_prima = getattr(self, 't_us', 0)
        t0 = t_prima if CLK[0] * 1000 - t_prima < 100000 else CLK[0] * 1000   # entro il buffer DMA: nessun buco
        self.t_us = t0 + campioni * 1000000 // self.rate
        AUDIO['eventi'].append((self.t_us / 1000, self))

    def write(self, buf):
        assert self.vivo and self.mode == I2S.TX
        b = bytes(buf)
        AUDIO['tx'].append(b)
        self._dopo(len(b) // 2)
        return len(b)

    def readinto(self, buf):
        assert self.vivo and self.mode == I2S.RX
        n = len(buf) // 4
        for i in range(n):
            # voce finta: 220 Hz che sale e scende, 24 bit allineati in alto nello slot da 32 (come l'INMP441)
            v = int(900000 * math.sin(self.fase) * (0.5 + 0.5 * math.sin(self.fase / 40))) if AUDIO['mic'] else 0
            self.fase += 2 * math.pi * 220 / self.rate
            struct.pack_into('<i', buf, i * 4, v << 8)
        self._dopo(n)
        return len(buf)

    def deinit(self):
        if self.vivo:
            self.vivo = False
            AUDIO['aperti'] -= 1


def _audio_passa():
    ev = AUDIO['eventi']
    while True:
        pronti = [e for e in ev if e[0] <= CLK[0]]
        if not pronti:
            return
        for e in pronti:
            ev.remove(e)
            if e[1].vivo and e[1].cb:
                e[1].cb(e[1])


_sleep = tm.sleep_ms
tm.sleep_ms = lambda ms: (_sleep(ms), _audio_passa())

machine = types.ModuleType('machine')
machine.Pin, machine.SPI, machine.PWM, machine.ADC, machine.I2C, machine.I2S = Pin, SPI, PWM, ADC, I2C, I2S
machine.deepsleep = lambda *a: (_ for _ in ()).throw(SystemExit('deepsleep'))
SD_SLOT = []
machine.SDCard = lambda **k: (SD_SLOT.append(k['slot']), (_ for _ in ()).throw(OSError('niente microSD')))
sys.modules['machine'] = machine


class WLAN:
    def __init__(self, *a):
        self._on = True

    def active(self, v=None):
        if v is None:
            return self._on
        self._on = v

    def isconnected(self):
        return False

    def status(self, k=None):
        return -70

    def config(self, k):
        return ''

    def connect(self, *a):
        pass


network = types.ModuleType('network')
network.WLAN, network.STA_IF = WLAN, 0
sys.modules['network'] = network
esp32m = types.ModuleType('esp32')
esp32m.wake_on_ext0 = lambda *a: None
esp32m.WAKEUP_ALL_LOW = 0
sys.modules['esp32'] = esp32m
req = types.ModuleType('requests')


def _request(method, url, data=None, headers=None, timeout=None):
    raise OSError('rete assente (prova)')


req.request = _request
sys.modules['requests'] = req
th = types.ModuleType('_thread')
th.start_new_thread = lambda f, a: f(*a)      # niente thread veri: si esegue subito (come prova logica)
sys.modules['_thread'] = th

# file in /data -> tmp/esp32_data
_open = open


def _open_data(p, *a, **k):
    if isinstance(p, str) and p.startswith('/data'):
        p = DATA + p[5:]
    return _open(p, *a, **k)


import builtins  # noqa: E402
builtins.open = _open_data
_mkdir = os.mkdir
os.mkdir = lambda p, *a: _mkdir(DATA + p[5:] if p.startswith('/data') else p, *a)
_rename = os.rename
os.rename = lambda a, b: os.replace(*[DATA + p[5:] if p.startswith('/data') else p for p in (a, b)])

# il modulo time di MicroPython deve essere quello finto anche per hal/esp32.py e auri/*
sys.modules['time'] = tm
from hal.esp32 import ESP32Hal  # noqa: E402
from auri.core import System  # noqa: E402
from auri import keys  # noqa: E402


def lcd_attuale():
    """Ricostruisce la RAM del PCD8544 dagli ultimi 504 byte di dati scritti via SPI."""
    for dc, b in reversed(SPI_LOG):
        if dc == 1 and len(b) == 504:
            return b
    return bytes(504)


def png(nome):
    if Image is None:
        return
    b = lcd_attuale()
    im = Image.new('RGB', (84, 48), (157, 200, 106))
    for i, v in enumerate(b):
        x, bank = i % 84, i // 84
        for k in range(8):
            if v >> k & 1:
                im.putpixel((x, bank * 8 + k), (28, 43, 20))
    im.resize((84 * 5, 48 * 5), Image.NEAREST).save(os.path.join(OUT, nome + '.png'))


DOVE = {k: (r, c) for r, row in enumerate(board.KEYMAP) for c, k in enumerate(row) if k}


def gira(s, ms):
    fine = CLK[0] + ms
    while CLK[0] < fine:
        s.step()
        tm.sleep_ms(20)


def premi(s, k, ms=80):
    if k == 'power':
        POWER[0] = True
        gira(s, ms)
        POWER[0] = False
    else:
        PREMUTI.add(DOVE[k])
        gira(s, ms)
        PREMUTI.discard(DOVE[k])
    gira(s, 120)


def app(s):
    return type(s.top).__name__


LENTO = {'attivo': False}


def bridge_lento(s, hal):
    """Bridge che risponde dopo 2 s (thread veri): il telefono deve continuare a disegnare e leggere i tasti."""
    def risposta(method, url, data=None, headers=None, timeout=None):
        _t.sleep(2.0)
        class R:
            def json(self):
                if url.endswith('/v1/home'):
                    return {'entities': [{'id': 'light.sala', 'name': 'Luce sala', 'state': 'off'}]}
                if url.endswith('/v1/info'):
                    return {'version': '9.9', 'plan': 'Max', 'cwd': '~'}
                return {'reply': 'Risposta dal bridge lento', 'session': 'x'}

            def close(self):
                pass
        return R()
    req.request = risposta
    th.start_new_thread = lambda f, a: threading.Thread(target=f, args=a, daemon=True).start()

    def segui(nome, fine, max_s=6):
        frame0 = sum(1 for dc, b in SPI_LOG if dc == 1)
        t0 = _t.time()
        passi = 0
        while _t.time() - t0 < max_s:
            a = _t.time()
            s.step()
            tm.sleep_ms(20)
            passi += 1
            assert _t.time() - a < 0.5, "%s: un passo e' durato %.1f s (bloccato dalla rete?)" % (nome, _t.time() - a)
            if fine():
                break
            _t.sleep(0.01)
        frame = sum(1 for dc, b in SPI_LOG if dc == 1) - frame0
        assert fine(), "%s: non e' finito in %d s (app %s)" % (nome, max_s, app(s))
        print("ok  %-9s col bridge lento: %d passi e %d fotogrammi durante l'attesa, nessun blocco" % (nome, passi, frame))

    # AurI (motore bridge)
    s.home(); gira(s, 200)
    s.settings.set(brain='bridge')
    s.assistant(); gira(s, 300)
    a = s.top
    a._send('che ore sono')
    segui('AurI', lambda: a.brain.done and 'lento' in (a.brain.text or ''))
    png('04_auri_bridge_lento')
    # Casa
    s.home(); gira(s, 200)
    from apps.casa import Casa
    s.push(Casa(s))
    segui('Casa', lambda: app(s) == 'Menu')
    png('05_casa_bridge_lento')
    # Claude: info all'apertura e una domanda
    s.home(); gira(s, 200)
    from apps.claude import Claude
    c = Claude(s)
    s.push(c)
    segui('Claude', lambda: c.info.get('plan') == 'Max')
    c.state = 'chat'
    c._ask('/v1/chat', {'text': 'ciao'})
    segui('Claude 2', lambda: c.state == 'chat' and any('lento' in x for _w, x in c.log))
    th.start_new_thread = lambda f, a: f(*a)
    req.request = _request


def freq_tx(b, rate):
    """Frequenza di un'onda dai passaggi per lo zero."""
    s = struct.unpack('<%dh' % (len(b) // 2), b)
    z = sum(1 for i in range(1, len(s)) if (s[i - 1] < 0) != (s[i] < 0))
    return z / 2 / (len(s) / rate)


def wav(pcm, rate):
    return (b'RIFF' + struct.pack('<I', 36 + len(pcm)) + b'WAVEfmt ' + struct.pack('<IHHIIHH', 16, 1, 1, rate, rate * 2, 2, 16)
            + b'data' + struct.pack('<I', len(pcm)) + pcm)


def prova_audio(s, hal):
    import base64
    assert hal.audio, "l'I2S doveva partire"
    # 1) bip sull'altoparlante: durata e frequenza giuste, poi l'I2S si spegne da solo
    AUDIO['tx'].clear()
    hal.beep(1000, 200, 3)
    gira(s, 600)
    b = b''.join(AUDIO['tx'])
    durata = len(b) / 2 / board.AUDIO_RATE * 1000
    f = freq_tx(b, board.AUDIO_RATE)
    assert 180 <= durata <= 220 and 950 <= f <= 1050, (durata, f)
    assert hal.audio.mode == '' and AUDIO['aperti'] == 0, "dopo il bip l'I2S deve spegnersi (amplificatore in standby)"
    print('ok  bip I2S: %d ms a %d Hz sul MAX98357A, poi I2S spento' % (durata, f))
    # 2) una melodia del sistema (piu' note di fila) non si blocca e non lascia l'I2S acceso
    AUDIO['tx'].clear()
    s.play('c6:16 g5:16 e5:16 c5:4', 200)
    gira(s, 2500)
    assert AUDIO['tx'] and AUDIO['aperti'] == 0
    print('ok  melodia: %d blocchi DMA, I2S spento alla fine' % len(AUDIO['tx']))
    # 3) voce: 1,5 s al microfono -> PCM 16 kHz al bridge -> risposta parlata a 22,05 kHz dall'altoparlante
    inviato = {}
    risposta_pcm = struct.pack('<h', 3000) * 2205 + struct.pack('<h', -3000) * 2205

    def bridge(method, url, data=None, headers=None, timeout=None):
        inviato.update(json.loads(data))
        class R:
            def json(self):
                return {'text': 'ciao, ti ho sentito', 'audio': base64.b64encode(wav(risposta_pcm, 22050)).decode()}
            def close(self):
                pass
        return R()
    req.request = bridge
    AUDIO['mic'] = True
    assert hal.voice_start()
    livelli = []
    for _ in range(75):
        s.step(); tm.sleep_ms(20); livelli.append(hal.mic_level())
    AUDIO['tx'].clear(); AUDIO['tx_rate'].clear()
    hal.voice_stop('http://192.168.1.2:8787/v1/voice', {'lang': 'it'}, '')
    r = None
    for _ in range(50):
        r = hal.voice_poll()
        if r:
            break
        gira(s, 20)
    pcm = base64.b64decode(inviato['audio'])
    sec = len(pcm) / 2 / inviato['rate']
    picco = max(abs(v) for v in struct.unpack('<%dh' % (len(pcm) // 2), pcm))
    assert inviato['rate'] == 16000 and inviato['lang'] == 'it' and 1.3 <= sec <= 1.6, (inviato['rate'], sec)
    assert 2000 < picco < 32767, 'volume della voce strano: %d' % picco
    assert max(livelli) > 20, 'le tacche del microfono non si muovono'
    assert r and r.get('text') == 'ciao, ti ho sentito' and 'audio' not in r, r
    gira(s, 800)
    assert AUDIO['tx_rate'] == [22050] and b''.join(AUDIO['tx']) == risposta_pcm, 'risposta vocale non suonata giusta'
    print('ok  voce: %.2f s registrati (picco %d, tacche fino a %d), inviati a 16 kHz, risposta suonata a 22050 Hz'
          % (sec, picco, max(livelli)))
    # 4) microfono staccato: errore chiaro invece di mandare silenzio al bridge
    AUDIO['mic'] = False
    inviato.clear()
    hal.voice_start()
    gira(s, 1000)
    hal.voice_stop('http://192.168.1.2:8787/v1/voice', {}, '')
    r = hal.voice_poll()
    assert r and 'microfono' in r.get('error', '') and not inviato, r
    AUDIO['mic'] = True
    print('ok  microfono staccato: "%s", niente inviato' % r['error'])
    # 5) bip solo sul cicalino (BIP = 'cicalino'): niente I2S
    board.BIP = 'cicalino'
    AUDIO['tx'].clear()
    hal.beep(800, 50, 2)
    assert not AUDIO['tx'] and STATO['pwm'].get(board.SPEAKER), 'con BIP=cicalino il bip va sul GPIO 47'
    gira(s, 200)
    board.BIP = 'amp'
    print('ok  BIP = cicalino: bip sul GPIO %d col PWM, I2S fermo' % board.SPEAKER)
    req.request = _request


def prova_main():
    """main.py vero, qualche secondo: senza config.json parte lo stesso e il watchdog si accende solo se richiesto."""
    class Basta(Exception):
        pass
    wdt, ntp = [], []
    machine.WDT = lambda timeout: wdt.append(timeout) or types.SimpleNamespace(feed=lambda: None)
    nt = types.ModuleType('ntptime')
    nt.settime = lambda: ntp.append(1)
    sys.modules['ntptime'] = nt
    src = _open(os.path.join(FW, 'main.py'), encoding='utf-8').read()
    connesso, WLAN.isconnected = WLAN.isconnected, lambda self: True
    dormi = tm.sleep_ms
    try:
        for cfg in (None, {'token': '', 'bridge_url': ''}, {'token': '', 'bridge_url': '', 'watchdog': True}):
            wdt.clear()
            ntp.clear()
            fine = CLK[0] + 8000

            def sonno(ms):
                dormi(ms)
                if CLK[0] > fine:
                    raise Basta()
            tm.sleep_ms = sonno

            def apri(p, *a, **k):
                if p == 'config.json':
                    if cfg is None:
                        raise OSError(2)
                    import io
                    return io.StringIO(json.dumps(cfg))
                return _open_data(p, *a, **k)
            g = {'__name__': '__main__', 'open': apri}
            try:
                exec(compile(src, 'main.py', 'exec'), g)
            except Basta:
                pass
            assert app(g['s']) == 'Home', (cfg, app(g['s']))
            assert wdt == ([10000] if cfg and cfg.get('watchdog') else []) and ntp == [1], (cfg, wdt, ntp)
    finally:
        tm.sleep_ms, WLAN.isconnected = dormi, connesso
    print('ok  main.py: parte senza config, ora da internet una volta, watchdog solo se richiesto')


def main():
    prova_main()
    cfg = {'bridge_url': 'http://192.168.1.2:8787', 'token': '', 'scores_url': 'https://script.example/exec'}
    hal = ESP32Hal()
    s = System(hal, cfg)
    s.power_on()
    gira(s, 6000)
    assert app(s) == 'Home', app(s)
    png('01_home')
    print('ok  accensione fino alla Home con la HAL vera')
    prova_audio(s, hal)

    # tutte le voci del menu principale, con tasti a raffica
    rnd = random.Random(7)
    from apps.home import main_menu
    voci = len(main_menu(s).items)
    for i in range(voci):
        s.home()
        gira(s, 300)
        premi(s, 'navi')
        for _ in range(i):
            premi(s, 'down')
        premi(s, 'navi')
        gira(s, 500)
        nome = app(s)
        png('02_menu_%d_%s' % (i, nome))
        for _ in range(40):
            premi(s, rnd.choice(['navi', 'up', 'down', '1', '2', '3', '4', '5', '6', '7', '8', '9', '0', '*', '#']), rnd.randint(30, 200))
        print('ok  menu %d %-12s + 40 tasti a raffica (finito in %s)' % (i, nome, app(s)))
        hal.keys.state = set()
        PREMUTI.clear()
        premi(s, 'c', 1200)

    # ogni gioco fino al game over, poi la classifica (rete assente: non deve bloccare ne' rompersi)
    hal.save('g_nome', {'nome': 'BANCO'})
    giochi = (('volo', 'Volo'), ('corsie', 'Corsie'), ('incastro', 'Incastro'), ('rompimuro', 'Rompimuro'),
              ('trefila', 'TreFila'), ('salisali', 'SaliSali'), ('catapulta', 'Catapulta'))
    for mod, cls in giochi:
        s.home()
        gira(s, 200)
        m = __import__('apps.giochi.' + mod, None, None, (cls,))
        s.push(getattr(m, cls)(s))
        premi(s, '5')
        for _ in range(250):
            premi(s, rnd.choice(['2', '4', '5', '6', '8', 'navi']), rnd.randint(30, 150))
            if app(s) == 'Classifica':
                break
        gira(s, 2000)
        png('03_gioco_%s' % mod)
        assert not STATO['pwm'].get(board.VIBRA), 'il motorino deve spegnersi da solo'
        print('ok  gioco %-10s finito in %s (vibrazione spenta, niente blocchi)' % (mod, app(s)))

    bridge_lento(s, hal)

    # microSD: per machine.SDCard slot=2 e' lo SPI3; slot=3 e' lo SPI2, gia' del display
    hal._sd_fallita = None
    assert not hal.sd_mount() and set(SD_SLOT) == {2}, SD_SLOT
    print('ok  microSD sul bus SPI3, non su quello del display')
    hal.vibrate(60000)            # lo spegnimento deve fermare anche il motorino

    # spegnimento: deve arrivare al deep sleep senza errori
    s.home()
    gira(s, 300)
    POWER[0] = True
    POWER_FINO[0] = CLK[0] + 2500
    try:
        gira(s, 3000)
        POWER[0] = False
        gira(s, 3000)
    except SystemExit as e:
        assert not STATO['pwm'].get(board.VIBRA), 'motorino acceso durante lo spegnimento'
        print('ok  spegnimento fino al %s, motorino fermo' % e)
    else:
        raise AssertionError('non e arrivato al deep sleep')
    print('\ntutti i test passati. Immagini in', OUT)


if __name__ == '__main__':
    main()
