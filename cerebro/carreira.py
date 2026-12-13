# Mercado IA — autor: William (https://github.com/WilliamProgramadorBR)
"""Qual é o time do usuário numa carreira da ML (data.dat descriptografado). SOMENTE LEITURA.

Descoberto em 10/10/2026 comparando 4 carreiras (Man Utd 13, Flamengo 122, Atlético de Madrid 41, Wolverhampton 19):
o índice do time do usuário (na tabela de times do save) fica, entre outros lugares, nestes u16 fixos.
Exige que pelo menos 2 dos 3 concordem; senão devolve None (quem chama usa o padrão configurado).
"""
import struct

POSICOES = (0xAFA22C, 0xB628C8, 0xCAC26C)


def _nome_pela_descricao(d):
    """12/12/2026 (GOGOSZ ULTIMATE 2027): nome do time do usuário pelo description.dat que fica ao lado do data.dat
    descriptografado ("NOVA IGUAÇU / Brasileirão Série D"). Acha a reunião pelo tamanho do data.dat."""
    import glob
    import os
    try:
        import caminhos
        pastas = glob.glob(os.path.join(caminhos.SAVE_WORK, '*', 'dec'))
    except Exception:  # noqa: BLE001
        return None
    pastas.sort(key=lambda x: os.path.getmtime(x), reverse=True)
    for dec in pastas[:40]:
        try:
            if os.path.getsize(os.path.join(dec, 'data.dat')) != len(d):
                continue
            desc = open(os.path.join(dec, 'description.dat'), 'rb').read()
        except OSError:
            continue
        for campo in desc.split(b'\x00'):
            txt = campo.decode('utf-8', 'replace')
            if ' / ' in txt:
                return txt.split(' / ')[0].strip()
    return None


_DESC = {}


def indice_do_usuario(d):
    # 12/12/2026: as 3 posições fixas abaixo são do layout do jogo original (730 times). No GOGOSZ ULTIMATE 2027
    # (1680 vagas, tabelas em outros lugares) elas caem em outra coisa (davam 0 = Arsenal): lá vale o description.dat.
    import tatica_save as T
    if T.configurar(d) and T.N != 731:
        # o 1º dos 3 marcadores do jogo original (campo de 29 espaços + 3 zeros, depois o u16 do time e 20 x 0xFF)
        # continua existindo, só que em outra posição (0x25ACF0C no 1º save conferido: 0xC35B -> 859 = Nova Iguaçu)
        import re
        ms = list(re.finditer(rb' {20}\x00\x00\x00([\s\S]{2})[\s\S]{2}\xff{20}', d))
        if len(ms) == 1:
            v = struct.unpack('<H', ms[0].group(1))[0] & 0x3FFF
            if v < T.N - 1:
                return v
        chave = len(d)
        if chave not in _DESC:
            nome = _nome_pela_descricao(d)
            i = None
            if nome:
                from save_ml import SaveML
                s = SaveML.__new__(SaveML)
                s.path, s.d, s.base = None, d, __import__('save_ml').base_times(d)
                i = s.find_team(nome, 2000)
            _DESC[chave] = i
        return _DESC[chave]
    # bits altos são marcadores: depois de trocar de clube (demissão -> Mirassol, 10/10/2026) o valor virou 0x407E
    # (126 | 0x4000). Mesmo esquema do código de time nas súmulas/tabela (índice = valor & 0x3FFF).
    vals = [struct.unpack_from('<H', d, o)[0] & 0x3FFF for o in POSICOES if o + 2 <= len(d)]
    for v in vals:
        if v < 1000 and vals.count(v) >= 2:
            return v
    return None


# Bloco próprio do time do usuário (escalação, cobradores +40..45, capitão +49, nome do técnico +0x40): logo depois
# das 730 listas de escalação, que começam em 0x133C50 (posição igual nas 4 carreiras conferidas em 10/10/2026).
BLOCO_USUARIO = 0x133C50 + 730 * 600   # só no layout do jogo original; use pos_bloco_usuario(d)


def pos_bloco_usuario(d):
    """12/12/2026: o último bloco da tabela (0x133C50 + 730*600 no jogo original; no GOGOSZ ULTIMATE 2027 a tabela tem
    1681 blocos e começa em 0x42A8F0). A posição vem do próprio save (tatica_save.configurar)."""
    import tatica_save as T
    T.configurar(d)
    return T.BASE + (T.N - 1) * T.TAM


def bloco_usuario(d):
    """(posição do bloco, nome do técnico) ou (None, None) se o nome não parecer válido."""
    u = pos_bloco_usuario(d)
    nome = bytes(d[u + 0x40:u + 0x80]).split(b'\x00')[0]
    try:
        txt = nome.decode('utf-8')
    except UnicodeDecodeError:
        return None, None
    if not txt or not txt.isprintable():
        return None, None
    return u, txt


def time_do_usuario(d, padrao=None):
    """(índice, nome) do time do usuário."""
    from save_ml import SaveML
    s = SaveML.__new__(SaveML)
    s.path, s.d, s.base = None, bytearray(d), __import__('save_ml').base_times(d)
    i = indice_do_usuario(d)
    if i is None:
        if not padrao:
            raise RuntimeError('time do usuário não encontrado no save')
        i = s.find_team(padrao, 2000)
    return i, s.name(i).strip()
