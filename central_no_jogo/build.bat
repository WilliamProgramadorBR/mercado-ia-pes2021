@echo off
REM Compila a Central no Jogo (CentralNoJogo.dll, 64 bits) com o Build Tools do Visual Studio 2022.
REM Uso: build.bat            -> build\CentralNoJogo.dll
setlocal
cd /d "%~dp0"
set "VSWHERE=%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe"
for /f "usebackq delims=" %%i in (`"%VSWHERE%" -products * -latest -property installationPath`) do set "VS=%%i"
if not defined VS (echo Visual Studio Build Tools nao encontrado & exit /b 1)
call "%VS%\VC\Auxiliary\Build\vcvars64.bat" >nul || exit /b 1
if not exist build\obj mkdir build\obj

cl /nologo /LD /O2 /MT /EHsc /utf-8 /std:c++17 /W3 /DNDEBUG /D_CRT_SECURE_NO_WARNINGS ^
   /DIMGUI_DISABLE_DEMO_WINDOWS /DIMGUI_DISABLE_WIN32_DEFAULT_IME_FUNCTIONS /DIMGUI_DISABLE_WIN32_DEFAULT_CLIPBOARD_FUNCTIONS ^
   /Ithird_party\imgui ^
   src\main.cpp src\ui.cpp src\dados.cpp ^
   third_party\imgui\imgui.cpp third_party\imgui\imgui_draw.cpp third_party\imgui\imgui_tables.cpp ^
   third_party\imgui\imgui_widgets.cpp third_party\imgui\imgui_demo.cpp third_party\imgui\backends\imgui_impl_dx11.cpp ^
   third_party\minhook\src\buffer.c third_party\minhook\src\hook.c third_party\minhook\src\trampoline.c ^
   third_party\minhook\src\hde\hde64.c ^
   /Fobuild\obj\ /Febuild\CentralNoJogo.dll ^
   /link user32.lib d3dcompiler.lib
if errorlevel 1 (echo FALHOU & exit /b 1)
echo OK: build\CentralNoJogo.dll
