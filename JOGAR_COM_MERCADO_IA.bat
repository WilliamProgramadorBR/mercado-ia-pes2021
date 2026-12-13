@echo off
chcp 65001 >nul
cd /d "%~dp0"
REM Abre o vigia do Mercado IA (minimizado), a Central do Técnico (minimizada) e o jogo pelo GOGOSZ ULTIMATE LAUNCHER.
REM A Central abre no navegador: arraste a janela para o segundo monitor.
REM 13/12/2026: o guardiao repoe o modulo no jogo se uma atualizacao do GOGOSZ apagou algo (sider.ini, modules).
python "cerebro\guardiao.py"
start "Mercado IA - vigia" /min python "cerebro\vigia.py"
start "Central do Tecnico" /min python "cerebro\central.py"
start "" /D "..\GOGOSZ ULTIMATE 2027" "GOGOSZ ULTIMATE LAUNCHER.exe"
timeout /t 3 /nobreak >nul
explorer.exe "http://127.0.0.1:8765"
