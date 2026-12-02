# Bench wiring (fase F1): i pezzi esatti dell'ordine AliExpress del 01/12/2026.
# ESP32-S3-DevKitC-1 N16R8 + modulo Nokia 5110 + tastiera a membrana 4x4 + INMP441 + MAX98357A.
# Lo schema completo, filo per filo, e' nel banco 3D (firmware/web/banco3d.html).
# Will change when the real AurI-3310 board exists.
LCD_SCLK = 12
LCD_SDIN = 11
LCD_DC = 9
LCD_SCE = 10
LCD_RES = 8
LCD_VOP = 0x38

BACKLIGHT = 7        # -> 1 kohm -> base 2N2222A; il transistor chiude a massa il pin BL del 5110 (alto = acceso)
VIBRA = 6            # -> 1 kohm -> base 2N2222A; motorino + diodo 1N5819 in antiparallelo

KEY_ROWS = (15, 16, 17, 18)
KEY_COLS = (4, 5, 13, 14)
# Tastiera a membrana 4x4 (connettore a 8 fili: R1-R4, C1-C4). Quarta colonna: A = su, B = giu', C = C, D = Navi.
KEYMAP = (
    ('1', '2', '3', 'up'),
    ('4', '5', '6', 'down'),
    ('7', '8', '9', 'c'),
    ('*', '0', '#', 'navi'),
)

I2C_SDA = 1
I2C_SCL = 2

# Bench placeholders until the H0 prototype: to be checked on the real wiring.
POWER_KEY = 0        # BOOT button of the DevKitC, active low; also the deep-sleep wake pin
# Banco senza batteria (USB-C o caricatore originale): GPIO 3 e 21 restano scollegati e non si leggono
# (pin flottanti = percentuali a caso e cariche fantasma). True quando c'e' la batteria col partitore.
BATTERIA = False
BAT_ADC = 3          # battery through a 1:2 divider
BAT_DIVIDER = 2.0
BAT_EMPTY_MV = 3300
BAT_FULL_MV = 4150
CHG_DET = 21         # charger status (e.g. TP4056 CHRG), low while charging
SPEAKER = 47         # cicalino magnetico 12 mm (42 ohm) via 2N2222A + 1N5819: bip di riserva

# Audio I2S: MAX98357A (altoparlante 8 ohm 20 mm) e microfono INMP441 sullo STESSO bus.
# BCLK e WS vanno a entrambi; l'ESP32 suona o ascolta, mai insieme (push-to-talk), e riconfigura l'I2S.
# Le uscite stanno su 45/46 (pin di avvio): all'accensione amplificatore e microfono li vedono solo come
# ingressi, quindi non li tirano ne' su ne' giu' e l'ESP32 parte normale. L'ingresso del microfono su 48.
I2S_BCLK = 42        # -> MAX98357A BCLK e INMP441 SCK
I2S_WS = 46          # -> MAX98357A LRC e INMP441 WS
I2S_DOUT = 45        # -> MAX98357A DIN
I2S_DIN = 48         # <- INMP441 SD (L/R a massa = canale sinistro)
AUDIO_RATE = 16000   # 16 kHz: basta per la voce e per i bip, poca RAM
# Dove vanno i bip: 'amp' (altoparlante), 'cicalino' (GPIO 47) o 'entrambi'
BIP = 'amp'

# microSD (SPI): ci stanno il cervello locale e, volendo, tutto AurI OS.
# Pin di banco, da confermare sul prototipo H0.
# NON 33-37: sulla N8R8 sono della PSRAM ottale. Bus SPI3 (slot=3): lo SPI2 e' gia' del display.
SD_SCK = 39
SD_MOSI = 38
SD_MISO = 40
SD_CS = 41
# Fotocamera OV2640 (porta DVP 8 bit): pin da fissare in fase H0, finche' manca CAM_PINS l'app dice "Niente camera".
# CAM_PINS = {'data': [..8 pin..], 'vsync': , 'href': , 'pclk': , 'xclk': , 'sda': , 'scl': }
SD_DIR = '/sd/auri/cervello'     # dove stanno modello.bin e tokenizer.bin

TZ_OFFSET = 3600
