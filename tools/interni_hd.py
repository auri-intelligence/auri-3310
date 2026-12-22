"""Interni del modello 3D a doppia risoluzione: ritaglia di nuovo le scansioni a 600 dpi allineandole alle texture di oggi.
  tools\\video\\py.cmd tools/interni_hd.py  ->  firmware/web/tex/v2_<pezzo>.webp"""
import os, sys
from concurrent.futures import ThreadPoolExecutor
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
Image.MAX_IMAGE_PIXELS = None
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); T = os.path.join(R, 'firmware', 'web', 'tex'); SC = os.path.join(R, 'docs', 'scans')
leggi = lambda f, m='RGB': np.asarray(Image.open(f).convert(m))
FON = {'F': os.path.join(SC, 'componenti fronte.png'), 'R': os.path.join(SC, 'componenti retro.png')}
P = ['chassis_back', 'chassis_front', 'pcb_back', 'pcb_front', 'ui_frame_back', 'ui_frame_front']

GUAD = {'chassis_back': 1.12, 'chassis_front': 1.0, 'ui_frame_back': .93, 'ui_frame_front': .95}
# rettangoli (pezzo largo 415) con marchio o numero di serie
COPERTI = {'ui_frame_front': [(18, 178, 172, 238)]}


def dipingi(n, im):
    """Lo scanner annerisce metallo e fondi profondi: qui i pezzi come si vedono nella ripresa. Etichetta inventata: niente IMEI vero."""
    if not n.startswith('chassis'): return im
    k = im.width / 415; d = ImageDraw.Draw(im); r = np.random.default_rng(5); G = (186, 188, 192); O = (214, 170, 84)
    R4 = lambda a, c, q=4: d.rounded_rectangle([v * k for v in a], q * k, fill=c)
    if n == 'chassis_front':
        R4((34, 40, 384, 204), G, 16); R4((72, 62, 336, 180), (150, 151, 150), 30); R4((74, 64, 334, 178), (206, 205, 197), 30)
        d.polygon([(x * k, y * k) for x, y in [(212, 66), (236, 66), (292, 112), (292, 170), (258, 170), (258, 132), (212, 132)]], fill=(188, 189, 190))
        for x, y in [(126, 104), (232, 108)]: d.ellipse([(x - 7) * k, (y - 7) * k, (x + 7) * k, (y + 7) * k], fill=(120, 122, 124))
        for x in (117, 190, 263):
            for y in (326, 450):
                R4((x - 2, y - 2, x + 38, y + 92), (140, 142, 146), 5); R4((x, y, x + 36, y + 90), (212, 214, 214), 4)
                for _ in range(26): a, b, w, h = r.uniform(0, 28), r.uniform(0, 78), r.uniform(4, 12), r.uniform(4, 12); c = int(r.uniform(150, 246)); d.rectangle([(x + a) * k, (y + b) * k, (x + min(36, a + w)) * k, (y + min(90, b + h)) * k], fill=(c, c, c - 3))
        R4((8, 262, 34, 740), G, 3)
        return im
    R4((30, 246, 392, 742), (176, 178, 182), 5); R4((30, 246, 392, 254), (128, 130, 134), 2)
    R4((150, 256, 292, 288), (24, 25, 28), 3)
    for x in (172, 214, 232, 272): R4((x - 5, 258, x + 5, 300), O, 3)
    for x in (62, 86, 334, 358): R4((x - 3, 706, x + 3, 738), (30, 31, 34), 2)
    L = Image.new('RGB', (int(392 * k), int(318 * k)), (226, 228, 230)); e = ImageDraw.Draw(L); f = lambda b, s: ImageFont.truetype('C:/Windows/Fonts/' + ('arialbd.ttf' if b else 'arial.ttf'), int(s * k)); N = (26, 27, 30)
    e.text((16 * k, 16 * k), 'AurI', font=f(1, 34), fill=N); e.text((16 * k, 54 * k), 'Nato nel 2000, rinato con ESP32', font=f(0, 13), fill=N); e.text((228 * k, 16 * k), 'Type: AurI-3310', font=f(0, 14), fill=N); e.text((228 * k, 34 * k), 'Model: 3310', font=f(0, 14), fill=N)
    e.text((132 * k, 74 * k), 'CE', font=f(1, 46), fill=N)
    for y, q in ((140, 250), (214, 330)):
        x = 14.0
        while x < q: w = r.choice([1.6, 1.6, 3, 4.6]); e.rectangle([x * k, y * k, (x + w) * k, (y + 40) * k], fill=N); x += w + r.choice([1.6, 3, 3])
    e.text((14 * k, 183 * k), 'Code: 0003310', font=f(1, 20), fill=N); e.text((14 * k, 258 * k), '000000/00/003310/0', font=f(1, 21), fill=N)
    R4_ = [330 * k, 128 * k, 382 * k, 182 * k]; e.rounded_rectangle(R4_, 5 * k, fill=N); e.polygon([(x * k, y * k) for x, y in [(372, 155), (354, 138), (354, 148), (340, 148), (340, 162), (354, 162), (354, 172)]], fill=(235, 235, 235))
    L = L.rotate(-90, expand=True); m = Image.new('L', L.size); ImageDraw.Draw(m).rounded_rectangle([0, 0, L.width - 1, L.height - 1], 12 * k, fill=255)
    im.paste(L, (int(56 * k), int(308 * k)), m)
    d.polygon([(x * k, y * k) for x, y in [(36, 566), (70, 556), (100, 586), (100, 612), (74, 628), (36, 618)]], fill=(20, 21, 24))
    return im


def main():
    cv2.setNumThreads(4); fon = {k: leggi(f) for k, f in FON.items()}
    sift = cv2.SIFT_create(9000, contrastThreshold=.015); pt = {}
    for k, im in fon.items():
        g = cv2.resize(cv2.cvtColor(im, cv2.COLOR_RGB2GRAY), None, fx=.42, fy=.42, interpolation=cv2.INTER_AREA); pt[k] = sift.detectAndCompute(g, None)
    def uno(n):
        v = leggi(os.path.join(T, n + '.webp'), 'RGBA'); h, w = v.shape[:2]; kp, d = sift.detectAndCompute(cv2.cvtColor(v[..., :3], cv2.COLOR_RGB2GRAY), None); best = (0,)
        for k in fon:
            m = [a for a, b in cv2.BFMatcher().knnMatch(d, pt[k][1], k=2) if a.distance < .72 * b.distance]
            if len(m) < 8: continue
            A = np.float32([kp[a.queryIdx].pt for a in m]); B = np.float32([pt[k][0][a.trainIdx].pt for a in m]) / .42
            M, ok = cv2.estimateAffine2D(A, B, ransacReprojThreshold=5)
            if M is not None and ok.sum() > best[0]: best = (int(ok.sum()), k, M)
        if best[0] < 25: return n + ' NON allineato %s' % best[0]
        q = 2; M = best[2] @ np.array([[1 / q, 0, 0], [0, 1 / q, 0], [0, 0, 1]])
        s = np.hypot(M[0, 0], M[1, 0]); alto = cv2.warpAffine(fon[best[1]], M, (w * q, h * q), flags=cv2.INTER_CUBIC | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE).astype(np.float32)
        su = cv2.resize(v, (w * q, h * q), interpolation=cv2.INTER_CUBIC).astype(np.float32); sf = lambda a, r: cv2.GaussianBlur(a, (0, 0), r)
        # la scansione grezza ha gia' i colori giusti: si schiarisce solo la plastica. Marchi e numeri di serie restano ritoccati
        o = alto * GUAD.get(n, 1.0); o = 255 * (1 - np.exp(-1.35 * o / 255)) / (1 - np.exp(-1.35)) if n.startswith('pcb') else o; m = np.zeros((h * q, w * q), np.float32)
        for x0, y0, x1, y1 in COPERTI.get(n, []): u = w * q / 415; m[int(y0 * u):int(y1 * u), int(x0 * u):int(x1 * u)] = 1
        m = sf(m, 5)[..., None]; o = np.clip(o * (1 - m) + su[..., :3] * m, 0, 255)
        if n == 'chassis_back':      # marchio in rilievo sulla calotta: superficie ricostruita tra la riga sopra e quella sotto
            u = w * q / 415; y0, y1, x0, x1 = (int(v * u) for v in (138, 230, 60, 345)); t = np.linspace(0, 1, y1 - y0)[:, None, None]
            su_, giu = o[y0 - 12:y0, x0:x1].mean(0)[None], o[y1:y1 + 6, x0:x1].mean(0)[None]; z = sf((su_ * (1 - t) + giu * t).astype(np.float32), 5) + np.random.default_rng(1).normal(0, 1.6, (y1 - y0, x1 - x0, 1)); o[y0:y1, x0:x1] = z
        if n.startswith('pcb'):      # lo scanner vira la maschera al turchese: verde come nella ripresa, rame e metallo intatti
            lum = o.mean(2, keepdims=True); ram = np.clip((o[..., :1] - o[..., 2:] - 12) / 26, 0, 1); ver = np.clip((o[..., 1:2] - o[..., :1] + (14 if n == 'pcb_front' else -4)) / 14, 0, 1) * (1 - ram)
            o = np.clip(o * (1 - ver) + ver * (lum * np.array([.42, .86, .55])), 0, 255)
        o = dipingi(n, Image.fromarray(np.uint8(o)))
        o.save(os.path.join(T, 'v2_' + n + '.webp'), quality=74 if n.startswith('pcb') else 82, method=5)
        return '%s: %d punti, scala %.2f, %d KB' % (n, best[0], s * q, os.path.getsize(os.path.join(T, 'v2_' + n + '.webp')) // 1024)
    with ThreadPoolExecutor(3) as ex: print('\n'.join(ex.map(uno, P)))


if __name__ == '__main__': main()
