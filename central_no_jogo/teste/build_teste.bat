@echo off
setlocal
cd /d "%~dp0"
set "VSWHERE=%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe"
for /f "usebackq delims=" %%i in (`"%VSWHERE%" -products * -latest -property installationPath`) do set "VS=%%i"
call "%VS%\VC\Auxiliary\Build\vcvars64.bat" >nul 2>nul || exit /b 1
if not exist obj mkdir obj
cl /nologo /O2 /EHsc /utf-8 /D_CRT_SECURE_NO_WARNINGS anfitriao.cpp /Foobj\ /Feanfitriao.exe || exit /b 1
echo OK
