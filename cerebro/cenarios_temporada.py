# Mercado IA — autor: William (https://github.com/WilliamProgramadorBR)
"""CENÁRIOS POR FASE DA TEMPORADA (23/10/2026): a reserva de textos para quando o Gemini não responde.

Cada fase (pré-temporada, início, meio, reta final, fim) tem a sua temperatura (fase_temporada.py), e cada situação
na tabela (líder, briga pelo título, vaga, meio da tabela, rebaixamento; no fim: campeão, rebaixado...) o seu tom:
  - JORNAIS     fato 'fase' com manchetes nos 3 tons (sensacionalista, analítico, torcedor)
  - BOLA NA MESA pauta "momento da temporada" (5 vozes da bancada) + "termômetro" quando esquenta, com enquetes
  - REDES       posts por fase/situação/temperatura e comentários próprios embaixo deles
  - PROGRAMA    falas do programa dos jornais (midia.programa)
Os textos usam campos {assim} de fase_temporada.calcular()['campos']; um modelo só entra se todos os campos que ele
usa existem no momento (ex.: {dif_z} só quando o clube está acima da zona). O Gemini, quando responde, reescreve
tudo isso com o tom da fase (redator.py recebe fase_temporada.tom_ia).
"""
import string

_FMT = string.Formatter()


def _campos(t):
    return {f for _, f, _, _ in _FMT.parse(t) if f}


def _ok(t, c):
    return _campos(t) <= set(c)


def _escolhe(rnd, modelos, c):
    """Um modelo que caiba no contexto, já formatado (ou None)."""
    cands = [t for t in modelos if _ok(t, c)]
    return rnd.choice(cands).format(**c) if cands else None


def _chave_sit(ft):
    return f'{ft["fase"]}_{ft["situacao"]}' if ft.get('situacao') else ft['fase']


# =============================================================================================== JORNAIS
# MAN[chave][tom] = [(manchete, linha fina)]; chave = fase_situacao, com a fase sozinha como reserva
MAN = {
    'pre': {
        'sensacionalista': [('COMEÇOU A CONTAGEM REGRESSIVA!', 'A temporada {rot} vem aí e o {nos} promete barulho.'),
                            ('O {nos} QUER TUDO EM {rot}!', 'Pré-temporada a todo vapor: meta é {meta}.'),
                            ('ACABOU O DESCANSO!', 'Elenco do {nos} se reapresenta e a cobrança já começou.'),
                            ('NOVA TEMPORADA, VELHAS COBRANÇAS!', 'A torcida do {nos} não aceita menos do que {meta}.')],
        'analítico': [('Pré-temporada: o que esperar do {nos} em {rot}', 'Amistosos servem de laboratório; a meta da diretoria é {meta}.'),
                      ('{nos} inicia o ciclo {rot}', 'Ajustes de sistema e entrosamento dos reforços dominam as primeiras semanas.'),
                      ('O planejamento para {rot}', 'Pré-temporada define a base do time que estreia na {liga}.'),
                      ('Laboratório de verão', 'Resultado de amistoso pesa pouco; o que importa é a ideia de jogo.')],
        'torcedor': [('VEM AÍ A {rot}!', 'Saudade de jogo oficial. Que comece logo, {apelido}!'),
                     ('O sonho recomeça', 'Nova temporada, mesma paixão. Rumo a {meta}!'),
                     ('Contando os dias', 'A estreia na {liga} está chegando. A arquibancada já está pronta.'),
                     ('Ano novo, fé renovada', 'Cada temporada é uma chance de escrever história. Bora, {apelido}!')],
    },
    'inicio': {
        'sensacionalista': [('LARGADA DADA!', '{rodada} rodadas e o {nos} é {pos}º na {liga}. Ainda é cedo? Nem tanto!'),
                            ('O {nos} JÁ MOSTROU A QUE VEIO?', '{pts} pontos em {rodada} jogos: a torcida já tem opinião formada.'),
                            ('PRIMEIRO TESTE DA TEMPORADA!', '{pos}º lugar depois de {rodada} rodadas. O campeonato mal começou.')],
        'analítico': [('Primeiras rodadas: o retrato do {nos}', '{pts} pontos em {rodada} jogos; amostra ainda pequena, mas já indica tendências.'),
                      ('{rodada} de {total}: o começo do {nos}', 'O {pos}º lugar diz pouco; o desempenho diz mais.'),
                      ('O início da {liga} em números', '{nos} soma {pts} pontos e ocupa o {pos}º lugar.')],
        'torcedor': [('Começou do jeito que a gente gosta?', '{pos}º lugar e {pts} pontos. A caminhada só começou!'),
                     ('É só o começo, {apelido}!', '{restam} rodadas pela frente. Paciência e apoio.'),
                     ('A temporada pegou no tranco', 'Ainda é cedo para conclusões, mas dá para sonhar.')],
    },
    'inicio_estreia': {
        'sensacionalista': [('A TEMPORADA COMEÇOU PRA VALER!', 'O {nos} já entrou em campo pela {liga}. A torcida quer mais!'),
                            ('BOLA ROLANDO!', 'Primeiras rodadas da {liga} e o {nos} começa a mostrar a cara de {rot}.'),
                            ('ESTREIA DE GALA?', 'O {nos} tem {pts} ponto(s) na largada. É só o começo!')],
        'analítico': [('Primeiras rodadas: cedo para tabela, hora de observar', 'Com {rodada} jogo(s), a classificação diz pouco; o desempenho diz mais.'),
                      ('O {nos} na largada da {liga}', 'Ritmo, encaixe dos reforços e intensidade são as perguntas das primeiras rodadas.'),
                      ('Começo de temporada', '{pts} ponto(s) em {rodada} jogo(s): amostra pequena demais para conclusões.')],
        'torcedor': [('Que saudade de jogo oficial!', 'A {liga} começou e o {nos} está em campo. Bora, {apelido}!'),
                     ('O sonho de {rot} começou', 'Primeiro passo dado. Faltam {restam} rodadas!'),
                     ('Começou!', 'É só o começo, mas a arquibancada já canta alto.')],
    },
    'inicio_lider': {
        'sensacionalista': [('O {nos} DISPAROU NA FRENTE!', 'Líder da {liga} com {pts} pontos. Os rivais já sentiram o cheiro!'),
                            ('LÍDER NA LARGADA!', '{rodada} rodadas, {pts} pontos e a ponta da tabela. Começo arrasador!')],
        'analítico': [('{nos} lidera após {rodada} rodadas', 'Vantagem de {vantagem} ponto(s) para o {vice}; o desafio é sustentar o ritmo.'),
                      ('Liderança precoce', 'Bom início não ganha campeonato, mas dá margem de erro: {vantagem} ponto(s).')],
        'torcedor': [('OLHA A TABELA!', 'O {nos} está lá em cima, onde é o lugar dele!'),
                     ('Líder! Que comecinho!', '{pts} pontos em {rodada} jogos. Que siga assim!')],
    },
    'inicio_rebaixamento': {
        'sensacionalista': [('ALERTA LIGADO JÁ NO COMEÇO!', '{pos}º lugar depois de {rodada} rodadas. Ninguém esperava isso!'),
                            ('LARGADA DESASTROSA!', 'Só {pts} pontos e o {nos} lá embaixo. Tem algo muito errado!')],
        'analítico': [('Início abaixo do esperado', '{pts} pontos em {rodada} jogos: o {nos} precisa reagir antes que a tabela pese.'),
                      ('Sinal amarelo no {nos}', 'O {pos}º lugar ainda é reversível, mas o padrão preocupa.')],
        'torcedor': [('Calma, mas não muita', 'Começo ruim, {restam} rodadas para virar. Precisamos reagir já.'),
                     ('Acorda, {apelido}!', '{pos}º lugar não combina com essa camisa.')],
    },
    'meio': {
        'sensacionalista': [('METADE DO CAMINHO!', '{rodada} rodadas jogadas e o {nos} é {pos}º. A hora da verdade se aproxima!'),
                            ('O {nos} NO ESPELHO!', '{pts} pontos na metade da {liga}. Dá para cumprir {meta}?'),
                            ('VIRADA DE TURNO!', 'O campeonato muda de cara agora, e o {nos} precisa mudar junto!')],
        'analítico': [('Balanço do turno: o {nos} em números', '{pos}º lugar, {pts} pontos em {rodada} jogos. Faltam {restam} rodadas.'),
                      ('Meio de temporada: onde o {nos} está', 'A meta é {meta}; o desempenho até aqui sustenta essa ambição?'),
                      ('{rodada} de {total}: o retrato do turno', 'A amostra já é grande o bastante para tirar conclusões.')],
        'torcedor': [('Segundo turno, nova chance', '{pos}º lugar e muita fé. Ainda dá, {apelido}!'),
                     ('Metade da caminhada', 'Faltam {restam} rodadas. É hora de cada um dar um pouco mais.'),
                     ('O turno acabou, a paixão não', '{pts} pontos até aqui. Vamos buscar o resto!')],
    },
    'meio_lider': {
        'sensacionalista': [('O {nos} É O TIME A SER BATIDO!', 'Líder na metade da {liga}, {vantagem} ponto(s) à frente do {vice}!'),
                            ('CAMPEÃO DO TURNO?', 'O {nos} chega à metade da competição na ponta. Os rivais tremem!')],
        'analítico': [('Liderança consolidada na metade do campeonato', '{pts} pontos e {vantagem} de vantagem sobre o {vice}.'),
                      ('O líder na virada de turno', 'Historicamente, quem lidera nesta altura chega muito forte na reta final.')],
        'torcedor': [('LÍDER NA METADE! 🔥', 'Ninguém segura o {nos}! {vantagem} ponto(s) de folga.'),
                     ('Lá do alto a vista é linda', 'Turno fechado na liderança. Agora é manter o pé no acelerador.')],
    },
    'meio_titulo': {
        'sensacionalista': [('A CAÇADA AO {lider_up} COMEÇOU!', 'O {nos} está a {dif_lider} ponto(s) do líder. Dá para sonhar!'),
                            ('BRIGA DE GIGANTES!', '{dif_lider} ponto(s) separam o {nos} da liderança da {liga}!')],
        'analítico': [('Na cola do líder', 'A diferença para o {lider} é de {dif_lider} ponto(s), com {restam} rodadas pela frente.'),
                      ('Corrida pelo título está aberta', '{pos}º lugar e {dif_lider} ponto(s) atrás do {lider}: tudo em jogo.')],
        'torcedor': [('Dá para alcançar!', '{dif_lider} ponto(s) para o {lider}. Segundo turno é nosso!'),
                     ('O título está ali', 'Encosta, {apelido}! {dif_lider} ponto(s) não são nada.')],
    },
    'meio_vaga': {
        'sensacionalista': [('O {nos} NA BRIGA PELA VAGA!', 'Meio da tabela não serve: a zona continental está a um passo!'),
                            ('VAGA OU VEXAME?', 'O {nos} chega à metade do campeonato em {pos}º. Decide agora!')],
        'analítico': [('A disputa pela vaga continental', '{pos}º lugar com {pts} pontos; a briga é ponto a ponto.'),
                      ('Meta continental em aberto', 'O segundo turno vai definir se o {nos} cumpre {meta}.')],
        'torcedor': [('Bora buscar essa vaga!', '{pos}º lugar e muita coisa em jogo. Ninguém desiste!'),
                     ('Continente nos espera', 'Segundo turno de raça para garantir a vaga.')],
    },
    'meio_meio_tabela': {
        'sensacionalista': [('O {nos} ESTÁ SEM RUMO?', '{pos}º lugar na metade da {liga}: nem céu, nem inferno, só frustração!'),
                            ('TEMPORADA MORNA DEMAIS!', 'O {nos} ocupa o {pos}º lugar e a torcida exige reação!')],
        'analítico': [('Temporada de meio de tabela', '{pos}º lugar e {pts} pontos: abaixo do potencial do elenco.'),
                      ('O que falta ao {nos}?', 'A distância para a zona continental cresce rodada a rodada.')],
        'torcedor': [('Cadê o {nos} de verdade?', '{pos}º lugar não é o nosso lugar.'),
                     ('Segundo turno precisa ser outro', 'Ainda há {restam} rodadas para salvar a temporada.')],
    },
    'meio_rebaixamento': {
        'sensacionalista': [('SOS {nos_up}!', 'Metade do campeonato e o fantasma do rebaixamento ronda o clube!'),
                            ('PERIGO REAL!', '{pos}º lugar com {pts} pontos. A zona está logo ali!')],
        'analítico': [('Briga contra o rebaixamento', 'O {nos} precisa de uma reação imediata: {pts} pontos em {rodada} jogos.'),
                      ('O alerta máximo no {nos}', 'O desempenho no segundo turno vai definir a temporada.')],
        'torcedor': [('Agora é união', 'Ninguém abandona o {nos} na hora difícil.'),
                     ('Vamos sair dessa juntos', '{restam} rodadas para mostrar o tamanho desta camisa.')],
    },
    'reta': {
        'sensacionalista': [('RETA FINAL: AGORA É PRA VALER!', 'Faltam {restam} rodadas e cada ponto vale ouro para o {nos}!'),
                            ('CONTAGEM REGRESSIVA!', '{restam} jogos para decidir a temporada do {nos}!'),
                            ('HORA DA VERDADE!', 'A {liga} entra na reta final e não tem mais desculpa!')],
        'analítico': [('Reta final: o cenário do {nos}', '{pos}º lugar com {pts} pontos; restam {restam} rodadas.'),
                      ('Matemática da reta final', 'Com {restam} jogos pela frente, o {nos} depende de regularidade.'),
                      ('As últimas {restam} rodadas', 'O calendário apertado pede gestão de elenco e frieza.')],
        'torcedor': [('Agora é tudo ou nada!', '{restam} finais pela frente. A arquibancada vai empurrar!'),
                     ('Reta final, coração na boca', 'Cada jogo é uma decisão. Bora, {apelido}!')],
    },
    'reta_lider': {
        'sensacionalista': [('A TAÇA ESTÁ PERTO!', 'O {nos} lidera com {vantagem} ponto(s) de vantagem e {restam} rodadas para o fim!'),
                            ('NÃO PODE TREMER AGORA!', 'Líder na reta final: o {vice} respira no cangote!')],
        'analítico': [('O líder na reta final', 'Vantagem de {vantagem} ponto(s) sobre o {vice}, com {restam} rodadas restantes.'),
                      ('Liderança à prova', 'Faltam {restam} jogos: administrar a vantagem é a tarefa do {nos}.')],
        'torcedor': [('FALTA POUCO! 🏆', '{restam} rodadas para a glória. Ninguém solta a mão de ninguém!'),
                     ('Já dá para sentir o cheiro', 'Líder com {vantagem} ponto(s) de folga. Foco total!')],
    },
    'reta_titulo': {
        'sensacionalista': [('PERSEGUIÇÃO ATÉ O FIM!', 'O {nos} está a {dif_lider} ponto(s) do {lider} com {restam} rodadas! Vai virar?'),
                            ('O {lider_up} QUE SE CUIDE!', '{dif_lider} ponto(s) de diferença e a reta final pegando fogo!')],
        'analítico': [('Ainda dá para alcançar o líder?', '{dif_lider} ponto(s) atrás do {lider}, com {restam} rodadas em disputa.'),
                      ('A matemática do título', 'O {nos} precisa vencer e torcer: {dif_lider} ponto(s) de diferença.')],
        'torcedor': [('ACREDITA, {apelido_up}!', '{dif_lider} ponto(s) para o {lider}. Vamos até o fim!'),
                     ('Ninguém desiste!', 'Restam {restam} rodadas e o título ainda é possível.')],
    },
    'reta_vaga': {
        'sensacionalista': [('VAGA NA BACIA DAS ALMAS!', 'O {nos} briga ponto a ponto pela zona continental na reta final!'),
                            ('NÃO PODE FICAR DE FORA!', 'Ficar sem vaga seria um vexame para o {nos}!')],
        'analítico': [('Reta final pela vaga continental', '{pos}º lugar, {pts} pontos, {restam} rodadas restantes.'),
                      ('Vaga em disputa', 'Cada rodada redesenha a briga pela classificação continental.')],
        'torcedor': [('A vaga é nossa!', '{restam} jogos para carimbar o passaporte continental.'),
                     ('Bora garantir!', 'Reta final de raça e coração. Vaga é obrigação!')],
    },
    'reta_meio_tabela': {
        'sensacionalista': [('TEMPORADA JOGADA FORA?', 'O {nos} chega à reta final em {pos}º, sem brigar por nada!'),
                            ('FIM MELANCÓLICO À VISTA!', 'Nem vaga, nem título: o {nos} só cumpre tabela!')],
        'analítico': [('Reta final sem grandes objetivos', 'O {pos}º lugar indica uma temporada abaixo do planejado.'),
                      ('Hora de planejar a próxima', 'Com {restam} rodadas, o {nos} pode testar jovens e soluções.')],
        'torcedor': [('Honra a camisa até o fim', 'Mesmo sem briga por título, o {nos} tem que jogar com orgulho.'),
                     ('Já pensando em {rot}?', 'Que a reta final sirva de lição para a próxima.')],
    },
    'reta_rebaixamento': {
        'sensacionalista': [('DESESPERO!', 'O {nos} entra na reta final ameaçado de rebaixamento! {restam} rodadas para se salvar!'),
                            ('O ABISMO ESTÁ PERTO!', 'Só {dif_z} ponto(s) acima da zona. Tremendo!')],
        'analítico': [('A luta contra o rebaixamento', 'O {nos} tem {pts} pontos e precisa de resultados nas {restam} rodadas finais.'),
                      ('Matemática da permanência', 'A distância para a zona é de {dif_z} ponto(s).')],
        'torcedor': [('Ninguém abandona!', '{restam} finais para salvar o {nos}. Estádio lotado!'),
                     ('É hora de lutar', 'Vamos juntos até o último minuto da última rodada.')],
    },
    'fim': {
        'sensacionalista': [('FIM DE TEMPORADA!', 'O {nos} termina a {liga} em {pos}º lugar. Hora do balanço!'),
                            ('CORTINAS FECHADAS!', '{pts} pontos e o {pos}º lugar: o veredito da temporada {rot}.')],
        'analítico': [('O balanço da temporada {rot}', '{nos} encerra a {liga} em {pos}º, com {pts} pontos.'),
                      ('Temporada encerrada: o que fica', '{pos}º lugar, {pts} pontos e lições para o próximo ciclo.')],
        'torcedor': [('Obrigado pela temporada', '{pos}º lugar. Ano que vem tem mais, {apelido}!'),
                     ('Acabou, e agora?', 'A torcida já pensa na próxima temporada.')],
    },
    'fim_campeao': {
        'sensacionalista': [('O REI DA {liga_up}!', 'O {nos} fecha a temporada como campeão, com {pts} pontos!'),
                            ('TEMPORADA PARA A HISTÓRIA!', 'Campeão da {liga}! O {nos} não deu chance a ninguém!')],
        'analítico': [('Campanha de campeão', '{pts} pontos: os números de uma temporada vitoriosa na {liga}.'),
                      ('Como o {nos} conquistou a {liga}', 'Regularidade e elenco: a receita do título.')],
        'torcedor': [('CAMPEÃO! 🏆', 'A temporada {rot} é nossa! Obrigado, {apelido}!'),
                     ('Ninguém tira esse título da gente', '{pts} pontos de pura paixão.')],
    },
    'fim_rebaixado': {
        'sensacionalista': [('TRAGÉDIA!', 'O {nos} é rebaixado. A temporada {rot} vai ficar marcada para sempre!'),
                            ('NOITE MAIS ESCURA DA HISTÓRIA!', 'Rebaixamento confirmado. Quem vai pagar a conta?')],
        'analítico': [('O rebaixamento do {nos}', '{pts} pontos e o {pos}º lugar: os erros de uma temporada desastrosa.'),
                      ('Anatomia de uma queda', 'O planejamento falhou em várias frentes.')],
        'torcedor': [('Dói, mas a gente volta', 'O {nos} é maior que qualquer rebaixamento.'),
                     ('Nunca vamos te abandonar', 'Na série que for, a torcida estará lá.')],
    },
    'fim_vaga': {
        'sensacionalista': [('VAGA GARANTIDA!', 'O {nos} termina em {pos}º e carimba o passaporte continental!'),
                            ('MISSÃO CUMPRIDA (OU QUASE)!', '{pos}º lugar: vaga sim, título não.')],
        'analítico': [('Vaga continental assegurada', 'O {pos}º lugar com {pts} pontos garante o {nos} no torneio continental.'),
                      ('Temporada sólida', 'O {nos} cumpre o mínimo e mira mais alto em {rot}.')],
        'torcedor': [('Ano que vem tem noite continental!', '{pos}º lugar e vaga garantida.'),
                     ('Bom, mas queremos mais', 'Vaga conquistada. Próximo passo: o título.')],
    },
}
# meta da diretoria em risco: chamadas próprias (entram junto com a fase)
MAN_META = {
    'sensacionalista': [('A DIRETORIA ESTÁ DE OLHO!', 'O {nos} é {pos}º e a meta era {meta}. O cargo do técnico balança?'),
                        ('META AMEAÇADA!', '{meta}? Com o {pos}º lugar, a conta não fecha!')],
    'analítico': [('Meta da diretoria em risco', 'O objetivo era {meta}; hoje o {nos} é {pos}º, faltando {restam} rodadas.'),
                  ('Desempenho abaixo do planejado', 'A distância entre o {pos}º lugar e a meta pesa na avaliação do trabalho.')],
    'torcedor': [('Cadê a meta?', 'Prometeram {meta}. Estamos em {pos}º.'),
                 ('A paciência tem limite', 'A torcida cobra o que foi prometido no começo da temporada.')],
}


def _campos_jornal(ft):
    c = dict(ft['campos'])
    for k in ('lider', 'nos', 'liga', 'apelido'):
        if k in c:
            c[k + '_up'] = str(c[k]).upper()
    return c


def fato(car, hoje):
    """O fato 'fase' para as capas (midia.fatos). Peso sobe com a temperatura."""
    import fase_temporada
    ft = fase_temporada.calcular(car, hoje)
    peso = {1: 1.4, 2: 1.8, 3: 2.4, 4: 3.4, 5: 4.4}[ft['temperatura']]
    if ft['situacao'] == 'estreia':
        peso = 3.0
    out = [{'tipo': 'fase', 'sub': _chave_sit(ft), 'peso': peso, 'ft': ft}]
    if ft['meta_abaixo'] and ft['fase'] in ('meio', 'reta'):
        out.append({'tipo': 'fase', 'sub': 'meta', 'peso': peso * 0.8, 'ft': ft})
    return out


def manchete(f, tom, rnd):
    ft = f['ft']
    c = _campos_jornal(ft)
    if f['sub'] == 'meta':
        bancos = [MAN_META]
    else:
        bancos = [MAN.get(_chave_sit(ft)), MAN.get(ft['fase'])]
    for b in bancos:
        if not b:
            continue
        cands = [(m, l) for m, l in b[tom] if _ok(m, c) and _ok(l, c)]
        if cands:
            m, l = rnd.choice(cands)
            return m.format(**c), l.format(**c)
    return f'Temporada {c["rot"]}: {ft["rotulo"]}', f'O momento do {c["nos"]} na {c["liga"]}.'


def texto(f):
    """Parágrafo de abertura da capa (jornal_extra.texto)."""
    ft = f['ft']
    c = ft['campos']
    if 'rodada' not in c:
        return (f'A temporada {c["rot"]} do {c["nos"]} está começando.'
                + (f' A meta da diretoria: {c["meta"]}.' if c.get('meta') else '') + ' Os amistosos dão o ritmo.')
    txt = (f'Depois de {c["rodada"]} das {c["total"]} rodadas da {c["liga"]}, o {c["nos"]} é {c["pos"]}º com {c["pts"]} pontos'
           + (f', {c["vantagem"]} à frente do {c["vice"]}' if 'vantagem' in c else f', a {c["dif_lider"]} do líder {c["lider"]}' if 'lider' in c else '')
           + '.')
    if c.get('restam'):
        txt += f' Faltam {c["restam"]} rodadas.'
    if c.get('meta'):
        txt += f' A meta da diretoria é {c["meta"]}.'
    return txt


# falas do programa dos jornais (midia.programa: Carlão, Helena, Beto)
FALA_PROG = {
    'carlao': {
        'pre': ['Pré-temporada é onde se constrói o campeonato. Quem relaxar agora paga em maio.',
                'Quero ver suor nos treinos. Temporada boa começa no primeiro dia de pré.'],
        'inicio': ['Começo de campeonato não ganha título, mas perde. Não pode dar bobeira.',
                   'Ainda é cedo? Pode ser. Mas ponto perdido agora faz falta lá na frente.'],
        'meio': ['Agora não tem mais "é cedo". O time já mostrou quem é.',
                 'Virada de turno é hora de olhar no espelho e cobrar quem não está rendendo.'],
        'reta': ['Reta final é para quem tem coragem. Quem tremer, fica pelo caminho.',
                 'Agora é jogo de homem! Cada dividida vale um campeonato.'],
        'fim': ['Temporada acabou, mas a cobrança não. Tem que fazer a lista de quem fica e quem sai.',
                'Hora do balanço: quem honrou a camisa e quem só passeou.'],
    },
    'helena': {
        'pre': ['Amistoso serve para testar funções. O placar importa muito pouco agora.',
                'Vou observar o encaixe dos reforços no sistema. É a pergunta da pré-temporada.'],
        'inicio': ['A amostra ainda é pequena; tendência só se confirma depois de umas dez rodadas.',
                   'Os primeiros jogos mostram mais o padrão de jogo do que a posição na tabela.'],
        'meio': ['Na metade do campeonato a tabela já é um bom retrato do nível de cada time.',
                 'O desempenho do primeiro turno costuma se repetir. Mudar exige ajuste real, não só discurso.'],
        'reta': ['Na reta final, gestão de elenco pesa tanto quanto tática. Cansaço decide jogo.',
                 'A matemática é simples: vencer em casa e não perder os confrontos diretos.'],
        'fim': ['O balanço precisa separar o que foi desempenho e o que foi circunstância.',
                'Para a próxima temporada, os números indicam onde o elenco precisa de reforço.'],
    },
    'beto': {
        'pre': ['No CT, a comissão técnica está empolgada com a intensidade dos treinos.',
                'A diretoria ainda trabalha no mercado. Pode vir novidade.'],
        'inicio': ['Internamente, o grupo está confiante. O clima no CT é leve.',
                   'O técnico pediu calma nos bastidores: o campeonato é longo.'],
        'meio': ['A diretoria fez uma reunião de avaliação do turno. Saiu todo mundo calado.',
                 'No CT, o assunto é a tabela. Todo mundo faz conta.'],
        'reta': ['O clima no CT mudou: treino fechado, concentração máxima.',
                 'Apurei que a diretoria prometeu premiação extra se a meta for cumprida.'],
        'fim': ['Já tem reunião marcada para planejar a próxima temporada.',
                'Os bastidores fervem: tem jogador que não fica, pode anotar.'],
    },
}


def fala_programa(pessoa, f, rnd):
    banco = FALA_PROG.get(pessoa, FALA_PROG['beto'])
    return rnd.choice(banco[f['ft']['fase']])


# =============================================================================================== BOLA NA MESA
# FALAS[chave][pessoa] = [textos]; a chave mais específica (fase_situação) é tentada antes da fase
FALAS = {
    'pre': {
        'rogerio': ['Temporada {rot} batendo na porta. O {nos} chega pronto para buscar {meta}?',
                    'Começa a pré-temporada! Bancada, o que esperar do {nos} em {rot}?',
                    'Fim das férias, começo da cobrança. O {nos} vai brigar pelo quê em {rot}?'],
        'carlao': ['Eu quero ver intensidade! Pré-temporada é onde se ganha o campeonato.',
                   'Meta é {meta}? Então tem que treinar como quem quer isso desde o primeiro dia.',
                   'Já vi muito time ganhar amistoso e perder o campeonato. Quero atitude, não festa.'],
        'helena': ['Amistoso é laboratório: vou olhar compactação e o encaixe dos reforços, não o placar.',
                   'O desafio do {nos} é manter a base e encaixar quem chegou sem perder a identidade.',
                   'Os primeiros jogos oficiais vão dizer mais do que qualquer amistoso.'],
        'beto': ['No CT o clima é de recomeço. O técnico fez um discurso forte na reapresentação.',
                 'A diretoria ainda está no mercado. Pode chegar reforço até o fechamento da janela.',
                 'Os jogadores voltaram das férias mais leves. Teve até brincadeira no treino de hoje.'],
        'toninho': ['Pré-temporada é igual dieta de segunda-feira: todo mundo promete, quero ver cumprir!',
                    'Já tem torcedor fazendo faixa de campeão. Calma, gente, nem começou!',
                    'Eu na pré-temporada era o primeiro no restaurante e o último no treino. Por isso virei comentarista!'],
    },
    'inicio': {
        'rogerio': ['{rodada} rodadas jogadas e o {nos} é {pos}º com {pts} pontos. Já dá para tirar conclusão?',
                    'O campeonato está começando. Bancada, o {nos} começou bem ou mal?'],
        'carlao': ['Ainda é cedo, mas ponto perdido agora faz falta em maio. Não pode relaxar.',
                   'Gostei de algumas coisas, mas falta pegada. Começo de campeonato é para impor respeito.'],
        'helena': ['A amostra é pequena: {rodada} jogos. Prefiro olhar o padrão de jogo, que está se formando.',
                   'Os números de {rodada} rodadas indicam tendência, não sentença.'],
        'beto': ['Internamente, o técnico pediu paciência. O grupo entende que o campeonato é longo.',
                 'Apurei que a diretoria está satisfeita com o começo, mas quer mais.'],
        'toninho': ['Torcedor já fez a conta e acha que é campeão com {pts} pontos. Calma que tem muita água para rolar!',
                    'Começo de campeonato é igual primeiro encontro: todo mundo parece perfeito!'],
    },
    'inicio_estreia': {
        'rogerio': ['A {liga} começou! O {nos} já entrou em campo pela temporada {rot}. O que deu para ver?',
                    'Primeiras rodadas da temporada. Bancada, que cara tem o {nos} de {rot}?',
                    'Bola rolando na {liga}! Ainda é cedo para olhar a tabela, mas o que o {nos} mostrou?'],
        'carlao': ['Começo de temporada é para impor respeito. Quero ver o time entrando com fome desde o primeiro minuto.',
                   'Gostei da atitude, mas é só o começo. Ninguém ganha campeonato em agosto.',
                   'Primeira rodada é igual primeiro dia de trabalho: tem que chegar mostrando serviço.'],
        'helena': ['Com {rodada} jogo(s), a tabela não diz nada. O que eu observo é o encaixe dos reforços e a intensidade.',
                   'Começo de temporada é ritmo de jogo: os times ainda estão ajustando a parte física.',
                   'Prefiro olhar o padrão de jogo: a saída de bola e a pressão pós-perda já dão pistas do que vem por aí.'],
        'beto': ['No CT, o clima é de começo de ano: todo mundo animado e o técnico pedindo pé no chão.',
                 'Apurei que a comissão técnica ainda está definindo o time ideal. Vai ter rodízio nas primeiras rodadas.',
                 'Os reforços estão se adaptando rápido. O grupo recebeu bem quem chegou.'],
        'toninho': ['Torcedor já está fazendo conta de título com {rodada} rodada(s)! Calma, gente, nem esquentou a chuteira!',
                    'Começo de campeonato é igual primeiro encontro: todo mundo parece perfeito!',
                    'Eu já vi time ganhar a estreia e brigar para não cair. E o contrário também. Ninguém sabe de nada ainda!'],
    },
    'inicio_lider': {
        'carlao': ['Líder na largada! Gostei. Mas tem que manter a fome, senão vira fogo de palha.',
                   'Time grande começa assim: impondo respeito. Agora não pode tirar o pé.'],
        'helena': ['Liderança com {vantagem} ponto(s) de vantagem é bom sinal, mas o desempenho precisa sustentar.',
                   'O {nos} lidera com consistência; o desafio é manter o nível quando o calendário apertar.'],
        'toninho': ['O {vice} já está olhando a tabela de cabeça para baixo para se sentir líder!',
                    'Já tem torcedor encomendando faixa. Vai com calma, gente!'],
    },
    'inicio_rebaixamento': {
        'carlao': ['{pos}º lugar? Inaceitável para esse elenco! Alguém tem que dar um murro na mesa.',
                   'Começo assim derruba técnico. Pode anotar o que estou falando.'],
        'helena': ['O início ruim tem causa: o time ainda não encontrou o encaixe. Dá tempo, mas precisa de ajuste já.',
                   'Com {restam} rodadas pela frente, o problema ainda é corrigível. Mas o padrão preocupa.'],
        'toninho': ['O {nos} começou o campeonato de ré! Alguém avisa que o carro tem marcha para a frente!',
                    'A torcida já está consultando a tabela da divisão de baixo. Brincadeira... ou não!'],
    },
    'meio': {
        'rogerio': ['Metade do campeonato! O {nos} é {pos}º com {pts} pontos. Hora do balanço do turno.',
                    'Virada de turno: {rodada} rodadas, {restam} pela frente. O {nos} está onde deveria?'],
        'carlao': ['Agora acabou o "é cedo". O time já mostrou quem é, e eu não estou totalmente satisfeito.',
                   'Segundo turno é outro campeonato. Quem não acordou no primeiro tem que acordar agora.'],
        'helena': ['Na metade, a tabela já é um retrato fiel. {pts} pontos em {rodada} jogos dizem muito sobre o nível.',
                   'O segundo turno costuma repetir o padrão do primeiro. Para mudar, precisa de ajuste real.'],
        'beto': ['A diretoria fez reunião de balanço do turno. Teve cobrança, sim.',
                 'No CT, o técnico mostrou os números do turno para o elenco. Clima sério.'],
        'toninho': ['Turno acabou e eu já tenho meu time de "decepções do turno". Mas não vou falar nomes... ainda!',
                    'O campeonato está igual novela: na metade, ninguém sabe quem casa no fim!'],
    },
    'meio_lider': {
        'carlao': ['Líder na metade! Agora é manter a pegada. Campeão de turno não ganha taça.',
                   'Gostei da regularidade. Mas o {vice} está a {vantagem} ponto(s). Não dá para dormir.'],
        'helena': ['A liderança com {vantagem} ponto(s) de folga mostra consistência; o risco é o desgaste físico.',
                   'Historicamente, quem lidera na virada de turno chega muito forte. Mas não é garantia.'],
        'beto': ['No CT ninguém fala em título. Ordem do técnico: um jogo de cada vez.'],
        'toninho': ['O {vice} está tão atrás que já pediu para jogar o returno com dois a mais!',
                    'Torcida do {nos} já está ensaiando o grito de campeão. Calma que ainda tem metade!'],
    },
    'meio_titulo': {
        'carlao': ['{dif_lider} ponto(s) para o {lider}? Isso não é nada! Dá para buscar com raça.',
                   'Briga de título se ganha nos confrontos diretos. É lá que eu quero ver o {nos}.'],
        'helena': ['A diferença de {dif_lider} ponto(s) é pequena para {restam} rodadas. O {nos} depende de si.',
                   'O {nos} produz como candidato ao título. A questão é transformar desempenho em pontos.'],
        'toninho': ['O {lider} já está olhando pelo retrovisor! O {nos} vem chegando com farol alto!',
                    'Tem torcedor do {lider} que não dorme mais. E faz bem!'],
    },
    'meio_vaga': {
        'carlao': ['Vaga continental é obrigação para esse clube. Não quero ouvir desculpa.',
                   'Meio da tabela não serve. Tem que entrar na zona de classificação já.'],
        'helena': ['A briga pela vaga é ponto a ponto. O segundo turno vai premiar regularidade.'],
        'toninho': ['O {nos} está igual turista na fronteira: quase entrando, mas sem passaporte!'],
    },
    'meio_meio_tabela': {
        'carlao': ['{pos}º lugar? Para esse elenco, isso é fracasso! Não dá para passar pano.',
                   'Temporada morna assim me tira do sério. Cadê a ambição?'],
        'helena': ['O {nos} está abaixo do potencial do elenco. O problema é mais de padrão do que de peças.'],
        'toninho': ['O {nos} está no meio da tabela igual móvel na sala: ninguém nota, mas está lá!',
                    'Nem sobe, nem desce. O {nos} virou o time do "tanto faz"!'],
    },
    'meio_rebaixamento': {
        'carlao': ['Isso é crise! Tem que ter reunião, cobrança, alguém tem que assumir a responsabilidade.',
                   'Time desse tamanho brigando lá embaixo? Vergonha!'],
        'helena': ['A situação é grave, mas reversível: com {restam} rodadas, uma sequência muda tudo.'],
        'beto': ['Apurei que a diretoria discute mudanças. O clima no CT está pesadíssimo.'],
        'toninho': ['O {nos} está tão lá embaixo que quando olha para cima vê o meio da tabela!',
                    'A torcida já está estudando o regulamento da divisão de baixo. Ninguém merece!'],
    },
    'reta': {
        'rogerio': ['Reta final! Faltam {restam} rodadas e o {nos} é {pos}º com {pts} pontos. É agora ou nunca?',
                    'Entramos na reta decisiva: {restam} jogos para definir a temporada {rot}.'],
        'carlao': ['Reta final é para quem tem coragem. Quem tremer fica para trás!',
                   'Agora é jogo de homem! Cada dividida vale um campeonato.'],
        'helena': ['Na reta final, gestão de elenco pesa tanto quanto tática. O cansaço decide jogos.',
                   'A matemática é cruel: com {restam} rodadas, o {nos} não pode mais desperdiçar pontos.'],
        'beto': ['O clima no CT mudou: treinos fechados, concentração máxima.',
                 'Apurei que a diretoria prometeu premiação extra pela meta.'],
        'toninho': ['Reta final é quando o torcedor começa a rezar até para santo que não conhece!',
                    'Nessa reta final eu já vi time que precisava de um ponto e perdeu para o lanterna. Cuidado!'],
    },
    'reta_lider': {
        'carlao': ['Faltam {restam} rodadas e o {nos} na frente. Agora é não tremer. Taça não se ganha antes!',
                   '{vantagem} ponto(s) de vantagem. Tem que matar o campeonato logo!'],
        'helena': ['Com {vantagem} ponto(s) de vantagem e {restam} rodadas, o {nos} depende só de si.',
                   'A tarefa agora é administrar: rodar o elenco sem perder o ritmo.'],
        'beto': ['No CT, ninguém fala a palavra "título". Superstição levada a sério.'],
        'toninho': ['O {vice} está rezando para o {nos} tropeçar. Pode rezar, que não vai adiantar!',
                    'Já tem torcedor guardando a garganta para o grito de campeão!'],
    },
    'reta_titulo': {
        'carlao': ['{dif_lider} ponto(s) para o {lider}! Dá para virar, mas tem que ganhar tudo!',
                   'Agora é final atrás de final. Não pode perder nem par ou ímpar!'],
        'helena': ['O {nos} precisa vencer e torcer: com {restam} rodadas, {dif_lider} ponto(s) é diferença grande, mas não impossível.',
                   'A pressão está no {lider}. Às vezes, quem persegue joga mais solto.'],
        'toninho': ['O {lider} está com mais medo do {nos} do que de assombração!',
                    'Se o {lider} tropeçar, eu vou pessoalmente comemorar na porta do estádio!'],
    },
    'reta_vaga': {
        'carlao': ['Vaga continental é o mínimo! Ficar de fora seria vexame.',
                   'Agora é decisão toda rodada. Quero ver quem tem coragem.'],
        'helena': ['A briga pela vaga está apertadíssima; saldo de gols pode decidir.'],
        'toninho': ['O {nos} está brigando pela vaga igual fila de banco: devagar, mas ninguém sai!'],
    },
    'reta_meio_tabela': {
        'carlao': ['Temporada perdida. Agora é ter dignidade e terminar com a cabeça erguida.',
                   'Quero ver quem honra a camisa mesmo sem nada em jogo. É aí que se conhece o caráter.'],
        'helena': ['Sem grandes objetivos, a reta final é a hora de testar jovens e preparar a próxima temporada.'],
        'toninho': ['O {nos} está cumprindo tabela igual funcionário em véspera de feriado!'],
    },
    'reta_rebaixamento': {
        'carlao': ['É guerra! Cada jogo é uma final. Quem não estiver disposto a morrer em campo, que fique no banco!',
                   'Só {dif_z} ponto(s) acima da zona. Isso é desespero!'],
        'helena': ['A distância de {dif_z} ponto(s) para a zona exige pontuar em casa e nos confrontos diretos.',
                   'O {nos} precisa de frieza: desespero gera erro, e erro agora custa caro.'],
        'beto': ['Apurei que o elenco vai concentrar a semana inteira. Clima de guerra.'],
        'toninho': ['A torcida do {nos} está roendo unha até do pé!',
                    'Nunca vi o {nos} tão perto do abismo. Segura o coração, torcedor!'],
    },
    'fim': {
        'rogerio': ['Fim de temporada! O {nos} termina em {pos}º com {pts} pontos. Hora do balanço da {rot}.',
                    'A temporada {rot} acabou. Bancada, que nota vocês dão para o {nos}?'],
        'carlao': ['Agora é hora de fazer a lista: quem fica, quem sai, quem precisa melhorar.',
                   'Temporada acabou, mas a cobrança não. Tem que planejar a próxima desde já.'],
        'helena': ['O balanço precisa separar desempenho e circunstância. Os números indicam onde reforçar.',
                   'Para a próxima temporada, o {nos} precisa resolver o que falhou com mais frequência.'],
        'beto': ['Já tem reunião de planejamento marcada. A diretoria quer reforços cedo.',
                 'Os bastidores fervem: tem jogador que não fica para a próxima, pode anotar.'],
        'toninho': ['Fim de temporada é igual fim de namoro: um chora, outro comemora e todo mundo promete que vai ser diferente!',
                    'Agora é férias. Eu já estou com saudade de falar mal do {nos}!'],
    },
    'fim_campeao': {
        'rogerio': ['É CAMPEÃO! O {nos} fecha a {liga} na ponta com {pts} pontos. Que temporada!'],
        'carlao': ['Esse é o {nos} que eu gosto de ver! Campeão com raça e com futebol.',
                   'Mereceu! Foi o time mais regular do campeonato.'],
        'helena': ['Os números confirmam: {pts} pontos, a campanha mais consistente da {liga}.'],
        'beto': ['A festa no CT foi até de madrugada. A diretoria já fala em renovar com a base.'],
        'toninho': ['Os rivais vão ter que aguentar a zoeira até a próxima temporada! Não tem jeito!',
                    'Eu sempre disse que esse time seria campeão. Está gravado... em algum lugar!'],
    },
    'fim_rebaixado': {
        'rogerio': ['Noite triste. O {nos} está rebaixado. O que deu errado na temporada {rot}?'],
        'carlao': ['Vergonha! Isso tem culpado, e não é só um. Tem que limpar o vestiário.',
                   'Rebaixamento é cicatriz que não sai. Quem estava aqui vai carregar isso.'],
        'helena': ['Não foi um jogo: foi uma temporada de erros acumulados, dentro e fora de campo.'],
        'beto': ['A diretoria já discute reformulação total. O clima é de luto no CT.'],
        'toninho': ['Hoje não tem zoeira. Até eu respeito a dor do torcedor.',
                    'Dói ver um clube desse tamanho cair. A volta tem que ser imediata.'],
    },
    'fim_vaga': {
        'carlao': ['Vaga garantida, mas eu quero mais. Esse clube nasceu para ganhar.'],
        'helena': ['Temporada sólida. O desafio agora é dar o salto de qualidade para brigar pelo título.'],
        'toninho': ['O {nos} garantiu a vaga. Agora é torcer para o sorteio não colocar o {nos} no grupo da morte!'],
    },
}
# temperatura alta: falas a mais (entram na pauta quando a temperatura >= 4)
QUENTE = {
    'carlao': ['Não tem mais jogo fácil! Quem não entender isso, que peça para sair.',
               'Eu jogaria com o sangue nos olhos. Esse é o momento que separa os homens dos meninos!'],
    'toninho': ['Torcedor está tão nervoso que já roeu as unhas e agora está roendo o controle remoto!',
                'Do jeito que está, o estádio vai ter cardiologista de plantão na arquibancada!'],
    'beto': ['A pressão chegou ao CT: a diretoria acompanha cada treino de perto.',
             'Apurei que o técnico cortou entrevistas da semana. Foco total.'],
}
META = {
    'carlao': ['A meta era {meta}. Com o {pos}º lugar, alguém vai ter que explicar isso para a diretoria.'],
    'helena': ['Pela meta de {meta}, o {nos} está abaixo do planejado. A avaliação do trabalho vai pesar.'],
    'beto': ['Apurei que a diretoria já conversou com o técnico sobre a meta. Ninguém saiu sorrindo.'],
    'toninho': ['A meta era {meta}! Do jeito que está, vão ter que mudar a meta para "chegar inteiro em maio"!'],
}
ENQUETES = {
    'pre': ('O {nos} vai cumprir a meta em {rot}?', [('Sim, e vai além', 1.2), ('Cumpre no limite', 1.6), ('Não chega lá', 0.8)]),
    'inicio': ('O começo do {nos} na {liga} foi...', [('Acima do esperado', 1.0), ('Dentro do esperado', 1.4), ('Abaixo do esperado', 1.0)]),
    'meio': ('Balanço do turno: que nota você dá para o {nos}?', [('8 a 10', 1.0), ('5 a 7', 1.6), ('0 a 4', 0.8)]),
    'reta': ('Nas {restam} rodadas finais, o {nos}...', [('Cumpre o objetivo', 1.4), ('Fica pelo caminho', 1.0), ('Surpreende para cima', 0.6)]),
    'fim': ('A temporada {rot} do {nos} foi...', [('Boa', 1.0), ('Regular', 1.4), ('Ruim', 1.0)]),
    'reta_lider': ('O {nos} será campeão?', [('Sim, sem sustos', 1.2), ('Sim, no sufoco', 1.6), ('Não, vai escapar', 0.6)]),
    'reta_titulo': ('O {nos} alcança o {lider}?', [('Alcança e passa', 1.0), ('Chega perto, mas não', 1.4), ('Já era', 0.8)]),
    'reta_rebaixamento': ('O {nos} escapa do rebaixamento?', [('Escapa tranquilo', 0.7), ('Escapa na última rodada', 1.6), ('Cai', 0.9)]),
    'meio_rebaixamento': ('O técnico deve continuar?', [('Sim, tem que ter paciência', 1.0), ('Não, precisa mudar já', 1.3)]),
}


def _pega(rnd, chaves, pessoa, c):
    for k in chaves:
        t = _escolhe(rnd, (FALAS.get(k) or {}).get(pessoa) or [], c)
        if t:
            return t
    return None


def pauta_momento(M, rnd):
    """Pauta "momento da temporada" (Bola na Mesa): a fase, a situação na tabela e a temperatura."""
    import fase_temporada
    ft = fase_temporada.de_mundo(M)
    if not ft:
        return None
    c = dict(_campos_jornal(ft), torc=f'@{M["sigla"]}_raiz', sigla=M['sigla'])
    chaves = [_chave_sit(ft), ft['fase']]
    falas = []
    abertura = _pega(rnd, chaves, 'rogerio', c)
    if abertura:
        falas.append(('rogerio', abertura))
    ordem = ['carlao', 'helena', 'beto', 'toninho']
    rnd.shuffle(ordem)
    for q in ordem[:3 if ft['temperatura'] <= 2 else 4]:
        t = _pega(rnd, chaves, q, c)
        if t:
            falas.append((q, t))
    if ft['meta_abaixo']:
        q = rnd.choice(list(META))
        t = _escolhe(rnd, META[q], c)
        if t:
            falas.append((q, t))
    if ft['temperatura'] >= 4:
        q = rnd.choice(list(QUENTE))
        falas.append((q, rnd.choice(QUENTE[q])))
    if len(falas) < 3:
        return None
    titulo = {'pre': f'Temporada {c["rot"]}: o que esperar', 'inicio': 'O começo de temporada',
              'meio': 'Balanço do turno', 'reta': f'Reta final: faltam {c["restam"]} rodadas' if 'restam' in c else 'Reta final',
              'fim': f'O balanço da temporada {c["rot"]}'}[ft['fase']]
    enq = None
    for k in chaves:
        if k in ENQUETES and _ok(ENQUETES[k][0], c):
            import bola_na_mesa
            enq = bola_na_mesa._enquete(ENQUETES[k][0].format(**c), ENQUETES[k][1], rnd)
            break
    posts = []
    for cat in (f'ft_{_chave_sit(ft)}', f'ft_{ft["fase"]}'):
        cands = [(a, t) for k, a, t, _ in POSTS if k == cat and _ok(a, c) and _ok(t, c)]
        if cands:
            a, t = rnd.choice(cands)
            posts.append((a.format(**c), t.format(**c)))
    peso = {'pre': 5, 'inicio': 3.5, 'meio': 5, 'reta': 6, 'fim': 9}[ft['fase']] + ft['temperatura'] * 0.6
    if ft['situacao'] == 'estreia':   # nas primeiras rodadas, o começo da temporada é O assunto
        peso = 8
    return {'id': f'temporada_{ft["fase"]}', 'cat': 'momento', 'peso': peso, 'titulo': titulo, 'falas': falas,
            'enquete': enq, 'posts': posts}


TERMOMETRO = {
    'rogerio': ['Termômetro da arquibancada: a temperatura está {temp_txt}. Como o torcedor do {nos} está se sentindo?',
                'A semana do {nos} está {temp_txt}. Vamos medir o humor da torcida.'],
    'beto': ['Conversei com torcedores na porta do CT: a ansiedade é enorme.',
             'O telefone da rádio não para de tocar. Todo mundo quer saber da escalação.',
             'A venda de ingressos explodiu. O estádio vai estar lotado.'],
    'carlao': ['Torcedor tem razão de cobrar. Quem paga ingresso quer ver luta.',
               'Pressão faz parte. Jogador de time grande tem que gostar disso.'],
    'helena': ['A pressão externa pode atrapalhar; times experientes lidam melhor com isso.',
               'Em momentos assim, o padrão de jogo é o que segura o time quando o nervosismo bate.'],
    'toninho': ['O torcedor do {nos} está tão nervoso que já pediu música no Fantástico de tanto sofrer!',
                'Esta semana eu vi torcedor fazendo promessa até para santo de outro time!'],
}


def pauta_termometro(M, rnd):
    """Pauta extra quando a temperatura está alta (>= 4): o humor da torcida."""
    import fase_temporada
    ft = fase_temporada.de_mundo(M)
    if not ft or ft['temperatura'] < 4:
        return None
    c = dict(_campos_jornal(ft), temp_txt=ft['temp_txt'])
    falas = [('rogerio', _escolhe(rnd, TERMOMETRO['rogerio'], c))]
    for q in rnd.sample(['beto', 'carlao', 'helena', 'toninho'], 3):
        falas.append((q, _escolhe(rnd, TERMOMETRO[q], c)))
    enq = None
    try:
        import bola_na_mesa
        enq = bola_na_mesa._enquete(f'Como você está com o {c["nos"]} nesta semana?',
                                    [('Confiante', 1.0), ('Nervoso', 1.6), ('Sem esperança', 0.5 + 0.2 * ft['temperatura'])], rnd)
    except Exception:  # noqa: BLE001
        pass
    return {'id': 'temporada_termometro', 'cat': 'resenha', 'peso': 3 + ft['temperatura'] * 0.5,
            'titulo': 'Termômetro da arquibancada', 'falas': [f for f in falas if f[1]], 'enquete': enq, 'posts': []}


def registrar_pautas(pauta):
    """bola_na_mesa chama no fim do arquivo (sem importação circular)."""
    pauta(pauta_momento)
    pauta(pauta_termometro)


# =============================================================================================== REDES
# (categoria, autor, texto, tom) — mesmo formato de redes_falas.M_
POSTS = [
    # ----- pré-temporada
    ('ft_pre', '{torc}', 'Temporada {rot} chegando e eu já estou sem unha. Bora, {apelido}! 🙏', 'pos'),
    ('ft_pre', '{torc}', 'Meta é {meta}. Eu acredito! Quem mais? 🙋‍♂️', 'pos'),
    ('ft_pre', '@mercadodabola', 'Janela aberta e o {nos} ainda tem lacunas no elenco. Vem reforço? 👀', 'neu'),
    ('ft_pre', '@tatica_pura', 'Pré-temporada do {nos}: observem a saída de bola, é o que mais precisa evoluir para {rot}.', 'neu'),
    ('ft_pre', '@zoeira_fc', 'Torcedor do {nos} em julho: "esse ano vai". Torcedor do {nos} em março: 🤡', 'meme'),
    ('ft_pre', '@numerosdabola', 'Começa a temporada {rot}. Bom momento para lembrar: amistoso não conta ponto. 📊', 'num'),
    ('ft_pre', '@secadorprofissional', 'O {nos} vai brigar por {meta}? Kkkkk boa sorte 😂', 'hate'),
    ('ft_pre', '@tiozao_do_futebol', 'Pré-temporada boa é aquela sem lesão. O resto é conversa.', 'neu'),
    ('ft_pre', '@vozdageral', 'Saudade de ouvir o estádio cantando. Que comece logo a {liga}! 🏟️', 'pos'),
    ('ft_pre', '@futebol_raiz', 'Nova temporada, novas esperanças. O {nos} tem elenco para {meta}?', 'neu'),
    # ----- início
    ('ft_inicio', '{torc}', '{pts} pontos em {rodada} jogos. Ainda é cedo, mas tô gostando! 👏', 'pos'),
    ('ft_inicio', '@numerosdabola', '{nos} após {rodada} rodadas: {pos}º lugar, {pts} pontos. 📊', 'num'),
    ('ft_inicio', '@futebol_raiz', '{rodada} rodadas é pouco para julgar. Mas dá para ver a ideia de jogo do {nos}.', 'neu'),
    ('ft_inicio', '@zoeira_fc', 'Torcida do {nos} já fazendo a conta do título com {rodada} rodadas jogadas 🧮😂', 'meme'),
    ('ft_inicio', '@tiozao_do_futebol', 'Campeonato é maratona, não corrida de 100 metros. Calma, rapaziada.', 'neu'),
    ('ft_inicio', '@secadorprofissional', '{pos}º lugar e já tem gente falando em título kkkkk', 'hate'),
    ('ft_inicio_estreia', '{torc}', 'A {liga} começou e o {apelido} já está em campo! Que saudade disso! ⚽🔥', 'pos'),
    ('ft_inicio_estreia', '@futebol_raiz', 'Primeiras rodadas: não olhe a tabela, olhe o futebol. O {nos} ainda está se encontrando.', 'neu'),
    ('ft_inicio_estreia', '@tatica_pura', 'Começo de temporada do {nos}: atenção ao encaixe dos reforços e à pressão pós-perda.', 'neu'),
    ('ft_inicio_estreia', '@zoeira_fc', 'Torcedor do {nos} depois de {rodada} rodada(s): "já ganhamos o campeonato" 🤡🏆', 'meme'),
    ('ft_inicio_estreia', '@tiozao_do_futebol', 'Tabela em agosto é igual previsão do tempo para o mês que vem: ninguém leva a sério.', 'neu'),
    ('ft_inicio_estreia', '@numerosdabola', '{nos} na largada da {liga}: {pts} ponto(s) em {rodada} jogo(s). Amostra pequena, calma aí. 📊', 'num'),
    ('ft_inicio_estreia', '@vozdageral', 'Estádio cheio, cheiro de grama, hino tocando. A temporada {rot} começou. 🏟️❤️', 'pos'),
    ('ft_inicio_estreia', '@secadorprofissional', 'Começou bem? Espera chegar outubro 🙄', 'hate'),
    ('ft_inicio_lider', '{torc}', 'LÍDER! {pts} pontos e a ponta da tabela! Que comecinho! 🔥', 'pos'),
    ('ft_inicio_lider', '@zoeira_fc', 'O {vice} vendo o {nos} na liderança: 👁️👄👁️', 'meme'),
    ('ft_inicio_lider', '@numerosdabola', 'Líder após {rodada} rodadas: {nos}, {pts} pontos, {vantagem} à frente do {vice}. 📈', 'num'),
    ('ft_inicio_lider', '@secadorprofissional', 'Líder em agosto. Em maio a gente conversa 🙄', 'hate'),
    ('ft_inicio_rebaixamento', '{torc}', '{pos}º lugar?? Isso não pode ser real. ACORDA, {apelido_up}! 😡', 'neg'),
    ('ft_inicio_rebaixamento', '@zoeira_fc', 'O {nos} começou o campeonato no modo difícil 🎮😂', 'meme'),
    ('ft_inicio_rebaixamento', '@futebol_raiz', 'Início ruim do {nos}, mas tem {restam} rodadas. Dá para reagir.', 'neu'),
    # ----- meio
    ('ft_meio', '{torc}', 'Metade do campeonato. {pos}º lugar. Segundo turno precisa ser melhor! 💪', 'neu'),
    ('ft_meio', '@numerosdabola', 'Balanço do turno: {nos} com {pts} pontos em {rodada} jogos, {pos}º lugar. 📊', 'num'),
    ('ft_meio', '@tatica_pura', 'No turno, o {nos} mostrou o que é. Para o returno, precisa corrigir a transição defensiva.', 'neu'),
    ('ft_meio', '@zoeira_fc', 'Segundo turno começando e o torcedor do {nos} prometendo que "agora vai" pela 5ª vez 😂', 'meme'),
    ('ft_meio', '@tiozao_do_futebol', 'Na metade do campeonato se sabe quem é quem. O resto é esperança.', 'neu'),
    ('ft_meio_lider', '{torc}', 'CAMPEÕES DO TURNO! Faltam {restam}! 🏆🔥', 'pos'),
    ('ft_meio_lider', '@numerosdabola', '{nos} lidera a {liga} na metade: {pts} pontos, {vantagem} à frente do {vice}. 📈', 'num'),
    ('ft_meio_lider', '@secadorprofissional', 'Campeão do turno não ganha taça, viu? 🤭', 'hate'),
    ('ft_meio_lider', '@{vice_slug}_raiz', 'Ainda dá para alcançar o {nos}. {vantagem} ponto(s) não é nada. Segue o jogo.', 'riv'),
    ('ft_meio_titulo', '{torc}', '{dif_lider} ponto(s) para o {lider}! VAMOS BUSCAR! 🔥', 'pos'),
    ('ft_meio_titulo', '@numerosdabola', 'Diferença do {nos} para o líder {lider}: {dif_lider} ponto(s), com {restam} rodadas. 📊', 'num'),
    ('ft_meio_titulo', '@zoeira_fc', 'O {lider} olhando o retrovisor e vendo o {nos} chegando 👀🚗', 'meme'),
    ('ft_meio_vaga', '{torc}', 'Vaga continental é o mínimo! Bora, {apelido}! 💪', 'neu'),
    ('ft_meio_vaga', '@numerosdabola', '{nos} em {pos}º, a {dif_vaga} ponto(s) da zona de classificação. 📊', 'num'),
    ('ft_meio_meio_tabela', '{torc}', '{pos}º lugar com esse elenco? Inaceitável. 😤', 'neg'),
    ('ft_meio_meio_tabela', '@zoeira_fc', 'O {nos} está tão no meio da tabela que já virou ponto de referência 📍😂', 'meme'),
    ('ft_meio_meio_tabela', '@secadorprofissional', 'Time "grande" em {pos}º kkkkkk', 'hate'),
    ('ft_meio_rebaixamento', '{torc}', 'SOCORRO! {pos}º lugar na metade do campeonato! Cadê a diretoria??? 😡', 'neg'),
    ('ft_meio_rebaixamento', '@secadorprofissional', 'O {nos} já pode ir pesquisando a tabela da divisão de baixo 😂', 'hate'),
    ('ft_meio_rebaixamento', '@futebol_raiz', 'Situação delicada do {nos}: {dif_z} ponto(s) acima da zona. Precisa reagir.', 'neu'),
    ('ft_meio_rebaixamento', '@vozdageral', 'Nunca vi a torcida do {nos} tão preocupada nessa altura. 😔', 'neg'),
    # ----- reta final
    ('ft_reta', '{torc}', 'Faltam {restam} rodadas. Cada jogo é uma final. EU ACREDITO! 🙏🔥', 'pos'),
    ('ft_reta', '@numerosdabola', 'Reta final: {nos} em {pos}º com {pts} pontos e {restam} jogos pela frente. 📊', 'num'),
    ('ft_reta', '@tiozao_do_futebol', 'Reta final é para quem tem estômago. Quem tremer, fica no caminho.', 'neu'),
    ('ft_reta', '@zoeira_fc', 'Torcedor do {nos} na reta final: 50% fé, 50% remédio de pressão 💊😂', 'meme'),
    ('ft_reta', '@tatica_pura', 'Na reta final o {nos} precisa rodar o elenco sem perder o padrão. Cansaço decide.', 'neu'),
    ('ft_reta_lider', '{torc}', 'FALTAM {restam}!!! A TAÇA ESTÁ VINDO!!! 🏆🏆🏆', 'pos'),
    ('ft_reta_lider', '@numerosdabola', '{nos} lidera com {vantagem} ponto(s) de vantagem sobre o {vice}, faltando {restam} rodadas. 📈', 'num'),
    ('ft_reta_lider', '@secadorprofissional', 'Vai tremer. Escreve aí. Vai tremer. 🙄', 'hate'),
    ('ft_reta_lider', '@zoeira_fc', 'O {vice} rezando para o {nos} tropeçar igual criança pedindo presente ao Papai Noel 🎅😂', 'meme'),
    ('ft_reta_lider', '@vozdageral', 'Já sinto o cheiro de festa na cidade. Falta pouco. 🥹', 'pos'),
    ('ft_reta_titulo', '{torc}', '{dif_lider} ponto(s)! DÁ PRA VIRAR! NINGUÉM DESISTE! 🔥🔥', 'pos'),
    ('ft_reta_titulo', '@numerosdabola', 'Para alcançar o {lider}, o {nos} precisa tirar {dif_lider} ponto(s) em {restam} rodadas. 🧮', 'num'),
    ('ft_reta_titulo', '@secadorprofissional', 'Vice de novo? Clássico kkkk 🥈', 'hate'),
    ('ft_reta_titulo', '@zoeira_fc', 'Torcida do {nos} secando o {lider} com uma intensidade que nunca vi 😂🔮', 'meme'),
    ('ft_reta_vaga', '{torc}', 'Vaga continental é obrigação! {restam} finais, {apelido}! 💪', 'neu'),
    ('ft_reta_vaga', '@numerosdabola', '{nos} em {pos}º com {pts} pontos na briga pela vaga, faltando {restam} rodadas. 📊', 'num'),
    ('ft_reta_meio_tabela', '{torc}', 'Temporada jogada no lixo. Já pensando na próxima. 😔', 'neg'),
    ('ft_reta_meio_tabela', '@tatica_pura', 'Sem grandes objetivos, o {nos} poderia usar a reta final para testar jovens.', 'neu'),
    ('ft_reta_meio_tabela', '@zoeira_fc', 'O {nos} na reta final: cumprindo tabela com a empolgação de quem vai ao dentista 🦷😂', 'meme'),
    ('ft_reta_rebaixamento', '{torc}', 'SÓ {dif_z} PONTO(S) ACIMA DA ZONA. TODO MUNDO NO ESTÁDIO! NINGUÉM ABANDONA! 🙏', 'neg'),
    ('ft_reta_rebaixamento', '@secadorprofissional', 'Contagem regressiva para o rebaixamento do {nos}: {restam} 😂⏳', 'hate'),
    ('ft_reta_rebaixamento', '@vozdageral', 'Silêncio pesado na cidade. A torcida do {nos} está com medo. 😟', 'neg'),
    ('ft_reta_rebaixamento', '@futebol_raiz', 'Permanência do {nos}: {dif_z} ponto(s) de margem com {restam} jogos. Vai ser no detalhe.', 'neu'),
    # ----- fim
    ('ft_fim', '{torc}', 'Fim da temporada {rot}. {pos}º lugar. Obrigado pelo ano, {apelido}! ❤️', 'pos'),
    ('ft_fim', '@numerosdabola', 'Temporada encerrada: {nos} em {pos}º com {pts} pontos. 📊', 'num'),
    ('ft_fim', '@mercadodabola', 'Fim de temporada = janela chegando. Quem sai e quem chega no {nos}? 👀', 'neu'),
    ('ft_fim', '@tiozao_do_futebol', 'Acabou. Agora é planejar e não repetir os erros.', 'neu'),
    ('ft_fim_campeao', '{torc}', 'CAMPEÕES!!! A {liga_up} É NOSSA!!! 🏆🏆🏆', 'pos'),
    ('ft_fim_campeao', '@numerosdabola', 'Campeão da {liga}: {nos}, {pts} pontos. 🏆📊', 'num'),
    ('ft_fim_campeao', '@zoeira_fc', 'Os rivais do {nos} vão ter que aguentar a zoeira por um ano inteiro 😂🏆', 'meme'),
    ('ft_fim_campeao', '@vozdageral', 'Vi senhor de 80 anos chorando na arquibancada. Isso é o {nos}. 🥹', 'pos'),
    ('ft_fim_rebaixado', '{torc}', 'Dói demais. Mas a gente volta. NUNCA VOU TE ABANDONAR. 💔', 'neg'),
    ('ft_fim_rebaixado', '@secadorprofissional', 'O {nos} caiu kkkkkkk dia histórico 😂📉', 'hate'),
    ('ft_fim_rebaixado', '@futebol_raiz', 'Rebaixamento do {nos} é resultado de uma temporada de erros. Que sirva de lição.', 'neu'),
    ('ft_fim_vaga', '{torc}', 'Vaga garantida! Ano que vem tem noite continental! 🌍🔥', 'pos'),
    ('ft_fim_vaga', '@numerosdabola', '{nos} termina em {pos}º com {pts} pontos e vaga continental. 📊', 'num'),
    # ----- temperatura e meta
    ('ft_quente', '{torc}', 'Não consigo nem dormir pensando no próximo jogo. 😰', 'neg'),
    ('ft_quente', '@vozdageral', 'A cidade só fala do {nos}. Padaria, ônibus, trabalho. Clima de decisão. 🔥', 'neu'),
    ('ft_quente', '@zoeira_fc', 'Cardiologistas da cidade agradecem a temporada do {nos} 🫀💸', 'meme'),
    ('ft_quente', '@tiozao_do_futebol', 'Momento de pressão é quando aparece quem é grande de verdade.', 'neu'),
    ('ft_meta', '{torc}', 'A meta era {meta}. Estamos em {pos}º. Alguém da diretoria pode explicar? 🤔', 'neg'),
    ('ft_meta', '@futebol_raiz', 'A meta do {nos} era {meta}. Com {restam} rodadas, a conta está difícil.', 'neu'),
    ('ft_meta', '@secadorprofissional', 'Meta: {meta}. Realidade: {pos}º lugar 😂', 'hate'),
]
PESO = {'ft_pre': 2.4, 'ft_inicio': 1.6, 'ft_meio': 2.0, 'ft_reta': 2.6, 'ft_fim': 3.0, 'ft_quente': 2.2, 'ft_meta': 2.4}
for _c in {p[0] for p in POSTS}:
    PESO.setdefault(_c, 2.6 if _c.startswith(('ft_reta_', 'ft_fim_')) else 2.0)

# comentários embaixo dos posts de fase (redes_falas.respostas)
RESP = {
    'pre': ['Esse ano vai! 🙏', 'Quero ver na hora do jogo oficial.', 'Pré-temporada não diz nada, calma.',
            'Faltou reforço na zaga, hein.', 'Ansioso demais pela estreia! 🔥'],
    'inicio': ['Ainda é cedo, pessoal.', 'Gostei do começo!', 'Tá cedo para comemorar.', 'Começo promissor 👏',
               'Vamos ver quando pegar os grandes.'],
    'meio': ['Segundo turno é outro campeonato.', 'Precisa melhorar muito.', 'Dá para sonhar!', 'O turno foi irregular.',
             'Com esse elenco tinha que estar melhor.'],
    'reta': ['Cada jogo é final! 🔥', 'Coração não aguenta 😰', 'Agora é tudo ou nada.', 'Vamos até o fim!',
             'Não pode tremer agora!'],
    'fim': ['Obrigado pela temporada! ❤️', 'Que venha a próxima.', 'Tem muita coisa para mudar.', 'Ano que vem é nosso!',
            'Balanço: dava para mais.'],
    'estreia': ['Que saudade de jogo oficial! ⚽', 'É só o começo.', 'Tabela agora não diz nada.', 'Bora que a temporada é longa!'],
    'lider': ['Ninguém segura! 🏆', 'Calma, ainda não ganhou nada.', 'Que time! 🔥'],
    'campeao': ['CAMPEÃO! 🏆🏆', 'Que temporada!', 'Merecido demais!'],
    'rebaixamento': ['Socorro 😭', 'Ninguém abandona!', 'Cadê a diretoria?', 'Ainda dá para escapar!'],
    'rebaixado': ['Dói demais 💔', 'A gente volta.', 'Vergonha...'],
    'quente': ['Não durmo mais 😰', 'Que semana!', 'Pressão total!'],
    'meta': ['Diretoria tem que cobrar.', 'Meta era outra...', 'Assim não dá.'],
}


def respostas_cat(cat):
    """Comentários próprios para os posts de fase (cat 'ft_reta_lider' -> reta + lider)."""
    if not (cat or '').startswith('ft_'):
        return []
    partes = cat[3:].split('_', 1)
    out = list(RESP.get(partes[0], []))
    if len(partes) > 1:
        out += RESP.get(partes[1].replace('meio_tabela', 'meio'), []) * 2
    return out


def contexto_redes(M, fase_edicao, c, cats):
    """Põe os campos e as categorias da fase no contexto das redes (redes_falas.contexto)."""
    import fase_temporada
    ft = fase_temporada.de_mundo(M)
    if not ft:
        return
    for k, v in _campos_jornal(ft).items():
        c.setdefault(k, v)
    if 'vice' in c:
        c['vice_slug'] = ''.join(ch for ch in __import__('unicodedata').normalize('NFKD', c['vice']).encode('ascii', 'ignore').decode().lower() if ch.isalnum())[:20]
    cats.add(f'ft_{ft["fase"]}')
    if ft.get('situacao'):
        cats.add(f'ft_{_chave_sit(ft)}')
    if ft['temperatura'] >= 4:
        cats.add('ft_quente')
    if ft['meta_abaixo'] and ft['fase'] in ('meio', 'reta'):
        cats.add('ft_meta')
