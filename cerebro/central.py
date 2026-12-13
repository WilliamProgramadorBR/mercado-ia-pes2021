# Mercado IA — autor: William (https://github.com/WilliamProgramadorBR)
"""Central do Técnico — servidor local (só no seu PC) para abrir no segundo monitor.

Uso:  python central.py            -> http://127.0.0.1:8765
Etapa 1 (09/10/2026): mostra o retrato do vestiário (historico/central.json, gerado a cada reunião do vestiário),
notícias, pedido pendente e promessas. Não grava nada no jogo nem no save.
Etapa 2: POST /api/responder grava a resposta ao pedido de conversa em vestiario_resposta.txt (o mesmo arquivo
das teclas 1/2/3 do overlay); vale na próxima reunião. Continua sem tocar no save.

Etapa "vida futebolística" 1 (09/10/2026): TEMPO REAL.
  - GET /api/eventos (Server-Sent Events): a página recebe o estado sempre que algo muda (reunião do vestiário,
    ação na Central, efeito escrito no jogo, status do vigia). Sem polling.
  - POST /api/acao {tipo, ...}: ação da Central -> diário (acoes.py). Se mexe numa alavanca do jogo, o efeito é
    escrito na memória do jogo NA HORA (thread de fundo; o resultado chega pela mesma via de eventos).
  - O estado mostrado é a PROJEÇÃO: central.json + eventos que a reunião ainda não consumiu.

Rotas:
  /              página (central/index.html)
  /api/estado    estado projetado (uma vez)
  /api/eventos   o mesmo estado, empurrado a cada mudança (text/event-stream)
  /foto/<id>     foto do jogador (DDS do patch convertido para PNG e guardado em historico/fotos)
"""
import hashlib
import http.server
import json
import os
import socketserver
import sys
import threading
import time
import urllib.parse

import acoes
import caminhos

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(HERE, 'central')
HIST = os.path.join(HERE, 'historico')
DADOS_FIXO = os.environ.get('CENTRAL_DADOS')   # sandbox de testes: um arquivo só
SAVES = caminhos.raiz_saves()               # 12/10/2026: caminhos.py (config.json do Painel)
ESTADO = os.environ.get('VESTIARIO_ESTADO') or os.path.join(HERE, 'historico', 'vestiario_estado.json')
STATUS_VIGIA = caminhos.STATUS_VIGIA
_trabalhos = {}   # n do evento -> 'escrevendo no jogo' (mostrado na página enquanto a thread trabalha)
CACHE_FOTOS = os.path.join(HERE, 'historico', 'fotos')
GAME_DIR = caminhos.GAME_DIR
FACES = os.path.join(GAME_DIR, 'GOGOSZ', 'Minifaces', 'common', 'render', 'symbol', 'player')
RESPOSTA = os.path.join(GAME_DIR, 'vestiario_resposta.txt')   # mesmo arquivo das teclas 1/2/3 do overlay
DECISAO = os.path.join(GAME_DIR, 'vestiario_decisao.txt')     # existe enquanto há pedido pendente
RESPOSTA_DIR = os.path.join(GAME_DIR, 'diretoria_resposta.txt')  # resposta à reunião com o presidente (etapa 3a)
PORTA = 8765


def foto_png(pid):
    """Caminho do PNG da foto (converte o DDS do patch na primeira vez). None se não houver foto."""
    if not pid.isdigit():
        return None
    png = os.path.join(CACHE_FOTOS, pid + '.png')
    if os.path.exists(png):
        return png
    for ext in ('.png', '.dds'):
        src = os.path.join(FACES, pid + ext)
        if os.path.exists(src):
            from PIL import Image
            os.makedirs(CACHE_FOTOS, exist_ok=True)
            Image.open(src).convert('RGBA').save(png)
            return png
    return None


_escudos = {'quando': None, 'mapa': {}}


def escudo_png(nome):
    """Escudo oficial do time (arquivo do patch) pelo nome do save. Só serve arquivos do mapa (historico/escudos.json)."""
    import escudos
    try:
        t = os.path.getmtime(escudos.ARQ)
    except OSError:
        return None
    if _escudos['quando'] != t:
        _escudos['mapa'], _escudos['quando'] = escudos.por_nome(_ler_json(escudos.ARQ, {})), t
    arq = _escudos['mapa'].get(nome.strip())
    return os.path.join(escudos.FLAG, arq) if arq else None


def _ler_json(path, padrao):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return padrao


# ------------------------------------------------------------------ várias carreiras (10/10/2026)
# Cada carreira tem o seu historico/central_<arquivo>.json (ex.: central_ML00000003.json). A Central mostra a carreira
# ATIVA = a do save gravado por último (a que está sendo jogada), ou a escolhida no seletor da página (?carreira=).
def _migrar():
    velho, novo = os.path.join(HIST, 'central.json'), os.path.join(HIST, 'central_ML00000000.json')
    if os.path.exists(velho) and not os.path.exists(novo):
        import shutil
        shutil.copy2(velho, novo)


# 19/10/2026 (desempenho): cada tela aberta pergunta "mudou algo?" a cada 0,7 s, e a pergunta passava por aqui —
# relendo o JSON inteiro (~500 KB) de cada carreira e varrendo a pasta de saves (OneDrive). Agora o JSON só é relido
# quando a data do arquivo muda, e as listagens de pasta valem por 3 s.
_CARR = {'arq': {}, 'lista': None, 'quando': 0.0}
_CARR_TRAVA = threading.Lock()
VALIDADE_LISTAGEM = 3.0


def _glob_cache(padrao, validade=VALIDADE_LISTAGEM):
    import glob
    c = _CARR.setdefault('glob', {}).get(padrao)
    if c and time.time() - c[0] < validade:
        return c[1]
    r = glob.glob(padrao)
    _CARR['glob'][padrao] = (time.time(), r)
    return r


def carreiras():
    """[{slot, arquivo, time, laboratorio, save_mtime}] das carreiras que já têm dados para a Central."""
    if DADOS_FIXO:
        d = _ler_json(DADOS_FIXO, {})
        return [{'slot': d.get('slot', 'ML00000000'), 'arquivo': DADOS_FIXO, 'time': d.get('time'),
                 'laboratorio': d.get('laboratorio', False), 'save_mtime': 0}]
    with _CARR_TRAVA:
        if _CARR['lista'] is not None and time.time() - _CARR['quando'] < 1.0:
            return [dict(c) for c in _CARR['lista']]
        saves = {}
        for f in _glob_cache(os.path.join(SAVES, '*', 'save', 'ML0000000?')):
            try:
                saves[os.path.basename(f)] = os.path.getmtime(f)
            except OSError:
                pass
        out = []
        for f in _glob_cache(os.path.join(HIST, 'central_ML*.json')):
            slot = os.path.basename(f)[len('central_'):-len('.json')]
            try:
                mt = os.path.getmtime(f)
            except OSError:
                continue
            info = _CARR['arq'].get(f)
            if not info or info[0] != mt:
                d = _ler_json(f, {})
                info = (mt, {'time': d.get('time'), 'laboratorio': d.get('laboratorio', False), 'tecnico': d.get('tecnico')})
                _CARR['arq'][f] = info
            out.append({'slot': slot, 'arquivo': f, **info[1], 'save_mtime': saves.get(slot, 0)})
        out.sort(key=lambda c: -c['save_mtime'])
        _CARR.update(lista=out, quando=time.time())
        return [dict(c) for c in out]


def escolher(slot=None):
    cs = carreiras()
    if not cs:
        return None
    return next((c for c in cs if c['slot'] == slot), cs[0])


def estado_projetado(slot=None):
    c = escolher(slot)
    d = (_ler_json(c['arquivo'], None) if c else None) or {'vazio': True}
    d['carreiras'] = [{k: x[k] for k in ('slot', 'time', 'laboratorio')} for x in carreiras()]
    d['carreira_ativa'] = c['slot'] if c else None
    if not d.get('vazio'):
        d['ultimos_jogos_reuniao'] = d.get('ultimos_jogos') or []
        misturar_pulso(d)
        try:   # coletiva pós-jogo no dia do jogo: nasce do pulso (memória), não espera a reunião (coletiva_viva.py)
            import coletiva_viva
            pulso_d = _ler_json(_pulso_arq(d.get('carreira_ativa') or ''), None)
            viva = coletiva_viva.atual(d, pulso_d, d.get('carreira_ativa'))
            d['coletiva'] = coletiva_viva.escolher(d, viva)
        except Exception as e:  # noqa: BLE001
            print('aviso: coletiva ao vivo:', e, flush=True)
        acoes.projetar(d, _ler_json(ESTADO, {}))
        try:   # imprensa: matérias do banco (pré-jogo, 4 x 4, pós-jogo, temporada, mercado)
            import imprensa_db
            d['imprensa'] = imprensa_db.ultimas(d.get('carreira'), desde=(d.get('temporada') or {}).get('ini')) if d.get('carreira') else {}
            import legado
            d['hall'] = legado.hall(d.get('carreira')) if d.get('carreira') else None
        except Exception as e:  # noqa: BLE001
            d['imprensa'] = {}
            print('aviso: imprensa não lida:', e, flush=True)
    for chave, arq in (('resposta_overlay', RESPOSTA), ('resposta_diretoria', RESPOSTA_DIR)):
        try:
            d[chave] = open(arq, encoding='utf-8').read().strip()[:1]
        except OSError:
            d[chave] = ''
    try:
        d['vigia'] = {'texto': open(STATUS_VIGIA, encoding='utf-8').read().strip(),
                      'quando': os.path.getmtime(STATUS_VIGIA)}
    except OSError:
        d['vigia'] = None
    try:   # 11/10/2026: save mais novo que a última reunião = imprensa atrasada; diz se o vigia está vivo
        atraso = c['save_mtime'] - os.path.getmtime(c['arquivo']) if c and c['save_mtime'] else 0
        vivo = time.time() - os.path.getmtime(os.path.join(HIST, 'vigia_vivo.txt')) < 30
        d['atraso'] = {'minutos': round(atraso / 60), 'vigia_vivo': vivo} if atraso > 180 else None
    except OSError:
        d['atraso'] = {'minutos': round(atraso / 60), 'vigia_vivo': False} if atraso > 180 else None
    d['vigia_reinicio'] = dict(_VIGIA_REINICIO) if _VIGIA_REINICIO['n'] else None
    ia = _ler_json(os.path.join(HIST, 'ia_adversaria.json'), {}) or {}
    reg = ia.get('registro') or []
    d['ia_adversaria'] = reg[-1] if reg else None   # como o adversário do próximo jogo foi preparado
    d['ia_adversaria_resumo'] = ia.get('resumo')    # o que a IA já aprendeu sobre o usuário
    d['familiaridade'] = _familiaridade(d)          # entrosamento do elenco com o plano (números do jogo)
    d['desempenho'] = _desempenho(d)                # 20/10/2026: raio-x do time (tela Desempenho do clube)
    try:   # 22/10/2026: IA dentro da partida (ia_partida.py): ao vivo e a última partida acompanhada
        ip = _ler_json(os.path.join(HIST, 'ia_partida.json'), {}) or {}
        d['ia_partida'] = {'ao_vivo': ip.get('ao_vivo'), 'ultima': (ip.get('partidas') or [None])[-1],
                           'modo': _ler_json(os.path.join(HERE, 'automacao.json'), {}).get('ia_partida', 'observar')}
    except Exception:  # noqa: BLE001
        d['ia_partida'] = None
    try:   # 22/10/2026: autópsia dos últimos jogos (autopsia.py): por que deu diferente do previsto
        import autopsia
        d['autopsias'] = autopsia.recentes(5)
    except Exception as e:  # noqa: BLE001
        d['autopsias'] = []
        print('aviso: autópsia:', e, flush=True)
    try:   # 12/10/2026: duelo estatística x rede neural (duelo.py)
        import duelo
        d['duelo'] = duelo.resumo()
    except Exception as e:  # noqa: BLE001
        d['duelo'] = None
        print('aviso: duelo:', e, flush=True)
    d['trabalhando'] = list(_trabalhos.values())
    d['trabalhando_n'] = list(_trabalhos.keys())   # qual resposta está sendo escrita no jogo agora
    return d


_FAMIL = {}
_DESEMP = {}


def _desempenho(d):
    """20/10/2026: números da tela "Desempenho do clube" (desempenho_save.py): temporada e últimos 8 jogos."""
    try:
        decs = _glob_cache(os.path.join(HERE, '..', 'save_work', 'vestiario_*', 'dec', 'data.dat'), 10.0)
        if not decs:
            return None
        f = max(decs, key=os.path.getmtime)
        chave = (f, os.path.getmtime(f), d.get('carreira'))
        if _DESEMP.get('chave') != chave:
            import carreira
            import desempenho_save as DS
            with open(f, 'rb') as fh:
                dd = fh.read()
            nomes = {(j['reg'], j['pid']): j['nome'] for j in d.get('jogadores') or []}
            t = DS.temporada(dd, nomes)
            rec = DS.janela(carreira.time_do_usuario(dd)[1], 8) if t else None
            _DESEMP.update(chave=chave, valor={'temporada': t, 'recente': rec} if t else None)
        return _DESEMP['valor']
    except Exception as e:  # noqa: BLE001
        print('aviso: desempenho:', e, flush=True)
        return None


def _familiaridade(d):
    """12/10/2026: familiaridade tática do elenco (familiaridade.py), do save da última reunião; refeita só quando
    sai um save novo."""
    try:
        decs = _glob_cache(os.path.join(HERE, '..', 'save_work', 'vestiario_*', 'dec', 'data.dat'), 10.0)
        if not decs or not d.get('jogadores'):
            return None
        f = max(decs, key=os.path.getmtime)
        chave = (f, os.path.getmtime(f), d.get('carreira'))
        if _FAMIL.get('chave') != chave:
            import familiaridade
            with open(f, 'rb') as fh:
                _FAMIL.update(chave=chave, valor=familiaridade.analisar(fh.read(), d['jogadores']))
        return _FAMIL['valor']
    except Exception as e:  # noqa: BLE001
        print('aviso: familiaridade:', e, flush=True)
        return None


_EST = {}
_EST_TRAVA = threading.Lock()
VALIDADE_ESTADO = 20.0


def estado_json(slot=None):
    """19/10/2026 (desempenho): o estado projetado em JSON, reaproveitado enquanto a versão (datas/tamanhos das
    fontes) não muda. Antes, cada tela aberta e cada clique (/api/acao) refaziam a projeção inteira (~0,3-0,6 s de
    CPU, 574 KB) — com 2-3 telas e as threads de fundo disputando o Python, um clique chegava a esperar mais de 1 min."""
    v = versao(slot)
    with _EST_TRAVA:
        c = _EST.get(slot)
        if c and c['v'] == v and time.time() - c['quando'] < VALIDADE_ESTADO:
            return c['json']
    js = json.dumps(estado_projetado(slot), ensure_ascii=False)
    with _EST_TRAVA:
        _EST[slot] = {'v': v, 'quando': time.time(), 'json': js}
    return js


def _pulso_arq(slot):
    return os.path.join(HIST, f'pulso_{slot}.json')


def misturar_pulso(d):
    """O pulso ao vivo (pulso.py, memória do jogo) é mais novo que a última reunião: sobrepõe data, jogos, próximo
    jogo, tabela e orçamento. O resto (vestiário, mídia, pedidos) continua vindo da reunião."""
    p = _ler_json(_pulso_arq(d.get('carreira_ativa') or ''), None)
    if not p or not p.get('data_jogo'):
        return d
    import datetime as _dt
    try:
        gerado = _dt.datetime.fromisoformat(d.get('gerado_em', '')).timestamp()
    except ValueError:
        gerado = 0
    if p['quando'] < gerado - 5:
        return d
    d['ao_vivo'] = {'quando': p['quando'], 'data_jogo': p['data_jogo']}
    d['data_jogo'] = p['data_jogo']
    if p.get('ultimos_jogos'):
        d['ultimos_jogos'] = p['ultimos_jogos']
    if p.get('classificacao'):
        if d.get('diretoria') is not None:
            d['diretoria']['tabela'] = p['classificacao']
        if d.get('liga'):
            d['liga']['classificacao'] = p['classificacao']
    if p.get('resultados_liga') and d.get('liga'):
        d['liga']['resultados'] = p['resultados_liga']
        d['liga']['pre_temporada'] = False   # 23/10/2026: a liga já começou (o pulso só manda jogos desta temporada)
    if p.get('orcamento') is not None and d.get('diretoria') is not None:
        d['diretoria']['orcamento_atual'] = p['orcamento']
    pj, pr = d.get('proximo_jogo') or {}, p.get('proximo')
    if pr and (pj.get('data') != pr['data'] or pj.get('casa') != pr['casa'] or pj.get('fora') != pr['fora']):
        # a reunião já deixou pronta a prévia desse jogo? (próximos 3 do calendário)
        pronta = next((x for x in d.get('proximos') or [] if x.get('data') == pr['data'] and x.get('casa') == pr['casa']
                       and x.get('fora') == pr['fora']), None)
        if pronta:
            d['proximo_jogo'] = pronta
            return d
        from proximo_jogo import nome_comp
        d['proximo_jogo'] = {'parcial': True, 'data': pr['data'], 'casa': pr['casa'], 'fora': pr['fora'], 'final': pr.get('final'),
                             'competicao': nome_comp(pr['comp']), 'rodada': pr['rodada'],
                             'tabela': {'casa': next((t for t in p.get('classificacao') or [] if t['time'] == pr['casa']), None),
                                        'fora': next((t for t in p.get('classificacao') or [] if t['time'] == pr['fora']), None)}}
    return d


def _pulso_thread():
    import pulso

    def atual():
        c = escolher()
        if not c:
            return None, None
        d = _ler_json(c['arquivo'], {})
        return c['slot'], (d.get('diretoria') or {}).get('orcamento_atual')
    pulso.laco(atual, log=lambda m: print(m, flush=True))


def versao(slot=None):
    """Muda sempre que alguma fonte do estado muda (barato: só datas/tamanhos de arquivo)."""
    c = escolher(slot)
    partes = [c['slot'] if c else '-', ','.join(x['slot'] for x in carreiras()), str(c['save_mtime'] if c else 0)]
    try:
        partes.append(str(time.time() - os.path.getmtime(os.path.join(HIST, 'vigia_vivo.txt')) < 30))
    except OSError:
        partes.append('sem vigia')
    import imprensa_db
    for p in ((c['arquivo'] if c else ''), (_pulso_arq(c['slot']) if c else ''), ESTADO, acoes.DIARIO, STATUS_VIGIA, RESPOSTA, RESPOSTA_DIR,
              imprensa_db.ARQ):
        try:
            st = os.stat(p)
            partes.append(f'{st.st_mtime_ns}:{st.st_size}')
        except OSError:
            partes.append('-')
    partes.append(','.join(sorted(_trabalhos.values())))
    return hashlib.md5('|'.join(partes).encode()).hexdigest()


def _efeito_em_fundo(ev, slot):
    """Escreve no jogo o que a ação mudou (ex.: seta pela moral). Pode levar ~35 s (varredura da memória)."""
    _trabalhos[ev['n']] = 'Escrevendo no jogo: ' + ev.get('texto_resposta', ev['tipo'])[:60]
    try:
        acoes.efeitos_ao_vivo(ev, estado_projetado(slot), log=lambda m: print(m, flush=True))
    except Exception as e:  # noqa: BLE001
        acoes.registrar({'tipo': 'ao_vivo_erro', 'carreira': ev.get('carreira'), 'ref': ev['n'], 'erro': str(e)})
    finally:
        _trabalhos.pop(ev['n'], None)


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):   # silencioso
        pass

    def _send(self, code, body, ctype):
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Cache-Control', 'no-store' if ctype.startswith('application/json') else 'max-age=3600')
        self.end_headers()
        self.wfile.write(body)

    def _slot(self):
        q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        v = (q.get('carreira') or [''])[0]
        return v if v.startswith('ML') and v[2:].isdigit() else None

    def _ok_rede(self):
        import central_rede
        return central_rede.autorizado(self.client_address[0], self.headers.get('Cookie'))

    def do_GET(self):
        path = self.path.split('?')[0]
        try:
            if not self._ok_rede():   # aparelho da rede sem o PIN: só a tela do PIN (central_rede.py)
                import central_rede
                if path in ('/', '/index.html'):
                    return self._send(200, central_rede.PAGINA_PIN.encode('utf-8'), 'text/html; charset=utf-8')
                return self._send(401, b'PIN', 'text/plain')
            if path == '/api/rede':   # endereço + PIN para o rodapé: só para o próprio PC
                import central_rede
                if not central_rede.eh_local(self.client_address[0]):
                    return self._send(403, b'', 'text/plain')
                c = central_rede.config()
                return self._send(200, json.dumps({'rede': bool(c.get('rede')), 'pin': c['pin'],
                                                   'url': f'http://{central_rede.ip_local()}:{self.server.server_address[1]}'}).encode('utf-8'),
                                  'application/json; charset=utf-8')
            if path in ('/', '/index.html'):
                with open(os.path.join(WEB, 'index.html'), 'rb') as f:
                    return self._send(200, f.read(), 'text/html; charset=utf-8')
            if path == '/api/estado':
                return self._send(200, estado_json(self._slot()).encode('utf-8'),
                                  'application/json; charset=utf-8')
            if path == '/api/eventos':
                return self._eventos()
            if path.startswith('/escudo/'):
                png = escudo_png(urllib.parse.unquote(path[len('/escudo/'):]))
                if png:
                    with open(png, 'rb') as f:
                        return self._send(200, f.read(), 'image/png')
                return self._send(404, b'', 'text/plain')
            if path == '/sw.js':   # 12/10/2026: notificações do navegador com decisão (central/sw.js)
                with open(os.path.join(WEB, 'sw.js'), 'rb') as f:
                    return self._send(200, f.read(), 'application/javascript; charset=utf-8')
            if path.startswith('/fundo/'):   # foto de fundo própria de uma aba (central/fundos/<aba>.jpg|png|webp)
                aba = ''.join(ch for ch in path[len('/fundo/'):] if ch.isalnum())
                for ext, tipo in (('jpg', 'image/jpeg'), ('jpeg', 'image/jpeg'), ('png', 'image/png'), ('webp', 'image/webp')):
                    arq = os.path.join(WEB, 'fundos', f'{aba}.{ext}')
                    if os.path.isfile(arq):
                        with open(arq, 'rb') as f:
                            return self._send(200, f.read(), tipo)
                return self._send(404, b'', 'text/plain')
            if path.startswith('/foto/'):
                png = foto_png(path[len('/foto/'):].replace('.png', ''))
                if png:
                    with open(png, 'rb') as f:
                        return self._send(200, f.read(), 'image/png')
                return self._send(404, b'', 'text/plain')
            return self._send(404, b'nao encontrado', 'text/plain')
        except Exception as e:  # noqa: BLE001 - a Central nunca derruba nada
            return self._send(500, str(e).encode('utf-8'), 'text/plain; charset=utf-8')

    def _eventos(self):
        """Server-Sent Events: manda o estado projetado quando a versão muda; comentário a cada 15 s (mantém viva)."""
        self.send_response(200)
        self.send_header('Content-Type', 'text/event-stream; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Connection', 'keep-alive')
        self.end_headers()
        ultima, pulso = None, 0.0
        slot = self._slot()
        try:
            while True:
                v = versao(slot)
                if v != ultima:
                    corpo = estado_json(slot)
                    self.wfile.write(f'event: estado\ndata: {corpo}\n\n'.encode('utf-8'))
                    self.wfile.flush()
                    ultima, pulso = v, time.time()
                elif time.time() - pulso > 15:
                    self.wfile.write(b': pulso\n\n')
                    self.wfile.flush()
                    pulso = time.time()
                time.sleep(0.7)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            return

    def _origem_ok(self):
        """Só aceita chamadas da própria página (cabeçalho X-Central); um site qualquer aberto no navegador não
        consegue enviar esse cabeçalho sem permissão (CORS), e aqui não damos permissão. No PC: Host local. No celular
        (12/10/2026): aparelho da rede que já passou pelo PIN."""
        porta = self.server.server_address[1]
        if self.headers.get('X-Central') != '1':
            return False
        if self.headers.get('Host') in (f'127.0.0.1:{porta}', f'localhost:{porta}'):
            return True
        import central_rede
        return not central_rede.eh_local(self.client_address[0]) and self._ok_rede()

    def _corpo(self):
        n = int(self.headers.get('Content-Length') or 0)
        return json.loads(self.rfile.read(min(n, 4000)) or b'{}')

    def do_POST(self):
        path = self.path.split('?')[0]
        if path == '/api/pin':   # tela do PIN (central_rede.py)
            import central_rede
            if self.headers.get('X-Central') != '1':
                return self._send(403, b'proibido', 'text/plain')
            ok, msg = central_rede.tentar_pin(self.client_address[0], (self._corpo() or {}).get('pin', ''))
            if not ok:
                return self._send(403, msg.encode('utf-8'), 'text/plain; charset=utf-8')
            self.send_response(200)
            self.send_header('Set-Cookie', f'cpin={central_rede.token()}; Path=/; Max-Age=31536000; HttpOnly; SameSite=Strict')
            self.send_header('Content-Type', 'text/plain')
            self.end_headers()
            self.wfile.write(b'ok')
            return None
        if not self._ok_rede():
            return self._send(401, b'PIN', 'text/plain')
        if path == '/api/acao':
            return self._acao()
        return self._responder(path)

    def _acao(self):
        """Ação genérica da Central -> diário; efeito no jogo em segundo plano."""
        try:
            if not self._origem_ok():
                return self._send(403, b'proibido', 'text/plain')
            corpo = self._corpo()
            f = acoes.ACOES.get(corpo.get('tipo'))
            if not f:
                return self._send(400, 'ação desconhecida'.encode('utf-8'), 'text/plain; charset=utf-8')
            c = escolher(corpo.get('slot'))
            # o mesmo estado que a página mostra (inclui a coletiva ao vivo do pulso e a data real do jogo)
            d = json.loads(estado_json(c['slot'])) if c else {}   # cópia própria: a ação pode mexer nela
            if d.get('laboratorio'):
                raise acoes.Recusada('carreira de laboratório (teste): a Central só mostra, não escreve nada no jogo')
            ev = f(corpo, d)
            threading.Thread(target=_efeito_em_fundo, args=(ev, c['slot']), daemon=True).start()
            return self._send(200, json.dumps({'ok': True, 'evento': ev['n']}).encode('utf-8'),
                              'application/json; charset=utf-8')
        except acoes.Recusada as e:
            return self._send(409, str(e).encode('utf-8'), 'text/plain; charset=utf-8')
        except Exception as e:  # noqa: BLE001
            return self._send(500, str(e).encode('utf-8'), 'text/plain; charset=utf-8')

    def _responder(self, path):
        """Etapa 2: resposta ao pedido de conversa (grava o MESMO arquivo que as teclas 1/2/3 do overlay)."""
        try:
            if path != '/api/responder':
                return self._send(404, b'', 'text/plain')
            if not self._origem_ok():
                return self._send(403, b'proibido', 'text/plain')
            corpo = self._corpo()
            opcao = str(corpo.get('opcao', ''))
            if opcao not in ('1', '2', '3'):
                return self._send(400, b'opcao invalida', 'text/plain')
            c = escolher(corpo.get('slot'))
            d = _ler_json(c['arquivo'], {}) if c else {}
            if d.get('laboratorio'):
                return self._send(409, 'carreira de laboratório: só leitura'.encode('utf-8'), 'text/plain; charset=utf-8')
            if corpo.get('canal') == 'diretoria':
                p = (d.get('diretoria') or {}).get('reuniao')
                destino = RESPOSTA_DIR
                pendente = bool(p and p.get('opcoes'))
            else:
                p = d.get('pedido')
                destino = RESPOSTA
                pendente = bool(p) and os.path.exists(DECISAO)
            if not pendente or corpo.get('pedido') != p.get('id'):
                return self._send(409, 'não há pedido pendente (ou ele mudou)'.encode('utf-8'), 'text/plain; charset=utf-8')
            _gravar_resposta(destino, opcao)
            return self._send(200, json.dumps({'ok': True, 'opcao': opcao}).encode('utf-8'),
                              'application/json; charset=utf-8')
        except Exception as e:  # noqa: BLE001
            return self._send(500, str(e).encode('utf-8'), 'text/plain; charset=utf-8')


def _gravar_resposta(destino, opcao):
    """Grava a resposta (diretoria / pedido do vestiário) trocando o arquivo de uma vez.
    13/10/2026: no Windows, os.replace falha com "Acesso negado" enquanto outro processo está com o arquivo aberto —
    e a própria Central lê esse arquivo a cada atualização da tela (estado_projetado), o vigia também. Era o "internal
    server error" ao confirmar a resposta ao presidente. Agora tenta de novo por até ~2 s e, se ainda estiver ocupado,
    escreve direto no arquivo (abrir para escrita é permitido mesmo com outra leitura aberta)."""
    tmp = destino + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        f.write(opcao + '\n')
    for _ in range(40):
        try:
            os.replace(tmp, destino)
            return
        except PermissionError:
            time.sleep(0.05)
    with open(destino, 'w', encoding='utf-8') as f:
        f.write(opcao + '\n')
    try:
        os.remove(tmp)
    except OSError:
        pass


def _proximo_valido(p, pr):
    """19/10/2026: na tela de carregamento a memória mostra um "próximo jogo" falso (ex.: Arsenal em 31/12/2019). Só vale
    jogo na data da carreira ou depois, no mesmo ano ou no seguinte."""
    hoje, dj = p.get('data_jogo'), pr.get('data')
    if not hoje or not dj:
        return False
    return tuple(dj[:3]) >= tuple(hoje[:3]) and 0 <= dj[0] - hoje[0] <= 1


def _preparar_adversario(slot, pr, mem=None):
    """12/10/2026: o técnico da IA prepara o próximo adversário (ia_adversaria.py): escreve o plano de jogo dele na
    memória e devolve o anterior ao plano original. Desliga com "ia_adversaria": false no automacao.json.
    mem (12/12/2026) = ponte.Blocos: no GOGOSZ ULTIMATE vai pela ponte no jogo (_tecnico_pela_ponte)."""
    try:
        if _ler_json(os.path.join(HERE, 'automacao.json'), {}).get('ia_adversaria', True) is False:
            return True   # nada a fazer (não é falha: não repete)
        import glob
        import carreira
        import ia_adversaria
        from save_ml import SaveML
        dados = estado_projetado(slot)
        if dados.get('laboratorio'):
            return True   # nada a fazer (não é falha: não repete)
        decs = glob.glob(os.path.join(HERE, '..', 'save_work', 'vestiario_*', 'dec', 'data.dat'))
        if not decs:
            return True   # nada a fazer (não é falha: não repete)
        d = open(max(decs, key=os.path.getmtime), 'rb').read()
        _, nome = carreira.time_do_usuario(d)
        if nome not in (pr['casa'], pr['fora']):   # o save da última reunião é de outra carreira
            return True   # nada a fazer (não é falha: não repete)
        adv = pr['fora'] if pr['casa'] == nome else pr['casa']
        s = SaveML.__new__(SaveML)
        s.path, s.d, s.base = None, bytearray(d), __import__('save_ml').base_times(d)
        ti = pr.get('ti_adv') if pr.get('ti_adv') is not None else s.find_team(adv)
        if ti is None:
            return True   # nada a fazer (não é falha: não repete)
        import dados as _dados
        import olheiro
        try:
            P = _dados.load_players(caminhos.SNAP)
        except Exception:  # noqa: BLE001
            P = {}
        olho = olheiro.perfil(d, dados, P, s.squad(s.find_team(nome)))
        ctx = ia_adversaria.contexto(dados, pr)
        ctx['nome_nos'] = nome
        try:   # 13/10/2026: ficha do jogo (condição, carga, descanso, desfalques, espírito) para as IAs
            import ficha_jogo
            if ctx.get('data'):
                ctx['ficha'] = ficha_jogo.montar(d, s, s.find_team(nome), ti, ctx['data'], P, dados, comp=pr.get('comp'))
        except Exception as e:  # noqa: BLE001
            print('aviso: ficha do jogo:', e, flush=True)
        # 19/10/2026: o jogo SEGUINTE também fica pronto com antecedência (sem corrida se você entrar rápido na
        # próxima partida); quando este jogo acabar, ele é refeito com o cansaço e os quentes atualizados
        log = lambda m: print(time.strftime('%H:%M:%S'), m, flush=True)
        seg = next((x for x in sorted(dados.get('proximos') or [], key=lambda x: x.get('data') or [])
                    if (x.get('data') or []) > (pr.get('data') or []) and nome in (x.get('casa'), x.get('fora'))), None)
        ti_seg = s.find_team(seg['fora'] if seg['casa'] == nome else seg['casa']) if seg else None
        ia_adversaria.preparar(d, ti, adv, ctx, olho=olho, P=P, resultados=dados.get('ultimos_jogos'),
                               escrever_de_verdade=True, log=log, manter={ti_seg} if ti_seg is not None else (), mem=mem)
        if ti_seg is not None and ti_seg != ti:
            adv2 = seg['fora'] if seg['casa'] == nome else seg['casa']
            pr2 = {'data': seg['data'], 'casa': seg['casa'], 'fora': seg['fora'], 'comp': None}
            ctx2 = ia_adversaria.contexto(dados, pr2)
            ctx2['nome_nos'] = nome
            try:
                import ficha_jogo
                ctx2['ficha'] = ficha_jogo.montar(d, s, s.find_team(nome), ti_seg, ctx2['data'], P, dados)
            except Exception as e:  # noqa: BLE001
                print('aviso: ficha do jogo seguinte:', e, flush=True)
            ia_adversaria.preparar(d, ti_seg, adv2, ctx2, olho=olho, P=P, resultados=None, escrever_de_verdade=True,
                                   log=log, manter={ti}, antecedencia=True, mem=mem)
        return True
    except Exception as e:  # noqa: BLE001 - nunca derruba a Central
        print('aviso: IA adversária:', e, flush=True)
        return False


def _tecnico_pela_ponte(sessao, glob):
    """12/12/2026: o rodízio do técnico da IA no GOGOSZ ULTIMATE, pela PONTE NO JOGO (MercadoPonte.dll): os jogos e a
    tabela de blocos vêm de dentro do jogo e as escalações voltam para lá; a decisão é a mesma (escalacao_ia.preparar).
    A leitura dos jogos varre a memória (~2 s, dentro do jogo): no máximo a cada 60 s; só escreve quando há jogo novo."""
    import carreira
    import escalacao_ia
    import ponte
    import pulso
    import tatica_save as T
    if not ponte.viva() or time.time() - sessao.get('ponte_quando', 0) < 60:
        return
    sessao['ponte_quando'] = time.time()
    log = lambda m: print(time.strftime('%H:%M:%S'), m, flush=True)
    decs = glob.glob(os.path.join(HERE, '..', 'save_work', 'vestiario_*', 'dec', 'data.dat'))
    if not decs:
        return                                     # ainda sem reunião desta carreira (o vigia cria depois do 1º save)
    with open(max(decs, key=os.path.getmtime), 'rb') as f:
        d = f.read()
    user_ti, nome = carreira.time_do_usuario(d)
    c = escolher()
    if c and nome != (_ler_json(c['arquivo'], {}).get('time') or '').upper():
        return                                     # o save da última reunião é de outra carreira
    vistos, jogos = set(), []
    for j in pulso._jogos_da_regiao(ponte.jogos()):   # a memória pode ter cópias do mesmo registro: uma vez só
        k = (tuple(j['data']), j['comp'], j.get('fase'), j['rodada'], j['time1'], j['time2'], j['flag'], j['gols1'], j['gols2'])
        if k not in vistos:
            vistos.add(k)
            jogos.append(j)
    hoje = max((tuple(j['data']) for j in jogos if j['jogado']), default=None)
    if not hoje:
        return
    # 12/12/2026: IA ADVERSÁRIA pela ponte. O gatilho antigo (o "próximo jogo" do pulso ao vivo) lê a memória de fora e
    # não existe no GOGOSZ: o próximo jogo do usuário sai dos mesmos registros que a ponte acabou de ler.
    meu = min((j for j in jogos if not j['jogado'] and user_ti in (j['time1'], j['time2']) and tuple(j['data']) >= hoje),
              key=lambda j: tuple(j['data']), default=None)
    marca_adv = (tuple(meu['data']), meu['time1'], meu['time2']) if meu else None
    novo_adv = bool(meu) and c is not None and sessao.get('ponte_adv') != marca_adv
    if sessao.get('ponte_hoje') == hoje and time.time() - sessao.get('ponte_feito', 0) < 600 and not novo_adv:
        return                                     # mesma data do jogo: nada novo para escalar
    T.configurar(d)
    o_ref = T.BASE + 200 * T.TAM
    tab, b0 = ponte.blocos(200 * T.TAM + 56, d[o_ref + 56:o_ref + 96], T.N * T.TAM + 64)
    if not os.path.exists(caminhos.SNAP):
        ponte.foto(caminhos.SNAP, log)             # notas dos jogadores (o jogo recalcula ao carregar; não ficam no save)
    mem = ponte.Blocos(tab, b0)
    if novo_adv:
        from save_ml import SaveML
        s = SaveML.__new__(SaveML)
        s.path, s.d, s.base = None, bytearray(d), __import__('save_ml').base_times(d)
        adv_ti = meu['time2'] if meu['time1'] == user_ti else meu['time1']
        pr = {'data': list(meu['data']), 'casa': s.name(meu['time1']).strip(), 'fora': s.name(meu['time2']).strip(),
              'comp': meu['comp'], 'rodada': meu['rodada'], 'ti_adv': adv_ti}
        log(f'IA adversária (pela ponte): próximo jogo {pr["casa"]} x {pr["fora"]} em {pr["data"][2]:02d}/{pr["data"][1]:02d}')
        if _preparar_adversario(c['slot'], pr, mem=mem):
            sessao['ponte_adv'] = marca_adv       # se falhar, tenta de novo na próxima volta (60 s)
    escalacao_ia.preparar(None, d, _jogadores(), jogos, user_ti, b0, log=log, mem=mem)
    sessao.update(ponte_hoje=hoje, ponte_feito=time.time())


def _tecnico_ia_thread():
    """12/10/2026: técnico da IA (escalacao_ia.py). Com o jogo aberto numa carreira: aplica o patch do modo 1 na
    memória (uma vez por sessão do jogo) e, a cada 30 s, escreve as escalações dos clubes da IA que jogam nos próximos
    2 dias. Desliga com "tecnico_ia": false no automacao.json."""
    import glob
    import memoria as M
    sessao = {'pid': None, 'h': None, 'patch': False, 'data': None, 'quando': 0}
    while True:
        time.sleep(30)
        try:
            if _ler_json(os.path.join(HERE, 'automacao.json'), {}).get('tecnico_ia', True) is False:
                continue
            pid = M.pid_do_jogo()
            if not pid:
                sessao.update(pid=None, h=None, patch=False)
                continue
            if caminhos.memoria_externa_bloqueada():
                # 12/12/2026: GOGOSZ ULTIMATE fecha o jogo se abrirmos o processo dele. O modo 1 do técnico é aplicado
                # por DENTRO do jogo (MercadoIA.lua 1.4 -> mercado_tecnico.txt); aqui só mostramos o resultado.
                try:
                    with open(os.path.join(caminhos.GAME_DIR, 'mercado_tecnico.txt'), encoding='utf-8') as f:
                        est = f.read().strip()
                except OSError:
                    est = 'sem resposta do MercadoIA.lua (módulo 1.4 instalado no Sider?)'
                if sessao.get('lua') != (pid, est):
                    sessao['lua'] = (pid, est)
                    print(time.strftime('%H:%M:%S'), 'técnico da IA (pelo Sider):', est, flush=True)
                _tecnico_pela_ponte(sessao, glob)
                continue
            import ao_vivo as A
            import carreira
            import dados as _dados
            import escalacao_ia
            import ia_adversaria
            import pulso
            log = lambda m: print(time.strftime('%H:%M:%S'), m, flush=True)
            if sessao['pid'] != pid:   # jogo (re)aberto: patch e escalações de novo (a memória antiga se perdeu)
                sessao.update(pid=pid, h=A.abrir(escrita=True), patch=False, data=None)
                escalacao_ia.nova_sessao()
            c = escolher()
            p = _ler_json(_pulso_arq(c['slot']), None) if c else None
            if not p or not p.get('data_jogo'):
                continue                                   # menu inicial / carreira não carregada
            if not sessao['patch']:
                sessao['patch'] = escalacao_ia.patch(sessao['h'], log)
                if not sessao['patch']:
                    continue
            # ler os ~12 mil jogos da memória custa ~7 s: só quando a data do jogo muda (ou a cada 10 min)
            if sessao['data'] == p['data_jogo'] and time.time() - sessao['quando'] < 600:
                continue
            sessao.update(data=p['data_jogo'], quando=time.time())
            decs = glob.glob(os.path.join(HERE, '..', 'save_work', 'vestiario_*', 'dec', 'data.dat'))
            if not decs or not pulso._cache.get('jogos'):
                continue
            with open(max(decs, key=os.path.getmtime), 'rb') as f:
                d = f.read()
            user_ti, nome = carreira.time_do_usuario(d)
            if nome != (_ler_json(c['arquivo'], {}).get('time') or '').upper():
                continue                                   # o save da última reunião é de outra carreira
            jogos = []
            for b, s_ in pulso._cache['jogos']:
                jogos += pulso._jogos_da_regiao(M.ler(sessao['h'], b, s_) or b'')
            e = ia_adversaria._ler_estado()
            b0 = ia_adversaria._base_memoria(sessao['h'], d, e, log)
            ia_adversaria._gravar_estado(e)
            P = _jogadores()
            escalacao_ia.preparar(sessao['h'], d, P, jogos, user_ti, b0, log=log)
        except Exception as ex:  # noqa: BLE001 - nunca derruba a Central
            print('aviso: técnico da IA:', ex, flush=True)


_JOG = {}


def _jogadores():
    """19/10/2026 (desempenho): a foto dos jogadores (dados.load_players, ~1,5 s) só é relida quando o arquivo muda.
    O mesmo objeto deixa o técnico da IA reaproveitar os times montados (escalacao_ia._times)."""
    import dados as _dados
    try:
        mt = os.path.getmtime(caminhos.SNAP)
    except OSError:
        mt = None
    if _JOG.get('mt') != mt or 'P' not in _JOG:
        _JOG.update(mt=mt, P=_dados.load_players(caminhos.SNAP))
    return _JOG['P']


def _ia_partida_thread():
    """22/10/2026: IA DENTRO DA PARTIDA (ia_partida.py). Modo em automacao.json, "ia_partida": "observar" (padrão:
    decide e registra sem escrever), "ativo" (escreve na ficha da partida) ou false. Fora de partida: uma checagem leve
    da ficha a cada 10 s; o relógio só é procurado quando aparece um confronto NOVO."""
    import glob
    import carreira
    import ia_partida
    import memoria
    vistas, cache = set(), {}
    while True:
        try:
            modo = _ler_json(os.path.join(HERE, 'automacao.json'), {}).get('ia_partida', 'observar')
            if modo in (False, 'desligado') or not memoria.pid_do_jogo():
                vistas.clear()
                time.sleep(15)
                continue
            decs = glob.glob(os.path.join(HERE, '..', 'save_work', 'vestiario_*', 'dec', 'data.dat'))
            if not decs:
                time.sleep(30)
                continue
            f = max(decs, key=os.path.getmtime)
            if cache.get('f') != (f, os.path.getmtime(f)):
                with open(f, 'rb') as fh:
                    d = fh.read()
                cache.update(f=(f, os.path.getmtime(f)), d=d, tecnico=carreira.bloco_usuario(d)[1])
            res = ia_partida.acompanhar(modo, cache['tecnico'], cache['d'], log=lambda m: print(time.strftime('%H:%M:%S'), m, flush=True),
                                        ja_vistas=vistas)
            time.sleep(10 if res is None else 5)
        except Exception as e:  # noqa: BLE001
            print('aviso: IA na partida:', e, flush=True)
            time.sleep(30)


def _imprensa_viva_thread():
    """Pós-jogo ao vivo: quando o pulso mostra um jogo novo nosso, escreve a matéria sem esperar o save/reunião."""
    import imprensa
    feito = feito_pre = None
    while True:
        try:
            c = escolher()
            if c:
                p = _ler_json(_pulso_arq(c['slot']), None)
                uj = (p or {}).get('ultimo_jogo') or {}
                marca = (c['slot'], uj.get('num'), tuple(uj.get('data') or ()))
                pr = (p or {}).get('proximo') or {}
                marca_pre = (c['slot'], tuple(pr.get('data') or ()), pr.get('casa'), pr.get('fora'))
                snap = caminhos.SNAP
                log = lambda m: print(m, flush=True)
                if uj.get('linhas') and marca != feito:
                    aux = _ler_json(os.path.join(HIST, f'pulso_aux_{c["slot"]}.json'), None)
                    if aux:
                        feito = marca   # marca antes: se falhar, não fica repetindo a cada 10 s
                        d = estado_projetado(c['slot'])
                        imprensa.pos_jogo_vivo(d, p, aux, snap, log=log)
                        import bola_na_mesa   # Bola na Mesa + redes do PÓS-JOGO, sem esperar o save
                        bola_na_mesa.vivo(d, p, snap, 'pos', log=log)
                if pr and marca_pre != feito_pre and _proximo_valido(p, pr):   # o próximo jogo mudou: edição PRÉ-JOGO
                    feito_pre = marca_pre
                    threading.Thread(target=_preparar_adversario, args=(c['slot'], pr), daemon=True).start()
                    import bola_na_mesa
                    bola_na_mesa.vivo(estado_projetado(c['slot']), p, snap, 'pre', log=log)
        except Exception as e:  # noqa: BLE001 - nunca derruba a Central
            print('aviso: imprensa ao vivo:', e, flush=True)
        time.sleep(2)   # 19/10/2026: era 10 s — o adversário começa a ser preparado até 2 s depois do jogo anterior acabar


VIGIA_PARADO = 180   # s sem batimento com o jogo aberto = vigia travado ou fechado (a foto da memória leva ~5 s)
_VIGIA_REINICIO = {'quando': 0, 'n': 0}


def _jogo_aberto():
    import memoria as _m
    return _m.pid_do_jogo() is not None   # 12/12/2026: sem tasklist


def _reiniciar_vigia():
    """O mesmo que o REINICIAR_VIGIA.bat: fecha o vigia travado (a trava de cópia única impediria o novo) e abre outro,
    minimizado. Ao abrir, ele recupera sozinho o save que ficou sem reunião."""
    import subprocess
    subprocess.run(['powershell', '-NoProfile', '-Command',
                    "Get-CimInstance Win32_Process -Filter \"Name like 'python%'\" | Where-Object { $_.CommandLine -like '*vigia.py*' }"
                    " | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }"], capture_output=True, timeout=60, creationflags=0x08000000)
    if caminhos.PAINEL:
        return   # 12/10/2026: dentro do Painel, ele mesmo religa o vigia (com o registro na aba Registros)
    si = subprocess.STARTUPINFO()
    si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    si.wShowWindow = 7   # minimizada, sem roubar o foco do jogo
    subprocess.Popen([sys.executable, os.path.join(HERE, 'vigia.py')], cwd=os.path.dirname(HERE),
                     creationflags=subprocess.CREATE_NEW_CONSOLE, startupinfo=si)


def _guarda_vigia_thread():
    """12/10/2026: com o jogo aberto e o vigia sem batimento há 3 min (travou, fechou ou o jogo foi aberto sem o .bat),
    a Central reinicia o vigia sozinha. No máximo 1 vez a cada 5 min; desliga com "vigia_autoreinicio": false no
    automacao.json."""
    while True:
        time.sleep(30)
        try:
            if _ler_json(os.path.join(HERE, 'automacao.json'), {}).get('vigia_autoreinicio', True) is False:
                continue
            try:
                parado = time.time() - os.path.getmtime(os.path.join(HIST, 'vigia_vivo.txt'))
            except OSError:
                parado = float('inf')
            if parado < VIGIA_PARADO or time.time() - _VIGIA_REINICIO['quando'] < 300 or not _jogo_aberto():
                continue
            _VIGIA_REINICIO.update(quando=time.time(), n=_VIGIA_REINICIO['n'] + 1)
            print(time.strftime('%H:%M:%S'), f'vigia sem batimento há {round(min(parado, 99999))} s com o jogo aberto: reiniciando', flush=True)
            _reiniciar_vigia()
            with open(os.path.join(HIST, 'vigia_erros.txt'), 'a', encoding='utf-8') as f:
                f.write(f'{time.strftime("%Y-%m-%d %H:%M:%S")} [central] vigia reiniciado automaticamente '
                        f'(sem batimento há {round(min(parado, 99999))} s)\n')
        except Exception as e:  # noqa: BLE001 - nunca derruba a Central
            print('aviso: guarda do vigia:', e, flush=True)


def main():
    porta = int(sys.argv[1]) if len(sys.argv) > 1 else PORTA
    _migrar()
    if not DADOS_FIXO:   # pulso ao vivo (memória do jogo) só na Central de verdade, não no sandbox de testes
        threading.Thread(target=_pulso_thread, daemon=True).start()
        threading.Thread(target=_imprensa_viva_thread, daemon=True).start()
        threading.Thread(target=_guarda_vigia_thread, daemon=True).start()
        threading.Thread(target=_tecnico_ia_thread, daemon=True).start()
        threading.Thread(target=_ia_partida_thread, daemon=True).start()
    socketserver.ThreadingTCPServer.allow_reuse_address = True
    socketserver.ThreadingTCPServer.daemon_threads = True   # conexões de eventos não seguram o fechamento
    import central_rede
    rede = bool(central_rede.config().get('rede')) and not DADOS_FIXO   # 12/10/2026: celular na rede de casa, com PIN
    with socketserver.ThreadingTCPServer(('0.0.0.0' if rede else '127.0.0.1', porta), Handler) as srv:
        print(f'Central do Técnico em http://127.0.0.1:{porta}  (feche esta janela para desligar)', flush=True)
        if rede:
            c = central_rede.config()
            print(f'No celular (mesmo Wi-Fi): http://{central_rede.ip_local()}:{porta}   PIN {c["pin"]}', flush=True)
        srv.serve_forever()


if __name__ == '__main__':
    import unica
    unica.garantir('central')   # só uma cópia rodando (o .bat aberto duas vezes duplicava tudo)
    main()
