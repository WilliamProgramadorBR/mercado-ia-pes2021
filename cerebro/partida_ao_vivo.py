# Mercado IA — autor: William (https://github.com/WilliamProgramadorBR)
"""PARTIDA AO VIVO (22/10/2026): acha, sem varrer a memória inteira, as duas estruturas da partida em andamento —
a base da futura IA DENTRO DA PARTIDA (ver memória ia-na-partida). Só leitura.

  ficha da partida   dois registros de 600 B lado a lado (mandante, visitante), no formato dos blocos de tática do
                     save: nome do técnico em +64, os 3 planos em +120/+280/+440. É ONDE O JOGO LÊ A TÁTICA NA HORA
                     (provado em 20/10: linha defensiva 10 escrita aqui com a bola rolando subiu a zaga do Ipswich).
                     Fica sempre em (base da ALOCAÇÃO) + 0x36790 — conferido em duas sessões do jogo (0x7ff4f9ed6790 e
                     0x7ff4fd146790). Achar = listar as alocações e olhar o nome do técnico do usuário: ~0,3 s.
  placar e relógio   [bola rolando 0/1][pausado 0/1][gols casa][gols fora][f32 relógio = segundos DO TEMPO x 60]
                     (zera no 2º tempo). Muda de lugar a cada partida e nenhum ponteiro fixo leva até ele (7 diretos e
                     13 cadeias de 2 níveis testados em 22/10 falharam na partida seguinte). Achado pela ASSINATURA de 36
                     bytes que fica 0x40 antes do relógio (igual em 20/10 e 22/10), só nas regiões pequenas (<= 1 MB,
                     ~260 MB): ~1,1 s, uma vez por partida; depois são 8 bytes por segundo.
  nível de ataque/   a barra lateral do jogo (Muito defensivo .. Total ataque), guardada de 0 a 4: relógio+0x4d4 =
  defesa             mandante, relógio+0x4e4 = visitante (cópias em +0x4dc/+0x4ec). Achado em 22/10 com fotos em níveis
                     conhecidos (Man Utd x Everton). SÓ LEITURA: o técnico do jogo recalcula o nível do time dele a cada
                     instante (escrito com o jogo rodando, voltou em menos de 1 s; o byte +141 do plano não o controla).
"""
import ctypes
import struct
import time

import memoria as M

ASSINATURA = bytes.fromhex('ff000000 00ffffffffffffffffffffffffffffffffffffffffffffffff000000ff000000'.replace(' ', ''))
DESLOC_RELOGIO = 0x40
OFFSET_FICHA = 0x36790
NIVEL_CASA, NIVEL_FORA = 0x4d4, 0x4e4
NIVEIS = ('muito defensivo', 'defensivo', 'equilibrado', 'ataque', 'total ataque')
TAM_FICHA = 600


def abrir():
    pid = M.pid_do_jogo()
    if not pid:
        return None
    return M.k32.OpenProcess(M.PROCESS_QUERY_INFORMATION | M.PROCESS_VM_READ, False, pid)


def _alocacoes(h):
    addr, mbi, bases = 0, M.MBI(), set()
    while M.k32.VirtualQueryEx(h, ctypes.c_void_p(addr), ctypes.byref(mbi), ctypes.sizeof(mbi)):
        if mbi.State == M.MEM_COMMIT and mbi.Type == M.MEM_PRIVATE and mbi.AllocationBase:
            bases.add(mbi.AllocationBase)
        addr = (mbi.BaseAddress or 0) + mbi.RegionSize
        if addr >= 0x7FFFFFFFFFFF:
            break
    return bases


def achar_ficha(h, tecnico_usuario):
    """{'mandante': endereço, 'visitante': endereço, 'tecnicos': (casa, fora), 'usuario_em_casa': bool} ou None."""
    nome = tecnico_usuario.encode('utf-8') + b'\0'
    for b in _alocacoes(h):
        a = b + OFFSET_FICHA
        x = M.ler(h, a, 2 * TAM_FICHA)
        if not x or len(x) < 2 * TAM_FICHA:
            continue
        casa, fora = x[64:64 + len(nome)] == nome, x[664:664 + len(nome)] == nome
        if casa or fora:
            tec = lambda o: x[o:o + 32].split(b'\0')[0].decode('utf-8', 'replace')
            return {'mandante': a, 'visitante': a + TAM_FICHA, 'tecnicos': (tec(64), tec(664)), 'usuario_em_casa': casa}
    return None


def achar_relogio(h, limite=0x100000):
    """Endereço do relógio da partida em andamento (ou None)."""
    for b, s in M.regioes(h):
        if s > limite:
            continue
        x = M.ler(h, b, s)
        i = x.find(ASSINATURA) if x else -1
        while i >= 0:
            c = b + i + DESLOC_RELOGIO
            y = M.ler(h, c - 4, 8)
            if y and len(y) == 8 and y[0] in (0, 1) and y[1] in (0, 1) and y[2] < 30 and y[3] < 30:
                f = struct.unpack('<f', y[4:])[0]
                if 0 <= f <= 60 * 60 * 70:
                    return c
            i = x.find(ASSINATURA, i + 1)
    return None


def ler(h, relogio):
    """{'rolando', 'pausado', 'gols': [casa, fora], 'segundos', 'niveis': [casa, fora]} (segundos DO TEMPO; zera no
    2º tempo; níveis de 1 = muito defensivo a 5 = total ataque, None se fora da faixa) ou None."""
    y = M.ler(h, relogio - 4, 8)
    if not y or len(y) < 8 or y[0] > 1 or y[1] > 1:
        return None
    n = M.ler(h, relogio + NIVEL_CASA, 0x14)
    niv = [struct.unpack_from('<I', n, 0)[0], struct.unpack_from('<I', n, 0x10)[0]] if n and len(n) == 0x14 else [None, None]
    return {'rolando': bool(y[0]), 'pausado': bool(y[1]), 'gols': [y[2], y[3]],
            'segundos': round(struct.unpack('<f', y[4:])[0] / 60, 1),
            'niveis': [v + 1 if v is not None and 0 <= v <= 4 else None for v in niv]}


if __name__ == '__main__':
    import sys
    h = abrir()
    t0 = time.time()
    f = achar_ficha(h, sys.argv[1] if len(sys.argv) > 1 else 'Filipe Luís')
    t1 = time.time()
    r = achar_relogio(h)
    t2 = time.time()
    print(f'ficha: {f and {k: (hex(v) if isinstance(v, int) and not isinstance(v, bool) else v) for k, v in f.items()}} ({t1 - t0:.2f} s)')
    print(f'relógio: {r and hex(r)} ({t2 - t1:.2f} s) -> {r and ler(h, r)}')
