# Mercado IA — autor: William (https://github.com/WilliamProgramadorBR)
"""FASE E TEMPERATURA DA TEMPORADA (23/10/2026).

Jornais, Bola na Mesa, redes e o redator com IA falavam igual em agosto e em maio. Aqui o momento da temporada vira
um parâmetro único, calculado pela tabela da liga desta temporada (car['liga'], já limpa na virada por virada.py):

  fase         pre (sem jogo de liga), inicio (até 1/4 das rodadas), meio (até 70%), reta (o resto), fim (acabou)
  situacao     lider, titulo (perto do líder), vaga (zona continental), meio_tabela, rebaixamento;
               no fim: campeao, vaga, meio_tabela, rebaixado
  temperatura  1 morna (expectativa) .. 5 ebulição (tudo ou nada): sobe com a fase, com a briga apertada na tabela,
               com a meta da diretoria em risco e com o clima de crise
  campos       nos, liga, rot, rodada, total, restam, pos, pts, lider, dif_lider, vice, vantagem, dif_vaga, dif_z, meta
               (só os que fazem sentido no momento: os modelos de texto exigem todos os campos que usam)

tom_ia() é a instrução de tom que vai para o Gemini (redator.py) junto com os fatos.
"""

FASES = {'pre': 'pré-temporada', 'inicio': 'início de temporada', 'meio': 'meio de temporada',
         'reta': 'reta final', 'fim': 'fim de temporada'}
TEMP_TXT = {1: 'morna', 2: 'aquecendo', 3: 'quente', 4: 'fervendo', 5: 'em ebulição'}

TOM = {
    'pre': 'expectativa e esperança: apresentação de reforços, metas, amistosos servem de teste; ninguém tira conclusão '
           'definitiva, o humor é de recomeço',
    'inicio': 'primeiras impressões: animação ou desconfiança moderada; "ainda é cedo" convive com os primeiros sinais; '
              'comparações com a temporada passada',
    'meio': 'cobrança proporcional: o time já mostrou quem é; balanço do turno, meta da diretoria na conta, a tabela começa '
            'a pesar e as opiniões ficam mais firmes',
    'reta': 'decisão: cada rodada pesa, a matemática entra na conversa, nervos à flor da pele, cobrança e paixão no máximo',
    'fim': 'balanço: festa de quem conquistou, luto de quem caiu, cobrança de quem ficou abaixo da meta; olhar para a '
           'próxima temporada',
}
TOM_TEMP = {1: 'tom leve e sereno', 2: 'tom animado, com alguma desconfiança', 3: 'tom intenso, opiniões fortes',
            4: 'tom inflamado, de jogo decisivo', 5: 'tom dramático de tudo ou nada (sem inventar fatos)'}


def _zona(n, ini):
    import temporada
    return 4 if n >= 20 and temporada.anual(ini) else 3


def calcular(car, hoje, ini=None):
    """{'fase','situacao','temperatura',...,'campos'} do momento. Sempre devolve algo (pré-temporada sem tabela)."""
    import temporada
    ini = tuple(ini or temporada.ini_de(hoje))
    L = car.get('liga') or {}
    tab = [] if L.get('pre_temporada') else (L.get('classificacao') or [])
    eu = next((t for t in tab if t.get('eu')), None)
    nos = (eu or {}).get('time') or (car.get('ck') or '|').split('|')[1].title()
    try:
        from clube import C as CL
        nos = CL.get('nome') or nos
        apelido = CL.get('apelido') or nos
    except Exception:  # noqa: BLE001
        apelido = nos
    campos = {'nos': nos, 'apelido': apelido, 'liga': L.get('competicao') or 'liga', 'rot': temporada.rotulo(ini)}
    metas = (car.get('diretoria') or {}).get('metas') or {}
    if metas.get('liga_texto'):
        campos['meta'] = metas['liga_texto'][:1].lower() + metas['liga_texto'][1:]
    out = {'fase': 'pre', 'situacao': None, 'temperatura': 1, 'meta_abaixo': False, 'campos': campos}
    if not eu or not eu.get('j'):
        out['temperatura'] = 2 if (car.get('momento') or {}).get('clima') == 'crise' else 1
        return _fecha(out)
    n = len(tab)
    total = 2 * (n - 1)
    j = eu['j']
    restam = max(0, total - j)
    fase = 'fim' if j >= total else 'inicio' if j <= max(4, total // 4) else 'meio' if j <= total * 0.7 else 'reta'
    z = _zona(n, ini)
    lider, vice = tab[0], tab[1] if n > 1 else None
    quarto = tab[3] if n > 3 else tab[-1]
    primeiro_z = tab[n - z] if n > z else tab[-1]
    campos.update(rodada=j, total=total, restam=restam, pos=eu['pos'], pts=eu['pts'])
    dif_lider = lider['pts'] - eu['pts']
    if eu['pos'] == 1:
        vant = eu['pts'] - (vice['pts'] if vice else 0)
        campos.update(vice=vice['time'] if vice else '', vantagem=vant)
    else:
        campos.update(lider=lider['time'], dif_lider=dif_lider)
    if eu['pos'] > 4:
        campos['dif_vaga'] = quarto['pts'] - eu['pts']
    if eu['pos'] <= n - z:
        campos['dif_z'] = eu['pts'] - primeiro_z['pts']
    if fase == 'fim':
        sit = 'campeao' if eu['pos'] == 1 else 'rebaixado' if eu['pos'] > n - z else 'vaga' if eu['pos'] <= 4 else 'meio_tabela'
    elif fase == 'inicio' and j < 3:   # 1-2 rodadas: todo mundo está a 3 pontos de tudo; a tabela ainda não diz nada
        sit = 'estreia'
    elif fase == 'inicio':   # no início, só a posição de fato (sem "perto da zona" / "perto do líder")
        sit = 'lider' if eu['pos'] == 1 else 'rebaixamento' if eu['pos'] > n - z else None
    elif eu['pos'] == 1:
        sit = 'lider'
    elif eu['pos'] <= 3 and dif_lider <= {'inicio': 4, 'meio': 6, 'reta': 5}[fase]:
        sit = 'titulo'
    elif eu['pos'] > n - z or campos.get('dif_z', 99) <= 3:
        sit = 'rebaixamento'
    elif eu['pos'] <= 6 or campos.get('dif_vaga', 99) <= 4:
        sit = 'vaga'
    else:
        sit = 'meio_tabela'
    alvo = metas.get('liga_alvo')
    meta_abaixo = bool(alvo) and fase in ('meio', 'reta', 'fim') and eu['pos'] > alvo + (1 if fase == 'meio' else 0)
    temp = {'inicio': 2, 'meio': 3, 'reta': 4, 'fim': 3}[fase]
    if fase in ('meio', 'reta') and sit in ('titulo', 'rebaixamento'):
        temp += 1
    if fase == 'reta' and ((sit == 'lider' and campos.get('vantagem', 99) <= 3) or
                           (sit == 'titulo' and dif_lider <= 3) or (sit == 'rebaixamento' and campos.get('dif_z', 0) <= 1)):
        temp += 1
    if meta_abaixo and fase in ('meio', 'reta'):
        temp += 1
    if (car.get('momento') or {}).get('clima') == 'crise':
        temp += 1
    if sit == 'meio_tabela':   # sem nada em jogo, a temperatura é de cobrança, não de decisão
        temp = min(temp, 4 if meta_abaixo else 3)
    if fase == 'fim':
        temp = {'campeao': 4, 'rebaixado': 5}.get(sit, 4 if meta_abaixo else 2)
    out.update(fase=fase, situacao=sit, temperatura=max(1, min(5, temp)), meta_abaixo=meta_abaixo)
    return _fecha(out)


def _fecha(out):
    out['rotulo'] = FASES[out['fase']]
    out['temp_txt'] = TEMP_TXT[out['temperatura']]
    return out


def de_mundo(M):
    """A fase a partir do mundo do Bola na Mesa (guardada em M)."""
    if 'fase_temp' not in M:
        try:
            M['fase_temp'] = calcular(M['car'], M['hoje'], M.get('ini'))
        except Exception as e:  # noqa: BLE001
            print(f'aviso: fase da temporada: {type(e).__name__}: {e}')
            M['fase_temp'] = None
    return M['fase_temp']


def tom_ia(ft):
    """Instrução de tom para o redator com IA (uma linha)."""
    if not ft:
        return ''
    c = ft['campos']
    sit = {'estreia': 'são as primeiras rodadas: a tabela ainda não diz nada, não fale em briga por título, vaga ou '
                      'rebaixamento; fale de estreia, ritmo, reforços e expectativa',
           'lider': f'o clube lidera a {c["liga"]}', 'titulo': 'o clube briga pelo título',
           'vaga': 'o clube briga por vaga continental', 'meio_tabela': 'o clube está no meio da tabela',
           'rebaixamento': 'o clube luta contra o rebaixamento', 'campeao': 'o clube foi campeão da liga',
           'rebaixado': 'o clube foi rebaixado'}.get(ft['situacao'], '')
    partes = [f'Momento da temporada {c["rot"]}: {ft["rotulo"]}, temperatura {ft["temperatura"]}/5 ({ft["temp_txt"]}).']
    if 'rodada' in c:
        partes.append(f'Rodada {c["rodada"]} de {c["total"]}, {c["pos"]}º lugar com {c["pts"]} pontos.')
    if sit:
        partes.append(sit[:1].upper() + sit[1:] + '.')
    if ft['meta_abaixo']:
        partes.append('A meta da diretoria está em risco.')
    partes.append(f'Tom: {TOM[ft["fase"]]}; {TOM_TEMP[ft["temperatura"]]}.')
    return ' '.join(partes)
