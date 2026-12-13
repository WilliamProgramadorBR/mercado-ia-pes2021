// Teste fora do jogo: faz o papel do PES (carrega a DLL ANTES de criar a tela, como o Sider faz),
// apresenta quadros numa janela oculta 1920x1080 e salva o que a Central desenhou num BMP.
// Uso: anfitriao.exe <dll> <saida.bmp> [aba 0..2] [largura altura]
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <d3d11.h>
#include <cstdio>
#include <cstdlib>
#include <vector>
#pragma comment(lib, "d3d11.lib")
#pragma comment(lib, "user32.lib")

int main(int argc, char** argv) {
    if (argc < 3) { printf("uso: anfitriao <dll> <saida.bmp> [aba] [w h]\n"); return 2; }
    int aba = argc > 3 ? atoi(argv[3]) : 0;
    UINT W = argc > 5 ? atoi(argv[4]) : 1920, H = argc > 5 ? atoi(argv[5]) : 1080;

    HMODULE dll = LoadLibraryA(argv[1]);
    if (!dll) { printf("LoadLibrary falhou %lu\n", GetLastError()); return 1; }
    auto iniciar = (int (*)())GetProcAddress(dll, "CentralNoJogo_Iniciar");
    auto abrir = (void (*)(int))GetProcAddress(dll, "CentralNoJogo_Abrir");
    auto simular = (void (*)(int))GetProcAddress(dll, "CentralNoJogo_SimularBotoes");
    int r = iniciar();
    printf("Iniciar() = %d\n", r);
    if (r != 1) return 1;

    WNDCLASSA wc{}; wc.lpfnWndProc = DefWindowProcA; wc.hInstance = GetModuleHandleA(nullptr); wc.lpszClassName = "anfitriao";
    RegisterClassA(&wc);
    HWND w = CreateWindowA("anfitriao", "PES falso", WS_POPUP, 0, 0, W, H, nullptr, nullptr, wc.hInstance, nullptr);
    DXGI_SWAP_CHAIN_DESC sd{};
    sd.BufferCount = 1;
    sd.BufferDesc.Width = W; sd.BufferDesc.Height = H;
    sd.BufferDesc.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
    sd.BufferUsage = DXGI_USAGE_RENDER_TARGET_OUTPUT;
    sd.OutputWindow = w;
    sd.SampleDesc.Count = 1;
    sd.Windowed = TRUE;
    sd.SwapEffect = DXGI_SWAP_EFFECT_SEQUENTIAL;   // conserva a imagem depois do Present (para salvar)
    IDXGISwapChain* sc = nullptr; ID3D11Device* dev = nullptr; ID3D11DeviceContext* ctx = nullptr;
    HRESULT hr = D3D11CreateDeviceAndSwapChain(nullptr, D3D_DRIVER_TYPE_HARDWARE, nullptr, 0, nullptr, 0,
                                               D3D11_SDK_VERSION, &sd, &sc, &dev, nullptr, &ctx);
    if (FAILED(hr)) { printf("D3D falhou 0x%08lx\n", hr); return 1; }
    ID3D11Texture2D* bb = nullptr; sc->GetBuffer(0, __uuidof(ID3D11Texture2D), (void**)&bb);
    ID3D11RenderTargetView* rtv = nullptr; dev->CreateRenderTargetView(bb, nullptr, &rtv);

    abrir(1);
    for (int i = 0; i < 300; ++i) {   // ~5 s: dá tempo de ler a Central
        // RB aperta num quadro e solta no seguinte (a troca de aba e na borda de subida)
        if (i >= 30 && i < 30 + 2 * aba && (i - 30) % 2 == 0) simular(0x0200);
        float cor[4] = {0.10f, 0.36f, 0.16f, 1};   // "gramado"
        ctx->OMSetRenderTargets(1, &rtv, nullptr);
        ctx->ClearRenderTargetView(rtv, cor);
        sc->Present(0, 0);
        Sleep(16);
    }

    D3D11_TEXTURE2D_DESC td{}; bb->GetDesc(&td);
    td.Usage = D3D11_USAGE_STAGING; td.BindFlags = 0; td.CPUAccessFlags = D3D11_CPU_ACCESS_READ; td.MiscFlags = 0;
    ID3D11Texture2D* st = nullptr; dev->CreateTexture2D(&td, nullptr, &st);
    ctx->CopyResource(st, bb);
    D3D11_MAPPED_SUBRESOURCE m{};
    ctx->Map(st, 0, D3D11_MAP_READ, 0, &m);
    std::vector<unsigned char> px(W * H * 3);
    for (UINT y = 0; y < H; ++y)
        for (UINT x = 0; x < W; ++x) {
            const unsigned char* s = (const unsigned char*)m.pData + y * m.RowPitch + x * 4;
            unsigned char* d = &px[((H - 1 - y) * W + x) * 3];
            d[0] = s[2]; d[1] = s[1]; d[2] = s[0];
        }
    ctx->Unmap(st, 0);
    FILE* f = fopen(argv[2], "wb");
    BITMAPFILEHEADER fh{}; BITMAPINFOHEADER ih{};
    ih.biSize = sizeof ih; ih.biWidth = W; ih.biHeight = H; ih.biPlanes = 1; ih.biBitCount = 24; ih.biSizeImage = (DWORD)px.size();
    fh.bfType = 0x4D42; fh.bfOffBits = sizeof fh + sizeof ih; fh.bfSize = fh.bfOffBits + ih.biSizeImage;
    fwrite(&fh, sizeof fh, 1, f); fwrite(&ih, sizeof ih, 1, f); fwrite(px.data(), 1, px.size(), f); fclose(f);
    printf("salvo %s\n", argv[2]);
    TerminateProcess(GetCurrentProcess(), 0);   // a DLL tem threads soltas; sai direto
}
