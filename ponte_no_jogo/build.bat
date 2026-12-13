@echo off
REM Compila a Ponte no Jogo do Mercado IA (MercadoPonte.dll, 64 bits) com o Build Tools do Visual Studio 2022.
setlocal
cd /d "%~dp0"
set "VSWHERE=%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe"
for /f "usebackq delims=" %%i in (`"%VSWHERE%" -products * -latest -property installationPath`) do set "VS=%%i"
if not defined VS (echo Visual Studio Build Tools nao encontrado & exit /b 1)
call "%VS%\VC\Auxiliary\Build\vcvars64.bat" >nul || exit /b 1
if not exist build\obj mkdir build\obj
cl /nologo /LD /O2 /MT /EHsc /utf-8 /std:c++17 /W3 /DNDEBUG /D_CRT_SECURE_NO_WARNINGS src\ponte.cpp /Fobuild\obj\ /Febuild\MercadoPonte.dll
if errorlevel 1 (echo FALHOU & exit /b 1)
echo OK: build\MercadoPonte.dll
