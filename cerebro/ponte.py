# Mercado IA — autor: William (https://github.com/WilliamProgramadorBR)
"""CLIENTE DA PONTE NO JOGO (12/12/2026).

O GOGOSZ ULTIMATE fecha o jogo quando um programa de fora abre o processo dele. A MercadoPonte.dll (carregada pelo
MercadoIA.lua 1.5 dentro do jogo; código em ponte_no_jogo/) faz por dentro o que antes era feito de fora, a pedido
deste módulo, por arquivos em <jogo>\\mercado_ponte\\:
  foto()       tabela de fichas dos jogadores -> mercado_snap.bin (o mesmo formato de memoria.foto)
  jogos()      registros de partida da memória (súmulas e agenda), emendados -> bytes para pulso._jogos_da_regiao
  blocos()     tabela de blocos de time (731 x 600 B; 1681 no GOGOSZ; escalações e táticas) -> (bytes, b0)
  escrever()   escalações: [(rel, esperado, dados)] relativos ao b0; a ponte confere `esperado` antes de escrever
Nada aqui abre o processo do jogo.
"""
import os
import time

import caminhos

PASTA = os.path.join(caminhos.GAME_DIR, 'mercado_ponte')
VIVO_MAX = 10   # s sem batimento = ponte fora (jogo fechado ou DLL não carregada)
# 12/12/2026: a DLL da 1ª versão batia o ponte.vivo no mesmo laço que atende os pedidos; durante a foto (~30 s no jogo)
# o batimento parava. Depois que a ponte PEGOU o pedido, só desiste se ficar tanto tempo sem batimento.
VIVO_MAX_ATENDENDO = 150


def viva(limite=VIVO_MAX):
    try:
        return time.time() - os.path.getmtime(os.path.join(PASTA, 'ponte.vivo')) <= limite
    except OSError:
        return False


def _pedir(nome, texto='', timeout=120):
    if not viva():
        raise RuntimeError('ponte no jogo indisponível (jogo fechado ou MercadoIA.lua 1.5 / MercadoPonte.dll não carregados)')
    resp = os.path.join(PASTA, f'{nome}.resposta')
    try:
        os.remove(resp)
    except OSError:
        pass
    tmp = os.path.join(PASTA, f'{nome}.pedido.tmp')
    with open(tmp, 'w', encoding='utf-8', newline='\n') as f:
        f.write(texto)
    pedido = os.path.join(PASTA, f'{nome}.pedido')
    os.replace(tmp, pedido)
    fim = time.time() + timeout
    while time.time() < fim:
        if os.path.exists(resp):
            for _ in range(20):
                try:
                    with open(resp, encoding='utf-8') as f:
                        r = f.read()
                    os.remove(resp)
                    break
                except PermissionError:
                    time.sleep(0.1)
            else:
                raise RuntimeError(f'ponte: resposta de {nome} presa')
            if r.startswith('erro'):
                raise RuntimeError(f'ponte ({nome}): {r.strip()[5:]}')
            return r
        if not viva(VIVO_MAX if os.path.exists(pedido) else VIVO_MAX_ATENDENDO):
            raise RuntimeError(f'ponte parou no meio do pedido {nome} (o jogo fechou?)')
        time.sleep(0.3)
    raise RuntimeError(f'ponte: sem resposta para {nome} em {timeout} s')


def foto(destino, log=print):
    """Como memoria.foto: devolve (n_fichas, endereço da região)."""
    r = _pedir('foto', os.path.abspath(destino) + '\n', timeout=180).split()
    n, base = int(r[1]), int(r[2], 16)
    log(f'foto da memória (pela ponte no jogo): {n} fichas na região {base:#x} ({int(r[3]) // 1024 // 1024} MB)')
    return n, base


def jogos():
    """Bytes com os registros de partida (596 B cada) achados na memória do jogo."""
    _pedir('jogos', timeout=180)
    with open(os.path.join(PASTA, 'jogos.bin'), 'rb') as f:
        return f.read()


def blocos(rel, assinatura, tamanho=None):
    """(tabela de blocos de time a partir do b0, b0). A ponte acha o b0 pela assinatura que fica em b0+rel.
    tamanho (12/12/2026) = bytes da tabela (tatica_save.N * 600 + 64; 1681 blocos no GOGOSZ ULTIMATE 2027). A DLL
    antiga ignora e manda 731 blocos: os times além disso ficam de fora (a leitura não confere e não escreve)."""
    extra = f' {tamanho:x}' if tamanho else ''
    r = _pedir('blocos', f'{rel:x} {bytes(assinatura).hex()}{extra}\n', timeout=180).split()
    with open(os.path.join(PASTA, 'blocos.bin'), 'rb') as f:
        return f.read(), int(r[1], 16)


def ler(va, n, timeout=180):
    """12/12/2026 (pesquisa, só leitura): n bytes a partir de va dentro do jogo (páginas não legíveis voltam zeradas)."""
    r = _pedir('ler', f'{va:x} {n:x}\n', timeout=timeout).split()
    with open(os.path.join(PASTA, 'ler.bin'), 'rb') as f:
        return f.read(), int(r[1])


PEDACO = 120   # bytes por linha: a DLL lê cada campo hex com %255s (127 bytes no máximo)


def escrever(itens):
    """itens = [(rel, esperado, dados)]; devolve uma situação por item: 'escrito', 'igual', 'mudou' ou 'erro ...'.
    12/12/2026: item grande (plano de jogo da IA adversária, 365 B) vai em pedaços de PEDACO bytes; pedaço que não
    muda nem é enviado. A situação do item é a pior dos pedaços."""
    partes, dono = [], []
    for k, (rel, esp, dad) in enumerate(itens):
        esp, dad = bytes(esp), bytes(dad)
        for i in range(0, len(dad), PEDACO):
            if esp[i:i + PEDACO] != dad[i:i + PEDACO]:
                partes.append((rel + i, esp[i:i + PEDACO], dad[i:i + PEDACO]))
                dono.append(k)
    sit = ['igual'] * len(itens)
    if not partes:
        return sit
    txt = ''.join(f'{rel:x} {esp.hex()} {dad.hex()}\n' for rel, esp, dad in partes)
    linhas = _pedir('escrever', txt, timeout=60).splitlines()[1:]
    linhas = (linhas + ['erro sem resposta'] * len(partes))[:len(partes)]
    for k, r in zip(dono, linhas):
        if r not in ('escrito', 'igual'):
            sit[k] = r if sit[k] in ('escrito', 'igual') else sit[k]
        elif r == 'escrito' and sit[k] == 'igual':
            sit[k] = 'escrito'
    return sit


class Blocos:
    """Tabela de blocos de time lida pela ponte: leituras locais, escritas em lote (escalacao_ia.preparar, mem=)."""

    def __init__(self, tab, b0):
        self.tab, self.b0, self.fila = bytearray(tab), b0, []

    def ler(self, rel, n):
        return bytes(self.tab[rel:rel + n])

    def escrever(self, rel, dados, esperado, chave=None):
        self.fila.append((rel, bytes(esperado), bytes(dados), chave))

    def enviar(self):
        """[(chave, situação)] de cada escrita da fila."""
        fila, self.fila = self.fila, []
        res = escrever([(r, e, d) for r, e, d, _ in fila])
        for (r, _, d, _), s in zip(fila, res):   # a cópia local acompanha o que foi escrito (leituras seguintes)
            if s in ('escrito', 'igual'):
                self.tab[r:r + len(d)] = d
        return [(c, s) for (_, _, _, c), s in zip(fila, res)]
