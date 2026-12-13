# Mercado IA — autor: William (https://github.com/WilliamProgramadorBR)
"""MERCADO IA — PAINEL (12/10/2026). Aplicativo Qt6 (PySide6) que reúne tudo o que antes ficava espalhado em .bat,
janelas de console e no navegador:

  Início         estado do jogo, do vigia, da Central, do técnico da IA e do duelo; botão Jogar
  Central        a Central do Técnico dentro do app (a mesma página; no celular continua pelo navegador + PIN)
  Rede neural    o duelo estatística x rede: placar das duas arenas, evolução, aprendizado e palpites
  IA adversária  o que o técnico do computador aprendeu contra você e os planos dos últimos jogos
  Configuração   pastas (jogo, saves, pesXdecrypter), verificação do Sider, chave do Gemini, automações
  Registros      o que o vigia e a Central estão fazendo, ao vivo
  Manual         como funciona e como configurar

Os serviços rodam como processos separados (servicos.py); fechar a janela deixa o Painel na bandeja do Windows.
"""
import datetime as dt
import json
import os
import sys
import time
import webbrowser

from PySide6.QtCore import QObject, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QColor, QFont, QIcon, QPainter, QPixmap, QBrush, QPen
from PySide6.QtNetwork import QLocalServer, QLocalSocket, QNetworkAccessManager, QNetworkRequest
from PySide6.QtWidgets import (QApplication, QCheckBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMenu, QMessageBox, QPlainTextEdit,
                               QPushButton, QScrollArea, QStackedWidget, QSystemTrayIcon, QTabWidget, QTableWidget,
                               QTableWidgetItem, QTextBrowser, QVBoxLayout, QWidget, QHeaderView, QComboBox, QProgressBar)

from painel import atualizar, base, servicos, sistema, verificar

import caminhos  # noqa: E402  (base.py põe o cerebro no sys.path)

URL_CENTRAL = 'http://127.0.0.1:8765/'
COR = {'fundo': '#0f1512', 'painel': '#151d18', 'linha': '#25322a', 'texto': '#e8efe9', 'mudo': '#8fa396',
       'ouro': '#f5c542', 'azul': '#1d9bf0', 'bom': '#3fb96b', 'aviso': '#e0a030', 'ruim': '#e05a4f'}
QSS = f"""
* {{ font-family: 'Segoe UI'; font-size: 10pt; color: {COR['texto']}; }}
QMainWindow, QWidget#raiz {{ background: {COR['fundo']}; }}
QWidget {{ background: transparent; }}
QListWidget#menu {{ background: {COR['painel']}; border: 0; border-right: 1px solid {COR['linha']}; padding-top: 8px; outline: 0; }}
QListWidget#menu::item {{ padding: 10px 14px; border-radius: 6px; margin: 2px 8px; color: {COR['mudo']}; }}
QListWidget#menu::item:selected {{ background: #1f2b23; color: {COR['texto']}; border-left: 3px solid {COR['ouro']}; }}
QFrame.cartao {{ background: {COR['painel']}; border: 1px solid {COR['linha']}; border-radius: 10px; }}
QLabel.titulo {{ font-size: 17pt; font-weight: 700; }}
QLabel.sub {{ color: {COR['mudo']}; }}
QLabel.h2 {{ font-size: 11pt; font-weight: 700; color: {COR['ouro']}; }}
QPushButton {{ background: #1f2b23; border: 1px solid {COR['linha']}; border-radius: 6px; padding: 7px 14px; }}
QPushButton:hover {{ border-color: {COR['ouro']}; }}
QPushButton:disabled {{ color: #5d6b62; }}
QPushButton#principal {{ background: {COR['ouro']}; color: #1a1406; font-weight: 700; border: 0; padding: 10px 22px; font-size: 11pt; }}
QLineEdit, QComboBox, QPlainTextEdit, QTextBrowser, QTableWidget {{ background: #0b100d; border: 1px solid {COR['linha']}; border-radius: 6px; padding: 5px; selection-background-color: #2c4a36; }}
QHeaderView::section {{ background: {COR['painel']}; border: 0; border-bottom: 1px solid {COR['linha']}; padding: 5px; color: {COR['mudo']}; }}
QTabWidget::pane {{ border: 1px solid {COR['linha']}; border-radius: 6px; }}
QTabBar::tab {{ background: {COR['painel']}; padding: 7px 14px; border: 1px solid {COR['linha']}; border-bottom: 0; }}
QTabBar::tab:selected {{ color: {COR['ouro']}; }}
QScrollArea {{ border: 0; }}
QCheckBox::indicator {{ width: 16px; height: 16px; }}
QScrollBar:vertical {{ background: {COR['fundo']}; width: 10px; margin: 0; }}
QScrollBar:horizontal {{ background: {COR['fundo']}; height: 10px; margin: 0; }}
QScrollBar::handle {{ background: #2c3a31; border-radius: 5px; min-height: 30px; min-width: 30px; }}
QScrollBar::handle:hover {{ background: #3b4d41; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}
QToolTip {{ background: {COR['painel']}; color: {COR['texto']}; border: 1px solid {COR['linha']}; padding: 4px; }}
"""


def nosso_time():
    """Nome do time do usuário (da última reunião), como título: 'Manchester United'."""
    import glob
    arqs = glob.glob(os.path.join(base.HIST, 'central_ML*.json'))
    if arqs:
        t = (ler_json(max(arqs, key=os.path.getmtime), {}) or {}).get('time')
        if t:
            try:
                import clube
                return clube.nome_time(t)
            except Exception:  # noqa: BLE001
                return t.title()
    return 'seu time'


def fmt_gols(v):
    """+1,2 / −0,4 (gols de saldo, com vírgula)."""
    if v is None:
        return '—'
    return ('+' if v >= 0 else '−') + f'{abs(v):.1f}'.replace('.', ',')


def porque_txt(pq, n=4):
    return ' · '.join(f'{g} {fmt_gols(v)}' for g, v in pq[:n])


def esc_html(t):
    return str(t).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def icone_app():
    pm = QPixmap(64, 64)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setBrush(QBrush(QColor('#14532d')))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawRoundedRect(2, 2, 60, 60, 14, 14)
    p.setPen(QPen(QColor(COR['ouro'])))
    f = QFont('Segoe UI', 30, QFont.Weight.Black)
    p.setFont(f)
    p.drawText(pm.rect(), Qt.AlignmentFlag.AlignCenter, 'M')
    p.end()
    return QIcon(pm)


def cartao(*widgets, layout=None):
    f = QFrame()
    f.setProperty('class', 'cartao')
    l = layout or QVBoxLayout()
    l.setContentsMargins(14, 12, 14, 12)
    for w in widgets:
        l.addWidget(w) if isinstance(w, QWidget) else l.addLayout(w)
    f.setLayout(l)
    return f


def rotulo(txt, classe=None, rico=False):
    l = QLabel(txt)
    l.setWordWrap(True)
    if classe:
        l.setProperty('class', classe)
    if rico:
        l.setTextFormat(Qt.TextFormat.RichText)
        l.setOpenExternalLinks(True)
    return l


def ler_json(arq, padrao=None):
    try:
        with open(arq, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return padrao


def mtime_txt(arq):
    try:
        t = os.path.getmtime(arq)
    except OSError:
        return None, None
    seg = time.time() - t
    quando = 'agora' if seg < 60 else f'há {int(seg // 60)} min' if seg < 3600 else f'há {int(seg // 3600)} h' if seg < 86400 else dt.datetime.fromtimestamp(t).strftime('%d/%m %H:%M')
    return seg, quando


class Sinais(QObject):
    """Resultados que chegam de threads de fundo (verificação e download da atualização) para a janela."""
    achou = Signal(object)          # info da atualização ou None
    erro = Signal(str)
    progresso = Signal(int, int)
    baixou = Signal(str)
    diagnostico = Signal(str, str)   # (relatório, arquivo)


# ====================================================================== Início
class PaginaInicio(QWidget):
    def __init__(self, janela):
        super().__init__()
        self.j = janela
        v = QVBoxLayout(self)
        v.setContentsMargins(24, 20, 24, 20)
        v.setSpacing(14)
        topo = QHBoxLayout()
        tt = QVBoxLayout()
        tt.addWidget(rotulo('Mercado IA', 'titulo'))
        tt.addWidget(rotulo('PES 2021 · Master League viva: mercado, vestiário, imprensa, IA adversária e o duelo estatística x rede neural', 'sub'))
        topo.addLayout(tt, 1)
        self.b_jogar = QPushButton('▶  Jogar')
        self.b_jogar.setObjectName('principal')
        self.b_jogar.clicked.connect(self.j.jogar)
        self.b_serv = QPushButton('Ligar serviços')
        self.b_serv.clicked.connect(self.alternar)
        topo.addWidget(self.b_serv)
        topo.addWidget(self.b_jogar)
        v.addLayout(topo)
        self.aviso = rotulo('', rico=True)
        self.aviso.hide()
        v.addWidget(self.aviso)
        # faixa "nova versão disponível" (atualizacao.py)
        self.faixa_att = QFrame()
        self.faixa_att.setStyleSheet(f'QFrame {{ background: #13283f; border: 1px solid {COR["azul"]}; border-radius: 8px; }}')
        fh = QHBoxLayout(self.faixa_att)
        fh.setContentsMargins(14, 10, 14, 10)
        self.att_txt = rotulo('')
        self.att_txt.setTextFormat(Qt.TextFormat.RichText)
        fh.addWidget(self.att_txt, 1)
        self.b_att = QPushButton('Atualizar agora')
        self.b_att.setObjectName('principal')
        self.b_att.clicked.connect(lambda: self.j.instalar_atualizacao())
        fh.addWidget(self.b_att)
        self.faixa_att.hide()
        v.addWidget(self.faixa_att)
        # 19/10/2026: o mercado gravou no save e o jogo ainda não carregou (mercado_fluxo.recarga)
        self.faixa_rec = QFrame()
        self.faixa_rec.setObjectName('faixaRec')
        self.faixa_rec.setStyleSheet(f'QFrame#faixaRec {{ background: #3a1512; border: 1px solid {COR["ruim"]}; border-radius: 8px; }}')
        fr = QHBoxLayout(self.faixa_rec)
        fr.setContentsMargins(14, 10, 14, 10)
        self.rec_txt = rotulo('', rico=True)
        fr.addWidget(self.rec_txt, 1)
        b_rec = QPushButton('Ver o Mercado IA')
        b_rec.clicked.connect(lambda: self.j.ir('mercado'))
        fr.addWidget(b_rec)
        self.faixa_rec.hide()
        v.addWidget(self.faixa_rec)
        g = QGridLayout()
        g.setSpacing(12)
        self.cards = {}
        for i, (k, t) in enumerate([('jogo', 'Jogo'), ('vigia', 'Vigia'), ('central', 'Central do Técnico'),
                                    ('reuniao', 'Última reunião'), ('tecnico', 'Técnico da IA'), ('duelo', 'Duelo estatística x rede'),
                                    ('plano', 'Plano do próximo adversário')]):
            tit = rotulo(t, 'sub')
            val = rotulo('—')
            val.setStyleSheet('font-size: 13pt; font-weight: 600;')
            det = rotulo('', 'sub')
            self.cards[k] = (val, det)
            g.addWidget(cartao(tit, val, det), i // 3, i % 3)
        v.addLayout(g)
        v.addWidget(rotulo('Dica: feche a janela à vontade — o Painel fica na bandeja (perto do relógio) e os serviços continuam.', 'sub'))
        v.addStretch(1)

    def mostrar_atualizacao(self, info):
        if not info:
            self.faixa_att.hide()
            return
        tipo = 'rápida, só o código (alguns segundos)' if info['tipo'] == 'leve' else 'completa, pelo instalador (alguns minutos)'
        notas = (info.get('notas') or '').strip().replace('\n', '<br>')
        self.att_txt.setText(f'<b style="font-size:12pt">⬆ Nova versão {esc_html(info["versao"])} disponível</b> '
                             f'<span style="color:{COR["mudo"]}">(você tem a {base.VERSAO}) · atualização {tipo}</span>'
                             + (f'<br><span style="color:{COR["mudo"]}">{notas[:600]}</span>' if notas else ''))
        self.faixa_att.show()

    def mostrar_recarga(self, rc):
        if not rc:
            self.faixa_rec.hide()
            return
        self.rec_txt.setText(f'<b style="font-size:12pt;color:{COR["ruim"]}">⚠ Volte ao menu do jogo e CARREGUE a carreira</b><br>'
                             f'<span style="color:{COR["texto"]}">{esc_html(rc.get("motivo") or "")} gravada(s) no save às '
                             f'{esc_html((rc.get("quando") or "")[11:16])}. Se o jogo salvar antes, grava por cima.</span>')
        self.faixa_rec.show()

    def alternar(self):
        if any(s.querer for s in self.j.serv.s.values()):
            self.j.serv.desligar_tudo()
        else:
            self.j.serv.ligar_tudo()
        self.atualizar()

    def marcar(self, k, valor, detalhe='', cor=None):
        val, det = self.cards[k]
        val.setText(valor)
        val.setStyleSheet(f'font-size: 13pt; font-weight: 600; color: {cor or COR["texto"]};')
        det.setText(detalhe)

    def atualizar(self):
        S = self.j.serv.s
        ligado = any(s.querer for s in S.values())
        self.b_serv.setText('Desligar serviços' if ligado else 'Ligar serviços')
        aberto = sistema.jogo_aberto()
        self.marcar('jogo', 'aberto' if aberto else 'fechado', 'PES2021.exe', COR['bom'] if aberto else COR['mudo'])
        seg, q = mtime_txt(os.path.join(base.HIST, 'vigia_vivo.txt'))
        vivo = S['vigia'].rodando()
        self.marcar('vigia', 'rodando' if vivo else 'parado', f'batimento {q}' if q else 'sem batimento ainda',
                    COR['bom'] if vivo and seg is not None and seg < 60 else COR['aviso'] if vivo else COR['ruim'] if ligado else COR['mudo'])
        c_ok = self.j.central_ok
        self.marcar('central', 'no ar' if c_ok else 'fora do ar', URL_CENTRAL if c_ok else ('iniciando...' if S['central'].rodando() else 'desligada'),
                    COR['bom'] if c_ok else COR['aviso'] if S['central'].rodando() else COR['mudo'])
        est = ler_json(os.path.join(base.HIST, 'vestiario_estado.json'), {}) or {}
        seg, q = mtime_txt(os.path.join(base.HIST, 'vestiario_estado.json'))
        self.marcar('reuniao', q or '—', 'o vestiário, a imprensa e o momento são atualizados a cada save')
        ei = ler_json(os.path.join(base.HIST, 'escalacao_ia.json'), {}) or {}
        u = ei.get('ultima') or {}
        self.marcar('tecnico', f'{u.get("escritas", 0)} escalação(ões)' if u else '—',
                    f'última passada: {u.get("quando", "—")} (data do jogo {"/".join(str(x) for x in (u.get("hoje") or [])[::-1])})' if u else 'roda com o jogo aberto numa carreira')
        try:
            import duelo
            r = duelo.resumo()
            nome = {'estatistica': 'Estatística', 'rede': 'Rede neural'}
            pu, ps_ = r['usuario']['placar'], r['simulados']['placar']
            self.marcar('duelo', f'{nome[r["simulados"]["lider"]]} · {nome[r["usuario"]["lider"]]}',
                        f'jogos da IA: {ps_["estatistica"]} x {ps_["rede"]} ({ps_["jogos"]}/100) · seus jogos: {pu["estatistica"]} x {pu["rede"]} ({pu["jogos"]}/100)')
        except Exception as e:  # noqa: BLE001
            self.marcar('duelo', '—', str(e)[:80])
        # 19/10/2026: o plano do adversário já está escrito no jogo? (o próximo e, com antecedência, o seguinte)
        ia = ler_json(os.path.join(base.HIST, 'ia_adversaria.json'), {}) or {}
        ats = sorted(ia.get('ativos') or ([ia['ativo']] if ia.get('ativo') else []), key=lambda a: a.get('data') or [])
        if ats:
            a0 = ats[0]
            dm = lambda d: f'{d[2]:02d}/{d[1]:02d}' if d else '?'
            seg = f' · seguinte: {ats[1]["nome"].title()} ({dm(ats[1].get("data"))}) já preparado' if len(ats) > 1 else ''
            self.marcar('plano', f'{a0["nome"].title()} ({dm(a0.get("data"))}) ✓',
                        (f'pronto às {(a0.get("quando") or "")[11:16]} · {a0.get("plano") or ""}' if a0.get('quando') else 'pronto') + seg,
                        COR['bom'])
        else:
            self.marcar('plano', '—', 'a IA prepara o adversário segundos depois de cada jogo seu (com o jogo e a Central abertos)')
        erros = [i for i in self.j.verificacao if i.estado == 'erro']
        if erros:
            self.aviso.setText(f'<span style="color:{COR["ruim"]}">⚠ Falta configurar: {", ".join(i.titulo for i in erros)}.</span> '
                               f'<a href="#config" style="color:{COR["ouro"]}">Abrir a Configuração</a>')
            self.aviso.linkActivated.connect(lambda _: self.j.ir('config')) if not self.aviso.property('lig') else None
            self.aviso.setProperty('lig', True)
            self.aviso.show()
        else:
            self.aviso.hide()


# ====================================================================== Central (web)
class PaginaCentral(QWidget):
    def __init__(self, janela):
        super().__init__()
        self.j = janela
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        barra = QHBoxLayout()
        barra.setContentsMargins(12, 8, 12, 8)
        self.info = rotulo('A Central do Técnico dentro do Painel.', 'sub')
        barra.addWidget(self.info, 1)
        b1 = QPushButton('Recarregar')
        b2 = QPushButton('Abrir no navegador')
        b2.clicked.connect(lambda: webbrowser.open(URL_CENTRAL))
        barra.addWidget(b1)
        barra.addWidget(b2)
        v.addLayout(barra)
        self.web = None
        try:
            from PySide6.QtWebEngineWidgets import QWebEngineView
            self.web = QWebEngineView()
            self.web.page().setBackgroundColor(QColor(COR['fundo']))
            self._ligar_notificacoes()
            b1.clicked.connect(self.carregar)
            v.addWidget(self.web, 1)
        except Exception as e:  # noqa: BLE001 - sem o motor web: abre no navegador
            v.addWidget(rotulo(f'O visualizador embutido não está disponível ({e}). Use "Abrir no navegador".'))
            b1.clicked.connect(lambda: webbrowser.open(URL_CENTRAL))
        self.carregou = False

    def _ligar_notificacoes(self):
        """As notificações da Central (sininho) aparecem como aviso do Windows pela bandeja do Painel."""
        from PySide6 import QtWebEngineCore as W
        pg = self.web.page()
        self._ultima_notif = None

        def apresentar(n):
            self._ultima_notif = n
            n.show()
            self.j.bandeja.showMessage(n.title(), n.message(), icone_app(), 8000)
        try:
            pg.profile().setNotificationPresenter(apresentar)
        except Exception:  # noqa: BLE001
            return
        if hasattr(pg, 'permissionRequested'):          # Qt 6.8+
            pg.permissionRequested.connect(lambda p: p.grant() if p.permissionType() == W.QWebEnginePermission.PermissionType.Notifications else None)
        else:
            pg.featurePermissionRequested.connect(lambda url, f: pg.setFeaturePermission(
                url, f, W.QWebEnginePage.PermissionPolicy.PermissionGrantedByUser) if f == W.QWebEnginePage.Feature.Notifications else None)

        def clicou():
            self.j.mostrar()
            self.j.ir('central')
            if self._ultima_notif is not None:
                self._ultima_notif.click()
        self.j.bandeja.messageClicked.connect(clicou)

    def carregar(self):
        if self.web is not None and self.j.central_ok:
            self.web.setUrl(QUrl(URL_CENTRAL))
            self.carregou = True

    def mostrar(self):
        if not self.carregou:
            self.carregar()
        rede = self.j.rede_lan
        if rede and rede.get('rede'):
            self.info.setText(f'No celular (mesma rede Wi-Fi): {rede.get("url", "")} · PIN na página da Central, no PC.')
        elif not self.j.central_ok:
            self.info.setText('A Central ainda não está no ar: ligue os serviços na aba Início.')


# ====================================================================== Rede neural
class PaginaRede(QWidget):
    def __init__(self, janela):
        super().__init__()
        self.j = janela
        area = QScrollArea()
        area.setWidgetResizable(True)
        dentro = QWidget()
        self.v = QVBoxLayout(dentro)
        self.v.setContentsMargins(24, 20, 24, 20)
        self.v.setSpacing(14)
        self.v.addWidget(rotulo('Duelo: estatística x rede neural', 'titulo'))
        self.v.addWidget(rotulo('Bolão a cada jogo: placar exato 3 pontos, saldo certo 2, vencedor certo 1. '
                                'Quem somar mais nos últimos 100 jogos de uma arena passa a decidir: nos jogos da IA, o rodízio de '
                                'titulares; nos seus jogos, o plano tático do adversário. A estatística nunca é apagada: ela segue '
                                'competindo e volta a mandar se passar à frente.', 'sub'))
        linha = QHBoxLayout()
        self.arena = {}
        for a, t in (('usuario', 'Seus jogos'), ('simulados', 'Jogos da IA (simulados)')):
            tit = rotulo(t, 'h2')
            lid = rotulo('')
            lid.setStyleSheet('font-size: 13pt; font-weight: 600;')
            plc = rotulo('')
            det = rotulo('', 'sub')
            self.arena[a] = (lid, plc, det)
            linha.addWidget(cartao(tit, lid, plc, det), 1)
        self.v.addLayout(linha)
        self.grafico = self._grafico()
        self.vazio_g = rotulo('O gráfico aparece quando os primeiros jogos da IA forem pontuados (na próxima rodada de clubes com o jogo aberto).', 'sub')
        if self.grafico is not None:
            self.v.addWidget(cartao(rotulo('Pontos acumulados nos jogos da IA', 'h2'), self.vazio_g, self.grafico))
        self.perdas = self._grafico(altura=200)
        self.vazio_p = rotulo('A curva aparece depois do primeiro treino com jogos novos.', 'sub')
        if self.perdas is not None:
            self.v.addWidget(cartao(rotulo('Aprendizado da rede (perda média a cada treino; quanto mais baixo, melhor ela explica os placares)', 'h2'), self.vazio_p, self.perdas))
        # 13/10/2026: a ficha do próximo jogo (físico, desfalques, vestiário) e o porquê de cada palpite
        self.ficha = rotulo('', rico=True)
        self.ficha.setWordWrap(True)
        self.v.addWidget(cartao(rotulo('Próximo jogo: ficha e por quê', 'h2'), self.ficha))
        self.autopsia = rotulo('', rico=True)   # 22/10/2026: por que o último jogo deu diferente do previsto
        self.autopsia.setWordWrap(True)
        self.v.addWidget(cartao(rotulo('Autópsia do último jogo', 'h2'), self.autopsia))
        self.tab = QTableWidget(0, 5)
        self.tab.setHorizontalHeaderLabels(['Jogo', 'Resultado', '📊 Palpite da estatística', '🧠 Palpite da rede neural', 'Quem foi melhor'])
        self.tab.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.tab.verticalHeader().hide()
        self.tab.setWordWrap(True)
        self.tab.setMinimumHeight(300)
        legenda = rotulo('Placares sempre no formato <b>mandante x visitante</b>. Cada palpite ganha: <b>3</b> pelo placar exato · '
                         '<b>2</b> pelo saldo certo · <b>1</b> pelo vencedor (ou empate) certo · <b>0</b> se errar. '
                         'Passe o mouse num palpite para ver o porquê, e no resultado para ver a autópsia do jogo. '
                         '<b>Merecido</b> = o placar que as chances no gol davam.', 'sub', rico=True)
        self.v.addWidget(cartao(rotulo('Palpites nos seus jogos', 'h2'), legenda, self.tab))
        bar = QHBoxLayout()
        self.b_estudar = QPushButton('Estudar o histórico do save de novo')
        self.b_estudar.setToolTip('Reaprende do zero com todas as súmulas do save (leva ~1 minuto). O placar do duelo não muda.')
        self.b_estudar.clicked.connect(self.estudar)
        bar.addWidget(self.b_estudar)
        bar.addStretch(1)
        self.v.addLayout(bar)
        self.saida = QPlainTextEdit()
        self.saida.setReadOnly(True)
        self.saida.setMaximumHeight(120)
        self.saida.hide()
        self.v.addWidget(self.saida)
        self.v.addStretch(1)
        area.setWidget(dentro)
        out = QVBoxLayout(self)
        out.setContentsMargins(0, 0, 0, 0)
        out.addWidget(area)
        self.proc = None

    @staticmethod
    def _calib(c):
        """19/10/2026: calibração além do bolão (menor = melhor): RPS = erro no resultado, NLL = erro nos gols."""
        if not c or not c.get('estatistica') or not c.get('rede'):
            return ''
        e, r = c['estatistica'], c['rede']
        f = lambda v, d: f'{v:.{d}f}'.replace('.', ',')
        return (f' · Calibração nos últimos {e["jogos"]} jogos (menor = melhor) — resultado (RPS): estatística {f(e["rps"], 3)} x '
                f'{f(r["rps"], 3)} rede · gols (NLL): {f(e["nll"], 2)} x {f(r["nll"], 2)}')

    def _grafico(self, altura=260):
        try:
            from PySide6.QtCharts import QChart, QChartView
        except Exception:  # noqa: BLE001
            return None
        ch = QChart()
        ch.setBackgroundBrush(QBrush(QColor(COR['painel'])))
        ch.setPlotAreaBackgroundVisible(False)
        ch.legend().setLabelColor(QColor(COR['texto']))
        ch.setMargins(__import__('PySide6.QtCore', fromlist=['QMargins']).QMargins(4, 4, 4, 4))
        vw = QChartView(ch)
        vw.setRenderHint(QPainter.RenderHint.Antialiasing)
        vw.setMinimumHeight(altura)
        vw.setStyleSheet('background: transparent; border: 0;')
        return vw

    def _series(self, view, series, eixo_x, eixo_y):
        from PySide6.QtCharts import QLineSeries, QValueAxis
        ch = view.chart()
        ch.removeAllSeries()
        for ax in list(ch.axes()):
            ch.removeAxis(ax)
        ax_x, ax_y = QValueAxis(), QValueAxis()
        for ax, t in ((ax_x, eixo_x), (ax_y, eixo_y)):
            ax.setTitleText(t)
            ax.setLabelsColor(QColor(COR['mudo']))
            ax.setTitleBrush(QBrush(QColor(COR['mudo'])))
            ax.setGridLineColor(QColor(COR['linha']))
            ax.setLabelFormat('%d' if ax is ax_x else '%.1f' if eixo_y.startswith('perda') else '%d')
        ch.addAxis(ax_x, Qt.AlignmentFlag.AlignBottom)
        ch.addAxis(ax_y, Qt.AlignmentFlag.AlignLeft)
        mx_x = mx_y = 1
        mn_y = None
        for nome, cor, pts in series:
            s = QLineSeries()
            s.setName(nome)
            pen = QPen(QColor(cor))
            pen.setWidth(2)
            s.setPen(pen)
            for x, y in pts:
                s.append(x, y)
                mx_x, mx_y = max(mx_x, x), max(mx_y, y)
                mn_y = y if mn_y is None else min(mn_y, y)
            ch.addSeries(s)
            s.attachAxis(ax_x)
            s.attachAxis(ax_y)
        ax_x.setRange(0, mx_x)
        ax_x.setTickCount(min(6, int(mx_x) + 1) if mx_x >= 1 else 2)
        ax_y.setRange(min(0, mn_y or 0) if not eixo_y.startswith('perda') else (mn_y or 0) * 0.95, mx_y * 1.05)

    def atualizar(self):
        try:
            import duelo
            e = duelo.estado()
            r = duelo.resumo()
        except Exception as ex:  # noqa: BLE001
            self.arena['usuario'][0].setText(f'indisponível: {ex}')
            return
        nome = {'estatistica': '📊 Estatística', 'rede': '🧠 Rede neural'}
        for a, (lid, plc, det) in self.arena.items():
            x = r[a]
            pl = x['placar']
            lid.setText(f'Decide: {nome[x["lider"]]}')
            plc.setText(f'<span style="color:{COR["ouro"]}">Estatística {pl["estatistica"]}</span> × '
                        f'<span style="color:{COR["azul"]}">{pl["rede"]} Rede</span>')
            plc.setTextFormat(Qt.TextFormat.RichText)
            det.setText(f'{pl["jogos"]} de 100 jogos pontuados · placares exatos {pl["exatos"]["estatistica"]} x {pl["exatos"]["rede"]} · '
                        f'vencedor certo {pl["vencedor"]["estatistica"]} x {pl["vencedor"]["rede"]} · '
                        f'{x["pendentes"]} palpite(s) esperando o jogo'
                        + (''.join(f' · {t["lider"]} assumiu em {"/".join(map(str, t["data"][::-1]))}' for t in x['trocas']) if x['trocas'] else '')
                        + self._calib(pl.get('calibracao')))
        hs = e['arenas']['simulados']['hist']
        if self.grafico is not None:
            self.grafico.setVisible(bool(hs))
            self.vazio_g.setVisible(not hs)
            ae = ar = 0
            pe, pr = [(0, 0)], [(0, 0)]
            for i, h in enumerate(hs, 1):
                ae += h['p_est']
                ar += h['p_rede']
                pe.append((i, ae))
                pr.append((i, ar))
            self._series(self.grafico, [('Estatística', COR['ouro'], pe), ('Rede neural', COR['azul'], pr)], 'jogos pontuados', 'pontos')
        if self.perdas is not None:
            ss = []
            for a, cor, t in (('simulados', COR['azul'], 'jogos da IA'), ('usuario', '#9b7bff', 'seus jogos')):
                try:
                    perdas = (getattr(duelo.rede(a), 'extra', None) or {}).get('perdas') or []
                except Exception:  # noqa: BLE001
                    perdas = []
                if perdas:
                    ss.append((t, cor, [(i, p) for i, (_, p) in enumerate(perdas, 1)]))
            self.perdas.setVisible(bool(ss))
            self.vazio_p.setVisible(not ss)
            if ss:
                self._series(self.perdas, ss, 'treinos', 'perda')
        self._tabela_palpites(e)
        self._ficha(r['usuario'])

    def _ficha(self, u):
        p = u.get('proximo')
        vc = u.get('voce') or {}
        voce = (f'<span style="color:{COR["mudo"]}">Você nas contas: supera a força dos elencos em '
                f'{fmt_gols(vc.get("media"))} gol por jogo em média · momento {fmt_gols(vc.get("momento"))} · '
                f'seus jogos têm {str(round(vc.get("gols_por_jogo") or 0, 1)).replace(".", ",")} gols em média</span>')
        if not p:
            self.ficha.setText('O próximo jogo aparece aqui quando a IA adversária preparar o rival (com a Central e o jogo abertos).<br>' + voce)
            return
        nos = nosso_time()
        linhas = [f'<b>{"/".join(str(x) for x in (p.get("data") or [])[::-1])} · {esc_html(p.get("adv") or "?")}</b>']
        for t in p.get('ficha_txt') or []:
            linhas.append(esc_html(t))
        fis = p.get('fisico') or {}
        if fis.get('nos'):
            linhas.append(f'<span style="color:{COR["ruim"]}">⚠ {esc_html(nos)} no limite: {esc_html(fis["nos"])}</span>')
        if fis.get('adv'):
            linhas.append(f'<span style="color:{COR["bom"]}">✔ o {esc_html(p.get("adv") or "rival")} chega cansado: {esc_html(fis["adv"])}</span>')
        for k, nome, cor in (('estatistica', '📊 Estatística', COR['ouro']), ('rede', '🧠 Rede neural', COR['azul'])):
            g = p.get('est' if k == 'estatistica' else 'rede')
            pq = (p.get('porque') or {}).get(k) or []
            txt = f'{nome}: <b>{esc_html(nos)} {g[0]} x {g[1]} {esc_html(p.get("adv") or "")}</b>' if g else f'{nome}: —'
            if pq:
                txt += ' — ' + porque_txt(pq)
            linhas.append(f'<span style="color:{cor}">{txt}</span>')
        self.ficha.setText('<br>'.join(linhas) + '<br>' + voce)

    def _autopsia(self, aut):
        if not aut:
            self.autopsia.setText('Aparece depois do próximo jogo salvo: o que os números do jogo dizem sobre o palpite.')
            return
        a = aut[max(aut)]
        v = a.get('veredito') or {}
        cab = f'<b>{"/".join(str(x) for x in (a.get("data") or [])[::-1])} · {esc_html(a.get("adv") or "?")}</b>'
        linhas = [cab] + [esc_html(t) for t in a.get('texto') or []]
        if v:
            cor = COR['ruim'] if v.get('rede_pesou_a_mao') else COR['bom'] if v.get('rede_ajudou') else COR['mudo']
            linhas.append(f'<span style="color:{cor}">Erro da rede: {fmt_gols(v.get("erro_rede"))} de saldo = '
                          f'azar {fmt_gols(v.get("azar"))} + leitura {fmt_gols(v.get("leitura_rede"))}</span>')
        try:   # o julgamento da rede sobre ela mesma (autopsia.autoavaliacao), calculado aqui com as autópsias
            vs = [x['veredito'] for k, x in sorted(aut.items(), reverse=True) if x.get('veredito')][:20]
            if len(vs) >= 5:
                med = lambda k: sum(abs(y[k]) for y in vs) / len(vs)
                aj, pm = sum(1 for y in vs if y['rede_ajudou']), sum(1 for y in vs if y['rede_pesou_a_mao'])
                n1 = lambda x: f'{x:.1f}'.replace('.', ',')
                linhas.append(f'<br><b>Julgamento da rede</b> (últimos {len(vs)} jogos com números): a correção dela '
                              f'<span style="color:{COR["bom"]}">ajudou em {aj}</span> e '
                              f'<span style="color:{COR["ruim"]}">pesou a mão em {pm}</span>. Erro médio de leitura do jogo: '
                              f'rede {n1(med("leitura_rede"))} x estatística {n1(med("leitura_est"))} gol; '
                              f'azar médio (finalização e goleiro): {n1(med("azar"))} gol.')
        except Exception:  # noqa: BLE001
            pass
        self.autopsia.setText('<br>'.join(linhas))

    # 13/10/2026: o quadro conta a história de cada jogo — quem jogou onde, o que cada um apostou e quanto fez
    def _tabela_palpites(self, e):
        nos = nosso_time()
        us = list(reversed(e['arenas']['usuario']['hist'][-15:]))
        pend = sorted(e['arenas']['usuario']['pend'].values(), key=lambda p: p.get('data') or [])
        linhas = [(p, True) for p in pend] + [(h, False) for h in us]
        self.tab.setRowCount(len(linhas))
        COR_RES = {'vitória': COR['bom'], 'empate': COR['aviso'], 'derrota': COR['ruim']}
        FEZ = {'vitória': 'você venceu', 'empate': 'empate', 'derrota': 'você perdeu'}
        APOSTA = {'vitória': 'você vence', 'empate': 'empate', 'derrota': 'você perde'}
        COR_PTS = {3: COR['bom'], 2: '#8fd14f', 1: COR['aviso'], 0: COR['ruim']}
        MOTIVO = {3: 'placar exato', 2: 'saldo certo', 1: 'vencedor certo', 0: 'errou'}
        aut = ler_json(os.path.join(base.HIST, 'autopsias.json'), {}) or {}   # 22/10/2026: autopsia.py
        self._autopsia(aut)

        def res(g):   # g = [gols do usuário, gols do adversário]
            return 'vitória' if g[0] > g[1] else 'empate' if g[0] == g[1] else 'derrota'

        def placar(g, fora):   # mandante x visitante
            return f'{g[1]} x {g[0]}' if fora else f'{g[0]} x {g[1]}'

        def item(txt, cor=None, negrito=False):
            it = QTableWidgetItem(txt)
            it.setFlags(Qt.ItemFlag.ItemIsEnabled)
            if cor:
                it.setForeground(QColor(cor))
            if negrito:
                f = it.font()
                f.setBold(True)
                it.setFont(f)
            return it
        for i, (h, futuro) in enumerate(linhas):
            fora = bool(h.get('inverter'))            # o adversário é o mandante
            adv = h.get('adv') or '?'
            casa, visit = (adv, nos) if fora else (nos, adv)
            data = '/'.join(str(x) for x in (h.get('data') or [])[::-1])
            self.tab.setItem(i, 0, item(f'{data}\n{casa} x {visit}'))
            if futuro:
                self.tab.setItem(i, 1, item('a jogar', COR['mudo']))
            else:
                r = res(h['real'])
                a = aut.get('%04d-%02d-%02d' % tuple((h.get('data') or [0, 0, 0])[:3])) or {}
                mer = a.get('merecido')
                txt = f'{placar(h["real"], fora)}\n{FEZ[r]}' + (f'\nmerecido {placar([f"{x:.1f}".replace(".", ",") for x in mer], fora)}' if mer else '')
                it = item(txt, COR_RES[r], True)
                if a.get('texto'):
                    it.setToolTip('Autópsia do jogo:\n' + '\n'.join('  ' + t for t in a['texto']))
                self.tab.setItem(i, 1, it)
            for col, (k, kp) in ((2, ('est', 'p_est')), (3, ('rede', 'p_rede'))):
                g = h.get(k)
                if not g:
                    self.tab.setItem(i, col, item('—'))
                    continue
                aposta = res(g)
                if futuro:
                    it = item(f'{placar(g, fora)}\naposta: {APOSTA[aposta]}', COR['texto'])
                else:
                    p = h.get(kp, 0)
                    it = item(f'{placar(g, fora)}\n+{p} · {MOTIVO.get(p, "")}', COR_PTS.get(p), p > 0)
                pq = (h.get('porque') or {}).get('estatistica' if k == 'est' else 'rede')
                if pq:   # 13/10/2026: o porquê do palpite (gols de saldo para o seu time)
                    it.setToolTip('Por que (gols de saldo para o seu time):\n' + '\n'.join(f'  {g_} {fmt_gols(v)}' for g_, v in pq))
                self.tab.setItem(i, col, it)
            if futuro:
                quem = {'estatistica': '📊 Estatística', 'rede': '🧠 Rede neural'}.get(h.get('decidiu'), '—')
                self.tab.setItem(i, 4, item(f'a decidir\nplano do rival por: {quem}', COR['mudo']))
            else:
                pe, pr = h.get('p_est', 0), h.get('p_rede', 0)
                melhor = '📊 Estatística' if pe > pr else '🧠 Rede neural' if pr > pe else 'empate'
                self.tab.setItem(i, 4, item(f'{melhor}\n{pe} x {pr} pontos', COR['ouro'] if pe != pr else COR['mudo'], pe != pr))
        self.tab.resizeRowsToContents()

    def estudar(self):
        if self.proc is not None:
            return
        from PySide6.QtCore import QProcess
        self.saida.clear()
        self.saida.show()
        self.b_estudar.setEnabled(False)
        self.proc = QProcess(self)
        self.proc.setWorkingDirectory(base.CEREBRO)
        self.proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.proc.readyReadStandardOutput.connect(lambda: self.saida.appendPlainText(bytes(self.proc.readAllStandardOutput()).decode('utf-8', 'replace').rstrip()))

        def fim(*_):
            self.proc = None
            self.b_estudar.setEnabled(True)
            import duelo
            duelo._REDES.clear()
            self.atualizar()
        self.proc.finished.connect(fim)
        env = __import__('PySide6.QtCore', fromlist=['QProcessEnvironment']).QProcessEnvironment.systemEnvironment()
        env.insert('PYTHONIOENCODING', 'utf-8')
        env.insert('MERCADO_IA_SEM_JANELA', '1')
        self.proc.setProcessEnvironment(env)
        self.proc.start(base.python_console(), ['-s', os.path.join(base.CEREBRO, 'pretreinar_rede.py')])


# ====================================================================== IA adversária
class PaginaIA(QWidget):
    def __init__(self, janela):
        super().__init__()
        v = QVBoxLayout(self)
        v.setContentsMargins(24, 20, 24, 20)
        v.setSpacing(12)
        v.addWidget(rotulo('IA adversária', 'titulo'))
        v.addWidget(rotulo('Antes de cada jogo seu, o técnico do computador estuda o seu time (olheiro), monta o plano dele dentro do '
                           'estilo do clube e aprende com o resultado. Nada de atributos turbinados: só tática.', 'sub'))
        self.resumo = rotulo('', rico=True)
        v.addWidget(cartao(rotulo('O que ela aprendeu contra você', 'h2'), self.resumo))
        self.tab = QTableWidget(0, 6)
        self.tab.setHorizontalHeaderLabels(['Data', 'Adversário', 'Técnico', 'Plano', 'Instruções', 'Resultado'])
        self.tab.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.tab.verticalHeader().hide()
        v.addWidget(cartao(rotulo('Últimos jogos', 'h2'), self.tab), 1)

    def atualizar(self):
        e = ler_json(os.path.join(base.HIST, 'ia_adversaria.json'), {}) or {}
        r = e.get('resumo') or {}
        bom = ', '.join(f'{n} ({m:+.2f})' for n, m, _ in r.get('melhores') or []) or '—'
        ruim = ', '.join(f'{n} ({m:+.2f})' for n, m, _ in r.get('piores') or []) or '—'
        self.resumo.setText(f'{r.get("jogos", 0)} jogo(s) analisado(s).<br><b style="color:{COR["bom"]}">Funciona contra você:</b> {bom}'
                            f'<br><b style="color:{COR["ruim"]}">Não funciona:</b> {ruim}<br>'
                            f'<span style="color:{COR["mudo"]}">(saldo médio de gols a favor do adversário, acima do esperado)</span>')
        reg = list(reversed((e.get('registro') or [])[-25:]))
        self.tab.setRowCount(len(reg))
        for i, x in enumerate(reg):
            pl = x.get('plano') or {}
            plano = (f'{"posse" if pl.get("estilo_ofensivo") else "contra-ataque"}, linha {pl.get("linha_defensiva", "?")}, '
                     f'compactação {pl.get("compactacao", "?")}') if pl else x.get('escolha', '')
            vals = ['/'.join(str(v) for v in (x.get('data') or [])[::-1]), (x.get('adversario') or '').title(), x.get('tecnico') or '',
                    plano, ' · '.join(x.get('instrucoes') or []), (x.get('resultado') or 'a jogar')
                    + (f' ({x["recompensa"]:+.2f})' if 'recompensa' in x else '')]
            for c, v in enumerate(vals):
                it = QTableWidgetItem(v)
                it.setFlags(Qt.ItemFlag.ItemIsEnabled)
                it.setToolTip(x.get('motivo') or '')
                self.tab.setItem(i, c, it)


# ====================================================================== Mercado IA (19/10/2026)
NIVEL_COR = {'ok': COR['bom'], 'aviso': COR['aviso'], 'erro': COR['ruim'], 'recarga': COR['ouro'], 'info': COR['texto']}
ETAPA_TXT = {'save': '💾 Save', 'foto': '📸 Foto da memória', 'mercado': '🔁 Mercado', 'vestiario': '👥 Vestiário',
             'recarga': '⚠ Recarga'}


def _dmy(d):
    return f'{d[2]:02d}/{d[1]:02d}/{d[0]}' if d else '—'


def _celula(txt, cor=None, negrito=False, dica=None):
    it = QTableWidgetItem(str(txt))
    it.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
    if cor:
        it.setForeground(QColor(cor))
    if negrito:
        f = it.font()
        f.setBold(True)
        it.setFont(f)
    if dica:
        it.setToolTip(dica)
    return it


class PaginaMercado(QWidget):
    """O fluxo da IA de transferências (vigia -> aplicar.py), o alerta de recarregar a carreira, os relatórios de
    cada rodada e todas as movimentações (mercado_fluxo.estado)."""
    def __init__(self, janela):
        super().__init__()
        self.j = janela
        self._assin = None
        area = QScrollArea()
        area.setWidgetResizable(True)
        dentro = QWidget()
        v = QVBoxLayout(dentro)
        v.setContentsMargins(24, 20, 24, 20)
        v.setSpacing(14)
        v.addWidget(rotulo('Mercado IA', 'titulo'))
        v.addWidget(rotulo('A cada save do jogo, o vigia tira a foto da memória e, dentro da janela de transferências, os clubes '
                           'da IA negociam e o resultado é gravado no SAVE. O jogo só enxerga os negócios depois que você volta '
                           'ao menu e carrega a carreira — esta tela avisa quando for a hora.', 'sub'))
        self.faixa = QFrame()
        self.faixa.setObjectName('faixaRecM')
        self.faixa.setStyleSheet(f'QFrame#faixaRecM {{ background: #3a1512; border: 1px solid {COR["ruim"]}; border-radius: 8px; }}')
        fh = QHBoxLayout(self.faixa)
        fh.setContentsMargins(14, 12, 14, 12)
        self.faixa_txt = rotulo('', rico=True)
        fh.addWidget(self.faixa_txt, 1)
        b = QPushButton('Já carreguei a carreira')
        b.clicked.connect(self.ja_carreguei)
        fh.addWidget(b)
        self.faixa.hide()
        v.addWidget(self.faixa)
        g = QGridLayout()
        g.setSpacing(12)
        self.cards = {}
        for i, (k, t) in enumerate([('janela', 'Janela de transferências'), ('rodada', 'Rodadas automáticas'),
                                    ('auto', 'Automação'), ('vigia', 'Vigia')]):
            val = rotulo('—')
            val.setStyleSheet('font-size: 13pt; font-weight: 600;')
            det = rotulo('', 'sub')
            extra = []
            if k == 'janela':
                self.barra = QProgressBar()
                self.barra.setTextVisible(False)
                self.barra.setFixedHeight(8)
                extra = [self.barra]
            self.cards[k] = (val, det)
            g.addWidget(cartao(rotulo(t, 'sub'), val, *extra, det), 0, i)
        v.addLayout(g)
        self.fluxo = QTableWidget(0, 3)
        self.fluxo.setHorizontalHeaderLabels(['Quando', 'Etapa', 'O que aconteceu'])
        self.fluxo.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.fluxo.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.fluxo.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.fluxo.verticalHeader().hide()
        self.fluxo.setMinimumHeight(240)
        v.addWidget(cartao(rotulo('Fluxo ao vivo', 'h2'), rotulo('Cada etapa que o vigia fez nos últimos saves, a mais nova em cima.', 'sub'), self.fluxo))
        hr = QHBoxLayout()
        self.lista_rod = QListWidget()
        self.lista_rod.setFixedWidth(290)
        self.lista_rod.currentRowChanged.connect(self._mostrar_rodada)
        hr.addWidget(self.lista_rod)
        self.tab_rod = QTableWidget(0, 7)
        self.tab_rod.setHorizontalHeaderLabels(['Jogador', 'Idade', 'Pos', 'De', 'Para', 'Valor (mi)', 'Motivo'])
        self.tab_rod.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.tab_rod.horizontalHeader().setSectionResizeMode(6, QHeaderView.ResizeMode.Stretch)
        self.tab_rod.verticalHeader().hide()
        self.tab_rod.setMinimumHeight(300)
        hr.addWidget(self.tab_rod, 1)
        self.rod_txt = rotulo('', 'sub')
        v.addWidget(cartao(rotulo('Relatórios das rodadas', 'h2'), self.rod_txt, hr))
        fl = QHBoxLayout()
        self.f_janela = QComboBox()
        self.f_janela.currentIndexChanged.connect(self._filtrar)
        self.f_busca = QLineEdit()
        self.f_busca.setPlaceholderText('buscar jogador ou clube...')
        self.f_busca.textChanged.connect(self._filtrar)
        fl.addWidget(rotulo('Janela:'))
        fl.addWidget(self.f_janela)
        fl.addWidget(self.f_busca, 1)
        self.tab_mov = QTableWidget(0, 9)
        self.tab_mov.setHorizontalHeaderLabels(['Data', 'Janela', 'Jogador', 'Idade', 'Pos', 'De', 'Para', 'Valor (mi)', 'Motivo'])
        self.tab_mov.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.tab_mov.horizontalHeader().setSectionResizeMode(8, QHeaderView.ResizeMode.Stretch)
        self.tab_mov.verticalHeader().hide()
        self.tab_mov.setMinimumHeight(360)
        self.mov_txt = rotulo('', 'sub')
        v.addWidget(cartao(rotulo('Movimentações', 'h2'), self.mov_txt, fl, self.tab_mov))
        v.addStretch(1)
        area.setWidget(dentro)
        out = QVBoxLayout(self)
        out.setContentsMargins(0, 0, 0, 0)
        out.addWidget(area)
        self.e = {}

    def ja_carreguei(self):
        import mercado_fluxo
        mercado_fluxo.limpar_recarga('Você confirmou no Painel que carregou a carreira.', 'ok')
        self.j.checar_recarga()
        self.atualizar()

    def atualizar(self):
        try:
            import mercado_fluxo
            e = mercado_fluxo.estado()
        except Exception as ex:  # noqa: BLE001
            self.cards['janela'][0].setText(f'indisponível: {ex}')
            return
        self.e = e
        rc = e.get('recarga')
        if rc:
            self.faixa_txt.setText(f'<b style="font-size:12pt;color:{COR["ruim"]}">⚠ Volte ao menu do jogo e CARREGUE a carreira (Continuar)</b><br>'
                                   f'{esc_html(rc.get("motivo") or "")} gravada(s) no save {esc_html(rc.get("save") or "")} às '
                                   f'{esc_html((rc.get("quando") or "")[11:16])}. Até carregar, o jogo não vê as mudanças — e se ele salvar '
                                   f'antes, grava por cima (o vigia percebe e refaz o mercado).')
            self.faixa.show()
        else:
            self.faixa.hide()
        jn = e.get('janela') or {}
        val, det = self.cards['janela']
        nome = {'verao': 'Verão', 'inverno': 'Inverno'}.get(jn.get('tipo'))
        if nome:
            tot, lim = jn.get('total', 0), jn.get('limite', 0)
            val.setText(f'{nome} {(jn.get("chave") or "")[:4]} · {tot}/{lim}')
            val.setStyleSheet(f'font-size: 13pt; font-weight: 600; color: {COR["aviso"] if tot >= lim else COR["bom"]};')
            self.barra.setMaximum(max(1, lim))
            self.barra.setValue(min(tot, lim))
            det.setText(('janela CHEIA: o mercado só volta na próxima janela' if tot >= lim else f'{lim - tot} negócio(s) ainda possíveis')
                        + f' · {jn.get("rodadas", 0)} rodada(s)')
        else:
            val.setText('Fora da janela')
            val.setStyleSheet(f'font-size: 13pt; font-weight: 600; color: {COR["mudo"]};')
            self.barra.setValue(0)
            det.setText(f'próxima: {jn.get("proxima_nome")} em {_dmy(jn.get("proxima"))}' if jn.get('proxima') else 'janelas: jun-set e dez-fev')
        val, det = self.cards['rodada']
        val.setText(f'Última: {_dmy(e.get("ultima"))}')
        det.setText(f'data do jogo: {_dmy(e.get("data_jogo"))} · próxima possível: {_dmy(e.get("proxima_rodada"))} '
                    f'(no máximo 1 a cada {e.get("intervalo")} dias)')
        val, det = self.cards['auto']
        lig = e.get('automatico') and e.get('ligado')
        val.setText('ligado' if lig else 'desligado')
        val.setStyleSheet(f'font-size: 13pt; font-weight: 600; color: {COR["bom"] if lig else COR["ruim"]};')
        det.setText('roda sozinho a cada save do jogo' if lig else 'ligue em Configuração → Automações')
        val, det = self.cards['vigia']
        seg = e.get('vigia_seg')
        vivo = seg is not None and seg < 60
        val.setText('rodando' if vivo else 'parado')
        val.setStyleSheet(f'font-size: 13pt; font-weight: 600; color: {COR["bom"] if vivo else COR["ruim"]};')
        st = e.get('status') or {}
        det.setText(st.get('texto') or 'sem mensagem')
        assin = json.dumps([e['eventos'][:1], len(e['rodadas']), len(e['negocios']), bool(rc)], default=str)
        if assin == self._assin:
            return
        self._assin = assin
        self.fluxo.setRowCount(len(e['eventos']))
        for i, ev in enumerate(e['eventos']):
            cor = NIVEL_COR.get(ev.get('nivel'), COR['texto'])
            q = ev.get('quando') or ''
            self.fluxo.setItem(i, 0, _celula(f'{q[8:10]}/{q[5:7]} {q[11:16]}' if len(q) >= 16 else q, COR['mudo']))
            self.fluxo.setItem(i, 1, _celula(ETAPA_TXT.get(ev.get('etapa'), ev.get('etapa')), cor))
            self.fluxo.setItem(i, 2, _celula(ev.get('texto') or '', cor, ev.get('nivel') in ('erro', 'recarga'), ev.get('texto')))
        if not e['eventos']:
            self.fluxo.setRowCount(1)
            self.fluxo.setItem(0, 2, _celula('O fluxo aparece a partir do próximo save do jogo (com o Painel e o vigia atualizados).', COR['mudo']))
        atual = self.lista_rod.currentRow()
        self.lista_rod.blockSignals(True)
        self.lista_rod.clear()
        for r in e['rodadas']:
            st = r.get('stamp') or ''
            quando = f'{st[6:8]}/{st[4:6]} {st[9:11]}:{st[11:13]}' if len(st) >= 13 else st
            extra = f' · jogo {_dmy(r.get("data_jogo"))}' if r.get('data_jogo') else ''
            self.lista_rod.addItem(f'{quando} · {len(r.get("negocios") or [])} negócio(s){extra}')
        self.lista_rod.blockSignals(False)
        self.lista_rod.setCurrentRow(atual if 0 <= atual < len(e['rodadas']) else 0)
        self._mostrar_rodada(self.lista_rod.currentRow())
        jans = sorted({x.get('janela') or '—' for x in e['negocios']}, reverse=True)
        sel = self.f_janela.currentText()
        self.f_janela.blockSignals(True)
        self.f_janela.clear()
        self.f_janela.addItems(['todas'] + jans)
        if sel in jans:
            self.f_janela.setCurrentText(sel)
        self.f_janela.blockSignals(False)
        self._filtrar()

    def _mostrar_rodada(self, i):
        rs = (self.e or {}).get('rodadas') or []
        if not 0 <= i < len(rs):
            self.tab_rod.setRowCount(0)
            self.rod_txt.setText('Nenhuma rodada com negócios ainda.')
            return
        r = rs[i]
        ns = r.get('negocios') or []
        self.rod_txt.setText((f'Janela {r.get("janela")} · ' if r.get('janela') else '')
                             + (f'uso da janela depois desta rodada: {r.get("uso")}/{r.get("limite")} · ' if r.get('limite') else '')
                             + f'{len(ns)} negócio(s) · soma {sum(float(x.get("valor") or 0) for x in ns):.1f} mi'
                             + (' · (relatório antigo, do arquivo da rodada)' if r.get('fonte') == 'csv' else ''))
        self.tab_rod.setRowCount(len(ns))
        for k, m in enumerate(ns):
            vals = [m.get('jogador'), m.get('idade'), m.get('pos'), (m.get('de') or '').title(), (m.get('para') or '').title(),
                    m.get('valor'), m.get('motivo')]
            for c, x in enumerate(vals):
                self.tab_rod.setItem(k, c, _celula('' if x is None else x, COR['ouro'] if c == 4 else None, c == 0, m.get('motivo')))

    def _filtrar(self):
        ns = (self.e or {}).get('negocios') or []
        jan = self.f_janela.currentText()
        q = self.f_busca.text().strip().lower()
        fs = [m for m in ns if (jan in ('', 'todas') or (m.get('janela') or '—') == jan)
              and (not q or q in f'{m.get("jogador")} {m.get("de")} {m.get("para")}'.lower())]
        self.mov_txt.setText(f'{len(fs)} de {len(ns)} movimentação(ões) registradas nesta carreira.')
        self.tab_mov.setRowCount(len(fs))
        for k, m in enumerate(fs):
            d = (m.get('data') or '')
            vals = ['/'.join(d.split('-')[::-1]) if d else '—', m.get('janela'), m.get('jogador'), m.get('idade'), m.get('pos'),
                    (m.get('de') or '').title(), (m.get('para') or '').title(), m.get('valor'), m.get('motivo')]
            for c, x in enumerate(vals):
                self.tab_mov.setItem(k, c, _celula('' if x is None else x, COR['ouro'] if c == 6 else None, c == 2, m.get('motivo')))


# ====================================================================== Configuração
class PaginaConfig(QWidget):
    def __init__(self, janela):
        super().__init__()
        self.j = janela
        area = QScrollArea()
        area.setWidgetResizable(True)
        dentro = QWidget()
        v = QVBoxLayout(dentro)
        v.setContentsMargins(24, 20, 24, 20)
        v.setSpacing(14)
        v.addWidget(rotulo('Configuração', 'titulo'))
        v.addWidget(rotulo('O Painel acha quase tudo sozinho. Confira as pastas, rode a verificação e corrija o que estiver em vermelho.', 'sub'))
        cfg = caminhos.config()
        self.campos = {}

        def linha_pasta(chave, titulo, valor, dica, detectar=None, arquivo=False):
            ed = QLineEdit(valor)
            ed.setPlaceholderText(dica)
            h = QHBoxLayout()
            h.addWidget(ed, 1)
            if detectar:
                b = QPushButton('Detectar')
                b.clicked.connect(lambda: detectar(ed))
                h.addWidget(b)
            b = QPushButton('Procurar...')

            def escolher():
                if arquivo:
                    p, _ = QFileDialog.getOpenFileName(self, titulo, ed.text() or base.TOOLS, 'Programas (*.exe)')
                else:
                    p = QFileDialog.getExistingDirectory(self, titulo, ed.text() or base.TOOLS)
                if p:
                    ed.setText(os.path.normpath(p))
            b.clicked.connect(escolher)
            h.addWidget(b)
            self.campos[chave] = ed
            return rotulo(titulo, 'h2'), h

        def det_jogo(ed):
            achados = caminhos.detectar_jogo()
            if achados:
                ed.setText(achados[0])
            else:
                QMessageBox.information(self, 'Pasta do jogo', 'Não achei o PES2021.exe automaticamente. Use "Procurar...".')

        def det_saves(ed):
            ps_ = caminhos.pastas_save()
            ed.setText(ps_[0] if ps_ else caminhos.raiz_saves())

        jogo0 = cfg.get('jogo') or (caminhos.GAME_DIR if os.path.isfile(os.path.join(caminhos.GAME_DIR, 'PES2021.exe'))
                                    else (caminhos.detectar_jogo() or [''])[0])   # 1ª vez: já vem detectado
        t, h = linha_pasta('jogo', 'Pasta do PES 2021 (onde fica o PES2021.exe e o sider.ini)', jogo0, 'ex.: C:\\Games\\eFootball PES 2021', det_jogo)
        v.addWidget(cartao(t, h, rotulo('O Sider é obrigatório: ele carrega o módulo MercadoIA.lua dentro do jogo (foto da memória, overlay e teclas).', 'sub')))
        t, h = linha_pasta('saves', 'Pasta dos saves (…\\KONAMI\\eFootball PES 2021 SEASON UPDATE\\<número>\\save)', cfg.get('saves') or ((caminhos.pastas_save() or [''])[0]), 'detectada automaticamente', det_saves)
        v.addWidget(cartao(t, h))
        t, h = linha_pasta('decrypter_pasta', 'Pasta do pesXdecrypter (decrypter21.exe e encrypter21.exe)', os.path.dirname(cfg.get('decrypter') or caminhos.DECRYPT), '')
        bb = QPushButton('Restaurar a versão oficial')
        bb.setToolTip('O pesXdecrypter já vem no pacote. Use só se os arquivos sumirem ou forem trocados (baixa a 6.0.0 do GitHub e confere).')
        bb.clicked.connect(self.baixar_decrypter)
        h.addWidget(bb)
        v.addWidget(cartao(t, h, rotulo('Ferramenta de terceiros (domínio público) que abre e fecha a criptografia do save. Já vem no pacote, '
                                        'na versão oficial 6.0.0; a verificação confere a impressão digital dos executáveis.', 'sub')))
        t, h = linha_pasta('lancador', 'Como abrir o jogo (opcional)', cfg.get('lancador') or '', 'vazio = GOGOSZ ULTIMATE LAUNCHER.exe, WORLD LAUNCHER.exe, sider.exe ou PES2021.exe, nessa ordem', arquivo=True)
        v.addWidget(cartao(t, h))

        # verificação
        self.lista = QListWidget()
        self.lista.setMinimumHeight(250)
        self.lista.itemDoubleClicked.connect(self.corrigir)
        bv = QPushButton('Verificar de novo')
        bv.clicked.connect(self.verificar)
        bc = QPushButton('Corrigir o item selecionado')
        bc.clicked.connect(lambda: self.corrigir(self.lista.currentItem()))
        hb = QHBoxLayout()
        hb.addWidget(bv)
        hb.addWidget(bc)
        hb.addStretch(1)
        v.addWidget(cartao(rotulo('Verificação', 'h2'), self.lista, hb))

        # IA de texto
        ia = verificar.ia_config()
        self.ia_chave = QLineEdit('' if ia.get('chave') in (None, 'COLE_SUA_CHAVE_AQUI') else ia.get('chave'))
        self.ia_chave.setEchoMode(QLineEdit.EchoMode.Password)
        self.ia_chave.setPlaceholderText('cole aqui a chave do Google Gemini (começa com "AIza...")')
        self.ia_modelo = QComboBox()
        self.ia_modelo.setEditable(True)
        for m in dict.fromkeys([ia.get('modelo') or 'gemini-2.5-flash', 'gemini-2.5-flash', 'gemini-2.5-flash-lite', 'gemini-2.5-pro']):
            self.ia_modelo.addItem(m)
        self.ia_ligada = QCheckBox('Usar a IA do Google Gemini para reescrever os textos (jornais, Bola na Mesa, redes)')
        self.ia_ligada.setChecked(bool(ia.get('ligado')))
        ver = QPushButton('Mostrar')
        ver.setCheckable(True)
        ver.toggled.connect(lambda on: self.ia_chave.setEchoMode(QLineEdit.EchoMode.Normal if on else QLineEdit.EchoMode.Password))
        tst = QPushButton('Testar a chave')
        tst.clicked.connect(self.testar_ia)
        h = QHBoxLayout()
        h.addWidget(self.ia_chave, 1)
        h.addWidget(ver)
        h.addWidget(self.ia_modelo)
        h.addWidget(tst)
        v.addWidget(cartao(rotulo('IA de texto — Google Gemini (opcional)', 'h2'), self.ia_ligada, h,
                           rotulo(f'É o <b>Google Gemini</b>. A chave é sua e gratuita para uso pessoal: '
                                  f'<a style="color:{COR["ouro"]}" href="{verificar.GEMINI_CHAVES}">pegar uma chave no Google AI Studio</a>. '
                                  'Ela fica só neste PC, no arquivo .env, criptografada pela sua conta do Windows, e só é enviada ao Google. Sem chave, tudo funciona com os textos prontos.',
                                  'sub', rico=True)))

        # automações
        aut = ler_json(base.ARQ_AUTOMACAO, {}) or {}
        lan = ler_json(base.ARQ_REDE_LAN, {}) or {}
        self.chk = {}
        caixas = []
        for k, t, pad in (('ia_adversaria', 'IA adversária (o adversário estuda você e monta o plano dele)', True),
                          ('tecnico_ia', 'Técnico da IA nos jogos simulados (os clubes escalam os melhores e fazem rodízio)', True),
                          ('vigia_autoreinicio', 'Religar o vigia se ele travar com o jogo aberto', True),
                          ('mercado', 'Mercado de transferências da IA', True),
                          ('vestiario', 'Reunião do vestiário a cada save (moral, imprensa, momento)', True)):
            c = QCheckBox(t)
            c.setChecked(aut.get(k, pad) is not False)
            self.chk[k] = c
            caixas.append(c)
        self.lan = QCheckBox('Abrir a Central no celular pela rede Wi-Fi (protegida por PIN)')
        self.lan.setChecked(bool(lan.get('rede')))
        caixas.append(self.lan)
        v.addWidget(cartao(rotulo('Automações', 'h2'), *caixas))

        # diagnóstico da instalação (painel/diagnostico.py)
        bd = QPushButton('Rodar diagnóstico')
        bd.clicked.connect(lambda: self.j.rodar_diagnostico())
        hd = QHBoxLayout()
        hd.addWidget(bd)
        hd.addStretch(1)
        v.addWidget(cartao(rotulo('Diagnóstico da instalação', 'h2'),
                           rotulo('Confere se esta instalação roda o Mercado IA completo: versões, o save e, com o jogo aberto numa carreira, '
                                  'os pontos da memória que dependem da versão do PES. Gera um relatório para mandar a quem dá suporte. Só leitura.', 'sub'), hd))

        # atualizações (OTA pelo GitHub Releases)
        self.att_auto = QCheckBox('Procurar atualização sozinho ao abrir o Painel')
        self.att_auto.setChecked(cfg.get('atualizacao_auto', True) is not False)
        ba = QPushButton('Procurar atualização agora')
        ba.clicked.connect(lambda: self.j.procurar_atualizacao(manual=True))
        ha = QHBoxLayout()
        ha.addWidget(ba)
        ha.addStretch(1)
        modo = ('pacote instalado: as atualizações vêm dos releases do GitHub' if atualizar.empacotado()
                else 'modo desenvolvimento: o código vem do git, a atualização automática fica desligada')
        v.addWidget(cartao(rotulo('Atualizações', 'h2'), rotulo(f'Versão instalada: <b>{base.VERSAO}</b> · {modo}', 'sub', rico=True),
                           self.att_auto, ha))

        sv = QPushButton('Salvar configuração')
        sv.setObjectName('principal')
        sv.clicked.connect(self.salvar)
        hs = QHBoxLayout()
        hs.addStretch(1)
        hs.addWidget(sv)
        v.addLayout(hs)
        v.addStretch(1)
        area.setWidget(dentro)
        out = QVBoxLayout(self)
        out.setContentsMargins(0, 0, 0, 0)
        out.addWidget(area)

    def verificar(self):
        self.j.verificacao = verificar.tudo(self._cfg())
        self.lista.clear()
        simb = {'ok': '✔', 'aviso': '!', 'erro': '✖'}
        cor = {'ok': COR['bom'], 'aviso': COR['aviso'], 'erro': COR['ruim']}
        for i in self.j.verificacao:
            it = QListWidgetItem(f'{simb[i.estado]}  {i.titulo} — {i.detalhe}' + ('   (duplo clique para corrigir)' if i.acao else ''))
            it.setForeground(QColor(cor[i.estado]))
            it.setData(Qt.ItemDataRole.UserRole, i.acao)
            self.lista.addItem(it)

    def _cfg(self):
        c = {}
        for k in ('jogo', 'saves', 'lancador'):
            t = self.campos[k].text().strip()
            if t:
                c[k] = os.path.normpath(t)
        d = self.campos['decrypter_pasta'].text().strip()
        if d:
            c['decrypter'] = os.path.join(d, 'decrypter21.exe')
            c['encrypter'] = os.path.join(d, 'encrypter21.exe')
        return c

    def corrigir(self, it):
        if not it:
            return
        acao = it.data(Qt.ItemDataRole.UserRole)
        jogo = self._cfg().get('jogo') or caminhos.GAME_DIR
        try:
            if acao == 'instalar_modulo':
                if QMessageBox.question(self, 'Instalar no Sider', f'Copiar o MercadoIA.lua para {jogo}\\modules e acrescentar a linha no sider.ini?\n'
                                        'Um backup do sider.ini é guardado antes.') != QMessageBox.StandardButton.Yes:
                    return
                feito = verificar.instalar_modulo(jogo)
                QMessageBox.information(self, 'Sider', 'Pronto: ' + '; '.join(feito) + '.\nVale na próxima vez que o jogo abrir.')
            elif acao == 'baixar_decrypter':
                self.baixar_decrypter()
            elif acao == 'escolher_jogo':
                self.campos['jogo'].setFocus()
            elif acao == 'escolher_saves':
                self.campos['saves'].setFocus()
            elif acao == 'abrir_sider':
                webbrowser.open(verificar.SIDER_PAGINA)
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, 'Não deu certo', str(e))
        self.verificar()

    def baixar_decrypter(self):
        if QMessageBox.question(self, 'pesXdecrypter', 'Baixar de novo a versão oficial 6.0.0 do pesXdecrypter (GitHub, the4chancup) para a pasta do Mercado IA?') != QMessageBox.StandardButton.Yes:
            return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            pasta = verificar.baixar_decrypter()
            self.campos['decrypter_pasta'].setText(pasta)
            QMessageBox.information(self, 'pesXdecrypter', f'Baixado em {pasta}.')
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, 'pesXdecrypter', f'Não consegui baixar ({e}).\nBaixe manualmente em {verificar.DECRYPTER_PAGINA}')
        finally:
            QApplication.restoreOverrideCursor()
        self.verificar()

    def testar_ia(self):
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            ok, msg = verificar.testar_gemini(self.ia_chave.text().strip(), self.ia_modelo.currentText().strip())
        finally:
            QApplication.restoreOverrideCursor()
        (QMessageBox.information if ok else QMessageBox.warning)(self, 'Google Gemini', msg)

    def salvar(self):
        c = self._cfg()
        c['atualizacao_auto'] = self.att_auto.isChecked()
        caminhos.gravar_config(c)
        verificar.gravar_ia(chave=self.ia_chave.text(), ligado=self.ia_ligada.isChecked(), modelo=self.ia_modelo.currentText().strip())
        aut = ler_json(base.ARQ_AUTOMACAO, {}) or {}
        for k, chk in self.chk.items():
            aut[k] = chk.isChecked()
        with open(base.ARQ_AUTOMACAO, 'w', encoding='utf-8') as f:
            json.dump(aut, f, ensure_ascii=False, indent=2)
        lan = ler_json(base.ARQ_REDE_LAN, None)
        if lan is not None or self.lan.isChecked():
            lan = lan or {}
            lan['rede'] = self.lan.isChecked()
            with open(base.ARQ_REDE_LAN, 'w', encoding='utf-8') as f:
                json.dump(lan, f, ensure_ascii=False)
        self.verificar()
        if any(s.querer for s in self.j.serv.s.values()):
            if QMessageBox.question(self, 'Configuração salva', 'Salvo. Reiniciar o vigia e a Central agora para valer?') == QMessageBox.StandardButton.Yes:
                for s in self.j.serv.s.values():
                    s.reiniciar()
        else:
            QMessageBox.information(self, 'Configuração', 'Configuração salva.')


# ====================================================================== Registros
class PaginaRegistros(QWidget):
    def __init__(self, janela):
        super().__init__()
        self.j = janela
        v = QVBoxLayout(self)
        v.setContentsMargins(24, 20, 24, 20)
        v.addWidget(rotulo('Registros', 'titulo'))
        self.tabs = QTabWidget()
        self.txt = {}
        for n in ('vigia', 'central'):
            t = QPlainTextEdit()
            t.setReadOnly(True)
            t.setMaximumBlockCount(5000)
            t.setFont(QFont('Consolas', 9))
            self.txt[n] = t
            self.tabs.addTab(t, servicos.NOMES[n])
            for linha in janela.serv.s[n].log:
                t.appendPlainText(linha)
            janela.serv.s[n].linha.connect(self._linha)
        self.erros = QPlainTextEdit()
        self.erros.setReadOnly(True)
        self.erros.setFont(QFont('Consolas', 9))
        self.tabs.addTab(self.erros, 'Erros do vigia')
        v.addWidget(self.tabs, 1)
        h = QHBoxLayout()
        for t, f in (('Reiniciar vigia', lambda: janela.serv.s['vigia'].reiniciar()),
                     ('Reiniciar Central', lambda: janela.serv.s['central'].reiniciar()),
                     ('Abrir a pasta de dados', lambda: os.startfile(base.HIST))):
            b = QPushButton(t)
            b.clicked.connect(f)
            h.addWidget(b)
        h.addStretch(1)
        v.addLayout(h)

    def _linha(self, nome, txt):
        self.txt[nome].appendPlainText(txt)

    def atualizar(self):
        try:
            with open(os.path.join(base.HIST, 'vigia_erros.txt'), encoding='utf-8', errors='replace') as f:
                f.seek(max(0, os.path.getsize(f.name) - 60000))
                self.erros.setPlainText(f.read())
        except OSError:
            self.erros.setPlainText('Nenhum erro registrado.')


# ====================================================================== Manual
class PaginaManual(QWidget):
    def __init__(self, janela):
        super().__init__()
        v = QVBoxLayout(self)
        v.setContentsMargins(24, 20, 24, 20)
        t = QTextBrowser()
        t.setOpenExternalLinks(True)
        md = ''
        for c in (os.path.join(base.TOOLS, 'docs', 'MANUAL.md'), os.path.join(base.TOOLS, '..', 'eFootball PES 2021', 'mercado-ia-pes2021', 'docs', 'MANUAL.md'),
                  os.path.join(base.TOOLS, 'dist', 'MercadoIA', 'app', 'docs', 'MANUAL.md')):
            if os.path.isfile(c):
                md = open(c, encoding='utf-8').read()
                break
        t.setMarkdown(md or '# Manual\n\nO manual (docs/MANUAL.md) não foi encontrado no pacote.')
        v.addWidget(t)


# ====================================================================== janela
class Janela(QMainWindow):
    PAGINAS = [('inicio', '🏠  Início', PaginaInicio), ('central', '📋  Central', PaginaCentral), ('rede', '🧠  Rede neural', PaginaRede),
               ('ia', '♟  IA adversária', PaginaIA), ('mercado', '🔁  Mercado IA', PaginaMercado), ('config', '⚙  Configuração', PaginaConfig),
               ('registros', '📜  Registros', PaginaRegistros), ('manual', '📖  Manual', PaginaManual)]

    def __init__(self):
        super().__init__()
        self.setWindowTitle(f'Mercado IA — Painel {base.VERSAO}')
        self.setWindowIcon(icone_app())
        self.resize(1320, 860)
        self.serv = servicos.Servicos(self)
        self.central_ok = False
        self.rede_lan = None
        self.verificacao = verificar.tudo()
        self.sair_de_verdade = False
        raiz = QWidget()
        raiz.setObjectName('raiz')
        h = QHBoxLayout(raiz)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        self.menu = QListWidget()
        self.menu.setObjectName('menu')
        self.menu.setFixedWidth(200)
        self.pilha = QStackedWidget()
        self.pag = {}
        for k, t, cls in self.PAGINAS:
            self.menu.addItem(t)
            p = cls(self)
            self.pag[k] = p
            self.pilha.addWidget(p)
        self.menu.currentRowChanged.connect(self._trocou)
        h.addWidget(self.menu)
        h.addWidget(self.pilha, 1)
        self.setCentralWidget(raiz)
        self.net = QNetworkAccessManager(self)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tique)
        self.timer.start(4000)
        self._bandeja()
        self.pag['config'].verificar()
        self.sinais = Sinais()
        self.sinais.achou.connect(self._achou_atualizacao)
        self.sinais.erro.connect(lambda m: self._prog_fechar() or (self._att_manual and QMessageBox.warning(self, 'Atualização', m)))
        self.sinais.progresso.connect(self._prog)
        self.sinais.baixou.connect(self._baixou)
        self.sinais.diagnostico.connect(self._mostrar_diagnostico)
        self.att_info, self._att_manual, self._dlg = None, False, None
        self._rc_avisado = None
        if caminhos.config().get('atualizacao_auto', True) is not False:
            QTimer.singleShot(6000, self.procurar_atualizacao)            # um pouco depois de abrir
        self._t_att = QTimer(self)
        self._t_att.timeout.connect(self.procurar_atualizacao)
        self._t_att.start(6 * 3600 * 1000)                                 # e a cada 6 horas
        self.ir('config' if any(i.estado == 'erro' for i in self.verificacao) or not os.path.isfile(caminhos.ARQ_CONFIG) else 'inicio')
        if not any(i.estado == 'erro' for i in self.verificacao) and '--captura' not in sys.argv and '--sem-servicos' not in sys.argv:
            self.serv.ligar_tudo()
        self.tique()

    # ---------------------------------------------------------------- atualização (atualizar.py)
    def procurar_atualizacao(self, manual=False):
        import threading
        self._att_manual = manual
        if not atualizar.empacotado() and not os.environ.get('MERCADO_IA_ATUALIZACAO_URL'):
            if manual:
                QMessageBox.information(self, 'Atualização', 'Modo desenvolvimento: aqui o código vem do git. A atualização automática vale no pacote instalado.')
            return

        def tarefa():
            try:
                self.sinais.achou.emit(atualizar.verificar())
            except Exception as e:  # noqa: BLE001 - sem internet, GitHub fora: tenta de novo mais tarde
                self.sinais.erro.emit(f'Não consegui procurar atualização: {e}')
        threading.Thread(target=tarefa, daemon=True).start()

    def rodar_diagnostico(self):
        import threading
        from painel import diagnostico
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)

        def tarefa():
            try:
                self.sinais.diagnostico.emit(*diagnostico.rodar())
            except Exception as e:  # noqa: BLE001
                self.sinais.diagnostico.emit(f'O diagnóstico falhou: {e}', '')
        threading.Thread(target=tarefa, daemon=True).start()

    def _mostrar_diagnostico(self, texto, arq):
        QApplication.restoreOverrideCursor()
        from PySide6.QtWidgets import QDialog
        dlg = QDialog(self)
        dlg.setWindowTitle('Diagnóstico da instalação')
        dlg.resize(900, 640)
        lv = QVBoxLayout(dlg)
        t = QPlainTextEdit(texto)
        t.setReadOnly(True)
        t.setFont(QFont('Consolas', 9))
        lv.addWidget(t, 1)
        h = QHBoxLayout()
        bc = QPushButton('Copiar o relatório')
        bc.clicked.connect(lambda: (QApplication.clipboard().setText(texto), bc.setText('Copiado ✔')))
        h.addWidget(bc)
        if arq:
            bp = QPushButton('Abrir a pasta')
            bp.clicked.connect(lambda: os.startfile(os.path.dirname(arq)))
            h.addWidget(bp)
        h.addStretch(1)
        bf = QPushButton('Fechar')
        bf.clicked.connect(dlg.accept)
        h.addWidget(bf)
        lv.addLayout(h)
        dlg.exec()

    def _achou_atualizacao(self, info):
        self.att_info = info
        self.pag['inicio'].mostrar_atualizacao(info)
        if info:
            self.bandeja.showMessage('Mercado IA', f'Nova versão {info["versao"]} disponível. Abra o Painel para atualizar.', icone_app(), 6000)
        elif self._att_manual:
            QMessageBox.information(self, 'Atualização', f'Você já está na versão mais nova ({base.VERSAO}).')

    def instalar_atualizacao(self):
        import threading
        info = self.att_info
        if not info:
            return
        if QMessageBox.question(self, 'Atualizar', f'Atualizar para a versão {info["versao"]}?\n\n'
                                + ('O código é trocado em segundos e o Painel reinicia. ' if info['tipo'] == 'leve'
                                   else 'O instalador roda em segundo plano e o Painel abre de novo no fim. ')
                                + 'Seus dados da carreira não são tocados. O vigia e a Central reiniciam junto.') != QMessageBox.StandardButton.Yes:
            return
        from PySide6.QtWidgets import QProgressDialog
        self._dlg = QProgressDialog('Baixando a atualização...', None, 0, 100, self)
        self._dlg.setWindowTitle('Atualização')
        self._dlg.setMinimumDuration(0)
        self._dlg.setValue(0)

        def tarefa():
            try:
                self.sinais.baixou.emit(atualizar.baixar(info, lambda f, t: self.sinais.progresso.emit(f, t)))
            except Exception as e:  # noqa: BLE001
                self._att_manual = True
                self.sinais.erro.emit(str(e))
        threading.Thread(target=tarefa, daemon=True).start()

    def _prog(self, feito, total):
        if self._dlg:
            self._dlg.setValue(int(100 * feito / total) if total else 50)

    def _prog_fechar(self):
        if self._dlg:
            self._dlg.close()
            self._dlg = None

    def _baixou(self, caminho):
        self._prog_fechar()
        info = self.att_info
        try:
            if info['tipo'] == 'leve':
                self.serv.desligar_tudo()
                atualizar.aplicar_leve(caminho)
                atualizar.limpar_backups()
                atualizar.reiniciar_painel()
            else:
                self.serv.desligar_tudo()
                atualizar.aplicar_completa(caminho)
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, 'Atualização', f'A atualização não foi aplicada (a versão atual continua): {e}')
            self.serv.ligar_tudo()
            return
        self.sair()

    def ir(self, k):
        self.menu.setCurrentRow([p[0] for p in self.PAGINAS].index(k))

    def _trocou(self, i):
        self.pilha.setCurrentIndex(i)
        k = self.PAGINAS[i][0]
        p = self.pag[k]
        if k == 'central':
            p.mostrar()
        elif hasattr(p, 'atualizar'):
            p.atualizar()

    def tique(self):
        r = self.net.get(QNetworkRequest(QUrl(URL_CENTRAL + 'api/rede')))
        r.setProperty('t0', time.time())

        def resposta():
            ok = r.error() == r.NetworkError.NoError or r.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute) in (200, 401, 403)
            antes = self.central_ok
            self.central_ok = bool(ok)
            if ok:
                try:
                    self.rede_lan = json.loads(bytes(r.readAll()).decode('utf-8') or 'null')
                except ValueError:
                    pass
            r.deleteLater()
            if self.central_ok and not antes and self.pilha.currentWidget() is self.pag['central']:
                self.pag['central'].carregar()
        r.finished.connect(resposta)
        atual = self.PAGINAS[self.menu.currentRow()][0]
        if atual in ('inicio', 'rede', 'ia', 'mercado', 'registros'):
            self.pag[atual].atualizar()
        self.checar_recarga()

    def checar_recarga(self):
        """19/10/2026: o mercado gravou no save e o jogo ainda não carregou: ⚠ no menu, faixa no Início e aviso na bandeja."""
        try:
            import mercado_fluxo
            rc = mercado_fluxo.recarga()
        except Exception:  # noqa: BLE001
            rc = None
        i = [p[0] for p in self.PAGINAS].index('mercado')
        self.menu.item(i).setText('🔁  Mercado IA' + ('   ⚠' if rc else ''))
        self.pag['inicio'].mostrar_recarga(rc)
        if rc and rc.get('ts') != self._rc_avisado:
            self._rc_avisado = rc.get('ts')
            try:
                self.bandeja.showMessage('Mercado IA: carregue a carreira',
                                         f'{rc.get("motivo")} gravada(s) no save. Volte ao menu do jogo e carregue a carreira '
                                         '(Continuar) antes de jogar ou salvar de novo.', QSystemTrayIcon.MessageIcon.Warning, 15000)
            except Exception:  # noqa: BLE001
                pass

    def jogar(self):
        if any(i.estado == 'erro' for i in self.verificacao):
            QMessageBox.warning(self, 'Falta configurar', 'Corrija os itens em vermelho na Configuração antes de jogar.')
            self.ir('config')
            return
        self.serv.ligar_tudo()
        try:
            exe = sistema.abrir_jogo(caminhos.config().get('jogo') or caminhos.GAME_DIR, caminhos.config().get('lancador'))
            self.bandeja.showMessage('Mercado IA', f'Abrindo o jogo ({os.path.basename(exe)}). Bom jogo!', icone_app(), 4000)
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, 'Abrir o jogo', str(e))

    # ---------------------------------------------------------------- bandeja
    def _bandeja(self):
        self.bandeja = QSystemTrayIcon(icone_app(), self)
        m = QMenu()
        for t, f in (('Abrir o Painel', self.mostrar), ('Jogar', self.jogar), ('Abrir a Central no navegador', lambda: webbrowser.open(URL_CENTRAL))):
            a = QAction(t, m)
            a.triggered.connect(f)
            m.addAction(a)
        m.addSeparator()
        a = QAction('Sair (desliga os serviços)', m)
        a.triggered.connect(self.sair)
        m.addAction(a)
        self.bandeja.setContextMenu(m)
        self.bandeja.setToolTip('Mercado IA')
        self.bandeja.activated.connect(lambda motivo: self.mostrar() if motivo == QSystemTrayIcon.ActivationReason.Trigger else None)
        self.bandeja.show()

    def mostrar(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, ev):
        if self.sair_de_verdade or not QSystemTrayIcon.isSystemTrayAvailable():
            self.serv.desligar_tudo()
            ev.accept()
            return
        ev.ignore()
        self.hide()
        if not getattr(self, '_avisou', False):
            self.bandeja.showMessage('Mercado IA', 'O Painel continua na bandeja; os serviços seguem rodando. Botão direito para sair.', icone_app(), 5000)
            self._avisou = True

    def sair(self):
        self.sair_de_verdade = True
        self.close()
        QApplication.quit()


def main():
    os.environ.setdefault('QTWEBENGINE_CHROMIUM_FLAGS', '--disable-gpu-shader-disk-cache')
    app = QApplication(sys.argv)
    app.setApplicationName('Mercado IA')
    app.setQuitOnLastWindowClosed(False)
    app.setStyleSheet(QSS)
    # cópia única: a segunda abertura só traz a janela da primeira para frente
    nome = 'MercadoIA-Painel'
    s = QLocalSocket()
    s.connectToServer(nome)
    if s.waitForConnected(300):
        s.write(b'mostrar')
        s.flush()
        s.waitForBytesWritten(300)
        return 0
    QLocalServer.removeServer(nome)
    srv = QLocalServer()
    srv.listen(nome)
    j = Janela()
    srv.newConnection.connect(lambda: (srv.nextPendingConnection(), j.mostrar()))
    if '--captura' in sys.argv:      # teste visual: grava uma imagem de cada página e sai
        pasta = sys.argv[sys.argv.index('--captura') + 1]
        os.makedirs(pasta, exist_ok=True)
        j.show()

        def fotografar(i=0):
            if i >= len(Janela.PAGINAS):
                j.sair()
                return
            j.menu.setCurrentRow(i)
            QTimer.singleShot(1500, lambda: (j.grab().save(os.path.join(pasta, f'{i}_{Janela.PAGINAS[i][0]}.png')), fotografar(i + 1)))
        QTimer.singleShot(2500, fotografar)
    elif '--minimizado' not in sys.argv:
        j.show()
    vigiar_travamentos(j)
    return app.exec()


def vigiar_travamentos(j, limite=3.0):
    """23/10/2026: o Painel "às vezes congela". Um relógio na janela bate a cada 0,5 s; se parar mais de `limite` s,
    uma thread grava em historico/painel_travou.txt onde a janela estava parada (e quanto tempo durou)."""
    import threading
    import traceback
    principal = threading.main_thread().ident
    arq = os.path.join(base.HIST, 'painel_travou.txt')
    j._batida = time.monotonic()
    j._t_batida = QTimer(j)
    j._t_batida.timeout.connect(lambda: setattr(j, '_batida', time.monotonic()))
    j._t_batida.start(500)

    def gravar(txt):
        try:
            if os.path.isfile(arq) and os.path.getsize(arq) > 2_000_000:
                os.replace(arq, arq + '.antigo')
            with open(arq, 'a', encoding='utf-8') as f:
                f.write(txt)
        except OSError:
            pass

    def vigia():
        parado = None
        while True:
            time.sleep(1)
            seg = time.monotonic() - j._batida
            if seg > limite and parado is None:
                parado = j._batida
                quadro = sys._current_frames().get(principal)
                pilha = ''.join(traceback.format_stack(quadro)) if quadro else '(sem pilha)\n'
                gravar(f'{time.strftime("%Y-%m-%d %H:%M:%S")} janela parada há {seg:.1f} s; página '
                       f'{Janela.PAGINAS[j.menu.currentRow()][0]}\n{pilha}')
            elif parado is not None and j._batida != parado:
                gravar(f'{time.strftime("%Y-%m-%d %H:%M:%S")} voltou depois de {j._batida - parado:.1f} s\n\n')
                parado = None
    threading.Thread(target=vigia, daemon=True, name='vigia-travamentos').start()


if __name__ == '__main__':
    sys.exit(main())
