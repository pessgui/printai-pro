import math
from datetime import date, timedelta
from typing import Any, Callable, Dict, List, Optional

from PIL import Image
from PySide6.QtCore import QDate, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetrics, QIntValidator, QPainter, QPen
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QDoubleSpinBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from core.label_renderer import render_cut_line, render_quick_adhesive_label
from ui.qt_theme import make_vector_icon, pil_to_qpixmap, verify_admin_pin_qt


VISIBLE_TARGET = 30  # Quantidade de produtos que devem caber na tela sem rolar


def _days_text(days: int) -> str:
    if days <= 0:
        return "Hoje"
    return "1 dia" if days == 1 else f"{days} dias"


# =====================================================================
# POP-UP DE QUANTIDADE — digitar o número + ENTER imprime na hora
# =====================================================================
class QuickLabelPrintDialog(QDialog):
    def __init__(
        self,
        parent: QWidget,
        product: Dict[str, Any],
        base_date: date,
        label_image: Image.Image,
        on_print: Callable[[int], None],
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Imprimir etiqueta")
        self.setFixedSize(640, 420)
        self._on_print = on_print
        self._done = False

        days = int(product.get("validity_days", 0))
        exp = base_date + timedelta(days=days)

        root = QHBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 22)
        root.setSpacing(22)

        # ---------- Coluna esquerda ----------
        left = QVBoxLayout()
        left.setSpacing(12)

        name = QLabel(product["name"])
        name.setObjectName("PageTitle")
        name.setWordWrap(True)
        left.addWidget(name)

        info = QFrame()
        info.setObjectName("SubtleCard")
        i_lay = QHBoxLayout(info)
        i_lay.setContentsMargins(14, 10, 14, 10)
        i_lay.setSpacing(18)
        for cap, val in (
            ("Data da etiqueta", base_date.strftime("%d/%m/%Y")),
            ("Vence em", f"{exp.strftime('%d/%m/%Y')}  ({_days_text(days)})"),
        ):
            col = QVBoxLayout()
            col.setSpacing(1)
            c = QLabel(cap)
            c.setObjectName("Muted")
            v = QLabel(val)
            v.setStyleSheet("font-size: 13px; font-weight: 700; background: transparent;")
            col.addWidget(c)
            col.addWidget(v)
            i_lay.addLayout(col)
        i_lay.addStretch()
        left.addWidget(info)

        q_title = QLabel("Quantidade de etiquetas")
        q_title.setObjectName("SectionTitle")
        left.addWidget(q_title)

        q_row = QHBoxLayout()
        q_row.setSpacing(10)
        self.btn_minus = QPushButton("−")
        self.btn_minus.setObjectName("RoundBtn")
        self.btn_minus.clicked.connect(lambda: self._step(-1))
        q_row.addWidget(self.btn_minus)

        self.qty_edit = QLineEdit("1")
        self.qty_edit.setObjectName("QtyInput")
        self.qty_edit.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.qty_edit.setValidator(QIntValidator(1, 500, self))
        self.qty_edit.setMaxLength(3)
        self.qty_edit.textChanged.connect(self._sync_print_label)
        self.qty_edit.returnPressed.connect(self._confirm)
        q_row.addWidget(self.qty_edit, 1)

        self.btn_plus = QPushButton("+")
        self.btn_plus.setObjectName("RoundBtn")
        self.btn_plus.clicked.connect(lambda: self._step(1))
        q_row.addWidget(self.btn_plus)
        left.addLayout(q_row)

        chips = QHBoxLayout()
        chips.setSpacing(6)
        self._chip_btns = []
        for n in (1, 2, 5, 10, 20, 50):
            b = QPushButton(str(n))
            b.setObjectName("ChipBtn")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _c=False, v=n: self._set_qty(v))
            chips.addWidget(b)
            self._chip_btns.append(b)
        chips.addStretch()
        left.addLayout(chips)

        hint = QLabel("Digite o número e pressione Enter  •  Esc fecha")
        hint.setObjectName("Hint")
        left.addWidget(hint)

        left.addStretch()

        btns = QHBoxLayout()
        btns.setSpacing(10)
        self.btn_cancel = QPushButton("Cancelar")
        self.btn_cancel.setMinimumHeight(44)
        self.btn_cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_cancel.clicked.connect(self.reject)

        self.btn_ok = QPushButton()
        self.btn_ok.setObjectName("PrimaryBtn")
        self.btn_ok.setMinimumHeight(44)
        self.btn_ok.setIcon(make_vector_icon("printer", "#FFFFFF", 18))
        self.btn_ok.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_ok.clicked.connect(self._confirm)

        btns.addWidget(self.btn_cancel, 1)
        btns.addWidget(self.btn_ok, 2)
        left.addLayout(btns)

        # Nenhum botão pode "roubar" o Enter: quem decide é o próprio diálogo
        for b in [self.btn_minus, self.btn_plus, self.btn_cancel, self.btn_ok, *self._chip_btns]:
            b.setAutoDefault(False)
            b.setDefault(False)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        # ---------- Coluna direita: pré-visualização inteira ----------
        prev_card = QFrame()
        prev_card.setObjectName("PaperWell")
        prev_card.setFixedWidth(230)
        p_lay = QVBoxLayout(prev_card)
        p_lay.setContentsMargins(12, 12, 12, 12)
        p_lay.setSpacing(8)

        p_title = QLabel("Pré-visualização")
        p_title.setObjectName("Muted")
        p_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        p_lay.addWidget(p_title)

        sheet = QFrame()
        sheet.setObjectName("PaperSheet")
        s_lay = QVBoxLayout(sheet)
        s_lay.setContentsMargins(8, 10, 8, 10)
        img_lbl = QLabel()
        img_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        pix = pil_to_qpixmap(label_image)
        pix = pix.scaled(186, 300, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        img_lbl.setPixmap(pix)
        s_lay.addWidget(img_lbl)
        p_lay.addWidget(sheet)
        p_lay.addStretch()

        mm = QLabel(f"{round(label_image.width / 8)} × {round(label_image.height / 8)} mm")
        mm.setObjectName("Badge")
        mm.setAlignment(Qt.AlignmentFlag.AlignCenter)
        p_lay.addWidget(mm, 0, Qt.AlignmentFlag.AlignHCenter)

        root.addLayout(left, 1)
        root.addWidget(prev_card)

        self._sync_print_label()
        QTimer.singleShot(0, self._focus_qty)

    # ---------- comportamento ----------
    def _focus_qty(self) -> None:
        self.activateWindow()
        self.qty_edit.setFocus(Qt.FocusReason.OtherFocusReason)
        self.qty_edit.selectAll()

    def _current_qty(self) -> int:
        try:
            return max(1, min(500, int(self.qty_edit.text().strip() or "1")))
        except ValueError:
            return 1

    def _set_qty(self, v: int) -> None:
        self.qty_edit.setText(str(max(1, min(500, v))))
        self._focus_qty()

    def _step(self, delta: int) -> None:
        self._set_qty(self._current_qty() + delta)

    def _sync_print_label(self) -> None:
        q = self._current_qty()
        self.btn_ok.setText(f"Imprimir {q} etiqueta{'s' if q > 1 else ''}   ↵")

    def keyPressEvent(self, event) -> None:
        key = event.key()
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._confirm()
            return
        if key == Qt.Key.Key_Up:
            self._step(1)
            return
        if key == Qt.Key.Key_Down:
            self._step(-1)
            return
        super().keyPressEvent(event)

    def _confirm(self) -> None:
        if self._done:
            return
        self._done = True
        qty = self._current_qty()
        self.accept()
        self._on_print(qty)


# =====================================================================
# CARD COMPACTO DE PRODUTO (desenhado à mão: rápido e nítido)
# =====================================================================
class ProductTile(QWidget):
    def __init__(
        self,
        product: Dict[str, Any],
        exp_date: date,
        is_dark: Callable[[], bool],
        on_click: Callable[[Dict[str, Any]], None],
    ) -> None:
        super().__init__()
        self.product = product
        self.days = int(product.get("validity_days", 0))
        self.exp_text = exp_date.strftime("%d/%m/%Y")
        self._is_dark = is_dark
        self._on_click = on_click
        self._hover = False
        self._pressed = False
        self._font_cache_compact: Optional[bool] = None
        self._f_name: Optional[QFont] = None
        self._f_sub: Optional[QFont] = None
        self._f_badge: Optional[QFont] = None
        self._fm_n: Optional[QFontMetrics] = None
        self._fm_s: Optional[QFontMetrics] = None
        self._fm_b: Optional[QFontMetrics] = None

        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMinimumWidth(150)
        self._sync_tooltip()

    def _sync_tooltip(self) -> None:
        self.setToolTip(
            f"{self.product['name']}\nVence {self.exp_text} ({_days_text(self.days)})\nClique para imprimir"
        )

    def set_base_date(self, base_date: date) -> None:
        self.exp_text = (base_date + timedelta(days=self.days)).strftime("%d/%m/%Y")
        self._sync_tooltip()
        self.update()

    def _ensure_fonts(self, compact: bool) -> None:
        if self._font_cache_compact == compact and self._f_name is not None:
            return
        self._font_cache_compact = compact
        f_name = QFont(self.font())
        f_name.setPointSizeF(10.5 if compact else 11.5)
        f_name.setWeight(QFont.Weight.DemiBold)
        f_sub = QFont(self.font())
        f_sub.setPointSizeF(8.5 if compact else 9.0)
        f_badge = QFont(self.font())
        f_badge.setPointSizeF(8.0)
        f_badge.setWeight(QFont.Weight.Bold)
        self._f_name, self._f_sub, self._f_badge = f_name, f_sub, f_badge
        self._fm_n, self._fm_s, self._fm_b = QFontMetrics(f_name), QFontMetrics(f_sub), QFontMetrics(f_badge)

    def enterEvent(self, e) -> None:
        self._hover = True
        self.update()

    def leaveEvent(self, e) -> None:
        self._hover = False
        self._pressed = False
        self.update()

    def mousePressEvent(self, e) -> None:
        if e.button() == Qt.MouseButton.LeftButton:
            self._pressed = True
            self.update()

    def mouseReleaseEvent(self, e) -> None:
        if e.button() == Qt.MouseButton.LeftButton and self._pressed:
            self._pressed = False
            self.update()
            if self.rect().contains(e.position().toPoint()):
                self._on_click(self.product)

    def keyPressEvent(self, e) -> None:
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self._on_click(self.product)
            return
        super().keyPressEvent(e)

    def focusInEvent(self, e) -> None:
        self.update()
        super().focusInEvent(e)

    def focusOutEvent(self, e) -> None:
        self.update()
        super().focusOutEvent(e)

    def _badge_colors(self, dark: bool):
        if self.days <= 1:
            return ("#3B1D1D", "#FCA5A5") if dark else ("#FEE2E2", "#B91C1C")
        if self.days <= 3:
            return ("#3A2E12", "#FCD34D") if dark else ("#FEF3C7", "#B45309")
        return ("#1E293B", "#93C5FD") if dark else ("#EFF6FF", "#1D4ED8")

    def paintEvent(self, _e) -> None:
        dark = self._is_dark()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        accent = "#3B82F6" if dark else "#2563EB"
        active = self._hover or self.hasFocus()
        if dark:
            bg = "#1E293B" if active else "#161B26"
            border = accent if active else "#2A3447"
            txt, muted = "#F8FAFC", "#94A3B8"
        else:
            bg = "#F5F9FF" if active else "#FFFFFF"
            border = accent if active else "#E2E8F0"
            txt, muted = "#0F172A", "#64748B"
        if self._pressed:
            bg = "#DBEAFE" if not dark else "#1E3A5F"

        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(QPen(QColor(border), 1.6 if active else 1.0))
        p.setBrush(QColor(bg))
        p.drawRoundedRect(r, 12, 12)

        w, h = self.width(), self.height()
        pad = 12
        two_lines = h >= 50
        self._ensure_fonts(h < 64)
        f_name, f_sub, f_badge = self._f_name, self._f_sub, self._f_badge
        fm_n, fm_s, fm_b = self._fm_n, self._fm_s, self._fm_b
        badge_txt = _days_text(self.days)
        bw = fm_b.horizontalAdvance(badge_txt) + 16
        bh = fm_b.height() + 6

        if two_lines:
            block = fm_n.height() + 3 + fm_s.height()
            top = (h - block) / 2.0
            name_rect = QRectF(pad, top, w - 2 * pad - bw - 8, fm_n.height())
            badge_rect = QRectF(w - pad - bw, top + (fm_n.height() - bh) / 2.0, bw, bh)
            sub_rect = QRectF(pad, top + fm_n.height() + 3, w - 2 * pad, fm_s.height())
        else:
            name_rect = QRectF(pad, 0, w - 2 * pad - bw - 8, h)
            badge_rect = QRectF(w - pad - bw, (h - bh) / 2.0, bw, bh)
            sub_rect = None

        p.setFont(f_name)
        p.setPen(QColor(txt))
        name = fm_n.elidedText(self.product["name"], Qt.TextElideMode.ElideRight, int(name_rect.width()))
        p.drawText(name_rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, name)

        if sub_rect is not None:
            p.setFont(f_sub)
            p.setPen(QColor(muted))
            p.drawText(sub_rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, f"Vence {self.exp_text}")

        b_bg, b_fg = self._badge_colors(dark)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(b_bg))
        p.drawRoundedRect(badge_rect, bh / 2.0, bh / 2.0)
        p.setFont(f_badge)
        p.setPen(QColor(b_fg))
        p.drawText(badge_rect, Qt.AlignmentFlag.AlignCenter, badge_txt)
        p.end()


# =====================================================================
# AJUSTES DA ETIQUETA (saiu da tela principal para liberar espaço)
# =====================================================================
class LabelSettingsDialog(QDialog):
    def __init__(self, parent: QWidget, config_manager) -> None:
        super().__init__(parent)
        self.config = config_manager
        self.setWindowTitle("Ajustes da etiqueta")
        self.setFixedWidth(520)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 22, 24, 22)
        lay.setSpacing(12)

        t = QLabel("Ajustes da etiqueta e da bobina")
        t.setObjectName("SectionTitle")
        lay.addWidget(t)

        lay.addWidget(QLabel("Tipo de papel adesivo"))
        self.media = QComboBox()
        self.media.addItem("Bobina adesiva contínua 58 mm (recomendado)", "continuous")
        self.media.addItem("Etiqueta pré-cortada (altura fixa)", "gap_fixed")
        self.media.setCurrentIndex(1 if self.config.get("media_mode") == "gap_fixed" else 0)
        lay.addWidget(self.media)

        row = QHBoxLayout()
        row.addWidget(QLabel("Altura (mm)"))
        self.sp_h = QDoubleSpinBox()
        self.sp_h.setRange(15.0, 140.0)
        self.sp_h.setValue(float(self.config.get("fixed_label_height_mm", 35.0)))
        row.addWidget(self.sp_h)
        row.addSpacing(10)
        row.addWidget(QLabel("Espaço / gap (mm)"))
        self.sp_gap = QDoubleSpinBox()
        self.sp_gap.setRange(0.0, 25.0)
        self.sp_gap.setValue(float(self.config.get("fixed_label_gap_mm", 3.0)))
        row.addWidget(self.sp_gap)
        lay.addLayout(row)

        self.chk_cut = QCheckBox("Linha pontilhada de corte entre etiquetas")
        self.chk_cut.setChecked(bool(self.config.get("adhesive_cut_line", True)))
        lay.addWidget(self.chk_cut)

        self.chk_border = QCheckBox("Moldura arredondada na etiqueta")
        self.chk_border.setChecked(bool(self.config.get("label_show_border", True)))
        lay.addWidget(self.chk_border)

        self.chk_storage = QCheckBox("Mostrar conservação (ANVISA) quando cadastrada")
        self.chk_storage.setChecked(bool(self.config.get("label_show_storage", False)))
        lay.addWidget(self.chk_storage)

        tear_row = QHBoxLayout()
        tear_row.addWidget(QLabel("Papel em branco ao finalizar (p/ rasgar):"))
        self.sp_end_feed = QDoubleSpinBox()
        self.sp_end_feed.setRange(0.0, 80.0)
        self.sp_end_feed.setSingleStep(1.0)
        self.sp_end_feed.setDecimals(0)
        self.sp_end_feed.setSuffix(" mm")
        self.sp_end_feed.setValue(float(self.config.get("end_feed_mm", 7.0)))
        tear_row.addWidget(self.sp_end_feed)
        lay.addLayout(tear_row)

        tear_hint = QLabel("Padrão: 7 mm de rodapé em branco para rasgar sem danificar a etiqueta.")
        tear_hint.setObjectName("Hint")
        tear_hint.setWordWrap(True)
        lay.addWidget(tear_hint)

        btns = QHBoxLayout()
        btns.addStretch()
        b_c = QPushButton("Cancelar")
        b_c.clicked.connect(self.reject)
        b_s = QPushButton("Salvar")
        b_s.setObjectName("PrimaryBtn")
        b_s.clicked.connect(self._save)
        btns.addWidget(b_c)
        btns.addWidget(b_s)
        lay.addSpacing(6)
        lay.addLayout(btns)

    def _save(self) -> None:
        self.config.update({
            "media_mode": self.media.currentData(),
            "fixed_label_height_mm": float(self.sp_h.value()),
            "fixed_label_gap_mm": float(self.sp_gap.value()),
            "adhesive_cut_line": self.chk_cut.isChecked(),
            "label_show_border": self.chk_border.isChecked(),
            "label_show_storage": self.chk_storage.isChecked(),
            "end_feed_mm": float(self.sp_end_feed.value()),
        })
        self.accept()


# =====================================================================
# INVENTÁRIO
# =====================================================================
class InventoryDialog(QDialog):
    def __init__(self, parent: QWidget, db_manager, on_changed: Callable[[], None]) -> None:
        super().__init__(parent)
        self.db = db_manager
        self.on_changed = on_changed
        self.editing_id: Optional[int] = None

        self.setWindowTitle("Produtos")
        self.resize(760, 500)

        root = QHBoxLayout(self)
        root.setContentsMargins(20, 20, 20, 20)
        root.setSpacing(16)

        left_card = QFrame()
        left_card.setObjectName("Card")
        l_lay = QVBoxLayout(left_card)
        l_lay.setContentsMargins(16, 16, 16, 16)
        l_lay.setSpacing(8)
        lt = QLabel("Produtos cadastrados")
        lt.setObjectName("SectionTitle")
        l_lay.addWidget(lt)
        lh = QLabel("Clique em um produto para editar")
        lh.setObjectName("Hint")
        l_lay.addWidget(lh)

        self.list_widget = QListWidget()
        self.list_widget.itemClicked.connect(self._on_item_clicked)
        l_lay.addWidget(self.list_widget, 1)

        right_card = QFrame()
        right_card.setObjectName("Card")
        r_lay = QVBoxLayout(right_card)
        r_lay.setContentsMargins(18, 18, 18, 18)
        r_lay.setSpacing(8)

        self.form_title = QLabel("Novo produto")
        self.form_title.setObjectName("SectionTitle")
        r_lay.addWidget(self.form_title)

        r_lay.addWidget(QLabel("Nome do produto"))
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("Ex: Bolo de Pote Chocolate")
        r_lay.addWidget(self.name_edit)

        r_lay.addWidget(QLabel("Validade"))
        self.days_spin = QSpinBox()
        self.days_spin.setRange(0, 3650)
        self.days_spin.setValue(3)
        self.days_spin.setSuffix(" dia(s)")
        r_lay.addWidget(self.days_spin)

        r_lay.addWidget(QLabel("Categoria"))
        self.cat_edit = QLineEdit("Geral")
        r_lay.addWidget(self.cat_edit)

        r_lay.addWidget(QLabel("Conservação (opcional)"))
        self.storage_combo = QComboBox()
        self.storage_combo.setEditable(True)
        self.storage_combo.addItems(["", "Refrigerado até 4°C", "Congelado -18°C", "Temperatura Ambiente"])
        r_lay.addWidget(self.storage_combo)

        r_lay.addStretch()

        b_save = QPushButton("Salvar produto")
        b_save.setObjectName("PrimaryBtn")
        b_save.clicked.connect(self._save)
        r_lay.addWidget(b_save)
        self.name_edit.returnPressed.connect(self._save)

        row_btns = QHBoxLayout()
        b_new = QPushButton("Novo")
        b_new.clicked.connect(self._reset)
        self.b_del = QPushButton("Excluir")
        self.b_del.setObjectName("DangerPill")
        self.b_del.setVisible(False)
        self.b_del.clicked.connect(self._delete)
        row_btns.addWidget(b_new)
        row_btns.addWidget(self.b_del)
        r_lay.addLayout(row_btns)

        root.addWidget(left_card, 3)
        root.addWidget(right_card, 2)
        self._reload()
        self.name_edit.setFocus()

    def _reload(self) -> None:
        self.list_widget.clear()
        for p in self.db.list_products():
            item = QListWidgetItem(f"{p['name']}   ·   {_days_text(int(p['validity_days']))}   ·   {p.get('category') or 'Geral'}")
            item.setData(Qt.ItemDataRole.UserRole, p)
            self.list_widget.addItem(item)

    def _on_item_clicked(self, item: QListWidgetItem) -> None:
        p = item.data(Qt.ItemDataRole.UserRole)
        self.editing_id = int(p["id"])
        self.form_title.setText("Editar produto")
        self.name_edit.setText(p["name"])
        self.days_spin.setValue(int(p["validity_days"]))
        self.cat_edit.setText(p.get("category") or "Geral")
        self.storage_combo.setCurrentText(p.get("storage_info") or "")
        self.b_del.setVisible(True)

    def _reset(self) -> None:
        self.editing_id = None
        self.form_title.setText("Novo produto")
        self.name_edit.clear()
        self.days_spin.setValue(3)
        self.cat_edit.setText("Geral")
        self.storage_combo.setCurrentText("")
        self.b_del.setVisible(False)
        self.name_edit.setFocus()

    def _save(self) -> None:
        name = self.name_edit.text().strip()
        if not name:
            QMessageBox.warning(self, "Atenção", "Digite o nome do produto.")
            return
        days = int(self.days_spin.value())
        cat = self.cat_edit.text().strip() or "Geral"
        st = self.storage_combo.currentText().strip()
        if self.editing_id is not None:
            self.db.update_product(self.editing_id, name, days, category=cat, storage_info=st)
        else:
            self.db.add_product(name, days, category=cat, storage_info=st)
        self._reset()
        self._reload()
        self.on_changed()

    def _delete(self) -> None:
        if self.editing_id is None:
            return
        if QMessageBox.question(self, "Excluir", "Remover este produto?") == QMessageBox.StandardButton.Yes:
            self.db.delete_product(self.editing_id)
            self._reset()
            self._reload()
            self.on_changed()


# =====================================================================
# TELA PRINCIPAL DE ETIQUETAS
# =====================================================================
class LabelsPage(QWidget):
    def __init__(self, config_manager, db_manager, printer_engine, toast_cb) -> None:
        super().__init__()
        self.config = config_manager
        self.db = db_manager
        self.printer = printer_engine
        self.toast = toast_cb

        self._products: List[Dict[str, Any]] = []
        self._tiles: List[ProductTile] = []
        self._cols = 0

        self._relayout_timer = QTimer(self)
        self._relayout_timer.setSingleShot(True)
        self._relayout_timer.setInterval(25)
        self._relayout_timer.timeout.connect(self._place_tiles)

        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(80)
        self._search_timer.timeout.connect(self.refresh_grid)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        # ---------- Barra única de controles ----------
        bar = QFrame()
        bar.setObjectName("Card")
        b_lay = QHBoxLayout(bar)
        b_lay.setContentsMargins(12, 10, 12, 10)
        b_lay.setSpacing(10)

        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Buscar produto…  (Enter abre o primeiro)")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(lambda _t: self._search_timer.start())
        self.search_edit.returnPressed.connect(self._open_first)
        b_lay.addWidget(self.search_edit, 3)

        self.cat_combo = QComboBox()
        self.cat_combo.setMinimumWidth(150)
        b_lay.addWidget(self.cat_combo)

        lbl_d = QLabel("Data")
        lbl_d.setObjectName("Muted")
        b_lay.addWidget(lbl_d)

        self.date_edit = QDateEdit(QDate.currentDate())
        self.date_edit.setDisplayFormat("dd/MM/yyyy")
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setMinimumWidth(126)
        b_lay.addWidget(self.date_edit)

        btn_today = QPushButton("Hoje")
        btn_today.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_today.clicked.connect(lambda: self.date_edit.setDate(QDate.currentDate()))
        b_lay.addWidget(btn_today)

        btn_cfg = QPushButton("Ajustes")
        btn_cfg.setIcon(make_vector_icon("admin", "#64748B", 16))
        btn_cfg.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_cfg.clicked.connect(self._open_settings)
        b_lay.addWidget(btn_cfg)

        btn_inv = QPushButton("Produtos")
        btn_inv.setObjectName("PrimaryBtn")
        btn_inv.setIcon(make_vector_icon("plus", "#FFFFFF", 16))
        btn_inv.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_inv.clicked.connect(self._open_inventory)
        b_lay.addWidget(btn_inv)

        lay.addWidget(bar)

        # ---------- Linha de ajuda ----------
        help_row = QHBoxLayout()
        help_row.setContentsMargins(4, 0, 4, 0)
        self.count_lbl = QLabel("")
        self.count_lbl.setObjectName("Hint")
        help_row.addWidget(self.count_lbl)
        help_row.addStretch()
        steps = QLabel("1. Clique no produto   →   2. Digite a quantidade   →   3. Enter")
        steps.setObjectName("Hint")
        help_row.addWidget(steps)
        lay.addLayout(help_row)

        # ---------- Grade de produtos ----------
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.grid_host = QWidget()
        self.grid_host.setObjectName("TransparentHost")
        self.grid = QGridLayout(self.grid_host)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(8)
        self.grid.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.scroll.setWidget(self.grid_host)
        lay.addWidget(self.scroll, 1)

        self.empty_lbl = QLabel("Nenhum produto encontrado.\nClique em “Produtos” para cadastrar.")
        self.empty_lbl.setObjectName("Muted")
        self.empty_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._refresh_categories()
        self.cat_combo.currentTextChanged.connect(self.refresh_grid)
        self.date_edit.dateChanged.connect(self._on_date_changed)
        self.refresh_grid()

    # ---------- dados ----------
    def _on_date_changed(self) -> None:
        b_date = self._base_pydate()
        for tile in self._tiles:
            tile.set_base_date(b_date)
    def _is_dark(self) -> bool:
        return self.config.get("appearance_mode", "Light") == "Dark"

    def _refresh_categories(self) -> None:
        cur = self.cat_combo.currentText()
        self.cat_combo.blockSignals(True)
        self.cat_combo.clear()
        self.cat_combo.addItem("Todas categorias")
        for c in self.db.get_categories():
            self.cat_combo.addItem(c)
        if cur and self.cat_combo.findText(cur) >= 0:
            self.cat_combo.setCurrentText(cur)
        self.cat_combo.blockSignals(False)

    def _base_pydate(self) -> date:
        qd = self.date_edit.date()
        return date(qd.year(), qd.month(), qd.day())

    def refresh_grid(self) -> None:
        for t in self._tiles:
            t.setParent(None)
            t.deleteLater()
        self._tiles = []

        cat = self.cat_combo.currentText()
        cat_q = "" if cat == "Todas categorias" else cat
        self._products = self.db.list_products(search=self.search_edit.text(), category=cat_q)
        b_date = self._base_pydate()

        for p in self._products:
            exp = b_date + timedelta(days=int(p["validity_days"]))
            self._tiles.append(ProductTile(p, exp, self._is_dark, self._open_quick_print))

        n = len(self._products)
        self.count_lbl.setText(f"{n} produto{'s' if n != 1 else ''}")
        self._cols = 0
        self._place_tiles()

    # ---------- layout adaptativo: 30 itens visíveis sem rolar ----------
    def _metrics(self):
        vp = self.scroll.viewport().size()
        vw, vh = max(300, vp.width()), max(200, vp.height())
        sp = self.grid.spacing()
        cols = max(3, min(6, (vw + sp) // (170 + sp)))
        rows = math.ceil(VISIBLE_TARGET / cols)
        tile_h = int((vh - sp * (rows - 1) - 2) / rows)
        tile_h = max(34, min(72, tile_h))
        return cols, tile_h

    def _place_tiles(self) -> None:
        cols, tile_h = self._metrics()
        self.grid_host.setUpdatesEnabled(False)
        try:
            while self.grid.count():
                self.grid.takeAt(0)
            self.empty_lbl.setParent(None)

            for c in range(8):
                self.grid.setColumnStretch(c, 1 if c < cols else 0)

            if not self._tiles:
                self.grid.addWidget(self.empty_lbl, 0, 0, 1, cols)
                return

            for i, tile in enumerate(self._tiles):
                r, c = divmod(i, cols)
                tile.setFixedHeight(tile_h)
                self.grid.addWidget(tile, r, c)
                tile.show()
            self._cols = cols
            self.grid.invalidate()
            self.grid.activate()
        finally:
            self.grid_host.setUpdatesEnabled(True)

    def resizeEvent(self, e) -> None:
        super().resizeEvent(e)
        self._relayout_timer.start()

    def showEvent(self, e) -> None:
        super().showEvent(e)
        self._place_tiles()
        self._relayout_timer.start()
        QTimer.singleShot(0, self.search_edit.setFocus)

    # ---------- ações ----------
    def _build_label_img(self, prod: Dict[str, Any]):
        author_note = (
            "Sistema Printaí Pro • @pessgui"
            if self.config.get("print_author_footer_when_no_logo", True)
            else ""
        )
        storage = prod.get("storage_info", "") if self.config.get("label_show_storage", False) else ""
        return render_quick_adhesive_label(
            product_name=prod["name"],
            base_date=self._base_pydate(),
            validity_days=int(prod["validity_days"]),
            width_dots=int(self.config.get("paper_width_dots", 384)),
            business_logo_path=self.config.get("business_logo_path", ""),
            business_name=self.config.get("business_name", ""),
            author_footer_if_no_logo=author_note,
            storage_info=storage,
            show_border=bool(self.config.get("label_show_border", True)),
        )

    def _open_first(self) -> None:
        if self._search_timer.isActive():
            self._search_timer.stop()
            self.refresh_grid()
        if self._products:
            self._open_quick_print(self._products[0])

    def _open_quick_print(self, prod: Dict[str, Any]) -> None:
        img = self._build_label_img(prod)
        dlg = QuickLabelPrintDialog(
            self,
            product=prod,
            base_date=self._base_pydate(),
            label_image=img,
            on_print=lambda qty: self._print_labels(prod, qty, img),
        )
        dlg.exec()
        self.search_edit.setFocus()
        self.search_edit.selectAll()

    def _print_labels(self, prod: Dict[str, Any], qty: int, img=None) -> None:
        if img is None:
            img = self._build_label_img(prod)
        cut = render_cut_line(int(self.config.get("paper_width_dots", 384)))

        def done(ok: bool, msg: str) -> None:
            if ok:
                self.db.increment_product_printed(int(prod["id"]), qty)
            self.toast(msg, "success" if ok else "error")

        self.toast(f"Imprimindo {qty}× {prod['name']}…", "info")
        self.printer.submit_images_job(
            images=[img],
            job_type="Etiqueta Adesiva",
            title=f"{prod['name']}",
            copies=qty,
            is_adhesive_batch=True,
            cut_line_image=cut,
            on_complete=done,
        )

    def _open_settings(self) -> None:
        verify_admin_pin_qt(self, self.config, lambda: LabelSettingsDialog(self, self.config).exec())

    def _open_inventory(self) -> None:
        verify_admin_pin_qt(
            self,
            self.config,
            lambda: InventoryDialog(
                self,
                self.db,
                on_changed=lambda: (self._refresh_categories(), self.refresh_grid()),
            ).exec(),
        )
