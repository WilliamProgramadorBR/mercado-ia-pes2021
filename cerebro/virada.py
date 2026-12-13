# Mercado IA — autor: William (https://github.com/WilliamProgramadorBR)
"""VIRADA DE TEMPORADA NA CENTRAL (23/10/2026).

O jogo apaga as súmulas na virada, e cada parte da Central guardava o que tinha: em 22/08/2036 (2036/37 já
começada) a Rodada ainda mostrava a última rodada de maio, as notícias e as coletivas eram de junho e a cobrança
"vitoriosos" lembrava uma derrota de abril. Aqui a virada é um passo só, chamado a cada reunião logo depois de
temporada.definir(r):
  - a temporada atual fica em car['temporada_chave'] ('2036-37' ou '2037');
  - quando ela muda, o que é da temporada que acabou vai para car['temporadas_arquivo'][chave] (nada se perde) e sai
    das listas da Central: só fica o que tem data a partir do começo da temporada nova;
  - a Rodada vira "pré-temporada" (sem resultados, tabela e artilharia antigos) até o 1º jogo oficial;
  - uma notícia anuncia a temporada nova.
O que é de propósito de várias temporadas (história, hall, recordes, premiação, mundo) não é mexido. As matérias da
imprensa (imprensa.db) não são apagadas: a Central só lista as da temporada atual (imprensa_db.ultimas(desde=...)).
"""
import temporada as T

# listas da Central com data em cada item: {chave do car: campo da data}
LISTAS = {'noticias': 'data', 'disciplina_hist': 'data', 'coletivas_hist': 'data', 'midia_hist': 'data', 'serie': 'd'}


def _data(x, campo):
    v = x.get(campo) if isinstance(x, dict) else None
    return tuple(v) if v else None


def _liga_nova(car, ini):
    """A Rodada só com os jogos desta temporada; sem nenhum, pré-temporada. Tabela, artilharia e copas da passada
    saem (a próxima reunião de rodada nova refaz tudo pelos jogos da temporada)."""
    L = car.get('liga') or {}
    res = [x for x in L.get('resultados') or [] if x.get('data') and tuple(x['data']) >= tuple(ini)]
    return {'competicao': L.get('competicao') or 'Liga', 'pre_temporada': not res, 'resultados': res, 'artilheiros': [],
            'classificacao': [], 'outras': []}


def _liga_antiga(car, ini):
    """A Rodada guardada tem jogo de antes do começo da temporada (o jogo apagou as súmulas na virada)."""
    L = car.get('liga') or {}
    return any(x.get('data') and tuple(x['data']) < tuple(ini) for x in L.get('resultados') or [])


def conferir(car, hoje, ini=None, log=print):
    """Chamar a cada reunião, depois de temporada.definir(r). Devolve o rótulo da temporada nova quando virou."""
    ini = tuple(ini or T.ini_de(hoje))
    atual = T.chave(ini)
    antes = car.get('temporada_chave')
    if antes is None:   # 1ª vez (carreira de antes deste módulo): sobrou algo da temporada passada na Central?
        datas = [_data(x, c) for k, c in LISTAS.items() for x in car.get(k) or []]
        sobra = any(d and d < ini for d in datas) or bool((car.get('liga') or {}).get('resultados') and
                                                          min(tuple(x['data']) for x in car['liga']['resultados']) < ini)
        antes = T.chave(T.anterior(ini)) if sobra else atual
    car['temporada_chave'] = atual
    if antes == atual:
        if _liga_antiga(car, ini):   # garantia: a Rodada nunca mostra jogos de outra temporada
            car['liga'] = _liga_nova(car, ini)
        return None
    arq = car.setdefault('temporadas_arquivo', {}).setdefault(antes, {})
    for k, campo in LISTAS.items():
        itens = car.get(k) or []
        velhos = [x for x in itens if (_data(x, campo) or ini) < ini]
        if velhos:
            arq[k] = (arq.get(k) or []) + velhos
            car[k] = [x for x in itens if x not in velhos]
    if car.get('liga') and _liga_antiga(car, ini):
        arq['liga'] = car['liga']
    car['liga'] = _liga_nova(car, ini)
    # contadores da cobertura da liga (sequências de 5 vitórias / 6 sem vencer) são da temporada
    car['midia_liga'] = {k: v for k, v in (car.get('midia_liga') or {}).items() if not k.startswith(('seqV|', 'seqD|'))}
    vit = car.get('vitoriosos') or {}
    if vit.get('tropeco') and tuple(vit['tropeco'].get('data') or ini) < ini:
        vit['tropeco'] = None
    for k in ('compromissos', 'promessas'):   # os abertos continuam; os encerrados da temporada passada vão para o arquivo
        st = 'aberto' if k == 'compromissos' else 'aberta'
        fechados = [x for x in car.get(k) or [] if x.get('status') != st]
        if fechados:
            arq[k] = (arq.get(k) or []) + fechados
            car[k] = [x for x in car.get(k) or [] if x.get('status') == st]
    rot = T.rotulo(ini)
    car.setdefault('noticias', []).append({'data': list(hoje), 'texto': f'NOVA TEMPORADA: começa a {rot}. '
                                           f'A temporada {antes.replace("-", "/")} está guardada na história do clube.'})
    log(f'virada de temporada: {antes} -> {atual} (Central recomeça; a anterior foi para o arquivo)')
    return rot
