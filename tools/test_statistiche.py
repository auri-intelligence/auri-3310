"""Il conteggio anonimo delle due pagine, provato in Chrome senza mandare niente fuori.
GoatCounter e il foglio Google sono irraggiungibili per questo Chrome e count.js e' finto. py tools/test_statistiche.py"""
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
from banco_telefono import CHROME, CDP, aspetta  # noqa: E402

PORTA, WEB = 9336, 8017
FINTO = """(() => { const o = Node.prototype.appendChild; window.__ev = [];
Node.prototype.appendChild = function (n) { if (n && n.src && n.src.includes('gc.zgo.at')) { window.__gc = 1;
  setTimeout(() => { window.goatcounter = { count: x => window.__ev.push(x.path) }; n.onload && n.onload(); }, 300); return n; }
  return o.call(this, n); }; })()"""


def apri(c, url, ua='Mozilla/5.0 Chrome/158'):
    c('Emulation.setUserAgentOverride', userAgent=ua)
    c('Page.navigate', url='about:blank')
    time.sleep(0.3)
    c('Page.navigate', url=url)
    # la pagina vera, non quella d'errore di Chrome: le sue funzioni devono esserci
    pronta = "document.readyState === 'complete' && location.protocol === 'http:' && !!(window.auriConta || window.auriTrack)"
    assert aspetta(c, pronta, 20), url
    time.sleep(0.8)


def main():
    if not os.path.exists(CHROME):
        print('ok  statistiche: Chrome non installato, salto')
        return
    srv = subprocess.Popen([sys.executable, '-m', 'http.server', str(WEB), '--bind', '127.0.0.1'],
                           cwd=os.path.join(ROOT, 'firmware'), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    prof = tempfile.mkdtemp(prefix='auri-stat-')
    ch = subprocess.Popen([CHROME, '--headless=new', '--remote-debugging-port=%d' % PORTA, '--user-data-dir=' + prof,
                           '--host-resolver-rules=MAP sito.esempio 127.0.0.1, MAP gc.zgo.at ~NOTFOUND, '
                           'MAP *.goatcounter.com ~NOTFOUND, MAP script.google.com ~NOTFOUND',
                           '--no-first-run', '--no-default-browser-check', 'about:blank'],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(40):              # il server locale deve rispondere prima di aprire la pagina
            try:
                urllib.request.urlopen('http://127.0.0.1:%d/web/classifica.txt' % WEB, timeout=2).read()
                break
            except OSError:
                time.sleep(0.25)
        for _ in range(40):
            try:
                tabs = json.loads(urllib.request.urlopen('http://127.0.0.1:%d/json' % PORTA, timeout=2).read())
                break
            except OSError:
                time.sleep(0.5)
        c = CDP([t for t in tabs if t.get('type') == 'page'][0]['webSocketDebuggerUrl'])
        for d in ('Page', 'Runtime'):
            c(d + '.enable')
        c('Page.addScriptToEvaluateOnNewDocument', source=FINTO)
        su, casa = 'http://sito.esempio:%d/web/suonerie.html' % WEB, 'http://sito.esempio:%d/web/index.html' % WEB
        ig = 'Mozilla/5.0 (iPhone) Instagram 457.0'

        apri(c, su, ig)
        c.js("localStorage.nomeDopo = 1; ascolta(); vota(1); 1")
        ev = c.js('window.__ev')
        for e in ('suonerie/ascoltata', 'social/instagram/suoneria_ascoltata', 'suonerie/votata'):
            assert 'evento/' + e in ev, (e, ev)
        apri(c, su + '?ref=tiktok')
        c.js("auriConta('condividi'); 1")
        assert 'evento/social/tiktok/suoneria_condividi' in c.js('window.__ev')
        print('ok  suonerie: ascolto, voto e condivisione contati col social giusto')

        for url in ('http://127.0.0.1:%d/web/suonerie.html' % WEB, su + '?noi=1', su + '?noi=0#admin=chiavefintachiavefinta12'):
            apri(c, url)
            c.js("auriConta('ascoltata'); 1")
            assert not c.js('window.__gc') and not c.js('window.__ev.length'), url
        print('ok  prove in locale, nostri browser e curatore: niente conteggio')
        c.js('localStorage.clear(); 1')

        apri(c, casa + '?ref=ig')
        c.js("window.__ev.length = 0; ['accensione','giochi/corsie','giochi/corsie/punti_10-49','classifica/invio/corsie','classifica/guarda/corsie'].forEach(auriTrack); 1")
        ev = [e for e in c.js('window.__ev') if '/social/' in e]
        assert sorted(ev) == ['evento/social/instagram/' + x for x in ('accensione', 'partita_finita', 'record_inviato')], ev
        print('ok  telefono: accensione, partita e record contati una volta, divisi per social')
    finally:
        ch.terminate()
        srv.terminate()


if __name__ == '__main__':
    main()
