-- Central no Jogo — autor: William (https://github.com/WilliamProgramadorBR)
-- CentralNoJogo.lua
-- Carrega a CentralNoJogo.dll (modules\CentralNoJogo\) dentro do jogo e chama a inicialização dela.
-- A DLL desenha a Central do Técnico por cima do jogo e lê o controle; os dados vêm do central.py
-- (127.0.0.1:8765). Este módulo não lê nem escreve memória do jogo.
-- Abrir/fechar: LB + RB + BACK no controle (ou F9). Configuração: modules\CentralNoJogo\CentralNoJogo.ini
-- Registro da DLL: modules\CentralNoJogo\CentralNoJogo.log
-- Precisa de luajit.ext.enabled = 1 no sider.ini (para o ffi).

local m = { version = "0.1" }

local ffi = require("ffi")
-- nomes próprios (cnj_*) para não colidir com declarações de outros módulos
ffi.cdef [[
void* cnj_LoadLibraryA(const char* nome) __asm__("LoadLibraryA");
void* cnj_GetProcAddress(void* modulo, const char* nome) __asm__("GetProcAddress");
uint32_t cnj_GetLastError(void) __asm__("GetLastError");
]]

function m.init(ctx)
    local caminho = ctx.sider_dir .. "modules\\CentralNoJogo\\CentralNoJogo.dll"
    local h = ffi.C.cnj_LoadLibraryA(caminho)
    if h == nil then
        log("Central no Jogo: não carregou " .. caminho .. " (erro " .. tostring(ffi.C.cnj_GetLastError()) .. ")")
        return
    end
    local p = ffi.C.cnj_GetProcAddress(h, "CentralNoJogo_Iniciar")
    if p == nil then
        log("Central no Jogo: a DLL não tem CentralNoJogo_Iniciar")
        return
    end
    local r = ffi.cast("int (*)(void)", p)()
    if r == 1 then
        log("Central no Jogo v" .. m.version .. ": pronta (LB+RB+BACK abre)")
    else
        log("Central no Jogo: falhou ao iniciar (código " .. tostring(r) .. ") — veja CentralNoJogo.log")
    end
end

return m
