# Mercado IA — autor: William (https://github.com/WilliamProgramadorBR)
"""CATÁLOGO DAS COMPETIÇÕES (12/12/2026): fonte única de nome, tipo e calendário de cada competição.

POR QUE: com o GOGOSZ ULTIMATE 2027 o jogo ganhou competições que o PES original não tinha (Carioca, Paulista,
Baianão, Copa do Nordeste, Séries C e D, Liga MX, Mundial de Clubes...). Antes cada módulo tinha a sua lista
(NAO_LIGA, ANUAIS, GRANDES, COPAS...) e o código da competição era lido como 1 byte só.

O CÓDIGO NO SAVE: o cabeçalho da súmula/agenda guarda em +4 um u16 que é o MESMO "tournament id" do Sider:
    bits 0-9   competição base   (Carioca = 223..226, Liga MX = 256.., Copa do Nordeste = 278..)
    bits 10+   fase/rodada do mata-mata (Libertadores 8201 = 9 + 8 << 10)
Conferido em 12/12/2026 no save antigo: 2130 súmulas e 7474 jogos agendados, +5 sempre múltiplo de 4 (= fase << 10).
Ler só o byte +4 funcionava por sorte (nenhuma competição passava de 255); no patch novo várias passam.

NOMES, em ordem de prioridade:
  1. historico/competicoes.json  {"223": "Campeonato Carioca", ...}  correção manual do usuário;
  2. a tabela da casa (BASE), conferida pelos clubes de cada jogo (save antigo, 12/12/2026: 116/117/155/166... novos);
  3. o próprio patch: <jogo>\\modules\\TournamentCornerFlags.lua (cada "if tid == ..." traz o nome da competição),
     só para os ids que a BASE não conhece: o Lua do GOGOSZ troca França e Alemanha (20 é a Bundesliga pelos clubes,
     ele chama de Ligue 1), então não é confiável onde já conferimos; uma competição nova do patch ainda aparece.
python competicoes.py [save descriptografado]  -> lista o catálogo e, com o save, os clubes de cada competição
(para conferir nomes depois de trocar de patch).
"""
import json
import os
import re
import struct

HERE = os.path.dirname(os.path.abspath(__file__))
ARQ_USUARIO = os.path.join(HERE, 'historico', 'competicoes.json')

# tipos
LIGA, ESTADUAL, COPA, SUPERCOPA, CONTINENTAL, MUNDIAL, SELECOES, AMISTOSO = (
    'liga', 'estadual', 'copa', 'supercopa', 'continental', 'mundial', 'selecoes', 'amistoso')

# id -> (nome, tipo, grupo). grupo = o id que representa a competição inteira (fases com ids diferentes).
# Conferidos em carreiras do patch anterior (proximo_jogo.NOMES_COMP, 10..12/10/2026) + GOGOSZ 2027 (12/12/2026).
_G = {}


def _def(ids, nome, tipo):
    ids = list(ids)
    for i in ids:
        _G[i] = (nome, tipo, ids[0])


_def([1], 'Mundial de Clubes', MUNDIAL)
_def([2, 3, 4, 190], 'UEFA Champions League', CONTINENTAL)
_def([5, 6, 184, 188], 'UEFA Europa League', CONTINENTAL)
_def([7], 'Supercopa da UEFA', SUPERCOPA)
_def([8, 9, 10], 'Copa Libertadores', CONTINENTAL)
_def([15, 16], 'AFC Champions League', CONTINENTAL)
_def([17], 'Premier League', LIGA)
_def([18], 'Serie A', LIGA)
_def([19], 'LaLiga', LIGA)
_def([20], 'Bundesliga', LIGA)
_def([21], 'Eredivisie', LIGA)
_def([22], 'Liga Portugal', LIGA)
_def([23], 'FA Cup', COPA)
_def([24], 'Coppa Italia', COPA)
_def([25], 'Copa del Rey', COPA)
_def([26], 'DFB-Pokal', COPA)
_def([27], 'Copa da Holanda', COPA)
_def([28], 'Taça de Portugal', COPA)
_def([29], 'Brasileirão Série A', LIGA)
_def([30, 251, 252, 253, 254, 255], 'Liga Profesional Argentina', LIGA)
_def([31, 243, 244, 245, 246], 'Copa do Brasil', COPA)
_def([34, 35], 'Copa do Mundo', SELECOES)
_def([36], 'Eliminatórias da Eurocopa', SELECOES)
_def([37, 38, 39, 40], 'Eliminatórias', SELECOES)
_def([41, 42], 'Eurocopa', SELECOES)
_def([43, 104], 'Copa América', SELECOES)
_def([44, 45], 'Copa da Ásia', SELECOES)
_def([46], 'Copa Africana de Nações', SELECOES)
_def([47, 48], 'Gogosz Patch Cup', SELECOES)
_def([49, 194, 195, 196], 'Super League suíça', LIGA)
_def([50], 'Ligue 1', LIGA)
_def([52], 'J1 League', LIGA)
_def([53], 'Coupe de France', COPA)
_def([54], 'Copa do Uruguai', COPA)
_def([55], 'Copa do Imperador', COPA)
_def([56], 'Torneio de seleções', SELECOES)
_def([59], 'Copa Argentina', COPA)
_def([62, 206, 207, 241, 242], 'Brasileirão Série C', LIGA)
_def([67], 'Campeonato Chileno', LIGA)
_def([68], 'Copa Chile', COPA)
_def([79], 'EFL Championship', LIGA)
_def([80, 84], 'LaLiga 2', LIGA)
_def([81], '2. Bundesliga', LIGA)
_def([82], 'Serie B italiana', LIGA)
_def([86], 'FA Community Shield', SUPERCOPA)
_def([87], 'Supercopa da Espanha', SUPERCOPA)
_def([88], 'Supercopa nacional', SUPERCOPA)
_def([89], 'Supercoppa Italiana', SUPERCOPA)
_def([90], 'Supercopa da Holanda', SUPERCOPA)
_def([91], 'Supertaça de Portugal', SUPERCOPA)
_def([92], 'Supercopa Argentina', SUPERCOPA)
_def([93], 'Ligue 2', LIGA)   # deduzido: o Lua do patch troca França/Alemanha e chama o 93 de 2Bundesliga
_def([94], 'Supercopa nacional', SUPERCOPA)
_def([95], 'Trophée des Champions', SUPERCOPA)
_def([96], 'Supercopa nacional', SUPERCOPA)
_def([97], 'Supercopa do Japão', SUPERCOPA)
_def([100, 101, 102, 103, 108, 110], 'Amistoso', AMISTOSO)
_def([105, 107], 'Torneio de pré-temporada', AMISTOSO)
_def([106], 'Florida Cup', AMISTOSO)
_def([109, 314, 315, 316, 317, 318], 'Liga 1 (Peru)', LIGA)
_def([113], 'Liga BetPlay', LIGA)
_def([115], 'Jupiler Pro League', LIGA)
_def([116], 'Premier League russa', LIGA)
_def([117], 'Super League suíça', LIGA)
_def([129], 'Supercopa da Rússia', SUPERCOPA)
_def([137], 'Copa da Escócia', COPA)
_def([155], 'Jupiler Pro League', LIGA)
_def([164], 'Copa do Rei Saudita', COPA)
_def([166, 167], 'Campeonato Uruguaio', LIGA)
_def([118], 'Süper Lig', LIGA)
_def([119, 160, 161, 168, 169], 'Liga Colombiana', LIGA)
_def([120], 'Superliga Chinesa', LIGA)
_def([121, 140, 143, 144, 146, 170, 171, 173, 174, 176, 178, 179, 180, 181, 182, 183, 229, 230, 233, 238, 239],
     'Brasileirão Série D', LIGA)
_def([122], 'Copa da Bélgica', COPA)
_def([123], 'Copa da Rússia', COPA)
_def([124], 'Copa da Suíça', COPA)
_def([125], 'Copa da Turquia', COPA)
_def([126], 'Copa Colômbia', COPA)
_def([127], 'Copa da China', COPA)
_def([128], 'Supercopa da Bélgica', SUPERCOPA)
_def([130], 'Supercopa da Turquia', SUPERCOPA)
_def([131], 'Superliga Colombiana', SUPERCOPA)
_def([132], 'Supercopa da China', SUPERCOPA)
_def([133, 134, 135, 136, 396, 397, 398], 'Scottish Premiership', LIGA)
_def([141, 147, 148, 149, 150, 151, 175], 'Superliga Dinamarquesa', LIGA)
_def([142], 'Copa da Dinamarca', COPA)
_def([162], 'Saudi Pro League', LIGA)
_def([163, 209], 'Brasileirão Série B', LIGA)
_def([198], 'Copa da Suíça', COPA)
_def([203, 204, 210, 212], 'Copa Sul-Americana', CONTINENTAL)
_def([205], 'Recopa Sul-Americana', SUPERCOPA)
_def([208], 'Supercopa do Brasil', SUPERCOPA)
_def([213, 214], 'Campeonato Paulista', ESTADUAL)
_def([223, 224, 225, 226], 'Campeonato Carioca', ESTADUAL)
_def([256, 257, 258, 261, 262, 265], 'Liga MX', LIGA)
_def([274, 275], 'Copa do Mundo de Clubes', MUNDIAL)
_def([276, 277], 'Campeonato Baiano', ESTADUAL)
_def([278, 279], 'Copa do Nordeste', COPA)
_def([309, 310], 'Ligue 2', LIGA)
_def([348, 350, 351, 354, 356, 357, 358], 'Playoff da EFL Championship', COPA)
# 12/12/2026: conferidos pelos clubes de cada competição no 1º save do GOGOSZ ULTIMATE 2027 (Nova Iguaçu, jan/2027)
_def([112], 'Primera Nacional (Argentina)', LIGA)
_def([114], 'Primera B (Chile)', LIGA)
_def([145], 'J2 League', LIGA)
_def([231], 'J3 League', LIGA)
_def([165], 'Supercopa Saudita', SUPERCOPA)
_def([287], 'MLS (Conferência Leste)', LIGA)
_def([289], 'MLS (Conferência Oeste)', LIGA)
_def([297], 'Playoffs da MLS', COPA)
_def([305], 'LigaPro (Equador)', LIGA)
_def([312], 'Primera División (Paraguai)', LIGA)
_def([319], 'Primera División (Uruguai)', LIGA)
_def([325], 'Supercopa Uruguaia', SUPERCOPA)
_def([329], 'Liga FUTVE (Venezuela)', LIGA)
_def([247], 'Campeonato Paranaense', ESTADUAL)
_def([267], 'Campeonato Gaúcho', ESTADUAL)
_def([271], 'Campeonato Mineiro', ESTADUAL)
_def([285], 'Campeonato Paraense', ESTADUAL)
_def([336], 'Campeonato Cearense', ESTADUAL)
_def([338], 'Campeonato Paraibano', ESTADUAL)
_def([340], 'Campeonato Catarinense', ESTADUAL)
_def([342], 'Campeonato Goiano', ESTADUAL)
_def([347], 'Campeonato Pernambucano', ESTADUAL)
_def([280], 'Copa regional (Norte)', COPA)              # Amazonas, Paysandu, Porto Velho... (Copa Verde?)
_def([282], 'Copa regional (Centro-Oeste)', COPA)       # Vila Nova, Gama, Cuiabá... (Copa Verde?)
BASE = dict(_G)

# nome do patch (TournamentCornerFlags.lua) -> nome em português e tipo
_TRADUZ = {
    'brasileiro a': ('Brasileirão Série A', LIGA), 'brasileiro b': ('Brasileirão Série B', LIGA),
    'brasileiro c': ('Brasileirão Série C', LIGA), 'brasileiro d': ('Brasileirão Série D', LIGA),
    'carioca': ('Campeonato Carioca', ESTADUAL), 'campeonato paulista': ('Campeonato Paulista', ESTADUAL),
    'baianao': ('Campeonato Baiano', ESTADUAL), 'copa do nordeste': ('Copa do Nordeste', COPA),
    'supercopa rei': ('Supercopa do Brasil', SUPERCOPA), 'sudamericana': ('Copa Sul-Americana', CONTINENTAL),
    'conmebol recopa': ('Recopa Sul-Americana', SUPERCOPA), 'fcwc': ('Copa do Mundo de Clubes', MUNDIAL),
    'intercontinental': ('Mundial de Clubes', MUNDIAL), 'fwc': ('Copa do Mundo', SELECOES),
    'efl championship': ('EFL Championship', LIGA), 'efl play-off': ('Playoff da EFL Championship', COPA),
    'liga nos': ('Liga Portugal', LIGA), 'taca de portugal': ('Taça de Portugal', COPA),
    'supertaca candido de oliveira': ('Supertaça de Portugal', SUPERCOPA), 'dfb pokal': ('DFB-Pokal', COPA),
    '2bundesliga': ('2. Bundesliga', LIGA), 'laliga hypermotion': ('LaLiga 2', LIGA),
    'supercopa de espana': ('Supercopa da Espanha', SUPERCOPA), 'trophee des champions': ('Trophée des Champions', SUPERCOPA),
    'community shield': ('FA Community Shield', SUPERCOPA), 'uefa super cup': ('Supercopa da UEFA', SUPERCOPA),
    'uefa euro': ('Eurocopa', SELECOES), 'copa america': ('Copa América', SELECOES), 'afc asian cup': ('Copa da Ásia', SELECOES),
    'africa cup of nations': ('Copa Africana de Nações', SELECOES), 'super lig': ('Süper Lig', LIGA),
    'superliga argentina': ('Liga Profesional Argentina', LIGA), 'liga aguila': ('Liga Colombiana', LIGA),
    'liga 1_movistar': ('Liga 1 (Peru)', LIGA), 'roshn saudi league': ('Saudi Pro League', LIGA),
    'csl': ('Superliga Chinesa', LIGA), 'spfl': ('Scottish Premiership', LIGA), 'danish superliga': ('Superliga Dinamarquesa', LIGA),
    'raiffeisen super league': ('Super League suíça', LIGA), 'international champions cup': ('Torneio de pré-temporada', AMISTOSO),
    'florida cup': ('Florida Cup', AMISTOSO), 'copa japonesa': ('Copa do Imperador', COPA),
    'supercopa japonesa': ('Supercopa do Japão', SUPERCOPA), 'copa china': ('Copa da China', COPA),
    'supercopa china': ('Supercopa da China', SUPERCOPA), 'turkish cup': ('Copa da Turquia', COPA),
    'turkish super cup': ('Supercopa da Turquia', SUPERCOPA), 'croky cup': ('Copa da Bélgica', COPA),
    'belgian super cup': ('Supercopa da Bélgica', SUPERCOPA), 'swiss cup': ('Copa da Suíça', COPA),
    'knvb beker': ('Copa da Holanda', COPA), 'johan cruyff shield': ('Supercopa da Holanda', SUPERCOPA),
    'dfl supercup': ('Supercopa da Alemanha', SUPERCOPA), 'supercoppa italiana': ('Supercoppa Italiana', SUPERCOPA),
    'gogosz patch cup': ('Gogosz Patch Cup', SELECOES),
}

# calendário de janeiro a dezembro (pelo GRUPO): Brasil, CONMEBOL, Argentina, Chile, Colômbia, Peru, Japão, China
_ANUAIS_GRUPO = {29, 163, 62, 121, 31, 208, 213, 223, 276, 278, 8, 203, 205, 30, 59, 92, 67, 68, 119, 113, 126, 131,
                 109, 52, 55, 97, 120, 127, 132, 54, 166}


def _tipo_por_nome(n):
    s = n.lower()
    if any(k in s for k in ('amistoso', 'friendly', 'pré-temporada', 'champions cup')):
        return AMISTOSO
    if any(k in s for k in ('supercopa', 'super cup', 'supercup', 'shield', 'supertaça', 'trophée', 'recopa')):
        return SUPERCOPA
    if any(k in s for k in ('mundial', 'club world', 'intercontinental')):
        return MUNDIAL
    if any(k in s for k in ('champions league', 'libertadores', 'sudamericana', 'sul-americana', 'europa league', 'conference')):
        return CONTINENTAL
    if any(k in s for k in ('copa', 'cup', 'coupe', 'coppa', 'pokal', 'taça', 'beker', 'play-off', 'playoff')):
        return COPA
    if any(k in s for k in ('carioca', 'paulista', 'mineiro', 'gaúcho', 'gaucho', 'baian', 'pernambucano', 'cearense',
                            'paranaense', 'catarinense', 'goiano', 'estadual')):
        return ESTADUAL
    return LIGA


def _lua_do_patch():
    """{id: (nome, tipo, grupo)} lido do TournamentCornerFlags.lua do patch instalado (vazio se não houver)."""
    try:
        import caminhos
        arq = os.path.join(caminhos.GAME_DIR, 'modules', 'TournamentCornerFlags.lua')
        txt = open(arq, encoding='utf-8', errors='replace').read()
    except (OSError, ImportError):
        return {}
    out = {}
    for m in re.finditer(r'(?:if|elseif)\s+(.*?)\s+then\s*\n\s*(?:--.*\n\s*)*CornerFlag\s*=\s*"([^"]*)"', txt):
        ids = sorted({int(x) & 0x3FF for x in re.findall(r'\btid\s*==\s*(\d+)', m.group(1))})
        if not ids:
            continue   # ramos por clube ("home == ..."), não por competição
        bruto = re.sub(r'\\+', ' ', m.group(2)).strip()
        nome, tipo = _TRADUZ.get(bruto.lower(), (bruto, None))
        for i in ids:
            if i in out:
                continue   # o primeiro ramo que cita o id é o que o Lua usa
            out[i] = (nome, tipo or (BASE[i][1] if i in BASE else _tipo_por_nome(nome)), ids[0])
    return out


def _do_usuario():
    try:
        with open(ARQ_USUARIO, encoding='utf-8') as f:
            return {int(k): v for k, v in (json.load(f) or {}).items()}
    except (OSError, ValueError):
        return {}


def _montar():
    cat = dict(BASE)
    for i, (nome, tipo, grupo) in _lua_do_patch().items():
        if i not in BASE:
            cat[i] = (nome, tipo, grupo)
    for i, v in _do_usuario().items():
        if isinstance(v, str):
            v = {'nome': v}
        b = cat.get(i, (f'Competição {i}', LIGA, i))
        cat[i] = (v.get('nome') or b[0], v.get('tipo') or b[1], int(v.get('grupo', b[2])))
    return cat


CATALOGO = _montar()


# ---------------------------------------------------------------- leitura do registro (súmula / agenda)
def comp_de(d, o):
    """Competição BASE do registro de 596 bytes que começa em `o` (u16 em +4, bits 0-9)."""
    return struct.unpack_from('<H', d, o + 4)[0] & 0x3FF


def fase_de(d, o):
    """Fase do mata-mata / rodada do torneio (bits 10+ do mesmo u16; 0 em liga)."""
    return struct.unpack_from('<H', d, o + 4)[0] >> 10


# ---------------------------------------------------------------- consultas
def nome(c):
    if c is None:
        return ''
    e = CATALOGO.get(c)
    return e[0] if e else f'Competição {c}'


def tipo(c):
    e = CATALOGO.get(c)
    return e[1] if e else None


def grupo(c):
    """Id que representa a competição inteira (Carioca 224 -> 223; Champions 4 -> 2)."""
    e = CATALOGO.get(c)
    return e[2] if e else c


def anual(c):
    return grupo(c) in _ANUAIS_GRUPO


def ids_do_tipo(*tipos):
    return frozenset(i for i, e in CATALOGO.items() if e[1] in tipos)


AMISTOSOS = ids_do_tipo(AMISTOSO)
SELECOES_IDS = ids_do_tipo(SELECOES)
# jogos que não contam como oficiais de clube (antigo "range(100, 111) | {56}"; 109 agora é a liga do Peru)
NAO_OFICIAL = AMISTOSOS | {56, 104}
# o que nunca é liga (amistosos + seleções; antigo temporada.NAO_LIGA)
NAO_LIGA = AMISTOSOS | SELECOES_IDS
ESTADUAIS = ids_do_tipo(ESTADUAL)
CONTINENTAIS = ids_do_tipo(CONTINENTAL)
COPAS = ids_do_tipo(COPA)
# jogo grande: Champions, Libertadores, AFC e Mundial (antigo {3, 4, 8, 9, 10, 1, 15, 16})
GRANDES = frozenset(i for i in CATALOGO if grupo(i) in (2, 8, 15) and i != 2) | ids_do_tipo(MUNDIAL)
GRANDES_NOMES = frozenset(nome(i) for i in GRANDES) | {'Libertadores', 'Mundial de Clubes'}
ANUAIS = frozenset(i for i in CATALOGO if anual(i))


def pode_ser_liga(c):
    """A liga de pontos corridos do clube nunca é estadual, copa, continental ou amistoso (competição desconhecida pode)."""
    t = tipo(c)
    return t in (None, LIGA)


# ---------------------------------------------------------------- conferência
def _relatorio(caminho_save=None):
    por_grupo = {}
    for i, (n, t, g) in sorted(CATALOGO.items()):
        por_grupo.setdefault(g, (n, t, []))[2].append(i)
    vistos = {}
    if caminho_save:
        import collections
        import partidas_save as ps
        from save_ml import SaveML
        d = open(caminho_save, 'rb').read()
        s = SaveML.__new__(SaveML)
        s.path, s.d, s.base = None, bytearray(d), __import__('save_ml').base_times(d)
        jogos = ps.todas(d) + ps.agenda(d)
        times = collections.defaultdict(set)
        n = collections.Counter()
        for p in jogos:
            times[p['comp']].update((p['time1'], p['time2']))
            n[p['comp']] += 1
        for c in sorted(times):
            nomes = sorted(s.name(t).strip() for t in times[c])
            vistos[c] = (n[c], len(nomes), nomes[:8])
    for g, (n, t, ids) in sorted(por_grupo.items()):
        print(f'{g:4} {n:32} {t:12} ids={ids}' + ('  [anual]' if g in _ANUAIS_GRUPO else ''))
        for i in ids:
            if i in vistos:
                j, nt, ex = vistos[i]
                print(f'       {i:4}: {j:4} jogos, {nt:3} clubes: {", ".join(ex)}')
    novos = sorted(set(vistos) - set(CATALOGO))
    if novos:
        print('\nNO SAVE MAS FORA DO CATÁLOGO (dê nome em historico/competicoes.json):')
        for c in novos:
            j, nt, ex = vistos[c]
            print(f'  {c:4}: {j:4} jogos, {nt:3} clubes: {", ".join(ex)}')


if __name__ == '__main__':
    import sys
    sys.stdout.reconfigure(encoding='utf-8')
    _relatorio(sys.argv[1] if len(sys.argv) > 1 else None)
