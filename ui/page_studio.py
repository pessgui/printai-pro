from pathlib import Path
from typing import Dict, List, Optional

from PIL import Image, ImageDraw, ImageOps
from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from core.document_processor import (
    DocumentProcessor,
    SUPPORTED_ALL_EXTS,
    StudioSettings,
    load_font,
    prepare_studio_source,
)
from ui.qt_theme import CollapsibleDrawer, ThermalRollPreview, make_vector_icon


class StudioPage(QWidget):
    """
    Estúdio Visual estilo Mini-Canva (PDF, DOCX, Fotos e Ctrl+V / Arrastar e Soltar):
    - Debounce de 40ms nos controles deslizantes: fluidez de 60 FPS sem travar a tela!
    - Menus retráteis arredondados mantêm a tela super limpa.
    """

    def __init__(self, config_manager, printer_engine, toast_cb) -> None:
        super().__init__()
        self.config = config_manager
        self.printer = printer_engine
        self.toast = toast_cb

        self.setAcceptDrops(True)
        self.current_file: Optional[Path] = None
        self.raw_pages: List[Image.Image] = []
        self._pdf_path: Optional[Path] = None
        self._pdf_page_count: int = 0
        self._pdf_cache: Dict[int, Image.Image] = {}
        self.page_idx: int = 0
        self.rotation_deg: int = 0

        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(40)
        self._debounce.timeout.connect(self._render_preview_now)

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(16)

        # --- COLUNA ESQUERDA: BARRA DE ARQUIVO + CONTROLES RETRÁTEIS ---
        left_col = QVBoxLayout()
        left_col.setSpacing(12)

        file_card = QFrame()
        file_card.setObjectName("Card")
        f_lay = QHBoxLayout(file_card)
        f_lay.setContentsMargins(16, 12, 16, 12)
        f_lay.setSpacing(10)

        btn_open = QPushButton("Abrir arquivo")
        btn_open.setObjectName("PrimaryBtn")
        btn_open.setIcon(make_vector_icon("folder", "#FFFFFF", 16))
        btn_open.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_open.clicked.connect(self.open_file_dialog)
        f_lay.addWidget(btn_open)

        btn_paste = QPushButton("Colar (Ctrl+V)")
        btn_paste.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_paste.clicked.connect(self.paste_clipboard)
        f_lay.addWidget(btn_paste)

        self.file_lbl = QLabel("Arraste PDF, DOCX ou foto aqui")
        self.file_lbl.setObjectName("Muted")
        f_lay.addWidget(self.file_lbl, 1)

        left_col.addWidget(file_card)

        # Painel rolável de ferramentas Mini-Canva
        tools_scroll = QScrollArea()
        tools_scroll.setWidgetResizable(True)
        tools_host = QWidget()
        tools_host.setObjectName("TransparentHost")
        t_lay = QVBoxLayout(tools_host)
        t_lay.setContentsMargins(0, 0, 4, 0)
        t_lay.setSpacing(10)

        # Card essencial sempre visível (poucos botões aparentes!)
        ess_card = QFrame()
        ess_card.setObjectName("Card")
        e_lay = QVBoxLayout(ess_card)
        e_lay.setContentsMargins(18, 16, 18, 16)
        e_lay.setSpacing(12)

        top_ess = QHBoxLayout()
        lbl_mode = QLabel("Estilo de impressão")
        lbl_mode.setObjectName("SectionTitle")
        top_ess.addWidget(lbl_mode)
        top_ess.addStretch()

        btn_rot = QPushButton("Girar 90°")
        btn_rot.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_rot.clicked.connect(self._rotate_90)
        top_ess.addWidget(btn_rot)

        btn_reset = QPushButton("Redefinir")
        btn_reset.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_reset.clicked.connect(self.reset_controls)
        top_ess.addWidget(btn_reset)
        e_lay.addLayout(top_ess)

        self.mode_combo = QComboBox()
        self.mode_combo.addItem("Foto Fidedigna (Realista • Recomendado para Fotos)", "photo_faithful")
        self.mode_combo.addItem("Foto Suave / Mais Clara (Retratos e Fotos Escuras)", "photo_light")
        self.mode_combo.addItem("Documento / Texto Nítido (PDF, Word, Logos e QR)", "threshold")
        self.mode_combo.addItem("Alto Contraste / Contornos (Desenhos e Artes)", "high_contrast")
        self.mode_combo.setCurrentIndex(2)
        self.mode_combo.currentIndexChanged.connect(self.schedule_preview)
        e_lay.addWidget(self.mode_combo)

        sc_row = QHBoxLayout()
        self.scale_lbl = QLabel("Tamanho na bobina: 100%")
        sc_row.addWidget(self.scale_lbl)
        self.scale_slider = QSlider(Qt.Orientation.Horizontal)
        self.scale_slider.setRange(30, 140)
        self.scale_slider.setValue(100)
        self.scale_slider.valueChanged.connect(
            lambda v: (self.scale_lbl.setText(f"Tamanho na bobina: {v}%"), self.schedule_preview())
        )
        sc_row.addWidget(self.scale_slider, 1)
        e_lay.addLayout(sc_row)

        t_lay.addWidget(ess_card)

        # Drawer 1: Cortar (Crop) e Alinhamento
        d_crop = CollapsibleDrawer("Cortar bordas e alinhamento", initially_open=False)
        self._build_crop_drawer(d_crop.body_layout)
        t_lay.addWidget(d_crop)

        # Drawer 2: Contraste, Brilho e Molduras
        d_tone = CollapsibleDrawer("Contraste, intensidade do preto e moldura", initially_open=False)
        self._build_tone_drawer(d_tone.body_layout)
        t_lay.addWidget(d_tone)

        # Drawer 3: Cabeçalho, Logo e Rodapé
        d_head = CollapsibleDrawer("Cabeçalho, logo e rodapé personalizado", initially_open=False)
        self._build_header_drawer(d_head.body_layout)
        t_lay.addWidget(d_head)

        t_lay.addStretch()
        tools_scroll.setWidget(tools_host)
        left_col.addWidget(tools_scroll, 1)

        # --- COLUNA DIREITA: PRÉ-VISUALIZAÇÃO + NAVEGAÇÃO DE PÁGINAS + IMPRIMIR ---
        right_col = QVBoxLayout()
        right_col.setSpacing(12)

        self.preview = ThermalRollPreview("Pré-visualização na bobina")
        self.preview.setMinimumWidth(360)
        right_col.addWidget(self.preview, 1)

        # Navegação de páginas para PDF multipágina (oculta quando 1 página)
        self.page_bar = QFrame()
        self.page_bar.setObjectName("SubtleCard")
        pb_lay = QHBoxLayout(self.page_bar)
        pb_lay.setContentsMargins(12, 6, 12, 6)
        b_prev = QPushButton("◀")
        b_prev.setFixedWidth(36)
        b_prev.clicked.connect(self._prev_page)
        self.pg_lbl = QLabel("Página 1 de 1")
        self.pg_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        b_next = QPushButton("▶")
        b_next.setFixedWidth(36)
        b_next.clicked.connect(self._next_page)
        self.chk_all_pages = QCheckBox("Imprimir todas")
        pb_lay.addWidget(b_prev)
        pb_lay.addWidget(self.pg_lbl, 1)
        pb_lay.addWidget(b_next)
        pb_lay.addWidget(self.chk_all_pages)
        self.page_bar.setVisible(False)
        right_col.addWidget(self.page_bar)

        # Barra de Impressão limpa
        act_card = QFrame()
        act_card.setObjectName("Card")
        a_lay = QHBoxLayout(act_card)
        a_lay.setContentsMargins(16, 12, 16, 12)
        a_lay.setSpacing(10)

        a_lay.addWidget(QLabel("Cópias:"))
        self.copies_spin = QSpinBox()
        self.copies_spin.setRange(1, 200)
        self.copies_spin.setValue(1)
        a_lay.addWidget(self.copies_spin)

        btn_print = QPushButton("Imprimir arquivo")
        btn_print.setObjectName("PrimaryBtn")
        btn_print.setIcon(make_vector_icon("printer", "#FFFFFF", 18))
        btn_print.setMinimumHeight(42)
        btn_print.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_print.clicked.connect(self.print_document)
        a_lay.addWidget(btn_print, 1)

        right_col.addWidget(act_card)

        root.addLayout(left_col, 5)
        root.addLayout(right_col, 4)

        self._make_placeholder()

    def _build_crop_drawer(self, lay: QVBoxLayout) -> None:
        row_a = QHBoxLayout()
        row_a.addWidget(QLabel("Alinhamento:"))
        self.align_combo = QComboBox()
        self.align_combo.addItem("Centralizado", "center")
        self.align_combo.addItem("Preencher largura (48 mm)", "fill")
        self.align_combo.addItem("Esquerda", "left")
        self.align_combo.addItem("Direita", "right")
        self.align_combo.currentIndexChanged.connect(self.schedule_preview)
        row_a.addWidget(self.align_combo, 1)

        self.chk_autocrop = QCheckBox("Eliminar sobras brancas (Auto-Crop)")
        self.chk_autocrop.setChecked(True)
        self.chk_autocrop.toggled.connect(self.schedule_preview)
        row_a.addWidget(self.chk_autocrop)
        lay.addLayout(row_a)

        self.crop_sliders = {}
        for key, name in (("top", "Cortar topo"), ("bottom", "Cortar base"), ("left", "Cortar esq."), ("right", "Cortar dir.")):
            r = QHBoxLayout()
            lbl = QLabel(f"{name}: 0%")
            lbl.setMinimumWidth(115)
            sl = QSlider(Qt.Orientation.Horizontal)
            sl.setRange(0, 45)
            sl.valueChanged.connect(lambda v, l=lbl, n=name: (l.setText(f"{n}: {v}%"), self.schedule_preview()))
            r.addWidget(lbl)
            r.addWidget(sl, 1)
            lay.addLayout(r)
            self.crop_sliders[key] = (sl, lbl, name)

        r_pad = QHBoxLayout()
        self.pad_lbl = QLabel("Margem interna: 6 px")
        self.pad_lbl.setMinimumWidth(135)
        self.pad_slider = QSlider(Qt.Orientation.Horizontal)
        self.pad_slider.setRange(0, 32)
        self.pad_slider.setValue(6)
        self.pad_slider.valueChanged.connect(
            lambda v: (self.pad_lbl.setText(f"Margem interna: {v} px"), self.schedule_preview())
        )
        r_pad.addWidget(self.pad_lbl)
        r_pad.addWidget(self.pad_slider, 1)
        lay.addLayout(r_pad)

    def _build_tone_drawer(self, lay: QVBoxLayout) -> None:
        r_thr = QHBoxLayout()
        self.thr_lbl = QLabel("Intensidade do preto: 165")
        self.thr_lbl.setMinimumWidth(160)
        self.thr_slider = QSlider(Qt.Orientation.Horizontal)
        self.thr_slider.setRange(40, 235)
        self.thr_slider.setValue(165)
        self.thr_slider.valueChanged.connect(
            lambda v: (self.thr_lbl.setText(f"Intensidade do preto: {v}"), self.schedule_preview())
        )
        r_thr.addWidget(self.thr_lbl)
        r_thr.addWidget(self.thr_slider, 1)
        lay.addLayout(r_thr)

        r_con = QHBoxLayout()
        self.con_lbl = QLabel("Contraste: 100%")
        self.con_lbl.setMinimumWidth(160)
        self.con_slider = QSlider(Qt.Orientation.Horizontal)
        self.con_slider.setRange(50, 220)
        self.con_slider.setValue(100)
        self.con_slider.valueChanged.connect(
            lambda v: (self.con_lbl.setText(f"Contraste: {v}%"), self.schedule_preview())
        )
        r_con.addWidget(self.con_lbl)
        r_con.addWidget(self.con_slider, 1)
        lay.addLayout(r_con)

        r_brd = QHBoxLayout()
        r_brd.addWidget(QLabel("Moldura:"))
        self.border_combo = QComboBox()
        self.border_combo.addItem("Sem moldura", "none")
        self.border_combo.addItem("Arredondada", "rounded")
        self.border_combo.addItem("Borda fina", "thin")
        self.border_combo.addItem("Borda dupla", "double")
        self.border_combo.addItem("Tracejada", "dashed")
        self.border_combo.currentIndexChanged.connect(self.schedule_preview)
        r_brd.addWidget(self.border_combo, 1)

        self.chk_invert = QCheckBox("Inverter cores")
        self.chk_invert.toggled.connect(self.schedule_preview)
        r_brd.addWidget(self.chk_invert)
        lay.addLayout(r_brd)

    def _build_header_drawer(self, lay: QVBoxLayout) -> None:
        self.chk_logo = QCheckBox("Incluir logo do estabelecimento no topo")
        self.chk_logo.toggled.connect(self.schedule_preview)
        lay.addWidget(self.chk_logo)

        self.head_edit = QLineEdit()
        self.head_edit.setPlaceholderText("Título opcional no cabeçalho")
        self.head_edit.textChanged.connect(self.schedule_preview)
        lay.addWidget(self.head_edit)

        self.foot_edit = QLineEdit()
        self.foot_edit.setPlaceholderText("Texto opcional no rodapé")
        self.foot_edit.textChanged.connect(self.schedule_preview)
        lay.addWidget(self.foot_edit)

        self.qr_foot_edit = QLineEdit()
        self.qr_foot_edit.setPlaceholderText("Link opcional para QR Code no rodapé")
        self.qr_foot_edit.textChanged.connect(self.schedule_preview)
        lay.addWidget(self.qr_foot_edit)

    # ---------------- ARRASTAR E SOLTAR + ARQUIVOS ----------------
    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        urls = event.mimeData().urls()
        if urls:
            local = urls[0].toLocalFile()
            if local:
                self.load_file(local)

    def _make_placeholder(self) -> None:
        img = Image.new("L", (384, 210), 255)
        d = ImageDraw.Draw(img)
        d.rounded_rectangle((8, 8, 375, 201), radius=16, outline=0, width=2)
        d.text((76, 52), "Printaí Pro Studio", font=load_font(22, bold=True), fill=0)
        d.text((46, 98), "Abra ou arraste PDF, DOCX ou foto", font=load_font(15), fill=0)
        d.text((64, 130), "Ou pressione Ctrl+V para colar", font=load_font(14), fill=0)
        self.raw_pages = [img]
        self.page_idx = 0
        self._render_preview_now()

    def open_file_dialog(self) -> None:
        fp, _ = QFileDialog.getOpenFileName(
            self,
            "Abrir arquivo para impressão",
            "",
            "Arquivos suportados (*.pdf *.docx *.png *.jpg *.jpeg *.webp *.bmp);;Todos (*.*)",
        )
        if fp:
            self.load_file(fp)

    @staticmethod
    def _looks_like_photo(img: Image.Image) -> bool:
        """Detecta em < 2ms se a imagem é uma fotografia (muitos meios-tons) ou texto/logo P&B."""
        thumb = img.convert("L").resize((48, 48), Image.Resampling.BILINEAR)
        pixels = list(thumb.getdata())
        midtones = sum(1 for px in pixels if 35 < px < 220)
        return (midtones / float(len(pixels))) > 0.18

    def _total_pages(self) -> int:
        return self._pdf_page_count if self._pdf_path is not None else len(self.raw_pages)

    def _get_current_raw_page(self) -> Optional[Image.Image]:
        if self._pdf_path is not None:
            if self._pdf_page_count <= 0:
                return None
            idx = max(0, min(self._pdf_page_count - 1, self.page_idx))
            if idx not in self._pdf_cache:
                # Mantém cache enxuto (máx. 8 páginas em RAM)
                if len(self._pdf_cache) >= 8:
                    self._pdf_cache.pop(next(iter(self._pdf_cache)))
                self._pdf_cache[idx] = DocumentProcessor.render_pdf_page(str(self._pdf_path), idx, dpi=200)
            return self._pdf_cache[idx]
        if 0 <= self.page_idx < len(self.raw_pages):
            return self.raw_pages[self.page_idx]
        return None

    def load_file(self, path_str: str) -> bool:
        p = Path(path_str)
        if not p.exists() or p.suffix.lower() not in SUPPORTED_ALL_EXTS:
            QMessageBox.warning(self, "Formato inválido", "Selecione um arquivo PDF, DOCX ou imagem.")
            return False

        try:
            ext = p.suffix.lower()
            self._pdf_path = None
            self._pdf_page_count = 0
            self._pdf_cache.clear()
            self.rotation_deg = 0

            if ext == ".pdf":
                cnt = DocumentProcessor.get_pdf_page_count(str(p))
                if cnt <= 0:
                    raise ValueError("PDF vazio (0 páginas).")
                self._pdf_path = p
                self._pdf_page_count = cnt
                self._pdf_cache[0] = DocumentProcessor.render_pdf_page(str(p), 0, dpi=200)
                self.raw_pages = []
                self.mode_combo.setCurrentIndex(2)
            elif ext == ".docx":
                w = int(self.config.get("paper_width_dots", 384))
                self.raw_pages = DocumentProcessor.render_docx_to_image(str(p), width_dots=w)
                self.mode_combo.setCurrentIndex(2)
            else:
                with Image.open(p) as raw_im:
                    transposed = ImageOps.exif_transpose(raw_im)
                    is_photo = self._looks_like_photo(transposed)
                    img = prepare_studio_source(transposed)
                self.raw_pages = [img]
                # Seleciona automaticamente Foto Fidedigna para fotografias reais!
                self.mode_combo.setCurrentIndex(0 if is_photo else 2)

            self.current_file = p
            self.page_idx = 0
            self.file_lbl.setText(f"{p.name} ({self._total_pages()} pág.)")
            self._sync_page_bar()
            self._render_preview_now()
            return True
        except Exception as exc:
            QMessageBox.critical(self, "Erro ao abrir", f"Não foi possível ler '{p.name}':\n{exc}")
            return False

    def paste_clipboard(self) -> None:
        clip = DocumentProcessor.grab_clipboard_image()
        if clip is None:
            self.toast("Nenhuma imagem encontrada na área de transferência.", "info")
            return
        self.current_file = None
        self._pdf_path = None
        self._pdf_page_count = 0
        self._pdf_cache.clear()
        self.raw_pages = [clip]
        self.page_idx = 0
        self.rotation_deg = 0
        self.mode_combo.setCurrentIndex(0 if self._looks_like_photo(clip) else 2)
        self.file_lbl.setText(f"Imagem colada ({clip.width}×{clip.height})")
        self._sync_page_bar()
        self._render_preview_now()

    def _sync_page_bar(self) -> None:
        tot = self._total_pages()
        self.page_bar.setVisible(tot > 1)
        self.pg_lbl.setText(f"Página {self.page_idx + 1} de {tot}")

    def _prev_page(self) -> None:
        if self.page_idx > 0:
            self.page_idx -= 1
            self._sync_page_bar()
            self._render_preview_now()

    def _next_page(self) -> None:
        if self.page_idx < self._total_pages() - 1:
            self.page_idx += 1
            self._sync_page_bar()
            self._render_preview_now()

    def _rotate_90(self) -> None:
        self.rotation_deg = (self.rotation_deg + 90) % 360
        self.schedule_preview()

    def reset_controls(self) -> None:
        self.rotation_deg = 0
        self.scale_slider.setValue(100)
        self.align_combo.setCurrentIndex(0)
        self.chk_autocrop.setChecked(True)
        for sl, lbl, name in self.crop_sliders.values():
            sl.setValue(0)
            lbl.setText(f"{name}: 0%")
        self.pad_slider.setValue(6)
        self.thr_slider.setValue(165)
        self.con_slider.setValue(100)
        self.border_combo.setCurrentIndex(0)
        self.chk_invert.setChecked(False)
        self.schedule_preview()

    def schedule_preview(self) -> None:
        self._debounce.start()

    def _collect_settings(self) -> StudioSettings:
        return StudioSettings(
            paper_width=int(self.config.get("paper_width_dots", 384)),
            mode=self.mode_combo.currentData(),
            threshold=int(self.thr_slider.value()),
            contrast=float(self.con_slider.value()) / 100.0,
            brightness=1.0,
            rotation=self.rotation_deg,
            scale_pct=int(self.scale_slider.value()),
            align=self.align_combo.currentData(),
            auto_crop=self.chk_autocrop.isChecked(),
            crop_top_pct=int(self.crop_sliders["top"][0].value()),
            crop_bottom_pct=int(self.crop_sliders["bottom"][0].value()),
            crop_left_pct=int(self.crop_sliders["left"][0].value()),
            crop_right_pct=int(self.crop_sliders["right"][0].value()),
            padding_px=int(self.pad_slider.value()),
            border_style=self.border_combo.currentData(),
            invert_colors=self.chk_invert.isChecked(),
            include_business_logo=self.chk_logo.isChecked(),
            header_text=self.head_edit.text(),
            footer_text=self.foot_edit.text(),
            footer_qr_data=self.qr_foot_edit.text(),
        )

    def _process_one(self, raw_img: Image.Image) -> Image.Image:
        st = self._collect_settings()
        logo_p = self.config.get("business_logo_path", "")
        author_note = ""
        if st.include_business_logo and not logo_p and self.config.get("print_author_footer_when_no_logo", True):
            author_note = "Sistema Printaí Pro • @pessgui"
        return DocumentProcessor.apply_studio_pipeline(raw_img, st, business_logo_path=logo_p, author_footer=author_note)

    def _render_preview_now(self) -> None:
        raw = self._get_current_raw_page()
        if raw is None:
            return
        out = self._process_one(raw)
        self.preview.set_pil_image(out, preview_width=295)

    def print_document(self) -> None:
        tot = self._total_pages()
        if tot <= 0:
            return
        copies = int(self.copies_spin.value())
        if tot > 1 and self.chk_all_pages.isChecked():
            if self._pdf_path is not None:
                all_raw = DocumentProcessor.render_all_pdf_pages(str(self._pdf_path), dpi=200)
                imgs = [self._process_one(pg) for pg in all_raw]
            else:
                imgs = [self._process_one(pg) for pg in self.raw_pages]
            title = f"{self.current_file.name if self.current_file else 'Documento'} ({len(imgs)} págs)"
        else:
            raw = self._get_current_raw_page()
            if raw is None:
                return
            imgs = [self._process_one(raw)]
            title = self.current_file.name if self.current_file else "Imagem"

        self.printer.submit_images_job(
            images=imgs,
            job_type="Arquivo / Estúdio",
            title=title,
            copies=copies,
            on_complete=lambda ok, msg: self.toast(msg, "success" if ok else "error"),
        )

