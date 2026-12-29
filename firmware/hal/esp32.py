# Hardware layer for MicroPython on ESP32-S3. Untested until the bench prototype (phase H0).
import json
import time
import machine
import network
import random

from hal import board

REQ_TIMEOUT_S = 25

W, H = 84, 48


class PCD8544:
    def __init__(self):
        self.spi = machine.SPI(1, baudrate=4_000_000, sck=machine.Pin(board.LCD_SCLK), mosi=machine.Pin(board.LCD_SDIN))
        self.dc = machine.Pin(board.LCD_DC, machine.Pin.OUT)
        self.ce = machine.Pin(board.LCD_SCE, machine.Pin.OUT, value=1)
        self.rst = machine.Pin(board.LCD_RES, machine.Pin.OUT, value=1)
        self.rst(0)
        time.sleep_ms(10)
        self.rst(1)
        self.cmd(0x21, 0x80 | board.LCD_VOP, 0x04, 0x14, 0x20, 0x0C)

    _HOME = bytes((0x80, 0x40))   # cursore a 0,0: comando di ogni fotogramma, senza allocare

    def cmd(self, *c):
        self.dc(0)
        self.ce(0)
        self.spi.write(bytes(c))
        self.ce(1)

    def show(self, buf):
        self.dc(0)
        self.ce(0)
        self.spi.write(self._HOME)
        self.ce(1)
        self.dc(1)
        self.ce(0)
        self.spi.write(buf)
        self.ce(1)


class Keypad:
    def __init__(self):
        # open-drain: due tasti della stessa colonna non mettono in corto due uscite (prima: tasti fantasma)
        self.rows = [machine.Pin(p, machine.Pin.OPEN_DRAIN, value=1) for p in board.KEY_ROWS]
        self.cols = [machine.Pin(p, machine.Pin.IN, machine.Pin.PULL_UP) for p in board.KEY_COLS]
        self.state = set()

    def scan(self):
        now = set()
        for r, rp in enumerate(self.rows):
            rp(0)
            time.sleep_us(5)      # fili lunghi del banco: la colonna ha il tempo di assestarsi
            for c, cp in enumerate(self.cols):
                if not cp():
                    k = board.KEYMAP[r][c]
                    if k:
                        now.add(k)
            rp(1)
        ev = [('down', k) for k in now - self.state] + [('up', k) for k in self.state - now]
        self.state = now
        return ev


try:
    @micropython.viper
    def _alti(a: ptr16, o: ptr16, n: int) -> int:
        """Slot da 32 bit -> campioni da 16 (la meta' alta); restituisce max - min. In viper: in Python
        occupava un quinto del chip mentre si parla."""
        lo = 32767
        hi = -32768
        i = 0
        while i < n:
            v = a[2 * i + 1]
            o[i] = v
            if v > 32767:
                v -= 65536
            if v < lo:
                lo = v
            if v > hi:
                hi = v
            i += 1
        return hi - lo
except NameError:                                # test sul PC: niente viper
    def _alti(a, o, n):
        import array
        h = array.array('h', bytes(a))[1::2]
        o[:] = h.tobytes()
        return max(h) - min(h)


class Audio:
    """MAX98357A (uscita) e INMP441 (microfono) sullo stesso bus I2S: BCLK e WS in comune.
    Suona o ascolta, mai insieme: l'I2S si riconfigura a ogni cambio. Tutto non bloccante (irq):
    il ciclo del telefono continua a disegnare e a leggere i tasti mentre suona o registra."""
    CHUNK = 2048            # byte per giro di DMA (TX: 1024 campioni a 16 bit; RX: 512 campioni a 32 bit)
    MAX_REC_S = 12          # oltre si smette di registrare (12 s di voce = 384 KB, stanno in PSRAM)

    def __init__(self):
        self.I2S = machine.I2S              # AttributeError se il firmware non ha l'I2S: niente audio
        self.dev = None
        self.mode = ''                      # '' | 'tx' | 'rx'
        self.rate = board.AUDIO_RATE
        self.out = None                     # memoryview di cio' che resta da suonare
        self.idle_at = 0
        self.rec = None                     # bytearray PCM 16 bit mono, durante la registrazione
        self.level = 0
        self.rx_buf = None
        self.toni = {}
        self.onda = None

    def _open(self, mode, rate):
        if self.mode == mode and self.rate == rate:
            return
        self.close()
        I2S = self.I2S
        if mode == 'tx':
            self.dev = I2S(0, sck=machine.Pin(board.I2S_BCLK), ws=machine.Pin(board.I2S_WS),
                           sd=machine.Pin(board.I2S_DOUT), mode=I2S.TX, bits=16, format=I2S.MONO,
                           rate=rate, ibuf=self.CHUNK * 4)
        else:
            # INMP441: dato a 24 bit dentro uno slot da 32 (con 16 il microfono non riceve abbastanza clock)
            self.dev = I2S(0, sck=machine.Pin(board.I2S_BCLK), ws=machine.Pin(board.I2S_WS),
                           sd=machine.Pin(board.I2S_DIN), mode=I2S.RX, bits=32, format=I2S.MONO,
                           rate=rate, ibuf=self.CHUNK * 8)
        self.mode, self.rate = mode, rate
        self.dev.irq(self._tx_done if mode == 'tx' else self._rx_done)

    def close(self):
        if self.dev:
            try:
                self.dev.deinit()
            except Exception:
                pass
        self.dev, self.mode, self.out = None, '', None
        # DIN dell'amplificatore fermo a 0: senza clock il MAX98357A si spegne da solo (niente fruscio)
        try:
            machine.Pin(board.I2S_DOUT, machine.Pin.OUT, value=0)
        except Exception:
            pass

    # --- uscita ---
    def play(self, pcm, rate=None):
        """pcm: bytes PCM 16 bit mono little endian. Interrompe quello che stava suonando."""
        if self.mode == 'rx':
            return                           # mentre si parla al microfono l'altoparlante tace
        self._open('tx', rate or board.AUDIO_RATE)
        first = self.out is None
        self.out = memoryview(pcm)
        if first:
            self._feed()

    def _feed(self):
        o = self.out
        if o is None or not self.dev:
            return
        if not len(o):
            self.out = None
            self.idle_at = time.ticks_ms()
            return
        n = min(len(o), self.CHUNK)
        self.out = o[n:]
        self.dev.write(o[:n])                # con irq attivo ritorna subito: il DMA copia, poi _tx_done

    def _tx_done(self, _):
        self._feed()

    def tone(self, freq, ms, vol=3):
        import struct
        a = min(3, max(1, vol)) * 2600       # ~ -12 dB al volume massimo: il 30 mm da 0,5 W non si rovina
        half = max(1, self.rate // (2 * max(20, freq)))
        period = struct.pack('<h', a) * half + struct.pack('<h', -a) * half
        n = max(1, (self.rate * ms // 1000) // (2 * half))
        self.play(period * n)

    def tone2(self, f1, f2, ms, vol=3):
        """Due note insieme (toni dei tasti). Calcolate una volta per tasto e volume, poi ricordate."""
        k = (f1, f2, ms, min(3, max(1, vol)))
        pcm = self.toni.get(k)
        if pcm is None:
            import array
            from math import sin, pi
            sr, vol = board.AUDIO_RATE, k[3] * 1300                # somma = stesso picco di tone()
            n = sr * ms // 1000
            if not self.onda:                                      # un giro di seno: niente virgola mobile per campione
                self.onda = array.array('h', (int(4096 * sin(2 * pi * i / 256)) for i in range(256)))
            o, w1, w2 = self.onda, (f1 << 16) // sr, (f2 << 16) // sr
            b = array.array('h', bytes(2 * n))
            for i in range(n):
                b[i] = (o[(w1 * i >> 8) & 255] + o[(w2 * i >> 8) & 255]) * vol >> 12
            for i in range(48):                                    # 3 ms di salita e discesa: senza, si sente uno schiocco
                b[i] = b[i] * i // 48
                b[n - 1 - i] = b[n - 1 - i] * i // 48
            pcm = self.toni[k] = bytes(b)
        self.play(pcm)

    def busy(self):
        return self.out is not None

    # --- microfono ---
    def rec_start(self):
        self._open('rx', board.AUDIO_RATE)
        self.rec = bytearray()
        self.rx_buf = bytearray(self.CHUNK)
        self.dev.readinto(self.rx_buf)        # non bloccante: _rx_done quando e' pieno

    def _rx_done(self, _):
        if self.rec is None or not self.dev:
            return
        # i 16 bit alti dello slot da 32, senza guadagno: appena acceso l'INMP441 ha una deriva lenta grande
        # quanto tutta la scala (misurato 27/12: ~2 s) e con >> 14 la voce finiva tagliata. La deriva la toglie il bridge
        o = bytearray(len(self.rx_buf) // 2)
        pk = _alti(self.rx_buf, o, len(o) // 2) // 2     # ampiezza senza la deriva
        self.rec.extend(o)
        self.level = min(100, pk * 100 // 3000)    # tacche "ti ascolto" dell'assistente: si vede se sente
        if len(self.rec) >= self.MAX_REC_S * board.AUDIO_RATE * 2:
            return                            # pieno: smette di leggere, rec_stop raccoglie
        self.dev.readinto(self.rx_buf)

    def rec_stop(self):
        pcm, self.rec = self.rec, None
        self.close()
        return bytes(pcm or b'')

    def tick(self):
        # ~200 ms dopo l'ultimo suono l'I2S si spegne: l'amplificatore va in standby e consuma ~2 uA
        if self.mode == 'tx' and self.out is None and time.ticks_diff(time.ticks_ms(), self.idle_at) > 200:
            self.close()


def wav_pcm(data):
    """WAV (PCM 16 bit, mono o stereo) -> (pcm mono, rate). None se non e' un WAV che sappiamo suonare."""
    import struct
    if len(data) < 44 or data[:4] != b'RIFF' or data[8:12] != b'WAVE':
        return None
    i, rate, ch, bits = 12, 16000, 1, 16
    while i + 8 <= len(data):
        tag, size = data[i:i + 4], struct.unpack('<I', data[i + 4:i + 8])[0]
        if tag == b'fmt ':
            fmt, ch, rate = struct.unpack('<HHI', data[i + 8:i + 16])
            bits = struct.unpack('<H', data[i + 22:i + 24])[0]
            if fmt != 1 or bits != 16:
                return None
        elif tag == b'data':
            pcm = data[i + 8:i + 8 + size]
            if ch == 2:                       # stereo: tiene il canale sinistro
                import array
                s = array.array('h', pcm)
                pcm = bytes(array.array('h', (s[k] for k in range(0, len(s), 2))))
            return pcm, rate
        i += 8 + size + (size & 1)
    return None


class SHT40:
    ADDR = 0x44

    def __init__(self, i2c):
        self.i2c = i2c

    def read(self):
        self.i2c.writeto(self.ADDR, b'\xfd')
        time.sleep_ms(10)
        d = self.i2c.readfrom(self.ADDR, 6)
        t = -45 + 175 * ((d[0] << 8) | d[1]) / 65535
        h = -6 + 125 * ((d[3] << 8) | d[4]) / 65535
        return round(t, 1), round(max(0, min(100, h)))


class ESP32Hal:
    def __init__(self):
        self.lcd = PCD8544()
        self.keys = Keypad()
        self.pwr = machine.Pin(board.POWER_KEY, machine.Pin.IN, machine.Pin.PULL_UP)
        self.pwr_down = False
        self.adc = machine.ADC(machine.Pin(board.BAT_ADC))
        self.adc.atten(machine.ADC.ATTN_11DB)
        self.chg = machine.Pin(board.CHG_DET, machine.Pin.IN, machine.Pin.PULL_UP)
        self.spk = machine.PWM(machine.Pin(board.SPEAKER), freq=1000, duty_u16=0)
        self.tone_until = 0
        try:
            self.audio = Audio() if getattr(board, 'I2S_BCLK', None) is not None else None
        except Exception:
            self.audio = None                 # firmware senza I2S: i bip restano sul cicalino
        self._voice = None                    # risultato della richiesta vocale (None = in corso)
        self.bl =machine.PWM(machine.Pin(board.BACKLIGHT), freq=1000, duty_u16=0)
        self.vib = machine.PWM(machine.Pin(board.VIBRA), freq=getattr(board, 'VIBRA_FREQ', 20000), duty_u16=0)
        self.vib_kick = 0
        self.vib_until = 0
        self._req = {}             # richieste di rete in corso in un thread: id -> risultato
        self._req_n = 0
        self.lit_until = 0
        self.wlan = network.WLAN(network.STA_IF)
        self.i2c = machine.I2C(0, scl=machine.Pin(board.I2C_SCL), sda=machine.Pin(board.I2C_SDA), freq=400000)
        found = self.i2c.scan()
        self.sht = SHT40(self.i2c) if SHT40.ADDR in found else None
        self.sd = False
        self._llm = None          # modulo auri_llm, quando c'e'
        self._llm_state = 'off'   # off | load | ready | gen
        self._llm_file = None
        self._llm_got = 0
        self._llm_size = 0
        self._llm_name = ''
        self._llm_text = ''

    def ticks_ms(self):
        # time.ticks_ms() ricomincia da zero ogni ~12,4 giorni: qui un contatore che cresce sempre,
        # cosi' tutto AurI OS puo' sottrarre i tempi senza time.ticks_diff
        t = time.ticks_ms()
        self._mono = getattr(self, '_mono', 0) + time.ticks_diff(t, getattr(self, '_mono_t', t))
        self._mono_t = t
        return self._mono

    def localtime(self):
        return time.localtime(time.time() + board.TZ_OFFSET)

    def events(self):
        if self.lit_until and time.ticks_diff(time.ticks_ms(), self.lit_until) > 0:
            self.bl.duty_u16(0)
            self.lit_until = 0
        if self.tone_until and time.ticks_diff(time.ticks_ms(), self.tone_until) > 0:
            self.spk.duty_u16(0)
            self.tone_until = 0
        if self.audio:
            self.audio.tick()
        if self.vib_kick and time.ticks_diff(time.ticks_ms(), self.vib_kick) > 0:
            self.vib.duty_u16(int(65535 * getattr(board, 'VIBRA_DUTY', 0.42)))  # dopo il colpo d'avvio: ~1,3 V medi
            self.vib_kick = 0
        if self.vib_until and time.ticks_diff(time.ticks_ms(), self.vib_until) > 0:
            self.vib.duty_u16(0)
            self.vib_until = self.vib_kick = 0
        ev = self.keys.scan()
        down = not self.pwr()
        if down != self.pwr_down:
            self.pwr_down = down
            ev.append(('down' if down else 'up', 'power'))
        return ev

    def show(self, buf):
        self.lcd.show(buf)

    def light(self, on, ms=15000):
        # ms < 0: always on
        self.bl.duty_u16(40000 if on else 0)
        self.lit_until = time.ticks_add(time.ticks_ms(), ms) if on and ms >= 0 else 0

    def vibrate(self, ms):
        # non bloccante come il bip: events() spegne il motorino quando e' ora (prima sleep_ms fermava
        # tutto il telefono fino a 300 ms, a fine partita il gioco si congelava)
        # motorino da ~1,3 V: a impulsi come nel 3310 vero, mai fisso a 3,3 V
        duty, kick = getattr(board, 'VIBRA_KICK', (0.75, 40))
        self.vib.duty_u16(int(65535 * duty))
        now = time.ticks_ms()
        self.vib_kick = time.ticks_add(now, min(kick, ms))
        self.vib_until = time.ticks_add(now, ms)

    def beep(self, freq, ms, vol=3):
        # non-blocking: events() switches the tone off when its time is up
        if not vol:
            return
        dove = getattr(board, 'BIP', 'cicalino')
        if self.audio and dove in ('amp', 'entrambi'):
            try:
                self.audio.tone(freq, ms, vol)
            except Exception:
                self.audio = None             # I2S guasto: da qui in poi bip sul cicalino
                dove = 'cicalino'
        if dove in ('cicalino', 'entrambi') or not self.audio:
            self.spk.freq(freq)
            self.spk.duty_u16(vol * 6000)
            self.tone_until = time.ticks_add(time.ticks_ms(), ms)

    def beep2(self, f1, f2, ms, vol=3):
        if not vol:
            return
        if self.audio and getattr(board, 'BIP', 'cicalino') in ('amp', 'entrambi'):
            try:
                return self.audio.tone2(f1, f2, ms, vol)
            except Exception:
                self.audio = None
        self.beep(f2, ms, vol)                # il cicalino suona una nota sola

    def wifi_level(self):
        if not self.wlan.isconnected():
            return 0
        rssi = self.wlan.status('rssi')
        return 4 if rssi > -55 else 3 if rssi > -65 else 2 if rssi > -75 else 1

    def net_info(self):
        ok = self.wlan.active() and self.wlan.isconnected()
        try:
            ssid = self.wlan.config('ssid') if ok else ''
        except Exception:
            ssid = ''
        try:
            import bluetooth   # noqa: F401
            bt = 1
        except ImportError:
            bt = 0
        return {'online': ok, 'tipo': 'wifi' if ok else '', 'eff': '', 'bars': self.wifi_level(),
                'down': 0, 'bt': bt, 'ssid': ssid}

    def wifi_set(self, on):
        self.wlan.active(bool(on))

    def bt_set(self, on):
        try:
            import bluetooth
            bluetooth.BLE().active(bool(on))
        except Exception:
            pass

    # niente loc_*: il Nokia vero non ha un GPS (l'app lo dice)

    def battery(self):
        if not getattr(board, 'BATTERIA', True):
            return 100, False            # a rete: mai 0% (spegnerebbe tutto), mai carica fantasma
        mv = sum(self.adc.read_uv() for _ in range(8)) // 8000 * board.BAT_DIVIDER
        # niente batteria (banco a USB o col caricatore): sotto 2,5 V una cella al litio non esiste,
        # la sua protezione la stacca prima. Si dice "piena, a rete" invece di 0% (che spegnerebbe tutto)
        if mv < 2500:
            return 100, False
        pct = (mv - board.BAT_EMPTY_MV) * 100 // (board.BAT_FULL_MV - board.BAT_EMPTY_MV)
        return int(max(0, min(100, pct))), not self.chg()

    def battery_level(self):
        return min(4, (self.battery()[0] + 12) // 25)

    def track(self, name):
        # anonymous usage counters exist only in the public web simulator
        pass

    def power_off(self):
        # LCD in power-down, everything off, then deep sleep until Power is pressed again.
        import esp32
        self.lcd.cmd(0x24)
        self.bl.duty_u16(0)
        self.spk.duty_u16(0)
        self.vib.duty_u16(0)         # da qui events() non gira piu': il motorino resterebbe acceso
        self.vib_until = self.vib_kick = 0
        if self.audio:
            self.audio.close()
        self.wlan.active(False)
        while not self.pwr():
            time.sleep_ms(10)
        esp32.wake_on_ext0(self.pwr, esp32.WAKEUP_ALL_LOW)
        machine.deepsleep()

    def sensors(self):
        out = {}
        if self.sht:
            out['temperature'], out['humidity'] = self.sht.read()
        return out

    def mic_level(self):
        a = self.audio
        return a.level if a and a.mode == 'rx' else -1

    # --- voce: INMP441 -> PCM 16 kHz -> bridge (stesso formato del simulatore web, auri-io.js) ---
    def voice_start(self):
        if not self.audio:
            return False
        self._voice = None
        try:
            self.audio.rec_start()
            return True
        except Exception as e:
            self._voice = {'error': 'Microfono: ' + (str(e) or 'I2S')}
            return True

    def voice_stop(self, url, params, token):
        if self._voice is not None:           # errore gia' all'avvio
            return
        pcm = self.audio.rec_stop() if self.audio else b''
        # INMP441 staccato o senza corrente: SD resta fermo e arrivano solo zeri (o quasi)
        if len(pcm) < board.AUDIO_RATE // 5 or not any(pcm[i] not in (0, 255) for i in range(1, len(pcm), 97)):
            self._voice = {'error': 'Audio vuoto: controlla il microfono'}
            return
        import binascii
        body = dict(params)
        body['audio'] = binascii.b2a_base64(pcm).decode().strip()
        body['rate'] = board.AUDIO_RATE
        del pcm
        self._voice_rid = self.request_start('POST', url, body, token)
        self._voice = None

    def voice_poll(self):
        if self._voice is not None:
            r, self._voice = self._voice, None
            return r
        rid = getattr(self, '_voice_rid', None)
        if rid is None:
            return None
        got = self.request_poll(rid)
        if got is None:
            return None
        self._voice_rid = None
        r, err = got
        if err or not isinstance(r, dict):
            return {'error': 'Bridge: ' + (err or 'risposta strana')}
        a = r.pop('audio', None)
        if a and self.audio:                  # la risposta parlata di AurI esce dall'altoparlante
            try:
                import binascii
                w = wav_pcm(binascii.a2b_base64(a))
                if w:
                    self.audio.play(w[0], w[1])   # gia' a volume ridotto dal bridge (voice_gain)
            except Exception:
                pass
        return r

    # --- microSD -------------------------------------------------------
    def sd_mount(self):
        """Monta la microSD su /sd. Ci stanno i pesi del cervello e, volendo, tutto AurI OS."""
        if self.sd:
            return True
        # senza scheda non si riprova a ogni chiamata: l'inizializzazione della SD costa tempo
        if getattr(self, '_sd_fallita', None) is not None and time.ticks_diff(time.ticks_ms(), self._sd_fallita) < 30000:
            return False
        try:
            import os
            sd = machine.SDCard(slot=2, sck=machine.Pin(board.SD_SCK), mosi=machine.Pin(board.SD_MOSI),
                                miso=machine.Pin(board.SD_MISO), cs=machine.Pin(board.SD_CS))
            os.mount(sd, '/sd')
            self.sd = True
        except Exception as e:
            print('microSD:', e)
            self._sd_fallita = time.ticks_ms()
        return self.sd

    def ritornelli_dir(self):
        """Archivio dei ritornelli sulla microSD (tools/melodie/archivio.py lo prepara sul PC)."""
        return board.SD_RITORNELLI if self.sd_mount() else None

    def _llm_files(self):
        """(modello, tokenizer) sulla microSD, oppure None. Ricordato: prima si leggeva la SD 3-4 volte a fotogramma."""
        c = getattr(self, '_llm_f', 0)
        if c != 0:
            return c
        self._llm_f = f = self._llm_files_sd()
        return f

    def _llm_files_sd(self):
        if not self.sd_mount():
            return None
        import os
        try:
            nomi = os.listdir(board.SD_DIR)
        except OSError:
            return None
        modello = next((n for n in nomi if n.endswith('.bin') and 'tok' not in n), None)
        tok = next((n for n in nomi if n.endswith('.bin') and 'tok' in n), None)
        if not modello or not tok:
            return None
        return (board.SD_DIR + '/' + modello, board.SD_DIR + '/' + tok)

    # --- cervello locale (modulo C auri_llm + pesi dalla microSD) --------
    # --- fotocamera del Nokia (OV2640 sulla porta DVP, modulo micropython-camera-API) ---
    # Il sensore da' gia' la scala di grigi a 160x120: qui si riduce a 84x48 e si fa il dithering.
    def cam_ok(self):
        if getattr(self, '_cam_ok', None) is None:
            try:
                import camera   # noqa: F401
                self._cam_ok = hasattr(board, 'CAM_PINS')
            except ImportError:
                self._cam_ok = False
        return self._cam_ok

    def cam_start(self):
        self._cam_err, self._cam_modo, self._cam_buf = '', 0, bytearray(504)
        try:
            from camera import Camera, PixelFormat, FrameSize
            p = board.CAM_PINS
            self._cam = Camera(data_pins=p['data'], vsync_pin=p['vsync'], href_pin=p['href'],
                               sda_pin=p['sda'], scl_pin=p['scl'], pclk_pin=p['pclk'], xclk_pin=p['xclk'],
                               xclk_freq=20_000_000, pixel_format=PixelFormat.GRAYSCALE,
                               frame_size=FrameSize.QQVGA, fb_count=2)
        except Exception:
            self._cam, self._cam_err = None, 'no_cam'

    def cam_stop(self):
        if getattr(self, '_cam', None):
            try:
                self._cam.deinit()
            except Exception:
                pass
        self._cam = None

    def cam_switch(self):
        pass        # una sola fotocamera

    def cam_mode(self, m):
        self._cam_modo = m

    def cam_poll(self):
        cam = getattr(self, '_cam', None)
        if not cam:
            return {'on': False, 'busy': False, 'err': getattr(self, '_cam_err', 'no_cam'), 'facing': 'environment', 'frame': None}
        from auri.dither import da_grigi
        img = cam.capture()
        f = da_grigi(img, 160, 120, self._cam_modo, False, self._cam_buf) if img else None
        return {'on': True, 'busy': False, 'err': '', 'facing': 'environment', 'frame': f}

    def ai_ok(self):
        if self._llm is None:
            try:
                import auri_llm
                self._llm = auri_llm
            except ImportError:
                self._llm = False     # firmware senza il modulo: si usa il bridge
        return bool(self._llm) and self._llm_files() is not None

    def ai_models(self):
        f = self._llm_files()
        if not f:
            return []
        import os
        kb = os.stat(f[0])[6] // 1024
        nome = f[0].split('/')[-1].replace('.bin', '')
        return [[nome, nome[:12], max(1, kb // 1024)]]

    def ai_start(self, model=''):
        """Carica i pesi dalla microSD alla PSRAM, un pezzo per giro: il telefono resta vivo."""
        f = self._llm_files()
        if not f or not self._llm:
            return
        import os
        import gc
        try:
            self._llm_name = f[0].split('/')[-1].replace('.bin', '')[:12]
            self._llm_size = os.stat(f[0])[6]
            gc.collect()
            if self._llm_size > gc.mem_free() - 512 * 1024:      # non ci sta: errore chiaro, mai un blocco
                raise MemoryError('modello troppo grande')
            self._llm.tokenizer(open(f[1], 'rb').read())
            self._llm.begin(self._llm_size)
            self._llm_file = open(f[0], 'rb')
            self._llm_got = 0
            self._llm_state = 'load'
        except Exception as e:
            print('cervello:', e)
            self._llm_f = 0                   # la SD si rilegge al prossimo tentativo
            self._llm_state = 'err'
            self._llm_text = str(e)

    def _llm_feed(self):
        buf = getattr(self, '_llm_buf', None)
        if buf is None:
            buf = self._llm_buf = bytearray(16384)     # uno solo, riusato: niente GC a ogni pezzo
        n = self._llm_file.readinto(buf)
        if not n:
            self._llm_file.close()
            self._llm_file = None
            try:
                self._llm.end()
                self._llm_state = 'ready'
            except Exception as e:
                print('cervello:', e)
                self._llm_state = 'off'
            return
        self._llm.feed(buf if n == len(buf) else memoryview(buf)[:n])
        self._llm_got += n

    def ai_info(self):
        if self._llm_state == 'load' and self._llm_file:
            self._llm_feed()
        pct = 100 * self._llm_got // self._llm_size if self._llm_size else 0
        return {'phase': self._llm_state, 'pct': pct, 'name': self._llm_name or 'microSD',
                'mb': max(1, self._llm_size // 1048576),
                'error': self._llm_text if self._llm_state == 'err' else ''}

    def ai_ask(self, messages, opts=None):
        if self._llm_state not in ('ready', 'gen'):
            return 'cervello non pronto'
        testo = ''
        for m in messages:
            if m.get('role') == 'user':
                testo = m.get('content', '')
        try:
            self._llm.start(testo, 0.9, 0.9, int((opts or {}).get('max_tokens', 120)), time.ticks_ms())
        except Exception as e:
            return str(e)
        self._llm_text = ''
        self._llm_state = 'gen'
        return ''

    def ai_poll(self):
        """Un pezzo di testo per giro (ognuno ~100 ms sull'ESP32): con due il passo superava i 200 ms e
        le pressioni lunghe (spegnimento, C) non scattavano piu' durante la risposta."""
        if self._llm_state == 'gen':
            for _ in range(1):
                p = self._llm.next()
                if p is None:
                    self._llm_state = 'ready'
                    break
                self._llm_text += p
        return {'text': self._llm_text, 'done': 0 if self._llm_state == 'gen' else 1, 'error': ''}

    def ai_stop(self):
        if self._llm:
            self._llm.stop()
        if self._llm_state == 'gen':
            self._llm_state = 'ready'

    def random(self, n):
        return random.getrandbits(16) % n

    def sleep_ms(self, ms):
        time.sleep_ms(ms)

    def running(self):
        return True

    def request(self, method, url, body=None, token=None):
        import requests
        h = {'Content-Type': 'application/json'}
        if token:
            h['Authorization'] = 'Bearer ' + token
        # timeout: se il bridge tarda (modello che si carica) il telefono non resta bloccato per minuti;
        # l'eccezione arriva all'app, che mostra "bridge non raggiungibile"
        try:
            r = requests.request(method, url, data=json.dumps(body) if body is not None else None,
                                 headers=h, timeout=REQ_TIMEOUT_S)
        except TypeError:       # requests vecchio, senza timeout
            r = requests.request(method, url, data=json.dumps(body) if body is not None else None, headers=h)
        try:
            return r.json()
        finally:
            r.close()

    # Richieste che non bloccano (classifica, ecc.): partono in un thread, il ciclo principale continua a
    # disegnare e a leggere i tasti. auri/net.py le usa da sole quando la HAL le ha.
    def request_start(self, method, url, body=None, token=None):
        import _thread
        if sum(1 for v in self._req.values() if v is None) >= 2:
            raise OSError('rete occupata')      # ogni thread con TLS costa ~40 KB: non piu' di 2 insieme
        if len(self._req) > 8:                  # risultati mai ritirati (app chiusa prima): si buttano
            for k in [k for k, v in self._req.items() if v is not None]:
                del self._req[k]
        self._req_n += 1
        rid = self._req_n
        self._req[rid] = None

        def lavora():
            try:
                self._req[rid] = (self.request(method, url, body, token), '')
            except Exception as e:
                self._req[rid] = (None, str(e) or 'rete')
        try:
            _thread.stack_size(16 * 1024)       # TLS (mbedtls) + json non stanno nei ~5 KB di default
        except Exception:
            pass
        try:
            _thread.start_new_thread(lavora, ())
        except Exception:
            lavora()              # niente thread: almeno funziona (bloccando)
        return rid

    def request_poll(self, rid):
        r = self._req.get(rid)
        if r is not None:
            del self._req[rid]
        return r

    def load(self, name, default):
        try:
            with open('/data/' + name + '.json') as f:
                return json.load(f)
        except (OSError, ValueError):
            return default

    def save(self, name, obj):
        import os
        try:
            os.mkdir('/data')
        except OSError:
            pass
        # prima un file a parte, poi il cambio di nome: se si stacca la USB a meta' restano i dati vecchi
        p = '/data/' + name + '.json'
        with open(p + '.tmp', 'w') as f:
            json.dump(obj, f)
        os.rename(p + '.tmp', p)
