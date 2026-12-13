// Leitura da Central do Técnico (central.py) pela API local — roda numa thread própria,
// nunca no quadro do jogo. Se a Central estiver fechada, só guarda o erro e tenta de novo.
#include "comum.h"
#include <winhttp.h>
#include <thread>
#include <cstdio>
#include "../third_party/nlohmann/json.hpp"

#pragma comment(lib, "winhttp.lib")

using json = nlohmann::json;

static std::mutex g_mx;
static Dados g_dados;
static std::atomic<bool> g_pedido{true};
std::atomic<bool> g_aberta{false};

Dados DadosAtuais() {
    std::lock_guard<std::mutex> lk(g_mx);
    return g_dados;
}

void PedirAtualizacao() { g_pedido = true; }

static bool BaixarEstado(std::string& corpo, std::string& erro) {
    corpo.clear();
    HINTERNET s = WinHttpOpen(L"CentralNoJogo/" CNJ_VERSAO, WINHTTP_ACCESS_TYPE_NO_PROXY,
                              WINHTTP_NO_PROXY_NAME, WINHTTP_NO_PROXY_BYPASS, 0);
    if (!s) { erro = "WinHttpOpen falhou"; return false; }
    WinHttpSetTimeouts(s, 2000, 2000, 5000, 15000);
    bool ok = false;
    HINTERNET c = WinHttpConnect(s, L"127.0.0.1", (INTERNET_PORT)g_cfg.porta, 0);
    HINTERNET r = c ? WinHttpOpenRequest(c, L"GET", L"/api/estado", nullptr, WINHTTP_NO_REFERER,
                                         WINHTTP_DEFAULT_ACCEPT_TYPES, 0) : nullptr;
    if (r && WinHttpSendRequest(r, WINHTTP_NO_ADDITIONAL_HEADERS, 0, WINHTTP_NO_REQUEST_DATA, 0, 0, 0)
          && WinHttpReceiveResponse(r, nullptr)) {
        DWORD status = 0, tam = sizeof(status);
        WinHttpQueryHeaders(r, WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER,
                            WINHTTP_HEADER_NAME_BY_INDEX, &status, &tam, WINHTTP_NO_HEADER_INDEX);
        DWORD disp = 0;
        while (WinHttpQueryDataAvailable(r, &disp) && disp > 0) {
            size_t ini = corpo.size();
            corpo.resize(ini + disp);
            DWORD lidos = 0;
            if (!WinHttpReadData(r, &corpo[ini], disp, &lidos)) break;
            corpo.resize(ini + lidos);
        }
        if (status == 200) ok = true;
        else { char b[64]; snprintf(b, sizeof b, "Central respondeu HTTP %lu", status); erro = b; }
    } else {
        erro = "Central do Técnico fechada (abra o central.py)";
    }
    if (r) WinHttpCloseHandle(r);
    if (c) WinHttpCloseHandle(c);
    WinHttpCloseHandle(s);
    return ok;
}

static std::string Txt(const json& j, const char* k) {
    auto it = j.find(k);
    if (it == j.end() || it->is_null()) return "";
    if (it->is_string()) return it->get<std::string>();
    return it->dump();
}
static int Int(const json& j, const char* k) {
    auto it = j.find(k);
    return (it != j.end() && it->is_number()) ? it->get<int>() : 0;
}
static double Num(const json& j, const char* k) {
    auto it = j.find(k);
    return (it != j.end() && it->is_number()) ? it->get<double>() : 0.0;
}
static std::string DataBr(const json& d) {   // [2037, 4, 11] -> "11/04/2037"
    if (!d.is_array() || d.size() < 3 || !d[0].is_number()) return "";
    char b[32];
    snprintf(b, sizeof b, "%02d/%02d/%04d", d[2].get<int>(), d[1].get<int>(), d[0].get<int>());
    return b;
}

static void Interpretar(const std::string& corpo, Dados& out) {
    json j = json::parse(corpo);
    out.time = Txt(j, "time");
    out.tecnico = Txt(j, "tecnico");
    out.gerado_em = Txt(j, "gerado_em");

    out.jogo = ProximoJogo{};
    if (j.contains("proximo_jogo") && j["proximo_jogo"].is_object()) {
        const json& p = j["proximo_jogo"];
        ProximoJogo& g = out.jogo;
        g.tem = true;
        g.competicao = Txt(p, "competicao");
        g.rodada = Int(p, "rodada");
        g.casa = Txt(p, "casa");
        g.fora = Txt(p, "fora");
        g.eu_casa = p.value("eu_casa", true);
        g.placar_provavel = Txt(p, "placar_provavel");
        if (p.contains("data")) g.data = DataBr(p["data"]);
        if (p.contains("prob") && p["prob"].is_object()) {
            g.p_casa = Int(p["prob"], "casa"); g.p_empate = Int(p["prob"], "empate"); g.p_fora = Int(p["prob"], "fora");
        }
        if (p.contains("forma") && p["forma"].is_object()) {
            g.forma_casa = Txt(p["forma"], "casa"); g.forma_fora = Txt(p["forma"], "fora");
        }
        if (p.contains("tabela") && p["tabela"].is_object()) {
            const json& t = p["tabela"];
            if (t.contains("casa") && t["casa"].is_object()) { g.pos_casa = Int(t["casa"], "pos"); g.pts_casa = Int(t["casa"], "pts"); }
            if (t.contains("fora") && t["fora"].is_object()) { g.pos_fora = Int(t["fora"], "pos"); g.pts_fora = Int(t["fora"], "pts"); }
        }
        if (p.contains("forca") && p["forca"].is_object()) {
            g.forca_casa = Num(p["forca"], "casa"); g.forca_fora = Num(p["forca"], "fora");
        }
    }

    out.noticias_rodada.clear();
    if (j.contains("noticias_rodada") && j["noticias_rodada"].is_array())
        for (auto& n : j["noticias_rodada"])
            if (n.is_string()) out.noticias_rodada.push_back(n.get<std::string>());

    out.noticias.clear();
    if (j.contains("noticias") && j["noticias"].is_array())
        for (auto& n : j["noticias"])
            if (n.is_object()) out.noticias.push_back({n.contains("data") ? DataBr(n["data"]) : "", Txt(n, "texto")});
}

static void Laco() {
    ULONGLONG ultima = 0;
    std::string corpo, erro;
    for (;;) {
        ULONGLONG agora = GetTickCount64();
        int intervalo = (g_aberta ? g_cfg.seg_atualiza_aberta : g_cfg.seg_atualiza_fechada) * 1000;
        if (g_pedido || ultima == 0 || agora - ultima >= (ULONGLONG)intervalo) {
            g_pedido = false;
            ultima = agora;
            erro.clear();
            Dados novo;
            bool ok = BaixarEstado(corpo, erro);
            if (ok) {
                try { Interpretar(corpo, novo); }
                catch (const std::exception& e) { ok = false; erro = std::string("resposta inválida: ") + e.what(); }
            }
            std::lock_guard<std::mutex> lk(g_mx);
            if (ok) {
                novo.ok = true;
                novo.lido_em = (DWORD)agora;
                novo.bytes = (int)corpo.size();
                g_dados = std::move(novo);
            } else {
                if (g_dados.erro != erro) Log("leitura: %s", erro.c_str());
                g_dados.erro = erro;    // mantém os últimos dados bons na tela
            }
        }
        Sleep(200);
    }
}

void IniciarLeitor() {
    std::thread(Laco).detach();
}
