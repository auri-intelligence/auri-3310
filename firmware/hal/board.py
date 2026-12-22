# Bench wiring (fase F1): ESP32-S3-DevKitC-1 N16R8 + INMP441 + MAX98357A comprati, piu' i pezzi ORIGINALI
# del 3310 smontato: display (stesso controller PCD8544 del modulo 5110), tastiera, motorino e cicalino.
# Lo schema completo, filo per filo, e' nel banco 3D (firmware/web/banco3d.html).
# Will change when the real AurI-3310 board exists.
LCD_SCLK = 12
LCD_SDIN = 11
LCD_DC = 9
LCD_SCE = 10
LCD_RES = 8
LCD_VOP = 0x38

BACKLIGHT = 7        # -> 1 kohm -> base 2N2222A; il transistor chiude a massa i LED (alto = acceso). Pochi mA: 1 kohm basta.
                     # Prima di mettere i 100 ohm su LED+, guardare se sulla scheda vecchia c'e' gia' la sua resistenza (R406).
VIBRA = 6            # -> 330 ohm -> base 2N2222A (115-150 mA: con 1 kohm il transistor non si chiude bene);
                     # motorino tra 3,3 V e collettore, diodo 1N5817 in antiparallelo (catodo sul +)
# Il motorino ORIGINALE e' da circa 1,3 V: come nel telefono vero (manuali di servizio Nokia) si pilota a impulsi
# dalla tensione piu' alta. Media = 3,1 V x 0,42 ~ 1,3 V; all'avvio un colpo piu' forte per farlo partire.
VIBRA_FREQ = 20000   # sopra l'udibile: niente fischio
VIBRA_DUTY = 0.42
VIBRA_KICK = (0.75, 40)  # (duty, ms) per vincere l'attrito iniziale

KEY_ROWS = (15, 16, 17, 18)
KEY_COLS = (4, 5, 13, 14)
# Tastiera ORIGINALE del 3310: 16 tasti su 4 righe x 4 colonne, 8 fili saldati sulle piste della scheda vecchia.
# L'ordine reale lo trova il collaudo: import collaudo; collaudo.tasti() -> righe pronte da incollare qui sotto.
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
SPEAKER = 47         # cicalino ORIGINALE del 3310 via 330 ohm -> 2N2222A + 1N5817: bip di riserva

# Audio I2S: MAX98357A (altoparlante 8 ohm 0,5 W 30 mm) e microfono INMP441 sullo STESSO bus.
# MAX98357A: GAIN scollegato = 9 dB; SD_MODE deve stare ALTO (le schedine hanno gia' la resistenza verso VIN:
# se non suona, SD_MODE a 3,3 V). 10 uF + 100 nF (o un elettrolitico 100-470 uF) vicino a VIN/GND.
# INMP441: 100 kohm da SD a GND se la schedina non ce l'ha (l'uscita va in alta impedenza tra un dato e l'altro).
# A 16 kHz: in ascolto BCLK = 1,024 MHz (2 slot da 32 bit), in uscita 512 kHz (2 slot da 16 bit).
# BCLK e WS vanno a entrambi; l'ESP32 suona o ascolta, mai insieme (push-to-talk), e riconfigura l'I2S.
# Le uscite stanno su 45/46 (pin di avvio): all'accensione amplificatore e microfono li vedono solo come
# ingressi, quindi non li tirano ne' su ne' giu' e l'ESP32 parte normale. L'ingresso del microfono su 48.
I2S_BCLK = 42        # -> MAX98357A BCLK e INMP441 SCK
I2S_WS = 46          # -> MAX98357A LRC e INMP441 WS
I2S_DOUT = 45        # -> MAX98357A DIN
I2S_DIN = 48         # <- INMP441 SD (L/R a massa = canale sinistro). Sulle DevKitC-1 v1.0 qui c'e' anche il LED RGB:
                     # mentre si registra puo' accendersi a caso, non fa danni (il suo ingresso non tira la linea).
AUDIO_RATE = 16000   # 16 kHz: basta per la voce e per i bip, poca RAM
# Dove vanno i bip: 'amp' (altoparlante), 'cicalino' (GPIO 47) o 'entrambi'
BIP = 'amp'
# La voce di AurI arriva dal bridge gia' a -6 dB (voice_gain 0,5 nella config del bridge): picco sotto ~0,2 W

# microSD (SPI): ci stanno il cervello locale e, volendo, tutto AurI OS.
# Pin di banco, da confermare sul prototipo H0.
# NON 33-37: sulla N16R8 (e N8R8) sono della PSRAM ottale. Bus SPI3 (per machine.SDCard e' slot=2; slot=3 e' lo SPI2): lo SPI2 e' gia' del display.
SD_SCK = 39
SD_MOSI = 38
SD_MISO = 40
SD_CS = 41
# Fotocamera OV2640 (porta DVP 8 bit): pin da fissare in fase H0, finche' manca CAM_PINS l'app dice "Niente camera".
# CAM_PINS = {'data': [..8 pin..], 'vsync': , 'href': , 'pclk': , 'xclk': , 'sda': , 'scl': }
SD_DIR = '/sd/auri/cervello'     # dove stanno modello.bin e tokenizer.bin
SD_RITORNELLI = '/sd/auri/ritornelli'   # archivio dei ritornelli (tools/melodie/archivio.py)

TZ_OFFSET = 3600
