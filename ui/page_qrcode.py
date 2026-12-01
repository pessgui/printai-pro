from PIL import Image, ImageDraw
from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from core.document_processor import generate_qr_image, load_font, wrap_text_pixels
from core.label_renderer import render_cut_line
from ui.qt_theme import ThermalRollPreview, make_vector_icon


class QrCodePage(QWidget):
    """Gerador minimalista e rápido de QR Codes 100% funcionais."""

    def __init__(self, config_manager, printer_engine, toast_cb) -> None:
        super().__init__()
        self.config = config_manager
        self.printer = printer_engine
        self.toast = toast_cb

        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(40)
        self._debounce.timeout.connect(self.refresh_preview)

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(16)

        card = QFrame()
        card.setObjectName("Card")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(22, 22, 22, 22)
        lay.setSpacing(12)

        t = QLabel("Gerador de QR Code")
        t.setObjectName("SectionTitle")
        lay.addWidget(t)

        lay.addWidget(QLabel("Título superior (opcional)"))
        self.top_edit = QLineEdit("ESCANEIE O QR CODE")
        self.top_edit.textChanged.connect(lambda _v: self._debounce.start())
        lay.addWidget(self.top_edit)

        lay.addWidget(QLabel("Link, texto ou código Pix Copia e Cola"))
        self.content_edit = QPlainTextEdit("https://instagram.com/pessgui")
        self.content_edit.setFixedHeight(96)
        self.content_edit.textChanged.connect(lambda: self._debounce.start())
        lay.addWidget(self.content_edit)

        lay.addWidget(QLabel("Legenda inferior (opcional)"))
        self.bot_edit = QLineEdit("Aponte a câmera do celular")
        self.bot_edit.textChanged.connect(lambda _v: self._debounce.start())
        lay.addWidget(self.bot_edit)

        sz_row = QHBoxLayout()
        self.sz_lbl = QLabel("Tamanho do código: 7")
        sz_row.addWidget(self.sz_lbl)
        self.sz_slider = QSlider(Qt.Orientation.Horizontal)
        self.sz_slider.setRange(4, 11)
        self.sz_slider.setValue(7)
        self.sz_slider.valueChanged.connect(
            lambda v: (self.sz_lbl.setText(f"Tamanho do código: {v}"), self._debounce.start())
        )
        sz_row.addWidget(self.sz_slider, 1)
        lay.addLayout(sz_row)

        self.chk_border = QCheckBox("Adicionar moldura arredondada")
        self.chk_border.setChecked(True)
        self.chk_border.toggled.connect(lambda _v: self._debounce.start())
        lay.addWidget(self.chk_border)
        lay.addStretch()

        right = QVBoxLayout()
        right.setSpacing(12)
        self.preview = ThermalRollPreview("Pré-visualização do QR Code")
        self.preview.setMinimumWidth(360)
        right.addWidget(self.preview, 1)

        act = QFrame()
        act.setObjectName("Card")
        a_lay = QHBoxLayout(act)
        a_lay.setContentsMargins(16, 12, 16, 12)
        a_lay.addWidget(QLabel("Cópias:"))
        self.copies_spin = QSpinBox()
        self.copies_spin.setRange(1, 200)
        self.copies_spin.setValue(1)
        a_lay.addWidget(self.copies_spin)

        btn = QPushButton("Imprimir QR Code")
        btn.setObjectName("PrimaryBtn")
        btn.setIcon(make_vector_icon("printer", "#FFFFFF", 18))
        btn.setMinimumHeight(42)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.clicked.connect(self._print_qr)
        a_lay.addWidget(btn, 1)
        right.addWidget(act)

        root.addWidget(card, 5)
        root.addLayout(right, 4)
        self.refresh_preview()

    def _build_img(self) -> Image.Image:
        w = max(240, (int(self.config.get("paper_width_dots", 384)) // 8) * 8)
        pad = 14
        usable = w - pad * 2
        top_t = self.top_edit.text().strip()
        data = self.content_edit.toPlainText().strip() or "https://instagram.com/pessgui"
        bot_t = self.bot_edit.text().strip()

        f_top = load_font(20, bold=True)
        f_bot = load_font(15, bold=False)
        f_tiny = load_font(11, bold=False)

        scratch = ImageDraw.Draw(Image.new("L", (w, 30), 255))
        top_lines = wrap_text_pixels(scratch, top_t.upper(), f_top, usable) if top_t else []
        bot_lines = wrap_text_pixels(scratch, bot_t, f_bot, usable) if bot_t else []

        qr = generate_qr_image(data, box_size=int(self.sz_slider.value()), border=2)
        if qr.width > usable - 16:
            qr = qr.resize((usable - 16, usable - 16), Image.Resampling.NEAREST)

        has_logo = bool(self.config.get("business_logo_path", "").strip())
        show_author = (not has_logo) and bool(self.config.get("print_author_footer_when_no_logo", True))

        th = (len(top_lines) * 26 + 6) if top_lines else 0
        bh = (len(bot_lines) * 21 + 6) if bot_t else 0
        ah = 18 if show_author else 0
        total_h = pad + th + qr.height + 10 + bh + ah + pad

        canvas = Image.new("L", (w, total_h), 255)
        d = ImageDraw.Draw(canvas)
        if self.chk_border.isChecked():
            d.rounded_rectangle((3, 3, w - 4, total_h - 4), radius=14, outline=0, width=2)

        y = pad
        for ln in top_lines:
            bb = d.textbbox((0, 0), ln, font=f_top)
            d.text(((w - (bb[2] - bb[0])) // 2, y), ln, font=f_top, fill=0)
            y += 26
        if top_lines:
            y += 4

        canvas.paste(qr, ((w - qr.width) // 2, y))
        y += qr.height + 8

        for ln in bot_lines:
            bb = d.textbbox((0, 0), ln, font=f_bot)
            d.text(((w - (bb[2] - bb[0])) // 2, y), ln, font=f_bot, fill=0)
            y += 21

        if show_author:
            note = "Sistema Printaí Pro • @pessgui"
            bb = d.textbbox((0, 0), note, font=f_tiny)
            d.text(((w - (bb[2] - bb[0])) // 2, total_h - pad - 13), note, font=f_tiny, fill=0)

        return canvas.point(lambda p: 255 if p >= 128 else 0, mode="1")

    def refresh_preview(self) -> None:
        self.preview.set_pil_image(self._build_img(), preview_width=295)

    def _print_qr(self) -> None:
        qty = int(self.copies_spin.value())
        img = self._build_img()
        cut = render_cut_line(int(self.config.get("paper_width_dots", 384)))
        self.printer.submit_images_job(
            images=[img],
            job_type="QR Code",
            title=self.top_edit.text().strip() or "QR Code",
            copies=qty,
            is_adhesive_batch=(qty > 1),
            cut_line_image=cut,
            on_complete=lambda ok, msg: self.toast(msg, "success" if ok else "error"),
        )

