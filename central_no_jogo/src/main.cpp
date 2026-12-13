// Central no Jogo — DLL carregada dentro do PES2021.exe pelo módulo CentralNoJogo.lua (Sider, ffi).
//
// Como funciona:
//  * Iniciar() (chamada pelo Lua, fora do DllMain) cria um D3D11 de mentira numa janela oculta só para
//    descobrir o endereço de IDXGISwapChain::Present no dxgi.dll e instala um gancho (MinHook) nele.
//    Isso acontece antes de o jogo criar a tela, então o Present do Sider fica encadeado com o nosso.
//  * Gancho em XInputGetState (xinput1_3.dll): com a Central aberta, o jogo (e o Sider) recebem o
//    controle "parado"; nós lemos o controle de verdade pela função original.
//  * A cada quadro: lê o controle, abre/fecha com o combo, e desenha a Central (Dear ImGui) por cima
//    da imagem do jogo antes de entregá-la à tela.
#include "comum.h"
#include <d3d11.h>
#include <dxgi.h>
#include <Xinput.h>
#include <cstdio>
#include <cstdarg>
#include <cmath>
#include <cctype>
#include <algorithm>
#include "../third_party/minhook/include/MinHook.h"
#include "../third_party/imgui/imgui.h"
#include "../third_party/imgui/backends/imgui_impl_dx11.h"

#pragma comment(lib, "d3d11.lib")
#pragma comment(lib, "dxgi.lib")

Config g_cfg;
std::wstring g_dir;
static HMODULE g_mod = nullptr;

// ---------------------------------------------------------------- registro
static std::mutex g_mx_log;
void Log(const char* fmt, ...) {
    std::lock_guard<std::mutex> lk(g_mx_log);
    FILE* f = _wfopen((g_dir + L"CentralNoJogo.log").c_str(), L"a");
    if (!f) return;
    SYSTEMTIME st; GetLocalTime(&st);
    fprintf(f, "%02d:%02d:%02d.%03d ", st.wHour, st.wMinute, st.wSecond, st.wMilliseconds);
    va_list ap; va_start(ap, fmt); vfprintf(f, fmt, ap); va_end(ap);
    fputc('\n', f);
    fclose(f);
}

// ---------------------------------------------------------------- configuração
static WORD BotaoPorNome(const std::string& n, bool& lt, bool& rt) {
    if (n == "A") return XINPUT_GAMEPAD_A;          if (n == "B") return XINPUT_GAMEPAD_B;
    if (n == "X") return XINPUT_GAMEPAD_X;          if (n == "Y") return XINPUT_GAMEPAD_Y;
    if (n == "LB") return XINPUT_GAMEPAD_LEFT_SHOULDER;
    if (n == "RB") return XINPUT_GAMEPAD_RIGHT_SHOULDER;
    if (n == "BACK" || n == "SELECT") return XINPUT_GAMEPAD_BACK;
    if (n == "START") return XINPUT_GAMEPAD_START;
    if (n == "L3" || n == "LS") return XINPUT_GAMEPAD_LEFT_THUMB;
    if (n == "R3" || n == "RS") return XINPUT_GAMEPAD_RIGHT_THUMB;
    if (n == "UP" || n == "CIMA") return XINPUT_GAMEPAD_DPAD_UP;
    if (n == "DOWN" || n == "BAIXO") return XINPUT_GAMEPAD_DPAD_DOWN;
    if (n == "LEFT" || n == "ESQUERDA") return XINPUT_GAMEPAD_DPAD_LEFT;
    if (n == "RIGHT" || n == "DIREITA") return XINPUT_GAMEPAD_DPAD_RIGHT;
    if (n == "LT") { lt = true; return 0; }
    if (n == "RT") { rt = true; return 0; }
    return 0;
}

static void LerConfig() {
    std::wstring ini = g_dir + L"CentralNoJogo.ini";
    g_cfg.porta = GetPrivateProfileIntW(L"central", L"porta", 8765, ini.c_str());
    g_cfg.seg_atualiza_aberta = std::max(2, (int)GetPrivateProfileIntW(L"central", L"atualizar_aberta_seg", 5, ini.c_str()));
    g_cfg.seg_atualiza_fechada = std::max(10, (int)GetPrivateProfileIntW(L"central", L"atualizar_fechada_seg", 60, ini.c_str()));
    wchar_t buf[128];
    GetPrivateProfileStringW(L"controle", L"combo", L"LB+RB+BACK", buf, 128, ini.c_str());
    char a[128]; WideCharToMultiByte(CP_UTF8, 0, buf, -1, a, sizeof a, nullptr, nullptr);
    g_cfg.combo_texto = a;
    g_cfg.combo_botoes = 0; g_cfg.combo_lt = g_cfg.combo_rt = false;
    std::string tok;
    for (const char* p = a;; ++p) {
        if (*p == '+' || *p == 0) {
            while (!tok.empty() && tok.back() == ' ') tok.pop_back();
            for (auto& ch : tok) ch = (char)toupper((unsigned char)ch);
            g_cfg.combo_botoes |= BotaoPorNome(tok, g_cfg.combo_lt, g_cfg.combo_rt);
            tok.clear();
            if (*p == 0) break;
        } else if (*p != ' ' || !tok.empty()) tok += *p;
    }
    if (!g_cfg.combo_botoes && !g_cfg.combo_lt && !g_cfg.combo_rt) {
        g_cfg.combo_botoes = XINPUT_GAMEPAD_LEFT_SHOULDER | XINPUT_GAMEPAD_RIGHT_SHOULDER | XINPUT_GAMEPAD_BACK;
        g_cfg.combo_texto = "LB+RB+BACK";
    }
    GetPrivateProfileStringW(L"teclado", L"tecla", L"0x78", buf, 128, ini.c_str());
    g_cfg.tecla = (int)wcstol(buf, nullptr, 0);
    GetPrivateProfileStringW(L"tela", L"escala", L"1.0", buf, 128, ini.c_str());
    g_cfg.escala = (float)_wtof(buf);
    if (g_cfg.escala < 0.5f || g_cfg.escala > 3.0f) g_cfg.escala = 1.0f;
    Log("config: porta=%d combo=%s (0x%04x lt=%d rt=%d) tecla=0x%02x escala=%.2f", g_cfg.porta,
        g_cfg.combo_texto.c_str(), g_cfg.combo_botoes, g_cfg.combo_lt, g_cfg.combo_rt, g_cfg.tecla, g_cfg.escala);
}

// ---------------------------------------------------------------- controle (XInput)
typedef DWORD(WINAPI* XInputGetState_t)(DWORD, XINPUT_STATE*);
static XInputGetState_t o_XInputGetState = nullptr;
// Bloqueio: enquanto aberta, e depois de fechar até o controle ficar solto (o B que fechou não vaza pro jogo).
static std::atomic<bool> g_bloquear{false};

static DWORD WINAPI hk_XInputGetState(DWORD idx, XINPUT_STATE* st) {
    DWORD r = o_XInputGetState(idx, st);
    if (r == ERROR_SUCCESS && st && g_bloquear) ZeroMemory(&st->Gamepad, sizeof(st->Gamepad));
    return r;
}

struct LeituraPad { WORD botoes = 0; BYTE lt = 0, rt = 0; SHORT ly = 0, ry = 0; bool algo = false; };
static std::atomic<WORD> g_sim_botoes{0};   // botões simulados (teste fora do jogo): valem por 1 quadro

static LeituraPad LerControles() {
    // Slot desconectado é lento no XInput: só reconsulta a cada 2 s.
    static ULONGLONG proxima[4] = {0, 0, 0, 0};
    static bool conectado[4] = {false, false, false, false};
    LeituraPad r;
    r.botoes = g_sim_botoes.exchange(0);
    if (!o_XInputGetState) return r;
    ULONGLONG agora = GetTickCount64();
    for (DWORD i = 0; i < 4; ++i) {
        if (!conectado[i] && agora < proxima[i]) continue;
        XINPUT_STATE st{};
        if (o_XInputGetState(i, &st) == ERROR_SUCCESS) {
            if (!conectado[i]) Log("controle %lu conectado (XInput)", i);
            conectado[i] = true;
            const XINPUT_GAMEPAD& g = st.Gamepad;
            r.botoes |= g.wButtons;
            r.lt = std::max(r.lt, g.bLeftTrigger);
            r.rt = std::max(r.rt, g.bRightTrigger);
            if (std::abs(g.sThumbLY) > std::abs(r.ly)) r.ly = g.sThumbLY;
            if (std::abs(g.sThumbRY) > std::abs(r.ry)) r.ry = g.sThumbRY;
        } else {
            if (conectado[i]) Log("controle %lu desconectado", i);
            conectado[i] = false;
            proxima[i] = agora + 2000;
        }
    }
    r.algo = r.botoes || r.lt > 60 || r.rt > 60 || std::abs(r.ly) > 12000 || std::abs(r.ry) > 12000;
    return r;
}

static float Eixo(SHORT v) {
    const float zona = 9000.0f;
    float f = (float)v;
    if (std::fabs(f) < zona) return 0.0f;
    return (f > 0 ? f - zona : f + zona) / (32767.0f - zona);
}

// ---------------------------------------------------------------- D3D11 / Present
typedef HRESULT(STDMETHODCALLTYPE* Present_t)(IDXGISwapChain*, UINT, UINT);
static Present_t o_Present = nullptr;

static IDXGISwapChain* g_sc = nullptr;
static ID3D11Device* g_dev = nullptr;
static ID3D11DeviceContext* g_ctx = nullptr;
static HWND g_hwnd = nullptr;
static bool g_imgui = false;
static float g_alpha = 0.0f;
static float g_fontes_para = 0.0f;   // altura da tela para a qual as fontes foram montadas
static ULONGLONG g_ultimo_quadro = 0;

static void DesligarImGui() {
    if (!g_imgui) return;
    ImGui_ImplDX11_Shutdown();
    ImGui::DestroyContext();
    g_imgui = false;
    if (g_ctx) { g_ctx->Release(); g_ctx = nullptr; }
    if (g_dev) { g_dev->Release(); g_dev = nullptr; }
    g_sc = nullptr;
}

static bool PrepararImGui(IDXGISwapChain* sc) {
    if (g_imgui && sc == g_sc) return true;
    DXGI_SWAP_CHAIN_DESC sd{};
    if (FAILED(sc->GetDesc(&sd)) || !sd.OutputWindow) return false;
    ID3D11Device* dev = nullptr;
    if (FAILED(sc->GetDevice(__uuidof(ID3D11Device), (void**)&dev)) || !dev) return false;
    if (g_imgui) {
        if (dev == g_dev) { g_sc = sc; g_hwnd = sd.OutputWindow; dev->Release(); return true; }
        Log("tela recriada com outro dispositivo: reiniciando a interface");
        DesligarImGui();
    }
    g_dev = dev;
    g_dev->GetImmediateContext(&g_ctx);
    g_sc = sc;
    g_hwnd = sd.OutputWindow;
    IMGUI_CHECKVERSION();
    ImGui::CreateContext();
    ImGuiIO& io = ImGui::GetIO();
    io.IniFilename = nullptr;
    io.LogFilename = nullptr;
    io.ConfigFlags |= ImGuiConfigFlags_NoMouse | ImGuiConfigFlags_NoMouseCursorChange;
    ImGui_ImplDX11_Init(g_dev, g_ctx);
    g_imgui = true;
    g_fontes_para = 0.0f;
    Log("interface pronta: janela %p, %ux%u, formato %d, %s", g_hwnd, sd.BufferDesc.Width, sd.BufferDesc.Height,
        (int)sd.BufferDesc.Format, sd.Windowed ? "janela" : "tela cheia");
    return true;
}

static DXGI_FORMAT FormatoVista(DXGI_FORMAT f) {
    switch (f) {
        case DXGI_FORMAT_R8G8B8A8_TYPELESS: return DXGI_FORMAT_R8G8B8A8_UNORM;
        case DXGI_FORMAT_B8G8R8A8_TYPELESS: return DXGI_FORMAT_B8G8R8A8_UNORM;
        case DXGI_FORMAT_R10G10B10A2_TYPELESS: return DXGI_FORMAT_R10G10B10A2_UNORM;
        case DXGI_FORMAT_R16G16B16A16_TYPELESS: return DXGI_FORMAT_R16G16B16A16_FLOAT;
        default: return f;
    }
}

static void Quadro(IDXGISwapChain* sc) {
    ULONGLONG agora = GetTickCount64();
    float dt = g_ultimo_quadro ? (float)(agora - g_ultimo_quadro) / 1000.0f : 1.0f / 60.0f;
    if (dt <= 0.0f || dt > 0.25f) dt = 1.0f / 60.0f;
    g_ultimo_quadro = agora;
    static IDXGISwapChain* visto = nullptr;
    if (sc != visto) {   // janela do jogo (para a tecla só valer com o jogo em primeiro plano)
        DXGI_SWAP_CHAIN_DESC sd{};
        if (SUCCEEDED(sc->GetDesc(&sd))) { g_hwnd = sd.OutputWindow; visto = sc; }
    }

    // ---- entrada
    static WORD ant_botoes = 0;
    static bool ant_combo = false, ant_tecla = false;
    LeituraPad pad = LerControles();
    bool combo = (g_cfg.combo_botoes || g_cfg.combo_lt || g_cfg.combo_rt)
              && (pad.botoes & g_cfg.combo_botoes) == g_cfg.combo_botoes
              && (!g_cfg.combo_lt || pad.lt > 128) && (!g_cfg.combo_rt || pad.rt > 128);
    bool tecla = g_cfg.tecla && GetForegroundWindow() == g_hwnd && (GetAsyncKeyState(g_cfg.tecla) & 0x8000);
    Controle c;
    c.botoes = pad.botoes;
    c.apertou = pad.botoes & ~ant_botoes;
    c.ly = Eixo(pad.ly);
    c.ry = Eixo(pad.ry);
    ant_botoes = pad.botoes;

    bool alternar = (combo && !ant_combo) || (tecla && !ant_tecla);
    ant_combo = combo; ant_tecla = tecla;
    bool aberta = g_aberta;
    if (aberta && !alternar && (c.apertou & XINPUT_GAMEPAD_B)) alternar = true;
    if (alternar) {
        aberta = !aberta;
        g_aberta = aberta;
        if (aberta) { g_bloquear = true; PedirAtualizacao(); c.apertou = 0; }
        Log(aberta ? "Central aberta" : "Central fechada");
    }
    if (!aberta && g_bloquear && !pad.algo) g_bloquear = false;   // só devolve o controle solto

    // ---- animação (some rápido, aparece rápido)
    float alvo = aberta ? 1.0f : 0.0f;
    float passo = dt / 0.12f;
    g_alpha = g_alpha < alvo ? std::min(alvo, g_alpha + passo) : std::max(alvo, g_alpha - passo);
    if (g_alpha <= 0.0f) return;

    if (!PrepararImGui(sc)) return;

    // ---- alvo de desenho: a imagem que o jogo vai apresentar
    ID3D11Texture2D* bb = nullptr;
    if (FAILED(sc->GetBuffer(0, __uuidof(ID3D11Texture2D), (void**)&bb)) || !bb) return;
    D3D11_TEXTURE2D_DESC td{};
    bb->GetDesc(&td);
    D3D11_RENDER_TARGET_VIEW_DESC rd{};
    rd.Format = FormatoVista(td.Format);
    rd.ViewDimension = td.SampleDesc.Count > 1 ? D3D11_RTV_DIMENSION_TEXTURE2DMS : D3D11_RTV_DIMENSION_TEXTURE2D;
    ID3D11RenderTargetView* rtv = nullptr;
    HRESULT hr = g_dev->CreateRenderTargetView(bb, &rd, &rtv);
    bb->Release();
    if (FAILED(hr) || !rtv) {
        static bool avisou = false;
        if (!avisou) { Log("não consegui desenhar na tela (hr=0x%08lx, formato %d)", hr, (int)td.Format); avisou = true; }
        return;
    }

    if (g_fontes_para != (float)td.Height) {
        CarregarFontes((float)td.Height);
        ImGui_ImplDX11_InvalidateDeviceObjects();   // remonta a textura das letras
        g_fontes_para = (float)td.Height;
    }

    ImGuiIO& io = ImGui::GetIO();
    io.DisplaySize = ImVec2((float)td.Width, (float)td.Height);
    io.DeltaTime = dt;
    ImGui_ImplDX11_NewFrame();
    ImGui::NewFrame();
    DesenharCentral(c, dt, g_alpha);
    ImGui::Render();

    ID3D11RenderTargetView* ant_rtv[D3D11_SIMULTANEOUS_RENDER_TARGET_COUNT] = {};
    ID3D11DepthStencilView* ant_dsv = nullptr;
    g_ctx->OMGetRenderTargets(D3D11_SIMULTANEOUS_RENDER_TARGET_COUNT, ant_rtv, &ant_dsv);
    g_ctx->OMSetRenderTargets(1, &rtv, nullptr);
    ImGui_ImplDX11_RenderDrawData(ImGui::GetDrawData());
    g_ctx->OMSetRenderTargets(D3D11_SIMULTANEOUS_RENDER_TARGET_COUNT, ant_rtv, ant_dsv);
    for (auto* v : ant_rtv) if (v) v->Release();
    if (ant_dsv) ant_dsv->Release();
    rtv->Release();
}

static HRESULT STDMETHODCALLTYPE hk_Present(IDXGISwapChain* sc, UINT sync, UINT flags) {
    if (!(flags & DXGI_PRESENT_TEST)) {
        static bool primeiro = true;
        if (primeiro) { primeiro = false; Log("primeiro quadro do jogo recebido (swapchain %p)", sc); }
        __try { Quadro(sc); }
        __except (EXCEPTION_EXECUTE_HANDLER) {
            static int erros = 0;
            if (erros++ < 5) Log("ERRO dentro do quadro (código 0x%08lx) — a Central se desliga neste quadro", GetExceptionCode());
        }
    }
    return o_Present(sc, sync, flags);
}

// ---------------------------------------------------------------- instalação dos ganchos
static void* EnderecoPresent() {
    WNDCLASSEXW wc{sizeof(wc)};
    wc.lpfnWndProc = DefWindowProcW;
    wc.hInstance = g_mod;
    wc.lpszClassName = L"CentralNoJogo_Fantasma";
    RegisterClassExW(&wc);
    HWND w = CreateWindowExW(0, wc.lpszClassName, L"", WS_OVERLAPPED, 0, 0, 64, 64, nullptr, nullptr, g_mod, nullptr);
    if (!w) { Log("CreateWindowEx falhou (%lu)", GetLastError()); return nullptr; }
    DXGI_SWAP_CHAIN_DESC sd{};
    sd.BufferCount = 1;
    sd.BufferDesc.Width = 64; sd.BufferDesc.Height = 64;
    sd.BufferDesc.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
    sd.BufferUsage = DXGI_USAGE_RENDER_TARGET_OUTPUT;
    sd.OutputWindow = w;
    sd.SampleDesc.Count = 1;
    sd.Windowed = TRUE;
    sd.SwapEffect = DXGI_SWAP_EFFECT_DISCARD;
    IDXGISwapChain* sc = nullptr; ID3D11Device* dev = nullptr; ID3D11DeviceContext* ctx = nullptr;
    D3D_FEATURE_LEVEL nivel = D3D_FEATURE_LEVEL_11_0, obtido{};
    HRESULT hr = D3D11CreateDeviceAndSwapChain(nullptr, D3D_DRIVER_TYPE_HARDWARE, nullptr, 0, &nivel, 1,
                                               D3D11_SDK_VERSION, &sd, &sc, &dev, &obtido, &ctx);
    void* p = nullptr;
    if (SUCCEEDED(hr) && sc) {
        p = (*reinterpret_cast<void***>(sc))[8];   // IDXGISwapChain::Present
    } else {
        Log("D3D11CreateDeviceAndSwapChain falhou (0x%08lx)", hr);
    }
    if (sc) sc->Release();
    if (ctx) ctx->Release();
    if (dev) dev->Release();
    DestroyWindow(w);
    UnregisterClassW(wc.lpszClassName, g_mod);
    return p;
}

static const char* NomeModulo(void* p) {
    static char nome[MAX_PATH];
    HMODULE m = nullptr;
    nome[0] = 0;
    if (GetModuleHandleExA(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
                           (LPCSTR)p, &m) && m) {
        GetModuleFileNameA(m, nome, MAX_PATH);
        const char* b = strrchr(nome, '\\');
        return b ? b + 1 : nome;
    }
    return "?";
}

static std::atomic<int> g_estado{0};   // 0 = não iniciada, 1 = ok, <0 = falhou

extern "C" __declspec(dllexport) int CentralNoJogo_Iniciar() {
    if (g_estado != 0) return g_estado;
    Log("==== Central no Jogo v" CNJ_VERSAO " iniciando (processo %lu)", GetCurrentProcessId());
    LerConfig();
    MH_STATUS s = MH_Initialize();
    if (s != MH_OK && s != MH_ERROR_ALREADY_INITIALIZED) { Log("MH_Initialize: %s", MH_StatusToString(s)); return g_estado = -1; }

    // controle
    HMODULE xi = GetModuleHandleW(L"xinput1_3.dll");
    if (!xi) xi = LoadLibraryW(L"xinput1_3.dll");
    void* alvo_xi = xi ? (void*)GetProcAddress(xi, "XInputGetState") : nullptr;
    if (alvo_xi && MH_CreateHook(alvo_xi, (void*)&hk_XInputGetState, (void**)&o_XInputGetState) == MH_OK
        && MH_EnableHook(alvo_xi) == MH_OK) {
        Log("gancho XInputGetState ok (%p, %s)", alvo_xi, NomeModulo(alvo_xi));
    } else {
        Log("AVISO: sem gancho no XInputGetState — o jogo vai receber o controle com a Central aberta");
        if (alvo_xi && !o_XInputGetState) o_XInputGetState = (XInputGetState_t)alvo_xi;
    }

    // tela
    void* alvo_p = EnderecoPresent();
    if (!alvo_p) return g_estado = -2;
    s = MH_CreateHook(alvo_p, (void*)&hk_Present, (void**)&o_Present);
    if (s == MH_OK) s = MH_EnableHook(alvo_p);
    if (s != MH_OK) { Log("gancho Present falhou: %s", MH_StatusToString(s)); return g_estado = -3; }
    Log("gancho Present ok (%p, %s)", alvo_p, NomeModulo(alvo_p));

    IniciarLeitor();
    Log("pronta: abra com %s no controle%s", g_cfg.combo_texto.c_str(), g_cfg.tecla ? " ou com a tecla configurada" : "");
    return g_estado = 1;
}

// Para testes e diagnóstico: abre/fecha sem o controle, e simula botões por um quadro.
extern "C" __declspec(dllexport) void CentralNoJogo_Abrir(int aberta) {
    g_aberta = aberta != 0;
    if (aberta) { g_bloquear = true; PedirAtualizacao(); }
}
extern "C" __declspec(dllexport) void CentralNoJogo_SimularBotoes(int botoes) { g_sim_botoes = (WORD)botoes; }

BOOL APIENTRY DllMain(HMODULE h, DWORD motivo, LPVOID) {
    if (motivo == DLL_PROCESS_ATTACH) {
        g_mod = h;
        DisableThreadLibraryCalls(h);
        wchar_t p[MAX_PATH];
        GetModuleFileNameW(h, p, MAX_PATH);
        g_dir = p;
        g_dir = g_dir.substr(0, g_dir.find_last_of(L'\\') + 1);
    }
    return TRUE;
}
