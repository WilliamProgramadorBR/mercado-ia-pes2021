# Mercado IA — autor: William (https://github.com/WilliamProgramadorBR)
"""Acha onde o jogo guarda um valor que se muda pelo menu (13/12/2026), pela ponte (marcar/comparar), sem abrir o jogo
de fora. Fluxo, com o jogo PAUSADO:
  python pesquisa\\comparar_menu.py marcar              impressão de todas as páginas
  (muda o valor no menu, ex.: linha defensiva 5 -> 9)
  python pesquisa\\comparar_menu.py comparar            copia as páginas que mudaram
  (muda de novo, ex.: 9 -> 3)
  python pesquisa\\comparar_menu.py comparar 9 3        lista os bytes que foram de 9 para 3 nessas páginas
  (muda de novo, ex.: 3 -> 7)
  python pesquisa\\comparar_menu.py comparar 3 7        idem; 'cruzar' mostra os endereços presentes em todas as listas
  python pesquisa\\comparar_menu.py cruzar
"""
import os
import sys
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, '..', 'cerebro'))
import ponte  # noqa: E402

PASTA = os.path.join(AQUI, 'comparar')


def main():
    os.makedirs(PASTA, exist_ok=True)
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    if cmd == 'marcar':
        for f in os.listdir(PASTA):
            os.remove(os.path.join(PASTA, f))
        print(ponte._pedir('marcar', '\n', timeout=600))
    elif cmd == 'comparar':
        filtro = ' '.join(sys.argv[2:4])
        t = time.time()
        r = ponte._pedir('comparar', filtro + '\n', timeout=600)
        print(r, f'({time.time() - t:.1f} s)')
        txt = open(os.path.join(ponte.PASTA, 'comparar.txt')).read()
        n = len([f for f in os.listdir(PASTA) if f.startswith('passo')])
        open(os.path.join(PASTA, f'passo{n + 1}_{filtro.replace(" ", "-") or "todos"}.txt'), 'w').write(txt)
        linhas = txt.split('\n')[:-1]
        print(len(linhas), 'bytes;', 'primeiros:', linhas[:15])
    elif cmd == 'cruzar':
        listas = []
        for f in sorted(os.listdir(PASTA)):
            if f.startswith('passo') and not f.endswith('todos.txt'):
                listas.append({l.split()[0] for l in open(os.path.join(PASTA, f)) if l.strip()})
        comum = set.intersection(*listas) if listas else set()
        print(len(listas), 'listas filtradas;', len(comum), 'endereços em todas:', sorted(comum)[:50])
    else:
        print(__doc__)


if __name__ == '__main__':
    main()
