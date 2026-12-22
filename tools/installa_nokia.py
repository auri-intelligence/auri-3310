"""Compila AurI OS e lo copia sull'ESP32 collegato via USB.

  py tools/installa_nokia.py            compila e copia (la porta la trova mpremote)
  py tools/installa_nokia.py COM5       porta scelta a mano
  py tools/installa_nokia.py --prova    compila e mostra i comandi, senza toccare la scheda

Serve mpremote (py -m pip install mpremote) e MicroPython gia' sulla scheda: vedi docs/montaggio-banco.md.
main.py si copia per ultimo: se la copia si interrompe, il telefono non parte con meta' dei file.
firmware/config.json (Wi-Fi e token) va solo sulla scheda via USB; se non c'e' si copia l'esempio.
"""
import importlib.util
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import compila_mpy  # noqa: E402


def comandi(porta=''):
    base = [sys.executable, '-m', 'mpremote'] + (['connect', porta] if porta else [])
    b = compila_mpy.OUT
    cfg = os.path.join(ROOT, 'firmware', 'config.json')
    if not os.path.exists(cfg):
        cfg = os.path.join(b, 'config.example.json')
    return [base + ['cp', '-r'] + [os.path.join(b, d) for d in ('auri', 'apps', 'hal')] + [':'],
            base + ['cp', os.path.join(b, 'collaudo.py'), ':collaudo.py'],
            base + ['cp', cfg, ':config.json'],
            base + ['cp', os.path.join(b, 'main.py'), ':main.py']]


def main():
    args = [a for a in sys.argv[1:] if a != '--prova']
    if compila_mpy.main():
        return 1
    cmd = comandi(args[0] if args else '')
    if '--prova' in sys.argv:
        for c in cmd:
            print(' '.join(c[1:]))
        return 0
    if importlib.util.find_spec('mpremote') is None:
        print('Manca mpremote:  "%s" -m pip install mpremote' % sys.executable)
        return 1
    for c in cmd:
        if subprocess.run(c).returncode:
            print('Copia interrotta. Scheda collegata? Altri programmi sulla porta (monitor seriale)?')
            return 1
    print('Fatto. Collaudo: py -m mpremote repl, Ctrl-C, import collaudo. Avvio normale: tasto RST.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
