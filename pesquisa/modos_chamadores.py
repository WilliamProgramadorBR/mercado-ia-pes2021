# Mercado IA — autor: William (https://github.com/WilliamProgramadorBR)
"""Tabela dos chamadores do técnico da IA (0x1414FF0E0) com o MODO que cada um passa (12/12/2026, só leitura).
O 3º argumento (r8) aponta para um bloco cujo campo +4 é o modo; o chamador grava a constante logo antes da chamada."""
import re
import sys

import achar_modo_tecnico as A

sys.stdout.reconfigure(encoding='utf-8')
md = A.md
linhas = []
for _, va in A.chamadores(0x1414FF0E0):
    fun = A.inicio_funcao(va)
    ins = list(md.disasm(A.ler(fun, va - fun + 5), fun))
    r8 = None
    for i in reversed(ins):
        if i.mnemonic == 'lea' and i.op_str.startswith('r8, ['):
            r8 = i.op_str[5:-1].replace(' ', '')
            break
    modo, onde = None, None
    if r8:
        m = re.match(r'(r\w+)([+-]0x[0-9a-f]+)?$', r8)
        if m:
            base, off = m.group(1), int(m.group(2) or '0', 16)
            alvo = off + 4
            for i in reversed(ins):
                op = i.op_str.replace(' ', '')
                mm = re.match(r'dwordptr\[(r\w+)([+-]0x[0-9a-f]+)?\],(0x[0-9a-f]+|\d+)$', op)
                if i.mnemonic == 'mov' and mm and mm.group(1) == base and int(mm.group(2) or '0', 16) == alvo:
                    modo, onde = int(mm.group(3), 0), i.address
                    break
                mr = re.match(r'dwordptr\[(r\w+)([+-]0x[0-9a-f]+)?\],(\w+)$', op)
                if i.mnemonic == 'mov' and mr and mr.group(1) == base and int(mr.group(2) or '0', 16) == alvo:
                    modo, onde = f'registro {mr.group(3)}', i.address
                    break
    linhas.append((va, fun, r8, modo, onde))
print(f'{"chamada":>10} {"função":>10}  {"r8":>14}  modo  (gravado em)')
for va, fun, r8, modo, onde in linhas:
    print(f'{va:10X} {fun:10X}  {str(r8):>14}  {str(modo):5s} {f"{onde:X}" if isinstance(onde, int) else ""}{"   <- partida simulada (patch 3->1)" if onde == 0x1413321FC else ""}')
