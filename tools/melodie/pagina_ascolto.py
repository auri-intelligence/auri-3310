"""Pagina di ascolto in locale (NON da pubblicare: contiene melodie coperte da diritti).

Uso: python pagina_ascolto.py OUT.html file1.jsonl [file2.jsonl ...]
Si scrive un titolo, si sceglie il risultato, suona come il cicalino del 3310 (onda quadra).
Tasti 1 = giusto, 2 = quasi, 3 = sbagliato: il voto si salva e si esporta (per riaddestrare).
"""
import json
import re
import sys
import unicodedata


def chiave(s):
    s = unicodedata.normalize('NFD', s.lower())
    s = ''.join(c for c in s if not unicodedata.combining(c))
    return re.sub(r'[^a-z0-9 ]', ' ', s)

PAGINA = r'''<!DOCTYPE html><html lang="it"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Ritornelli 3310 - prova</title>
<style>
body{font:16px system-ui;margin:0;background:#0f1a12;color:#cfe8c4}
header{padding:16px 20px;background:#16261a;position:sticky;top:0}
input{width:100%;font-size:20px;padding:10px;border-radius:8px;border:0;box-sizing:border-box}
#lista{padding:8px 20px}
.r{padding:10px;border-bottom:1px solid #24402a;cursor:pointer;display:flex;gap:10px;align-items:center}
.r:hover,.r.on{background:#1f3624}.t{flex:1}.s{font-size:12px;opacity:.7}
.v{font-size:12px;padding:2px 6px;border-radius:4px;background:#2c4a31}
#lcd{font:14px monospace;background:#9fb98a;color:#1b2a12;padding:10px 20px;white-space:pre-wrap;min-height:40px}
small{opacity:.7}button{font-size:18px;margin:4px 6px 4px 0;padding:10px 14px;border-radius:8px;border:0}
</style></head><body>
<header><input id="q" placeholder="Scrivi un titolo o un artista..." autofocus>
<small>Invio = suona il primo · Spazio = stop · clicca un brano, poi voti: 1 giusto, 2 quasi, 3 sbagliato ·
<button id="exp">Esporta voti</button><span id="cnt"></span></small></header>
<div id="lcd"></div><div id="voto" style="padding:8px 20px;display:none"><button data-v="1">Giusto</button><button data-v="2">Quasi</button><button data-v="3">Sbagliato</button><button id="st">Stop</button></div><div id="lista"></div>
<script src="dati.js"></script><script>
const N={c:0,'c#':1,d:2,'d#':3,e:4,f:5,'f#':6,g:7,'g#':8,a:9,'a#':10,b:11};
const norm=s=>s.toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g,'').replace(/[^a-z0-9 ]/g,' ');
let ctx,osc,timer,cur=null;const voti=JSON.parse(localStorage.voti3310||'{}');
function stop(){if(osc){try{osc.stop()}catch(e){}osc=null}clearTimeout(timer)}
function suona(x){stop();cur=x;ctx=ctx||new AudioContext();
 const whole=240000/x.b;let t=ctx.currentTime+0.05;const g=ctx.createGain();g.gain.value=0.08;g.connect(ctx.destination);
 osc=ctx.createOscillator();osc.type='square';osc.connect(g);
 for(const tok of x.n.split(' ')){const [n,d]=tok.split(':');let ms=whole/parseInt(d);if(d.endsWith('.'))ms*=1.5;
  if(n==='-'){g.gain.setValueAtTime(0,t)}else{const s=N[n.slice(0,-1)]+12*(parseInt(n.slice(-1))-4)-9;
   osc.frequency.setValueAtTime(440*2**(s/12),t);g.gain.setValueAtTime(0.08,t);g.gain.setValueAtTime(0,t+ms/1000*0.9)}
  t+=ms/1000}
 osc.start();osc.stop(t);document.getElementById('voto').style.display='block';document.getElementById('lcd').textContent=x.a+' - '+x.t+'  ('+x.f+', '+x.s+', '+x.b+' bpm)\n'+x.n;}
function cerca(){const q=norm(document.getElementById('q').value).split(' ').filter(w=>w);const L=document.getElementById('lista');
 if(!q.length){L.innerHTML='';return[]}
 if(q.join('').length<3){L.innerHTML='';return[]}
 const r=DB.filter(x=>q.every(w=>x.k.includes(w))).slice(0,60);
 L.innerHTML='';r.forEach(x=>{const d=document.createElement('div');d.className='r';
  d.innerHTML='<div class=t>'+x.t+'<div class=s>'+x.a+' · '+x.f+' · '+x.s+'</div></div>'+(voti[x.i]?'<span class=v>'+['','giusto','quasi','sbagliato'][voti[x.i]]+'</span>':'');
  d.onclick=()=>{document.getElementById('q').blur();suona(x)};L.appendChild(d)});return r}
let ris=[],deb;document.getElementById('q').oninput=()=>{clearTimeout(deb);deb=setTimeout(()=>ris=cerca(),250)};
document.querySelectorAll('#voto [data-v]').forEach(b=>b.onclick=()=>{if(!cur)return;voti[cur.i]=+b.dataset.v;localStorage.voti3310=JSON.stringify(voti);cerca();conta()});
document.getElementById('st').onclick=stop;
document.addEventListener('keydown',e=>{if(e.key==='Enter'&&ris[0])suona(ris[0]);
 if(e.key===' '&&e.target.id!=='q'){stop();e.preventDefault()}
 if(cur&&e.target.id!=='q'&&'123'.includes(e.key)){voti[cur.i]=+e.key;localStorage.voti3310=JSON.stringify(voti);cerca();conta()}});
function conta(){document.getElementById('cnt').textContent=' · votati: '+Object.keys(voti).length}conta();
document.getElementById('exp').onclick=()=>{const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(voti)]));a.download='voti3310.json';a.click()};
</script></body></html>'''


def main(out, *files):
    dati = []
    for f in files:
        for l in open(f, encoding='utf-8'):
            x = json.loads(l)
            if not x.get('titolo') or not x.get('note'):
                continue
            if x.get('sezione') not in ('chorus', 'ritornello?', 'pre-chorus', 'verse and chorus'):
                continue
            dati.append({'i': x['id'], 'a': x.get('artista', ''), 't': x['titolo'], 'n': x['note'], 'b': x['bpm'],
                         'f': {'hooktheory': 'trascritto a mano', 'lakh': 'da MIDI'}.get(x['fonte'], x['fonte']),
                         's': 'ritornello' if x.get('sezione') == 'chorus' else ('ritornello (fiducia %d%%)' % round(100 * x.get('fiducia', 0)) if x.get('fiducia') is not None else x.get('sezione', '')), 'k': chiave(x.get('artista', '') + ' ' + x['titolo'])})
    import os
    open(out, 'w', encoding='utf-8').write(PAGINA)
    with open(os.path.join(os.path.dirname(out), 'dati.js'), 'w', encoding='utf-8') as f:
        f.write('const DB=[\n' + ',\n'.join(json.dumps(x, ensure_ascii=False) for x in dati) + '];\n')
    print(len(dati), 'brani nella pagina')


if __name__ == '__main__':
    main(*sys.argv[1:])
