# Mercado IA — autor: William (https://github.com/WilliamProgramadorBR)
"""MERCADO NA MEMÓRIA (23/10/2026): as transferências do Mercado IA escritas na TABELA DE CLUBES DA CARREIRA dentro do
jogo, em vez de trocar o arquivo do save — o próprio jogo grava no save seguinte, nada se perde e não é preciso
recarregar a carreira na hora.

Provado na carreira de teste (Bahia, slot 8) em 23/10/2026:
  - numa compra NATIVA, o jogo altera na memória uma tabela de 1680 B por clube no MESMO formato e conteúdo do save
    (save_ml: elenco +328, camisas +662, contador +1058); há também a cópia da BASE do patch (não muda) e rascunhos;
  - escrever só nessa tabela: a tela continua mostrando o elenco antigo (o jogo em execução usa árvores próprias), mas o
    jogo GRAVA a tabela como está e, ao recarregar, a transferência aparece (Edenilson Botafogo -> Ceará);
  - se na mesma sessão o jogo fizer uma transferência dele num clube que mexemos, ele EDITA em cima da tabela pela
    identidade do jogador (Kayke saiu do Fortaleza e o Gabriel Fuentes, movido por nós, continuou no Juventude).
Por isso cada transferência é aplicada pela IDENTIDADE (registro, id), lendo a ficha ATUAL dos dois clubes na memória,
com conferência antes e depois (ao_vivo.escrever). As escalações ficam com o jogo (ele as refaz).
Limitação: até a carreira ser carregada de novo, o jogo em execução ainda vê os jogadores nos clubes antigos.
"""
import os
import struct

from save_ml import COUNT, NUMBERS, ROSTER, STRIDE

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, 'historico', 'mercado_memoria_cache.txt')
N_CLUBES = 749
ELENCO = (ROSTER, COUNT + 2)   # +328..+1060: lista, camisas e contador (o resto da ficha muda com os dias)
ESPECIAIS = (1076, 1080, 1084)


def _parecidos(x, i, ref):
    return sum(1 for t in range(N_CLUBES)
               if x[i + t * STRIDE + ELENCO[0]:i + t * STRIDE + ELENCO[1]] == ref[t * STRIDE + ELENCO[0]:t * STRIDE + ELENCO[1]])


def achar_tabela(h, d, log=print):
    """Endereço da tabela de clubes da CARREIRA na memória: o "ARSENAL" cuja tabela tem os ELENCOS mais parecidos com o
    save `d` (>= metade dos clubes; a cópia da base do patch dá ~0). Tenta primeiro o endereço da última vez."""
    import memoria as M
    base = __import__('save_ml').base_times(d)
    ref = bytes(d[base:base + N_CLUBES * STRIDE])
    minimo = N_CLUBES // 2
    try:
        a = int(open(CACHE).read().strip(), 16)
        x = M.ler(h, a, N_CLUBES * STRIDE)
        if x and x[:8] == b'ARSENAL\x00' and _parecidos(x, 0, ref) >= minimo:
            return a
    except (OSError, ValueError):
        pass
    melhor, tab = 0, None
    for b, sz in M.regioes(h):
        if sz > 256 * 1024 * 1024:
            continue
        x = M.ler(h, b, sz)
        i = x.find(b'ARSENAL\x00') if x else -1
        while i >= 0:
            if i + N_CLUBES * STRIDE <= len(x):
                n = _parecidos(x, i, ref)
                if n > melhor:
                    melhor, tab = n, b + i
            i = x.find(b'ARSENAL\x00', i + 1)
    if tab is None or melhor < minimo:
        log(f'mercado na memória: tabela da carreira não encontrada (melhor cópia: {melhor} de {N_CLUBES} elencos iguais)')
        return None
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    with open(CACHE, 'w') as f:
        f.write(hex(tab))
    log(f'mercado na memória: tabela da carreira em {tab:#x} ({melhor} de {N_CLUBES} elencos iguais ao save)')
    return tab


def mover(rs, rd, reg, pid):
    """(nova ficha de origem, nova ficha de destino, camisa) movendo (reg, pid) de rs para o fim de rd — a mesma conta
    de save_ml.transfer, sobre fichas de 1680 B. AssertionError se não der (não está lá, destino cheio, função especial)."""
    ns, nd = struct.unpack_from('<H', rs, COUNT)[0], struct.unpack_from('<H', rd, COUNT)[0]
    assert ns <= 40 and nd <= 40, 'contador fora do esperado'
    sq_s = [struct.unpack_from('<II', rs, ROSTER + i * 8) for i in range(ns)]
    assert (reg, pid) in sq_s, 'não está mais no clube de origem'
    assert nd < 40, 'destino sem vaga'
    assert reg not in {struct.unpack_from('<I', rs, o)[0] for o in ESPECIAIS}, 'função especial no clube (capitão/cobrador?)'
    k = sq_s.index((reg, pid))
    num_s = list(struct.unpack_from('<40H', rs, NUMBERS))
    num_d = list(struct.unpack_from('<40H', rd, NUMBERS))
    usadas = set(num_d[:nd])
    camisa = num_s[k] if num_s[k] and num_s[k] not in usadas else next(n for n in range(2, 100) if n not in usadas)
    rs2, rd2 = bytearray(rs), bytearray(rd)
    struct.pack_into('<II', rd2, ROSTER + nd * 8, reg, pid)
    struct.pack_into('<H', rd2, NUMBERS + nd * 2, camisa)
    if nd + 1 < 40:
        struct.pack_into('<II', rd2, ROSTER + (nd + 1) * 8, 0xFFFF, 0)
    struct.pack_into('<H', rd2, COUNT, nd + 1)
    resto = sq_s[:k] + sq_s[k + 1:]
    nums = num_s[:k] + num_s[k + 1:ns]
    for i in range(40):
        r, p = resto[i] if i < len(resto) else (0xFFFF, 0)
        struct.pack_into('<II', rs2, ROSTER + i * 8, r, p)
        struct.pack_into('<H', rs2, NUMBERS + i * 2, nums[i] if i < len(nums) else 0)
    struct.pack_into('<H', rs2, COUNT, ns - 1)
    return bytes(rs2), bytes(rd2), camisa


def aplicar(moves, d, log=print):
    """Escreve as transferências (objetos do mercado: reg, pid, src_idx, dst_idx, jogador) na memória do jogo.
    Devolve [(m, camisa)] das que entraram, ou None se não deu para usar a memória (jogo fechado / tabela não achada)."""
    import ao_vivo as A
    import memoria as M
    try:
        h = A.abrir(escrita=True)
    except RuntimeError as e:
        log(f'mercado na memória: {e}')
        return None
    tab = achar_tabela(h, d, log)
    if tab is None:
        return None
    feitos = []
    for m in moves:
        if m.src_idx < 0 or m.dst_idx < 0:
            log(f'  pulado (jogador sem clube ainda não suportado): {m.jogador}')
            continue
        a_s, a_d = tab + m.src_idx * STRIDE, tab + m.dst_idx * STRIDE
        rs, rd = M.ler(h, a_s, STRIDE), M.ler(h, a_d, STRIDE)
        try:
            rs2, rd2, camisa = mover(rs, rd, m.reg, m.pid)
            A.escrever(h, a_d, rd2, rd)   # destino primeiro: se a origem falhar, desfaz o destino
            try:
                A.escrever(h, a_s, rs2, rs)
            except RuntimeError:
                A.escrever(h, a_d, rd, rd2)
                raise
        except (AssertionError, RuntimeError) as e:
            log(f'  pulado ({e}): {m.jogador}')
            continue
        feitos.append((m, camisa))
    return feitos


def duplicados(d, chaves):
    """[(chave, [clubes])] dos jogadores de `chaves` que aparecem em mais de um clube no save `d` (conferência).
    Seleções ficam de fora: convocado aparece no clube e na seleção, e isso é normal."""
    import selecoes
    from save_ml import SaveML
    s = SaveML.__new__(SaveML)
    s.path, s.d, s.base = None, bytearray(d), __import__('save_ml').base_times(d)
    onde = {}
    for t in range(min(N_CLUBES, selecoes.primeira(s, N_CLUBES))):
        for k in s.squad(t):
            if k in chaves:
                onde.setdefault(k, []).append(s.name(t))
    return [(k, v) for k, v in onde.items() if len(v) > 1]
