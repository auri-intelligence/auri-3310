"""Collaudo del banco, un pezzo alla volta: si usa appena arrivano i componenti, prima di AurI OS.

Dal PC:  py -m mpremote repl     poi Ctrl-C (ferma AurI) e:
  import collaudo
  collaudo.scheda()        memoria e PSRAM            collaudo.luce()          retroilluminazione
  collaudo.schermo()       display e contrasto        collaudo.vibra()         motorino
  collaudo.tasti()         trova righe e colonne      collaudo.cicalino()      cicalino originale
  collaudo.altoparlante()  MAX98357A                  collaudo.microfono()     INMP441
  collaudo.sd()            microSD (fase 2)           collaudo.wifi()          rete dal config.json
Ogni prova usa solo i suoi pin (hal/board.py): si puo' collegare e provare un modulo per volta.
"""
import time
from hal import board

TASTI = ('1', '2', '3', '4', '5', '6', '7', '8', '9', '*', '0', '#', 'navi', 'c', 'up', 'down')


def scheda():
    import gc
    import os
    gc.collect()
    libera = gc.mem_free() // 1024
    print(os.uname().machine, '- MicroPython', os.uname().release)
    print('Memoria libera: %d KB' % libera)
    ok = libera > 2000
    print('OK: PSRAM accesa' if ok else 'NO: PSRAM spenta. Serve il firmware ESP32_GENERIC_S3 variante SPIRAM_OCT')
    return ok


def schermo():
    """Disegna bordo e scacchiera, poi prova i contrasti: ci si ferma su quello che si legge meglio."""
    from hal.esp32 import PCD8544
    lcd = PCD8544()
    b = bytearray(504)
    for x in range(84):
        for p in range(6):
            b[p * 84 + x] = 0x0F if (x // 4) % 2 else 0xF0
        b[x] |= 1
        b[420 + x] |= 0x80
    for p in range(6):
        b[p * 84] = b[p * 84 + 83] = 0xFF
    lcd.show(b)
    print('Si deve vedere una scacchiera col bordo. Schermo vuoto o tutto nero = contrasto o fili.')
    v = board.LCD_VOP
    while True:
        lcd.cmd(0x21, 0x80 | v, 0x20)
        r = input('contrasto 0x%02X   + / - per cambiare, Invio se va bene: ' % v).strip()
        if not r:
            break
        v = max(0x20, min(0x60, v + (2 if r[0] == '+' else -2)))
    print('In hal/board.py:  LCD_VOP = 0x%02X' % v)
    return v


def deduci(coppie):
    """coppie: {tasto: (pin, pin)}. Divide i pin in righe e colonne e costruisce la KEYMAP.
    ValueError se le coppie non formano una matrice (filo in corto o tasto letto male)."""
    lato = {}
    vicini = {}
    for a, b in coppie.values():
        vicini.setdefault(a, []).append(b)
        vicini.setdefault(b, []).append(a)
    for inizio in sorted(vicini):
        if inizio in lato:
            continue
        lato[inizio] = 0
        coda = [inizio]
        while coda:
            p = coda.pop()
            for q in vicini[p]:
                if q not in lato:
                    lato[q] = 1 - lato[p]
                    coda.append(q)
                elif lato[q] == lato[p]:
                    raise ValueError('i pin %d e %d non possono stare sullo stesso lato' % (p, q))
    righe = tuple(sorted(p for p in lato if lato[p] == 0))
    colonne = tuple(sorted(p for p in lato if lato[p] == 1))
    mappa = [[None] * len(colonne) for _ in righe]
    for k, (a, b) in coppie.items():
        r, c = (a, b) if lato[a] == 0 else (b, a)
        i, j = righe.index(r), colonne.index(c)
        if mappa[i][j]:
            raise ValueError('%s e %s risultano lo stesso contatto' % (mappa[i][j], k))
        mappa[i][j] = k
    return righe, colonne, tuple(tuple(r) for r in mappa)


def _contatti(pins):
    """Coppie di pin che si toccano adesso: un pin a massa per volta, si guarda chi lo segue."""
    trovate = set()
    for a in pins:
        pins[a](0)
        time.sleep_us(20)
        for b in pins:
            if b != a and not pins[b]():
                trovate.add((min(a, b), max(a, b)))
        pins[a](1)
        time.sleep_us(20)
    return trovate


def tasti(attesa_s=20):
    """Gli 8 fili della tastiera possono stare in qualunque ordine sugli 8 GPIO: si preme un tasto per
    volta e il programma scrive KEY_ROWS, KEY_COLS e KEYMAP da incollare in hal/board.py."""
    import machine
    P = machine.Pin
    pins = {n: P(n, P.OPEN_DRAIN, P.PULL_UP, value=1) for n in board.KEY_ROWS + board.KEY_COLS}
    fissi = _contatti(pins)
    if fissi:
        print('NO: senza premere niente questi GPIO si toccano gia\':', sorted(fissi))
        return None
    coppie = {}
    for k in TASTI:
        print('Tieni premuto il tasto  %s ' % k)
        fine = time.ticks_add(time.ticks_ms(), attesa_s * 1000)
        preso = None
        while time.ticks_diff(fine, time.ticks_ms()) > 0:
            c = _contatti(pins)
            time.sleep_ms(30)
            if len(c) == 1 and c == _contatti(pins):     # due letture uguali: niente rimbalzi
                preso = c.pop()
                break
        if not preso:
            print('   non sentito, salto (filo staccato?)')
            continue
        coppie[k] = preso
        print('   GPIO %d + %d. Lascia.' % preso)
        while _contatti(pins):
            time.sleep_ms(30)
    mancano = [k for k in TASTI if k not in coppie]
    if mancano:
        print('NO: tasti non sentiti:', ' '.join(mancano), '- controlla i fili e ripeti collaudo.tasti()')
        return None
    try:
        r, c, m = deduci(coppie)
    except ValueError as e:
        print('NO:', e, '- ripeti collaudo.tasti()')
        return None
    print('\nOK. Da incollare in hal/board.py:\n')
    print('KEY_ROWS =', r)
    print('KEY_COLS =', c)
    print('KEYMAP = (')
    for riga in m:
        print('    %s,' % (riga,))
    print(')')
    return r, c, m


def _pwm(pin, freq, duty, ms):
    import machine
    p = machine.PWM(machine.Pin(pin), freq=freq, duty_u16=int(65535 * duty))
    try:
        time.sleep_ms(ms)
    finally:                 # anche con Ctrl-C: transistor, motorino e cicalino non restano accesi
        p.duty_u16(0)
        p.deinit()
        machine.Pin(pin, machine.Pin.OUT, value=0)


def luce():
    print('La luce deve salire in tre passi.')
    for d in (0.15, 0.4, 0.8):
        _pwm(board.BACKLIGHT, 1000, d, 800)


def vibra():
    """Motorino originale (~1,3 V): sempre a impulsi, mai fisso a 3,3 V."""
    print('Tre vibrazioni brevi. Se il transistor scotta, stacca e controlla diodo e collettore.')
    for _ in range(3):
        _pwm(board.VIBRA, board.VIBRA_FREQ, board.VIBRA_KICK[0], board.VIBRA_KICK[1])
        _pwm(board.VIBRA, board.VIBRA_FREQ, board.VIBRA_DUTY, 250)
        time.sleep_ms(300)


def cicalino():
    print('Tre note dal cicalino originale.')
    for f in (1047, 1319, 1568):
        _pwm(board.SPEAKER, f, 0.25, 180)


def altoparlante():
    from hal.esp32 import Audio
    print('Tre note dall\'altoparlante. Silenzio = SD_MODE del MAX98357A a 3,3 V, poi BCLK/LRC/DIN.')
    a = Audio()
    try:
        for f in (523, 659, 784):
            a.tone(f, 300, 2)
            time.sleep_ms(400)
    finally:
        a.close()


def microfono(secondi=5):
    from hal.esp32 import Audio
    print('Parla: le tacche si devono muovere.')
    a = Audio()
    picco = 0
    try:
        a.rec_start()
        for _ in range(secondi * 10):
            time.sleep_ms(100)
            picco = max(picco, a.level)
            print('#' * (a.level // 4) or '.')
    finally:
        a.rec_stop()
    print('OK' if picco > 8 else 'NO: silenzio. Controlla L/R a massa, SD sul GPIO %d, VDD a 3,3 V' % board.I2S_DIN)
    return picco


def sd():
    import machine
    import os
    P = machine.Pin
    try:
        card = machine.SDCard(slot=2, sck=P(board.SD_SCK), mosi=P(board.SD_MOSI), miso=P(board.SD_MISO), cs=P(board.SD_CS))
    except OSError as e:
        print('NO:', e)
        return False
    try:
        os.mount(card, '/sd')
        print('OK: %d MB, file:' % (card.info()[0] // 1048576), os.listdir('/sd'))
        os.umount('/sd')
        return True
    except OSError as e:
        print('NO:', e, '- scheda FAT32? fili? modulo a 3,3 V?')
        return False
    finally:
        card.deinit()


def wifi(attesa_s=15):
    import json
    import network
    with open('config.json') as f:
        c = json.load(f)
    w = network.WLAN(network.STA_IF)
    w.active(True)
    if not w.isconnected():
        w.connect(c['wifi_ssid'], c['wifi_password'])
    for _ in range(attesa_s * 2):
        if w.isconnected():
            print('OK: IP %s, segnale %d dBm' % (w.ifconfig()[0], w.status('rssi')))
            return True
        time.sleep_ms(500)
    print('NO: non si collega. Nome e password giusti? La rete deve essere a 2,4 GHz')
    return False
