-- Mercado IA — autor: William (https://github.com/WilliamProgramadorBR)
-- MercadoIA.lua
-- Interface do "Mercado IA" / "Vestiário IA" (cérebros que rodam fora do jogo).
-- Tecla 8 (mercado, na janela de transferências) ou 9 (vestiário, depois de cada jogo): cria o pedido
-- (mercado_pedido.txt / vestiario_pedido.txt). O vigia.py tira a foto da memória DE FORA do jogo
-- (Windows, sem risco) e, quando você SALVAR a carreira, aplica no save. Então CARREGUE a carreira.
-- Status e notícias: mercado_status.txt, mercado_noticias.txt, vestiario_noticias.txt (mostrados aqui).
-- v1.2 (09/10/2026): este módulo NÃO lê nem escreve memória. A v1.0/1.1 lia endereços fixos com
-- memory.read e derrubou o jogo quando a tabela de jogadores mudou de lugar.
-- v1.3: teclas 1/2/3 respondem ao pedido de conversa de um jogador (vestiario_decisao.txt ->
-- vestiario_resposta.txt); a resposta vale na reunião seguinte.
-- Obs.: o Sider não oferece pcall/os.* aos módulos.
-- v1.4 (12/12/2026): TÉCNICO DA IA POR DENTRO DO JOGO. O GOGOSZ ULTIMATE fecha o jogo (0xC0DE0014) quando um programa
-- de fora abre o processo, então a correção do modo do técnico (o jogo chama o técnico da IA no modo 3 antes de cada
-- jogo simulado e monta um time quase ao acaso; no modo 1 mantém a escalação guardada) passou a ser aplicada aqui,
-- pelo Sider, do mesmo jeito que os módulos do próprio GOGOSZ alteram o jogo. Só escreve 1 byte, e só se os 10 bytes
-- da instrução forem exatamente os esperados. Resultado em mercado_tecnico.txt (lido pela Central e pelo Painel).

local m = { version = "1.6.0" }
-- v1.5 (12/12/2026): carrega a PONTE NO JOGO (modules\MercadoIA\MercadoPonte.dll): foto dos jogadores, jogos e
-- escalações dos clubes da IA feitas por dentro do jogo, a pedido do Mercado IA (arquivos em <jogo>\mercado_ponte\).
-- v1.5.1: o Sider não tem require; o ffi do LuaJIT é global (como nos módulos do GOGOSZ).
-- v1.5.2: a cada set_teams manda os times da partida para a ponte (Ponte_Nota -> mercado_ponte\sonda.log), para a
-- pesquisa do técnico da IA nos jogos do usuário (sonda.pedido na ponte).
-- v1.5.3: ADVERSÁRIO DO USUÁRIO. A sonda mostrou (Nova Iguaçu x Madureira, 13/02/2027) que, ao montar o jogo do
-- usuário, a função 0x1415251E0 chama o técnico da IA (0x141525507) com o modo tirado de um byte do registro do time
-- ([r13+0x257], 1 se zero) e esse byte vem 3 para o adversário: o jogo refazia a escalação dele e jogava fora a que o
-- técnico do Mercado IA escreveu (Bangu 06/02: 5 de 11 titulares do modelo). Aqui o 'movzx eax, byte [r13+0x257]'
-- (0x1415254CA) vira 'mov eax, 1' (+ nop de 3 bytes): o adversário entra com a escalação guardada, como o usuário.
-- Mesma regra do modo 1: só escreve se os 18 bytes do trecho forem exatamente os esperados.
-- v1.6.0 (13/12/2026): SOBREVIVE A ATUALIZAÇÕES. Se o PES2021.exe mudar (atualização do GOGOSZ), as duas correções não
-- dependem mais do endereço: procuram a instrução pelo padrão de bytes com contexto (único no executável, conferido no
-- código copiado em 12/12/2026) e só aceitam um endereço dentro da imagem do jogo. Não achou = não mexe e avisa.
-- E registra as opções de cada partida (set_match_settings: dificuldade etc.) no sider.log e no sonda.log; com o
-- arquivo mercado_ponte\dificuldade_forcada.txt (um número) força a dificuldade da partida (pesquisa do bônus do Lenda).
local ffi = ffi
if ffi then
ffi.cdef [[
void* mia_LoadLibraryA(const char* nome) __asm__("LoadLibraryA");
void* mia_GetProcAddress(void* modulo, const char* nome) __asm__("GetProcAddress");
uint32_t mia_GetLastError(void) __asm__("GetLastError");
]]
end

-- técnico da IA: 'mov dword ptr [rbp+0xE4], 3' em 0x1413321FC (o mesmo endereço no PES2021.exe do GOGOSZ 2027)
local TECNICO_ADDR = 0x1413321FC
local TECNICO_MODO3 = "\xC7\x85\xE4\x00\x00\x00\x03\x00\x00\x00"
local TECNICO_MODO1 = "\xC7\x85\xE4\x00\x00\x00\x01\x00\x00\x00"
local tecnico_estado = "nao verificado"
-- contexto em volta da instrução do técnico: 'mov [rbp+0xE8], al' antes e 'movzx r9d, word [rsi]' depois
local TECNICO_ANTES = "\x88\x85\xE8\x00\x00\x00"
local TECNICO_DEPOIS = "\x44\x0F\xB7\x0E"
local IMAGEM_INI, IMAGEM_FIM = 0x140001000, 0x150000000
-- jogo do usuário: modo do técnico para o adversário (ver v1.5.3)
local ADV_ADDR = 0x1415254CA
local ADV_ORIG = "\x41\x0F\xB6\x85\x57\x02\x00\x00\x85\xC0\xB9\x01\x00\x00\x00\x0F\x44\xC1"
local ADV_NOVO = "\xB8\x01\x00\x00\x00\x0F\x1F\x00\x85\xC0\xB9\x01\x00\x00\x00\x0F\x44\xC1"
local adv_estado = "nao verificado"
local ponte_nota = nil

local KEY_REQUEST = 0x38 -- 8 = mercado (janela de transferências)
local KEY_VESTIARIO = 0x39 -- 9 = vestiário (depois de cada jogo: moral -> setas + notícias)
local REFRESH_FRAMES = 90

local msg = "8 = mercado (na janela)   9 = vestiário (depois de cada jogo). Depois SALVE a carreira."
local cached_status, cached_news, cached_vest = "", "", ""
local cached_dec, cached_resp = "", ""
local frames = REFRESH_FRAMES

local function read_file(name, max_lines)
    local f = io.open(name, "r")
    if not f then return "" end
    local lines, n = {}, 0
    for line in f:lines() do
        n = n + 1
        if n > max_lines then break end
        lines[#lines + 1] = line
    end
    f:close()
    return table.concat(lines, "\n")
end

local function create_request(file, text, label)
    local f = io.open(file, "w")
    if not f then
        msg = "Erro: não consegui gravar " .. file
        return
    end
    f:write(text .. "\n")
    f:close()
    msg = label .. ": pedido feito. Aguarde 'foto tirada' e então SALVE a carreira."
    log("[MercadoIA] " .. file .. " criado")
    frames = REFRESH_FRAMES
end

local function request()
    create_request("mercado_pedido.txt", "pedido do mercado", "Mercado")
end

local function request_vestiario()
    create_request("vestiario_pedido.txt", "pedido do vestiario", "Vestiário")
end

-- teclas 1, 2, 3: resposta ao pedido de conversa de um jogador (só quando há decisão pendente)
local function answer(option)
    if read_file("vestiario_decisao.txt", 1) == "" then return end
    local f = io.open("vestiario_resposta.txt", "w")
    if not f then
        msg = "Erro: não consegui gravar vestiario_resposta.txt"
        return
    end
    f:write(option .. "\n")
    f:close()
    msg = "Resposta registrada: opção " .. option .. ". Vale na próxima reunião (tecla 9 depois do jogo)."
    log("[MercadoIA] resposta do vestiario: " .. option)
    frames = REFRESH_FRAMES
end

local function key_down(ctx, vkey)
    if vkey == KEY_REQUEST then request() end
    if vkey == KEY_VESTIARIO then request_vestiario() end
    if vkey == 0x31 then answer("1") end
    if vkey == 0x32 then answer("2") end
    if vkey == 0x33 then answer("3") end
end

local function overlay_on(ctx)
    frames = frames + 1
    if frames >= REFRESH_FRAMES then
        frames = 0
        cached_status = read_file("mercado_status.txt", 3)
        cached_news = read_file("mercado_noticias.txt", 16)
        cached_vest = read_file("vestiario_noticias.txt", 20)
        cached_dec = read_file("vestiario_decisao.txt", 12)
        cached_resp = read_file("vestiario_resposta.txt", 1)
    end
    local out = "Mercado IA " .. m.version .. "\n" .. msg
    if cached_dec ~= "" then
        out = out .. "\n\n" .. cached_dec
        if cached_resp ~= "" then out = out .. "\n  >> Sua resposta: " .. cached_resp end
    end
    if cached_status ~= "" then out = out .. "\n\n" .. cached_status end
    if cached_vest ~= "" then out = out .. "\n\n" .. cached_vest end
    if cached_news ~= "" then out = out .. "\n\n" .. cached_news end
    return out
end

-- Procura `antes .. alvo .. depois` no executável e devolve o endereço do `alvo` (nil se não achar ou se cair fora
-- da imagem do jogo).
local function procurar(antes, alvo, depois)
    local a = memory.search_process(antes .. alvo .. depois)
    if a == nil then return nil end
    if type(a) ~= "number" then
        log("procura: endereco de tipo " .. type(a) .. ", ignorado")
        return nil
    end
    if a < IMAGEM_INI or a >= IMAGEM_FIM then
        log("procura: padrao achado fora da imagem do jogo, ignorado")
        return nil
    end
    return a + #antes
end

-- Uma correção de código: confere no endereço conhecido; senão procura pelo padrão com contexto (atualização do jogo).
-- Devolve o texto do estado.
local function corrigir(addr, orig, novo, antes, depois)
    local atual = memory.read(addr, #orig)
    if atual == novo then return "ATIVO (ja estava aplicado)" end
    local a = nil
    if atual == orig then
        a = addr
    else
        if procurar(antes, novo, depois) then return "ATIVO (ja estava aplicado, endereco novo)" end
        a = procurar(antes, orig, depois)
        if a then log("correcao: instrucao achada fora do endereco conhecido (jogo atualizado?)") end
    end
    if not a then return "NAO APLICADO: instrucao nao encontrada neste PES2021.exe" end
    memory.write(a, novo)
    if memory.read(a, #novo) == novo then
        return (a == addr) and "ATIVO (modo 1 aplicado pelo Sider)" or "ATIVO (modo 1 aplicado pelo Sider, endereco novo)"
    end
    return "NAO APLICADO: a escrita nao conferiu"
end

local function gravar_estado()
    local f = io.open("mercado_tecnico.txt", "w")
    if f then
        f:write(tecnico_estado .. " | adversario do usuario: " .. adv_estado .. "\n")
        f:close()
    end
end

local function gravar_tecnico(txt)
    tecnico_estado = txt
    gravar_estado()
    log("tecnico da IA: " .. txt)
end

local function gravar_adv(txt)
    adv_estado = txt
    gravar_estado()
    log("tecnico da IA (adversario do usuario): " .. txt)
end

local function adversario_modo1()
    -- contexto depois do trecho: 'mov [rbp+0x354], eax' (onde o modo é guardado)
    local r = corrigir(ADV_ADDR, ADV_ORIG, ADV_NOVO, "", "\x89\x85\x54\x03\x00\x00")
    gravar_adv(r)
    return r:sub(1, 5) == "ATIVO"
end

-- opções de cada partida (pesquisa do bônus do Lenda): registra e, se pedido, força a dificuldade
local function opcoes_partida(ctx, options)
    if type(options) ~= "table" then return end
    local partes = {}
    for k, v in pairs(options) do partes[#partes + 1] = tostring(k) .. "=" .. tostring(v) end
    table.sort(partes)
    local txt = "set_match_settings " .. table.concat(partes, " ")
    log(txt)
    if ponte_nota ~= nil then ponte_nota(txt) end
    local n = tonumber(read_file("mercado_ponte\\dificuldade_forcada.txt", 1))
    if n and options.difficulty ~= nil and n ~= options.difficulty then
        log("dificuldade forcada: " .. tostring(options.difficulty) .. " -> " .. tostring(n))
        if ponte_nota ~= nil then ponte_nota("dificuldade forcada " .. tostring(options.difficulty) .. " -> " .. tostring(n)) end
        options.difficulty = n
        return options
    end
end

local function tecnico_modo1()
    local r = corrigir(TECNICO_ADDR, TECNICO_MODO3, TECNICO_MODO1, TECNICO_ANTES, TECNICO_DEPOIS)
    gravar_tecnico(r)
    return r:sub(1, 5) == "ATIVO"
end

local function tecnico_de_novo(ctx, casa, fora)
    if ponte_nota ~= nil then
        ponte_nota("set_teams casa " .. tostring(casa) .. " fora " .. tostring(fora) ..
            " torneio " .. tostring(ctx.tournament_id) .. " estadio " .. tostring(ctx.stadium))
    end
    -- se o código ainda não estava pronto no init, tenta de novo quando os times de uma partida são definidos
    if tecnico_estado:sub(1, 5) ~= "ATIVO" then
        tecnico_modo1()
    end
    if adv_estado:sub(1, 5) ~= "ATIVO" then
        adversario_modo1()
    end
end

local function iniciar_ponte(ctx)
    if not ffi then
        log("ponte: ffi indisponivel (luajit.ext.enabled = 1 no sider.ini?)")
        return
    end
    local caminho = ctx.sider_dir .. "modules\\MercadoIA\\MercadoPonte.dll"
    local h = ffi.C.mia_LoadLibraryA(caminho)
    if h == nil then
        log("ponte: nao carregou " .. caminho .. " (erro " .. tostring(ffi.C.mia_GetLastError()) .. ")")
        return
    end
    local p = ffi.C.mia_GetProcAddress(h, "Ponte_Iniciar")
    if p == nil then
        log("ponte: a DLL nao tem Ponte_Iniciar")
        return
    end
    local r = ffi.cast("int (*)(void)", p)()
    log("ponte: " .. (r == 1 and "pronta" or ("falhou (" .. tostring(r) .. ")")))
    local pn = ffi.C.mia_GetProcAddress(h, "Ponte_Nota")
    if r == 1 and pn ~= nil then
        ponte_nota = ffi.cast("void (*)(const char*)", pn)
    end
end

function m.init(ctx)
    tecnico_modo1()
    adversario_modo1()
    iniciar_ponte(ctx)
    ctx.register("set_teams", tecnico_de_novo)
    ctx.register("set_match_settings", opcoes_partida)
    ctx.register("overlay_on", overlay_on)
    ctx.register("key_down", key_down)
end

return m
