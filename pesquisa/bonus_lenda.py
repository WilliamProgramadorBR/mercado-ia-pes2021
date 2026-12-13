# Mercado IA — autor: William (https://github.com/WilliamProgramadorBR)
"""PESQUISA DO BÔNUS DO LENDA (13/12/2026). Só leitura da memória, pela ponte no jogo (pedidos 'procurar' e 'ler').

Ideia: o mesmo amistoso (mesmos times) jogado no LENDA e numa dificuldade mais baixa (MercadoIA.lua 1.6 força a
dificuldade com mercado_ponte\\dificuldade_forcada.txt). Em cada um, com a partida rolando:
  coletar   para cada jogador dos dois times, acha na memória todas as cópias do id dele (u32) e guarda 2 KB em volta
            de cada uma (pesquisa\\bonus\\<rótulo>\\). Junto vão os atributos da base (ficha de 380 B da foto).
  comparar  alinha as cópias dos dois rótulos (mesmo jogador, mesmo formato em volta do id) e lista os bytes que mudam
            entre as dificuldades. Bônus de atributo = bytes que sobem no Lenda só para os jogadores da IA e que batem
            com um atributo da base (ex.: velocidade 80 na base, 80 no Profissional, 84 no Lenda).

  python pesquisa\\bonus_lenda.py coletar lenda "TIME DO USUARIO" "TIME DA IA"
  python pesquisa\\bonus_lenda.py coletar profissional "TIME DO USUARIO" "TIME DA IA"
  python pesquisa\\bonus_lenda.py comparar lenda profissional
"""
import glob
import json
import os
import struct
import sys
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, '..', 'cerebro'))
sys.stdout.reconfigure(encoding='utf-8')

import ponte  # noqa: E402
import save_ml  # noqa: E402

PASTA = os.path.join(AQUI, 'bonus')
JANELA = 2048          # bytes antes e depois de cada cópia do id
MAX_COPIAS = 256


def _save():
    arqs = glob.glob(os.path.join(AQUI, '..', 'save_work', '*', 'dec', 'data.dat'))
    return save_ml.SaveML(max(arqs, key=os.path.getmtime))


def _time(s, nome):
    nome = nome.strip().upper()
    for i in range(2000):
        if s.name(i).strip().upper() == nome:
            return i
    raise SystemExit(f'time não encontrado no save: {nome}')


def procurar(dados, mascara=None, maximo=MAX_COPIAS):
    txt = dados.hex() + (' ' + mascara.hex() if mascara else ' -') + f' {maximo}\n'
    r = ponte._pedir('procurar', txt, timeout=300)
    with open(os.path.join(ponte.PASTA, 'procurar.txt')) as f:
        return [int(x, 16) for x in f.read().split()], r


def coletar(rotulo, usuario, ia):
    """Uma passada só pela memória (pedido 'coletar' da ponte): todas as cópias dos ids dos jogadores dos dois times."""
    s = _save()
    destino = os.path.join(PASTA, rotulo)
    os.makedirs(destino, exist_ok=True)
    idx = {'rotulo': rotulo, 'quando': time.strftime('%Y-%m-%d %H:%M:%S'), 'times': {}, 'copias': {}}
    todos = []
    for lado, nome in (('usuario', usuario), ('ia', ia)):
        ti = _time(s, nome)
        pids = [p for _, p in s.squad(ti)]
        idx['times'][lado] = {'ti': ti, 'nome': s.name(ti).strip(), 'pids': pids}
        todos += pids
    t0 = time.time()
    r = ponte._pedir('coletar', f'{JANELA:x} {MAX_COPIAS} ' + ' '.join(map(str, todos)) + '\n', timeout=900)
    with open(os.path.join(ponte.PASTA, 'coleta.bin'), 'rb') as f:
        x = f.read()
    rec = 16 + 2 * JANELA
    for k in range(0, len(x) - rec + 1, rec):
        pid, _, e = struct.unpack_from('<IIQ', x, k)
        with open(os.path.join(destino, f'{pid}_{e:x}.bin'), 'wb') as f:
            f.write(x[k + 16:k + rec])
        idx['copias'].setdefault(str(pid), []).append(e)
    with open(os.path.join(destino, 'indice.json'), 'w', encoding='utf-8') as f:
        json.dump(idx, f, ensure_ascii=False, indent=1)
    print(f'coleta {rotulo}: {r} em {time.time() - t0:.0f} s -> {destino}')
    for lado in ('usuario', 'ia'):
        n = [len(idx['copias'].get(str(p), [])) for p in idx['times'][lado]['pids']]
        print(f'  {lado} {idx["times"][lado]["nome"]}: {len(n)} jogadores, cópias por jogador {min(n)}..{max(n)}')


def _carregar(rotulo):
    d = os.path.join(PASTA, rotulo)
    idx = json.load(open(os.path.join(d, 'indice.json'), encoding='utf-8'))
    blocos = {}
    for pid, ends in idx['copias'].items():
        for e in ends:
            with open(os.path.join(d, f'{pid}_{e:x}.bin'), 'rb') as f:
                blocos.setdefault(int(pid), []).append((e, f.read()))
    return idx, blocos


def comparar(ra, rb):
    ia_, ba = _carregar(ra)
    ib_, bb = _carregar(rb)
    lado = {p: 'ia' for p in ia_['times']['ia']['pids']}
    lado.update({p: 'usuario' for p in ia_['times']['usuario']['pids']})
    # por (pid, deslocamento relativo entre cópias): pareia cópia a cópia pela maior semelhança do entorno
    difs = {}   # (lado, offset relativo ao id) -> lista de (pid, a, b)
    for pid, la in ba.items():
        lb = bb.get(pid, [])
        for ea, xa in la:
            melhor, nota = None, -1
            for eb, xb in lb:
                n = sum(1 for k in range(len(xa)) if xa[k] == xb[k])
                if n > nota:
                    melhor, nota = xb, n
            if melhor is None or nota < len(xa) * 0.6:
                continue
            for k in range(len(xa)):
                if xa[k] != melhor[k]:
                    difs.setdefault((lado.get(pid, '?'), k - JANELA), []).append((pid, xa[k], melhor[k]))
    print(f'{ra} x {rb}: offsets (relativos ao id) que mudam, por lado')
    linhas = []
    for (lad, off), v in difs.items():
        sobe = sum(1 for _, a, b in v if a > b)
        linhas.append((len(v), lad, off, sobe, v[:4]))
    for n, lad, off, sobe, ex in sorted(linhas, reverse=True)[:80]:
        print(f'  {lad:7s} {off:+6d}  {n:4d} jogador(es), {sobe} maior(es) no {ra}  ex.: {ex}')


if __name__ == '__main__':
    if len(sys.argv) >= 5 and sys.argv[1] == 'coletar':
        coletar(sys.argv[2], sys.argv[3], sys.argv[4])
    elif len(sys.argv) >= 4 and sys.argv[1] == 'comparar':
        comparar(sys.argv[2], sys.argv[3])
    else:
        print(__doc__)
