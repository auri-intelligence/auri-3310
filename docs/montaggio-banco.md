# Quando arrivano i pezzi: montaggio del banco, un passo alla volta

Regola unica: **si collega un pezzo, si collauda, poi si passa al successivo**. I fili si spostano sempre con la USB staccata.
Lo schema 3D è in `firmware/web/banco3d.html`; i numeri dei GPIO stanno in `firmware/hal/board.py`.

Niente di questo è ancora stato provato su una scheda vera: il codice è controllato con un ESP32 simulato.

## 0. Controllo dei pacchi

- ESP32-S3 DevKitC-1: sul modulo deve esserci scritto **N16R8** (o N8R8). Con altre sigle la PSRAM è diversa: fermati.
- INMP441, MAX98357A, altoparlante 8 ohm, 2N2222A, 1N5817, resistenze da 100, 330 e 1000 ohm, breadboard, cavetti, filo 30 AWG.
- Multimetro: serve per i passi 3 e 5.
- **2N2222A: la piedinatura cambia fra i produttori** (E-B-C oppure C-B-E). Guarda il foglio del tuo o misurala col multimetro.

## 1. Solo la scheda, senza fili

```
py -m pip install esptool mpremote
py -m esptool --chip esp32s3 erase_flash
py -m esptool --chip esp32s3 --baud 460800 write_flash 0 ESP32_GENERIC_S3-SPIRAM_OCT-....bin
py tools/installa_nokia.py
```

`erase_flash` cancella tutto quello che c'è sulla scheda. Il firmware si scarica da
[micropython.org](https://micropython.org/download/ESP32_GENERIC_S3/), variante **SPIRAM_OCT**.
Se la scheda non si vede: tieni BOOT, premi RST, lascia BOOT.

Poi `py -m mpremote repl`, Ctrl-C per fermare AurI, e:

```python
import collaudo
collaudo.scheda()
```

## 2. I pezzi, in quest'ordine

| # | Pezzo | Collegamenti | Prova |
|---|---|---|---|
| 1 | Display | RST 8, CE 10, DC 9, DIN 11, CLK 12, VCC **3,3 V**, GND, 1 uF tra VOUT (+) e GND | `collaudo.schermo()` |
| 2 | Tastiera | 8 fili su 15, 16, 17, 18, 4, 5, 13, 14, **in qualunque ordine** | `collaudo.tasti()` |
| 3 | Luce | 7 → 1 kohm → base; collettore ai catodi dei LED, emettitore a GND | `collaudo.luce()` |
| 4 | Altoparlante | BCLK 42, LRC 46, DIN 45, VIN, GND | `collaudo.altoparlante()` |
| 5 | Microfono | SCK 42, WS 46, SD 48, L/R a GND, VDD **3,3 V** | `collaudo.microfono()` |
| 6 | Vibrazione | 6 → 330 ohm → base; motorino tra 3,3 V e collettore; diodo in parallelo, **riga verso 3,3 V** | `collaudo.vibra()` |
| 7 | Cicalino | 47 → 330 ohm → base; diodo come sopra | `collaudo.cicalino()` |
| 8 | microSD (fase 2) | CS 41, MOSI 38, SCK 39, MISO 40, **3,3 V** | `collaudo.sd()` |

- `tasti()` scrive le righe `KEY_ROWS`, `KEY_COLS` e `KEYMAP`: incollale in `hal/board.py` e rilancia l'installatore.
- `schermo()` dà il valore di `LCD_VOP`: stessa cosa.
- Il motorino originale è da circa 1,3 V: **mai attaccarlo diretto a 3,3 V**.

## 3. Prima di dare corrente, ogni volta

- Col multimetro, tra 3,3 V e GND non deve suonare (corto).
- Niente a 5 V su display, microfono, tastiera, microSD o GPIO.
- GPIO 45, 46 e 0 si leggono all'accensione: se la scheda non parte, stacca prima quei tre fili.

## 4. AurI OS

Scrivi Wi-Fi (2,4 GHz), indirizzo e token del bridge in `firmware/config.json`, poi `py tools/installa_nokia.py` e RST.
Per il bridge usa l'indirizzo IP del PC o del Raspberry: è più sicuro del nome `.local`.

`"watchdog": true` si mette solo a telefono chiuso: una volta acceso non si ferma, e riavvierebbe la scheda mentre copi i file.
