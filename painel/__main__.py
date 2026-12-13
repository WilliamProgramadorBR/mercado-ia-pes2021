# Mercado IA — autor: William (https://github.com/WilliamProgramadorBR)
"""python -m painel  (ou pythonw -m painel, sem console)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if os.path.isfile(os.path.join(os.path.dirname(sys.executable), f'python{sys.version_info[0]}{sys.version_info[1]}._pth')):
    # no pacote: só os módulos do próprio Mercado IA (nada do Python que o jogador tenha instalado)
    sys.path[:] = [p for p in sys.path if 'site-packages' not in p or p.startswith(os.path.dirname(sys.executable))]

if os.name == 'nt' and '--sem-elevar' not in sys.argv:
    # 12/12/2026: o GOGOSZ ULTIMATE LAUNCHER abre o jogo como administrador; sem o Painel também elevado, o vigia e a
    # Central (processos filhos dele) não conseguem ler a memória do jogo. Reabre pedindo administrador (UAC).
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'cerebro'))
    try:
        import caminhos as _cam
        if _cam.precisa_elevar():
            import ctypes
            args = ' '.join(['-m', 'painel'] + [f'"{a}"' for a in sys.argv[1:]] + ['--sem-elevar'])
            r = ctypes.windll.shell32.ShellExecuteW(None, 'runas', sys.executable, args, _cam.TOOLS, 1)
            if r > 32:
                sys.exit(0)
            # recusou o UAC: segue sem elevar (o diagnóstico avisa que a memória do jogo fica fechada)
    except Exception:  # noqa: BLE001
        pass
    finally:
        sys.path.pop(0)
sys.argv = [a for a in sys.argv if a != '--sem-elevar']

from painel.app import main  # noqa: E402

sys.exit(main())
