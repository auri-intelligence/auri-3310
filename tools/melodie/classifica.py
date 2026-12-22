"""Pagina di ascolto in fila: i brani piu' famosi uno dopo l'altro; un voto passa al successivo.
Uso: python classifica.py famosi.json CARTELLA_OUT   (solo in rete di casa: melodie protette, non pubblicare)"""
import json
import os
import sys

PAGINA = '''<!doctype html><html lang=it><head><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>I piu famosi - ascolto 3310</title><style>
body{font:17px system-ui;margin:0;background:#0f1a12;color:#cfe8c4;text-align:center}
#lcd{font:15px monospace;background:#9fb98a;color:#1b2a12;padding:18px;margin:14px;border-radius:10px;min-height:90px}
#tit{font-size:22px;font-weight:700;margin-bottom:6px}#info{font-size:13px;opacity:.8}
button{font-size:20px;padding:16px 0;border-radius:10px;border:0;margin:6px;width:28%}
.g{background:#5fae5f}.q{background:#d9b44a}.s{background:#d0604f}.x{background:#3a5a40;color:#cfe8c4;width:42%;font-size:16px;padding:12px 0}
#bar{height:6px;background:#24402a;margin:0 14px}#pr{height:6px;background:#5fae5f;width:0}
small{opacity:.7}
#toast{position:fixed;left:50%;top:40%;transform:translate(-50%,-50%) scale(.8);font-size:42px;font-weight:800;padding:24px 40px;border-radius:16px;opacity:0;transition:all .25s;pointer-events:none;color:#fff}
#toast.on{opacity:1;transform:translate(-50%,-50%) scale(1)}
#play{height:10px;background:#24402a;margin:6px 14px;border-radius:5px;overflow:hidden}#pl{height:10px;background:#9fb98a;width:0}
button:active{filter:brightness(1.4);transform:scale(.96)}#stato{font-size:14px;opacity:.85;margin-top:6px}</style></head><body>
<p><small id=cnt></small></p><div id=bar><div id=pr></div></div>
<div id=lcd><div id=tit>Premi Inizia</div><div id=info></div><div id=stato></div></div><div id=play><div id=pl></div></div><div id=toast></div>
<div><button class=g data-v=1>Giusto</button><button class=q data-v=2>Quasi</button><button class=s data-v=3>Sbagliato</button></div>
<div><button class=x id=ini>Inizia</button><button class=x id=rip>Riascolta</button></div>
<div><button class=x id=ind>Indietro</button><button class=x id=sal>Salta</button></div>
<div><button class=x id=nco>Non la conosco</button><button class=x id=tite>Titolo errato</button></div>
<p><button class=x id=exp>Esporta voti</button></p>
<p><small>Tastiera: ← giusto · ↑ quasi · → sbagliato · ↓ non la conosco (salta) · spazio = titolo errato · invio = riascolta</small></p>
<script src=famosi.js></script><script>
const N={c:0,'c#':1,d:2,'d#':3,e:4,f:5,'f#':6,g:7,'g#':8,a:9,'a#':10,b:11};
let ctx,osc,g,pos=+(localStorage.pos3310f||0);const voti=JSON.parse(localStorage.voti3310||'{}');
function stop(){if(osc){try{osc.stop()}catch(e){}osc=null}}
let t0p=0,durp=0,raf;
function anima(){const p=ctx?Math.min(1,(ctx.currentTime-t0p)/durp):0;pl.style.width=(100*p)+'%';stato.textContent=p<1?'♪ sta suonando…':'finito: vota o Riascolta';if(p<1)raf=requestAnimationFrame(anima)}
function suona(){stop();const x=L[pos];if(!x)return;ctx=ctx||new AudioContext();ctx.resume();
 const whole=240000/x.b;let t=ctx.currentTime+0.15;g=ctx.createGain();g.gain.value=0;g.connect(ctx.destination);
 osc=ctx.createOscillator();osc.type='square';osc.connect(g);
 for(const tok of x.n.split(' ')){const [n,d]=tok.split(':');let ms=whole/parseInt(d);if(d.endsWith('.'))ms*=1.5;
  if(n!=='-'){const s=N[n.slice(0,-1)]+12*(parseInt(n.slice(-1))-4)-9;
   osc.frequency.setValueAtTime(440*2**(s/12),t);g.gain.setValueAtTime(0.08,t);g.gain.setValueAtTime(0,t+ms/1000*0.9)}
  t+=ms/1000}
 osc.start();osc.stop(t);t0p=ctx.currentTime+0.15;durp=t-t0p;cancelAnimationFrame(raf);anima();mostra()}
function mostra(){const x=L[pos];localStorage.pos3310f=pos;
 document.getElementById('tit').textContent=(pos+1)+'. '+x.a+' - '+x.t;
 document.getElementById('info').textContent=(x.f==='hooktheory'||x.f==='bimmuda'?'trascritto a mano':x.f==='scritto da AI'?'scritto dall AI, da verificare':'da MIDI, fiducia '+Math.round(100*x.c)+'%')+(x.p?' · Billboard '+x.p+' punti':'')+' · '+x.v+' versioni'+(voti[x.i]?' · votato: '+['','giusto','quasi','sbagliato','non la conosco'][voti[x.i]]:'')+(tit[x.i]?' · ⚑ titolo errato':'');
 document.getElementById('pr').style.width=(100*pos/L.length)+'%';
 document.getElementById('cnt').textContent='brano '+(pos+1)+' di '+L.length+' · votati '+L.filter(y=>voti[y.i]).length}
function vai(d){pos=Math.max(0,Math.min(L.length-1,pos+d));suona()}
function avviso(txt,col){toast.textContent=txt;toast.style.background=col;toast.classList.add('on');clearTimeout(window.tt);window.tt=setTimeout(()=>toast.classList.remove('on'),700);if(navigator.vibrate)navigator.vibrate(40)}
function vota(v){if(!L[pos])return;avviso(['','✓ Giusto','≈ Quasi','✗ Sbagliato'][v],['','#3d8b3d','#b8902a','#b04535'][v]);voti[L[pos].i]=v;localStorage.voti3310=JSON.stringify(voti);vai(1)}
document.querySelectorAll('[data-v]').forEach(b=>b.onclick=()=>vota(+b.dataset.v));
ini.onclick=suona;rip.onclick=suona;sal.onclick=()=>{avviso('» Salta','#3a5a40');vai(1)};ind.onclick=()=>{avviso('« Indietro','#3a5a40');vai(-1)};
const tit=JSON.parse(localStorage.titoli3310||'{}');
function titoloErrato(){const x=L[pos];if(!x)return;tit[x.i]=!tit[x.i];if(!tit[x.i])delete tit[x.i];localStorage.titoli3310=JSON.stringify(tit);
 avviso(tit[x.i]?'⚑ Titolo errato':'⚑ tolto','#6a4bb0');mostra()}
function nonConosco(){const x=L[pos];if(!x)return;voti[x.i]=4;localStorage.voti3310=JSON.stringify(voti);avviso('? Non la conosco','#3a5a40');vai(1)}
document.onkeydown=e=>{const k=e.key;
 if(k==='ArrowLeft'||k==='1'){e.preventDefault();vota(1)}
 else if(k==='ArrowUp'||k==='2'){e.preventDefault();vota(2)}
 else if(k==='ArrowRight'||k==='3'){e.preventDefault();vota(3)}
 else if(k==='ArrowDown'){e.preventDefault();nonConosco()}
 else if(k===' '){e.preventDefault();titoloErrato()}
 else if(k==='Enter'){e.preventDefault();suona()}};
tite.onclick=titoloErrato;nco.onclick=nonConosco;
exp.onclick=()=>{const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify({voti,titoli_errati:tit})]));a.download='voti3310.json';a.click()};
mostra();
</script></body></html>'''


def main(famosi, out, nome='famosi'):
    L = json.load(open(famosi, encoding='utf-8'))
    open(os.path.join(out, nome + '.html'), 'w', encoding='utf-8').write(PAGINA.replace('famosi.js', nome + '.js').replace('pos3310f', 'pos3310' + nome))
    with open(os.path.join(out, nome + '.js'), 'w', encoding='utf-8') as f:
        f.write('const L=' + json.dumps(L, ensure_ascii=False) + ';\n')
    print(len(L), 'brani in fila ->', os.path.join(out, nome + '.html'))


if __name__ == '__main__':
    main(*sys.argv[1:])
