"""Il Nokia sul PC: AurI gira sull'ESP32 vero, collegato via USB, con il SUO microfono e il SUO altoparlante.

I file sulla scheda non cambiano: AurI parte in memoria con alcune aggiunte (copia dello schermo verso il PC,
tasti dal PC, avviso quando si spegne, domande al cervello via USB invece che via Wi-Fi).
Voce: INMP441 -> USB -> bridge/auri_bridge.py (qui dentro, senza rete) -> USB -> MAX98357A. Col cavo nella
presa "COM" la voce e' lentissima (115200 baud): per parlare usare la presa "USB". Chiusa la finestra la scheda si riavvia e AurI riparte da sola.
SPEGNI mette il chip in sonno profondo. Per riaccenderlo:
  cavo nella presa "USB" -> tasto RST sulla scheda (nel sonno la presa sparisce dal PC, dal PC non si puo');
  cavo nella presa "COM" -> pulsante ACCENDI.
Finche' e' aperto occupa la porta: chiuderlo prima di installare o usare altri programmi sulla scheda.
"""
import array
import base64
import ctypes
import io
import json
import os
import queue
import sys
import threading
import time
import tkinter as tk
import types
import wave

import serial
import serial.tools.list_ports
from mpremote.transport_serial import SerialTransport
from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageTk

RADICE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SFONDO = '#10151e'
# (fondo, pixel) dello schermo: luce accesa, luce spenta, telefono spento (stessi colori del simulatore web)
LUCE, BUIO, SPENTO = ((157, 200, 106), (28, 43, 20)), ((126, 140, 110), (34, 42, 30)), ((52, 60, 48),) * 2
# posizione dei tasti sulla cover (853x1999), come in firmware/web/index.html
COVER = (853, 1999)
LCD = (130, 520, 714, 940)
OVALI = {'1': (180, 1320, 85, 55, -8), '2': (410, 1345, 85, 52, 0), '3': (650, 1320, 85, 55, 8),
         '4': (185, 1445, 85, 55, -8), '5': (410, 1480, 85, 52, 0), '6': (640, 1445, 85, 55, 8),
         '7': (190, 1600, 85, 55, -8), '8': (410, 1620, 85, 52, 0), '9': (635, 1600, 85, 55, 8),
         '*': (205, 1730, 85, 55, -8), '0': (410, 1760, 85, 52, 0), '#': (625, 1730, 85, 55, 8),
         'n': (420, 1058, 160, 48, 0)}
FORME = {'c': ((140, 1090), (185, 1048), (292, 1110), (238, 1190)),
         'U': ((585, 1110), (640, 1072), (700, 1085), (690, 1140), (615, 1175)),
         'D': ((470, 1150), (585, 1110), (615, 1175), (560, 1210), (490, 1245)),
         'p': ((240, 0), (620, 0), (620, 130), (240, 130))}
TASTI = {'Return': 'n', 'KP_Enter': 'n', 'BackSpace': 'c', 'Escape': 'c', 'Up': 'U', 'Down': 'D', 'F2': 'p',
         'asterisk': '*', 'numbersign': '#', 'KP_Multiply': '*'}
TASTI.update({str(i): str(i) for i in range(10)})
TASTI.update({'KP_%d' % i: str(i) for i in range(10)})

# passi standard dell'IMA ADPCM
PASSI = [7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 19, 21, 23, 25, 28, 31, 34, 37, 41, 45, 50, 55, 60, 66, 73, 80, 88, 97,
         107, 118, 130, 143, 157, 173, 190, 209, 230, 253, 279, 307, 337, 371, 408, 449, 494, 544, 598, 658, 724, 796,
         876, 963, 1060, 1166, 1282, 1411, 1552, 1707, 1878, 2066, 2272, 2499, 2749, 3024, 3327, 3660, 4026, 4428, 4871,
         5358, 5894, 6484, 7132, 7845, 8630, 9493, 10442, 11487, 12635, 13899, 15289, 16818, 18500, 20350, 22385, 24623,
         27086, 29794, 32767]

SULLA_SCHEDA = '''
import sys, select, binascii, json, machine, micropython
machine.RTC().datetime(%r)
import hal.esp32 as h
import auri.core as c
_v_show, _v_ev, _v_off, _v_on = h.ESP32Hal.show, h.ESP32Hal.events, h.ESP32Hal.power_off, c.System.power_on
_p = select.poll(); _p.register(sys.stdin, select.POLLIN)
_u = bytearray(504)
_o = bytearray(1100)
_t = []
_s = []
_r = {}
_n = [0, 0, None]               # ultima richiesta, ultima voce valida, luce
_v_rs, _v_rp, _v_vs, _v_vp = h.ESP32Hal.request_start, h.ESP32Hal.request_poll, h.ESP32Hal.voice_start, h.ESP32Hal.voice_poll
_inp = sys.stdin.buffer
_arr = []
@micropython.viper
def _diff(a: ptr8, w: ptr8, o: ptr8) -> int:
    # coppie (quanti uguali, quanti nuovi + i byte nuovi); 0 = schermata identica
    i = 0; n = 0; nuovi = 0
    while i < 504:
        s = i
        while i < 504 and i - s < 255 and a[i] == w[i]:
            i += 1
        o[n] = i - s
        p = n + 1
        n += 2
        s = i
        eq = 0
        while i < 504 and i - s < 255 and eq < 3:
            if a[i] == w[i]:
                eq += 1
            else:
                eq = 0
                nuovi += 1
            o[n] = a[i]
            w[i] = a[i]
            n += 1
            i += 1
        o[p] = i - s
    return n if nuovi else 0
# tabella dei passi + stato (ultimo valore, indice): l'audio si comprime a pezzi mentre si parla
_st = __import__('array').array('H', %p + [0, 0])
_tx = [None, 0, None]           # voce da spedire (dopo il rilascio), byte gia' spediti, richiesta da fare alla fine
_f = [0, None]                  # ultimo quadro spedito, quadro in attesa
def _w(s):
    # oltre 64 byte per volta il chip aspetta 10 ms a vuoto: a pezzetti si passa da 19 a 60 KB/s
    b = memoryview(s.encode())
    for i in range(0, len(b), 64):
        sys.stdout.buffer.write(b[i:i + 64])
        if len(b) > 64:
            h.time.sleep_ms(1)
@micropython.viper
def _adpcm(a: ptr16, n: int, o: ptr8, st: ptr16):
    # 16 bit -> 4 bit: dalla scheda escono solo ~12 KB al secondo, cosi' la voce arriva 4 volte prima
    p = st[89]; i = st[90]; k = 0
    if p > 32767:
        p -= 65536
    while k < n:
        v = a[k]
        if v > 32767:
            v -= 65536
        t = st[i]
        d = v - p
        c = 0
        if d < 0:
            c = 8
            d = 0 - d
        w = t >> 3
        if d >= t:
            c |= 4; d -= t; w += t
        t >>= 1
        if d >= t:
            c |= 2; d -= t; w += t
        t >>= 1
        if d >= t:
            c |= 1; w += t
        if c & 8:
            p -= w
        else:
            p += w
        if p > 32767:
            p = 32767
        if p < -32768:
            p = -32768
        if (c & 7) < 4:
            i -= 1
        else:
            i += ((c & 7) - 3) * 2
        if i < 0:
            i = 0
        if i > 88:
            i = 88
        if k & 1:
            o[k >> 1] = o[k >> 1] | (c << 4)
        else:
            o[k >> 1] = c
        k += 1
    st[89] = p
    st[90] = i
@micropython.viper
def _pcm(a: ptr8, n: int, o: ptr16, st: ptr16):
    # il contrario: la voce di AurI arriva compressa dal PC
    p = 0; i = 0; k = 0
    while k < n:
        c = a[k >> 1]
        if k & 1:
            c >>= 4
        c &= 15
        t = st[i]
        w = t >> 3
        if c & 4:
            w += t
        if c & 2:
            w += t >> 1
        if c & 1:
            w += t >> 2
        if c & 8:
            p -= w
        else:
            p += w
        if p > 32767:
            p = 32767
        if p < -32768:
            p = -32768
        if (c & 7) < 4:
            i -= 1
        else:
            i += ((c & 7) - 3) * 2
        if i < 0:
            i = 0
        if i > 88:
            i = 88
        o[k] = p
        k += 1
_N = {'n': 'navi', 'c': 'c', 'U': 'up', 'D': 'down', 'p': 'power'}
def _vol():
    return _s[0].settings['volume'] if _s else 0
def _chiedi(tipo, dati):
    _n[0] += 1
    _w('@%s%d %d %s' % (tipo, _n[0], _vol(), json.dumps(dati)))
    _w('\\n')
    return _n[0]
def request_start(self, method, url, body=None, token=None):
    u = _s[0].config.get('bridge_url') if _s else ''
    if not u or not url.startswith(u):
        return _v_rs(self, method, url, body, token)
    return 'u%d' % _chiedi('Q', [method, url[len(u):], body])
def request_poll(self, rid):
    if isinstance(rid, str):
        return _r.pop(int(rid[1:]), None)
    return _v_rp(self, rid)
def voice_start(self):
    speak_stop(self)
    _w('@M\\n')
    _tx[:] = [None, 0, None]
    _st[89] = _st[90] = 0
    return _v_vs(self)
def voice_stop(self, url, params, token):
    if self._voice is not None:          # errore gia' all'avvio
        return
    pcm = self.audio.rec_stop() if self.audio else b''
    if len(pcm) < 6400 or not any(pcm[i] not in (0, 255) for i in range(1, len(pcm), 997)):
        self._voice = {'error': 'Audio vuoto: controlla il microfono'}
        return
    _n[0] += 1
    self._voice_rid = 'u%d' % _n[0]
    _tx[0] = pcm
    _tx[2] = '@V%d %d %s\\n' % (_n[0], _vol(), json.dumps(['POST', '/v1/voice', dict(params, rate=16000)]))
def _spedisci(self):
    # una riga corta per giro (~190 byte = 24 ms di voce): sta nel buffer USB e il telefono non si ferma mai
    a = self.audio
    b = _tx[0] if _tx[0] is not None else a.rec if a and a.mode == 'rx' else None
    if b is None:
        return
    for _ in range(3):
        n = min(748, len(b) - _tx[1]) & ~3
        if n and (n == 748 or _tx[0] is not None):
            q = bytearray(n // 4)
            _adpcm(b[_tx[1]:_tx[1] + n], n // 2, q, _st)
            _tx[1] += n
            _w('@A' + binascii.b2a_base64(q, newline=False).decode() + '\\n')
        elif _tx[0] is not None:
            _w(_tx[2])
            _tx[:] = [None, 0, None]
            return
        if len(b) - _tx[1] < 3000:       # in pari: un pezzo basta
            return
def voice_poll(self):
    r = _v_vp(self)
    if r is not None:
        _n[1] = _n[0]
    return r
def speak(self, testo, lang='it'):
    if self.audio and _vol():
        _n[1] = _chiedi('P', testo)
def speak_stop(self):
    _n[0] += 1
    _n[1] = _n[0]
    if self.audio and self.audio.mode == 'tx':
        self.audio.close()
def _arrivo(self):
    # risposta dal PC: 'q!' + "tipo id lunghezza\\n" + dati, un pezzo per giro: schermo e tasti restano vivi
    t0 = h.time.ticks_ms()
    a = _arr[0]
    while a[3] < len(a[2]) and h.time.ticks_diff(h.time.ticks_ms(), t0) < 15:
        k = min(512, len(a[2]) - a[3])
        a[2][a[3]:a[3] + k] = _inp.read(k)
        a[3] += k
    if a[3] < len(a[2]):
        return
    _arr.clear()
    if a[0] == 'j':
        if len(_r) > 4:             # risposte mai ritirate (app chiusa prima)
            _r.clear()
        _r[a[1]] = json.loads(a[2])
    elif a[1] == _n[1] and self.audio:
        w = binascii.a2b_base64(a[2])
        o = bytearray(len(w) * 4)
        _pcm(w, len(w) * 2, o, _st)
        self.audio.play(o, 22050 if a[0] == 'w' else 16000)
def show(self, buf):
    _v_show(self, buf)
    # mentre la voce viaggia lo schermo va a 8 quadri al secondo: la voce ha la precedenza
    if (_tx[0] is not None or self.audio and self.audio.mode == 'rx') and h.time.ticks_diff(h.time.ticks_ms(), _f[0]) < 120:
        _f[1] = bytes(buf)
        return
    _quadro(buf)
def _quadro(buf):
    _f[0], _f[1] = h.time.ticks_ms(), None
    n = _diff(buf, _u, _o)
    if n:
        _w('@F' + binascii.b2a_base64(memoryview(_o)[:n], newline=False).decode() + '\\n')
def events(self):
    ev = _v_ev(self)
    l = self.bl.duty_u16() > 0
    if l != _n[2]:
        _n[2] = l
        _w('@L%d\\n' % l)
    _spedisci(self)
    if _f[1] and h.time.ticks_diff(h.time.ticks_ms(), _f[0]) >= 120:
        _quadro(_f[1])
    if _arr:
        _arrivo(self)
        return ev
    while _p.poll(0):
        _t.append(sys.stdin.read(1))
        if len(_t) == 2:
            a, k = _t
            _t.clear()
            if a == 'q':
                x = sys.stdin.readline().split()
                _arr.append([x[0], int(x[1]), bytearray(int(x[2])), 0])
                break
            if a == 'x':
                if type(_s[0].top).__name__ != 'Spegnimento':
                    _s[0].power_off()
            else:
                ev.append(('down' if a == 'd' else 'up', _N.get(k, k)))
    return ev
def power_on(self):
    _s[:] = [self]
    _v_on(self)
def power_off(self):
    _w('@S\\n')
    h.time.sleep_ms(200)
    _v_off(self)
for _k in (request_start, request_poll, voice_start, voice_stop, voice_poll, speak, speak_stop):
    setattr(h.ESP32Hal, _k.__name__, _k)
h.ESP32Hal.show = show
h.ESP32Hal.events = events
h.ESP32Hal.power_off = power_off
c.System.power_on = power_on
print('@R')
import main
'''

# Prima di far ripartire AurI. Mai il riavvio leggero (Ctrl-D): dopo aver usato il microfono blocca il chip
# e lo libera solo RST. Qui si spegne l'audio e si buttano i moduli gia' caricati.
PULIZIA = '''
import sys, gc
try:
    hal.audio.close()
except Exception:
    pass
for _k in list(sys.modules):
    if _k.split('.')[0] in ('auri', 'apps', 'hal', 'main'):
        del sys.modules[_k]
s = hal = None
gc.collect()
'''


def trova_porta():
    """(porta, nativa): nativa = presa "USB" della scheda, che sparisce quando il chip dorme."""
    trovate = {(p.vid, p.pid): p.device for p in serial.tools.list_ports.comports()}
    for (vid, _), dev in trovate.items():
        if vid == 0x303A:
            return dev, True
    return trovate.get((0x1A86, 0x55D3)), False


def da_adpcm(dati):
    """IMA ADPCM a 4 bit (come _adpcm sulla scheda) -> PCM 16 bit."""
    out, p, i = array.array('h'), 0, 0
    for b in dati:
        for c in (b & 15, b >> 4):
            t = PASSI[i]
            w = (t >> 3) + (t if c & 4 else 0) + (t >> 1 if c & 2 else 0) + (t >> 2 if c & 1 else 0)
            p = max(-32768, min(32767, p - w if c & 8 else p + w))
            i = max(0, min(88, i - 1 if c & 7 < 4 else i + ((c & 7) - 3) * 2))
            out.append(p)
    return out.tobytes()


def in_adpcm(pcm):
    """PCM 16 bit -> IMA ADPCM: la voce di AurI arriva alla scheda in un quarto del tempo."""
    s, out, p, i = array.array('h', pcm), bytearray(), 0, 0
    if len(s) & 1:
        s.append(0)
    for k, v in enumerate(s):
        t, d = PASSI[i], v - p
        c = 8 if d < 0 else 0
        d, w = abs(d), t >> 3
        for bit in (4, 2, 1):
            if d >= t:
                c, d, w = c | bit, d - t, w + t
            t >>= 1
        p = max(-32768, min(32767, p - w if c & 8 else p + w))
        i = max(0, min(88, i - 1 if c & 7 < 4 else i + ((c & 7) - 3) * 2))
        if k & 1:
            out[-1] |= c << 4
        else:
            out.append(c)
    return bytes(out)


class Cervello:
    """bridge/auri_bridge.py dentro questo programma: riconosce la voce, pensa e parla, tutto su questo PC."""

    def __init__(self):
        self.chiave = threading.Lock()
        self.b = None
        self.caldo = threading.Event()               # il riconoscimento vocale e' in memoria

    def bridge(self):
        with self.chiave:
            if self.b is None:
                sys.path[:0] = [os.path.join(RADICE, 'bridge')]
                sys.path.append(os.path.join(RADICE, 'bridge', 'models', 'piper'))
                try:
                    import claude_agent_sdk  # noqa: F401
                except ImportError:                  # serve solo alla console Claude, qui non c'e'
                    finto = types.ModuleType('claude_agent_sdk')
                    finto.__getattr__ = lambda n: None
                    sys.modules['claude_agent_sdk'] = finto
                import auri_bridge as b
                p = os.path.join(b.HERE, 'config.json')
                b.cfg = b.load_config(p if os.path.exists(p) else os.path.join(b.HERE, 'config.example.json'))
                self.b = b
            return self.b

    def scalda(self):
        """All'apertura si caricano voce e cervello: la prima domanda non deve aspettare i modelli."""
        for passo in (lambda b: b.transcribe(bytes(32000), 16000), lambda b: b.speak('Ciao.'),
                      lambda b: b.assist_engine() == 'local' and self._scalda_llm(b)):
            try:
                passo(self.bridge())
            except Exception:
                pass
            self.caldo.set()

    @staticmethod
    def _scalda_llm(b):
        """Aspetta il cervello e gli fa leggere le istruzioni: restano in memoria, la prima domanda non le paga."""
        fine = time.time() + 60
        while not b.llm_ready() and time.time() < fine:
            time.sleep(0.5)
        b.chat({'text': 'Ciao', 'mode': 'assist', 'language': 'it'})

    def rispondi(self, metodo, via, corpo, vol):
        """(dati, errore) come request_poll sul telefono."""
        try:
            b = self.bridge()
            b.cfg['voice_gain'] = min(.5, vol / 6)   # altoparlante da 0,5 W: mai oltre meta'
            if via == '/v1/info':
                return {'version': '--', 'plan': '--', 'cwd': '--', 'assist': b.assist_engine(), 'llm': b.llm_up(.5)}, ''
            if via == '/v1/chat' and corpo.get('mode') == 'assist':
                return b.chat(corpo), ''
            if via == '/v1/voice':
                # solo testo: appare subito, poi AurI lo legge (il telefono chiede la voce con 'P')
                self.caldo.wait(40)
                return b.voice(dict(corpo, solo_testo=True)), ''
            return None, 'non disponibile via USB'
        except Exception as e:
            return None, '%s: %s' % (type(e).__name__, e)

    def parla(self, testo, vol):
        b = self.bridge()
        b.cfg['voice_gain'] = min(.5, vol / 6)
        with wave.open(io.BytesIO(base64.b64decode(b.speak(testo)))) as w:
            pcm, rate = w.readframes(w.getnframes()), w.getframerate()
        # base64: un byte 3 grezzo fermerebbe la scheda
        return 'w' if rate == 22050 else 'v', base64.b64encode(in_adpcm(pcm))


class Chip(threading.Thread):
    """Eventi verso la finestra: ('stato', (nome, testo)) e ('quadro', base64)."""

    def __init__(self):
        super().__init__(daemon=True)
        self.eventi = queue.Queue()
        self.fermo = threading.Event()
        self.accendi = threading.Event()
        self.ser = None
        self.uscita = queue.Queue()
        self.testi = []                              # ultime scritte della scheda (errori), per le prove
        self.cervello = Cervello()
        threading.Thread(target=self.scrivi, daemon=True).start()
        threading.Thread(target=self.cervello.scalda, daemon=True).start()

    def scrivi(self):
        # un solo thread scrive: un tasto non puo' finire in mezzo a una risposta
        while True:
            ser, dati = self.uscita.get()
            if ser is self.ser:
                try:
                    for i in range(0, len(dati), 4096):
                        ser.write(dati[i:i + 4096])
                except Exception:
                    pass

    def servi(self, ser, tipo, riga, audio):
        """'Q' = domanda al bridge, 'V' = domanda a voce (audio gia' arrivato), 'P' = frase da dire."""
        rid, vol, corpo = riga.split(' ', 2)
        corpo = json.loads(corpo)
        if tipo == 'V':
            corpo[2]['audio'] = base64.b64encode(da_adpcm(audio)).decode()
        if tipo in 'QV':
            dati, tipo = json.dumps(self.cervello.rispondi(*corpo, int(vol))).encode(), 'j'
        else:
            try:
                tipo, dati = self.cervello.parla(corpo, int(vol))
            except Exception:
                return
        self.uscita.put((ser, ('q!%s %s %d\n' % (tipo, rid, len(dati))).encode() + dati))

    def stato(self, nome, testo):
        self.eventi.put(('stato', (nome, testo)))

    def run(self):
        reset = False
        while not self.fermo.is_set():
            porta, nativa = trova_porta()
            if not porta:
                self.stato('assente', 'Spento o staccato. Premi RST sulla scheda.')
                self.fermo.wait(.7)
                continue
            self.stato('attesa', 'Mi collego...')
            try:
                spento = self.sessione(porta, nativa, reset)
                reset = False
            except Exception as e:
                if self.fermo.is_set():
                    return
                reset = True
                occupata = 'PermissionError' in str(e)
                if trova_porta()[0]:
                    self.stato('errore', 'Porta occupata da un altro programma' if occupata else 'La scheda non risponde: premi RST sulla scheda')
                self.fermo.wait(2)
                continue
            if spento and not self.fermo.is_set():
                reset = self.dorme(nativa)

    def dorme(self, nativa):
        if nativa:                                   # la presa deve sparire: e' la prova che dorme davvero
            t0 = time.time()
            while trova_porta()[0] and not self.fermo.is_set():
                if time.time() - t0 > 8:
                    self.stato('errore', 'Non si e\' spento, riprovo a collegarmi')
                    self.fermo.wait(2)
                    return False
                self.fermo.wait(.2)
            return False
        self.accendi.clear()
        self.stato('spento', 'Spento. Premi ACCENDI.')
        while not self.fermo.is_set() and not self.accendi.wait(.3):
            if not trova_porta()[0]:
                return False
        return True

    def sessione(self, porta, nativa, reset):
        """Torna True se il telefono si e' spento, False se la finestra si chiude."""
        t = SerialTransport(porta, baudrate=115200)
        spento = False
        try:
            t.serial.write_timeout = 10
            if reset and not nativa:                 # EN giu' e su: sveglia anche dal sonno profondo
                t.serial.dtr = False
                t.serial.rts = True
                time.sleep(.1)
                t.serial.rts = False
            time.sleep(.5 if nativa else 2.5)
            try:
                t.enter_raw_repl(soft_reset=False, timeout_overall=4)
            except Exception:
                time.sleep(1.5)
                t.enter_raw_repl(soft_reset=False, timeout_overall=4)
            t.exec(PULIZIA)
            u = time.gmtime()
            ora = (u.tm_year, u.tm_mon, u.tm_mday, u.tm_wday, u.tm_hour, u.tm_min, u.tm_sec, 0)
            t.exec_raw_no_follow(SULLA_SCHEDA.replace('%r', repr(ora)).replace('%p', repr(PASSI)))
            t.serial.timeout = .1
            buf, t0, voce = b'', time.time(), bytearray()
            while not self.fermo.is_set():
                buf += t.serial.read(max(1, t.serial.in_waiting))
                *righe, buf = buf.split(b'\n')
                for r in righe:
                    r = r.strip()
                    if r.endswith(b'@R'):
                        self.ser = t.serial
                        self.stato('acceso', 'Acceso. Tieni premuto il tasto grande e parla.')
                    elif r.startswith(b'@F'):
                        self.eventi.put(('quadro', r[2:].decode('ascii', 'replace')))
                    elif r.startswith(b'@L'):
                        self.eventi.put(('luce', r == b'@L1'))
                    elif r == b'@M':                 # tasto premuto: comincia una frase nuova
                        voce = bytearray()
                    elif r.startswith(b'@A'):
                        voce += base64.b64decode(r[2:])
                    elif r[:2] in (b'@Q', b'@V', b'@P'):
                        threading.Thread(target=self.servi, daemon=True, args=(
                            t.serial, chr(r[1]), r[2:].decode('utf-8', 'replace'), bytes(voce))).start()
                    elif r == b'@S':
                        spento = True
                        return True
                    elif r:
                        self.testi = self.testi[-50:] + [r.decode('utf-8', 'replace')]
                if b'\x04' in buf:                   # il programma sulla scheda e' finito: errore
                    raise OSError(buf.decode('utf-8', 'replace')[-200:])
                if not self.ser and time.time() - t0 > 8:
                    raise OSError('nessuna risposta')
            return False
        finally:
            self.ser = None
            try:
                if not spento:                       # riavvio pulito: AurI riparte da sola, senza le aggiunte
                    t.serial.write(b'\r\x03\x03')
                    time.sleep(.3)
                    t.serial.write(b'\r\x02')
                    time.sleep(.2)
                    t.serial.write(b'import machine;machine.reset()\r')
                    time.sleep(.2)
            except Exception:
                pass
            try:
                t.close()
            except Exception:
                pass

    def manda(self, due):
        s = self.ser
        if s:
            self.uscita.put((s, due.encode()))


class Finestra:
    def __init__(self, root):
        self.root, self.chip = root, Chip()
        self.buf, self.premuti, self.nome, self.luce = bytearray(504), set(), '', False
        self.k = k = min(.52, (root.winfo_screenheight() - 170) / COVER[1])
        w, h = int(COVER[0] * k), int(COVER[1] * k)
        root.title('Nokia 3310 dal banco')
        root.configure(bg=SFONDO)
        root.resizable(False, False)
        self.tela = tk.Canvas(root, width=w + 30, height=h + 16, bg=SFONDO, highlightthickness=0)
        self.tela.pack()
        self.cover = ImageTk.PhotoImage(self.disegna_cover(w, h))
        self.tela.create_image(15, 8, image=self.cover, anchor='nw')
        self.zona = [int(v * k) for v in LCD]
        self.vista = self.tela.create_image(15 + self.zona[0], 8 + self.zona[1], anchor='nw')
        self.ombre = {}
        for c in list(OVALI) + list(FORME):
            self.ombre[c] = self.ombra(c, w, h)
        sotto = tk.Frame(root, bg=SFONDO)
        sotto.pack(fill='x', padx=14, pady=(2, 10))
        self.nota = tk.Label(sotto, bg=SFONDO, fg='#c9d3e2', font=('Segoe UI', 10), anchor='w', justify='left',
                             wraplength=w - 100)
        self.nota.pack(side='left', fill='x', expand=True)
        self.potenza = tk.Label(sotto, width=9, pady=6, font=('Segoe UI', 10, 'bold'), fg='white', cursor='hand2')
        self.potenza.pack(side='right')
        self.potenza.bind('<Button-1>', lambda e: self.accendi_spegni())
        self.mouse = None
        self.tela.bind('<Button-1>', self.clic)
        self.tela.bind('<ButtonRelease-1>', self.lascia)
        self.tela.bind('<Motion>', lambda e: self.tela.config(cursor='hand2' if self.sotto(e) else ''))
        root.bind('<KeyPress>', lambda e: self.tasto(TASTI.get(e.keysym), True))
        root.bind('<KeyRelease>', lambda e: self.tasto(TASTI.get(e.keysym), False))
        root.bind('<FocusOut>', lambda e: [self.tasto(k, False) for k in list(self.premuti)])
        root.protocol('WM_DELETE_WINDOW', self.esci)
        self.stato('attesa', 'Mi collego...')
        self.chip.start()
        self.giro()

    @staticmethod
    def disegna_cover(w, h):
        c = Image.open(os.path.join(RADICE, 'firmware', 'web', 'cover.webp')).convert('RGBA').resize(COVER, Image.LANCZOS)
        d = ImageDraw.Draw(c)
        d.rectangle((283, 381, 553, 442), fill='#07090f', outline='#2c3346', width=3)
        try:
            g, p = ImageFont.truetype('ariblk.ttf', 50), ImageFont.truetype('ariblk.ttf', 36)
        except OSError:
            g = p = ImageFont.load_default(40)
        x = 418 - (g.getlength('A') + p.getlength('ur') + g.getlength('I')) / 2
        for t, f in (('A', g), ('ur', p), ('I', g)):
            d.text((x, 429), t, font=f, fill='#eef0f4', anchor='ls')
            x += f.getlength(t)
        return c.resize((w, h), Image.LANCZOS)

    def ombra(self, c, w, h):
        """(maschera per i clic, ombra del tasto premuto), grandi come la cover."""
        m = Image.new('L', COVER)
        if c in FORME:
            ImageDraw.Draw(m).polygon(FORME[c], fill=255)
        else:
            x, y, rx, ry, a = OVALI[c]
            ImageDraw.Draw(m).ellipse((x - rx, y - ry, x + rx, y + ry), fill=255)
            m = m.rotate(-a, center=(x, y))
        m = m.resize((w, h), Image.LANCZOS)
        q = m.getbbox()
        o = Image.new('RGBA', (q[2] - q[0], q[3] - q[1]), (0, 0, 0, 0))
        o.putalpha(m.crop(q).point(lambda v: v * 38 // 100))
        i = ImageTk.PhotoImage(o)
        n = self.tela.create_image(15 + q[0], 8 + q[1], image=i, anchor='nw', state='hidden')
        return m, i, n

    def sotto(self, e):
        x, y = e.x - 15, e.y - 8
        for c, (m, _, _) in self.ombre.items():
            if 0 <= x < m.width and 0 <= y < m.height and m.getpixel((x, y)) > 100:
                return c
        return None

    def clic(self, e):
        self.mouse = self.sotto(e)
        if self.mouse == 'p' and self.nome == 'spento':
            self.chip.accendi.set()
        self.tasto(self.mouse, True)

    def lascia(self, _):
        self.tasto(self.mouse, False)
        self.mouse = None

    def tasto(self, k, giu):
        if not k or giu == (k in self.premuti):
            return
        (self.premuti.add if giu else self.premuti.discard)(k)
        self.tela.itemconfig(self.ombre[k][2], state='normal' if giu else 'hidden')
        self.chip.manda(('d' if giu else 'u') + k)

    def accendi_spegni(self):
        if self.nome == 'acceso':
            self.chip.manda('x!')
            self.nota.config(text='Si sta spegnendo...')
        elif self.nome == 'spento':
            self.chip.accendi.set()

    def stato(self, nome, testo):
        if (nome, testo) == (self.nome, self.nota.cget('text')):
            return
        self.nome = nome
        self.nota.config(text=testo)
        scritta, colore = {'acceso': ('SPEGNI', '#a83232'), 'spento': ('ACCENDI', '#2f7d4a')}.get(nome, ('', '#2a3548'))
        self.potenza.config(text=scritta, bg=colore)
        if nome != 'acceso':
            self.buf = bytearray(504)
        self.disegna()

    def disegna(self):
        fondo, punto = SPENTO if self.nome != 'acceso' else LUCE if self.luce else BUIO
        x0, y0, x1, y1 = self.zona
        w, h = x1 - x0, y1 - y0
        m = Image.new('L', (84 * 8, 48 * 8))
        d = ImageDraw.Draw(m)
        for y in range(48):
            for x in range(84):
                if self.buf[(y >> 3) * 84 + x] >> (y & 7) & 1:
                    d.rectangle((x * 8, y * 8, x * 8 + 6, y * 8 + 6), fill=255)
        im = Image.new('RGBA', (w, h), fondo)
        # 3 pixel di margine come nel vetro vero: i punti non toccano il bordo
        im.paste(punto, (3, 3), m.resize((w - 6, h - 6), Image.BOX))
        angoli = Image.new('L', (w, h))
        ImageDraw.Draw(angoli).rounded_rectangle((0, 0, w - 1, h - 1), int(w * .03), fill=255)
        im.putalpha(ImageChops.darker(im.getchannel('A'), angoli))
        self.img = ImageTk.PhotoImage(im)
        self.tela.itemconfig(self.vista, image=self.img)

    def giro(self):
        nuovo = False
        while not self.chip.eventi.empty():
            tipo, dato = self.chip.eventi.get()
            if tipo == 'stato':
                self.stato(*dato)
                continue
            if tipo == 'luce':
                self.luce, nuovo = dato, True
                continue
            try:
                r, pos, n = base64.b64decode(dato, validate=True), 0, 0
                nuova = bytearray(self.buf)
                while pos < 504:
                    pos, k = pos + r[n], r[n + 1]
                    nuova[pos:pos + k] = r[n + 2:n + 2 + k]
                    pos, n = pos + k, n + 2 + k
                if pos == 504 and len(nuova) == 504 and n == len(r):
                    self.buf, nuovo = nuova, True
            except (ValueError, IndexError):
                pass
        if nuovo:
            self.disegna()
        self.root.after(15, self.giro)

    def esci(self):
        self.root.withdraw()
        self.chip.fermo.set()
        self.chip.join(6)
        self.root.destroy()


if __name__ == '__main__':
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)      # immagine nitida con lo zoom di Windows
    except Exception:
        pass
    finestra = tk.Tk()
    try:
        finestra.iconbitmap(__file__.replace('.pyw', '.ico'))
    except tk.TclError:
        pass
    Finestra(finestra)
    finestra.mainloop()
