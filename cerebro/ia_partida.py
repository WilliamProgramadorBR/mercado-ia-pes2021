# Mercado IA — autor: William (https://github.com/WilliamProgramadorBR)
"""IA DENTRO DA PARTIDA (22/10/2026): o técnico do adversário reage ao jogo enquanto ele acontece.

Visão do usuário: "time pequeno contra o Arsenal arma-se para buscar o empate; time mediano aposta no contra-ataque;
rival cansado -> segurar o 2º tempo e acelerar no fim"; "as regras podem ser dinâmicas, de acordo com o comportamento
da partida". Base técnica em partida_ao_vivo.py (ficha da partida e placar/relógio, achados sem varrer a memória toda).

COMO DECIDE (a cada segundo, só lendo 8 bytes):
  situação   minuto e tempo, placar e saldo DO ADVERSÁRIO (a IA), quem marcou por último e há quanto tempo, força
             (faixa da IA adversária: mais_fraco / equilibrado / mais_forte), cansaço dos dois lados (ficha do jogo) e
             os vícios do usuário (desempenho_save: quando ele mais sofre e mais marca).
  regras     tabela de SITUAÇÕES (REGRAS_PADRAO + historico/ia_partida_regras.json do usuário, que substitui pelo id):
             condições -> ajustes no plano (número = soma ao plano da partida; "=v" = valor fixo), com prioridade.
             Vale a de maior prioridade entre as que batem; nenhuma = o plano que a IA adversária montou antes do jogo.
  quando     só muda quando a situação muda, no máximo a cada MIN_ENTRE minutos de jogo (regra urgente fura a fila) e de
             preferência com a BOLA PARADA (espera até 1 minuto de jogo por uma parada) — como um técnico de verdade.
  identidade os ajustes ficam na faixa do clube (linha -3..+2, compactação -1..+3 em torno do plano da partida), exceto
             nas regras de desespero ("faixa": false).
  aprende    cada regra aplicada vira um TRECHO do jogo: nota = saldo da IA no trecho menos o esperado pela prévia no
             mesmo tempo (teto ±2). Média por regra com esquecimento de 3% por trecho; regra com 4+ trechos e média
             <= -0,75 é deixada de lado (VETO) — e volta se a média melhorar.
MODOS (automacao.json, "ia_partida"): "observar" (padrão: decide e registra o que FARIA, sem escrever),
"ativo" (escreve na ficha da partida) ou false (desligado).
Escreve só os campos do plano nos 3 planos do ADVERSÁRIO na ficha da partida (nunca no time do usuário, nunca no save);
as instruções avançadas continuam com o técnico do próprio jogo (ele as liga e desliga ao vivo).
"""
import json
import os
import time

import tatica_save as T

HERE = os.path.dirname(os.path.abspath(__file__))
ARQ_REGRAS = os.path.join(HERE, 'historico', 'ia_partida_regras.json')
ARQ = os.path.join(HERE, 'historico', 'ia_partida.json')
MEXE = ('estilo_ofensivo', 'saida_de_bola', 'estilo_defensivo', 'contencao', 'pressao', 'linha_defensiva', 'compactacao',
        'apoio')
LIMITES = {'linha_defensiva': (1, 10), 'compactacao': (1, 10), 'apoio': (1, 10)}
NIVEL_FIRME = 1.0   # o nível do usuário só vira sinal depois de 1 minuto de jogo parado nele (sem pingue-pongue)
BINARIOS = {'estilo_ofensivo', 'saida_de_bola', 'estilo_defensivo', 'contencao', 'pressao', 'area_ataque', 'posicionamento'}
MIN_ENTRE, ESPERA_PARADA, URGENTE = 4.0, 1.0, 90
ESQUECIMENTO, PRIOR_N, TETO, VETO_N, VETO_MEDIA = 0.97, 3.0, 2.0, 4, -0.75

# Lembrete dos campos: estilo_ofensivo 0 contra-ataque / 1 posse; saida_de_bola 0 longa / 1 curta; estilo_defensivo
# 0 pressão na frente / 1 defesa total; pressao 0 agressiva / 1 tradicional; contencao 0 centro / 1 ampla;
# apoio 1-10 = amplitude de apoio (quanta gente acompanha o ataque) — com linha e pressão, é o que a barra de nível de
# ataque/defesa faz em campo (o nível da IA do jogo não dá para impor: ela o recalcula a cada instante).
# 'nivel_usuario' [min, max]: a barra do usuário (1 muito defensivo .. 5 total ataque), firme há NIVEL_FIRME minuto.
# Saldo e gols são sempre DO ADVERSÁRIO (a IA): saldo 1 = a IA vence por 1.
REGRAS_PADRAO = [
    {'id': 'tudo_ou_nada', 'nome': 'Tudo ou nada', 'prioridade': 95, 'faixa': False,
     'quando': {'minuto': [83, 200], 'saldo': [-1, -1]},
     'acao': {'linha_defensiva': 3, 'compactacao': -2, 'pressao': '=0', 'estilo_defensivo': '=0', 'estilo_ofensivo': '=1'},
     'texto': 'perdendo por um no fim: tudo para frente'},
    {'id': 'castigar_exposicao', 'nome': 'Castigar a exposição', 'prioridade': 88,
     'quando': {'nivel_usuario': [4, 5], 'saldo': [-9, 9]},
     'acao': {'estilo_ofensivo': '=0', 'saida_de_bola': '=0', 'linha_defensiva': -1, 'compactacao': 1, 'apoio': -1},
     'texto': 'o usuário foi para o ataque: bloco compacto e bola longa nas costas dele'},
    {'id': 'quebrar_retranca', 'nome': 'Quebrar a retranca', 'prioridade': 78,
     'quando': {'nivel_usuario': [1, 2], 'saldo': [-9, 0], 'minuto': [30, 200]},
     'acao': {'linha_defensiva': 2, 'pressao': '=0', 'estilo_defensivo': '=0', 'apoio': 2, 'estilo_ofensivo': '=1'},
     'texto': 'o usuário se fechou: linhas altas, pressão e mais gente no ataque'},
    {'id': 'segurar_vitoria', 'nome': 'Segurar a vitória', 'prioridade': 85,
     'quando': {'minuto': [75, 200], 'saldo': [1, 1]},
     'acao': {'linha_defensiva': -2, 'compactacao': 2, 'pressao': '=1', 'estilo_ofensivo': '=0'},
     'texto': 'vencendo por um na reta final: linhas baixas, compacto, sai no contra-ataque'},
    {'id': 'segurar_empate_pequeno', 'nome': 'Segurar o empate (time menor)', 'prioridade': 80,
     'quando': {'minuto': [60, 200], 'saldo': [0, 0], 'forca': ['mais_fraco']},
     'acao': {'linha_defensiva': -2, 'compactacao': 2, 'estilo_ofensivo': '=0', 'saida_de_bola': '=0'},
     'texto': 'time menor empatando no 2º tempo: o ponto é ouro, bloco baixo e bola longa'},
    {'id': 'buscar_resultado', 'nome': 'Buscar o resultado', 'prioridade': 75,
     'quando': {'minuto': [65, 83], 'saldo': [-2, -1]},
     'acao': {'linha_defensiva': 2, 'compactacao': -1, 'pressao': '=0', 'estilo_defensivo': '=0'},
     'texto': 'perdendo no 2º tempo: sobe as linhas e pressiona'},
    {'id': 'acelerar_rival_cansado', 'nome': 'Acelerar contra o rival cansado', 'prioridade': 72,
     'quando': {'minuto': [72, 200], 'saldo': [-1, 0], 'cansaco': 'usuario'},
     'acao': {'linha_defensiva': 1, 'pressao': '=0', 'estilo_defensivo': '=0'},
     'texto': 'o rival chegou no limite: acelera e pressiona nos últimos minutos'},
    {'id': 'segurar_ritmo_rival_cansado', 'nome': 'Segurar o ritmo (rival cansado)', 'prioridade': 60,
     'quando': {'minuto': [46, 72], 'saldo': [-1, 1], 'cansaco': 'usuario'},
     'acao': {'compactacao': 1, 'pressao': '=1'},
     'texto': 'rival cansado: arrasta o 2º tempo, guarda energia para o fim'},
    {'id': 'administrar_folga', 'nome': 'Administrar a vantagem', 'prioridade': 70,
     'quando': {'minuto': [0, 200], 'saldo': [2, 9]},
     'acao': {'linha_defensiva': -1, 'compactacao': 1, 'estilo_ofensivo': '=0'},
     'texto': 'vencendo por dois ou mais: controla o jogo no contra-ataque'},
    {'id': 'reorganizar_apos_gol', 'nome': 'Reorganizar depois do gol sofrido', 'prioridade': 65,
     'quando': {'gol_recente': {'de': 'usuario', 'ate_min': 6}, 'saldo': [-9, 0]},
     'acao': {'compactacao': 1, 'linha_defensiva': -1},
     'texto': 'acabou de sofrer: fecha os espaços por alguns minutos'},
    {'id': 'apertar_antes_do_intervalo', 'nome': 'Apertar antes do intervalo', 'prioridade': 50,
     'quando': {'minuto': [36, 46], 'tempo': 1, 'saldo': [-1, 1], 'vicio': ['fim_1t_sofridos', 0.22]},
     'acao': {'pressao': '=0', 'linha_defensiva': 1},
     'texto': 'o usuário costuma sofrer no fim do 1º tempo: pressão alta antes do intervalo'},
]


# ---------------------------------------------------------------- regras e decisão (sem memória: testável)
def regras():
    """Padrão + as do usuário (historico/ia_partida_regras.json: lista no mesmo formato; mesmo id substitui;
    "ativa": false desliga)."""
    rs = {r['id']: dict(r) for r in REGRAS_PADRAO}
    try:
        with open(ARQ_REGRAS, encoding='utf-8') as f:
            for r in json.load(f):
                rs[r['id']] = dict(rs.get(r['id'], {}), **r)
    except (OSError, ValueError):
        pass
    return [r for r in rs.values() if r.get('ativa', True)]


def bate(r, s):
    q = r.get('quando') or {}
    if 'minuto' in q and not q['minuto'][0] <= s['minuto'] < q['minuto'][1]:
        return False
    if 'saldo' in q and not q['saldo'][0] <= s['saldo'] <= q['saldo'][1]:
        return False
    if 'tempo' in q and s['tempo'] != q['tempo']:
        return False
    if 'forca' in q and s.get('forca') not in q['forca']:
        return False
    if 'cansaco' in q and not s.get('cansaco_' + q['cansaco']):
        return False
    if 'vicio' in q and (s.get('vicios') or {}).get(q['vicio'][0], 0) < q['vicio'][1]:
        return False
    if 'nivel_usuario' in q:
        nv = s.get('nivel_usuario')
        if nv is None or not q['nivel_usuario'][0] <= nv <= q['nivel_usuario'][1]:
            return False
    if 'gol_recente' in q:
        g = s.get('ultimo_gol')
        gr = q['gol_recente']
        if not g or g[0] != gr['de'] or s['minuto'] - g[1] > gr['ate_min']:
            return False
    return True


def media(apr, rid):
    a = apr.get(rid) or {'n': 0, 's': 0.0}
    return a['s'] / (a['n'] + PRIOR_N), a['n']


def escolher(rs, s, apr):
    """A regra que vale agora (ou None = plano da partida). Prioridade + o que a regra já mostrou (aprendizado)."""
    melhor, nota_m = None, None
    for r in rs:
        if not bate(r, s):
            continue
        m, n = media(apr, r['id'])
        if n >= VETO_N and m <= VETO_MEDIA:
            continue
        nota = r.get('prioridade', 50) + 10 * m
        if melhor is None or nota > nota_m:
            melhor, nota_m = r, nota
    return melhor


def alvo(base, r):
    """Plano a escrever: o plano da partida (base) com os ajustes da regra, dentro da faixa do clube."""
    p = dict(base)
    if not r:
        return p
    lin0, cmp0 = base['linha_defensiva'], base['compactacao']
    faixa = {'linha_defensiva': (max(1, lin0 - 3), min(10, lin0 + 2)), 'compactacao': (max(1, cmp0 - 1), min(10, cmp0 + 3))}
    for k, v in (r.get('acao') or {}).items():
        if k not in base:
            continue
        if isinstance(v, str) and v.startswith('='):
            p[k] = int(v[1:])
        else:
            p[k] = base[k] + int(v)
        lo, hi = LIMITES.get(k, (0, 1))
        if r.get('faixa', True) and k in faixa:
            lo, hi = max(lo, faixa[k][0]), min(hi, faixa[k][1])
        p[k] = max(lo, min(hi, p[k]))
    return p


def nota_trecho(saldo_ini, saldo_fim, min_ini, min_fim, esperado):
    """Mérito de um trecho com a regra aplicada: saldo da IA no trecho menos o esperado no mesmo tempo, com teto."""
    dur = max(0.0, min_fim - min_ini)
    return round(max(-TETO, min(TETO, (saldo_fim - saldo_ini) - (esperado or 0.0) * dur / 90)), 2)


def aprender(apr, rid, nota):
    for a in apr.values():
        a['n'] = round(a['n'] * ESQUECIMENTO, 3)
        a['s'] = round(a['s'] * ESQUECIMENTO, 3)
    a = apr.setdefault(rid, {'n': 0, 's': 0.0})
    a['n'] += 1
    a['s'] = round(a['s'] + nota, 3)


# ---------------------------------------------------------------- estado em disco
def ler_estado():
    try:
        with open(ARQ, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return {'aprendizado': {}, 'partidas': [], 'ao_vivo': None}


def gravar_estado(e):
    os.makedirs(os.path.dirname(ARQ), exist_ok=True)
    e['partidas'] = (e.get('partidas') or [])[-60:]
    tmp = ARQ + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(e, f, ensure_ascii=False)
    for _ in range(40):
        try:
            os.replace(tmp, ARQ)
            return
        except PermissionError:
            time.sleep(0.05)


# ---------------------------------------------------------------- uma partida
class Partida:
    """Acompanha UMA partida: recebe leituras (placar/relógio) e devolve decisões. `escrever(plano)` aplica no jogo
    (None no modo observar)."""

    def __init__(self, ctx, base, escrever=None, apr=None, rs=None, log=print):
        self.ctx, self.base, self.escrever, self.log = ctx, dict(base), escrever, log
        self.apr = apr if apr is not None else {}
        self.rs = rs if rs is not None else regras()
        self.tempo, self.ult_seg, self.minuto = 1, 0.0, 0.0
        self.gols = None
        self.ultimo_gol = None
        self.regra, self.desde, self.saldo_desde = None, 0.0, 0
        self.ult_mudanca = -99.0
        self.quer, self.quer_desde = None, None
        self.eventos = []
        self.nivel_usr, self.nivel_usr_desde, self.nivel_ia = None, 0.0, None

    def situacao(self, leitura):
        seg = leitura['segundos']
        if self.tempo == 1 and self.ult_seg > 40 * 60 and seg < 10 * 60:
            self.tempo = 2   # o relógio zera no 2º tempo
        self.ult_seg = seg
        self.minuto = round((45 if self.tempo == 2 else 0) + seg / 60, 2)
        ia = 1 if self.ctx.get('usuario_em_casa') else 0
        g_ia, g_us = leitura['gols'][ia], leitura['gols'][1 - ia]
        if self.gols is not None and (g_ia, g_us) != self.gols:
            quem = 'ia' if g_ia > self.gols[0] else 'usuario'
            self.ultimo_gol = (quem, self.minuto)
            self.eventos.append({'minuto': self.minuto, 'tipo': 'gol', 'de': quem, 'placar': [g_ia, g_us]})
        self.gols = (g_ia, g_us)
        niv = leitura.get('niveis') or [None, None]
        nu, na = niv[1 - ia], niv[ia]
        if nu != self.nivel_usr:
            self.nivel_usr, self.nivel_usr_desde = nu, self.minuto
            if nu is not None:
                self.eventos.append({'minuto': self.minuto, 'tipo': 'nivel', 'de': 'usuario', 'nivel': nu})
        if na != self.nivel_ia:   # o que a IA do próprio jogo faz com o nível dela (para a nossa IA entender)
            self.nivel_ia = na
            if na is not None:
                self.eventos.append({'minuto': self.minuto, 'tipo': 'nivel', 'de': 'ia', 'nivel': na})
        firme = self.nivel_usr if self.nivel_usr is not None and self.minuto - self.nivel_usr_desde >= NIVEL_FIRME else None
        return {'nivel_usuario': firme, 'nivel_ia': self.nivel_ia, 'minuto': self.minuto, 'tempo': self.tempo, 'saldo': g_ia - g_us, 'gols_ia': g_ia, 'gols_usuario': g_us,
                'ultimo_gol': self.ultimo_gol, 'forca': self.ctx.get('forca'), 'cansaco_usuario': self.ctx.get('cansaco_usuario'),
                'cansaco_ia': self.ctx.get('cansaco_ia'), 'vicios': self.ctx.get('vicios') or {}, 'rolando': leitura['rolando']}

    def passo(self, leitura):
        """Uma leitura -> talvez uma mudança. Devolve o evento de mudança (ou None)."""
        if leitura['pausado']:
            return None
        s = self.situacao(leitura)
        r = escolher(self.rs, s, self.apr)
        rid = r['id'] if r else None
        if rid == (self.regra['id'] if self.regra else None):
            self.quer = None
            return None
        if self.quer != rid:
            self.quer, self.quer_desde = rid, self.minuto
        urgente = r is not None and r.get('prioridade', 0) >= URGENTE
        if not urgente and self.minuto - self.ult_mudanca < MIN_ENTRE:
            return None
        if not urgente and s['rolando'] and self.minuto - self.quer_desde < ESPERA_PARADA:
            return None   # espera uma bola parada (até 1 minuto de jogo)
        return self._mudar(r, s)

    def _mudar(self, r, s):
        if self.regra is not None:
            self._fechar_trecho(s['saldo'])
        plano = alvo(self.base, r)
        ok = True
        if self.escrever is not None:
            try:
                self.escrever(plano)
            except Exception as e:  # noqa: BLE001
                ok = False
                self.log(f'IA na partida: não escrevi ({e})')
        mud = {k: [self.base[k], plano[k]] for k in MEXE if plano[k] != self.base[k]}
        ev = {'minuto': s['minuto'], 'tipo': 'mudanca', 'regra': r['id'] if r else None, 'nome': r['nome'] if r else 'plano da partida',
              'texto': r.get('texto') if r else 'volta ao plano montado antes do jogo', 'placar': [s['gols_ia'], s['gols_usuario']],
              'mudancas': mud, 'escrito': self.escrever is not None and ok}
        self.eventos.append(ev)
        self.regra, self.desde, self.saldo_desde = r, s['minuto'], s['saldo']
        self.ult_mudanca, self.quer = s['minuto'], None
        self.log(f"IA na partida ({s['minuto']:.0f}', {s['gols_ia']}x{s['gols_usuario']} p/ a IA): {ev['nome']}"
                 + ('' if ev['escrito'] else ' [observando]'))
        return ev

    def _fechar_trecho(self, saldo):
        if self.regra is None:
            return
        n = nota_trecho(self.saldo_desde, saldo, self.desde, self.minuto, self.ctx.get('esperado'))
        self.eventos.append({'minuto': self.minuto, 'tipo': 'trecho', 'regra': self.regra['id'], 'de': self.desde, 'nota': n})
        if self.escrever is not None:   # só aprende com o que foi APLICADO de verdade
            aprender(self.apr, self.regra['id'], n)

    def fim(self):
        if self.gols is not None:
            self._fechar_trecho(self.gols[0] - self.gols[1])
        return {'adv': self.ctx.get('adv'), 'data': self.ctx.get('data'), 'placar_ia': list(self.gols or []),
                'minutos': self.minuto, 'eventos': self.eventos, 'quando': time.strftime('%Y-%m-%d %H:%M')}


# ---------------------------------------------------------------- contexto e laço da Central
def contexto(tecnico_adv, d=None):
    """Força, esperado e cansaço do registro da IA adversária (o jogo preparado com esse técnico) + vícios do usuário."""
    import ia_adversaria
    e = ia_adversaria._ler_estado()
    reg = [x for x in e.get('registro') or [] if x.get('tecnico') == tecnico_adv]
    x = next((r for r in reversed(reg) if 'recompensa' not in r), reg[-1] if reg else None)
    ctx = {'adv': (x or {}).get('adversario'), 'data': (x or {}).get('data'), 'forca': (x or {}).get('faixa', 'equilibrado'),
           'esperado': (x or {}).get('esperado') or 0.0}
    try:
        import ficha_jogo
        fis = ficha_jogo.fisico((x or {}).get('ficha')) if x and x.get('ficha') else {}
        ctx['cansaco_usuario'], ctx['cansaco_ia'] = bool(fis.get('nos')), bool(fis.get('adv'))
    except Exception:  # noqa: BLE001
        pass
    if d is not None:
        try:
            import desempenho_save as DS
            t = DS.temporada(d)
            if t and t['jogos'] >= DS.MIN_JOGOS:
                ctx['vicios'] = {k: t[k] for k in ('fim_1t_sofridos', 'reta_final_feitos', 'reta_final_sofridos') if t.get(k) is not None}
        except Exception:  # noqa: BLE001
            pass
    return ctx


def acompanhar(modo, tecnico_usuario, d=None, log=print, parar=lambda: False, ja_vistas=None):
    """Laço de uma partida (a Central chama numa thread): acha a ficha (barato), espera o relógio aparecer, lê 1x por
    segundo e decide; termina quando o relógio some. Devolve o resumo da partida ou None.
    ja_vistas: conjunto de (técnico da casa, técnico de fora) já acompanhados nesta sessão — a ficha continua na memória
    nos menus depois do jogo; só uma ficha NOVA (outro confronto) faz procurar o relógio."""
    import ao_vivo as A
    import partida_ao_vivo as PV
    h = PV.abrir()
    if not h:
        return None
    f = PV.achar_ficha(h, tecnico_usuario)
    if not f or (ja_vistas is not None and f['tecnicos'] in ja_vistas):
        return None
    if ja_vistas is not None:
        ja_vistas.add(f['tecnicos'])
    adv_slot = f['visitante'] if f['usuario_em_casa'] else f['mandante']
    tec_adv = f['tecnicos'][1] if f['usuario_em_casa'] else f['tecnicos'][0]
    import memoria as M
    blk = M.ler(h, adv_slot, T.TAM)
    base = {k: blk[T.PLANOS[0] + off] for k, off in T.CAMPOS.items()}
    ctx = contexto(tec_adv, d)
    ctx['usuario_em_casa'] = f['usuario_em_casa']
    relogio = None
    for _ in range(24):   # o relógio aparece com a bola rolando; procura por até ~2 min (1 s por busca, a cada 5 s)
        if parar():
            return None
        relogio = PV.achar_relogio(h)
        if relogio and PV.ler(h, relogio):
            break
        relogio = None
        time.sleep(5)
    if not relogio:
        return None
    escrever = None
    if modo == 'ativo':
        import ia_adversaria
        hw = A.abrir(escrita=True)
        escrever = lambda plano: ia_adversaria._escrever_plano(hw, adv_slot, plano, True)
    e = ler_estado()
    p = Partida(ctx, base, escrever, e.setdefault('aprendizado', {}), log=log)
    log(f'IA na partida: {ctx.get("adv") or tec_adv} ({ctx.get("forca")}), modo {modo}; plano da partida: linha '
        f'{base["linha_defensiva"]}, compactação {base["compactacao"]}')
    falhas, ult_gravacao = 0, 0.0
    while not parar():
        leitura = PV.ler(h, relogio)
        if leitura is None:
            falhas += 1
            if falhas >= 5:
                break
        else:
            falhas = 0
            ev = p.passo(leitura)
            if ev or time.time() - ult_gravacao > 10:
                e['ao_vivo'] = {'modo': modo, 'adv': ctx.get('adv') or tec_adv, 'minuto': p.minuto, 'placar_ia': list(p.gols or []),
                                'nivel_usuario': p.nivel_usr, 'nivel_ia': p.nivel_ia,
                                'regra': p.regra['nome'] if p.regra else 'plano da partida',
                                'eventos': [x for x in p.eventos if x['tipo'] != 'trecho'][-8:], 'atualizado': time.strftime('%H:%M:%S')}
                gravar_estado(e)
                ult_gravacao = time.time()
        time.sleep(1)
    res = p.fim()
    e['partidas'] = (e.get('partidas') or []) + [res]
    e['ao_vivo'] = None
    gravar_estado(e)
    log(f'IA na partida: fim ({len([x for x in res["eventos"] if x["tipo"] == "mudanca"])} mudança(s))')
    return res
