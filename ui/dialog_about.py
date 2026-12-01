from pathlib import Path
import webbrowser
from typing import List, Tuple

from PIL import Image
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from core import APP_NAME, APP_VERSION
from ui.qt_theme import pil_to_qpixmap


def _info_card(title: str, paragraphs: List[str], subtle: bool = False) -> QFrame:
    card = QFrame()
    card.setObjectName("SubtleCard" if subtle else "Card")
    lay = QVBoxLayout(card)
    lay.setContentsMargins(16, 14, 16, 14)
    lay.setSpacing(6)

    t = QLabel(title)
    t.setObjectName("SectionTitle")
    t.setWordWrap(True)
    lay.addWidget(t)

    for text in paragraphs:
        lbl = QLabel(text)
        lbl.setWordWrap(True)
        lbl.setTextFormat(Qt.TextFormat.RichText)
        lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(lbl)
    return card


def _scrollable_tab(widgets: List[QWidget]) -> QScrollArea:
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    host = QWidget()
    host.setObjectName("TransparentHost")
    lay = QVBoxLayout(host)
    lay.setContentsMargins(16, 16, 16, 16)
    lay.setSpacing(12)
    for w in widgets:
        lay.addWidget(w)
    lay.addStretch()
    scroll.setWidget(host)
    return scroll


_BUTTONS_INVENTORY: List[Tuple[str, str, str]] = [
    ("Barra Lateral", "Logo do local", "Envia ou troca a logo do seu estabelecimento (usada automaticamente nas etiquetas e recibos)."),
    ("Barra Lateral", "Etiquetas / Arquivos e Fotos / Modelos e Recibos / QR Code / Administração", "Alterna entre as 5 áreas principais do programa."),
    ("Barra Lateral", "Modo escuro / Modo claro", "Alterna o tema na sessão atual (ao reabrir o programa, inicia sempre no Modo Claro)."),
    ("Barra Lateral", "Mais informações", "Abre esta central completa de guia, manual de botões, ficha técnica, licença e créditos."),
    ("Barra Lateral", "@pessgui", "Abre o perfil oficial do criador Guilherme Pessoa no Instagram."),
    ("Barra Superior", "● [Impressora Ativa] ▾", "Abre a Central de Conexões (Cabo USB Driver, Bluetooth e Wi-Fi)."),
    ("Barra Superior", "↑ Liberar papel", "Puxa papel em branco da bobina (sem imprimir nada) para rasgar sem cortar o conteúdo."),
    ("Barra Superior", "Testar", "Imprime uma página de teste calibrada de 384 px com acentuação PT-BR e data/hora."),
    ("Barra Superior", "■ Cancelar (ou tecla Esc)", "Interrompe imediatamente qualquer impressão em andamento e limpa o buffer da impressora."),
    ("Etiquetas", "Buscar produto… + Enter", "Filtra produtos por nome ou categoria; pressionar Enter abre imediatamente o 1º item."),
    ("Etiquetas", "Todas categorias / Data / Hoje", "Filtra por categoria e escolhe a data base de fabricação da etiqueta (padrão: hoje)."),
    ("Etiquetas", "Ajustes", "Configura bobina contínua ou pré-cortada, moldura, conservação ANVISA e espaço em branco final (padrão 7 mm)."),
    ("Etiquetas", "+ Produtos", "Abre o cadastro de inventário para adicionar, editar ou excluir produtos e prazos de validade."),
    ("Etiquetas", "[Card do Produto]", "Abre o pop-up de quantidade já focado em 1 — basta digitar a quantidade e apertar Enter."),
    ("Modal Etiqueta", "− / + / 1 2 5 10 20 50 / Enter", "Ajusta rapidamente o número de etiquetas e imprime na hora com Enter (ou fecha com Esc)."),
    ("Arquivos e Fotos", "Abrir arquivo / Colar (Ctrl+V)", "Carrega PDF, Word (.docx) ou foto (também aceita arrastar e soltar direto na tela)."),
    ("Arquivos e Fotos", "Girar 90° / Redefinir", "Rotaciona a página em 90° ou restaura todos os sliders, recortes e filtros."),
    ("Arquivos e Fotos", "Estilo de impressão (4 presets)", "Seleciona Foto Fidedigna (automático para fotos), Foto Suave, Documento Nítido ou Alto Contraste."),
    ("Arquivos e Fotos", "◀ / ▶ / Imprimir todas / Imprimir arquivo", "Navega em PDFs multipágina e imprime a página atual ou o documento inteiro."),
    ("Modelos e Recibos", "Modo (Modular vs ANVISA RDC 216)", "Alterna entre contas/recibos/ingressos modulares e etiqueta sanitária completa ANVISA."),
    ("Modelos e Recibos", "Colar JSON / IA", "Abre o assistente para colar JSON gerado por IA (ChatGPT, Gemini, Claude) e copiar as instruções oficiais."),
    ("Modelos e Recibos", "Meus salvos / Abrir JSON / Salvar JSON", "Gerencia modelos personalizados salvos no banco local ou em arquivos .json."),
    ("Modelos e Recibos", "Conta / Nota / Ingresso / Maquininha / Em branco", "Carrega em 1 clique um modelo pronto (sem Pix por padrão) ou inicia do zero."),
    ("Modelos e Recibos", "Adicionar parte / Subir ▲ / Descer ▼ / Remover", "Monta e reordena os 11 tipos de blocos (logo, barra preta, itens, total AUTO, QR, corte ✂, etc.)."),
    ("Modelos e Recibos", "Imprimir modelo", "Imprime o recibo/ingresso (numerando {NUM} automaticamente em lotes) ou a etiqueta ANVISA."),
    ("QR Code", "Imprimir QR Code", "Gera e imprime códigos QR para links, cardápios ou Pix Copia e Cola manual."),
    ("Administração", "Exportar CSV / Limpar", "Exporta todo o histórico de impressões para planilha Excel (CSV) ou limpa o histórico."),
    ("Administração", "Logo e dados do estabelecimento", "Define logo do local, nome, CNPJ/CPF, telefone e rodapé autoral quando não houver logo."),
    ("Administração", "Central de Conexões / Botão Direito / Atalhos", "Abre a Central de Conexões, registra o botão direito do Windows e recria atalhos."),
    ("Administração", "Ativar / Alterar / Desativar PIN", "Protege inventário, ajustes, marca, calibração e limpeza de histórico com senha PIN."),
    ("Administração", "Liberar papel agora / Salvar calibração", "Testa o avanço em branco, ajusta 7 mm padrão, largura (384 dots), linhas base e pausa entre fatias."),
    ("Central de Conexões", "Detectar Cabo USB / Instalar Driver Windows (1 Clique)", "Reconhece a Oi Vida OI-1005 ao vivo via driver embutido ou registra a fila oficial no Windows."),
    ("Central de Conexões", "Testar sinal Bluetooth / Testar conexão IP", "Valida a conexão Bluetooth RFCOMM ou Wi-Fi (porta 9100) sem gastar papel."),
]


class AboutPrintaiDialog(QDialog):
    """
    Central 'Mais Informações / Sobre o Printaí Pro':
    Reúne créditos oficiais, direitos autorais, propósito do programa, guia completo
    de todas as telas, inventário pesquisável de todos os botões, conexões e ficha técnica.
    """

    def __init__(self, parent: QWidget, app_logo_path: Path, author_badge_path: Path) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Mais informações e Guia Completo — {APP_NAME} v{APP_VERSION}")
        self.resize(940, 680)
        self.setMinimumSize(780, 560)

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 18, 22, 18)
        root.setSpacing(12)

        # Cabeçalho Hero com a LOGO OFICIAL do programa (nunca a logo enviada pelo usuário)
        hero = QFrame()
        hero.setObjectName("SubtleCard")
        h_lay = QHBoxLayout(hero)
        h_lay.setContentsMargins(16, 12, 16, 12)
        h_lay.setSpacing(14)

        logo_lbl = QLabel()
        logo_lbl.setFixedSize(56, 56)
        logo_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo_lbl.setStyleSheet("background: transparent; border: none;")
        if app_logo_path.exists():
            with Image.open(app_logo_path) as im:
                logo_lbl.setPixmap(
                    pil_to_qpixmap(im).scaled(
                        52, 52, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
                    )
                )
        h_lay.addWidget(logo_lbl)

        h_col = QVBoxLayout()
        h_col.setSpacing(2)
        title = QLabel(f"{APP_NAME}  v{APP_VERSION}")
        title.setObjectName("PageTitle")
        sub = QLabel(
            "Sistema Profissional para Mini Impressoras Térmicas 58 mm  •  Feito por Guilherme Pessoa (@pessgui)"
        )
        sub.setObjectName("Muted")
        sub.setWordWrap(True)
        h_col.addWidget(title)
        h_col.addWidget(sub)
        h_lay.addLayout(h_col, 1)

        btn_ig = QPushButton("Instagram @pessgui")
        btn_ig.setObjectName("PrimaryBtn")
        btn_ig.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_ig.clicked.connect(lambda: webbrowser.open("https://instagram.com/pessgui"))
        h_lay.addWidget(btn_ig)
        root.addWidget(hero)

        # Abas organizadas (todas visíveis sem setas de rolagem)
        tabs = QTabWidget()
        tabs.addTab(self._build_tab_overview(), "Sobre")
        tabs.addTab(self._build_tab_screens(), "Telas e Uso")
        tabs.addTab(self._build_tab_buttons(), "Todos os Botões")
        tabs.addTab(self._build_tab_connections(), "Conexões")
        tabs.addTab(self._build_tab_tech(), "Ficha Técnica")
        tabs.addTab(self._build_tab_license(author_badge_path), "Créditos e Licença")
        root.addWidget(tabs, 1)

        # Rodapé
        foot = QHBoxLayout()
        c_lbl = QLabel("© 2026 Printaí Pro • Feito por Guilherme Pessoa (@pessgui) • Todos os direitos reservados.")
        c_lbl.setObjectName("Hint")
        foot.addWidget(c_lbl, 1)

        b_close = QPushButton("Fechar")
        b_close.setCursor(Qt.CursorShape.PointingHandCursor)
        b_close.clicked.connect(self.accept)
        foot.addWidget(b_close)
        root.addLayout(foot)

    def _build_tab_overview(self) -> QWidget:
        return _scrollable_tab([
            _info_card(
                "Para que o Printaí Pro foi pensado",
                [
                    "O <b>Printaí Pro</b> foi criado por <b>Guilherme Pessoa (@pessgui)</b> para transformar mini impressoras térmicas portáteis de <b>58 mm</b> (como a <b>Oi Vida OI-1005 / GEZHI</b> e modelos ESC/POS compatíveis) em uma ferramenta rápida, moderna, intuitiva e 100% confiável no Windows.",
                    "Em vez de depender de drivers chineses instáveis ou softwares antigos que corrompem acentos em português, o Printaí Pro renderiza tudo como <b>imagem térmica de alta nitidez (384 px = 48 mm úteis a 203 DPI)</b> e atua inclusive como <b>driver USB Plug &amp; Play integrado</b>.",
                ],
            ),
            _info_card(
                "Principais diferenciais do sistema",
                [
                    "• <b>Etiquetas em 3 segundos:</b> clique no produto, digite a quantidade e aperte <b>Enter</b> — até 30 itens visíveis sem precisar rolar a tela.",
                    "• <b>Etiqueta profissional com sua logo:</b> nome do produto em destaque extra-negrito, logo enviada no canto superior direito, linha <b>FABRICADO</b>, barra preta <b>VAL</b> e rodapé <b>X DIAS DE VALIDADE</b> entre linhas.",
                    "• <b>Rasgo limpo sem cortar o texto:</b> toda impressão libera automaticamente <b>7 mm</b> extras de papel em branco no final (ajustável de 0 a 80 mm) + botão <b>Liberar papel</b> sempre visível no topo.",
                    "• <b>Driver USB 64-bit embutido:</b> basta ligar a impressora e conectar o cabo USB de dados — reconhecimento em até 1,5 segundo sem baixar drivers na internet.",
                    "• <b>Estúdio Mini-Canva + IA JSON:</b> imprime PDF, Word (.docx), fotos com modo <b>Foto Fidedigna (Realista)</b>, recibos, ingressos numerados (<code>{NUM}</code>), modelos gerados por IA e etiquetas sanitárias <b>ANVISA RDC 216/2004</b>.",
                    "• <b>100% local e privado:</b> todos os produtos, logos e histórico ficam salvos apenas no seu computador.",
                ],
            ),
            _info_card(
                "Hardware de referência suportado",
                [
                    "<b>Modelo principal:</b> Oi Vida OI-1005 (<code>GEZHI micro-printer</code>, <code>VID_28E9&amp;PID_0289</code>, bobina 58 mm, largura útil 48 mm = 384 dots, 203 DPI, protocolo ESC/POS).",
                    "<b>Compatibilidade ampliada:</b> também reconhece automaticamente outras mini impressoras térmicas 58 mm USB (STM, Winbond, POS-58, Epson), impressoras Bluetooth SPP/RFCOMM e impressoras térmicas de rede Wi-Fi/LAN na porta 9100.",
                ],
                subtle=True,
            ),
        ])

    def _build_tab_screens(self) -> QWidget:
        return _scrollable_tab([
            _info_card(
                "1. Tela Etiquetas (Tela Inicial)",
                [
                    "Exibe seus produtos cadastrados em uma grade adaptativa (3 a 6 colunas, até 30 itens visíveis sem rolagem) com badges coloridos por prazo de validade (vermelho ≤ 1 dia, âmbar ≤ 3 dias, azul > 3 dias).",
                    "<b>Como usar:</b> 1) Clique no produto (ou digite o nome na busca e aperte <b>Enter</b>) → 2) Digite a quantidade de etiquetas (padrão <code>1</code>, ou clique em <code>1, 2, 5, 10, 20, 50</code>) → 3) Pressione <b>Enter</b> para imprimir imediatamente.",
                    "<b>Ajustes e Cadastro:</b> use <b>+ Produtos</b> para cadastrar/editar itens e <b>Ajustes</b> para escolher bobina contínua ou pré-cortada, moldura, conservação ANVISA e o espaço em branco ao finalizar (padrão <b>7 mm</b>).",
                ],
            ),
            _info_card(
                "2. Tela Arquivos e Fotos (Estúdio Mini-Canva)",
                [
                    "Permite abrir, arrastar e soltar ou colar (<b>Ctrl+V</b>) arquivos <b>PDF</b>, <b>Word (.docx)</b> e imagens (<b>PNG, JPG, WEBP, BMP</b>), além de abrir direto pelo botão direito do Windows (<i>Imprimir com Printaí Pro</i>).",
                    "<b>Modos inteligentes:</b> ao abrir fotografias, seleciona automaticamente <b>Foto Fidedigna (Realista)</b>; para PDFs, Word e logos, usa <b>Documento / Texto Nítido</b>. Também oferece <b>Foto Suave / Mais Clara</b> e <b>Alto Contraste</b>.",
                    "<b>Ajustes em gavetas retráteis:</b> tamanho na bobina (30%–140%), girar 90°, auto-crop, recorte nas 4 bordas, alinhamento, intensidade do preto, contraste, molduras, inversão de cores, logo no topo, cabeçalho, rodapé e QR Code no rodapé.",
                ],
            ),
            _info_card(
                "3. Tela Modelos e Recibos (+ IA JSON + ANVISA RDC 216/2004)",
                [
                    "<b>Modo 1 — Construtor Modular:</b> traz 4 modelos prontos (<i>Conta/Comanda</i>, <i>Nota/Recibo</i>, <i>Ingresso</i>, <i>Maquininha</i> — nenhum inclui Pix por padrão) e permite montar qualquer comprovante parte por parte com 11 tipos de blocos.",
                    "<b>Gerar com IA (Colar JSON / IA):</b> clique em <b>Colar JSON / IA</b>, copie as instruções oficiais em 1 clique, cole no ChatGPT/Gemini/Claude descrevendo o ingresso ou recibo desejado e cole a resposta JSON de volta. O marcador <code>{NUM}</code> numera ingressos automaticamente (<code>#0001</code>, <code>#0002</code>...).",
                    "<b>Modo 2 — Etiqueta Sanitária ANVISA RDC 216/2004:</b> formulário completo com tipo de operação, alimento, data/hora de preparo, validade, conservação, responsável e peso/lote.",
                ],
            ),
            _info_card(
                "4. Tela QR Code",
                [
                    "Gera códigos QR limpos e prontos para leitura em 48 mm (links, cardápios digitais, Instagram, Wi-Fi ou Pix Copia e Cola manual), com título superior, legenda inferior, controle de tamanho (4 a 11), moldura arredondada e múltiplas cópias com linha de corte.",
                ],
            ),
            _info_card(
                "5. Tela Administração",
                [
                    "<b>Acompanhamento:</b> 4 cards em tempo real (<i>Impressões hoje</i>, <i>Total de unidades</i>, <i>Bobina utilizada em metros</i> e <i>Produto destaque</i>) + tabela completa de histórico filtrável com <b>Exportar CSV</b>.",
                    "<b>Configurações organizadas:</b> logo e dados do estabelecimento, assinatura autoral, acesso rápido à Central de Conexões, ativação no Botão Direito do Windows, bloqueio por <b>PIN de administrador</b> e <b>Calibração técnica</b> (7 mm para rasgar, 384 dots, linhas base, pausa entre fatias e pasta <code>config.json</code>).",
                ],
            ),
        ])

    def _build_tab_buttons(self) -> QWidget:
        w = QWidget()
        w.setObjectName("TransparentHost")
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        top = QHBoxLayout()
        lbl = QLabel("Guia completo de todos os botões e atalhos do programa")
        lbl.setObjectName("SectionTitle")
        top.addWidget(lbl)
        top.addStretch()

        self.btn_search = QLineEdit()
        self.btn_search.setPlaceholderText("Filtrar botão ou tela…")
        self.btn_search.setClearButtonEnabled(True)
        self.btn_search.setMinimumWidth(240)
        self.btn_search.textChanged.connect(self._filter_buttons_table)
        top.addWidget(self.btn_search)
        lay.addLayout(top)

        self.btn_table = QTableWidget(0, 3)
        self.btn_table.setHorizontalHeaderLabels(["Tela / Local", "Botão / Controle", "Para que serve"])
        self.btn_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.btn_table.setColumnWidth(0, 155)
        self.btn_table.setColumnWidth(1, 240)
        self.btn_table.verticalHeader().setVisible(False)
        self.btn_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.btn_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.btn_table.setWordWrap(True)
        lay.addWidget(self.btn_table, 1)

        shortcuts = QLabel(
            "<b>Atalhos de teclado:</b>  <b>Enter</b> abre o 1º produto da busca ou imprime no pop-up de etiqueta  •  "
            "<b>↑ / ↓</b> altera a quantidade  •  <b>Ctrl+V</b> cola texto em campos ou cola imagem no Estúdio  •  "
            "<b>Esc</b> cancela impressão ativa ou fecha janelas."
        )
        shortcuts.setWordWrap(True)
        shortcuts.setObjectName("Hint")
        lay.addWidget(shortcuts)

        self._filter_buttons_table("")
        return w

    def _filter_buttons_table(self, query: str) -> None:
        q = (query or "").strip().lower()
        rows = [
            r for r in _BUTTONS_INVENTORY
            if not q or q in r[0].lower() or q in r[1].lower() or q in r[2].lower()
        ]
        self.btn_table.setUpdatesEnabled(False)
        try:
            self.btn_table.setRowCount(len(rows))
            for i, (area, btn, desc) in enumerate(rows):
                self.btn_table.setItem(i, 0, QTableWidgetItem(area))
                self.btn_table.setItem(i, 1, QTableWidgetItem(btn))
                self.btn_table.setItem(i, 2, QTableWidgetItem(desc))
            self.btn_table.resizeRowsToContents()
        finally:
            self.btn_table.setUpdatesEnabled(True)

    def _build_tab_connections(self) -> QWidget:
        return _scrollable_tab([
            _info_card(
                "Cabo USB — Driver Plug & Play Embutido",
                [
                    "O Printaí Pro possui um <b>driver USB 64-bit integrado</b> que se comunica diretamente com o subsistema <code>usbprint.sys</code> do Windows.",
                    "Basta usar um <b>cabo USB de dados</b>, ligar a mini impressora e plugar no notebook: em até 1,5 segundo ela é reconhecida e selecionada automaticamente (sem precisar instalar drivers externos).",
                    "Se quiser que o próprio Windows (Word, Navegador, PDF) também liste a impressora, abra a <b>Central de Conexões → Cabo USB (Driver)</b> e clique em <b>Instalar Driver USB no Windows (1 Clique)</b>.",
                ],
            ),
            _info_card(
                "Bluetooth — Conexão Sem Fio Direta (RFCOMM + COM)",
                [
                    "O Printaí Pro conecta diretamente via socket <b>Bluetooth RFCOMM nativo do Windows</b> (canais 1–3) com fallback automático para porta Serial SPP (ex.: <code>COM6</code>, 9600 bps) e envio ritmado de 512 bytes para nunca travar imagens longas.",
                    "<b>Dica:</b> a mini impressora aceita apenas 1 aparelho Bluetooth por vez — desconecte do celular antes de parear no notebook (PIN padrão <code>0000</code> ou <code>1234</code>). Use o botão <b>Testar sinal Bluetooth (sem gastar papel)</b> na Central de Conexões.",
                ],
            ),
            _info_card(
                "Wi-Fi / Rede Local (TCP/IP Porta 9100 e Compartilhamento)",
                [
                    "A Oi Vida OI-1005 possui USB e Bluetooth de fábrica (não tem placa Wi-Fi interna). Na aba <b>Wi-Fi / Rede</b> da Central de Conexões você pode:",
                    "1) Conectar qualquer impressora térmica Wi-Fi/LAN informando o <b>IP</b> e porta <b>9100</b> (com teste sem gastar papel); ou",
                    "2) Seguir o guia em 3 passos para <b>compartilhar a OI-1005 pela rede Wi-Fi do Windows</b> a partir do computador principal.",
                ],
            ),
        ])

    def _build_tab_tech(self) -> QWidget:
        return _scrollable_tab([
            _info_card(
                "Arquitetura, Tecnologias e Desempenho",
                [
                    "• <b>Linguagem &amp; Interface:</b> Python 3.14 (64-bit) + <b>PySide6 (Qt 6.12)</b> estilo Fusion com QSS customizado (Modo Claro padrão ao abrir + Modo Escuro instantâneo).",
                    "• <b>Processamento Gráfico:</b> Pillow (PIL) em 1-bit puro 203 DPI (`384 px = 48 mm`), PyMuPDF (PDF sob demanda), python-docx (Word), qrcode e cache em memória de logos, fontes, QR Codes e ícones vetoriais HiDPI.",
                    "• <b>Motor ESC/POS:</b> fatiamento raster (<code>GS v 0</code>), avanço exato em milímetros (<code>ESC d</code> + <code>ESC J</code>), impressão em thread assíncrona com cancelamento imediato (<code>ESC @</code>).",
                    "• <b>Banco de Dados:</b> SQLite local persistente em modo <b>WAL</b> (thread-safe com índices), registrando produtos, histórico de impressões, metros de bobina e modelos JSON salvos.",
                ],
            ),
            _info_card(
                "Onde seus dados ficam salvos no Windows",
                [
                    "• <b>Programa instalado:</b> <code>%LOCALAPPDATA%\\Programs\\PrintaiPro\\PrintaiPro.exe</code>",
                    "• <b>Seus dados persistentes (produtos, histórico, logo e config.json):</b> <code>%APPDATA%\\PrintaiPro\\</code>",
                    "• <b>Privacidade:</b> o Printaí Pro funciona 100% offline e local — nenhum dado sai do seu computador.",
                ],
                subtle=True,
            ),
        ])

    def _build_tab_license(self, author_badge_path: Path) -> QWidget:
        creator = QFrame()
        creator.setObjectName("SubtleCard")
        c_lay = QHBoxLayout(creator)
        c_lay.setContentsMargins(16, 14, 16, 14)
        c_lay.setSpacing(14)

        av = QLabel()
        av.setFixedSize(48, 48)
        av.setAlignment(Qt.AlignmentFlag.AlignCenter)
        av.setStyleSheet("background: transparent; border: none;")
        if author_badge_path.exists():
            with Image.open(author_badge_path) as aim:
                av.setPixmap(
                    pil_to_qpixmap(aim).scaled(
                        44, 44, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
                    )
                )
        c_lay.addWidget(av)

        col = QVBoxLayout()
        col.setSpacing(2)
        l1 = QLabel("Feito por Guilherme Pessoa")
        l1.setObjectName("SectionTitle")
        l2 = QLabel("Criador & Desenvolvedor Oficial do Printaí Pro  •  Instagram: @pessgui")
        l2.setObjectName("Muted")
        col.addWidget(l1)
        col.addWidget(l2)
        c_lay.addLayout(col, 1)

        b_ig = QPushButton("Abrir @pessgui")
        b_ig.setCursor(Qt.CursorShape.PointingHandCursor)
        b_ig.clicked.connect(lambda: webbrowser.open("https://instagram.com/pessgui"))
        c_lay.addWidget(b_ig)

        return _scrollable_tab([
            creator,
            _info_card(
                "Licença de Uso, Copyright e Direitos Autorais",
                [
                    "<b>Copyright © 2026 Guilherme Pessoa (@pessgui). Todos os direitos reservados.</b>",
                    "<b>1. Propriedade Intelectual:</b> O software <i>Printaí Pro</i> (código-fonte, motor ESC/POS, driver USB integrado, design visual, ícones oficiais, modelos e documentação) é de criação e propriedade exclusiva de <b>Guilherme Pessoa (@pessgui)</b>.",
                    "<b>2. Licença de Uso:</b> É concedida licença gratuita para uso pessoal e comercial em computadores Windows para impressão térmica, mantendo intactos os créditos oficiais do criador.",
                    "<b>3. Restrições:</b> É proibida a remoção dos avisos de copyright/créditos, a revenda do software como produto próprio ou a redistribuição de versões adulteradas sem autorização prévia de Guilherme Pessoa.",
                    "<b>4. Privacidade:</b> Operação 100% local. Nenhum dado de produtos, histórico, logos ou arquivos é enviado a servidores externos.",
                    "<b>5. Bibliotecas de Terceiros:</b> Empacota localmente bibliotecas open-source confiáveis: Python, PySide6 (Qt 6 — LGPLv3), Pillow, PyMuPDF, python-docx, qrcode, pyserial e pywin32.",
                ],
            ),
        ])
