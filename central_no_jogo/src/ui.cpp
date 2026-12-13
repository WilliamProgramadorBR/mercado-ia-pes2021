// Central no Jogo — desenho da interface (Dear ImGui), comandada só pelo controle.
//   LB / RB  troca de aba        D-pad ou analógicos  rola
//   Y        atualiza agora      B                    fecha
#include "comum.h"
#include <Xinput.h>
#include <cstdio>
#include <cmath>
#include <algorithm>
#include "../third_party/imgui/imgui.h"

static ImFont* g_f_normal = nullptr;
static ImFont* g_f_titulo = nullptr;
static ImFont* g_f_pequena = nullptr;
static float g_s = 1.0f;   // escala geral (1.0 = 1080p)

// Faixas de caracteres: latim + acentos, travessão/aspas/reticências, setas, bolinhas e quadrados.
static const ImWchar FAIXAS[] = {
    0x0020, 0x00FF, 0x0100, 0x017F, 0x2010, 0x205E, 0x20AC, 0x20AC,
    0x2190, 0x21FF, 0x2500, 0x25FF, 0x2600, 0x26FF, 0,
};

static ImFont* Fonte(const char* arquivo, float px) {
    char caminho[MAX_PATH];
    snprintf(caminho, sizeof caminho, "C:\\Windows\\Fonts\\%s", arquivo);
    ImFontConfig cfg;
    cfg.OversampleH = 2;
    cfg.PixelSnapH = true;
    ImFont* f = nullptr;
    if (GetFileAttributesA(caminho) != INVALID_FILE_ATTRIBUTES)
        f = ImGui::GetIO().Fonts->AddFontFromFileTTF(caminho, px, &cfg, FAIXAS);
    if (!f) {
        Log("fonte %s não encontrada: usando a padrão", arquivo);
        ImFontConfig c2; c2.SizePixels = px;
        f = ImGui::GetIO().Fonts->AddFontDefault(&c2);
    }
    return f;
}

void CarregarFontes(float altura) {
    g_s = std::max(0.6f, altura / 1080.0f) * g_cfg.escala;
    ImGuiIO& io = ImGui::GetIO();
    io.Fonts->Clear();
    g_f_normal = Fonte("segoeui.ttf", 26.0f * g_s);
    g_f_titulo = Fonte("segoeuib.ttf", 40.0f * g_s);
    g_f_pequena = Fonte("segoeui.ttf", 21.0f * g_s);
    io.FontDefault = g_f_normal;

    ImGuiStyle& st = ImGui::GetStyle();
    st = ImGuiStyle();
    ImGui::StyleColorsDark(&st);
    st.WindowRounding = 14.0f;
    st.ChildRounding = 10.0f;
    st.FrameRounding = 8.0f;
    st.WindowBorderSize = 0.0f;
    st.ChildBorderSize = 0.0f;
    st.WindowPadding = ImVec2(28, 22);
    st.ItemSpacing = ImVec2(12, 10);
    st.ScrollbarSize = 10.0f;
    st.ScrollbarRounding = 6.0f;
    st.ScaleAllSizes(g_s);
    ImVec4* c = st.Colors;
    c[ImGuiCol_WindowBg] = ImVec4(0.055f, 0.063f, 0.086f, 0.96f);
    c[ImGuiCol_ChildBg] = ImVec4(0.09f, 0.10f, 0.13f, 0.85f);
    c[ImGuiCol_Text] = ImVec4(0.93f, 0.94f, 0.96f, 1.0f);
    c[ImGuiCol_TextDisabled] = ImVec4(0.58f, 0.61f, 0.68f, 1.0f);
    c[ImGuiCol_Separator] = ImVec4(1, 1, 1, 0.10f);
    c[ImGuiCol_ScrollbarBg] = ImVec4(0, 0, 0, 0);
    c[ImGuiCol_ScrollbarGrab] = ImVec4(1, 1, 1, 0.22f);
    c[ImGuiCol_TableBorderLight] = ImVec4(1, 1, 1, 0.06f);
    c[ImGuiCol_TableRowBgAlt] = ImVec4(1, 1, 1, 0.03f);
    Log("fontes montadas para %.0f px de altura (escala %.2f)", altura, g_s);
}

// ---------------------------------------------------------------- cores
static const ImU32 COR_DESTAQUE = IM_COL32(226, 58, 62, 255);    // vermelho do clube
static const ImU32 COR_VITORIA = IM_COL32(46, 184, 114, 255);
static const ImU32 COR_EMPATE = IM_COL32(150, 156, 170, 255);
static const ImU32 COR_DERROTA = IM_COL32(222, 82, 82, 255);
static const ImU32 COR_AVISO = IM_COL32(236, 178, 60, 255);
static ImVec4 V4(ImU32 c) { return ImGui::ColorConvertU32ToFloat4(c); }

// ---------------------------------------------------------------- utilidades de desenho
static void TextoCentro(const char* t, ImFont* f = nullptr, ImU32 cor = 0) {
    if (f) ImGui::PushFont(f);
    float w = ImGui::CalcTextSize(t).x;
    float av = ImGui::GetContentRegionAvail().x;
    ImGui::SetCursorPosX(ImGui::GetCursorPosX() + std::max(0.0f, (av - w) * 0.5f));
    if (cor) ImGui::PushStyleColor(ImGuiCol_Text, cor);
    ImGui::TextUnformatted(t);
    if (cor) ImGui::PopStyleColor();
    if (f) ImGui::PopFont();
}

static void TextoQuebrado(const std::string& t) {
    ImGui::PushTextWrapPos(0.0f);
    ImGui::TextUnformatted(t.c_str());
    ImGui::PopTextWrapPos();
}

static void Secao(const char* t) {
    ImGui::Dummy(ImVec2(0, 6 * g_s));
    ImGui::PushFont(g_f_pequena);
    ImGui::PushStyleColor(ImGuiCol_Text, COR_DESTAQUE);
    ImGui::TextUnformatted(t);
    ImGui::PopStyleColor();
    ImGui::PopFont();
    ImGui::Separator();
}

// Bolinhas V/E/D da forma recente.
static void Forma(const std::string& f, bool alinhar_direita) {
    float lado = 30 * g_s, esp = 6 * g_s;
    int n = (int)f.size();
    float total = n * lado + std::max(0, n - 1) * esp;
    if (alinhar_direita) ImGui::SetCursorPosX(ImGui::GetCursorPosX() + std::max(0.0f, ImGui::GetContentRegionAvail().x - total));
    ImVec2 p = ImGui::GetCursorScreenPos();
    ImDrawList* dl = ImGui::GetWindowDrawList();
    ImGui::PushFont(g_f_pequena);
    for (int i = 0; i < n; ++i) {
        char ch = f[i];
        ImU32 cor = ch == 'V' ? COR_VITORIA : ch == 'E' ? COR_EMPATE : ch == 'D' ? COR_DERROTA : IM_COL32(90, 90, 90, 255);
        ImVec2 a(p.x + i * (lado + esp), p.y), b(a.x + lado, a.y + lado);
        dl->AddRectFilled(a, b, cor, 6 * g_s);
        char s[2] = {ch, 0};
        ImVec2 ts = ImGui::CalcTextSize(s);
        dl->AddText(ImVec2(a.x + (lado - ts.x) * 0.5f, a.y + (lado - ts.y) * 0.5f), IM_COL32_WHITE, s);
    }
    ImGui::PopFont();
    ImGui::Dummy(ImVec2(total, lado));
}

// Barra com as três probabilidades.
static void BarraProb(const ProximoJogo& g) {
    float w = ImGui::GetContentRegionAvail().x, h = 16 * g_s;
    ImVec2 p = ImGui::GetCursorScreenPos();
    ImDrawList* dl = ImGui::GetWindowDrawList();
    int tot = std::max(1, g.p_casa + g.p_empate + g.p_fora);
    float x1 = p.x + w * g.p_casa / tot, x2 = x1 + w * g.p_empate / tot;
    ImU32 c_casa = g.eu_casa ? COR_VITORIA : COR_DERROTA, c_fora = g.eu_casa ? COR_DERROTA : COR_VITORIA;
    dl->AddRectFilled(p, ImVec2(p.x + w, p.y + h), IM_COL32(255, 255, 255, 20), h * 0.5f);
    if (g.p_casa) dl->AddRectFilled(p, ImVec2(x1, p.y + h), c_casa, h * 0.5f, ImDrawFlags_RoundCornersLeft);
    if (g.p_empate) dl->AddRectFilled(ImVec2(x1, p.y), ImVec2(x2, p.y + h), COR_EMPATE);
    if (g.p_fora) dl->AddRectFilled(ImVec2(x2, p.y), ImVec2(p.x + w, p.y + h), c_fora, h * 0.5f, ImDrawFlags_RoundCornersRight);
    ImGui::Dummy(ImVec2(w, h));
    char a[64], b[64], c[64];
    snprintf(a, sizeof a, "%s %d%%", g.casa.c_str(), g.p_casa);
    snprintf(b, sizeof b, "Empate %d%%", g.p_empate);
    snprintf(c, sizeof c, "%d%% %s", g.p_fora, g.fora.c_str());
    ImGui::PushFont(g_f_pequena);
    float y = ImGui::GetCursorPosY();
    ImGui::TextUnformatted(a);
    ImGui::SetCursorPosY(y);
    ImGui::SetCursorPosX(ImGui::GetCursorPosX() + (w - ImGui::CalcTextSize(b).x) * 0.5f);
    ImGui::TextDisabled("%s", b);
    ImGui::SetCursorPosY(y);
    ImGui::SetCursorPosX(ImGui::GetCursorPosX() + w - ImGui::CalcTextSize(c).x);
    ImGui::TextUnformatted(c);
    ImGui::PopFont();
}

// ---------------------------------------------------------------- abas
static void AbaJogo(const Dados& d) {
    const ProximoJogo& g = d.jogo;
    if (!g.tem) { ImGui::TextDisabled("Nenhum jogo marcado no calendário da Central."); return; }
    std::string topo = g.competicao;
    if (g.rodada) topo += "  ·  Rodada " + std::to_string(g.rodada);
    if (!g.data.empty()) topo += "  ·  " + g.data;
    ImGui::Dummy(ImVec2(0, 8 * g_s));
    ImGui::PushFont(g_f_pequena);
    TextoCentro(topo.c_str(), nullptr, ImGui::GetColorU32(ImGuiCol_TextDisabled));
    ImGui::PopFont();

    // placar dos nomes: o nosso time em destaque
    ImGui::PushFont(g_f_titulo);
    float wc = ImGui::CalcTextSize(g.casa.c_str()).x, wx = ImGui::CalcTextSize("  x  ").x, wf = ImGui::CalcTextSize(g.fora.c_str()).x;
    float av = ImGui::GetContentRegionAvail().x;
    ImGui::SetCursorPosX(ImGui::GetCursorPosX() + std::max(0.0f, (av - wc - wx - wf) * 0.5f));
    ImGui::TextColored(V4(g.eu_casa ? COR_DESTAQUE : IM_COL32_WHITE), "%s", g.casa.c_str());
    ImGui::SameLine(0, 0); ImGui::TextDisabled("  x  ");
    ImGui::SameLine(0, 0); ImGui::TextColored(V4(!g.eu_casa ? COR_DESTAQUE : IM_COL32_WHITE), "%s", g.fora.c_str());
    ImGui::PopFont();
    ImGui::Dummy(ImVec2(0, 10 * g_s));

    Secao("CHANCES (modelo da Central)");
    BarraProb(g);

    Secao("COMPARATIVO");
    if (ImGui::BeginTable("cmp", 3, ImGuiTableFlags_RowBg | ImGuiTableFlags_PadOuterX)) {
        ImGui::TableSetupColumn("a", ImGuiTableColumnFlags_WidthStretch, 1.0f);
        ImGui::TableSetupColumn("m", ImGuiTableColumnFlags_WidthFixed, 220 * g_s);
        ImGui::TableSetupColumn("b", ImGuiTableColumnFlags_WidthStretch, 1.0f);
        auto linha = [](const char* rot, const std::string& a, const std::string& b) {
            ImGui::TableNextRow();
            ImGui::TableSetColumnIndex(0);
            ImGui::TextUnformatted(a.c_str());
            ImGui::TableSetColumnIndex(1);
            TextoCentro(rot, g_f_pequena, ImGui::GetColorU32(ImGuiCol_TextDisabled));
            ImGui::TableSetColumnIndex(2);
            ImGui::SetCursorPosX(ImGui::GetCursorPosX() + ImGui::GetContentRegionAvail().x - ImGui::CalcTextSize(b.c_str()).x);
            ImGui::TextUnformatted(b.c_str());
        };
        char a[32], b[32];
        if (g.pos_casa || g.pos_fora) {
            snprintf(a, sizeof a, "%dº", g.pos_casa); snprintf(b, sizeof b, "%dº", g.pos_fora);
            linha("Posição", a, b);
            linha("Pontos", std::to_string(g.pts_casa), std::to_string(g.pts_fora));
        }
        if (g.forca_casa > 0 || g.forca_fora > 0) {
            snprintf(a, sizeof a, "%.1f", g.forca_casa); snprintf(b, sizeof b, "%.1f", g.forca_fora);
            linha("Força", a, b);
        }
        if (!g.forma_casa.empty() || !g.forma_fora.empty()) {
            ImGui::TableNextRow();
            ImGui::TableSetColumnIndex(0); Forma(g.forma_casa, false);
            ImGui::TableSetColumnIndex(1); TextoCentro("Forma", g_f_pequena, ImGui::GetColorU32(ImGuiCol_TextDisabled));
            ImGui::TableSetColumnIndex(2); Forma(g.forma_fora, true);
        }
        ImGui::EndTable();
    }
    if (!g.placar_provavel.empty()) {
        ImGui::Dummy(ImVec2(0, 8 * g_s));
        TextoCentro(("Placar provável:  " + g.placar_provavel).c_str(), g_f_pequena, ImGui::GetColorU32(ImGuiCol_TextDisabled));
    }
}

static void AbaNoticias(const Dados& d) {
    if (!d.noticias_rodada.empty()) {
        Secao("DA RODADA");
        for (auto& n : d.noticias_rodada) {
            ImGui::TextColored(V4(COR_DESTAQUE), "•");
            ImGui::SameLine();
            TextoQuebrado(n);
        }
    }
    Secao("ÚLTIMAS NOTÍCIAS");
    if (d.noticias.empty()) ImGui::TextDisabled("Sem notícias por enquanto.");
    std::string ultima_data;
    for (auto& n : d.noticias) {
        if (n.data != ultima_data) {
            ImGui::Dummy(ImVec2(0, 4 * g_s));
            ImGui::PushFont(g_f_pequena);
            ImGui::TextDisabled("%s", n.data.c_str());
            ImGui::PopFont();
            ultima_data = n.data;
        }
        TextoQuebrado(n.texto);
    }
}

static void AbaSistema(const Dados& d, float fps) {
    Secao("CENTRAL NO JOGO");
    ImGui::Text("Versão %s", CNJ_VERSAO);
    ImGui::Text("Abrir/fechar: %s no controle%s", g_cfg.combo_texto.c_str(), g_cfg.tecla ? "  (ou a tecla do .ini)" : "");
    ImGui::Text("Tela: %.0f x %.0f   ·   %.0f quadros/s", ImGui::GetIO().DisplaySize.x, ImGui::GetIO().DisplaySize.y, fps);
    Secao("CONEXÃO COM A CENTRAL DO TÉCNICO");
    ImGui::Text("Endereço: 127.0.0.1:%d", g_cfg.porta);
    if (d.ok) {
        ImGui::Text("Última leitura: há %lu s  (%d KB)", (GetTickCount() - d.lido_em) / 1000, d.bytes / 1024);
        ImGui::Text("Estado gerado em: %s", d.gerado_em.c_str());
        ImGui::Text("Carreira: %s  ·  técnico %s", d.time.c_str(), d.tecnico.c_str());
    }
    if (!d.erro.empty()) { ImGui::PushStyleColor(ImGuiCol_Text, COR_AVISO); TextoQuebrado(d.erro); ImGui::PopStyleColor(); }
}

// ---------------------------------------------------------------- janela
static const char* ABAS[] = {"Próximo jogo", "Notícias", "Sistema"};
static const int N_ABAS = 3;

void DesenharCentral(const Controle& c, float dt, float alpha) {
    static int aba = 0;
    static float rolagem[N_ABAS] = {};
    static float fps = 60.0f;
    fps = fps * 0.95f + (1.0f / std::max(dt, 0.001f)) * 0.05f;

    if (c.apertou & XINPUT_GAMEPAD_RIGHT_SHOULDER) aba = (aba + 1) % N_ABAS;
    if (c.apertou & XINPUT_GAMEPAD_LEFT_SHOULDER) aba = (aba + N_ABAS - 1) % N_ABAS;
    if (c.apertou & XINPUT_GAMEPAD_Y) PedirAtualizacao();
    float vel = 0.0f;   // px/s (positivo = desce)
    if (c.botoes & XINPUT_GAMEPAD_DPAD_DOWN) vel += 900.0f;
    if (c.botoes & XINPUT_GAMEPAD_DPAD_UP) vel -= 900.0f;
    vel -= c.ly * 1300.0f + c.ry * 2200.0f;
    rolagem[aba] += vel * g_s * dt;

    Dados d = DadosAtuais();
    ImGuiIO& io = ImGui::GetIO();
    ImGui::PushStyleVar(ImGuiStyleVar_Alpha, alpha);

    // escurece o jogo atrás
    ImGui::GetBackgroundDrawList()->AddRectFilled(ImVec2(0, 0), io.DisplaySize, IM_COL32(0, 0, 0, (int)(110 * alpha)));

    ImVec2 tam(std::min(io.DisplaySize.x * 0.76f, 1500.0f * g_s), io.DisplaySize.y * 0.84f);
    ImGui::SetNextWindowPos(ImVec2(io.DisplaySize.x * 0.5f, io.DisplaySize.y * 0.5f + (1.0f - alpha) * 30 * g_s), ImGuiCond_Always, ImVec2(0.5f, 0.5f));
    ImGui::SetNextWindowSize(tam, ImGuiCond_Always);
    ImGui::Begin("##central", nullptr, ImGuiWindowFlags_NoDecoration | ImGuiWindowFlags_NoMove | ImGuiWindowFlags_NoSavedSettings |
                                           ImGuiWindowFlags_NoNav | ImGuiWindowFlags_NoFocusOnAppearing | ImGuiWindowFlags_NoInputs);

    // faixa de destaque no topo
    ImVec2 wp = ImGui::GetWindowPos();
    ImGui::GetWindowDrawList()->AddRectFilled(wp, ImVec2(wp.x + tam.x, wp.y + 6 * g_s), COR_DESTAQUE, ImGui::GetStyle().WindowRounding, ImDrawFlags_RoundCornersTop);

    // cabeçalho
    ImGui::PushFont(g_f_titulo);
    ImGui::TextUnformatted("CENTRAL DO TÉCNICO");
    ImGui::PopFont();
    if (d.ok) {
        std::string q = d.time + "  ·  " + d.tecnico;
        ImGui::SameLine();
        float x = ImGui::GetWindowContentRegionMax().x - ImGui::CalcTextSize(q.c_str()).x;
        ImGui::SetCursorPosX(x);
        ImGui::SetCursorPosY(ImGui::GetCursorPosY() + 10 * g_s);
        ImGui::TextDisabled("%s", q.c_str());
    }

    // abas
    ImGui::Dummy(ImVec2(0, 2 * g_s));
    ImGui::PushFont(g_f_pequena);
    ImGui::TextDisabled("LB");
    ImGui::PopFont();
    for (int i = 0; i < N_ABAS; ++i) {
        ImGui::SameLine(0, 26 * g_s);
        ImVec2 p = ImGui::GetCursorScreenPos();
        ImVec2 ts = ImGui::CalcTextSize(ABAS[i]);
        if (i == aba) {
            ImGui::TextUnformatted(ABAS[i]);
            ImGui::GetWindowDrawList()->AddRectFilled(ImVec2(p.x, p.y + ts.y + 4 * g_s), ImVec2(p.x + ts.x, p.y + ts.y + 8 * g_s), COR_DESTAQUE, 2 * g_s);
        } else {
            ImGui::TextDisabled("%s", ABAS[i]);
        }
    }
    ImGui::SameLine(0, 26 * g_s);
    ImGui::PushFont(g_f_pequena);
    ImGui::TextDisabled("RB");
    ImGui::PopFont();
    ImGui::Dummy(ImVec2(0, 6 * g_s));

    // corpo com rolagem
    float rodape = ImGui::GetTextLineHeightWithSpacing() + 18 * g_s;
    ImGui::PushStyleVar(ImGuiStyleVar_WindowPadding, ImVec2(24 * g_s, 16 * g_s));
    ImGui::BeginChild("##corpo", ImVec2(0, -rodape), ImGuiChildFlags_AlwaysUseWindowPadding, ImGuiWindowFlags_NoNav);
    if (!d.ok) {
        ImGui::Dummy(ImVec2(0, 40 * g_s));
        TextoCentro("Aguardando a Central do Técnico…", g_f_titulo);
        ImGui::Dummy(ImVec2(0, 10 * g_s));
        if (!d.erro.empty()) TextoCentro(d.erro.c_str(), nullptr, COR_AVISO);
        TextoCentro("Ela é aberta pelo JOGAR_COM_MERCADO_IA.bat (ou ABRIR_CENTRAL.bat).", g_f_pequena, ImGui::GetColorU32(ImGuiCol_TextDisabled));
        if (aba == 2) AbaSistema(d, fps);
    } else {
        if (aba == 0) AbaJogo(d);
        else if (aba == 1) AbaNoticias(d);
        else AbaSistema(d, fps);
    }
    float maxy = ImGui::GetScrollMaxY();
    rolagem[aba] = std::clamp(rolagem[aba], 0.0f, maxy);
    ImGui::SetScrollY(rolagem[aba]);
    ImGui::EndChild();
    ImGui::PopStyleVar();

    // rodapé
    ImGui::Dummy(ImVec2(0, 4 * g_s));
    ImGui::PushFont(g_f_pequena);
    if (d.ok && d.erro.empty()) {
        ImGui::TextColored(V4(COR_VITORIA), "●");
        ImGui::SameLine();
        ImGui::TextDisabled("Central conectada · atualizada há %lu s", (GetTickCount() - d.lido_em) / 1000);
    } else if (d.ok) {
        ImGui::TextColored(V4(COR_AVISO), "●");
        ImGui::SameLine();
        ImGui::TextDisabled("Sem conexão agora — mostrando a última leitura");
    } else {
        ImGui::TextColored(V4(COR_DERROTA), "●");
        ImGui::SameLine();
        ImGui::TextDisabled("Central desconectada");
    }
    const char* dicas = "LB/RB  abas      ↑↓  rolar      Y  atualizar      B  fechar";
    ImGui::SameLine();
    ImGui::SetCursorPosX(ImGui::GetWindowContentRegionMax().x - ImGui::CalcTextSize(dicas).x);
    ImGui::TextDisabled("%s", dicas);
    ImGui::PopFont();

    ImGui::End();
    ImGui::PopStyleVar();
}
