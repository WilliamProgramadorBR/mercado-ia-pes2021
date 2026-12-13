# Mercado IA — autor: William (https://github.com/WilliamProgramadorBR)
"""Sonda do técnico da IA dentro do jogo (12/12/2026, pesquisa). Precisa da MercadoPonte.dll com o pedido 'sonda'.

  python pesquisa\\sonda_tecnico.py ligar      anota cada chamada do técnico da IA em <jogo>\\mercado_ponte\\sonda.log
  python pesquisa\\sonda_tecnico.py desligar   devolve os bytes originais das duas funções
  python pesquisa\\sonda_tecnico.py resumo [desde HH:MM:SS]
                                               tabela: hora, função, quem chamou (função do chamador), modo, time

Objetivo: descobrir qual chamador escala o ADVERSÁRIO nos jogos do usuário (não usa a escalação guardada) e com que
modo, para corrigir do mesmo jeito que a partida simulada (0x1413321FC, modo 3 -> 1).
"""
import glob
import os
import re
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, '..', 'cerebro'))
sys.stdout.reconfigure(encoding='utf-8')

import ponte  # noqa: E402

# chamadores conhecidos do técnico (modos_chamadores.py): local da chamada -> (função, modo gravado)
CONHECIDOS = {0x14133221C: 'partida simulada (patch 3->1)', 0x1414FF24C: 'entrada -> interno'}


def _nomes():
    """Nomes dos times pelo save decifrado mais recente (save_work/*/dec/data.dat); {} se não houver."""
    try:
        import save_ml
        arqs = glob.glob(os.path.join(AQUI, '..', 'save_work', '*', 'dec', 'data.dat'))
        if not arqs:
            return {}
        s = save_ml.SaveML(max(arqs, key=os.path.getmtime))
        return {i: s.name(i) for i in range(1700)}
    except Exception as e:  # só para a tabela ficar mais legível
        print('(sem nomes de time:', e, ')')
        return {}


def resumo(desde=None):
    try:
        import achar_modo_tecnico as A
        fun = A.inicio_funcao
    except Exception:
        fun = None
    nomes = _nomes()
    arq = os.path.join(ponte.PASTA, 'sonda.log')
    if not os.path.exists(arq):
        print('sem sonda.log ainda')
        return
    rx = re.compile(r'^(\S+) (entrada|interno) thr=(\d+) ret=(\w+) modo=(-?\d+) rcx=(\w+) rdx=(\w+)\(bloco (-?\d+)\) '
                    r'r8=(\w+) r9=(\w+) pilha=(\S*) r8d=(\S+) rdxd=(\S+)')
    contagem = {}
    for linha in open(arq, encoding='utf-8', errors='replace'):
        linha = linha.rstrip('\n')
        hora = linha.split(' ', 1)[0]
        if desde and hora < desde:
            continue
        if ' NOTA ' in linha:
            print(f'\n---- {linha}')
            continue
        m = rx.match(linha)
        if not m:
            continue
        hora, qual, thr, ret, modo, rcx, rdx, bloco, r8, r9, pilha, r8d, rdxd = m.groups()
        ret = int(ret, 16)
        f = fun(ret) if fun and 0x140001000 < ret < 0x14252F000 else None
        # a DLL conta blocos de 600 B desde o início da tabela; o registro do time começa em +56 do bloco anterior
        # ao dele (tatica_save.escalacao), então o time é bloco+1
        bloco = int(bloco) + 1 if int(bloco) >= 0 else -1
        nome = nomes.get(bloco, '') if bloco >= 0 else ''
        esc = rdxd[0x220 * 2:0x248 * 2] if rdxd != '?' else ''
        chave = (qual, ret, modo)
        contagem[chave] = contagem.get(chave, 0) + 1
        cadeia = ','.join(p for p in pilha.split(',')[:5] if p)
        print(f'{hora} {qual:7s} ret={ret:X} fun={f or 0:X} modo={modo:>2} time={bloco:5d} {nome[:22]:22s} '
              f'r9={r9} thr={thr} {CONHECIDOS.get(ret, "")}')
        print(f'      pilha {cadeia}   escalação(+0x220) {esc}')
    print('\nchamadas por (função, retorno, modo):')
    for (qual, ret, modo), n in sorted(contagem.items(), key=lambda x: -x[1]):
        print(f'  {n:5d}  {qual:7s} ret={ret:X} modo={modo} {CONHECIDOS.get(ret, "")}')


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'resumo'
    if cmd in ('ligar', 'desligar'):
        print(ponte._pedir('sonda', cmd + '\n', timeout=30))
    elif cmd == 'resumo':
        resumo(sys.argv[3] if len(sys.argv) > 3 and sys.argv[2] == 'desde' else None)
    else:
        print(__doc__)
