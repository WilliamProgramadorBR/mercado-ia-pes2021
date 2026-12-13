@echo off
REM Copia a Central no Jogo para o PES (feche o jogo antes: a DLL fica travada enquanto ele roda).
REM Nao sobrescreve o CentralNoJogo.ini que ja estiver no jogo (suas preferencias ficam).
setlocal
cd /d "%~dp0"
set "JOGO=..\..\GOGOSZ ULTIMATE 2027"
tasklist /fi "imagename eq PES2021.exe" | find /i "PES2021.exe" >nul && (echo Feche o PES antes de instalar. & exit /b 1)
if not exist "%JOGO%\modules\CentralNoJogo" mkdir "%JOGO%\modules\CentralNoJogo"
copy /y build\CentralNoJogo.dll "%JOGO%\modules\CentralNoJogo\" >nul || exit /b 1
if not exist "%JOGO%\modules\CentralNoJogo\CentralNoJogo.ini" copy /y CentralNoJogo.ini "%JOGO%\modules\CentralNoJogo\" >nul
copy /y CentralNoJogo.lua "%JOGO%\modules\" >nul || exit /b 1
findstr /c:"CentralNoJogo.lua" "%JOGO%\sider.ini" >nul || echo AVISO: falta a linha lua.module = "CentralNoJogo.lua" no sider.ini
echo Instalado.
