// Mercado IA — autor: William (https://github.com/WilliamProgramadorBR)
// PONTE NO JOGO (12/12/2026): o Mercado IA trabalhando por DENTRO do PES, carregado pelo MercadoIA.lua (Sider).
//
// Por quê: o GOGOSZ ULTIMATE fecha o jogo (código 0xC0DE0014) quando um programa de fora abre o processo dele. A foto
// dos jogadores, a leitura dos jogos e as escalações do técnico da IA eram feitas de fora (ReadProcessMemory /
// WriteProcessMemory). Esta DLL faz SÓ essas tarefas, por dentro, e conversa com o Python por arquivos na pasta
// <jogo>\mercado_ponte\  (nenhum programa de fora toca no processo do jogo):
//
//   foto.pedido      1ª linha: caminho do arquivo de saída. Acha a tabela de fichas de jogador (380 B, assinatura
//                    FF FF FF FF 00 00 00 00) e grava a região inteira + o marcador de data (como memoria.foto).
//   jogos.pedido     grava jogos.bin: os registros de partida de 596 B (súmulas e agenda) achados na memória,
//                    emendados (o pulso.py lê como se fosse uma região).
//   blocos.pedido    "rel_hex assinatura_hex [bytes_hex]": acha a tabela de blocos de time (731 x 600 B; GOGOSZ 1681) pela assinatura que fica
//                    em b0+rel e grava blocos.bin (a tabela inteira).
//   escrever.pedido  linhas "rel_hex esperado_hex dados_hex" (relativas ao b0 do último blocos.pedido): confere que a
//                    memória ainda tem `esperado` e escreve `dados` (escalações dos clubes da IA).
// Resposta: <nome>.resposta (1ª linha "ok ..." ou "erro ..."). Batimento: ponte.vivo (a cada 2 s). Registro: ponte.log.
// Só lê regiões privadas, comprometidas e legíveis (VirtualQuery), copiando com __try/__except: uma região liberada
// pelo jogo no meio da cópia vira "pula", nunca um fechamento do jogo.
#include <windows.h>
#include <cstdarg>
#include <cstdint>
#include <ctime>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>
#include <unordered_map>
#include <thread>
#include <atomic>

namespace {

std::wstring g_pasta;          // <jogo>\mercado_ponte\  (com a barra no fim)
std::atomic<bool> g_rodando{false};
uintptr_t g_b0 = 0;            // base da tabela de blocos de time (último blocos.pedido)

const uint8_t SIG[8] = {0xFF, 0xFF, 0xFF, 0xFF, 0, 0, 0, 0};
const uint8_t MARCA_DATA[5] = {0x07, 0x6D, 0x01, 0x00, 0x00};
const size_t FICHA = 380, REC = 596, N_BLOCOS = 731, TAM_BLOCO = 600;
// 12/12/2026: o GOGOSZ ULTIMATE 2027 tem 1680 vagas de time (1681 blocos); o cliente manda o tamanho da tabela no
// pedido de blocos (3º campo). Sem ele vale o do jogo original. MAX_TIMES = limite do índice de time nas súmulas.
const size_t MAX_TIMES = 1680, MAX_TAB = 4000 * TAM_BLOCO + 64;
size_t g_lim = N_BLOCOS * TAM_BLOCO + 64;   // bytes da tabela de blocos (último blocos.pedido)
const uint32_t BASE_COPY_REG = 0x40A90000;

void Log(const char* fmt, ...) {
    FILE* f = _wfopen((g_pasta + L"ponte.log").c_str(), L"a");
    if (!f) return;
    SYSTEMTIME t; GetLocalTime(&t);
    fprintf(f, "%04d-%02d-%02d %02d:%02d:%02d ", t.wYear, t.wMonth, t.wDay, t.wHour, t.wMinute, t.wSecond);
    va_list a; va_start(a, fmt); vfprintf(f, fmt, a); va_end(a);
    fputc('\n', f);
    fclose(f);
}

// ---------------------------------------------------------------- memória do próprio processo
struct Regiao { uintptr_t base; size_t tam; };

// Buffer próprio com VirtualAlloc: a varredura da memória do processo pula essas regiões (senão a ponte acharia as
// próprias cópias — jogos em dobro, tabela "duplicada").
std::vector<std::pair<uintptr_t, size_t>> g_meus;

struct Buf {
    uint8_t* p = nullptr; size_t n = 0, cap = 0;
    Buf() = default;
    Buf(const Buf&) = delete;
    Buf& operator=(const Buf&) = delete;
    ~Buf() { liberar(); }
    void liberar() {
        if (!p) return;
        for (size_t i = 0; i < g_meus.size(); ++i)
            if (g_meus[i].first == (uintptr_t)p) { g_meus.erase(g_meus.begin() + i); break; }
        VirtualFree(p, 0, MEM_RELEASE);
        p = nullptr; n = cap = 0;
    }
    bool reservar(size_t k) {
        if (k <= cap) return true;
        size_t nova = cap ? cap : (1u << 20);
        while (nova < k) nova *= 2;
        uint8_t* q = (uint8_t*)VirtualAlloc(nullptr, nova, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
        if (!q) return false;
        if (p && n) memcpy(q, p, n);
        size_t n_ant = n;
        liberar();
        p = q; cap = nova; n = n_ant;
        g_meus.push_back({(uintptr_t)q, nova});
        return true;
    }
    bool anexar(const uint8_t* src, size_t k) {
        if (!reservar(n + k)) return false;
        memcpy(p + n, src, k); n += k;
        return true;
    }
    void trocar(Buf& o) {
        std::swap(p, o.p); std::swap(n, o.n); std::swap(cap, o.cap);
    }
};

bool Meu(uintptr_t b, size_t tam) {
    for (auto& m : g_meus)
        if (b < m.first + m.second && m.first < b + tam) return true;
    return false;
}

std::vector<Regiao> Regioes(size_t maximo) {
    std::vector<Regiao> out;
    MEMORY_BASIC_INFORMATION m;
    uintptr_t a = 0;
    while (VirtualQuery((LPCVOID)a, &m, sizeof(m)) == sizeof(m)) {
        uintptr_t b = (uintptr_t)m.BaseAddress;
        DWORD p = m.Protect & 0xFF;
        bool legivel = p == PAGE_READONLY || p == PAGE_READWRITE || p == PAGE_WRITECOPY || p == PAGE_EXECUTE_READ ||
                       p == PAGE_EXECUTE_READWRITE || p == PAGE_EXECUTE_WRITECOPY;
        if (m.State == MEM_COMMIT && m.Type == MEM_PRIVATE && legivel && !(m.Protect & (PAGE_GUARD | PAGE_NOACCESS)) &&
            m.RegionSize <= maximo && !Meu(b, m.RegionSize))
            out.push_back({b, m.RegionSize});
        a = b + m.RegionSize;
        if (a >= 0x7FFFFFFFFFFFull || m.RegionSize == 0) break;
    }
    return out;
}

// cópia protegida (sem objetos C++ aqui: exigência do __try)
bool CopiaSegura(void* dst, const void* src, size_t n) {
    __try {
        memcpy(dst, src, n);
        return true;
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        return false;
    }
}

bool EscritaSegura(void* dst, const void* src, size_t n) {
    __try {
        memcpy(dst, src, n);
        return true;
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        return false;
    }
}

bool Ler(uintptr_t a, size_t n, Buf& buf) {
    if (Meu(a, n) || !buf.reservar(n)) return false;
    buf.n = 0;
    const size_t PED = 4u << 20;
    for (size_t off = 0; off < n; off += PED) {
        size_t k = (n - off < PED) ? n - off : PED;
        if (!CopiaSegura(buf.p + off, (const void*)(a + off), k)) return false;
    }
    buf.n = n;
    return true;
}

bool Igual(const Buf& b, const std::vector<uint8_t>& v) { return b.n == v.size() && memcmp(b.p, v.data(), b.n) == 0; }

// ---------------------------------------------------------------- arquivos
std::wstring Utf8ParaW(const std::string& s) {
    int n = MultiByteToWideChar(CP_UTF8, 0, s.c_str(), -1, nullptr, 0);
    std::wstring w(n > 0 ? n - 1 : 0, L'\0');
    if (n > 0) MultiByteToWideChar(CP_UTF8, 0, s.c_str(), -1, &w[0], n);
    return w;
}

bool LerTexto(const std::wstring& arq, std::string& out) {
    FILE* f = _wfopen(arq.c_str(), L"rb");
    if (!f) return false;
    char b[65536]; size_t n;
    out.clear();
    while ((n = fread(b, 1, sizeof(b), f)) > 0) out.append(b, n);
    fclose(f);
    return true;
}

bool GravarAtomico(const std::wstring& arq, const void* dados, size_t n, const void* extra = nullptr, size_t n2 = 0) {
    std::wstring tmp = arq + L".tmp";
    FILE* f = _wfopen(tmp.c_str(), L"wb");
    if (!f) return false;
    bool ok = fwrite(dados, 1, n, f) == n && (n2 == 0 || fwrite(extra, 1, n2, f) == n2);
    fclose(f);
    return ok && MoveFileExW(tmp.c_str(), arq.c_str(), MOVEFILE_REPLACE_EXISTING);
}

void Responder(const char* nome, const std::string& txt) {
    std::wstring w(nome, nome + strlen(nome));
    GravarAtomico(g_pasta + w + L".resposta", txt.data(), txt.size());
}

std::vector<uint8_t> DeHex(const std::string& h) {
    std::vector<uint8_t> v;
    for (size_t i = 0; i + 1 < h.size(); i += 2) v.push_back((uint8_t)strtoul(h.substr(i, 2).c_str(), nullptr, 16));
    return v;
}

// ---------------------------------------------------------------- foto dos jogadores (memoria.foto)
struct Contagem { size_t sig = 0, validas = 0, validas_base = 0; bool tabela = false; };

uint16_t U16(const uint8_t* p) { uint16_t v; memcpy(&v, p, 2); return v; }
uint32_t U32(const uint8_t* p) { uint32_t v; memcpy(&v, p, 4); return v; }

Contagem Contar(const Buf& d) {
    Contagem c;
    std::vector<size_t> hist(FICHA, 0);
    size_t amostra = 0;
    const uint8_t* p = d.p;
    size_t n = d.n;
    for (size_t i = 0; i + 8 <= n; ++i) {
        if (p[i] != 0xFF || memcmp(p + i, SIG, 8) != 0) continue;
        ++c.sig;
        if (amostra < 3000 && i >= 4) { ++hist[(i - 4) % FICHA]; ++amostra; }
        if (i < 4 || i - 4 + FICHA > n) continue;
        const uint8_t* r = p + i - 4;
        int y = U16(r + 12), mo = r[14], dd = r[15];
        if (y >= 2015 && y <= 2080 && mo >= 1 && mo <= 12 && dd >= 1 && dd <= 31) {
            ++c.validas_base;
            if (U32(r + 124) != BASE_COPY_REG) ++c.validas;
        }
    }
    size_t maior = 0;
    for (size_t h : hist) if (h > maior) maior = h;
    c.tabela = c.sig >= 1000 && amostra && maior * 2 >= amostra;
    return c;
}

std::string Foto(const std::string& destino) {
    auto regs = Regioes(256u << 20);
    Buf d, melhor_d;
    size_t melhor_n = 0; uintptr_t melhor_b = 0;
    for (int passo = 0; passo < 2 && melhor_n < 1000; ++passo) {   // 2º passo: carreira nova (só fichas da base)
        for (auto& r : regs) {
            if (!Ler(r.base, r.tam, d)) continue;
            Contagem c = Contar(d);
            if (!c.tabela) continue;
            size_t n = passo == 0 ? c.validas : c.validas_base;
            if (n > melhor_n && (passo == 0 || n >= 1000)) { melhor_n = n; melhor_b = r.base; melhor_d.trocar(d); }
            if (passo == 0 && melhor_n >= 15000) break;
        }
    }
    if (!melhor_n) return "erro tabela de jogadores não encontrada (a carreira está carregada?)";
    std::vector<uint8_t> marca;
    auto acha = [](const Buf& x) -> long long {
        for (size_t i = 0; i + 5 <= x.n; ++i) if (x.p[i] == 0x07 && memcmp(x.p + i, MARCA_DATA, 5) == 0) return (long long)i;
        return -1;
    };
    if (acha(melhor_d) < 0) {
        for (auto& r : regs) {
            if (!Ler(r.base, r.tam, d)) continue;
            long long i = acha(d);
            if (i > 0) {
                size_t ini = i >= 64 ? (size_t)i - 64 : 0, fim = (size_t)i + 64 < d.n ? (size_t)i + 64 : d.n;
                marca.assign(400, 0);
                marca.insert(marca.end(), d.p + ini, d.p + fim);
                break;
            }
        }
    }
    if (!GravarAtomico(Utf8ParaW(destino), melhor_d.p, melhor_d.n, marca.data(), marca.size()))
        return "erro não consegui gravar " + destino;
    char b[128];
    snprintf(b, sizeof(b), "ok %zu %llx %zu", melhor_n, (unsigned long long)melhor_b, melhor_d.n);
    return b;
}

// ---------------------------------------------------------------- jogos (pulso._jogos_da_regiao)
bool FlagOk(uint8_t f) { return f == 0x20 || f == 0x40 || f == 0x50 || f == 0x60 || f == 0x00 || f == 0x10; }

std::string Jogos() {
    auto regs = Regioes(96u << 20);
    Buf d, out;
    size_t n = 0;
    for (auto& r : regs) {
        if (!Ler(r.base, r.tam, d) || d.n < REC) continue;
        const uint8_t* p = d.p;
        size_t lim = d.n - REC;
        for (size_t o = 0; o < lim; o += 4) {
            if ((p[o + 9] != 7 && p[o + 9] != 8) || p[o + 10] < 1 || p[o + 10] > 12 || p[o + 11] < 1 || p[o + 11] > 31 ||
                p[o + 12] > 3 || p[o + 13] || p[o + 14] || p[o + 15] || !FlagOk(p[o + 7]))
                continue;
            int y = U16(p + o + 8);
            if (y < 2015 || y > 2080) continue;
            uint8_t f = p[o + 7];
            if ((f == 0x00 || f == 0x10) && (p[o + 28] || p[o + 31])) continue;
            uint32_t t1 = U32(p + o + 20) & 0x3FFF, t2 = U32(p + o + 24) & 0x3FFF;
            if (t1 >= MAX_TIMES || t2 >= MAX_TIMES || t1 == t2) continue;
            if (!out.anexar(p + o, REC)) return "erro sem memória para os jogos";
            ++n;
        }
    }
    if (!n) return "erro nenhum jogo na memória (a carreira está carregada?)";
    if (!GravarAtomico(g_pasta + L"jogos.bin", out.p, out.n)) return "erro não consegui gravar jogos.bin";
    char b[64]; snprintf(b, sizeof(b), "ok %zu", n);
    return b;
}

// ---------------------------------------------------------------- blocos de time (ia_adversaria._base_memoria)
std::string Blocos(const std::string& pedido) {
    char rel_hex[32] = {0}, tam_hex[32] = {0}; static char assin_hex[512];
    int campos = sscanf(pedido.c_str(), "%31s %511s %31s", rel_hex, assin_hex, tam_hex);
    if (campos < 2) return "erro pedido inválido";
    size_t lim = N_BLOCOS * TAM_BLOCO + 64;
    if (campos == 3) {
        lim = (size_t)strtoull(tam_hex, nullptr, 16);
        if (lim < TAM_BLOCO || lim > MAX_TAB) return "erro tamanho da tabela inválido";
    }
    uintptr_t rel = (uintptr_t)strtoull(rel_hex, nullptr, 16);
    std::vector<uint8_t> assin = DeHex(assin_hex);
    Buf d, atual, tab;
    if (assin.size() < 16) return "erro assinatura curta";
    // 12/12/2026: a tabela só vale se der para ler inteira e começar como tabela (bloco 0 -> índice 1, bloco 1 -> 2);
    // senão a assinatura achada era um pedaço solto (cópia de 40 B) e a busca continua.
    auto tabela_ok = [&](uintptr_t b0) {
        return Ler(b0, lim, tab) && tab.n >= 2 * TAM_BLOCO && U16(tab.p + 56) == 1 && U16(tab.p + TAM_BLOCO + 56) == 2;
    };
    bool achou = g_b0 && Ler(g_b0 + rel, assin.size(), atual) && Igual(atual, assin) && tabela_ok(g_b0);
    if (!achou) {
        g_b0 = 0;
        for (auto& r : Regioes(256u << 20)) {
            if (!Ler(r.base, r.tam, d)) continue;
            for (size_t i = 0; i + assin.size() <= d.n; ++i) {
                if (d.p[i] == assin[0] && memcmp(d.p + i, assin.data(), assin.size()) == 0 && r.base + i >= rel &&
                    tabela_ok(r.base + i - rel)) {
                    g_b0 = r.base + i - rel;
                    break;
                }
            }
            if (g_b0) break;
        }
        if (!g_b0) return "erro blocos de time não encontrados (o jogo está numa carreira?)";
        Log("blocos de time em %llx", (unsigned long long)g_b0);
    }
    if (!Ler(g_b0, lim, tab)) return "erro leitura dos blocos falhou";
    g_lim = lim;
    if (!GravarAtomico(g_pasta + L"blocos.bin", tab.p, tab.n)) return "erro não consegui gravar blocos.bin";
    char b[64]; snprintf(b, sizeof(b), "ok %llx", (unsigned long long)g_b0);
    return b;
}

std::string Escrever(const std::string& pedido) {
    if (!g_b0) return "erro sem base: peça blocos antes";
    std::string resp = "ok\n";
    size_t ini = 0, ok = 0, falhas = 0;
    const size_t LIM = g_lim;
    while (ini < pedido.size()) {
        size_t fim = pedido.find('\n', ini);
        if (fim == std::string::npos) fim = pedido.size();
        std::string l = pedido.substr(ini, fim - ini);
        ini = fim + 1;
        if (l.size() < 5) continue;
        char rel_hex[32], esp_hex[256], dad_hex[256];
        if (sscanf(l.c_str(), "%31s %255s %255s", rel_hex, esp_hex, dad_hex) != 3) { resp += "erro linha\n"; ++falhas; continue; }
        uintptr_t rel = (uintptr_t)strtoull(rel_hex, nullptr, 16);
        std::vector<uint8_t> esp = DeHex(esp_hex), dad = DeHex(dad_hex);
        Buf atual;
        if (esp.size() != dad.size() || dad.empty() || rel + dad.size() > LIM) { resp += "erro tamanho\n"; ++falhas; continue; }
        if (!Ler(g_b0 + rel, dad.size(), atual)) { resp += "erro leitura\n"; ++falhas; continue; }
        if (Igual(atual, dad)) { resp += "igual\n"; ++ok; continue; }
        if (!Igual(atual, esp)) { resp += "mudou\n"; ++falhas; continue; }   // o jogo mexeu desde a leitura: não escreve
        if (!EscritaSegura((void*)(g_b0 + rel), dad.data(), dad.size()) || !Ler(g_b0 + rel, dad.size(), atual) || !Igual(atual, dad)) {
            resp += "erro escrita\n"; ++falhas; continue;
        }
        resp += "escrito\n"; ++ok;
    }
    Log("escrever: %zu ok, %zu sem escrever", ok, falhas);
    return resp;
}

// ---------------------------------------------------------------- ler (pesquisa, SÓ LEITURA)
// 12/12/2026: "va_hex n_hex" -> ler.bin com n bytes a partir de va (ex.: o código do PES2021.exe, que no disco está
// cifrado pelo Themida e na memória já está aberto). Página por página: só as confirmadas e legíveis, sem PAGE_GUARD
// (não dispara proteção nenhuma); o resto sai zerado. Resposta "ok n_lidos".
std::string LerBloco(const std::string& pedido) {
    char va_hex[32] = {0}, n_hex[32] = {0};
    if (sscanf(pedido.c_str(), "%31s %31s", va_hex, n_hex) != 2) return "erro pedido inválido";
    uintptr_t va = (uintptr_t)strtoull(va_hex, nullptr, 16);
    size_t n = (size_t)strtoull(n_hex, nullptr, 16);
    if (!n || n > (128u << 20)) return "erro tamanho inválido (máx. 128 MB)";
    Buf out;
    if (!out.reservar(n)) return "erro sem memória";
    memset(out.p, 0, n);
    out.n = n;
    size_t lidos = 0;
    uintptr_t a = va, fim = va + n;
    while (a < fim) {
        MEMORY_BASIC_INFORMATION mbi;
        if (!VirtualQuery((LPCVOID)a, &mbi, sizeof(mbi))) break;
        uintptr_t rfim = (uintptr_t)mbi.BaseAddress + mbi.RegionSize;
        if (rfim > fim) rfim = fim;
        DWORD pr = mbi.Protect & 0xFF;
        bool legivel = mbi.State == MEM_COMMIT && !(mbi.Protect & (PAGE_GUARD | PAGE_NOACCESS)) &&
                       (pr == PAGE_READONLY || pr == PAGE_READWRITE || pr == PAGE_WRITECOPY || pr == PAGE_EXECUTE_READ ||
                        pr == PAGE_EXECUTE_READWRITE || pr == PAGE_EXECUTE_WRITECOPY);
        if (legivel && !Meu(a, rfim - a) && CopiaSegura(out.p + (a - va), (const void*)a, rfim - a)) lidos += rfim - a;
        a = rfim;
    }
    if (!GravarAtomico(g_pasta + L"ler.bin", out.p, out.n)) return "erro não consegui gravar ler.bin";
    char b[64]; snprintf(b, sizeof(b), "ok %zu", lidos);
    return b;
}

// ---------------------------------------------------------------- pesquisa de memória (13/12/2026, só leitura)
// regioes.pedido  "[tam_max_hex]": grava regioes.txt com "base_hex tam_hex" das regiões privadas, comprometidas e
//                 legíveis (as da própria ponte ficam de fora). Para achar estruturas da partida (bônus do Lenda).
// procurar.pedido "padrao_hex [mascara_hex] [max_dec] [tam_max_hex]": grava procurar.txt com os endereços (hex) onde o
//                 padrão aparece nessas regiões; na máscara, 00 = byte livre, FF = tem que bater. Máx. 4096 achados.
std::string PRegioes(const std::string& pedido) {
    size_t maximo = 512u << 20;
    char t[32] = {0};
    if (sscanf(pedido.c_str(), "%31s", t) == 1) maximo = (size_t)strtoull(t, nullptr, 16);
    auto regs = Regioes(maximo);
    std::string o;
    size_t total = 0;
    for (auto& r : regs) {
        char b[64]; snprintf(b, sizeof(b), "%llx %llx\n", (unsigned long long)r.base, (unsigned long long)r.tam);
        o += b; total += r.tam;
    }
    if (!GravarAtomico(g_pasta + L"regioes.txt", o.data(), o.size())) return "erro não consegui gravar regioes.txt";
    char b[96]; snprintf(b, sizeof(b), "ok %zu regiões, %zu MB", regs.size(), total >> 20);
    return b;
}

std::vector<uint8_t> DeHex(const char* s) {
    std::vector<uint8_t> v;
    for (size_t i = 0; s[i] && s[i + 1]; i += 2) {
        char x[3] = {s[i], s[i + 1], 0};
        v.push_back((uint8_t)strtoul(x, nullptr, 16));
    }
    return v;
}

std::string PProcurar(const std::string& pedido) {
    static char pad_hex[1024], masc_hex[1024], max_s[32], tam_s[32];
    pad_hex[0] = masc_hex[0] = max_s[0] = tam_s[0] = 0;
    int c = sscanf(pedido.c_str(), "%1023s %1023s %31s %31s", pad_hex, masc_hex, max_s, tam_s);
    if (c < 1) return "erro pedido inválido";
    std::vector<uint8_t> pad = DeHex(pad_hex), masc;
    if (c >= 2 && strcmp(masc_hex, "-") != 0) masc = DeHex(masc_hex);
    if (pad.empty() || pad.size() > 512) return "erro padrão inválido";
    if (!masc.empty() && masc.size() != pad.size()) return "erro máscara com tamanho diferente do padrão";
    size_t maxi = c >= 3 ? (size_t)strtoull(max_s, nullptr, 10) : 4096;
    if (!maxi || maxi > 4096) maxi = 4096;
    size_t tam_max = c >= 4 ? (size_t)strtoull(tam_s, nullptr, 16) : (size_t)(512u << 20);
    // o 1º byte sem máscara serve de âncora para o memchr
    size_t ancora = 0;
    if (!masc.empty()) while (ancora < pad.size() && masc[ancora] != 0xFF) ++ancora;
    if (ancora >= pad.size()) return "erro máscara sem nenhum byte fixo";
    std::string o;
    size_t achados = 0;
    Buf buf;
    for (auto& r : Regioes(tam_max)) {
        if (achados >= maxi) break;
        if (!Ler(r.base, r.tam, buf)) continue;
        const uint8_t* p = buf.p;
        size_t n = buf.n;
        for (size_t i = ancora; i + pad.size() - ancora <= n && achados < maxi;) {
            const uint8_t* q = (const uint8_t*)memchr(p + i, pad[ancora], n - i - (pad.size() - ancora) + 1);
            if (!q) break;
            size_t ini = (size_t)(q - p) - ancora;
            bool ok = true;
            for (size_t k = 0; k < pad.size() && ok; ++k)
                if ((masc.empty() || masc[k] == 0xFF) && p[ini + k] != pad[k]) ok = false;
            if (ok) {
                char b[32]; snprintf(b, sizeof(b), "%llx\n", (unsigned long long)(r.base + ini));
                o += b; ++achados;
            }
            i = (size_t)(q - p) + 1;
        }
    }
    if (!GravarAtomico(g_pasta + L"procurar.txt", o.data(), o.size())) return "erro não consegui gravar procurar.txt";
    char b[64]; snprintf(b, sizeof(b), "ok %zu", achados);
    return b;
}

// coletar.pedido "janela_hex max_por_id id1 id2 ...": UMA passada pela memória (regiões até 512 MB) procurando os ids
//                 (u32, alinhados a 4) e grava coleta.bin com, para cada achado, [u32 id][u32 0][u64 endereço]
//                 [2*janela bytes em volta]. Para a pesquisa do bônus do Lenda (todos os jogadores de uma vez).
std::string PColetar(const std::string& pedido) {
    std::vector<uint32_t> ids;
    size_t janela = 0x400, max_id = 256;
    {
        const char* p = pedido.c_str();
        char tok[32];
        int n = 0, k = 0;
        while (sscanf(p, "%31s%n", tok, &n) == 1) {
            p += n;
            if (k == 0) janela = (size_t)strtoull(tok, nullptr, 16);
            else if (k == 1) max_id = (size_t)strtoull(tok, nullptr, 10);
            else ids.push_back((uint32_t)strtoul(tok, nullptr, 10));
            ++k;
        }
    }
    if (ids.empty() || ids.size() > 512) return "erro lista de ids vazia ou grande demais";
    if (janela < 16 || janela > 0x2000) return "erro janela inválida";
    std::vector<uint8_t> filtro(65536 / 8, 0);
    for (uint32_t v : ids) filtro[(v & 0xFFFF) >> 3] |= (uint8_t)(1u << (v & 7));
    std::vector<size_t> conta(ids.size(), 0);
    Buf out, reg;
    size_t achados = 0;
    for (auto& r : Regioes(512u << 20)) {
        if (!Ler(r.base, r.tam, reg)) continue;
        const uint8_t* b = reg.p;
        for (size_t i = 0; i + 4 <= reg.n; i += 4) {
            uint32_t v; memcpy(&v, b + i, 4);
            if (!(filtro[(v & 0xFFFF) >> 3] & (1u << (v & 7)))) continue;
            size_t j = 0;
            while (j < ids.size() && ids[j] != v) ++j;
            if (j == ids.size() || conta[j] >= max_id) continue;
            ++conta[j]; ++achados;
            uint8_t cab[16] = {0};
            memcpy(cab, &v, 4);
            uint64_t end = (uint64_t)(r.base + i); memcpy(cab + 8, &end, 8);
            out.anexar(cab, 16);
            std::vector<uint8_t> jan(2 * janela, 0);
            size_t ini = i >= janela ? i - janela : 0, fim = i + janela <= reg.n ? i + janela : reg.n;
            memcpy(jan.data() + (ini + janela - i), b + ini, fim - ini);
            out.anexar(jan.data(), jan.size());
        }
    }
    if (!GravarAtomico(g_pasta + L"coleta.bin", out.p, out.n)) return "erro não consegui gravar coleta.bin";
    char t[64]; snprintf(t, sizeof(t), "ok %zu", achados);
    return t;
}

// ---------------------------------------------------------------- comparação de memória (pesquisa, 13/12/2026)
// Para achar onde o jogo guarda um valor que muda pelo menu (ex.: a linha defensiva na partida), sem copiar os ~7 GB:
// marcar.pedido   "[tam_max_hex]": guarda uma impressão (hash de 64 bits) de cada página de 4 KB das regiões
//                 privadas e apaga as cópias da comparação anterior.
// comparar.pedido "[antigo novo]" (decimais, opcionais): refaz as impressões; página que mudou e ainda não tinha cópia
//                 ganha uma cópia (até MAX_COPIAS páginas); página que mudou e já tinha cópia gera, em comparar.txt,
//                 uma linha "endereço_hex antigo novo" por byte que mudou (só os que batem com antigo/novo, se dados).
//                 Fluxo: pausa → marcar → muda no menu → comparar (copia) → muda de novo → comparar (bytes).
const size_t PAG = 4096, MAX_COPIAS = 32768, MAX_LINHAS = 200000, MAX_PAGINAS = 4u << 20;
struct Impressao { uintptr_t a; uint64_t h; };
// tudo em memória da própria ponte (VirtualAlloc, registrada em g_meus): fica fora das impressões e das comparações
Impressao* g_imp[2] = {nullptr, nullptr};
size_t g_n_imp = 0;
int g_imp_atual = 0;
uint8_t* g_copia_mem = nullptr;
std::unordered_map<uintptr_t, uint32_t> g_copias;   // página → vaga em g_copia_mem
size_t g_marcar_max = 512u << 20;

void* AlocarMeu(size_t n) {
    void* p = VirtualAlloc(nullptr, n, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
    if (p) g_meus.push_back({(uintptr_t)p, n});
    return p;
}

bool HashSeguro(const uint8_t* p, size_t n, uint64_t* h) {
    __try {
        uint64_t x = 1469598103934665603ull;
        const uint64_t* q = (const uint64_t*)p;
        for (size_t i = 0; i < n / 8; ++i) x = (x ^ q[i]) * 1099511628211ull + (x >> 29);
        *h = x;
        return true;
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        return false;
    }
}

size_t Impressoes(Impressao* v, size_t tam_max) {
    size_t n = 0;
    for (auto& r : Regioes(tam_max))   // Regioes() vem em ordem crescente de endereço
        for (uintptr_t a = r.base; a + PAG <= r.base + r.tam && n < MAX_PAGINAS; a += PAG) {
            uint64_t h;
            if (HashSeguro((const uint8_t*)a, PAG, &h)) v[n++] = {a, h};
        }
    return n;
}

std::string PMarcar(const std::string& pedido) {
    if (!g_imp[0]) {
        g_imp[0] = (Impressao*)AlocarMeu(MAX_PAGINAS * sizeof(Impressao));
        g_imp[1] = (Impressao*)AlocarMeu(MAX_PAGINAS * sizeof(Impressao));
        g_copia_mem = (uint8_t*)AlocarMeu(MAX_COPIAS * PAG);
        if (!g_imp[0] || !g_imp[1] || !g_copia_mem) return "erro sem memória para as impressões";
    }
    char t[32] = {0};
    g_marcar_max = 512u << 20;
    if (sscanf(pedido.c_str(), "%31s", t) == 1) g_marcar_max = (size_t)strtoull(t, nullptr, 16);
    DWORD t0 = GetTickCount();
    g_imp_atual = 0;
    g_n_imp = Impressoes(g_imp[0], g_marcar_max);
    g_copias.clear();
    char o[96]; snprintf(o, sizeof(o), "ok %zu paginas %lu ms", g_n_imp, GetTickCount() - t0);
    return o;
}

std::string PComparar(const std::string& pedido) {
    if (!g_n_imp) return "erro marcar antes";
    int antigo = -1, novo = -1;
    sscanf(pedido.c_str(), "%d %d", &antigo, &novo);
    DWORD t0 = GetTickCount();
    Impressao* velho = g_imp[g_imp_atual];
    Impressao* atual = g_imp[1 - g_imp_atual];
    size_t n_atual = Impressoes(atual, g_marcar_max);
    std::string out;
    size_t mudaram = 0, copiadas = 0, linhas = 0, sem_vaga = 0, j = 0;
    uint8_t pag[PAG];
    for (size_t i = 0; i < n_atual; ++i) {
        uintptr_t a = atual[i].a;
        while (j < g_n_imp && velho[j].a < a) ++j;
        if (j >= g_n_imp || velho[j].a != a || velho[j].h == atual[i].h) continue;
        ++mudaram;
        if (!CopiaSegura(pag, (const void*)a, PAG)) continue;
        auto c = g_copias.find(a);
        if (c == g_copias.end()) {
            if (g_copias.size() < MAX_COPIAS) {
                uint32_t vaga = (uint32_t)g_copias.size();
                memcpy(g_copia_mem + (size_t)vaga * PAG, pag, PAG);
                g_copias[a] = vaga; ++copiadas;
            } else ++sem_vaga;
            continue;
        }
        uint8_t* ant = g_copia_mem + (size_t)c->second * PAG;
        for (size_t k = 0; k < PAG && linhas < MAX_LINHAS; ++k) {
            uint8_t x = ant[k], y = pag[k];
            if (x == y || (antigo >= 0 && x != antigo) || (novo >= 0 && y != novo)) continue;
            char l[48]; snprintf(l, sizeof(l), "%llx %u %u\n", (unsigned long long)(a + k), x, y);
            out += l; ++linhas;
        }
        memcpy(ant, pag, PAG);
    }
    g_imp_atual = 1 - g_imp_atual;
    g_n_imp = n_atual;
    if (!GravarAtomico(g_pasta + L"comparar.txt", out.data(), out.size())) return "erro não consegui gravar comparar.txt";
    char o[200];
    snprintf(o, sizeof(o), "ok %zu paginas mudaram, %zu copiadas agora, %zu com copia, %zu sem vaga, %zu bytes listados, %lu ms",
             mudaram, copiadas, g_copias.size(), sem_vaga, linhas, GetTickCount() - t0);
    return o;
}

// gravar.pedido "endereço_hex esperado_hex novo_hex" por linha (até 256 B por linha): escrita em endereço absoluto,
// só em região privada da memória do jogo, e só se os bytes atuais forem exatamente os esperados (ou já forem os
// novos). Para a tática ao vivo da partida (13/12/2026), que não fica na tabela de times.
std::string PGravar(const std::string& pedido) {
    std::string resp = "ok\n";
    size_t ini = 0;
    while (ini < pedido.size()) {
        size_t fim = pedido.find('\n', ini);
        if (fim == std::string::npos) fim = pedido.size();
        std::string l = pedido.substr(ini, fim - ini);
        ini = fim + 1;
        if (l.size() < 5) continue;
        char a_hex[32], esp_hex[600], dad_hex[600];
        if (sscanf(l.c_str(), "%31s %599s %599s", a_hex, esp_hex, dad_hex) != 3) { resp += "erro linha\n"; continue; }
        uintptr_t a = (uintptr_t)strtoull(a_hex, nullptr, 16);
        std::vector<uint8_t> esp = DeHex(esp_hex), dad = DeHex(dad_hex);
        if (esp.size() != dad.size() || dad.empty() || dad.size() > 256) { resp += "erro tamanho\n"; continue; }
        MEMORY_BASIC_INFORMATION m;
        if (VirtualQuery((LPCVOID)a, &m, sizeof(m)) != sizeof(m) || m.State != MEM_COMMIT || m.Type != MEM_PRIVATE ||
            (m.Protect & 0xFF) != PAGE_READWRITE || a + dad.size() > (uintptr_t)m.BaseAddress + m.RegionSize) {
            resp += "erro região\n"; continue;
        }
        Buf atual;
        if (!Ler(a, dad.size(), atual)) { resp += "erro leitura\n"; continue; }
        if (Igual(atual, dad)) { resp += "igual\n"; continue; }
        if (!Igual(atual, esp)) { resp += "mudou\n"; continue; }
        if (!EscritaSegura((void*)a, dad.data(), dad.size()) || !Ler(a, dad.size(), atual) || !Igual(atual, dad)) {
            resp += "erro escrita\n"; continue;
        }
        resp += "escrito\n";
    }
    Log("gravar: %s", resp.c_str());
    return resp;
}

// ---------------------------------------------------------------- sonda do técnico da IA (pesquisa, 12/12/2026)
// sonda.pedido "ligar" | "desligar". Ligada, cada chamada das duas funções do técnico da IA (0x1414FF0E0 entrada,
// 0x141504580 interno) passa por um desvio que anota: hora, quem chamou (endereço de retorno), registros, o modo
// ([r8+4] na entrada), endereços de código achados na pilha (a cadeia de chamadores) e 0x260 bytes de [rdx] (o time).
// Grava em sonda.log. Só troca os 7 primeiros bytes da função (os PUSH do prólogo) por um JMP para um trecho alocado
// perto do executável, que chama o registro e depois executa os mesmos PUSH e volta. A troca é atômica (8 bytes
// alinhados) e só acontece se os bytes forem exatamente os esperados. Desligar devolve os bytes originais.
// Ponte_Nota (chamada pelo MercadoIA.lua no set_teams) põe uma linha no mesmo sonda.log, para alinhar com a partida.
const uintptr_t TXT_INI = 0x140001000, TXT_FIM = 0x14252F000;
struct Alvo { uintptr_t va; uint8_t orig[8]; const char* nome; uint8_t* stub; bool ligado; };
Alvo g_alvos[2] = {
    {0x1414FF0E0, {0x40, 0x55, 0x53, 0x56, 0x57, 0x41, 0x56, 0x48}, "entrada", nullptr, false},
    {0x141504580, {0x40, 0x55, 0x53, 0x56, 0x57, 0x41, 0x54, 0x41}, "interno", nullptr, false},
};
struct Chamada {
    volatile LONG pronto;
    uint32_t alvo, thr;
    SYSTEMTIME t;
    uint64_t ret, rcx, rdx, r8, r9;
    int64_t modo;
    uint64_t pilha[10]; int npilha;
    uint8_t dados[0x260]; bool ok_dados;
    uint8_t d8[0x40]; bool ok_d8;
};
const LONG N_ANEL = 1024;
Chamada* g_anel = nullptr;
volatile LONG g_escrito = 0;
LONG g_lido = 0;
CRITICAL_SECTION g_cs_nota;
std::atomic<bool> g_sonda_thread{false};

bool Ler64(const void* a, uint64_t& v) { return CopiaSegura(&v, a, 8); }

extern "C" void SondaRegistrar(uint64_t* s, uint32_t alvo) {
    if (!g_anel) return;
    LONG k = InterlockedIncrement(&g_escrito) - 1;
    Chamada& c = g_anel[k % N_ANEL];
    c.pronto = 0;
    c.alvo = alvo; c.thr = GetCurrentThreadId();
    GetLocalTime(&c.t);
    c.r9 = s[2]; c.r8 = s[3]; c.rdx = s[4]; c.rcx = s[5]; c.ret = s[7];
    int32_t m = -1;
    c.modo = (alvo == 0 && CopiaSegura(&m, (const void*)(c.r8 + 4), 4)) ? m : -1;
    c.npilha = 0;
    for (int i = 8; i < 400 && c.npilha < 10; ++i) {
        uint64_t v;
        if (!Ler64(s + i, v)) break;
        if (v > TXT_INI && v < TXT_FIM) c.pilha[c.npilha++] = v;
    }
    c.ok_dados = CopiaSegura(c.dados, (const void*)c.rdx, sizeof(c.dados));
    c.ok_d8 = CopiaSegura(c.d8, (const void*)c.r8, sizeof(c.d8));
    MemoryBarrier();
    c.pronto = 1;
}

void Hex(std::string& o, const uint8_t* p, size_t n) {
    static const char* H = "0123456789abcdef";
    for (size_t i = 0; i < n; ++i) { o += H[p[i] >> 4]; o += H[p[i] & 15]; }
}

void SondaGravar() {
    while (g_lido < g_escrito) {
        Chamada& c = g_anel[g_lido % N_ANEL];
        if (!c.pronto) break;
        char b[512];
        long long ti = -1;
        if (g_b0 && c.rdx >= g_b0 && c.rdx < g_b0 + g_lim) ti = (long long)((c.rdx - g_b0) / TAM_BLOCO);
        snprintf(b, sizeof(b), "%02d:%02d:%02d.%03d %s thr=%u ret=%llX modo=%lld rcx=%llX rdx=%llX(bloco %lld) r8=%llX r9=%llX pilha=",
                 c.t.wHour, c.t.wMinute, c.t.wSecond, c.t.wMilliseconds, g_alvos[c.alvo].nome, c.thr,
                 (unsigned long long)c.ret, c.modo, (unsigned long long)c.rcx, (unsigned long long)c.rdx, ti,
                 (unsigned long long)c.r8, (unsigned long long)c.r9);
        std::string l(b);
        for (int i = 0; i < c.npilha; ++i) { char x[24]; snprintf(x, sizeof(x), "%s%llX", i ? "," : "", (unsigned long long)c.pilha[i]); l += x; }
        l += " r8d="; if (c.ok_d8) Hex(l, c.d8, sizeof(c.d8)); else l += "?";
        l += " rdxd="; if (c.ok_dados) Hex(l, c.dados, sizeof(c.dados)); else l += "?";
        l += "\n";
        EnterCriticalSection(&g_cs_nota);
        FILE* f = _wfopen((g_pasta + L"sonda.log").c_str(), L"a");
        if (f) { fputs(l.c_str(), f); fclose(f); }
        LeaveCriticalSection(&g_cs_nota);
        ++g_lido;
    }
}

void SondaLaco() {
    while (g_rodando) { SondaGravar(); Sleep(250); }
}

uint8_t* AlocarPerto(uintptr_t alvo, size_t n) {
    SYSTEM_INFO si; GetSystemInfo(&si);
    uintptr_t g = si.dwAllocationGranularity;
    for (uintptr_t a = (0x140000000ull - g) & ~(g - 1); a > alvo - 0x70000000ull; a -= g) {
        void* p = VirtualAlloc((void*)a, n, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE);
        if (p) return (uint8_t*)p;
    }
    return nullptr;
}

bool Trocar8(uintptr_t va, const uint8_t* esperado, const uint8_t* novo) {
    DWORD ant;
    if (!VirtualProtect((void*)va, 8, PAGE_EXECUTE_READWRITE, &ant)) return false;
    LONG64 e, nv; memcpy(&e, esperado, 8); memcpy(&nv, novo, 8);
    bool ok = InterlockedCompareExchange64((volatile LONG64*)va, nv, e) == e;
    VirtualProtect((void*)va, 8, ant, &ant);
    FlushInstructionCache(GetCurrentProcess(), (void*)va, 8);
    return ok;
}

std::string Sonda(const std::string& pedido) {
    bool ligar = pedido.compare(0, 5, "ligar") == 0;
    if (!ligar && pedido.compare(0, 8, "desligar") != 0) return "erro use ligar ou desligar";
    if (!g_anel) {
        g_anel = (Chamada*)VirtualAlloc(nullptr, sizeof(Chamada) * N_ANEL, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
        if (!g_anel) return "erro sem memória";
        g_meus.push_back({(uintptr_t)g_anel, sizeof(Chamada) * N_ANEL});
    }
    if (!g_sonda_thread.exchange(true)) std::thread(SondaLaco).detach();
    std::string r = "ok";
    for (uint32_t i = 0; i < 2; ++i) {
        Alvo& a = g_alvos[i];
        uint8_t atual[8];
        if (!CopiaSegura(atual, (const void*)a.va, 8)) { r += std::string(" ") + a.nome + "=ilegivel"; continue; }
        if (ligar) {
            if (a.ligado) { r += std::string(" ") + a.nome + "=ja"; continue; }
            if (memcmp(atual, a.orig, 8) != 0) { r += std::string(" ") + a.nome + "=bytes_diferentes"; continue; }
            if (!a.stub) {
                uint8_t* p = AlocarPerto(a.va, 4096);
                if (!p) { r += std::string(" ") + a.nome + "=sem_memoria_perto"; continue; }
                g_meus.push_back({(uintptr_t)p, 4096});
                std::vector<uint8_t> c = {0x50, 0x51, 0x52, 0x41, 0x50, 0x41, 0x51, 0x41, 0x52, 0x41, 0x53,  // push rax..r11
                                          0x48, 0x89, 0xE1,                    // mov rcx, rsp
                                          0xBA, (uint8_t)i, 0, 0, 0,           // mov edx, alvo
                                          0x48, 0x83, 0xEC, 0x20,              // sub rsp, 20h
                                          0x48, 0xB8};                         // mov rax, imm64
                uint64_t f = (uint64_t)&SondaRegistrar;
                for (int k = 0; k < 8; ++k) c.push_back((uint8_t)(f >> (8 * k)));
                const uint8_t resto[] = {0xFF, 0xD0, 0x48, 0x83, 0xC4, 0x20,           // call rax; add rsp, 20h
                                         0x41, 0x5B, 0x41, 0x5A, 0x41, 0x59, 0x41, 0x58, 0x5A, 0x59, 0x58};  // pop r11..rax
                c.insert(c.end(), resto, resto + sizeof(resto));
                c.insert(c.end(), a.orig, a.orig + 7);                       // os PUSH originais
                int64_t rel = (int64_t)(a.va + 7) - (int64_t)((uintptr_t)p + c.size() + 5);
                c.push_back(0xE9);
                for (int k = 0; k < 4; ++k) c.push_back((uint8_t)(rel >> (8 * k)));
                memcpy(p, c.data(), c.size());
                DWORD ant; VirtualProtect(p, 4096, PAGE_EXECUTE_READ, &ant);
                FlushInstructionCache(GetCurrentProcess(), p, 4096);
                a.stub = p;
            }
            int64_t rel = (int64_t)(uintptr_t)a.stub - (int64_t)(a.va + 5);
            if (rel > INT32_MAX || rel < INT32_MIN) { r += std::string(" ") + a.nome + "=longe"; continue; }
            uint8_t novo[8] = {0xE9, 0, 0, 0, 0, 0x90, 0x90, a.orig[7]};
            int32_t r32 = (int32_t)rel; memcpy(novo + 1, &r32, 4);
            if (!Trocar8(a.va, a.orig, novo)) { r += std::string(" ") + a.nome + "=troca_falhou"; continue; }
            a.ligado = true;
            r += std::string(" ") + a.nome + "=ligado";
        } else {
            if (!a.ligado) { r += std::string(" ") + a.nome + "=ja_desligado"; continue; }
            if (!Trocar8(a.va, atual, a.orig)) { r += std::string(" ") + a.nome + "=troca_falhou"; continue; }
            a.ligado = false;
            r += std::string(" ") + a.nome + "=desligado";
        }
    }
    Log("sonda: %s", r.c_str());
    return r;
}

// ---------------------------------------------------------------- laço
void Atender(const wchar_t* nome, std::string (*f)(const std::string&)) {
    std::wstring arq = g_pasta + nome + L".pedido";
    std::string txt;
    if (!LerTexto(arq, txt)) return;
    DeleteFileW(arq.c_str());
    std::string r;
    ULONGLONG t0 = GetTickCount64();
    r = f(txt);
    char n8[64] = {0};
    WideCharToMultiByte(CP_UTF8, 0, nome, -1, n8, sizeof(n8), nullptr, nullptr);
    Log("%s: %s (%llu ms)", n8, r.substr(0, r.find('\n')).c_str(), (unsigned long long)(GetTickCount64() - t0));
    Responder(n8, r);
}

std::string PFoto(const std::string& t) {
    std::string destino = t.substr(0, t.find_first_of("\r\n"));
    return Foto(destino);
}
std::string PJogos(const std::string&) { return Jogos(); }

// 12/12/2026: batimento numa thread própria — a foto leva ~30 s dentro do jogo e, no mesmo laço, o ponte.vivo
// envelhecia e o cliente achava que o jogo tinha fechado no meio do pedido.
void Batimento() {
    while (g_rodando) {
        char b[32]; int n = snprintf(b, sizeof(b), "%llu\n", (unsigned long long)time(nullptr));
        GravarAtomico(g_pasta + L"ponte.vivo", b, (size_t)n);
        Sleep(2000);
    }
}

void Laco() {
    while (g_rodando) {
        Atender(L"foto", PFoto);
        Atender(L"jogos", PJogos);
        Atender(L"blocos", Blocos);
        Atender(L"escrever", Escrever);
        Atender(L"ler", LerBloco);
        Atender(L"sonda", Sonda);
        Atender(L"regioes", PRegioes);
        Atender(L"procurar", PProcurar);
        Atender(L"coletar", PColetar);
        Atender(L"marcar", PMarcar);
        Atender(L"comparar", PComparar);
        Atender(L"gravar", PGravar);
        Sleep(300);
    }
}

}  // namespace

extern "C" __declspec(dllexport) int Ponte_Iniciar(void) {
    if (g_rodando.exchange(true)) return 1;
    wchar_t exe[MAX_PATH];
    GetModuleFileNameW(nullptr, exe, MAX_PATH);
    std::wstring jogo(exe);
    jogo = jogo.substr(0, jogo.find_last_of(L"\\/") + 1);
    g_pasta = jogo + L"mercado_ponte\\";
    wchar_t teste[MAX_PATH];   // só para o teste fora do jogo (teste_ponte.py): outra pasta de trabalho
    if (GetEnvironmentVariableW(L"MERCADO_PONTE_DIR", teste, MAX_PATH)) g_pasta = std::wstring(teste) + L"\\";
    CreateDirectoryW(g_pasta.c_str(), nullptr);
    // pedidos de uma sessão anterior não valem mais
    for (const wchar_t* n : {L"foto", L"jogos", L"blocos", L"escrever", L"ler", L"sonda", L"regioes", L"procurar", L"coletar", L"marcar", L"comparar", L"gravar"}) {
        DeleteFileW((g_pasta + n + L".pedido").c_str());
        DeleteFileW((g_pasta + n + L".resposta").c_str());
    }
    InitializeCriticalSection(&g_cs_nota);
    Log("ponte iniciada (pasta %ls)", g_pasta.c_str());
    std::thread(Batimento).detach();
    std::thread(Laco).detach();
    return 1;
}

// linha livre no sonda.log (o MercadoIA.lua manda os times de cada partida no set_teams)
extern "C" __declspec(dllexport) void Ponte_Nota(const char* txt) {
    if (!g_rodando || !txt) return;
    SYSTEMTIME t; GetLocalTime(&t);
    EnterCriticalSection(&g_cs_nota);
    FILE* f = _wfopen((g_pasta + L"sonda.log").c_str(), L"a");
    if (f) { fprintf(f, "%02d:%02d:%02d.%03d NOTA %s\n", t.wHour, t.wMinute, t.wSecond, t.wMilliseconds, txt); fclose(f); }
    LeaveCriticalSection(&g_cs_nota);
}

BOOL APIENTRY DllMain(HMODULE, DWORD, LPVOID) { return TRUE; }
