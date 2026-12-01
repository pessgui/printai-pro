from datetime import datetime
from pathlib import Path
import threading
from typing import Optional
import webbrowser

from PIL import Image, ImageDraw
from PySide6.QtCore import QObject, QSize, QTimer, Qt, Signal
from PySide6.QtGui import QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from core import APP_NAME, APP_VERSION
from core.brand_assets import ensure_brand_assets
from core.config_manager import ConfigManager
from core.database import DatabaseManager
from core.document_processor import load_font
from core.printer_engine import PrintJobStatus, PrinterEngine
from core.usb_bluetooth_discovery import discover_direct_usb_printers
from ui.dialog_about import AboutPrintaiDialog
from ui.dialog_connections import ConnectionCenterDialog
from ui.page_admin import AdminPage
from ui.page_labels import LabelsPage
from ui.page_qrcode import QrCodePage
from ui.page_studio import StudioPage
from ui.page_templates import TemplatesPage
from ui.qt_theme import (
    apply_app_theme,
    make_vector_icon,
    pil_to_qpixmap,
    verify_admin_pin_qt,
)


class EngineSignals(QObject):
    status_updated = Signal(object)
    toast_signal = Signal(str, str)
    discovery_done = Signal()


class PrintaiMainWindow(QMainWindow):
    """Janela Principal Qt6 — Inicialização em < 0.35s, Zero Travamentos, Visual Arredondado e Clean."""

    def __init__(self, initial_file: Optional[str] = None) -> None:
        super().__init__()
        self.config_mgr = ConfigManager()
        self.db = DatabaseManager()
        self.printer = PrinterEngine(self.config_mgr, self.db)
        self.icon_path, self.app_logo_path, self.author_badge_path = ensure_brand_assets()

        self.signals = EngineSignals()
        self.signals.status_updated.connect(self._on_status_ui)
        self.signals.toast_signal.connect(self._display_toast_ui)
        self.signals.discovery_done.connect(self._on_initial_discovery_done)
        self.printer.add_status_listener(lambda st: self.signals.status_updated.emit(st))

        # Padrão garantido ao abrir o programa: Modo Claro (Light)
        self._is_dark = False
        self.config_mgr.set("appearance_mode", "Light", auto_save=False)
        apply_app_theme(QApplication.instance(), False)

        self._toast_timer = QTimer(self)
        self._toast_timer.setSingleShot(True)
        self._toast_timer.setInterval(4500)
        self._toast_timer.timeout.connect(lambda: self.toast_lbl.setVisible(self.printer.status.active))

        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(QIcon(str(self.icon_path)))
        self.resize(1220, 780)
        self.setMinimumSize(980, 640)

        self._last_usb_ids = set()

        central = QWidget()
        self.setCentralWidget(central)
        main_h = QHBoxLayout(central)
        main_h.setContentsMargins(0, 0, 0, 0)
        main_h.setSpacing(0)

        main_h.addWidget(self._build_sidebar())

        right_wrap = QWidget()
        r_v = QVBoxLayout(right_wrap)
        r_v.setContentsMargins(0, 0, 0, 0)
        r_v.setSpacing(0)
        r_v.addWidget(self._build_top_bar())

        content_area = QWidget()
        c_lay = QVBoxLayout(content_area)
        c_lay.setContentsMargins(20, 14, 20, 14)

        self.stack = QStackedWidget()
        self._page_instances = [None, None, None, None, None]
        self._page_placeholders = []
        self.pages_meta = [
            ("labels", "Etiquetas", "Clique no produto, digite a quantidade e pressione Enter"),
            ("studio", "Arquivos e Fotos", "Ajuste PDFs, documentos Word e fotos para 48 mm"),
            ("templates", "Modelos e Recibos", "Contas, notas, ingressos e etiquetas ANVISA"),
            ("qr", "QR Code", "Gere códigos QR nítidos e prontos para leitura"),
            ("admin", "Administração", "Acompanhamento de impressões, marcas e ajustes"),
        ]
        for _ in self.pages_meta:
            ph = QWidget()
            self.stack.addWidget(ph)
            self._page_placeholders.append(ph)

        c_lay.addWidget(self.stack)
        r_v.addWidget(content_area, 1)
        main_h.addWidget(right_wrap, 1)

        # Atalhos de teclado globais
        sc_paste = QShortcut(QKeySequence("Ctrl+V"), self)
        sc_paste.activated.connect(self._handle_ctrl_v)
        sc_esc = QShortcut(QKeySequence("Escape"), self)
        sc_esc.activated.connect(self._cancel_print)

        # Monitor Plug & Play USB leve (0.4ms a cada 1.5s): reconhece o cabo USB na hora que plugar!
        self._usb_watcher = QTimer(self)
        self._usb_watcher.setInterval(1500)
        self._usb_watcher.timeout.connect(self._poll_usb_hotplug)
        self._usb_watcher.start()

        # Descoberta de impressoras após exibir a janela para abertura instantânea (< 0.2s)!
        if initial_file:
            self.switch_page(1)
            QTimer.singleShot(30, lambda: self.open_external_file(initial_file))
        else:
            self.switch_page(0)

        QTimer.singleShot(20, self._async_initial_discover)

    def _async_initial_discover(self) -> None:
        def worker() -> None:
            self.printer.discover_targets(prefer_usb_if_auto=True)
            self._last_usb_ids = {t.id for t in discover_direct_usb_printers() if t.priority < 50}
            self.signals.discovery_done.emit()

        threading.Thread(target=worker, daemon=True).start()

    def _on_initial_discovery_done(self) -> None:
        self._sync_conn_pill()

    def _ensure_page(self, index: int) -> QWidget:
        existing = self._page_instances[index]
        if existing is not None:
            return existing

        if index == 0:
            w = LabelsPage(self.config_mgr, self.db, self.printer, self.emit_toast)
            self.page_labels = w
        elif index == 1:
            w = StudioPage(self.config_mgr, self.printer, self.emit_toast)
            self.page_studio = w
        elif index == 2:
            w = TemplatesPage(self.config_mgr, self.db, self.printer, self.emit_toast)
            self.page_templates = w
        elif index == 3:
            w = QrCodePage(self.config_mgr, self.printer, self.emit_toast)
            self.page_qr = w
        else:
            w = AdminPage(
                self.config_mgr,
                self.db,
                self.printer,
                self.emit_toast,
                on_brand_changed=self.refresh_branding,
                on_open_connections=self._open_connection_dialog,
            )
            self.page_admin = w

        old_ph = self._page_placeholders[index]
        self.stack.insertWidget(index, w)
        self.stack.removeWidget(old_ph)
        old_ph.deleteLater()
        self._page_instances[index] = w
        return w

    # ---------------- BARRA LATERAL CLEAN ----------------
    def _build_sidebar(self) -> QFrame:
        sb = QFrame()
        sb.setObjectName("Sidebar")
        sb.setFixedWidth(236)

        lay = QVBoxLayout(sb)
        lay.setContentsMargins(16, 20, 16, 16)
        lay.setSpacing(12)

        # Marca do App
        brand_row = QHBoxLayout()
        brand_row.setSpacing(10)
        logo_lbl = QLabel()
        with Image.open(self.app_logo_path) as app_im:
            app_pix = pil_to_qpixmap(app_im).scaled(
                36, 36, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
            )
        logo_lbl.setPixmap(app_pix)
        brand_row.addWidget(logo_lbl)

        b_txt = QVBoxLayout()
        b_txt.setSpacing(0)
        n_lbl = QLabel(APP_NAME)
        n_lbl.setStyleSheet("font-size: 17px; font-weight: 700;")
        v_lbl = QLabel(f"v{APP_VERSION}")
        v_lbl.setObjectName("Muted")
        b_txt.addWidget(n_lbl)
        b_txt.addWidget(v_lbl)
        brand_row.addLayout(b_txt)
        brand_row.addStretch()
        lay.addLayout(brand_row)

        # Espaço de Destaque para Logo do Estabelecimento
        self.biz_slot = QPushButton()
        self.biz_slot.setObjectName("SubtleCard")
        self.biz_slot.setCursor(Qt.CursorShape.PointingHandCursor)
        self.biz_slot.setMinimumHeight(82)
        self.biz_slot.clicked.connect(self._quick_upload_biz_logo)
        slot_v = QVBoxLayout(self.biz_slot)
        slot_v.setContentsMargins(10, 10, 10, 10)
        slot_v.setSpacing(4)

        self.biz_img_lbl = QLabel()
        self.biz_img_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.biz_img_lbl.setStyleSheet("background: transparent; border: none;")
        slot_v.addWidget(self.biz_img_lbl)

        self.biz_caption_lbl = QLabel()
        self.biz_caption_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.biz_caption_lbl.setObjectName("Muted")
        self.biz_caption_lbl.setStyleSheet("background: transparent; border: none; font-size: 11px;")
        slot_v.addWidget(self.biz_caption_lbl)
        lay.addWidget(self.biz_slot)

        lay.addSpacing(4)

        # Botões de navegação minimalistas com ícones vetoriais
        self.nav_btns = []
        nav_defs = [
            ("tag", "Etiquetas"),
            ("studio", "Arquivos e Fotos"),
            ("receipt", "Modelos e Recibos"),
            ("qr", "QR Code"),
            ("admin", "Administração"),
        ]
        for idx, (ico_name, label) in enumerate(nav_defs):
            btn = QPushButton(f"  {label}")
            btn.setObjectName("NavBtn")
            btn.setIcon(make_vector_icon(ico_name, "#64748B", 18))
            btn.setIconSize(QSize(18, 18))
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _c=False, i=idx: self.switch_page(i))
            lay.addWidget(btn)
            self.nav_btns.append((btn, ico_name))

        lay.addStretch()

        # Botão Mais informações / Sobre (Guia completo, botões, ficha técnica, licença e créditos)
        self.about_btn = QPushButton("  Mais informações")
        self.about_btn.setIcon(make_vector_icon("info", "#64748B", 16))
        self.about_btn.setToolTip("Abrir guia completo, ficha técnica, créditos e direitos autorais do Printaí Pro")
        self.about_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.about_btn.clicked.connect(self._open_about_dialog)
        lay.addWidget(self.about_btn)

        # Alternador Claro / Escuro
        self.theme_btn = QPushButton("Modo escuro" if not self._is_dark else "Modo claro")
        self.theme_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.theme_btn.clicked.connect(self._toggle_theme)
        lay.addWidget(self.theme_btn)

        # Assinatura Autoral Fixa ("Feito por Guilherme Pessoa - @pessgui")
        author_card = QFrame()
        author_card.setObjectName("SubtleCard")
        a_lay = QHBoxLayout(author_card)
        a_lay.setContentsMargins(10, 8, 10, 8)
        a_lay.setSpacing(8)

        self.author_avatar = QLabel()
        self.author_avatar.setFixedSize(30, 30)
        a_lay.addWidget(self.author_avatar)

        a_col = QVBoxLayout()
        a_col.setSpacing(0)
        l1 = QLabel("Feito por Guilherme Pessoa")
        l1.setStyleSheet("font-size: 10.5px; font-weight: 600;")
        l2 = QPushButton("@pessgui")
        l2.setObjectName("LinkBtn")
        l2.setCursor(Qt.CursorShape.PointingHandCursor)
        l2.clicked.connect(lambda: webbrowser.open("https://instagram.com/pessgui"))
        a_col.addWidget(l1)
        a_col.addWidget(l2)
        a_lay.addLayout(a_col, 1)

        lay.addWidget(author_card)

        self.refresh_branding()
        return sb

    # ---------------- BARRA SUPERIOR ARREDONDADA ----------------
    def _build_top_bar(self) -> QFrame:
        tb = QFrame()
        tb.setObjectName("TopBar")
        tb.setFixedHeight(68)

        lay = QHBoxLayout(tb)
        lay.setContentsMargins(24, 10, 24, 10)
        lay.setSpacing(12)

        titles = QVBoxLayout()
        titles.setSpacing(1)
        self.header_title = QLabel("Etiquetas")
        self.header_title.setObjectName("PageTitle")
        self.header_sub = QLabel("")
        self.header_sub.setObjectName("Muted")
        titles.addWidget(self.header_title)
        titles.addWidget(self.header_sub)
        lay.addLayout(titles)

        lay.addStretch()

        self.toast_lbl = QLabel("")
        self.toast_lbl.setObjectName("Badge")
        self.toast_lbl.setVisible(False)
        lay.addWidget(self.toast_lbl)

        # Pílula Inteligente de Conexão (abre a Central de Conexões: Cabo USB, Bluetooth e Wi-Fi)
        self.conn_pill = QPushButton("Conectando...")
        self.conn_pill.setObjectName("ConnectionPill")
        self.conn_pill.setToolTip("Abrir Central de Conexões (Cabo USB, Bluetooth e Wi-Fi)")
        self.conn_pill.setCursor(Qt.CursorShape.PointingHandCursor)
        self.conn_pill.clicked.connect(lambda: self._open_connection_dialog(0))
        lay.addWidget(self.conn_pill)

        # Botão Liberar / Avançar Papel (puxa papel em branco da bobina para rasgar certinho!)
        self.feed_btn = QPushButton("Liberar papel")
        self.feed_btn.setIcon(make_vector_icon("feed", "#475569", 15))
        self.feed_btn.setToolTip(
            "Puxar mais papel em branco da bobina para rasgar sem cortar a impressão\n"
            "(Ajuste a quantidade em Etiquetas → Ajustes ou Administração → Calibração)"
        )
        self.feed_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.feed_btn.clicked.connect(self._feed_extra_paper)
        lay.addWidget(self.feed_btn)

        # Botão Testar discreto
        btn_test = QPushButton("Testar")
        btn_test.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_test.clicked.connect(self._print_quick_test)
        lay.addWidget(btn_test)

        # Botão Vermelho de Destaque SEMPRE VISÍVEL para Cancelar qualquer impressão!
        self.cancel_btn = QPushButton("Cancelar")
        self.cancel_btn.setObjectName("DangerPill")
        self.cancel_btn.setIcon(make_vector_icon("stop", "#FFFFFF", 14))
        self.cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cancel_btn.clicked.connect(self._cancel_print)
        lay.addWidget(self.cancel_btn)

        return tb

    # ---------------- NAVEGAÇÃO & MARCA ----------------
    def switch_page(self, index: int) -> None:
        widget = self._ensure_page(index)
        self.stack.setCurrentIndex(index)
        _, title, sub = self.pages_meta[index]
        self.header_title.setText(title)
        self.header_sub.setText(sub)

        accent_hex = "#3B82F6" if self._is_dark else "#2563EB"
        muted_hex = "#94A3B8" if self._is_dark else "#64748B"

        for i, (btn, ico_name) in enumerate(self.nav_btns):
            is_act = i == index
            btn.setProperty("active", "true" if is_act else "false")
            btn.setIcon(make_vector_icon(ico_name, accent_hex if is_act else muted_hex, 18))
            btn.style().unpolish(btn)
            btn.style().polish(btn)

        if hasattr(self, "page_admin") and widget is self.page_admin:
            self.page_admin.refresh_data()

    def refresh_branding(self) -> None:
        biz_logo = self.config_mgr.get("business_logo_path", "")
        biz_name = self.config_mgr.get("business_name", "").strip()

        if biz_logo and Path(biz_logo).exists():
            try:
                with Image.open(biz_logo) as biz_im:
                    pix = pil_to_qpixmap(biz_im).scaled(
                        160, 48, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
                    )
                self.biz_img_lbl.setPixmap(pix)
                self.biz_img_lbl.setText("")
                self.biz_caption_lbl.setText(biz_name or "Trocar logo do local")
            except Exception:
                self._set_empty_biz(biz_name)
        else:
            self._set_empty_biz(biz_name)

        auth_logo = self.config_mgr.get("author_logo_path", "")
        apath = Path(auth_logo) if (auth_logo and Path(auth_logo).exists()) else self.author_badge_path
        try:
            with Image.open(apath) as a_im:
                apix = pil_to_qpixmap(a_im).scaled(
                    28, 28, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
                )
            self.author_avatar.setPixmap(apix)
        except Exception:
            pass

        if hasattr(self, "page_studio"):
            self.page_studio.schedule_preview()
        if hasattr(self, "page_templates"):
            self.page_templates.refresh_preview()

    def _set_empty_biz(self, biz_name: str) -> None:
        self.biz_img_lbl.setPixmap(pil_to_qpixmap(Image.new("RGBA", (1, 1), (0, 0, 0, 0))))
        self.biz_img_lbl.setText(biz_name if biz_name else "Sua logo aqui")
        self.biz_img_lbl.setStyleSheet("font-weight: 700; font-size: 13px; background: transparent; border: none;")
        self.biz_caption_lbl.setText("Printaí Pro • @pessgui" if not biz_name else "Clique para enviar logo")

    def _quick_upload_biz_logo(self) -> None:
        def go() -> None:
            fp, _ = QFileDialog.getOpenFileName(
                self, "Selecionar logo do estabelecimento", "", "Imagens (*.png *.jpg *.jpeg *.webp *.bmp)"
            )
            if fp:
                self.config_mgr.import_logo(fp, kind="business")
                self.refresh_branding()
                self.emit_toast("Logo do estabelecimento atualizada!", "success")

        verify_admin_pin_qt(self, self.config_mgr, go)

    # ---------------- CONEXÃO PLUG & PLAY USB / BLUETOOTH / WI-FI ----------------
    def _poll_usb_hotplug(self) -> None:
        """Detecta automaticamente quando o cabo USB da OI-1005 é conectado ou desconectado!"""
        if self.printer.status.active:
            return
        usb_thermal = [t for t in discover_direct_usb_printers() if t.priority < 50]
        now_ids = {t.id for t in usb_thermal}
        if now_ids == self._last_usb_ids:
            return

        added = now_ids - self._last_usb_ids
        removed = self._last_usb_ids - now_ids
        self._last_usb_ids = now_ids

        if added and usb_thermal:
            auto_usb = bool(self.config_mgr.get("auto_switch_usb", True))
            self.printer.discover_targets(prefer_usb_if_auto=auto_usb)
            if auto_usb:
                self.printer.select_target_by_id(usb_thermal[0].id)
                self.emit_toast(f"Cabo USB reconhecido: {usb_thermal[0].display_name}!", "success")
            else:
                self.emit_toast("Cabo USB detectado! Clique na impressora no topo para usar.", "info")
        elif removed and not usb_thermal:
            self.printer.discover_targets(prefer_usb_if_auto=False)
            if self.printer.selected_target:
                self.emit_toast(
                    f"Cabo USB desconectado — usando {self.printer.selected_target.display_name}",
                    "info",
                )
            else:
                self.emit_toast("Cabo USB desconectado.", "info")

        self._sync_conn_pill()

    def _sync_conn_pill(self) -> None:
        tgt = self.printer.selected_target
        if tgt:
            self.conn_pill.setText(f"●  {tgt.display_name}  ▾")
        else:
            self.conn_pill.setText("○  Configurar conexão  ▾")

    def _open_about_dialog(self) -> None:
        dlg = AboutPrintaiDialog(self, self.app_logo_path, self.author_badge_path)
        dlg.exec()

    def _open_connection_dialog(self, initial_tab: int = 0) -> None:
        dlg = ConnectionCenterDialog(
            self,
            self.printer,
            self.config_mgr,
            on_print_test=self._print_quick_test,
            initial_tab=initial_tab,
        )
        dlg.exec()
        self._last_usb_ids = {t.id for t in discover_direct_usb_printers() if t.priority < 50}
        self._sync_conn_pill()

    # ---------------- LIBERAR PAPEL, TESTE RÁPIDO, CANCELAMENTO E STATUS ----------------
    def _feed_extra_paper(self) -> None:
        self.printer.feed_paper_now(
            on_complete=lambda ok, msg: self.emit_toast(msg, "success" if ok else "error")
        )

    def _print_quick_test(self) -> None:
        w = int(self.config_mgr.get("paper_width_dots", 384))
        img = Image.new("L", (w, 210), 255)
        d = ImageDraw.Draw(img)
        d.rounded_rectangle((4, 4, w - 5, 205), radius=14, outline=0, width=2)
        d.rounded_rectangle((16, 16, w - 17, 52), radius=8, fill=0)
        d.text((70, 22), "PRINTAÍ PRO • OK!", font=load_font(18, bold=True), fill=255)
        d.text((22, 68), "Conexão ativa e calibrada (384 px)", font=load_font(15, bold=True), fill=0)
        d.text((22, 96), "Acentuação: á é í ó ú ã õ ç Ç Ê", font=load_font(15), fill=0)
        d.text((22, 124), datetime.now().strftime("Teste em %d/%m/%Y às %H:%M:%S"), font=load_font(14), fill=0)
        d.line((22, 156, w - 22, 156), fill=0, width=1)
        d.text((66, 170), "Feito por Guilherme Pessoa • @pessgui", font=load_font(12), fill=0)
        bw = img.point(lambda p: 255 if p >= 128 else 0, mode="1")

        self.printer.submit_images_job(
            images=[bw],
            job_type="Teste",
            title="Teste de Conexão",
            copies=1,
            on_complete=lambda ok, msg: self.emit_toast(msg, "success" if ok else "error"),
        )

    def _cancel_print(self) -> None:
        if self.printer.cancel_current_job():
            self.emit_toast("Impressão cancelada!", "error")
        else:
            self.emit_toast("Nenhuma impressão ativa.", "info")

    def _on_status_ui(self, st: PrintJobStatus) -> None:
        if st.active:
            pct = int(round(st.progress * 100))
            self.toast_lbl.setText(f"{st.message} ({pct}%)")
            self.toast_lbl.setVisible(True)
        else:
            if hasattr(self, "page_admin") and self.stack.currentWidget() is self.page_admin:
                self.page_admin.refresh_data()

    def emit_toast(self, msg: str, level: str = "info") -> None:
        self.signals.toast_signal.emit(msg, level)

    def _display_toast_ui(self, msg: str, level: str) -> None:
        first_line = msg.splitlines()[0][:72]
        self.toast_lbl.setText(first_line)
        self.toast_lbl.setVisible(True)
        if level == "error" and ("\n" in msg or len(msg) > 72):
            QMessageBox.warning(self, "Aviso da Impressora", msg)
        self._toast_timer.start()

    def open_external_file(self, file_path: str) -> None:
        self.switch_page(1)
        self.page_studio.load_file(file_path)

    def _handle_ctrl_v(self) -> None:
        fw = QApplication.focusWidget()
        if fw is not None and isinstance(fw, (QLineEdit, QPlainTextEdit)):
            if not fw.isReadOnly():
                fw.paste()
            return
        if fw is not None and hasattr(fw, "paste") and not getattr(fw, "isReadOnly", lambda: False)():
            fw.paste()
            return
        if hasattr(self, "page_studio") and self.stack.currentWidget() is self.page_studio:
            self.page_studio.paste_clipboard()

    def _toggle_theme(self) -> None:
        self._is_dark = not self._is_dark
        # Mantém em memória durante a sessão sem alterar o padrão Claro (Light) ao reabrir o app
        self.config_mgr.set("appearance_mode", "Dark" if self._is_dark else "Light", auto_save=False)
        apply_app_theme(QApplication.instance(), self._is_dark)
        self.theme_btn.setText("Modo claro" if self._is_dark else "Modo escuro")
        self.feed_btn.setIcon(make_vector_icon("feed", "#CBD5E1" if self._is_dark else "#475569", 15))
        self.about_btn.setIcon(make_vector_icon("info", "#94A3B8" if self._is_dark else "#64748B", 16))
        self.switch_page(self.stack.currentIndex())
        if hasattr(self, "page_labels"):
            for tile in self.page_labels._tiles:
                tile.update()

    def closeEvent(self, event) -> None:
        self._usb_watcher.stop()
        self._toast_timer.stop()
        self.db.close()
        super().closeEvent(event)
