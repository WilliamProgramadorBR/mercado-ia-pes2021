# Mercado IA — autor: William (https://github.com/WilliamProgramadorBR)
"""GUARDIÃO (13/12/2026): mantém o Mercado IA instalado no jogo depois das ATUALIZAÇÕES do GOGOSZ ULTIMATE.

Uma atualização do patch pode trocar o sider.ini (some a linha do nosso módulo ou o luajit.ext.enabled) e a pasta
modules. Rodado pelo JOGAR_COM_MERCADO_IA.bat ANTES de abrir o jogo (e à mão: python cerebro\\guardiao.py), confere e
repõe, sempre com backup em Backups\\sider:
  modules\\MercadoIA.lua                    = dist\\MercadoIA\\app\\sider\\MercadoIA.lua
  modules\\MercadoIA\\MercadoPonte.dll       = dist\\MercadoIA\\app\\sider\\MercadoIA\\MercadoPonte.dll (só com o jogo fechado)
  sider.ini: lua.enabled = 1, luajit.ext.enabled = 1 (o ffi da ponte) e lua.module = "MercadoIA.lua" ativo
O código das correções (MercadoIA.lua 1.6) já procura as instruções por padrão de bytes se o PES2021.exe mudar.
Registro: historico\\guardiao.log.
"""
import datetime as dt
import os
import re
import shutil
import sys

import caminhos

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.normpath(os.path.join(HERE, '..'))
FONTE = os.path.join(TOOLS, 'dist', 'MercadoIA', 'app', 'sider')
LOG = os.path.join(HERE, 'historico', 'guardiao.log')


def _log(txt):
    linha = f'{dt.datetime.now():%Y-%m-%d %H:%M:%S} {txt}'
    print(linha, flush=True)
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with open(LOG, 'a', encoding='utf-8') as f:
            f.write(linha + '\n')
    except OSError:
        pass


def _backup(caminho):
    if os.path.exists(caminho):
        destino = os.path.join(TOOLS, 'Backups', 'sider')
        os.makedirs(destino, exist_ok=True)
        shutil.copy2(caminho, os.path.join(destino, f'{os.path.basename(caminho)}.{dt.datetime.now():%Y%m%d_%H%M%S}'))


def _igual(a, b):
    try:
        with open(a, 'rb') as x, open(b, 'rb') as y:
            return x.read() == y.read()
    except OSError:
        return False


def _copiar(origem, destino, nome, jogo_aberto=False):
    if not os.path.isfile(origem):
        return f'ERRO: {nome} não está no pacote ({origem})'
    if _igual(origem, destino):
        return None
    if jogo_aberto:
        return f'{nome} desatualizado, mas o jogo está aberto: feche o jogo e rode de novo'
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    _backup(destino)
    shutil.copy2(origem, destino)
    return f'{nome} reposto'


def _ativa(l):
    return not l.lstrip().startswith(';')


def ajustar_ini(txt):
    """(novo texto, [o que mudou]). Mantém o resto do sider.ini como está."""
    feito = []
    nl = '\r\n' if '\r\n' in txt else '\n'
    linhas = txt.split(nl)
    for chave in ('lua.enabled', 'luajit.ext.enabled'):
        rx = re.compile(r'^(\s*);?\s*' + re.escape(chave) + r'\s*=\s*(\S*)')
        achou = False
        for i, l in enumerate(linhas):
            m = rx.match(l)
            if m:
                achou = True
                if not _ativa(l) or m.group(2) != '1':
                    linhas[i] = f'{m.group(1)}{chave} = 1'
                    feito.append(f'{chave} = 1')
                break
        if not achou:
            linhas.insert(0, f'{chave} = 1')
            feito.append(f'{chave} = 1 (acrescentado)')
    rx_mod = re.compile(r'^\s*;?\s*lua\.module\s*=\s*"MercadoIA\.lua"')
    mods = [i for i, l in enumerate(linhas) if rx_mod.match(l)]
    if not any(_ativa(linhas[i]) for i in mods):
        if mods:
            linhas[mods[0]] = 'lua.module = "MercadoIA.lua"'
        else:
            ult = max((i for i, l in enumerate(linhas) if re.match(r'\s*;?\s*lua\.module\s*=', l)), default=None)
            linhas.insert(len(linhas) if ult is None else ult + 1, 'lua.module = "MercadoIA.lua"')
        feito.append('lua.module = "MercadoIA.lua"')
    return nl.join(linhas), feito


def conferir(jogo=None, jogo_aberto=None):
    """Confere e repõe. Devolve a lista do que fez (vazia = estava tudo certo)."""
    jogo = jogo or caminhos.GAME_DIR
    if jogo_aberto is None:
        try:
            import memoria
            jogo_aberto = memoria.pid_do_jogo() is not None
        except Exception:  # noqa: BLE001
            jogo_aberto = False
    feito = []
    ini = os.path.join(jogo, 'sider.ini')
    if not os.path.isfile(ini):
        return [f'ERRO: sider.ini não encontrado em {jogo}']
    for r in (_copiar(os.path.join(FONTE, 'MercadoIA.lua'), os.path.join(jogo, 'modules', 'MercadoIA.lua'),
                      'MercadoIA.lua'),
              _copiar(os.path.join(FONTE, 'MercadoIA', 'MercadoPonte.dll'),
                      os.path.join(jogo, 'modules', 'MercadoIA', 'MercadoPonte.dll'), 'MercadoPonte.dll', jogo_aberto)):
        if r:
            feito.append(r)
    with open(ini, 'rb') as f:
        cru = f.read()
    txt = cru.decode('utf-8', errors='surrogateescape')
    novo, mud = ajustar_ini(txt)
    if mud:
        _backup(ini)
        with open(ini, 'wb') as f:
            f.write(novo.encode('utf-8', errors='surrogateescape'))
        feito.append('sider.ini: ' + ', '.join(mud))
    return feito


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    r = conferir()
    if r:
        for x in r:
            _log('guardião: ' + x)
    else:
        print('guardião: Mercado IA instalado e em dia no jogo')
