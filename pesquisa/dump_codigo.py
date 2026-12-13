# Mercado IA — autor: William (https://github.com/WilliamProgramadorBR)
"""Copia o CÓDIGO do PES2021.exe do GOGOSZ ULTIMATE 2027 que já está aberto na memória (12/12/2026). SÓ LEITURA.

No disco o executável está cifrado pelo Themida; na memória, depois que o jogo abre, o código é o original (a
instrução do técnico da IA em 0x1413321FC bate byte a byte). Quem lê é a ponte no jogo (MercadoPonte.dll, pedido
"ler"), de DENTRO do processo: nenhum programa de fora abre o jogo, então o GOGOSZ não fecha nada.
Uso (jogo aberto, numa carreira): python pesquisa\\dump_codigo.py  ->  pesquisa\\pes2021_codigo.bin
"""
import os
import sys
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, '..', 'cerebro'))
import ponte  # noqa: E402

VA, TAM = 0x140001000, 0x252E000          # 1ª seção do executável (o código do jogo)
ALVO = 0x1413321FC
MODO3 = bytes.fromhex('c785e400000003000000')
MODO1 = bytes.fromhex('c785e400000001000000')

if not ponte.viva():
    sys.exit('ponte no jogo fora do ar: abra o jogo (MercadoIA.lua 1.5.1 + MercadoPonte.dll com o pedido "ler")')
t = time.time()
dados, lidos = ponte.ler(VA, TAM, timeout=300)
ins = dados[ALVO - VA:ALVO - VA + 10]
print(f'{lidos / 1024 / 1024:.1f} MB lidos de {TAM / 1024 / 1024:.1f} MB em {time.time() - t:.1f} s; '
      f'instrução do técnico: {"modo 1 (patch ativo)" if ins == MODO1 else "modo 3" if ins == MODO3 else ins.hex()}')
destino = os.path.join(AQUI, 'pes2021_codigo.bin')
with open(destino, 'wb') as f:
    f.write(dados)
print('gravado em', destino)
