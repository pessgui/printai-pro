import csv
import os
import sys
from pathlib import Path
from typing import Callable, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.config_manager import get_app_root
from core.usb_bluetooth_discovery import install_windows_usb_queue_helper
from core.windows_integration import (
    create_windows_shortcuts,
    is_context_menu_registered,
    register_windows_context_menu,
    unregister_windows_context_menu,
)
from ui.qt_theme import CollapsibleDrawer, verify_admin_pin_qt


class AdminPage(QWidget):
    """
    Painel de Administração, Histórico de Impressões e Configurações:
    - Métricas limpas em cards arredondados
    - Tabela nativa rápida do histórico (SQLite)
    - Menus retráteis para Logo do Estabelecimento, @pessgui, Windows, PIN e Calibração
    """

    def __init__(
        self,
        config_manager,
        db_manager,
        printer_engine,
        toast_cb,
        on_brand_changed: Callable[[], None],
        on_open_connections: Optional[Callable[[int], None]] = None,
    ) -> None:
        super().__init__()
        self.config = config_manager
        self.db = db_manager
        self.printer = printer_engine
        self.toast = toast_cb
        self.on_brand_changed = on_brand_changed
        self.on_open_connections = on_open_connections

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        host = QWidget()
        host.setObjectName("TransparentHost")
        lay = QVBoxLayout(host)
        lay.setContentsMargins(0, 0, 6, 0)
        lay.setSpacing(14)

        # 1. Cards de Acompanhamento
        metrics_row = QGridLayout()
        metrics_row.setSpacing(12)
        self.lbl_today = self._metric_card(metrics_row, 0, "Impressões hoje", "0")
        self.lbl_total = self._metric_card(metrics_row, 1, "Total de unidades", "0")
        self.lbl_meters = self._metric_card(metrics_row, 2, "Bobina utilizada", "0,00 m")
        self.lbl_top = self._metric_card(metrics_row, 3, "Produto destaque", "—")
        lay.addLayout(metrics_row)

        # 2. Histórico de Impressões
        hist_card = QFrame()
        hist_card.setObjectName("Card")
        h_lay = QVBoxLayout(hist_card)
        h_lay.setContentsMargins(18, 16, 18, 16)
        h_lay.setSpacing(10)

        h_top = QHBoxLayout()
        ht = QLabel("Histórico de impressões")
        ht.setObjectName("SectionTitle")
        h_top.addWidget(ht)
        h_top.addStretch()

        self.filter_combo = QComboBox()
        self.filter_combo.addItems(["Todos", "Concluído", "Cancelado", "Erro"])
        self.filter_combo.currentTextChanged.connect(lambda _v: self.refresh_data())
        h_top.addWidget(self.filter_combo)

        b_csv = QPushButton("Exportar CSV")
        b_csv.clicked.connect(self._export_csv)
        h_top.addWidget(b_csv)

        b_clr = QPushButton("Limpar")
        b_clr.clicked.connect(self._clear_history)
        h_top.addWidget(b_clr)
        h_lay.addLayout(h_top)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Data / Hora", "Tipo", "Descrição", "Qtd", "Status"])
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.setColumnWidth(0, 150)
        self.table.setColumnWidth(1, 135)
        self.table.setColumnWidth(3, 60)
        self.table.setColumnWidth(4, 100)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setMinimumHeight(200)
        h_lay.addWidget(self.table)
        lay.addWidget(hist_card)

        # 3. Logo do Estabelecimento & Autoria @pessgui
        d_brand = CollapsibleDrawer("Logo do estabelecimento e assinatura autoral (@pessgui)", initially_open=True)
        self._build_brand_drawer(d_brand.body_layout)
        lay.addWidget(d_brand)

        # 4. Conexões (USB, Bluetooth, Wi-Fi) & Integração com o Windows
        d_win = CollapsibleDrawer(
            "Conexões (Cabo USB, Bluetooth, Wi-Fi), Driver USB e Integração Windows",
            initially_open=True,
        )
        self._build_win_drawer(d_win.body_layout)
        lay.addWidget(d_win)

        # 5. PIN de Segurança
        d_pin = CollapsibleDrawer("Bloqueio por PIN de administrador", initially_open=False)
        self._build_pin_drawer(d_pin.body_layout)
        lay.addWidget(d_pin)

        # 6. Calibração Técnica ESC/POS e Avanço de Papel
        d_hw = CollapsibleDrawer(
            "Calibração técnica e espaço em branco para rasgar (7 mm padrão)",
            initially_open=False,
        )
        self._build_hw_drawer(d_hw.body_layout)
        lay.addWidget(d_hw)

        lay.addStretch()
        scroll.setWidget(host)
        outer.addWidget(scroll)
        self.refresh_data()

    def _metric_card(self, grid: QGridLayout, col: int, title: str, val: str) -> QLabel:
        c = QFrame()
        c.setObjectName("Card")
        v = QVBoxLayout(c)
        v.setContentsMargins(16, 14, 16, 14)
        v.setSpacing(4)
        t = QLabel(title)
        t.setObjectName("Muted")
        val_lbl = QLabel(val)
        val_lbl.setStyleSheet("font-size: 18px; font-weight: 700;")
        v.addWidget(t)
        v.addWidget(val_lbl)
        grid.addWidget(c, 0, col)
        return val_lbl

    def refresh_data(self) -> None:
        st = self.db.get_dashboard_stats()
        self.lbl_today.setText(f"{st['today_copies']} un. ({st['today_jobs']} jobs)")
        self.lbl_total.setText(f"{st['total_copies']}")
        self.lbl_meters.setText(f"{st['total_meters']:.2f} m".replace(".", ","))
        self.lbl_top.setText(st["top_product"][:22])
        if hasattr(self, "sp_end_feed_mm"):
            self.sp_end_feed_mm.setValue(int(round(float(self.config.get("end_feed_mm", 7.0)))))

        rows = self.db.list_history(limit=100, status_filter=self.filter_combo.currentText())
        self.table.setUpdatesEnabled(False)
        try:
            self.table.setRowCount(len(rows))
            for i, r in enumerate(rows):
                self.table.setItem(i, 0, QTableWidgetItem(r["created_at"]))
                self.table.setItem(i, 1, QTableWidgetItem(r["job_type"]))
                self.table.setItem(i, 2, QTableWidgetItem(r["title"]))
                self.table.setItem(i, 3, QTableWidgetItem(f"{r['copies']}x"))
                self.table.setItem(i, 4, QTableWidgetItem(r["status"]))
        finally:
            self.table.setUpdatesEnabled(True)

    def _export_csv(self) -> None:
        fp, _ = QFileDialog.getSaveFileName(self, "Exportar relatório", "", "CSV (*.csv)")
        if not fp:
            return
        try:
            rows = self.db.list_history(limit=5000)
            with open(fp, "w", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f, delimiter=";")
                w.writerow(["Data/Hora", "Tipo", "Título", "Cópias", "Status", "Conexão", "Altura(mm)"])
                for r in rows:
                    w.writerow([r["created_at"], r["job_type"], r["title"], r["copies"], r["status"], r["connection_info"], r["height_mm"]])
            self.toast("Relatório CSV exportado!", "success")
        except Exception as exc:
            QMessageBox.warning(self, "Erro ao exportar CSV", str(exc))

    def _clear_history(self) -> None:
        def go() -> None:
            if QMessageBox.question(self, "Limpar", "Apagar todo o histórico de impressões?") == QMessageBox.StandardButton.Yes:
                self.db.clear_history()
                self.refresh_data()

        verify_admin_pin_qt(self, self.config, go)

    def _build_brand_drawer(self, lay: QVBoxLayout) -> None:
        btns = QHBoxLayout()
        b_up = QPushButton("Enviar logo do estabelecimento")
        b_up.setObjectName("PrimaryBtn")
        b_up.clicked.connect(self._pick_biz_logo)
        b_rm = QPushButton("Remover logo do local")
        b_rm.clicked.connect(self._clear_biz_logo)
        b_me = QPushButton("Trocar minha logo (@pessgui)")
        b_me.clicked.connect(self._pick_author_logo)
        btns.addWidget(b_up)
        btns.addWidget(b_rm)
        btns.addStretch()
        btns.addWidget(b_me)
        lay.addLayout(btns)

        grid = QGridLayout()
        grid.addWidget(QLabel("Nome do estabelecimento:"), 0, 0)
        self.e_bname = QLineEdit(self.config.get("business_name", ""))
        grid.addWidget(self.e_bname, 0, 1)

        grid.addWidget(QLabel("CNPJ / CPF (opcional):"), 1, 0)
        self.e_bdoc = QLineEdit(self.config.get("business_doc", ""))
        grid.addWidget(self.e_bdoc, 1, 1)

        grid.addWidget(QLabel("Telefone / Contato:"), 2, 0)
        self.e_bphone = QLineEdit(self.config.get("business_phone", ""))
        grid.addWidget(self.e_bphone, 2, 1)
        lay.addLayout(grid)

        self.chk_author_foot = QCheckBox(
            "Imprimir rodapé discreto 'Sistema Printaí Pro • @pessgui' quando não houver logo do estabelecimento"
        )
        self.chk_author_foot.setChecked(bool(self.config.get("print_author_footer_when_no_logo", True)))
        lay.addWidget(self.chk_author_foot)

        b_save = QPushButton("Salvar dados do estabelecimento")
        b_save.setObjectName("PrimaryBtn")
        b_save.setMaximumWidth(260)
        b_save.clicked.connect(self._save_brand)
        lay.addWidget(b_save)

    def _pick_biz_logo(self) -> None:
        def go() -> None:
            fp, _ = QFileDialog.getOpenFileName(self, "Logo do estabelecimento", "", "Imagens (*.png *.jpg *.jpeg *.webp *.bmp)")
            if fp:
                self.config.import_logo(fp, kind="business")
                self.on_brand_changed()
                self.toast("Logo do estabelecimento salva!", "success")

        verify_admin_pin_qt(self, self.config, go)

    def _clear_biz_logo(self) -> None:
        def go() -> None:
            self.config.clear_business_logo()
            self.on_brand_changed()
            self.toast("Logo removida.", "info")

        verify_admin_pin_qt(self, self.config, go)

    def _pick_author_logo(self) -> None:
        def go() -> None:
            fp, _ = QFileDialog.getOpenFileName(self, "Sua logo (@pessgui)", "", "Imagens (*.png *.jpg *.jpeg *.webp *.bmp)")
            if fp:
                self.config.import_logo(fp, kind="author")
                self.on_brand_changed()
                self.toast("Sua logo autoral foi atualizada!", "success")

        verify_admin_pin_qt(self, self.config, go)

    def _save_brand(self) -> None:
        def go() -> None:
            self.config.update({
                "business_name": self.e_bname.text().strip(),
                "business_doc": self.e_bdoc.text().strip(),
                "business_phone": self.e_bphone.text().strip(),
                "print_author_footer_when_no_logo": self.chk_author_foot.isChecked(),
            })
            self.on_brand_changed()
            self.toast("Identidade salva com sucesso!", "success")

        verify_admin_pin_qt(self, self.config, go)

    def _build_win_drawer(self, lay: QVBoxLayout) -> None:
        conn_row = QHBoxLayout()
        b_center = QPushButton("Abrir Central de Conexões (USB, Bluetooth e Wi-Fi)")
        b_center.setObjectName("PrimaryBtn")
        b_center.setCursor(Qt.CursorShape.PointingHandCursor)
        b_center.clicked.connect(lambda: self._open_conn(0))
        conn_row.addWidget(b_center)

        b_usb_tab = QPushButton("Configurar Cabo USB e Driver Windows")
        b_usb_tab.setCursor(Qt.CursorShape.PointingHandCursor)
        b_usb_tab.clicked.connect(lambda: self._open_conn(1))
        conn_row.addWidget(b_usb_tab)
        conn_row.addStretch()
        lay.addLayout(conn_row)

        row = QHBoxLayout()
        b_on = QPushButton("Ativar no Botão Direito do Windows")
        b_on.clicked.connect(self._reg_ctx)
        b_off = QPushButton("Remover do Botão Direito")
        b_off.clicked.connect(self._unreg_ctx)
        b_lnk = QPushButton("Recriar Atalhos na Área de Trabalho")
        b_lnk.clicked.connect(self._make_lnk)
        row.addWidget(b_on)
        row.addWidget(b_off)
        row.addWidget(b_lnk)
        row.addStretch()
        lay.addLayout(row)

        st_txt = "Ativo no menu de contexto do Windows." if is_context_menu_registered() else "Não registrado."
        self.lbl_ctx_state = QLabel(st_txt)
        self.lbl_ctx_state.setObjectName("Muted")
        lay.addWidget(self.lbl_ctx_state)

    def _open_conn(self, tab_idx: int = 0) -> None:
        if self.on_open_connections:
            self.on_open_connections(tab_idx)
        else:
            ok, msg = install_windows_usb_queue_helper()
            QMessageBox.information(self, "Fila USB Windows", msg)

    def _reg_ctx(self) -> None:
        ok, msg = register_windows_context_menu()
        self.lbl_ctx_state.setText("Ativo no menu de contexto do Windows." if ok else msg)
        self.toast(msg, "success" if ok else "error")

    def _unreg_ctx(self) -> None:
        ok, msg = unregister_windows_context_menu()
        self.lbl_ctx_state.setText("Removido do menu de contexto.")
        self.toast(msg, "info" if ok else "error")

    def _make_lnk(self) -> None:
        target = Path(sys.executable) if getattr(sys, "frozen", False) else (get_app_root() / "Iniciar_Printai_Pro.bat")
        ok, msg = create_windows_shortcuts(target)
        self.toast(msg, "success" if ok else "error")

    def _install_usb_queue(self) -> None:
        ok, msg = install_windows_usb_queue_helper()
        QMessageBox.information(self, "Fila USB Windows", msg)

    def _build_pin_drawer(self, lay: QVBoxLayout) -> None:
        row = QHBoxLayout()
        self.pin_edit = QLineEdit()
        self.pin_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.pin_edit.setPlaceholderText("Novo PIN (mín. 3 dígitos)")
        self.pin_edit.setMaximumWidth(200)
        row.addWidget(self.pin_edit)

        b_set = QPushButton("Ativar / Alterar PIN")
        b_set.setObjectName("PrimaryBtn")
        b_set.clicked.connect(self._apply_pin)
        row.addWidget(b_set)

        b_off = QPushButton("Desativar PIN")
        b_off.clicked.connect(self._remove_pin)
        row.addWidget(b_off)
        row.addStretch()
        lay.addLayout(row)

    def _apply_pin(self) -> None:
        val = self.pin_edit.text().strip()
        if len(val) < 3:
            QMessageBox.warning(self, "PIN curto", "Informe ao menos 3 caracteres.")
            return

        def go() -> None:
            self.config.set_admin_pin(val, enabled=True)
            self.pin_edit.clear()
            self.toast("Bloqueio por PIN ativado!", "success")

        verify_admin_pin_qt(self, self.config, go)

    def _remove_pin(self) -> None:
        verify_admin_pin_qt(self, self.config, lambda: (self.config.disable_admin_pin(), self.toast("PIN desativado.", "info")))

    def _build_hw_drawer(self, lay: QVBoxLayout) -> None:
        r1 = QHBoxLayout()
        r1.addWidget(QLabel("Papel em branco ao finalizar (p/ rasgar):"))
        self.sp_end_feed_mm = QSpinBox()
        self.sp_end_feed_mm.setRange(0, 80)
        self.sp_end_feed_mm.setSingleStep(1)
        self.sp_end_feed_mm.setSuffix(" mm")
        self.sp_end_feed_mm.setValue(int(round(float(self.config.get("end_feed_mm", 7.0)))))
        r1.addWidget(self.sp_end_feed_mm)

        b_feed_now = QPushButton("Liberar papel agora")
        b_feed_now.setCursor(Qt.CursorShape.PointingHandCursor)
        b_feed_now.clicked.connect(
            lambda: self.printer.feed_paper_now(
                mm=float(self.sp_end_feed_mm.value()),
                on_complete=lambda ok, msg: self.toast(msg, "success" if ok else "error"),
            )
        )
        r1.addWidget(b_feed_now)

        hint_mm = QLabel("Padrão: 7 mm extra de papel branco no final de cada impressão")
        hint_mm.setObjectName("Hint")
        r1.addWidget(hint_mm)
        r1.addStretch()
        lay.addLayout(r1)

        r = QHBoxLayout()
        r.addWidget(QLabel("Largura útil (dots):"))
        self.sp_dots = QSpinBox()
        self.sp_dots.setRange(192, 640)
        self.sp_dots.setSingleStep(8)
        self.sp_dots.setValue(int(self.config.get("paper_width_dots", 384)))
        r.addWidget(self.sp_dots)

        r.addWidget(QLabel("Linhas base:"))
        self.sp_feed = QSpinBox()
        self.sp_feed.setRange(0, 15)
        self.sp_feed.setValue(int(self.config.get("feed_lines", 4)))
        r.addWidget(self.sp_feed)

        r.addWidget(QLabel("Pausa entre fatias (ms):"))
        self.sp_delay = QSpinBox()
        self.sp_delay.setRange(0, 300)
        self.sp_delay.setValue(int(self.config.get("slice_delay_ms", 20)))
        r.addWidget(self.sp_delay)

        b_sv = QPushButton("Salvar calibração")
        b_sv.setObjectName("PrimaryBtn")
        b_sv.clicked.connect(self._save_hw)
        r.addWidget(b_sv)

        b_dir = QPushButton("Abrir pasta config.json")
        b_dir.clicked.connect(lambda: os.startfile(str(self.config.data_dir)))
        r.addWidget(b_dir)
        r.addStretch()
        lay.addLayout(r)

    def _save_hw(self) -> None:
        def go() -> None:
            self.config.update({
                "paper_width_dots": (int(self.sp_dots.value()) // 8) * 8,
                "feed_lines": int(self.sp_feed.value()),
                "end_feed_mm": float(self.sp_end_feed_mm.value()),
                "slice_delay_ms": int(self.sp_delay.value()),
            })
            self.toast("Calibração e avanço de papel salvos!", "success")

        verify_admin_pin_qt(self, self.config, go)

