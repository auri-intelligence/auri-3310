"""Cover e tasti del modello 3D: forme ricalcate dalla scansione a 600 dpi (docs/scans/cover.png), non la foto.

La scansione ha i riflessi dello scanner stampati nella plastica; qui restano solo le forme. Da ogni forma escono
colore, ruvidita' e un rilievo in millimetri da cui si ricava la normal map.
  tools\\video\\py.cmd tools/rilievo_cover.py
Scrive firmware/web/tex/v2_*.webp e v2.json (contorni in mm). Coordinate del ricalco: 853 x 1999 come il telefono 2D.
"""
import json, os
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import distance_transform_edt as edt, gaussian_filter as sfuma
from scipy.interpolate import splprep, splev

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); T = os.path.join(R, 'firmware', 'web', 'tex')
CW, CH, U, V = 49.8, 116.8, 853, 1999
PX = 20                                   # pixel per mm
W, H = int(CW * PX), int(CH * PX)
K = W / U                                 # ricalco -> pixel
SS = 3                                    # maschere a risoluzione tripla: bordi netti
CX = 416.0                                # asse di simmetria del ricalco


def curva(p, n=400, chiusa=True, s=0):
    p = np.array(p, float)
    if chiusa: p = np.vstack([p, p[:1]])
    tck, _ = splprep(p.T, s=s, per=chiusa); return np.array(splev(np.linspace(0, 1, n, endpoint=not chiusa), tck)).T


def tondo(p, r, n=8):
    """Poligono con gli angoli arrotondati (r = raggio, uno o per vertice)."""
    p = np.array(p, float); o = []
    for i in range(len(p)):
        a, b, c = p[i - 1], p[i], p[(i + 1) % len(p)]; q = r[i] if hasattr(r, '__len__') else r
        u, v = a - b, c - b; lu, lv = np.hypot(*u), np.hypot(*v); q = min(q, lu * .48, lv * .48)
        s, e = b + u / lu * q, b + v / lv * q
        for t in np.linspace(0, 1, n): o.append((1 - t) ** 2 * s + 2 * t * (1 - t) * b + t * t * e)
    return np.array(o)


def ell(cx, cy, a, b, g, n=96, e=2.12):
    t = np.linspace(0, 2 * np.pi, n, endpoint=False); c, s = np.cos(t), np.sin(t)
    x, y = a * np.sign(c) * abs(c) ** (2 / e), b * np.sign(s) * abs(s) ** (2 / e); g = np.radians(g)
    return np.stack([cx + x * np.cos(g) - y * np.sin(g), cy + x * np.sin(g) + y * np.cos(g)], 1)


def masch(poli, w=W, h=H, k=K):
    im = Image.new('L', (w * SS, h * SS)); d = ImageDraw.Draw(im)
    for p in poli: d.polygon([(x * k * SS, y * k * SS) for x, y in p], fill=255)
    return np.asarray(im.resize((w, h), Image.BOX), np.float32) / 255


def dist(m):
    """Distanza con segno in mm: positiva dentro."""
    b = m > .5; return ((edt(b) - edt(~b)) / PX).astype(np.float32)


def grad(a, b, x): t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)


def normali(h, forza=1.0, inv=False):
    gx = cv2.Sobel(h, cv2.CV_32F, 1, 0, ksize=3) / 8 * PX * forza; gy = cv2.Sobel(h, cv2.CV_32F, 0, 1, ksize=3) / 8 * PX * forza
    n = np.stack([-gx, gy, np.ones_like(h)], 2); n /= np.linalg.norm(n, axis=2, keepdims=True)
    return np.uint8(np.clip(n * 127.5 + 127.5, 0, 255))


def salva(a, n, q=90, **k): Image.fromarray(a).save(os.path.join(T, n), quality=q, method=6, **k); print(n, a.shape, os.path.getsize(os.path.join(T, n)) // 1024, 'KB')


def fnt(n, s): return ImageFont.truetype('C:/Windows/Fonts/' + n, int(s))


def scritta(t, font, larga=1.0):
    b = font.getbbox(t); im = Image.new('L', (b[2] - b[0] + 8, b[3] - b[1] + 8)); ImageDraw.Draw(im).text((4 - b[0], 4 - b[1]), t, font=font, fill=255)
    return im.resize((max(1, int(im.width * larga)), im.height), Image.LANCZOS)


def specchio(p): return [(2 * CX - x, y) for x, y in reversed(p)]


# ---------------------------------------------------------------- forme (ricalco)
sin_e = [(300, 27), (225, 31), (160, 42), (125, 66), (105, 105), (92, 160), (80, 230), (68, 310), (57, 400), (49, 500), (44, 600), (42, 700), (47, 800), (60, 900), (91, 1000), (133, 1085), (185, 1155), (240, 1206), (300, 1240), (360, 1257)]
cornice = curva([(CX, 26)] + specchio(sin_e)[::-1] + [(CX, 1263)] + sin_e[::-1], 700)
# curva() vuole un giro solo: destra dall'alto in basso, poi sinistra dal basso in alto
sin_i = [(330, 54), (255, 61), (190, 74), (156, 96), (139, 130), (126, 190), (113, 270), (102, 360), (95, 460), (92, 560), (94, 680), (103, 790), (121, 870), (150, 945), (190, 1000), (229, 1038)]
interna = np.vstack([curva([(229, 1038)] + sin_i[::-1][1:] + [(CX, 51)] + [(2 * CX - x, y) for x, y in sin_i], 500, chiusa=False)])
FIN = tondo([(133, 519), (CX, 512), (699, 519), (691, 925), (CX, 931), (141, 925)], [22, 200, 22, 24, 200, 24], 14)
RIL = tondo([(118, 498), (CX, 491), (714, 498), (704, 940), (CX, 947), (128, 940)], [34, 200, 34, 34, 200, 34], 14)
TASTI = {'navi': tondo(np.vstack([curva([(262, 1031), (330, 1020), (CX, 1016), (502, 1020), (570, 1031)], 24, False), curva([(570, 1031), (535, 1066), (480, 1086), (CX, 1093), (352, 1086), (297, 1066), (262, 1031)], 40, False)[1:-1]]), 5, 3),
         'c': tondo([(140, 1086), (184, 1056), (290, 1118), (283, 1138), (236, 1192), (184, 1146)], [10, 16, 14, 10, 14, 60], 7),
         'updown': tondo([(694, 1086), (650, 1056), (585, 1104), (474, 1138), (490, 1240), (560, 1220), (636, 1163)], [12, 16, 70, 16, 14, 70, 70], 7)}
for n, x, y, g in [('1', 177, 1307, 20), ('2', 413, 1343, 0), ('3', 650, 1309, -20), ('4', 183, 1442, 20), ('5', 412, 1479, 0), ('6', 642, 1446, -20),
                   ('7', 189, 1580, 20), ('8', 411, 1616, 0), ('9', 633, 1583, -20), ('*', 200, 1718, 20), ('0', 410, 1753, 0), ('#', 623, 1721, -20)]:
    TASTI[n] = ell(x, y, 75 if g else 78, 40 if g else 41, g)
SCRITTE = {'1': ('1', 134, 1293), '2': ('2', 383, 1342), '3': ('3', 696, 1296), '4': ('4', 147, 1433), '5': ('5', 386, 1477), '6': ('6', 686, 1437), '7': ('7', 152, 1566), '8': ('8', 385, 1613), '9': ('9', 680, 1570), '0': ('0', 386, 1750)}
LETTERE = {'2': ('abc', 442, 1346), '3': ('def', 634, 1324), '4': ('ghi', 204, 1461), '5': ('jkl', 445, 1487), '6': ('mno', 634, 1466), '7': ('pqrs', 209, 1597), '8': ('tuv', 443, 1621), '9': ('wxyz', 624, 1600)}


def fronte():
    gioco = 5.5                                                    # 0,32 mm di gioco attorno ai tasti
    fori = {k: allarga(p, gioco) for k, p in TASTI.items()}
    mc, mi, mf, mr, mh = masch([cornice]), masch([interna]), masch([FIN]), masch([RIL]), masch(list(fori.values()))
    arg = np.clip(mc - mi, 0, 1)
    dc, di, dr, dh = (sfuma(dist(q), 1.6) for q in (mc, mi, mr, mh))
    y, x = np.mgrid[0:H, 0:W].astype(np.float32); u, v = x / K, y / K
    # rilievo: cornice in risalto di 0,25 mm con solco attorno, finestra incassata, invito smussato ai tasti
    h = .25 * grad(-.05, .35, np.minimum(dc, -di)) - .16 * np.exp(-((np.abs(np.minimum(dc, -di)) - .02) / .11) ** 2)
    h -= .38 * grad(-.45, .45, dr)
    h -= .42 * (1 - grad(0, .75, -dh)) ** 1.5 * (1 - .55 * arg)
    h -= .22 * np.exp(-((v - 505 * 1.0) / 26) ** 2) * grad(120, 180, u) * grad(714, 650, u) * (1 - mr)
    # altoparlante: solco verticale con cinque fori
    s = 9 * np.cos((v - 88) / 50.5 * 2 * np.pi); mezza = 12 + s * .55
    d = np.abs(u - CX) - mezza; dentro = grad(3.5, -3.5, d) * grad(56, 70, v) * grad(318, 300, v); h -= .5 * dentro
    buchi = np.zeros((H, W), np.float32)
    for q in range(5): buchi = np.maximum(buchi, grad(9.5, 7, np.hypot((u - CX), (v - (88 + 50.5 * q)) * .82)))
    h -= .5 * buchi
    # targhetta
    mt = masch([tondo([(300, 380), (532, 380), (532, 434), (300, 434)], 5)]); dt = dist(mt); h -= .22 * grad(-.08, .08, dt)
    t = scritta('AurI', fnt('ariblk.ttf', 46 * K * 4 / 1.0), 1.22); al = Image.new('L', (W * 4, H * 4)); 
    al.paste(t, (int(CX * K * 4 - t.width / 2), int(407 * K * 4 - t.height / 2))); al = np.asarray(al.resize((W, H), Image.BOX), np.float32) / 255
    h += .12 * sfuma(al, .8)
    # microfono in basso
    mic = grad(7, 5, np.hypot(u - 418, v - 1880)); h -= .4 * mic
    blu, bianco = np.array([42, 51, 71], np.float32), np.array([212, 213, 211], np.float32)
    col = blu + (bianco - blu) * arg[..., None]
    fes = np.exp(-((np.minimum(dc, -di)) / .09) ** 2); col *= (1 - .55 * fes)[..., None]         # fessura attorno alla cornice
    col = col * (1 - .8 * buchi * .95 - 0)[..., None] * (1 - .35 * dentro)[..., None] * (1 - .8 * mic)[..., None]
    col += (np.array([9, 10, 13]) - col) * mt[..., None]; col += (np.array([222, 224, 226]) - col) * al[..., None]
    a = (1 - np.maximum(mf, mh)); a = sfuma(a, .7)
    salva(np.dstack([np.uint8(np.clip(col, 0, 255)), np.uint8(a * 255)]), 'v2_fronte.webp', 90)
    salva(normali(sfuma(h, .9)), 'v2_fronte_n.webp', 92)
    ruv = .43 + (.30 - .43) * arg; ruv += (.22 - ruv) * mt; ruv += (.8 - ruv) * np.maximum(buchi, mic); met = .0 * arg
    rm = np.dstack([np.full_like(ruv, 0), ruv, met]); salva(cv2.resize(np.uint8(rm * 255), (W // 2, H // 2), interpolation=cv2.INTER_AREA), 'v2_fronte_rm.webp', 90)
    return fori


def allarga(p, d):
    p = np.array(p, float); a = np.roll(p, 1, 0); b = np.roll(p, -1, 0); t = b - a; n = np.stack([t[:, 1], -t[:, 0]], 1); n /= np.hypot(*n.T)[:, None] + 1e-9
    x, y = p.T; area = .5 * np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y); return p + n * d * np.sign(area)


def tasti():
    """Serigrafia dei tasti, nelle stesse coordinate della cover: colore argento perlato + scritte nere."""
    q = 3; im = Image.new('L', (W * q, H * q)); d = ImageDraw.Draw(im); k = K * q
    def met(t, f, x, y, l=1.0): s = scritta(t, f, l); im.paste(255, (int(x * k - s.width / 2), int(y * k - s.height / 2)), s)
    grande, piccolo = fnt('verdanab.ttf', 40 * k), fnt('verdana.ttf', 31 * k)
    for t, x, y in SCRITTE.values(): met(t, grande, x, y, 1.12)
    for t, x, y in LETTERE.values(): met(t, piccolo, x, y, 1.0)
    L = lambda p, w=5.5: d.line([(x * k, y * k) for x, y in p], fill=255, width=int(w * k), joint='curve')
    for cx in (172, 212): d.ellipse([(cx - 14) * k, (1310) * k, (cx + 14) * k, (1336) * k], outline=255, width=int(5 * k))   # segreteria
    L([(172, 1334), (212, 1334)], 5)
    for g in (0, 60, 120): c, s = 21 * np.cos(np.radians(g)), 19 * np.sin(np.radians(g)); L([(172 - c, 1716 - s), (172 + c, 1716 + s)], 6.5)
    L([(206, 1737), (229, 1737)]); L([(217.5, 1726), (217.5, 1748)])
    L([(418, 1755), (418, 1765), (454, 1765), (454, 1755)])
    met('#', fnt('verdanab.ttf', 38 * k), 663, 1713, 1.1)
    L([(585, 1737), (603, 1722), (621, 1737)], 5); L([(592, 1735), (592, 1750), (614, 1750), (614, 1735)], 5)
    L(curva([(213, 1101), (204, 1101), (198, 1108), (196, 1118), (199, 1129), (206, 1135), (214, 1134)], 40, False), 6.5)
    L([(632, 1090), (658, 1092), (660, 1117)], 6.5); L([(520, 1166), (518, 1191), (546, 1194)], 6.5)
    n = np.asarray(im.resize((W, H), Image.BOX), np.float32) / 255
    im = Image.new('L', (W * q, H * q)); d = ImageDraw.Draw(im); p = curva([(352, 1046), (380, 1048.5), (CX, 1049.5), (452, 1048.5), (484, 1046)], 60, False)
    d.line([(x * k, y * k) for x, y in p], fill=255, width=int(8 * k), joint='curve'); c = np.asarray(im.resize((W, H), Image.BOX), np.float32) / 255
    col = np.full((H, W, 3), (205, 207, 209), np.float32); col += (np.array([22, 23, 27]) - col) * n[..., None]; col += (np.array([0, 176, 196]) - col) * c[..., None]
    y0 = int(1000 * K); salva(np.uint8(np.clip(col, 0, 255))[y0:int(1840 * K)], 'v2_tasti.webp', 92); return [y0 / PX, int(1840 * K) / PX]


def retro():
    """Coperchio visto da dietro: pancia della batteria rialzata, targhetta incassata, pulsante di sgancio."""
    w, h_ = 50.3, 117.6; W2, H2 = int(w * PX), int(h_ * PX)
    m = lambda p: masch([[(x + w / 2, h_ / 2 - y) for x, y in p]], W2, H2, PX)
    sag = curva([(-19.8, 18), (-18.6, 25), (-15, 29.3), (-8, 31), (0, 31.5), (8, 31), (15, 29.3), (18.6, 25), (19.8, 18), (20.3, 5), (20.2, -12), (19.4, -30), (18, -49), (16, -62), (0, -66), (-16, -62), (-18, -49), (-19.4, -30), (-20.2, -12), (-20.3, 5)], 500)
    dp = sfuma(dist(m(sag)), 6); y, x = np.mgrid[0:H2, 0:W2].astype(np.float32); Y = h_ / 2 - y / PX
    h = .95 * grad(-1.1, 1.1, dp) * grad(-54, -44, Y)
    mt = m(tondo([(-10, 43.1), (10, 43.1), (10, 35.9), (-10, 35.9)], 1.1)); dt = dist(mt); h -= .3 * grad(-.12, .12, dt)
    t = scritta('AurI', fnt('ariblk.ttf', 3.9 * PX * 4), 1.22); al = Image.new('L', (W2 * 4, H2 * 4)); al.paste(t, (W2 * 2 - t.width // 2, int((h_ / 2 - 39.5) * PX * 4 - t.height / 2))); al = np.asarray(al.resize((W2, H2), Image.BOX), np.float32) / 255
    mb = m(tondo([(-7.2, -46.6), (0, -46.2), (7.2, -46.6), (7.6, -49.7), (0, -50.2), (-7.6, -49.7)], [1.6, 9, 1.6, 1.2, 9, 1.2])); db = dist(mb)
    h -= .5 * np.exp(-(db / .16) ** 2); h += .25 * grad(0, 1.2, db) + .1 * sfuma(al, .8)
    col = np.full((H2, W2, 3), (42, 51, 71), np.float32); col += (np.array([9, 10, 13]) - col) * mt[..., None]; col += (np.array([225, 226, 228]) - col) * al[..., None]
    col += (np.array([206, 208, 209]) - col) * mb[..., None]; col *= (1 - .6 * np.exp(-(db / .13) ** 2))[..., None]
    ruv = np.full((H2, W2), .43, np.float32); ruv += (.2 - ruv) * mt; ruv += (.38 - ruv) * mb
    salva(np.uint8(np.clip(col, 0, 255)), 'v2_retro.webp', 90); salva(normali(sfuma(h, .9)), 'v2_retro_n.webp', 92)
    salva(cv2.resize(np.uint8(np.dstack([ruv * 0, ruv, ruv * 0]) * 255), (W2 // 2, H2 // 2)), 'v2_retro_rm.webp', 90)


def grana():
    """Micro-rilievo della plastica satinata, ripetibile (6 mm di lato)."""
    n = 256; r = np.random.default_rng(3).normal(size=(n, n)).astype(np.float32); h = sfuma(r, 1.5, mode='wrap') * 1.0 + sfuma(r[::-1], 3.2, mode='wrap') * 1.6
    h /= h.std(); gx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * .16; gy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * .16
    v = np.stack([-gx, gy, np.ones_like(h)], 2); v /= np.linalg.norm(v, axis=2, keepdims=True); salva(np.uint8(v * 127.5 + 127.5), 'v2_grana.webp', 88)


if __name__ == '__main__':
    f = fronte(); y = tasti(); retro(); grana()
    mm = lambda p: [round(float(v), 3) for a, b in p for v in (a / U * CW - CW / 2, CH / 2 - b / V * CH)]
    json.dump({'tasti': {k: mm(p) for k, p in TASTI.items()}, 'fori': {k: mm(p) for k, p in f.items()}, 'finestra': mm(FIN), 'tastiY': y}, open(os.path.join(T, 'v2.json'), 'w'))
