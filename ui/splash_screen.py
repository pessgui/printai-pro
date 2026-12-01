import math
import time
from typing import Callable, List, Optional, Tuple

from PySide6.QtCore import QEasingCurve, QPointF, QPropertyAnimation, QRectF, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import QGraphicsDropShadowEffect, QVBoxLayout, QWidget

from core import APP_VERSION


_STAGES: List[Tuple[int, str]] = [
    (0, "Iniciando motor de impressão…"),
    (16, "Detectando impressoras (USB, Bluetooth, Wi-Fi)…"),
    (40, "Carregando produtos e validades…"),
    (64, "Preparando etiquetas de 48 × 27 mm…"),
    (86, "Aplicando tema e logo do local…"),
    (100, "Tudo pronto!"),
]

_TAPE_LABELS: List[Tuple[str, str, str]] = [
    ("MACAXEIRA", "08/12/26", "7"),
    ("FEIJÃO", "08/12/26", "7"),
    ("MAIONESE", "04/12/26", "3"),
    ("BODE", "08/12/26", "7"),
    ("PIMENTA", "31/12/26", "30"),
    ("GALINHA", "08/12/26", "7"),
]


class _AnimatedSplashCanvas(QWidget):
    """
    Réplica fiel em PySide6 nativo (60 FPS, zero WebEngine) da tela de carregamento
    Printaí Pro (760 × 520 px):
    - Glows radiais animados + malha de pontinhos com máscara radial
    - Chip superior com LED verde pulsante + versão v1.0.0
    - Logo oficial vetorial do Printaí Pro (112 × 112 px) com anéis ripple + selo verde ✓
    - Título Printaí + pílula PRO + barra com brilho shimmer + percentual
    - Esteira contínua de mini-etiquetas com fade nas bordas
    - Rodapé: avatar GP, Feito por Guilherme Pessoa, @pessgui e © 2026 Printaí Pro
    """

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedSize(760, 520)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        self._t0 = time.perf_counter()
        self._progress = 0.0
        self._done = False
        self._done_t = 0.0
        self._status_msg = _STAGES[0][1]

        # Fontes pré-carregadas para renderização 60 FPS sem alocações por frame
        self._f_chip = QFont("Segoe UI", 9, QFont.Weight.Bold)
        self._f_ver = QFont("Segoe UI", 9, QFont.Weight.Bold)
        self._f_name = QFont("Segoe UI", 34, QFont.Weight.ExtraBold)
        self._f_name.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, -1.2)
        self._f_pro = QFont("Segoe UI", 10, QFont.Weight.ExtraBold)
        self._f_pro.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.8)
        self._f_tag = QFont("Segoe UI", 11, QFont.Weight.Medium)
        self._f_meta = QFont("Segoe UI", 9, QFont.Weight.DemiBold)
        self._f_pct = QFont("Segoe UI", 9, QFont.Weight.Bold)
        self._f_lbl_title = QFont("Arial", 8, QFont.Weight.Black)
        self._f_lbl_fab = QFont("Arial", 6, QFont.Weight.Bold)
        self._f_lbl_val = QFont("Arial", 6, QFont.Weight.Bold)
        self._f_av = QFont("Segoe UI", 9, QFont.Weight.ExtraBold)
        self._f_by_sm = QFont("Segoe UI", 8, QFont.Weight.DemiBold)
        self._f_by_nm = QFont("Segoe UI", 10, QFont.Weight.Bold)
        self._f_ig = QFont("Segoe UI", 9, QFont.Weight.ExtraBold)
        self._f_copy = QFont("Segoe UI", 8, QFont.Weight.Normal)
        self._f_copy_b = QFont("Segoe UI", 8, QFont.Weight.Bold)

    def set_progress(self, fraction: float, message: Optional[str] = None) -> None:
        self._progress = max(0.0, min(1.0, float(fraction)))
        pct = int(round(self._progress * 100))
        if message:
            self._status_msg = message
        else:
            for thr, txt in _STAGES:
                if pct >= thr:
                    self._status_msg = txt
        if self._progress >= 1.0 and not self._done:
            self._done = True
            self._done_t = time.perf_counter()
        self.update()

    def paintEvent(self, _e) -> None:
        now = time.perf_counter()
        elapsed = now - self._t0
        w, h = float(self.width()), float(self.height())

        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        # 1. Cartão principal arredondado (radius 28 px) com clipping
        card_rect = QRectF(0.5, 0.5, w - 1.0, h - 1.0)
        clip = QPainterPath()
        clip.addRoundedRect(card_rect, 28.0, 28.0)
        p.save()
        p.setClipPath(clip)
        p.fillPath(clip, QColor("#FFFFFF"))

        # 2. Glows radiais suaves animados
        dx1 = 40.0 * (0.5 - 0.5 * math.cos(elapsed * math.pi / 9.0))
        dy1 = 30.0 * (0.5 - 0.5 * math.cos(elapsed * math.pi / 9.0))
        g1 = QRadialGradient(80.0 + dx1, 50.0 + dy1, 240.0)
        g1.setColorAt(0.0, QColor(147, 197, 253, 128))
        g1.setColorAt(1.0, QColor(147, 197, 253, 0))
        p.fillRect(QRectF(0, 0, w, h), g1)

        dx2 = -40.0 * (0.5 - 0.5 * math.cos(elapsed * math.pi / 11.0))
        dy2 = -30.0 * (0.5 - 0.5 * math.cos(elapsed * math.pi / 11.0))
        g2 = QRadialGradient(w - 70.0 + dx2, h - 150.0 + dy2, 220.0)
        g2.setColorAt(0.0, QColor(94, 234, 212, 85))
        g2.setColorAt(1.0, QColor(94, 234, 212, 0))
        p.fillRect(QRectF(0, 0, w, h), g2)

        # 3. Malha de pontinhos sutis com máscara elíptica atrás do hero
        p.setPen(Qt.PenStyle.NoPen)
        cx_dot, cy_dot = w * 0.5, h * 0.38
        rx_dot, ry_dot = w * 0.42, h * 0.36
        for gy in range(14, int(h - 140), 22):
            for gx in range(14, int(w - 10), 22):
                dist = math.hypot((gx - cx_dot) / rx_dot, (gy - cy_dot) / ry_dot)
                if dist < 1.0:
                    alpha = int(round((1.0 - dist) * 34))
                    if alpha > 2:
                        p.setBrush(QColor(15, 23, 42, alpha))
                        p.drawEllipse(QPointF(gx, gy), 1.15, 1.15)

        # 4. Cabeçalho superior (chip LED pulsante + versão)
        chip_rect = QRectF(24, 18, 226, 28)
        p.setPen(QPen(QColor("#E2E8F0"), 1.0))
        p.setBrush(QColor(255, 255, 255, 220))
        p.drawRoundedRect(chip_rect, 14.0, 14.0)

        led_c = QPointF(38.0, 32.0)
        led_phase = (elapsed % 1.8) / 1.8
        if led_phase < 0.7:
            pulse_r = 3.5 + (led_phase / 0.7) * 7.0
            pulse_a = int(round((1.0 - led_phase / 0.7) * 125))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(22, 163, 74, pulse_a))
            p.drawEllipse(led_c, pulse_r, pulse_r)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#16A34A"))
        p.drawEllipse(led_c, 3.5, 3.5)

        p.setFont(self._f_chip)
        p.setPen(QColor("#64748B"))
        p.drawText(QRectF(50, 18, 194, 28), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, "Mini impressoras térmicas 58 mm")

        p.setFont(self._f_ver)
        p.setPen(QColor("#64748B"))
        p.drawText(QRectF(w - 100, 18, 76, 28), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, f"v{APP_VERSION}")

        # 5. Área central: Logo oficial vetorial 112x112 + anéis ripple + selo verde ✓
        mark_sz = 112.0
        mx = (w - mark_sz) / 2.0
        my = 58.0
        mcx, mcy = mx + mark_sz / 2.0, my + mark_sz / 2.0

        # Dois anéis ripple pulsantes
        for delay in (0.4, 1.2):
            if elapsed > delay:
                rp = ((elapsed - delay) % 2.4) / 2.4
                scale = 1.0 + rp * 0.65
                alpha = int(round((1.0 - rp) * 105))
                if alpha > 2:
                    rsz = mark_sz * scale
                    p.setPen(QPen(QColor(37, 99, 235, alpha), 2.0))
                    p.setBrush(Qt.BrushStyle.NoBrush)
                    p.drawRoundedRect(
                        QRectF(mcx - rsz / 2.0, mcy - rsz / 2.0, rsz, rsz),
                        30.0 * scale,
                        30.0 * scale,
                    )

        # Pop-in suave da logo nos primeiros 0.45 s
        pop_t = min(1.0, elapsed / 0.45)
        pop_scale = 0.72 + 0.28 * (1.0 - (1.0 - pop_t) ** 3)
        p.save()
        p.translate(mcx, mcy)
        p.scale(pop_scale, pop_scale)
        p.translate(-mark_sz / 2.0, -mark_sz / 2.0)
        self._draw_official_mark(p, mark_sz)
        p.restore()

        # Selo verde ✓ ao concluir (100%)
        if self._done:
            bt = min(1.0, (now - self._done_t) / 0.35)
            # Overshoot elástico suave
            b_scale = 1.0 + 0.14 * math.sin(bt * math.pi) if bt < 1.0 else 1.0
            b_scale *= min(1.0, bt * 1.4)
            bc = QPointF(mx + mark_sz - 6.0, my + mark_sz - 6.0)
            br = 17.0 * b_scale
            p.setPen(QPen(QColor("#FFFFFF"), 3.0))
            p.setBrush(QColor("#16A34A"))
            p.drawEllipse(bc, br, br)
            if b_scale > 0.4:
                p.setPen(QPen(QColor("#FFFFFF"), 3.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
                chk = QPainterPath()
                chk.moveTo(bc.x() - 6.0 * b_scale, bc.y() + 0.5 * b_scale)
                chk.lineTo(bc.x() - 1.5 * b_scale, bc.y() + 5.0 * b_scale)
                chk.lineTo(bc.x() + 6.8 * b_scale, bc.y() - 4.5 * b_scale)
                p.drawPath(chk)

        # 6. Título "Printaí" + badge "PRO"
        fm_n = QFontMetrics(self._f_name)
        title_txt = "Printaí"
        tw = fm_n.horizontalAdvance(title_txt)
        pro_w, pro_h = 52.0, 26.0
        total_title_w = tw + 10.0 + pro_w
        tx = (w - total_title_w) / 2.0
        ty = 186.0

        p.setFont(self._f_name)
        p.setPen(QColor("#0F172A"))
        p.drawText(QRectF(tx, ty, tw + 6, 54), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, title_txt)

        pro_rect = QRectF(tx + tw + 10.0, ty + 8.0, pro_w, pro_h)
        pro_grad = QLinearGradient(pro_rect.topLeft(), pro_rect.bottomRight())
        pro_grad.setColorAt(0.0, QColor("#2563EB"))
        pro_grad.setColorAt(1.0, QColor("#1D4ED8"))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(pro_grad)
        p.drawRoundedRect(pro_rect, 8.0, 8.0)

        p.setFont(self._f_pro)
        p.setPen(QColor("#FFFFFF"))
        p.drawText(pro_rect, Qt.AlignmentFlag.AlignCenter, "PRO")

        # 7. Tagline
        p.setFont(self._f_tag)
        p.setPen(QColor("#64748B"))
        p.drawText(
            QRectF(40, 244, w - 80, 24),
            Qt.AlignmentFlag.AlignCenter,
            "Etiquetas de validade, recibos e QR Code. Sem complicação.",
        )

        # 8. Barra de progresso (340 × 8 px) com shimmer + status + %
        bar_w, bar_h = 340.0, 8.0
        bx = (w - bar_w) / 2.0
        by = 286.0

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(15, 23, 42, 23))
        p.drawRoundedRect(QRectF(bx, by, bar_w, bar_h), 4.0, 4.0)

        fill_w = bar_w * self._progress
        if fill_w > 1.0:
            fill_rect = QRectF(bx, by, fill_w, bar_h)
            fclip = QPainterPath()
            fclip.addRoundedRect(fill_rect, 4.0, 4.0)
            p.save()
            p.setClipPath(fclip)
            fgrad = QLinearGradient(bx, by, bx + bar_w, by)
            if self._done:
                fgrad.setColorAt(0.0, QColor("#22C55E"))
                fgrad.setColorAt(1.0, QColor("#16A34A"))
            else:
                fgrad.setColorAt(0.0, QColor("#2563EB"))
                fgrad.setColorAt(1.0, QColor("#60A5FA"))
            p.fillPath(fclip, fgrad)

            # Brilho shimmer correndo pela barra
            if not self._done:
                sh_pos = ((elapsed % 1.2) / 1.2) * (fill_w + 90.0) - 45.0
                sgrad = QLinearGradient(bx + sh_pos - 40.0, by, bx + sh_pos + 40.0, by)
                sgrad.setColorAt(0.0, QColor(255, 255, 255, 0))
                sgrad.setColorAt(0.5, QColor(255, 255, 255, 145))
                sgrad.setColorAt(1.0, QColor(255, 255, 255, 0))
                p.fillRect(fill_rect, sgrad)
            p.restore()

        pct_str = f"{int(round(self._progress * 100))}%"
        p.setFont(self._f_meta)
        p.setPen(QColor("#16A34A") if self._done else QColor("#64748B"))
        p.drawText(QRectF(bx, by + 14, bar_w - 46, 20), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self._status_msg)

        p.setFont(self._f_pct)
        p.setPen(QColor("#0F172A"))
        p.drawText(QRectF(bx + bar_w - 46, by + 14, 46, 20), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, pct_str)

        # 9. Esteira animada de mini-etiquetas (84 px de altura)
        tape_y = 362.0
        tape_h = 84.0
        p.fillRect(QRectF(0, tape_y, w, tape_h), QColor(15, 23, 42, 7))

        dash_pen = QPen(QColor("#E2E8F0"), 1.0, Qt.PenStyle.DashLine)
        p.setPen(dash_pen)
        p.drawLine(QPointF(0, tape_y), QPointF(w, tape_y))
        p.drawLine(QPointF(0, tape_y + tape_h), QPointF(w, tape_y + tape_h))

        self._draw_label_tape(p, w, tape_y, tape_h, elapsed)

        # 10. Rodapé com créditos (Feito por Guilherme Pessoa • @pessgui) e Copyright
        foot_y = 456.0
        # Avatar GP
        av_rect = QRectF(24, foot_y + 10, 34, 34)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#0F172A"))
        p.drawRoundedRect(av_rect, 11.0, 11.0)
        p.setFont(self._f_av)
        p.setPen(QColor("#FFFFFF"))
        p.drawText(av_rect, Qt.AlignmentFlag.AlignCenter, "GP")

        p.setFont(self._f_by_sm)
        p.setPen(QColor("#64748B"))
        p.drawText(QRectF(68, foot_y + 8, 150, 16), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "Feito por")
        p.setFont(self._f_by_nm)
        p.setPen(QColor("#0F172A"))
        p.drawText(QRectF(68, foot_y + 23, 150, 20), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "Guilherme Pessoa")

        # Pílula Instagram @pessgui
        ig_rect = QRectF(214, foot_y + 13, 102, 28)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(37, 99, 235, 28))
        p.drawRoundedRect(ig_rect, 14.0, 14.0)

        # Ícone vetorial câmera Instagram
        p.setPen(QPen(QColor("#2563EB"), 1.6))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(225, foot_y + 21, 12, 12), 3.2, 3.2)
        p.drawEllipse(QPointF(231.0, foot_y + 27.0), 2.7, 2.7)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#2563EB"))
        p.drawEllipse(QPointF(234.4, foot_y + 23.6), 0.9, 0.9)

        p.setFont(self._f_ig)
        p.setPen(QColor("#2563EB"))
        p.drawText(QRectF(241, foot_y + 13, 72, 28), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "@pessgui")

        # Copyright à direita (2 linhas)
        c_line1_b = "© 2026 Printaí Pro. "
        c_line1_r = "Todos os direitos reservados."
        fm_cb = QFontMetrics(self._f_copy_b)
        fm_cr = QFontMetrics(self._f_copy)
        w1b = fm_cb.horizontalAdvance(c_line1_b)
        w1r = fm_cr.horizontalAdvance(c_line1_r)
        rx_end = w - 24.0

        p.setFont(self._f_copy_b)
        p.setPen(QColor("#0F172A"))
        p.drawText(QRectF(rx_end - w1b - w1r, foot_y + 9, w1b + 4, 17), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, c_line1_b)
        p.setFont(self._f_copy)
        p.setPen(QColor("#64748B"))
        p.drawText(QRectF(rx_end - w1r, foot_y + 9, w1r + 2, 17), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, c_line1_r)
        p.drawText(
            QRectF(rx_end - 360, foot_y + 26, 360, 17),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            "Software de uso licenciado. Reprodução não autorizada é proibida.",
        )

        p.restore()

        # Borda externa do cartão arredondado
        p.setPen(QPen(QColor("#E2E8F0"), 1.2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(card_rect, 28.0, 28.0)
        p.end()

    def _draw_official_mark(self, p: QPainter, sz: float) -> None:
        """Desenha exatamente o ícone vetorial oficial do Printaí Pro (escala 120 -> sz)."""
        s = sz / 120.0
        p.save()
        p.scale(s, s)

        # Sombra suave da marca
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(29, 78, 216, 42))
        p.drawRoundedRect(QRectF(4, 10, 112, 112), 30, 30)

        # Fundo degradê principal
        g = QLinearGradient(0, 0, 120, 120)
        g.setColorAt(0.0, QColor("#60A5FA"))
        g.setColorAt(0.45, QColor("#2563EB"))
        g.setColorAt(1.0, QColor("#1E3A8A"))
        p.setBrush(g)
        p.drawRoundedRect(QRectF(0, 0, 120, 120), 32, 32)

        # Reflexo superior sutil
        h_grad = QLinearGradient(0, 0, 0, 65)
        h_grad.setColorAt(0.0, QColor(255, 255, 255, 88))
        h_grad.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.setBrush(h_grad)
        p.drawRoundedRect(QRectF(0, 0, 120, 120), 32, 32)

        # Papel entrando por cima
        p.setBrush(QColor(255, 255, 255, 155))
        p.drawRoundedRect(QRectF(42, 24, 36, 32), 4, 4)

        # Corpo branco da impressora
        p.setBrush(QColor("#FFFFFF"))
        p.drawRoundedRect(QRectF(24, 46, 72, 38), 11, 11)

        # Fenda azul e LED verde
        p.setBrush(QColor("#1D4ED8"))
        p.drawRoundedRect(QRectF(33, 58, 54, 5), 2.5, 2.5)
        p.setBrush(QColor("#22C55E"))
        p.drawEllipse(QPointF(84, 73), 3.2, 3.2)

        # Etiqueta saindo por baixo
        p.setPen(QPen(QColor("#1D4ED8"), 3.0))
        p.setBrush(QColor("#FFFFFF"))
        p.drawRoundedRect(QRectF(35, 76, 50, 30), 5, 5)

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#0F172A"))
        p.drawRoundedRect(QRectF(42, 83, 24, 4.5), 2.2, 2.2)
        p.drawRoundedRect(QRectF(42, 92, 36, 8.0), 3.0, 3.0)
        p.restore()

    def _draw_label_tape(self, p: QPainter, w: float, tape_y: float, tape_h: float, elapsed: float) -> None:
        """Esteira contínua de mini-etiquetas com fade elegante nas bordas esquerda e direita."""
        lbl_w, lbl_h, gap = 112.0, 62.0, 14.0
        step = lbl_w + gap
        cycle_w = step * len(_TAPE_LABELS)
        offset = (elapsed * (cycle_w / 16.0)) % cycle_w
        ly = tape_y + (tape_h - lbl_h) / 2.0

        p.save()
        p.setClipRect(QRectF(1, tape_y + 1, w - 2, tape_h - 2))

        x = -offset
        idx = 0
        while x < w + step:
            name, val_dt, days = _TAPE_LABELS[idx % len(_TAPE_LABELS)]
            rect = QRectF(x, ly, lbl_w, lbl_h)

            # Sombra da mini-etiqueta
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(15, 23, 42, 34))
            p.drawRoundedRect(rect.translated(0, 3), 7.0, 7.0)

            # Cartão branco com borda preta 1.8px
            p.setPen(QPen(QColor("#111111"), 1.8))
            p.setBrush(QColor("#FFFFFF"))
            p.drawRoundedRect(rect, 7.0, 7.0)

            # Título do produto
            p.setFont(self._f_lbl_title)
            p.setPen(QColor("#111111"))
            p.drawText(QRectF(x + 7, ly + 4, lbl_w - 14, 15), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, name)

            # Linha divisória
            p.setPen(QPen(QColor("#111111"), 1.2))
            p.drawLine(QPointF(x + 7, ly + 21), QPointF(x + lbl_w - 7, ly + 21))

            # FABRICADO
            p.setFont(self._f_lbl_fab)
            p.setPen(QColor("#111111"))
            p.drawText(QRectF(x + 7, ly + 23, lbl_w - 14, 12), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "FABRICADO 01/12/26")

            # Barra preta VAL + X DIAS
            bar = QRectF(x + 6, ly + 39, lbl_w - 12, 17)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#111111"))
            p.drawRoundedRect(bar, 3.0, 3.0)

            p.setFont(self._f_lbl_val)
            p.setPen(QColor("#FFFFFF"))
            p.drawText(QRectF(bar.x() + 4, bar.y(), bar.width() - 8, bar.height()), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, f"VAL {val_dt}")
            p.drawText(QRectF(bar.x() + 4, bar.y(), bar.width() - 8, bar.height()), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, f"{days} DIAS")

            x += step
            idx += 1

        # Máscaras de fade nas laterais (14% esquerda e direita)
        fade_w = w * 0.14
        gl = QLinearGradient(0, 0, fade_w, 0)
        gl.setColorAt(0.0, QColor(255, 255, 255, 255))
        gl.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.fillRect(QRectF(0, tape_y + 1, fade_w, tape_h - 2), gl)

        gr = QLinearGradient(w - fade_w, 0, w, 0)
        gr.setColorAt(0.0, QColor(255, 255, 255, 0))
        gr.setColorAt(1.0, QColor(255, 255, 255, 255))
        p.fillRect(QRectF(w - fade_w, tape_y + 1, fade_w, tape_h - 2), gr)

        p.restore()


class PrintaiSplashScreen(QWidget):
    """
    Janela flutuante 760 × 520 px (+ margem de sombra) que replica fielmente a tela de
    carregamento Printaí Pro com animação suave a 60 FPS durante a inicialização real.
    """

    def __init__(self, app_logo_path=None, author_badge_path=None) -> None:
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.SplashScreen,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedSize(808, 568)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 24, 24, 24)

        self.canvas = _AnimatedSplashCanvas(self)
        shadow = QGraphicsDropShadowEffect(self.canvas)
        shadow.setBlurRadius(46)
        shadow.setOffset(0, 14)
        shadow.setColor(QColor(15, 23, 42, 72))
        self.canvas.setGraphicsEffect(shadow)
        outer.addWidget(self.canvas)

        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(16)  # ~60 FPS
        self._anim_timer.timeout.connect(self._tick)
        self._anim_timer.start()

        self._target_progress = 0.0
        self._display_progress = 0.0
        self._custom_msg: Optional[str] = None
        self._fade_anim: Optional[QPropertyAnimation] = None

    def center_on_screen(self) -> None:
        scr = self.screen()
        if scr is not None:
            geo = scr.availableGeometry()
            self.move(geo.x() + (geo.width() - self.width()) // 2, geo.y() + (geo.height() - self.height()) // 2)

    def set_stage(self, progress: float, message: Optional[str] = None) -> None:
        self._target_progress = max(self._target_progress, min(1.0, float(progress)))
        self._custom_msg = message
        self.canvas.set_progress(self._display_progress, message)

    def _tick(self) -> None:
        if self._display_progress < self._target_progress:
            diff = self._target_progress - self._display_progress
            step = max(0.012, diff * 0.14)
            self._display_progress = min(self._target_progress, self._display_progress + step)
            self.canvas.set_progress(self._display_progress, self._custom_msg if self._display_progress < 0.995 else "Tudo pronto!")
        else:
            self.canvas.update()

    def fade_and_close(self, on_finished: Callable[[], None]) -> None:
        self._display_progress = 1.0
        self._target_progress = 1.0
        self.canvas.set_progress(1.0, "Tudo pronto!")
        self._fade_anim = QPropertyAnimation(self, b"windowOpacity")
        self._fade_anim.setDuration(240)
        self._fade_anim.setStartValue(1.0)
        self._fade_anim.setEndValue(0.0)
        self._fade_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        def done() -> None:
            self._anim_timer.stop()
            self.close()
            on_finished()

        self._fade_anim.finished.connect(done)
        self._fade_anim.start()
