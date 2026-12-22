"""Fotografa il modello 3D del 3310 da viste fisse, per confrontarlo con le foto vere.

  tools\\video\\py.cmd tools/foto_modello.py CARTELLA [vista ...] [--auri]
"""
import base64, json, os, subprocess, sys, time, urllib.request
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(R, 'tools', 'video', 'storie_hype'), os.path.join(R, 'tools')]
import registra as rh  # noqa: E402
from banco_telefono import CDP, CHROME, aspetta  # noqa: E402
from PIL import Image  # noqa: E402
V = {'fronte': '[0,0,1]', 'tre4': '[.62,.32,.72]', 'fianco': '[1,0,.02]', 'retro': '[0,0,-1]', 'dietro34': '[.62,.25,-.74]', 'alto': '[0,1,.05],0,2.2', 'sotto': '[0,-1,.05],0,2.2',
     'esploso': '[.85,.3,.45],1,.62', 'esplosoR': '[.85,.3,-.45],1,.62', 'macro_tasti': '[.25,-.5,.85],0,3.2,[0,1,0],[0,-30,0]', 'macro_lcd': '[-.3,.3,.9],0,3,[0,1,0],[0,28,0]', 'esp3': '[.75,.35,.62],.33,.8', 'esp6': '[.75,.35,.62],.66,.7', 'basso34': '[.5,-.35,.8],0,1.6', 'mano': '[-.13,.1,1]', 'mano2': '[.93,.1,.38]', 'macro_cella': '[.5,.7,.6],0,3.4,[0,1,0],[0,45,0]'}


def main():
    out = sys.argv[1]; os.makedirs(out, exist_ok=True)
    q = [a for a in sys.argv[2:] if a in V] or list(V)
    srv = rh.server(); port = 9393
    ch = subprocess.Popen([CHROME, '--headless=new', '--remote-debugging-port=%d' % port, '--user-data-dir=' + os.path.join(R, 'tmp', 'foto-modello'), '--use-angle=d3d11',
                           '--force_high_performance_gpu', '--ignore-gpu-blocklist', '--no-first-run', 'about:blank'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(40):
            try: tabs = json.loads(urllib.request.urlopen('http://127.0.0.1:%d/json' % port, timeout=2).read()); break
            except OSError: time.sleep(.5)
        c = CDP([t for t in tabs if t['type'] == 'page'][0]['webSocketDebuggerUrl']); c('Page.enable'); c('Runtime.enable')
        c('Emulation.setDeviceMetricsOverride', width=1300, height=1300, deviceScaleFactor=1, mobile=False)
        c('Page.navigate', url=rh.BASE + 'index.html?v=%d' % time.time()); aspetta(c, "document.readyState==='complete' && !!document.getElementById('lcd')", 30); time.sleep(1.5)
        c.js("""(() => { const d = document.createElement('div'); d.id = 'prova3d'; d.style.cssText = 'position:fixed;left:0;top:0;width:1200px;height:1250px;z-index:9999;background:#20242c'; document.body.appendChild(d);
          import('./phone3d.js?t=' + Date.now()).then(async m => { const p = m.createPhone3D(d, { press() {}, release() {}, lcdCanvas: document.getElementById('lcd'), noMap: true, auri: %s }); p.show(true); await p.ready; window.T3 = p; }).catch(e => { window.T3err = String(e.stack || e); }); return 0; })()""" % ('true' if '--auri' in sys.argv else 'false'))
        aspetta(c, 'window.T3err || (window.T3 && T3.tempi.interni)', 40)
        if c.js('window.T3err || ""'): raise SystemExit(c.js('T3err'))
        time.sleep(.5); ims = []
        for n in q:
            t = time.time(); d = c.js('T3.foto(%s)' % V[n]); f = os.path.join(out, n + '.jpg'); open(f, 'wb').write(base64.b64decode(d.split(',')[1])); ims.append(f)
        print('viste', len(q), 'compenetrazioni', c.js('T3.penetrations()'))
        k = 7 if len(ims) > 4 else len(ims); w, h = (480, 500) if len(ims) > 4 else (1000, 1042)
        S = Image.new('RGB', (k * w, -(-len(ims) // k) * h), (32, 36, 44))
        for i, f in enumerate(ims): S.paste(Image.open(f).convert('RGB').resize((w, h)), (i % k * w, i // k * h))
        S.save(os.path.join(out, '_foglio.jpg'), quality=92)
    finally:
        ch.terminate()
        if srv: srv.terminate()


if __name__ == '__main__': main()
