import os
import threading
from typing import Callable, Optional

from PySide6.QtCore import QObject, QSize, QTimer, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from core.config_manager import ConfigManager
from core.printer_engine import PrinterEngine
from core.usb_bluetooth_discovery import (
    discover_bluetooth_and_serial_printers,
    discover_direct_usb_printers,
    get_usb_hardware_diagnostics,
    install_windows_usb_queue_helper,
    probe_bluetooth_connection,
    probe_wifi_connection,
)


class _AsyncResultSignals(QObject):
    usb_driver_done = Signal(bool, str)
    bt_probe_done = Signal(bool, str)
    wifi_probe_done = Signal(bool, str)


def _step_label(num: str, title: str, body: str) -> QWidget:
    row = QWidget()
    row.setObjectName("TransparentHost")
    lay = QHBoxLayout(row)
    lay.setContentsMargins(0, 2, 0, 2)
    lay.setSpacing(10)
    lay.setAlignment(Qt.AlignmentFlag.AlignTop)

    badge = QLabel(num)
    badge.setObjectName("Badge")
    badge.setFixedSize(24, 24)
    badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
    lay.addWidget(badge)

    txt = QLabel(f"<b>{title}</b> — {body}")
    txt.setWordWrap(True)
    txt.setTextFormat(Qt.TextFormat.RichText)
    lay.addWidget(txt, 1)
    return row


class ConnectionCenterDialog(QDialog):
    """
    Central Completa de Conexões da Mini Impressora:
    - Aba 1: Conexão Ativa (seleção unificada USB / Bluetooth / Windows / Wi-Fi)
    - Aba 2: Cabo USB (Driver Plug & Play embutido + Diagnóstico ao vivo + Instalador Windows 1 Clique)
    - Aba 3: Bluetooth (Pareamento, teste de sinal RFCOMM sem gastar papel, baudrate e guia)
    - Aba 4: Wi-Fi / Rede (Impressora TCP/IP porta 9100 + guia para compartilhar OI-1005 via Wi-Fi)
    """

    def __init__(
        self,
        parent: QWidget,
        printer_engine: PrinterEngine,
        config_mgr: ConfigManager,
        on_print_test: Optional[Callable[[], None]] = None,
        initial_tab: int = 0,
    ) -> None:
        super().__init__(parent)
        self.printer = printer_engine
        self.config = config_mgr
        self.on_print_test = on_print_test
        self._busy_driver = False
        self._busy_bt_probe = False
        self._busy_wifi_probe = False

        self._signals = _AsyncResultSignals()
        self._signals.usb_driver_done.connect(self._on_usb_driver_done)
        self._signals.bt_probe_done.connect(self._on_bt_probe_done)
        self._signals.wifi_probe_done.connect(self._on_wifi_probe_done)

        self.setWindowTitle("Central de Conexões — Cabo USB, Bluetooth e Wi-Fi")
        self.resize(820, 670)
        self.setMinimumSize(740, 560)

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 18, 22, 18)
        root.setSpacing(12)

        # Cabeçalho
        hdr = QHBoxLayout()
        h_col = QVBoxLayout()
        h_col.setSpacing(2)
        title = QLabel("Central de Conexões")
        title.setObjectName("PageTitle")
        sub = QLabel(
            "Controle Cabo USB (driver integrado), Bluetooth e Wi-Fi, além do passo a passo para cada modo"
        )
        sub.setObjectName("Muted")
        h_col.addWidget(title)
        h_col.addWidget(sub)
        hdr.addLayout(h_col, 1)
        root.addLayout(hdr)

        # Faixa de status da impressora ativa
        status_strip = QFrame()
        status_strip.setObjectName("SubtleCard")
        st_lay = QHBoxLayout(status_strip)
        st_lay.setContentsMargins(14, 10, 14, 10)
        st_lay.setSpacing(10)

        self.active_badge = QLabel("Pronta")
        self.active_badge.setObjectName("StatusOkBadge")
        st_lay.addWidget(self.active_badge)

        st_col = QVBoxLayout()
        st_col.setSpacing(1)
        self.active_name_lbl = QLabel("Verificando impressoras...")
        self.active_name_lbl.setObjectName("SectionTitle")
        self.active_sub_lbl = QLabel("")
        self.active_sub_lbl.setObjectName("Muted")
        st_col.addWidget(self.active_name_lbl)
        st_col.addWidget(self.active_sub_lbl)
        st_lay.addLayout(st_col, 1)

        if self.on_print_test is not None:
            btn_test = QPushButton("Imprimir teste")
            btn_test.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_test.clicked.connect(self._run_quick_test)
            st_lay.addWidget(btn_test)

        root.addWidget(status_strip)

        # Abas principais
        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_tab_overview(), "Conexão Ativa")
        self.tabs.addTab(self._build_tab_usb(), "Cabo USB (Driver)")
        self.tabs.addTab(self._build_tab_bluetooth(), "Bluetooth")
        self.tabs.addTab(self._build_tab_wifi(), "Wi-Fi / Rede")
        self.tabs.setCurrentIndex(max(0, min(3, int(initial_tab))))
        root.addWidget(self.tabs, 1)

        # Rodapé
        foot = QHBoxLayout()
        hint = QLabel("Dica: Você pode abrir esta central a qualquer momento clicando na impressora no topo da tela.")
        hint.setObjectName("Hint")
        foot.addWidget(hint, 1)

        b_close = QPushButton("Fechar")
        b_close.setCursor(Qt.CursorShape.PointingHandCursor)
        b_close.clicked.connect(self.accept)
        foot.addWidget(b_close)
        root.addLayout(foot)

        # Atualização inicial + monitoramento ao vivo do cabo USB enquanto a janela está aberta
        self._last_usb_present: Optional[bool] = None
        self._refresh_all(prefer_usb=False)

        self._live_timer = QTimer(self)
        self._live_timer.setInterval(1500)
        self._live_timer.timeout.connect(self._poll_usb_live)
        self._live_timer.start()

    def closeEvent(self, event) -> None:
        self._live_timer.stop()
        super().closeEvent(event)

    # ---------------- ABA 1: CONEXÃO ATIVA ----------------
    def _build_tab_overview(self) -> QWidget:
        w = QWidget()
        w.setObjectName("TransparentHost")
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(12)

        lbl = QLabel("Impressoras e conexões detectadas no notebook")
        lbl.setObjectName("SectionTitle")
        lay.addWidget(lbl)

        self.target_list = QListWidget()
        self.target_list.itemDoubleClicked.connect(lambda _it: self._connect_selected_from_list())
        lay.addWidget(self.target_list, 1)

        self.chk_auto_usb = QCheckBox(
            "Trocar automaticamente para o Cabo USB assim que eu plugar a mini impressora"
        )
        self.chk_auto_usb.setChecked(bool(self.config.get("auto_switch_usb", True)))
        self.chk_auto_usb.toggled.connect(
            lambda checked: self.config.set("auto_switch_usb", bool(checked))
        )
        lay.addWidget(self.chk_auto_usb)

        btns = QHBoxLayout()
        b_ref = QPushButton("Atualizar lista")
        b_ref.setCursor(Qt.CursorShape.PointingHandCursor)
        b_ref.clicked.connect(lambda: self._refresh_all(prefer_usb=False))
        btns.addWidget(b_ref)
        btns.addStretch()

        b_conn = QPushButton("Usar impressora selecionada")
        b_conn.setObjectName("PrimaryBtn")
        b_conn.setCursor(Qt.CursorShape.PointingHandCursor)
        b_conn.clicked.connect(self._connect_selected_from_list)
        btns.addWidget(b_conn)
        lay.addLayout(btns)
        return w

    # ---------------- ABA 2: CABO USB (DRIVER EMBUTIDO + WINDOWS) ----------------
    def _build_tab_usb(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        w = QWidget()
        w.setObjectName("TransparentHost")
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(12)

        # Card de diagnóstico ao vivo
        diag_card = QFrame()
        diag_card.setObjectName("SubtleCard")
        d_lay = QVBoxLayout(diag_card)
        d_lay.setContentsMargins(14, 12, 14, 12)
        d_lay.setSpacing(8)

        d_top = QHBoxLayout()
        dt = QLabel("Status do Cabo USB e Driver Integrado")
        dt.setObjectName("SectionTitle")
        d_top.addWidget(dt)
        d_top.addStretch()

        self.usb_state_badge = QLabel("Verificando...")
        self.usb_state_badge.setObjectName("StatusWarnBadge")
        d_top.addWidget(self.usb_state_badge)
        d_lay.addLayout(d_top)

        self.usb_driver_info_lbl = QLabel(
            "Driver USB embutido do Printaí Pro: ATIVO (comunica direto via usbprint.sys, sem driver externo)."
        )
        self.usb_driver_info_lbl.setWordWrap(True)
        d_lay.addWidget(self.usb_driver_info_lbl)

        self.usb_cable_detail_lbl = QLabel("")
        self.usb_cable_detail_lbl.setObjectName("Muted")
        self.usb_cable_detail_lbl.setWordWrap(True)
        d_lay.addWidget(self.usb_cable_detail_lbl)

        self.usb_win_queue_lbl = QLabel("")
        self.usb_win_queue_lbl.setObjectName("Muted")
        self.usb_win_queue_lbl.setWordWrap(True)
        d_lay.addWidget(self.usb_win_queue_lbl)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        self.btn_detect_usb = QPushButton("Detectar Cabo USB Agora")
        self.btn_detect_usb.setObjectName("PrimaryBtn")
        self.btn_detect_usb.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_detect_usb.clicked.connect(self._detect_usb_now)
        btn_row.addWidget(self.btn_detect_usb)

        self.btn_install_win_usb = QPushButton("Instalar Driver USB no Windows (1 Clique)")
        self.btn_install_win_usb.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_install_win_usb.clicked.connect(self._install_win_usb_driver)
        btn_row.addWidget(self.btn_install_win_usb)

        b_win_printers = QPushButton("Impressoras do Windows")
        b_win_printers.setCursor(Qt.CursorShape.PointingHandCursor)
        b_win_printers.clicked.connect(lambda: self._open_windows_uri("ms-settings:printers"))
        btn_row.addWidget(b_win_printers)
        btn_row.addStretch()
        d_lay.addLayout(btn_row)

        self.usb_action_feedback = QLabel("")
        self.usb_action_feedback.setWordWrap(True)
        self.usb_action_feedback.setVisible(False)
        d_lay.addWidget(self.usb_action_feedback)

        lay.addWidget(diag_card)

        # Card guia passo a passo
        guide = QFrame()
        guide.setObjectName("Card")
        g_lay = QVBoxLayout(guide)
        g_lay.setContentsMargins(16, 14, 16, 14)
        g_lay.setSpacing(8)

        gt = QLabel("Como configurar e usar via Cabo USB (sem baixar drivers)")
        gt.setObjectName("SectionTitle")
        g_lay.addWidget(gt)

        g_lay.addWidget(
            _step_label(
                "1",
                "Use um cabo USB de DADOS",
                "Prefira o cabo que veio com a Oi Vida OI-1005. Cabos baratos só de energia carregam a bateria, mas não enviam sinal para o notebook.",
            )
        )
        g_lay.addWidget(
            _step_label(
                "2",
                "Ligue a mini impressora e plugue no notebook",
                "Segure o botão de energia até o LED acender e conecte o cabo em uma porta USB do notebook (a detecção acontece ao vivo aqui em até 2 segundos).",
            )
        )
        g_lay.addWidget(
            _step_label(
                "3",
                "Printaí Pro atua como driver USB nativo",
                "Mesmo sem nenhum driver do fabricante instalado, o Printaí Pro conversa direto com o chip USB da OI-1005 e já seleciona 'Cabo USB' automaticamente.",
            )
        )
        g_lay.addWidget(
            _step_label(
                "4",
                "Quer que o próprio Windows também reconheça a impressora?",
                "Clique em 'Instalar Driver USB no Windows (1 Clique)' acima e aceite a permissão do Windows. O Printaí Pro registra 'Oi Vida OI-1005 (USB)' na porta USB usando o driver nativo do Windows.",
            )
        )
        lay.addWidget(guide)
        lay.addStretch()

        scroll.setWidget(w)
        return scroll

    # ---------------- ABA 3: BLUETOOTH ----------------
    def _build_tab_bluetooth(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        w = QWidget()
        w.setObjectName("TransparentHost")
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(12)

        bt_card = QFrame()
        bt_card.setObjectName("SubtleCard")
        b_lay = QVBoxLayout(bt_card)
        b_lay.setContentsMargins(14, 12, 14, 12)
        b_lay.setSpacing(10)

        top = QHBoxLayout()
        t = QLabel("Mini Impressoras Bluetooth Pareadas")
        t.setObjectName("SectionTitle")
        top.addWidget(t)
        top.addStretch()

        b_open_bt = QPushButton("Abrir Bluetooth do Windows")
        b_open_bt.setCursor(Qt.CursorShape.PointingHandCursor)
        b_open_bt.clicked.connect(lambda: self._open_windows_uri("ms-settings:bluetooth"))
        top.addWidget(b_open_bt)
        b_lay.addLayout(top)

        sel_row = QHBoxLayout()
        sel_row.setSpacing(8)
        self.bt_combo = QComboBox()
        sel_row.addWidget(self.bt_combo, 1)

        sel_row.addWidget(QLabel("Velocidade:"))
        self.baud_combo = QComboBox()
        self.baud_combo.addItem("9600 (Padrão OI-1005)", 9600)
        self.baud_combo.addItem("115200 (Alta)", 115200)
        cur_baud = int(self.config.get("baudrate", 9600))
        self.baud_combo.setCurrentIndex(1 if cur_baud == 115200 else 0)
        self.baud_combo.currentIndexChanged.connect(self._save_baudrate)
        sel_row.addWidget(self.baud_combo)
        b_lay.addLayout(sel_row)

        act_row = QHBoxLayout()
        act_row.setSpacing(8)
        b_use_bt = QPushButton("Conectar Bluetooth selecionado")
        b_use_bt.setObjectName("PrimaryBtn")
        b_use_bt.setCursor(Qt.CursorShape.PointingHandCursor)
        b_use_bt.clicked.connect(self._select_bt_from_combo)
        act_row.addWidget(b_use_bt)

        self.btn_probe_bt = QPushButton("Testar sinal Bluetooth (sem gastar papel)")
        self.btn_probe_bt.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_probe_bt.clicked.connect(self._probe_selected_bt)
        act_row.addWidget(self.btn_probe_bt)
        act_row.addStretch()
        b_lay.addLayout(act_row)

        self.bt_probe_lbl = QLabel("")
        self.bt_probe_lbl.setWordWrap(True)
        self.bt_probe_lbl.setVisible(False)
        b_lay.addWidget(self.bt_probe_lbl)

        lay.addWidget(bt_card)

        guide = QFrame()
        guide.setObjectName("Card")
        g_lay = QVBoxLayout(guide)
        g_lay.setContentsMargins(16, 14, 16, 14)
        g_lay.setSpacing(8)

        gt = QLabel("Como parear e usar a Oi Vida OI-1005 via Bluetooth")
        gt.setObjectName("SectionTitle")
        g_lay.addWidget(gt)

        g_lay.addWidget(
            _step_label(
                "1",
                "Desconecte do celular antes",
                "O Bluetooth da mini impressora aceita apenas 1 dispositivo por vez. Se ela estiver conectada ao celular, desligue o Bluetooth do celular.",
            )
        )
        g_lay.addWidget(
            _step_label(
                "2",
                "Pareie no Windows",
                "Ligue a impressora, clique em 'Abrir Bluetooth do Windows' acima → Adicionar dispositivo → Bluetooth e escolha 'mini-printer_201E' (ou OI-1005 / MTP-2).",
            )
        )
        g_lay.addWidget(
            _step_label(
                "3",
                "PIN de pareamento",
                "Se o Windows solicitar um código PIN para emparelhar, digite 0000 (ou 1234).",
            )
        )
        g_lay.addWidget(
            _step_label(
                "4",
                "Teste e imprima sem fios",
                "Volte aqui, clique em 'Testar sinal Bluetooth' para confirmar que o canal respondeu e depois clique em 'Conectar Bluetooth selecionado'.",
            )
        )
        lay.addWidget(guide)
        lay.addStretch()

        scroll.setWidget(w)
        return scroll

    # ---------------- ABA 4: WI-FI / REDE ----------------
    def _build_tab_wifi(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        w = QWidget()
        w.setObjectName("TransparentHost")
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(12)

        # Aviso transparente sobre hardware OI-1005
        note = QFrame()
        note.setObjectName("SubtleCard")
        n_lay = QVBoxLayout(note)
        n_lay.setContentsMargins(14, 10, 14, 10)
        n_lay.setSpacing(4)
        nt = QLabel("Nota importante sobre Wi-Fi na Oi Vida OI-1005")
        nt.setObjectName("SectionTitle")
        nb = QLabel(
            "A mini impressora Oi Vida OI-1005 possui conexão de fábrica por Cabo USB e Bluetooth "
            "(não tem antena Wi-Fi interna). Use esta aba para conectar uma impressora térmica de rede TCP/IP "
            "(porta 9100) ou siga o guia abaixo para compartilhar a OI-1005 no Wi-Fi pelo Windows."
        )
        nb.setObjectName("Muted")
        nb.setWordWrap(True)
        n_lay.addWidget(nt)
        n_lay.addWidget(nb)
        lay.addWidget(note)

        # Configuração Wi-Fi TCP/IP 9100
        wifi_card = QFrame()
        wifi_card.setObjectName("Card")
        wc_lay = QVBoxLayout(wifi_card)
        wc_lay.setContentsMargins(16, 14, 16, 14)
        wc_lay.setSpacing(10)

        wt = QLabel("Impressora Térmica Wi-Fi / Rede Local (TCP/IP RAW 9100)")
        wt.setObjectName("SectionTitle")
        wc_lay.addWidget(wt)

        self.chk_wifi_enabled = QCheckBox("Ativar impressora de rede Wi-Fi / LAN na lista de conexões")
        self.chk_wifi_enabled.setChecked(bool(self.config.get("wifi_enabled", False)))
        self.chk_wifi_enabled.toggled.connect(self._on_wifi_toggled)
        wc_lay.addWidget(self.chk_wifi_enabled)

        ip_row = QHBoxLayout()
        ip_row.setSpacing(8)
        ip_row.addWidget(QLabel("Endereço IP:"))
        self.wifi_ip_edit = QLineEdit(str(self.config.get("wifi_ip", "192.168.0.100")))
        self.wifi_ip_edit.setPlaceholderText("Ex: 192.168.0.100")
        ip_row.addWidget(self.wifi_ip_edit, 1)

        ip_row.addWidget(QLabel("Porta:"))
        self.wifi_port_spin = QSpinBox()
        self.wifi_port_spin.setRange(1, 65535)
        self.wifi_port_spin.setValue(int(self.config.get("wifi_port", 9100)))
        ip_row.addWidget(self.wifi_port_spin)
        wc_lay.addLayout(ip_row)

        wbtns = QHBoxLayout()
        wbtns.setSpacing(8)
        b_save_wifi = QPushButton("Salvar e usar Wi-Fi")
        b_save_wifi.setObjectName("PrimaryBtn")
        b_save_wifi.setCursor(Qt.CursorShape.PointingHandCursor)
        b_save_wifi.clicked.connect(self._save_and_select_wifi)
        wbtns.addWidget(b_save_wifi)

        self.btn_probe_wifi = QPushButton("Testar conexão IP (sem gastar papel)")
        self.btn_probe_wifi.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_probe_wifi.clicked.connect(self._probe_wifi)
        wbtns.addWidget(self.btn_probe_wifi)
        wbtns.addStretch()
        wc_lay.addLayout(wbtns)

        self.wifi_probe_lbl = QLabel("")
        self.wifi_probe_lbl.setWordWrap(True)
        self.wifi_probe_lbl.setVisible(False)
        wc_lay.addWidget(self.wifi_probe_lbl)

        lay.addWidget(wifi_card)

        # Guia de compartilhamento da OI-1005 no Wi-Fi via Windows
        share_card = QFrame()
        share_card.setObjectName("Card")
        s_lay = QVBoxLayout(share_card)
        s_lay.setContentsMargins(16, 14, 16, 14)
        s_lay.setSpacing(8)

        st = QLabel("Como imprimir na OI-1005 pela rede Wi-Fi (compartilhando pelo Windows)")
        st.setObjectName("SectionTitle")
        s_lay.addWidget(st)

        s_lay.addWidget(
            _step_label(
                "1",
                "Registre a OI-1005 no Windows do PC principal",
                "Conecte a mini impressora via Cabo USB, vá na aba 'Cabo USB (Driver)' e clique em 'Instalar Driver USB no Windows (1 Clique)'.",
            )
        )
        s_lay.addWidget(
            _step_label(
                "2",
                "Ative o compartilhamento na rede",
                "Abra Impressoras do Windows → clique em 'Oi Vida OI-1005 (USB)' → Propriedades da impressora → aba Compartilhamento → marque 'Compartilhar esta impressora'.",
            )
        )
        s_lay.addWidget(
            _step_label(
                "3",
                "Conecte nos outros notebooks no mesmo Wi-Fi",
                "Nos outros computadores na mesma rede Wi-Fi, adicione a impressora compartilhada no Windows — ela aparecerá automaticamente na aba 'Conexão Ativa' do Printaí Pro!",
            )
        )
        lay.addWidget(share_card)
        lay.addStretch()

        scroll.setWidget(w)
        return scroll

    # ---------------- LÓGICA DE ATUALIZAÇÃO & AÇÕES ----------------
    def _sync_active_header(self) -> None:
        tgt = self.printer.selected_target
        if tgt:
            self.active_badge.setText("Conectada")
            self.active_badge.setObjectName("StatusOkBadge")
            self.active_name_lbl.setText(tgt.display_name)
            self.active_sub_lbl.setText(tgt.subtitle)
        else:
            self.active_badge.setText("Sem impressora")
            self.active_badge.setObjectName("StatusWarnBadge")
            self.active_name_lbl.setText("Nenhuma mini impressora selecionada")
            self.active_sub_lbl.setText("Plugue o Cabo USB ou pareie pelo Bluetooth para começar")
        self.active_badge.style().unpolish(self.active_badge)
        self.active_badge.style().polish(self.active_badge)

    def _refresh_all(self, prefer_usb: bool = False) -> None:
        targets = self.printer.discover_targets(prefer_usb_if_auto=prefer_usb)
        self._sync_active_header()

        # Atualiza Aba 1: lista geral
        self.target_list.clear()
        cur_id = self.printer.selected_target.id if self.printer.selected_target else ""
        sel_row = 0
        for i, tgt in enumerate(targets):
            marker = "  [Ativa]" if tgt.id == cur_id else ""
            item = QListWidgetItem(f"{tgt.display_name}{marker}\n{tgt.subtitle}")
            item.setData(Qt.ItemDataRole.UserRole, tgt.id)
            item.setSizeHint(QSize(500, 52))
            self.target_list.addItem(item)
            if tgt.id == cur_id:
                sel_row = i
        if targets:
            self.target_list.setCurrentRow(sel_row)

        # Atualiza Aba 2: diagnóstico USB
        self._refresh_usb_diagnostics()

        # Atualiza Aba 3: combo Bluetooth
        self._refresh_bt_combo()

    def _refresh_usb_diagnostics(self) -> None:
        diag = get_usb_hardware_diagnostics()
        connected = bool(diag.get("connected_now", False))
        present = list(diag.get("present_targets", []))
        ever_seen = bool(diag.get("ever_seen_oi1005", False))
        usb_port = str(diag.get("detected_usb_port", "") or "")
        win_q = bool(diag.get("win_queue_installed", False))
        win_q_name = str(diag.get("win_queue_name", "") or "Oi Vida OI-1005 (USB)")

        self._last_usb_present = connected

        if connected:
            dev_name = present[0].display_name if present else "Cabo USB • Mini Impressora"
            self.usb_state_badge.setText("Cabo USB Conectado Agora")
            self.usb_state_badge.setObjectName("StatusOkBadge")
            port_hint = f" (porta Windows {usb_port})" if usb_port else ""
            self.usb_cable_detail_lbl.setText(
                f"Detectada ao vivo: {dev_name}{port_hint}. Pronta para imprimir imediatamente pelo driver embutido!"
            )
        elif ever_seen:
            self.usb_state_badge.setText("Cabo USB Desconectado")
            self.usb_state_badge.setObjectName("StatusWarnBadge")
            port_hint = f" na porta {usb_port}" if usb_port else ""
            self.usb_cable_detail_lbl.setText(
                f"A Oi Vida OI-1005 já foi identificada neste notebook{port_hint}, mas o cabo USB está desconectado ou a impressora está desligada agora."
            )
        else:
            self.usb_state_badge.setText("Aguardando Cabo USB")
            self.usb_state_badge.setObjectName("StatusWarnBadge")
            self.usb_cable_detail_lbl.setText(
                "Ligue a mini impressora e conecte um cabo USB de dados na porta USB do notebook."
            )

        self.usb_state_badge.style().unpolish(self.usb_state_badge)
        self.usb_state_badge.style().polish(self.usb_state_badge)

        if win_q:
            port_hint = f" ({usb_port})" if usb_port else ""
            self.usb_win_queue_lbl.setText(
                f"Fila do Windows: INSTALADA — '{win_q_name}'{port_hint} já aparece em Configurações → Impressoras e Scanners."
            )
        else:
            self.usb_win_queue_lbl.setText(
                "Fila do Windows: Não instalada ainda (opcional — o Printaí Pro imprime direto sem ela, ou clique no botão abaixo para o Windows também reconhecer)."
            )

    def _refresh_bt_combo(self) -> None:
        bt_list = [t for t in discover_bluetooth_and_serial_printers() if t.kind == "bluetooth"]
        prev_id = self.bt_combo.currentData()
        self.bt_combo.clear()
        if not bt_list:
            self.bt_combo.addItem("Nenhuma mini impressora Bluetooth pareada encontrada", "")
            return
        sel_idx = 0
        for i, tgt in enumerate(bt_list):
            self.bt_combo.addItem(f"{tgt.display_name}  —  {tgt.address}", tgt.id)
            if tgt.id == prev_id or (self.printer.selected_target and tgt.id == self.printer.selected_target.id):
                sel_idx = i
        self.bt_combo.setCurrentIndex(sel_idx)

    def _poll_usb_live(self) -> None:
        """Atualiza em tempo real (0.4ms via SetupAPI, sem consultar Spooler à toa) ao plugar/desplugar USB."""
        now_present = any(t.priority < 50 for t in discover_direct_usb_printers())
        if self._last_usb_present is not None and now_present != self._last_usb_present:
            self._refresh_all(prefer_usb=now_present)
            if now_present:
                self._show_usb_feedback("Cabo USB detectado ao vivo! Impressora pronta para uso.", ok=True)
            else:
                self._show_usb_feedback("Cabo USB desconectado.", ok=False)

    def _connect_selected_from_list(self) -> None:
        cur = self.target_list.currentItem()
        if not cur:
            return
        tid = cur.data(Qt.ItemDataRole.UserRole)
        if tid:
            self.printer.select_target_by_id(tid)
            self._refresh_all(prefer_usb=False)

    def _detect_usb_now(self) -> None:
        self._refresh_all(prefer_usb=True)
        diag = get_usb_hardware_diagnostics()
        if diag.get("connected_now"):
            present = diag.get("present_targets", [])
            if present:
                self.printer.select_target_by_id(present[0].id)
                self._refresh_all(prefer_usb=False)
            self._show_usb_feedback(
                "Cabo USB detectado e selecionado! Você já pode clicar em 'Imprimir teste' acima.",
                ok=True,
            )
        else:
            self._show_usb_feedback(
                "Nenhuma mini impressora encontrada no USB neste instante. "
                "Confirme se ela está LIGADA (LED aceso) e se o cabo USB é de DADOS.",
                ok=False,
            )

    def _show_usb_feedback(self, text: str, ok: bool) -> None:
        self.usb_action_feedback.setText(text)
        self.usb_action_feedback.setObjectName("StatusOkBadge" if ok else "StatusWarnBadge")
        self.usb_action_feedback.style().unpolish(self.usb_action_feedback)
        self.usb_action_feedback.style().polish(self.usb_action_feedback)
        self.usb_action_feedback.setVisible(True)

    def _install_win_usb_driver(self) -> None:
        if self._busy_driver:
            return
        self._busy_driver = True
        self.btn_install_win_usb.setEnabled(False)
        self.btn_install_win_usb.setText("Instalando no Windows...")
        self._show_usb_feedback(
            "Confirme 'Sim' na janela de permissão do Windows (UAC) para registrar 'Oi Vida OI-1005 (USB)'...",
            ok=True,
        )

        def worker() -> None:
            ok, msg = install_windows_usb_queue_helper()
            self._signals.usb_driver_done.emit(ok, msg)

        threading.Thread(target=worker, daemon=True).start()

    def _on_usb_driver_done(self, ok: bool, msg: str) -> None:
        self._busy_driver = False
        self.btn_install_win_usb.setEnabled(True)
        self.btn_install_win_usb.setText("Instalar Driver USB no Windows (1 Clique)")
        self._show_usb_feedback(msg.replace("\n", " "), ok=ok)
        self._refresh_all(prefer_usb=False)
        if ok:
            QMessageBox.information(self, "Driver USB Registrado no Windows", msg)
        else:
            QMessageBox.warning(self, "Driver USB no Windows", msg)

    def _save_baudrate(self) -> None:
        val = self.baud_combo.currentData()
        if val:
            self.config.set("baudrate", int(val))

    def _select_bt_from_combo(self) -> None:
        tid = self.bt_combo.currentData()
        if not tid:
            QMessageBox.information(
                self,
                "Bluetooth",
                "Nenhuma impressora Bluetooth pareada encontrada. Clique em 'Abrir Bluetooth do Windows' para parear.",
            )
            return
        self.printer.discover_targets(prefer_usb_if_auto=False)
        self.printer.select_target_by_id(str(tid))
        self._refresh_all(prefer_usb=False)
        self.bt_probe_lbl.setText("Impressora Bluetooth selecionada como ativa!")
        self.bt_probe_lbl.setObjectName("StatusOkBadge")
        self.bt_probe_lbl.style().unpolish(self.bt_probe_lbl)
        self.bt_probe_lbl.style().polish(self.bt_probe_lbl)
        self.bt_probe_lbl.setVisible(True)

    def _probe_selected_bt(self) -> None:
        if self._busy_bt_probe:
            return
        tid = str(self.bt_combo.currentData() or "")
        if not tid.startswith("bt:"):
            QMessageBox.information(self, "Bluetooth", "Selecione ou pareie uma mini impressora Bluetooth primeiro.")
            return
        mac = tid[3:]
        self._busy_bt_probe = True
        self.btn_probe_bt.setEnabled(False)
        self.btn_probe_bt.setText("Testando sinal...")
        self.bt_probe_lbl.setText(f"Testando conexão Bluetooth com {mac}...")
        self.bt_probe_lbl.setObjectName("Badge")
        self.bt_probe_lbl.style().unpolish(self.bt_probe_lbl)
        self.bt_probe_lbl.style().polish(self.bt_probe_lbl)
        self.bt_probe_lbl.setVisible(True)

        def worker() -> None:
            ok, msg = probe_bluetooth_connection(mac)
            self._signals.bt_probe_done.emit(ok, msg)

        threading.Thread(target=worker, daemon=True).start()

    def _on_bt_probe_done(self, ok: bool, msg: str) -> None:
        self._busy_bt_probe = False
        self.btn_probe_bt.setEnabled(True)
        self.btn_probe_bt.setText("Testar sinal Bluetooth (sem gastar papel)")
        self.bt_probe_lbl.setText(msg)
        self.bt_probe_lbl.setObjectName("StatusOkBadge" if ok else "StatusErrBadge")
        self.bt_probe_lbl.style().unpolish(self.bt_probe_lbl)
        self.bt_probe_lbl.style().polish(self.bt_probe_lbl)
        self.bt_probe_lbl.setVisible(True)

    def _on_wifi_toggled(self, checked: bool) -> None:
        self.config.update({
            "wifi_enabled": bool(checked),
            "wifi_ip": self.wifi_ip_edit.text().strip(),
            "wifi_port": int(self.wifi_port_spin.value()),
        })
        self._refresh_all(prefer_usb=False)

    def _save_and_select_wifi(self) -> None:
        ip = self.wifi_ip_edit.text().strip()
        port = int(self.wifi_port_spin.value())
        enabled = self.chk_wifi_enabled.isChecked()
        if not enabled:
            self.chk_wifi_enabled.setChecked(True)
            enabled = True
        if not ip:
            QMessageBox.warning(self, "Wi-Fi", "Informe o endereço IP da impressora de rede.")
            return
        self.config.update({
            "wifi_enabled": enabled,
            "wifi_ip": ip,
            "wifi_port": port,
        })
        self.printer.discover_targets(prefer_usb_if_auto=False)
        self.printer.select_target_by_id(f"wifi:{ip}:{port}")
        self._refresh_all(prefer_usb=False)
        self.wifi_probe_lbl.setText(f"Impressora Wi-Fi {ip}:{port} salva e selecionada!")
        self.wifi_probe_lbl.setObjectName("StatusOkBadge")
        self.wifi_probe_lbl.style().unpolish(self.wifi_probe_lbl)
        self.wifi_probe_lbl.style().polish(self.wifi_probe_lbl)
        self.wifi_probe_lbl.setVisible(True)

    def _probe_wifi(self) -> None:
        if self._busy_wifi_probe:
            return
        ip = self.wifi_ip_edit.text().strip()
        port = int(self.wifi_port_spin.value())
        self._busy_wifi_probe = True
        self.btn_probe_wifi.setEnabled(False)
        self.btn_probe_wifi.setText("Testando IP...")
        self.wifi_probe_lbl.setText(f"Testando resposta em {ip}:{port}...")
        self.wifi_probe_lbl.setObjectName("Badge")
        self.wifi_probe_lbl.style().unpolish(self.wifi_probe_lbl)
        self.wifi_probe_lbl.style().polish(self.wifi_probe_lbl)
        self.wifi_probe_lbl.setVisible(True)

        def worker() -> None:
            ok, msg = probe_wifi_connection(ip, port)
            self._signals.wifi_probe_done.emit(ok, msg)

        threading.Thread(target=worker, daemon=True).start()

    def _on_wifi_probe_done(self, ok: bool, msg: str) -> None:
        self._busy_wifi_probe = False
        self.btn_probe_wifi.setEnabled(True)
        self.btn_probe_wifi.setText("Testar conexão IP (sem gastar papel)")
        self.wifi_probe_lbl.setText(msg)
        self.wifi_probe_lbl.setObjectName("StatusOkBadge" if ok else "StatusErrBadge")
        self.wifi_probe_lbl.style().unpolish(self.wifi_probe_lbl)
        self.wifi_probe_lbl.style().polish(self.wifi_probe_lbl)
        self.wifi_probe_lbl.setVisible(True)

    def _run_quick_test(self) -> None:
        if self.on_print_test:
            self.on_print_test()

    def _open_windows_uri(self, uri: str) -> None:
        try:
            os.startfile(uri)
        except Exception as exc:
            QMessageBox.warning(self, "Windows", f"Não foi possível abrir configurações do Windows: {exc}")
