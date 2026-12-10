"""Scarica il catalogo e i MIDI del Mutopia Project (musica di pubblico dominio / CC BY-SA, con licenza per brano).

  python mutopia.py D:/auri-melodie/mutopia      -> catalogo.json + midi/<id>.mid
Gentile col server: una pagina al secondo, un file ogni 0,3 s; riparte da dove si era fermato.
"""
import html
import json
import os
import re
import sys
import time
import urllib.request

LISTA = ('https://www.mutopiaproject.org/cgibin/make-table.cgi?startat=%d&searchingfor=&Composer=&Instrument=&Style='
         '&collection=&id=&solo=&recent=&timelength=1&timeunit=week&lilyversion=&preview=')
UA = {'User-Agent': 'auri-3310-suonerie/1.0'}


def get(url):
    for t in range(4):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60).read()
        except Exception:
            time.sleep(5 * (t + 1))
    return None


def voci(pagina):
    out = []
    for blocco in pagina.split('result-table')[1:]:
        celle = [html.unescape(re.sub('<[^>]+>', '', c)).strip() for c in re.findall(r'<td[^>]*>(.*?)</td>', blocco, re.S)]
        mid = re.search(r'href="(https://www\.mutopiaproject\.org/ftp/[^"]+?\.mid)"', blocco)
        zipm = re.search(r'href="(https://www\.mutopiaproject\.org/ftp/[^"]+?-mids\.zip)"', blocco)
        lic = 'pd' if 'Public Domain' in blocco else ('cc-by-sa' if 'ShareAlike' in blocco else
                                                      ('cc-by' if 'Attribution' in blocco else '?'))
        mid_id = re.search(r'Mutopia-[\d/]+-(\d+)', blocco)
        if not celle:
            continue
        out.append({'titolo': celle[0], 'autore': re.sub(r'^by\s+', '', celle[1]) if len(celle) > 1 else '',
                    'strumenti': celle[4] if len(celle) > 4 else '', 'stile': celle[6] if len(celle) > 6 else '',
                    'licenza': lic, 'mid': mid.group(1) if mid else None, 'zip': zipm.group(1) if zipm else None,
                    'id': mid_id.group(1) if mid_id else None})
    return out


def main(d):
    os.makedirs(d + '/midi', exist_ok=True)
    cat_f = d + '/catalogo.json'
    cat = json.load(open(cat_f, encoding='utf-8')) if os.path.exists(cat_f) else []
    if not cat:
        start = 0
        while True:
            p = get(LISTA % start)
            if not p:
                break
            v = voci(p.decode('utf-8', 'replace'))
            if not v:
                break
            cat += v
            start += 10
            print('catalogo', len(cat), flush=True)
            time.sleep(1)
        json.dump(cat, open(cat_f, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    n = 0
    for i, c in enumerate(cat):
        if not c['mid']:
            continue
        f = d + '/midi/%05d.mid' % i
        if os.path.exists(f):
            continue
        b = get(c['mid'])
        if b and b[:4] == b'MThd':
            open(f, 'wb').write(b)
            n += 1
        if n % 100 == 0:
            print('midi', n, flush=True)
        time.sleep(0.3)
    print('fatto: catalogo', len(cat), '| midi nuovi', n)


if __name__ == '__main__':
    main(sys.argv[1])
