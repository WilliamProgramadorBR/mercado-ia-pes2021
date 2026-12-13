# Mercado IA — autor: William (https://github.com/WilliamProgramadorBR)
"""Teste da MercadoPonte.dll FORA do jogo: este processo faz o papel do jogo.
Põe na própria memória uma foto antiga dos jogadores e um save descriptografado (súmulas, agenda e blocos de time),
carrega a DLL e faz os 4 pedidos pelo mesmo cliente que a Central usa (cerebro/ponte.py).
Uso: python ponte_no_jogo\\teste\\teste_ponte.py <foto.bin> <data.dat>
"""
import ctypes
import os
import sys
import tempfile
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, '..', '..', 'cerebro'))
pasta = tempfile.mkdtemp(prefix='ponte_teste_')
os.environ['MERCADO_PONTE_DIR'] = pasta

foto_orig = open(sys.argv[1], 'rb').read()
save = bytearray(open(sys.argv[2], 'rb').read())        # bytearray: a DLL vai escrever nele (escalação)
memoria_jogo = [bytearray(foto_orig), save]               # mantém vivos na memória deste processo

dll = ctypes.CDLL(os.path.join(AQUI, '..', 'build', 'MercadoPonte.dll'))
assert dll.Ponte_Iniciar() == 1
import ponte  # noqa: E402
ponte.PASTA = pasta
for _ in range(30):
    if ponte.viva():
        break
    time.sleep(0.2)
assert ponte.viva(), 'sem batimento'

# 1. foto
destino = os.path.join(pasta, 'snap.bin')
t = time.time()
n, base = ponte.foto(destino)
import dados  # noqa: E402
P1, P2 = dados._load_players(sys.argv[1]), dados._load_players(destino)
print(f'FOTO: {n} fichas, {time.time() - t:.1f} s; jogadores: original {len(P1)} / pela ponte {len(P2)}; iguais: {P1.keys() == P2.keys()}')

# 2. jogos
import partidas_save as ps  # noqa: E402
import pulso  # noqa: E402
t = time.time()
js = pulso._jogos_da_regiao(ponte.jogos())
ref = ps._todas(bytes(save)) + ps._agenda(bytes(save))
chave = lambda p: (tuple(p['data']), p['comp'], p['time1'], p['time2'])
print(f'JOGOS: {len(js)} pela ponte, {time.time() - t:.1f} s; no save {len(ref)}; '
      f'todos os do save presentes: {set(map(chave, ref)) <= set(map(chave, js))}')

# 3. blocos + 4. escrever
import tatica_save as T  # noqa: E402
T.configurar(bytes(save))   # 12/12/2026: 731 blocos no jogo original, 1681 no GOGOSZ ULTIMATE 2027
o_ref = T.BASE + 200 * T.TAM
tab, b0 = ponte.blocos(200 * T.TAM + 56, save[o_ref + 56:o_ref + 96], T.N * T.TAM + 64)
end_save = ctypes.addressof((ctypes.c_char * len(save)).from_buffer(save))
print(f'BLOCOS: b0 {b0:#x} (esperado {end_save + T.BASE:#x}); {T.N} blocos; tabela igual ao save: {tab[:T.N * 600] == bytes(save[T.BASE:T.BASE + T.N * 600])}')
ti = 50 if T.N <= 731 else 1200   # no GOGOSZ, um time além do antigo limite de 730
rel = T.escalacao(bytes(save), ti) - T.BASE
antes = bytes(tab[rel:rel + 40])
novo = bytes(reversed(antes[:11])) + antes[11:]
m = ponte.Blocos(tab, b0)
m.escrever(rel, novo, antes, 'teste|50')
m.escrever(rel, antes, b'\x00' * 40, 'teste|errado')   # esperado errado: não pode escrever
res = m.enviar()
print('ESCREVER:', res, '| na memória:', bytes(save[T.BASE + rel:T.BASE + rel + 40]) == novo)
falta = [p for p in ref if chave(p) not in set(map(chave, js))]
if falta:
    print('FALTAM', len(falta), [(p['data'], p['comp'], p['time1'], p['time2'], p.get('flag'), p['pos']) for p in falta[:6]])
