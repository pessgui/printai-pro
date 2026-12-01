from functools import lru_cache
from typing import Callable, Dict, Optional
from PIL import Image
from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, QSize, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QIcon,
    QImage,
    QPainter,
    QPainterPath,
    QPalette,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QToolTip,
    QVBoxLayout,
    QWidget,
)


def pil_to_qpixmap(pil_img: Image.Image) -> QPixmap:
    """Converte uma imagem PIL para QPixmap em alta velocidade (caminho rápido Grayscale8 para bobina térmica)."""
    if pil_img.mode in ("1", "L"):
        gray = pil_img if pil_img.mode == "L" else pil_img.convert("L")
        data = gray.tobytes("raw", "L")
        qimg = QImage(data, gray.width, gray.height, gray.width, QImage.Format.Format_Grayscale8)
        return QPixmap.fromImage(qimg.copy())
    rgba = pil_img.convert("RGBA")
    data = rgba.tobytes("raw", "RGBA")
    qimg = QImage(data, rgba.width, rgba.height, rgba.width * 4, QImage.Format.Format_RGBA8888)
    return QPixmap.fromImage(qimg.copy())


@lru_cache(maxsize=64)
def make_vector_icon(kind: str, color_hex: str = "#475569", size: int = 20) -> QIcon:
    """
    Desenha ícones vetoriais minimalistas anti-serrilhados (estilo Linear / Apple / Canva),
    eliminando completamente emojis genéricos na interface.
    """
    pix = QPixmap(size * 2, size * 2)
    pix.fill(Qt.GlobalColor.transparent)

    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    pen = QPen(QColor(color_hex), 3.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)

    s = float(size * 2)
    if kind == "tag":
        path = QPainterPath()
        path.moveTo(s * 0.18, s * 0.48)
        path.lineTo(s * 0.48, s * 0.18)
        path.lineTo(s * 0.80, s * 0.18)
        path.lineTo(s * 0.80, s * 0.50)
        path.lineTo(s * 0.50, s * 0.80)
        path.closeSubpath()
        p.drawPath(path)
        p.drawEllipse(QPointF(s * 0.64, s * 0.34), s * 0.05, s * 0.05)

    elif kind == "studio":
        p.drawRoundedRect(QRectF(s * 0.16, s * 0.18, s * 0.68, s * 0.64), s * 0.12, s * 0.12)
        p.drawEllipse(QPointF(s * 0.36, s * 0.38), s * 0.07, s * 0.07)
        path = QPainterPath()
        path.moveTo(s * 0.20, s * 0.74)
        path.lineTo(s * 0.44, s * 0.52)
        path.lineTo(s * 0.60, s * 0.66)
        path.lineTo(s * 0.72, s * 0.56)
        path.lineTo(s * 0.82, s * 0.72)
        p.drawPath(path)

    elif kind == "receipt":
        path = QPainterPath()
        path.moveTo(s * 0.24, s * 0.16)
        path.lineTo(s * 0.76, s * 0.16)
        path.lineTo(s * 0.76, s * 0.84)
        path.lineTo(s * 0.63, s * 0.76)
        path.lineTo(s * 0.50, s * 0.84)
        path.lineTo(s * 0.37, s * 0.76)
        path.lineTo(s * 0.24, s * 0.84)
        path.closeSubpath()
        p.drawPath(path)
        p.drawLine(QPointF(s * 0.36, s * 0.36), QPointF(s * 0.64, s * 0.36))
        p.drawLine(QPointF(s * 0.36, s * 0.52), QPointF(s * 0.64, s * 0.52))

    elif kind == "qr":
        p.drawRoundedRect(QRectF(s * 0.18, s * 0.18, s * 0.24, s * 0.24), 4, 4)
        p.drawRoundedRect(QRectF(s * 0.58, s * 0.18, s * 0.24, s * 0.24), 4, 4)
        p.drawRoundedRect(QRectF(s * 0.18, s * 0.58, s * 0.24, s * 0.24), 4, 4)
        p.drawLine(QPointF(s * 0.58, s * 0.58), QPointF(s * 0.80, s * 0.58))
        p.drawLine(QPointF(s * 0.58, s * 0.72), QPointF(s * 0.58, s * 0.82))
        p.drawLine(QPointF(s * 0.76, s * 0.70), QPointF(s * 0.82, s * 0.82))

    elif kind == "admin":
        p.drawEllipse(QPointF(s * 0.50, s * 0.50), s * 0.16, s * 0.16)
        p.drawEllipse(QPointF(s * 0.50, s * 0.50), s * 0.32, s * 0.32)

    elif kind == "printer":
        p.drawRoundedRect(QRectF(s * 0.28, s * 0.16, s * 0.44, s * 0.22), 3, 3)
        p.drawRoundedRect(QRectF(s * 0.16, s * 0.38, s * 0.68, s * 0.32), 8, 8)
        p.drawRoundedRect(QRectF(s * 0.28, s * 0.62, s * 0.44, s * 0.24), 3, 3)

    elif kind == "stop":
        p.setBrush(QColor(color_hex))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(QRectF(s * 0.24, s * 0.24, s * 0.52, s * 0.52), 6, 6)

    elif kind == "plus":
        p.drawLine(QPointF(s * 0.50, s * 0.22), QPointF(s * 0.50, s * 0.78))
        p.drawLine(QPointF(s * 0.22, s * 0.50), QPointF(s * 0.78, s * 0.50))

    elif kind == "folder":
        path = QPainterPath()
        path.moveTo(s * 0.16, s * 0.28)
        path.lineTo(s * 0.40, s * 0.28)
        path.lineTo(s * 0.48, s * 0.36)
        path.lineTo(s * 0.84, s * 0.36)
        path.lineTo(s * 0.84, s * 0.78)
        path.lineTo(s * 0.16, s * 0.78)
        path.closeSubpath()
        p.drawPath(path)

    elif kind == "feed":
        # Papel subindo da bobina (seta para cima + base da bobina)
        p.drawLine(QPointF(s * 0.50, s * 0.68), QPointF(s * 0.50, s * 0.20))
        p.drawLine(QPointF(s * 0.30, s * 0.40), QPointF(s * 0.50, s * 0.20))
        p.drawLine(QPointF(s * 0.70, s * 0.40), QPointF(s * 0.50, s * 0.20))
        p.drawLine(QPointF(s * 0.22, s * 0.80), QPointF(s * 0.78, s * 0.80))

    elif kind == "info":
        p.drawEllipse(QPointF(s * 0.50, s * 0.50), s * 0.34, s * 0.34)
        p.drawLine(QPointF(s * 0.50, s * 0.46), QPointF(s * 0.50, s * 0.68))
        p.setBrush(QColor(color_hex))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QPointF(s * 0.50, s * 0.34), s * 0.045, s * 0.045)

    p.end()
    pix.setDevicePixelRatio(2.0)
    return QIcon(pix)


_PALETTE_CACHE: Dict[bool, QPalette] = {}
_QSS_CACHE: Dict[bool, str] = {}


def build_palette(dark: bool = False) -> QPalette:
    """Garante que TODOS os widgets e popups sigam rigorosamente o tema do app com alto contraste."""
    cached = _PALETTE_CACHE.get(bool(dark))
    if cached is not None:
        return cached
    pal = QPalette()
    if not dark:
        pal.setColor(QPalette.ColorRole.Window, QColor("#F5F7FB"))
        pal.setColor(QPalette.ColorRole.WindowText, QColor("#0F172A"))
        pal.setColor(QPalette.ColorRole.Base, QColor("#FFFFFF"))
        pal.setColor(QPalette.ColorRole.AlternateBase, QColor("#F8FAFC"))
        pal.setColor(QPalette.ColorRole.ToolTipBase, QColor("#1E293B"))
        pal.setColor(QPalette.ColorRole.ToolTipText, QColor("#FFFFFF"))
        pal.setColor(QPalette.ColorRole.Text, QColor("#0F172A"))
        pal.setColor(QPalette.ColorRole.PlaceholderText, QColor("#64748B"))
        pal.setColor(QPalette.ColorRole.Button, QColor("#F1F5F9"))
        pal.setColor(QPalette.ColorRole.ButtonText, QColor("#0F172A"))
        pal.setColor(QPalette.ColorRole.BrightText, QColor("#FFFFFF"))
        pal.setColor(QPalette.ColorRole.Highlight, QColor("#2563EB"))
        pal.setColor(QPalette.ColorRole.HighlightedText, QColor("#FFFFFF"))
        pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, QColor("#94A3B8"))
        pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.WindowText, QColor("#94A3B8"))
        pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, QColor("#94A3B8"))
    else:
        pal.setColor(QPalette.ColorRole.Window, QColor("#0D1117"))
        pal.setColor(QPalette.ColorRole.WindowText, QColor("#F8FAFC"))
        pal.setColor(QPalette.ColorRole.Base, QColor("#161B26"))
        pal.setColor(QPalette.ColorRole.AlternateBase, QColor("#1F2737"))
        pal.setColor(QPalette.ColorRole.ToolTipBase, QColor("#1E293B"))
        pal.setColor(QPalette.ColorRole.ToolTipText, QColor("#FFFFFF"))
        pal.setColor(QPalette.ColorRole.Text, QColor("#F8FAFC"))
        pal.setColor(QPalette.ColorRole.PlaceholderText, QColor("#94A3B8"))
        pal.setColor(QPalette.ColorRole.Button, QColor("#1F2737"))
        pal.setColor(QPalette.ColorRole.ButtonText, QColor("#F8FAFC"))
        pal.setColor(QPalette.ColorRole.BrightText, QColor("#FFFFFF"))
        pal.setColor(QPalette.ColorRole.Highlight, QColor("#2563EB"))
        pal.setColor(QPalette.ColorRole.HighlightedText, QColor("#FFFFFF"))
        pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, QColor("#64748B"))
        pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.WindowText, QColor("#64748B"))
        pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, QColor("#64748B"))
    _PALETTE_CACHE[bool(dark)] = pal
    return pal


class _PopupContrastFilter(QObject):
    """
    Filtro global leve que garante preenchimento de fundo opaco e paleta correta
    em qualquer janela popup do Windows 11 (QToolTip, QMenu, QComboBox, QCalendarWidget),
    evitando 100% vazamento de fundo preto do DWM.
    """

    def __init__(self, dark: bool = False) -> None:
        super().__init__()
        self.dark = dark

    def eventFilter(self, obj, event) -> bool:
        if event.type() in (QEvent.Type.Show, QEvent.Type.Polish) and isinstance(obj, QWidget):
            flags = obj.windowFlags()
            is_popup = bool(flags & (Qt.WindowType.Popup | Qt.WindowType.ToolTip))
            if is_popup and obj.isWindow():
                obj.setAutoFillBackground(True)
                obj.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
                obj.setPalette(build_palette(self.dark))
        return False


_ACTIVE_POPUP_FILTER: Optional[_PopupContrastFilter] = None


def apply_app_theme(app: QApplication, dark: bool = False) -> None:
    """Aplica estilo Fusion, esquema de cor, QPalette, QToolTip, filtro de popups e QSS de forma unificada."""
    global _ACTIVE_POPUP_FILTER
    app.setStyle("Fusion")
    try:
        app.styleHints().setColorScheme(
            Qt.ColorScheme.Dark if dark else Qt.ColorScheme.Light
        )
    except Exception:
        pass

    pal = build_palette(dark)
    app.setPalette(pal)
    QToolTip.setPalette(pal)

    if _ACTIVE_POPUP_FILTER is None:
        _ACTIVE_POPUP_FILTER = _PopupContrastFilter(dark=dark)
        app.installEventFilter(_ACTIVE_POPUP_FILTER)
    else:
        _ACTIVE_POPUP_FILTER.dark = dark

    if dark not in _QSS_CACHE:
        _QSS_CACHE[dark] = build_stylesheet(dark)
    app.setStyleSheet(_QSS_CACHE[dark])


def build_stylesheet(dark: bool = False) -> str:
    """Folha de estilo QSS moderna, limpa, arredondada e com alto contraste garantido (Claro e Escuro)."""
    from core.config_manager import get_resource_path

    ico_down = get_resource_path("assets/ui_chevron_down.png").as_posix()
    ico_up = get_resource_path("assets/ui_chevron_up.png").as_posix()
    ico_check = get_resource_path("assets/ui_check_white.png").as_posix()

    if not dark:
        bg_app = "#F5F7FB"
        bg_card = "#FFFFFF"
        bg_subtle = "#F1F5F9"
        bg_input = "#F8FAFC"
        border = "#E2E8F0"
        border_focus = "#2563EB"
        text_main = "#0F172A"
        text_muted = "#64748B"
        accent = "#2563EB"
        accent_hover = "#1D4ED8"
        accent_text = "#1D4ED8"
        accent_soft = "#EFF6FF"
        danger = "#EF4444"
        danger_hover = "#DC2626"
        well = "#E8EDF5"
        ok_bg = "#DCFCE7"
        ok_fg = "#166534"
        warn_bg = "#FEF3C7"
        warn_fg = "#92400E"
        err_bg = "#FEE2E2"
        err_fg = "#991B1B"
    else:
        bg_app = "#0D1117"
        bg_card = "#161B26"
        bg_subtle = "#1F2737"
        bg_input = "#1E2534"
        border = "#2A3447"
        border_focus = "#3B82F6"
        text_main = "#F8FAFC"
        text_muted = "#94A3B8"
        accent = "#3B82F6"
        accent_hover = "#2563EB"
        accent_text = "#60A5FA"
        accent_soft = "#1E293B"
        danger = "#EF4444"
        danger_hover = "#DC2626"
        well = "#090C12"
        ok_bg = "#14532D"
        ok_fg = "#86EFAC"
        warn_bg = "#451A03"
        warn_fg = "#FCD34D"
        err_bg = "#450A0A"
        err_fg = "#FCA5A5"

    return f"""
    QMainWindow, QDialog, QMessageBox {{
        background-color: {bg_app};
        color: {text_main};
        font-family: "Segoe UI Variable Text", "Segoe UI", sans-serif;
        font-size: 13px;
    }}
    QWidget {{
        color: {text_main};
        font-family: "Segoe UI Variable Text", "Segoe UI", sans-serif;
    }}
    QWidget#TransparentHost {{
        background: transparent;
    }}
    QMessageBox QLabel {{
        color: {text_main};
        background: transparent;
    }}
    QFrame#Sidebar {{
        background-color: {bg_card};
        border-right: 1px solid {border};
    }}
    QFrame#TopBar {{
        background-color: {bg_card};
        border-bottom: 1px solid {border};
    }}
    QFrame#Card {{
        background-color: {bg_card};
        border: 1px solid {border};
        border-radius: 18px;
    }}
    QFrame#SubtleCard {{
        background-color: {bg_subtle};
        border: 1px solid {border};
        border-radius: 14px;
    }}
    QFrame#PaperWell {{
        background-color: {well};
        border: 1px solid {border};
        border-radius: 16px;
    }}
    QFrame#PaperSheet {{
        background-color: #FFFFFF;
        border: 1px solid #CBD5E1;
        border-radius: 10px;
    }}
    QLabel#PageTitle {{
        font-size: 19px;
        font-weight: 700;
        color: {text_main};
    }}
    QLabel#SectionTitle {{
        font-size: 14px;
        font-weight: 600;
        color: {text_main};
    }}
    QLabel#Muted {{
        color: {text_muted};
        font-size: 12px;
    }}
    QLabel#Badge {{
        background-color: {accent_soft};
        color: {accent_text};
        border-radius: 10px;
        padding: 3px 10px;
        font-size: 11px;
        font-weight: 600;
    }}
    QPushButton {{
        background-color: {bg_subtle};
        color: {text_main};
        border: 1px solid {border};
        border-radius: 12px;
        padding: 8px 16px;
        font-weight: 600;
    }}
    QPushButton:hover {{
        background-color: {border};
    }}
    QPushButton:disabled {{
        color: {text_muted};
        background-color: {bg_subtle};
    }}
    QPushButton#LinkBtn {{
        background: transparent;
        border: none;
        padding: 0px;
        text-align: left;
        color: {accent_text};
        font-size: 11px;
        font-weight: 700;
    }}
    QPushButton#LinkBtn:hover {{
        text-decoration: underline;
    }}
    QPushButton#PrimaryBtn {{
        background-color: {accent};
        color: #FFFFFF;
        border: none;
        border-radius: 13px;
        padding: 10px 20px;
        font-weight: 600;
    }}
    QPushButton#PrimaryBtn:hover {{
        background-color: {accent_hover};
    }}
    QPushButton#DangerPill {{
        background-color: {danger};
        color: #FFFFFF;
        border: none;
        border-radius: 18px;
        min-height: 36px;
        padding: 0px 18px;
        font-weight: 600;
    }}
    QPushButton#DangerPill:hover {{
        background-color: {danger_hover};
    }}
    QPushButton#ConnectionPill {{
        background-color: {bg_subtle};
        color: {text_main};
        border: 1px solid {border};
        border-radius: 18px;
        min-height: 36px;
        padding: 0px 16px;
        font-weight: 600;
    }}
    QPushButton#ConnectionPill:hover {{
        border-color: {accent};
    }}
    QPushButton#NavBtn {{
        background-color: transparent;
        color: {text_muted};
        border: none;
        border-radius: 12px;
        padding: 10px 14px;
        text-align: left;
        font-size: 13px;
        font-weight: 600;
    }}
    QPushButton#NavBtn:hover {{
        background-color: {bg_subtle};
        color: {text_main};
    }}
    QPushButton#NavBtn[active="true"] {{
        background-color: {accent_soft};
        color: {accent_text};
    }}
    QPushButton#ProductCardBtn {{
        background-color: {bg_card};
        color: {text_main};
        border: 1px solid {border};
        border-radius: 16px;
        padding: 16px;
        text-align: left;
    }}
    QPushButton#ProductCardBtn:hover {{
        border: 1.5px solid {accent};
        background-color: {accent_soft};
    }}
    QPushButton#DrawerHeader {{
        background-color: transparent;
        border: none;
        border-radius: 10px;
        padding: 8px 6px;
        text-align: left;
        font-weight: 600;
        color: {text_main};
    }}
    QPushButton#DrawerHeader:hover {{
        background-color: {bg_subtle};
    }}
    QLineEdit, QPlainTextEdit, QComboBox, QSpinBox, QDoubleSpinBox, QDateEdit {{
        background-color: {bg_input};
        color: {text_main};
        border: 1px solid {border};
        border-radius: 11px;
        padding: 7px 12px;
        selection-background-color: {accent};
        selection-color: #FFFFFF;
    }}
    QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QDateEdit:focus {{
        border: 1.5px solid {border_focus};
        background-color: {bg_card};
    }}
    QComboBox {{
        combobox-popup: 0;
    }}
    QComboBox::drop-down, QDateEdit::drop-down {{
        border: none;
        width: 28px;
        background: transparent;
    }}
    QComboBox::down-arrow, QDateEdit::down-arrow {{
        image: url("{ico_down}");
        width: 14px;
        height: 14px;
    }}
    QComboBox QFrame, QComboBoxPrivateContainer {{
        background-color: {bg_card};
        color: {text_main};
        border: 1px solid {border};
        border-radius: 0px;
    }}
    QComboBox QAbstractItemView {{
        background-color: {bg_card};
        color: {text_main};
        border: 1px solid {border};
        border-radius: 0px;
        padding: 4px;
        outline: 0px;
        selection-background-color: {accent_soft};
        selection-color: {accent_text};
    }}
    QComboBox QAbstractItemView::item {{
        min-height: 30px;
        padding: 5px 12px;
        border-radius: 6px;
        color: {text_main};
        background-color: {bg_card};
    }}
    QComboBox QAbstractItemView::item:hover,
    QComboBox QAbstractItemView::item:selected {{
        background-color: {accent_soft};
        color: {accent_text};
    }}
    QSpinBox, QDoubleSpinBox {{
        padding-right: 26px;
    }}
    QSpinBox::up-button, QDoubleSpinBox::up-button {{
        subcontrol-origin: border;
        subcontrol-position: top right;
        width: 22px;
        border: none;
        border-top-right-radius: 10px;
        background: transparent;
    }}
    QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{
        image: url("{ico_up}");
        width: 11px;
        height: 11px;
    }}
    QSpinBox::down-button, QDoubleSpinBox::down-button {{
        subcontrol-origin: border;
        subcontrol-position: bottom right;
        width: 22px;
        border: none;
        border-bottom-right-radius: 10px;
        background: transparent;
    }}
    QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{
        image: url("{ico_down}");
        width: 11px;
        height: 11px;
    }}
    QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover,
    QSpinBox::down-button:hover, QDoubleSpinBox::down-button:hover {{
        background-color: {bg_subtle};
    }}
    QCheckBox {{
        spacing: 8px;
        color: {text_main};
    }}
    QCheckBox::indicator {{
        width: 18px;
        height: 18px;
        border-radius: 6px;
        border: 1.5px solid {border};
        background-color: {bg_input};
    }}
    QCheckBox::indicator:hover {{
        border-color: {accent};
    }}
    QCheckBox::indicator:checked {{
        background-color: {accent};
        border-color: {accent};
        image: url("{ico_check}");
    }}
    QCalendarWidget QWidget {{
        background-color: {bg_card};
        color: {text_main};
        alternate-background-color: {bg_subtle};
    }}
    QCalendarWidget QWidget#qt_calendar_navigationbar {{
        background-color: {accent};
        padding: 4px;
    }}
    QCalendarWidget QToolButton {{
        color: #FFFFFF;
        background-color: transparent;
        border: none;
        border-radius: 6px;
        font-weight: 600;
        padding: 4px 8px;
    }}
    QCalendarWidget QToolButton:hover {{
        background-color: rgba(255, 255, 255, 0.20);
    }}
    QCalendarWidget QSpinBox {{
        background-color: rgba(255, 255, 255, 0.22);
        color: #FFFFFF;
        border: none;
        border-radius: 6px;
        padding: 2px 8px;
    }}
    QCalendarWidget QAbstractItemView:enabled {{
        background-color: {bg_card};
        color: {text_main};
        selection-background-color: {accent};
        selection-color: #FFFFFF;
        outline: 0px;
    }}
    QCalendarWidget QAbstractItemView:disabled {{
        color: {text_muted};
    }}
    QScrollArea {{
        border: none;
        background: transparent;
    }}
    QScrollBar:vertical {{
        background: transparent;
        width: 8px;
        margin: 4px 2px;
    }}
    QScrollBar::handle:vertical {{
        background: {border};
        border-radius: 4px;
        min-height: 28px;
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
        background: transparent;
        height: 0px;
    }}
    QSlider::groove:horizontal {{
        height: 6px;
        background: {border};
        border-radius: 3px;
    }}
    QSlider::sub-page:horizontal {{
        background: {accent};
        border-radius: 3px;
    }}
    QSlider::handle:horizontal {{
        background: #FFFFFF;
        border: 2px solid {accent};
        width: 16px;
        height: 16px;
        margin: -6px 0;
        border-radius: 9px;
    }}
    QTableWidget {{
        background-color: {bg_card};
        alternate-background-color: {bg_subtle};
        color: {text_main};
        border: 1px solid {border};
        border-radius: 14px;
        gridline-color: {border};
        selection-background-color: {accent_soft};
        selection-color: {accent_text};
        outline: 0px;
    }}
    QTableWidget::item {{
        color: {text_main};
        padding: 6px 8px;
    }}
    QTableWidget::item:selected {{
        background-color: {accent_soft};
        color: {accent_text};
    }}
    QTableCornerButton::section {{
        background-color: {bg_subtle};
        border: none;
    }}
    QHeaderView::section {{
        background-color: {bg_subtle};
        color: {text_muted};
        border: none;
        padding: 8px 10px;
        font-weight: 600;
    }}
    QLabel#Hint {{
        color: {text_muted};
        font-size: 11.5px;
    }}
    QPushButton#ChipBtn {{
        padding: 0px;
        min-width: 44px;
        max-width: 56px;
        min-height: 30px;
        max-height: 30px;
        border-radius: 15px;
        font-size: 12px;
        font-weight: 600;
        background-color: {bg_card};
        color: {text_main};
    }}
    QPushButton#ChipBtn:hover {{
        border: 1px solid {accent};
        color: {accent_text};
        background-color: {accent_soft};
    }}
    QPushButton#RoundBtn {{
        padding: 0px;
        min-width: 46px;
        max-width: 46px;
        min-height: 46px;
        max-height: 46px;
        border-radius: 23px;
        font-size: 22px;
        font-weight: 600;
        background-color: {bg_card};
        color: {text_main};
    }}
    QPushButton#RoundBtn:hover {{
        border: 1px solid {accent};
        color: {accent_text};
    }}
    QLineEdit#QtyInput {{
        font-size: 26px;
        font-weight: 700;
        min-height: 44px;
        max-height: 46px;
        padding: 0px 10px;
        border-radius: 14px;
        border: 1.5px solid {border_focus};
        background-color: {bg_card};
        color: {text_main};
    }}
    /* Tooltip sempre alto contraste (estilo Canva / Linear): texto branco puro sobre grafite escuro */
    QToolTip {{
        background-color: #1E293B;
        color: #FFFFFF;
        border: 1px solid #334155;
        border-radius: 0px;
        padding: 6px 10px;
        font-size: 12px;
    }}
    QListWidget {{
        background-color: {bg_input};
        color: {text_main};
        border: 1px solid {border};
        border-radius: 12px;
        padding: 4px;
        outline: 0px;
    }}
    QListWidget::item {{
        color: {text_main};
        background-color: transparent;
        padding: 8px 10px;
        border-radius: 8px;
    }}
    QListWidget::item:hover {{
        background-color: {bg_subtle};
        color: {text_main};
    }}
    QListWidget::item:selected {{
        background-color: {accent_soft};
        color: {accent_text};
    }}
    QMenu {{
        background-color: {bg_card};
        color: {text_main};
        border: 1px solid {border};
        border-radius: 0px;
        padding: 6px;
    }}
    QMenu::item {{
        background-color: {bg_card};
        color: {text_main};
        padding: 7px 18px;
        border-radius: 6px;
    }}
    QMenu::item:selected {{
        background-color: {accent_soft};
        color: {accent_text};
    }}
    QMenu::item:disabled {{
        background-color: {bg_card};
        color: {text_muted};
    }}
    QMenu::separator {{
        height: 1px;
        background: {border};
        margin: 4px 8px;
    }}
    QTabWidget::pane {{
        background-color: {bg_card};
        border: 1px solid {border};
        border-radius: 16px;
        margin-top: 8px;
    }}
    QTabBar::tab {{
        background-color: {bg_subtle};
        color: {text_muted};
        border: 1px solid {border};
        border-radius: 11px;
        padding: 8px 16px;
        margin-right: 6px;
        font-weight: 600;
        font-size: 12.5px;
    }}
    QTabBar::tab:hover {{
        color: {text_main};
        background-color: {bg_card};
        border-color: {accent};
    }}
    QTabBar::tab:selected {{
        background-color: {accent};
        color: #FFFFFF;
        border-color: {accent};
    }}
    QLabel#StatusOkBadge {{
        background-color: {ok_bg};
        color: {ok_fg};
        border-radius: 10px;
        padding: 4px 11px;
        font-size: 11.5px;
        font-weight: 700;
    }}
    QLabel#StatusWarnBadge {{
        background-color: {warn_bg};
        color: {warn_fg};
        border-radius: 10px;
        padding: 4px 11px;
        font-size: 11.5px;
        font-weight: 700;
    }}
    QLabel#StatusErrBadge {{
        background-color: {err_bg};
        color: {err_fg};
        border-radius: 10px;
        padding: 4px 11px;
        font-size: 11.5px;
        font-weight: 700;
    }}
    """


def add_soft_shadow(widget: QWidget, blur: int = 24, alpha: int = 16) -> None:
    eff = QGraphicsDropShadowEffect(widget)
    eff.setBlurRadius(blur)
    eff.setOffset(0, 4)
    eff.setColor(QColor(15, 23, 42, alpha))
    widget.setGraphicsEffect(eff)


class CollapsibleDrawer(QFrame):
    """Menu retrátil arredondado: esconde complexidade até o usuário clicar."""

    def __init__(self, title: str, initially_open: bool = False, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self._title = title
        self._open = initially_open

        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 8, 14, 8)
        lay.setSpacing(6)

        self.header_btn = QPushButton()
        self.header_btn.setObjectName("DrawerHeader")
        self.header_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.header_btn.clicked.connect(self.toggle)
        lay.addWidget(self.header_btn)

        self.body = QWidget()
        self.body_layout = QVBoxLayout(self.body)
        self.body_layout.setContentsMargins(4, 4, 4, 8)
        self.body_layout.setSpacing(10)
        lay.addWidget(self.body)

        self._sync()

    def _sync(self) -> None:
        chevron = "▾" if self._open else "▸"
        self.header_btn.setText(f"{chevron}   {self._title}")
        self.body.setVisible(self._open)

    def toggle(self) -> None:
        self._open = not self._open
        self._sync()


class ThermalRollPreview(QFrame):
    """Pré-visualização flutuante e realista do papel térmico 58mm (48mm / 384 px úteis)."""

    def __init__(self, title: str = "Pré-visualização na bobina", parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 16)
        lay.setSpacing(10)

        hdr = QHBoxLayout()
        lbl = QLabel(title)
        lbl.setObjectName("SectionTitle")
        hdr.addWidget(lbl)
        hdr.addStretch()

        self.meta_badge = QLabel("384 px • 48 mm")
        self.meta_badge.setObjectName("Badge")
        hdr.addWidget(self.meta_badge)
        lay.addLayout(hdr)

        well = QFrame()
        well.setObjectName("PaperWell")
        well_lay = QVBoxLayout(well)
        well_lay.setContentsMargins(8, 8, 8, 8)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)

        holder = QWidget()
        holder.setObjectName("TransparentHost")
        h_lay = QVBoxLayout(holder)
        h_lay.setContentsMargins(8, 12, 8, 12)
        h_lay.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)

        self.sheet = QFrame()
        self.sheet.setObjectName("PaperSheet")
        add_soft_shadow(self.sheet, blur=20, alpha=26)
        s_lay = QVBoxLayout(self.sheet)
        s_lay.setContentsMargins(10, 12, 10, 12)

        self.img_lbl = QLabel()
        self.img_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        s_lay.addWidget(self.img_lbl)

        h_lay.addWidget(self.sheet)
        h_lay.addStretch()
        self.scroll.setWidget(holder)
        well_lay.addWidget(self.scroll)
        lay.addWidget(well, 1)

    def set_pil_image(self, img: Image.Image, preview_width: int = 290) -> None:
        w, h = img.size
        mm_w, mm_h = round(w / 8.0, 1), round(h / 8.0, 1)
        self.meta_badge.setText(f"{mm_w} × {mm_h} mm")

        pix = pil_to_qpixmap(img)
        target_w = min(max(180, preview_width), 360)
        scaled = pix.scaledToWidth(target_w, Qt.TransformationMode.SmoothTransformation)
        self.img_lbl.setPixmap(scaled)


def verify_admin_pin_qt(parent: QWidget, config_manager, on_ok: Callable[[], None]) -> None:
    if not config_manager.get("admin_pin_enabled", False):
        on_ok()
        return

    dlg = QDialog(parent)
    dlg.setWindowTitle("Acesso Administrativo")
    dlg.setFixedSize(360, 210)
    lay = QVBoxLayout(dlg)
    lay.setContentsMargins(24, 22, 24, 22)
    lay.setSpacing(12)

    t = QLabel("Área protegida por PIN")
    t.setObjectName("SectionTitle")
    lay.addWidget(t)

    sub = QLabel("Informe o PIN de administrador para continuar:")
    sub.setObjectName("Muted")
    lay.addWidget(sub)

    inp = QLineEdit()
    inp.setEchoMode(QLineEdit.EchoMode.Password)
    inp.setAlignment(Qt.AlignmentFlag.AlignCenter)
    inp.setPlaceholderText("Digite o PIN")
    lay.addWidget(inp)

    err = QLabel("")
    err.setStyleSheet("color: #EF4444; font-size: 12px;")
    lay.addWidget(err)

    btns = QHBoxLayout()
    btns.addStretch()
    b_cancel = QPushButton("Cancelar")
    b_cancel.clicked.connect(dlg.reject)
    b_ok = QPushButton("Confirmar")
    b_ok.setObjectName("PrimaryBtn")

    def check() -> None:
        if config_manager.verify_admin_pin(inp.text()):
            dlg.accept()
            on_ok()
        else:
            err.setText("PIN incorreto.")
            inp.clear()

    b_ok.clicked.connect(check)
    inp.returnPressed.connect(check)
    btns.addWidget(b_cancel)
    btns.addWidget(b_ok)
    lay.addLayout(btns)
    dlg.exec()

