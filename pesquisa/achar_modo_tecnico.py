# Mercado IA — autor: William (https://github.com/WilliamProgramadorBR)
"""Quem chama o TÉCNICO DA IA e com que modo (12/12/2026). SÓ LEITURA, fora do jogo, na cópia do código
(pesquisa\\pes2021_codigo.bin, feita por dump_codigo.py).

O que já se sabe (pesquisa de 12/10/2026, simulador_escalacao.md): a partida simulada (0x141332010) põe o modo 3 em
[rbp+0xE4] (0x1413321FC) e chama o técnico da IA (0x1414FF0E0 -> 0x141504580); o modo 1 mantém a escalação guardada.
Nos jogos do USUÁRIO o adversário não usa a escalação guardada (Portuguesa-RJ x Nova Iguaçu, 18/01/2027: 6 de 11
iguais), então outro chamador põe outro modo. Este script lista TODOS os chamadores das duas funções e, em cada um,
as instruções antes da chamada que gravam constantes pequenas na memória ou montam os argumentos.
Uso: python pesquisa\\achar_modo_tecnico.py [pes2021_codigo.bin]
"""
import os
import struct
import sys

import capstone

sys.stdout.reconfigure(encoding='utf-8')
AQUI = os.path.dirname(os.path.abspath(__file__))
ARQ = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1].endswith('.bin') else os.path.join(AQUI, 'pes2021_codigo.bin')
VA = 0x140001000
ALVOS = {0x1414FF0E0: 'técnico da IA (entrada)', 0x141504580: 'técnico da IA (interno)'}
CONHECIDO = 0x1413321FC   # mov dword ptr [rbp+0xE4], 3 (partida simulada)

d = open(ARQ, 'rb').read()
md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
md.detail = False


def ler(va, n):
    return d[va - VA:va - VA + n]


def inicio_funcao(va, limite=0x6000):
    """Início provável da função: depois do último bloco de preenchimento (CC CC ...) antes de va."""
    x = ler(va - limite, limite)
    j = x.rfind(b'\xcc\xcc')
    if j < 0:
        return va - limite
    ini = va - limite + j + 2
    while ler(ini, 1) == b'\xcc':
        ini += 1
    return ini


def chamadores(alvo):
    """Posições de 'call rel32' (E8) e 'jmp rel32' (E9) que caem em alvo."""
    out = []
    i = d.find(b'\xe8')
    while i >= 0:
        if i + 5 <= len(d):
            rel = struct.unpack_from('<i', d, i + 1)[0]
            if VA + i + 5 + rel == alvo:
                out.append(('call', VA + i))
        i = d.find(b'\xe8', i + 1)
    i = d.find(b'\xe9')
    while i >= 0:
        if i + 5 <= len(d):
            rel = struct.unpack_from('<i', d, i + 1)[0]
            if VA + i + 5 + rel == alvo:
                out.append(('jmp', VA + i))
        i = d.find(b'\xe9', i + 1)
    return out


def interessa(ins):
    op = ins.op_str
    if ins.mnemonic == 'mov' and ('ptr [' in op) and op.split(',')[-1].strip().lstrip('-').replace('0x', '').isalnum():
        try:
            v = int(op.split(',')[-1].strip(), 0)
            return 0 <= v <= 16
        except ValueError:
            return False
    if ins.mnemonic in ('lea', 'mov') and op.split(',')[0].strip() in ('rcx', 'rdx', 'r8', 'r9', 'ecx', 'edx', 'r8d', 'r9d'):
        return True
    return ins.mnemonic == 'call'


def mostrar_chamador(tipo, va, antes=0x180):
    fun = inicio_funcao(va)
    ini = max(fun, va - antes)
    # alinha a desmontagem no início da função para não começar no meio de uma instrução
    ins_lista = [i for i in md.disasm(ler(fun, va - fun + 5), fun)]
    print(f'\n=== {tipo} em {va:X} (função começa em ~{fun:X})')
    for ins in ins_lista:
        if ins.address < ini:
            continue
        marca = '>>' if ins.address == va else ('**' if ins.address == CONHECIDO else '  ')
        if ins.address == va or interessa(ins):
            print(f'{marca} {ins.address:X}  {ins.mnemonic:6s} {ins.op_str}')


if __name__ == '__main__':
    print(f'cópia: {ARQ} ({len(d) / 1024 / 1024:.1f} MB a partir de {VA:X})')
    print('instrução conhecida:', ler(CONHECIDO, 10).hex(), '(c785e4000000 03/01 000000 esperado)')
    for alvo, nome in ALVOS.items():
        cs = chamadores(alvo)
        print(f'\n##### {nome} {alvo:X}: {len(cs)} chamador(es): {[f"{t} {v:X}" for t, v in cs]}')
        for t, v in cs:
            mostrar_chamador(t, v)
