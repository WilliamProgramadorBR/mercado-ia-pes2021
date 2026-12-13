// Central no Jogo — peças compartilhadas entre os arquivos da DLL.
#pragma once
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <string>
#include <vector>
#include <mutex>
#include <atomic>

#define CNJ_VERSAO "0.1"

// ---------- registro (CentralNoJogo.log ao lado da DLL) ----------
void Log(const char* fmt, ...);

// ---------- configuração (CentralNoJogo.ini ao lado da DLL) ----------
struct Config {
    int porta = 8765;
    WORD combo_botoes = 0;      // botões XInput que abrem/fecham (segurar juntos)
    bool combo_lt = false, combo_rt = false;
    int tecla = VK_F9;          // teclado: abre/fecha (0 = desligado)
    int seg_atualiza_aberta = 5;
    int seg_atualiza_fechada = 60;
    float escala = 1.0f;        // multiplica o tamanho da letra
    std::string combo_texto = "LB+RB+BACK";
};
extern Config g_cfg;
extern std::wstring g_dir;      // pasta da DLL (termina em \)

// ---------- dados vindos da Central (127.0.0.1:porta/api/estado) ----------
struct Noticia { std::string data, texto; };
struct ProximoJogo {
    bool tem = false;
    std::string competicao, casa, fora, data, placar_provavel;
    int rodada = 0;
    bool eu_casa = true;
    int p_casa = 0, p_empate = 0, p_fora = 0;
    std::string forma_casa, forma_fora;
    int pos_casa = 0, pos_fora = 0, pts_casa = 0, pts_fora = 0;
    double forca_casa = 0, forca_fora = 0;
};
struct Dados {
    bool ok = false;            // já leu ao menos uma vez com sucesso
    std::string erro;           // último erro (vazio = última leitura deu certo)
    std::string time, tecnico, gerado_em;
    ProximoJogo jogo;
    std::vector<std::string> noticias_rodada;
    std::vector<Noticia> noticias;
    DWORD lido_em = 0;          // GetTickCount64 da última leitura boa (ms, truncado)
    int bytes = 0;
};
// Cópia segura dos dados atuais (a leitura roda em outra thread).
Dados DadosAtuais();
void IniciarLeitor();
void PedirAtualizacao();        // pede leitura imediata
extern std::atomic<bool> g_aberta;

// ---------- interface ----------
struct Controle {               // estado do controle já "digerido" para a interface
    WORD botoes = 0;            // seguros neste quadro
    WORD apertou = 0;           // apertados neste quadro (borda de subida)
    float ly = 0, ry = 0;       // -1..1 (positivo = para cima)
};
void DesenharCentral(const Controle& c, float dt, float alpha);
void CarregarFontes(float altura_tela);
