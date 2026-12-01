import copy
import json
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from core.label_renderer import render_anvisa_rdc216_label, render_cut_line
from core.receipt_builder import ReceiptBuilder
from ui.qt_theme import CollapsibleDrawer, ThermalRollPreview, make_vector_icon


PART_NAMES = {
    "logo_header": "Cabeçalho + Logo do Estabelecimento",
    "black_bar": "Barra Preta de Destaque",
    "title": "Título Centralizado",
    "text": "Texto Livre",
    "key_value": "Linha Chave ··· Valor",
    "items_table": "Tabela de Itens e Valores",
    "total_box": "Caixa de Total",
    "box": "Caixa com Moldura",
    "divider": "Linha Divisória / Corte",
    "datetime": "Data e Hora Automática",
    "qrcode": "QR Code / Pix Manual (Opcional)",
}


class AiJsonTemplateDialog(QDialog):
    """
    Janela limpa e direta para:
    1. Colar um JSON gerado por IA (ChatGPT, Gemini, Claude) e gerar o ingresso/recibo na hora;
    2. Copiar as instruções oficiais do Printaí Pro com 1 clique para jogar na IA.
    """

    def __init__(
        self,
        parent: QWidget,
        current_blocks: List[Dict[str, Any]],
        on_apply: Callable[[List[Dict[str, Any]], str], None],
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Colar JSON / Gerar com IA — Printaí Pro")
        self.resize(940, 580)
        self._on_apply = on_apply
        self._parsed_blocks: Optional[List[Dict[str, Any]]] = None

        root = QHBoxLayout(self)
        root.setContentsMargins(20, 20, 20, 20)
        root.setSpacing(16)

        # ---------- ESQUERDA: COLAR JSON DA IA ----------
        left_card = QFrame()
        left_card.setObjectName("Card")
        l_lay = QVBoxLayout(left_card)
        l_lay.setContentsMargins(18, 16, 18, 16)
        l_lay.setSpacing(10)

        l_top = QHBoxLayout()
        lt = QLabel("1. Cole aqui o JSON gerado pela IA")
        lt.setObjectName("SectionTitle")
        l_top.addWidget(lt)
        l_top.addStretch()

        b_paste = QPushButton("Colar (Ctrl+V)")
        b_paste.setCursor(Qt.CursorShape.PointingHandCursor)
        b_paste.clicked.connect(self._paste_clipboard)
        l_top.addWidget(b_paste)

        b_cur = QPushButton("Ver JSON atual")
        b_cur.setCursor(Qt.CursorShape.PointingHandCursor)
        b_cur.clicked.connect(lambda: self.json_edit.setPlainText(json.dumps(current_blocks, indent=2, ensure_ascii=False)))
        l_top.addWidget(b_cur)

        b_clear = QPushButton("Limpar")
        b_clear.setCursor(Qt.CursorShape.PointingHandCursor)
        b_clear.clicked.connect(lambda: self.json_edit.clear())
        l_top.addWidget(b_clear)
        l_lay.addLayout(l_top)

        self.json_edit = QPlainTextEdit()
        self.json_edit.setFont(QFont("Consolas", 10))
        self.json_edit.setPlaceholderText(
            'Cole aqui a resposta JSON da IA (pode conter ```json ... ``` que o programa limpa automaticamente)...'
        )
        self.json_edit.textChanged.connect(self._validate_live)
        l_lay.addWidget(self.json_edit, 1)

        self.status_lbl = QLabel("Cole um JSON acima para validar automaticamente.")
        self.status_lbl.setObjectName("Hint")
        self.status_lbl.setWordWrap(True)
        l_lay.addWidget(self.status_lbl)

        save_row = QHBoxLayout()
        save_row.addWidget(QLabel("Salvar nos meus modelos (opcional):"))
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("Ex: Ingresso Festa Junina")
        save_row.addWidget(self.name_edit, 1)
        l_lay.addLayout(save_row)

        btns = QHBoxLayout()
        btns.addStretch()
        b_cancel = QPushButton("Fechar")
        b_cancel.clicked.connect(self.reject)
        self.btn_apply = QPushButton("Gerar Ingresso / Recibo")
        self.btn_apply.setObjectName("PrimaryBtn")
        self.btn_apply.setMinimumHeight(40)
        self.btn_apply.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_apply.clicked.connect(self._apply)
        btns.addWidget(b_cancel)
        btns.addWidget(self.btn_apply)
        l_lay.addLayout(btns)

        # ---------- DIREITA: INSTRUÇÕES PARA COPIAR E JOGAR NA IA ----------
        right_card = QFrame()
        right_card.setObjectName("Card")
        r_lay = QVBoxLayout(right_card)
        r_lay.setContentsMargins(18, 16, 18, 16)
        r_lay.setSpacing(10)

        rt = QLabel("2. Instruções para copiar e jogar na IA")
        rt.setObjectName("SectionTitle")
        r_lay.addWidget(rt)

        r_sub = QLabel(
            "Copie o guia abaixo, cole no ChatGPT, Gemini ou Claude e escreva no final o ingresso, "
            "recibo ou ficha que você quer criar. Depois cole a resposta à esquerda."
        )
        r_sub.setObjectName("Muted")
        r_sub.setWordWrap(True)
        r_lay.addWidget(r_sub)

        self.prompt_box = QPlainTextEdit()
        self.prompt_box.setReadOnly(True)
        self.prompt_box.setFont(QFont("Consolas", 9))
        self.prompt_box.setPlainText(ReceiptBuilder.ai_prompt_instructions())
        r_lay.addWidget(self.prompt_box, 1)

        self.btn_copy_guide = QPushButton("Copiar instruções para IA")
        self.btn_copy_guide.setObjectName("PrimaryBtn")
        self.btn_copy_guide.setMinimumHeight(40)
        self.btn_copy_guide.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_copy_guide.clicked.connect(self._copy_guide)
        r_lay.addWidget(self.btn_copy_guide)

        root.addWidget(left_card, 11)
        root.addWidget(right_card, 9)

        QTimer.singleShot(0, self.json_edit.setFocus)

    def _paste_clipboard(self) -> None:
        txt = QApplication.clipboard().text()
        if txt:
            self.json_edit.setPlainText(txt)

    def _copy_guide(self) -> None:
        QApplication.clipboard().setText(self.prompt_box.toPlainText())
        self.btn_copy_guide.setText("Instruções copiadas! Cole na sua IA")
        QTimer.singleShot(2800, self, lambda: self.btn_copy_guide.setText("Copiar instruções para IA"))

    def _validate_live(self) -> None:
        raw = self.json_edit.toPlainText().strip()
        if not raw:
            self._parsed_blocks = None
            self.status_lbl.setText("Cole um JSON acima para validar automaticamente.")
            self.status_lbl.setStyleSheet("")
            return
        try:
            blocks, suggested_name = ReceiptBuilder.parse_and_normalize_json(raw)
            self._parsed_blocks = blocks
            if suggested_name and not self.name_edit.text().strip():
                self.name_edit.setText(suggested_name)
            self.status_lbl.setText(f"JSON válido: {len(blocks)} parte(s) reconhecida(s) — pronto para gerar!")
            self.status_lbl.setStyleSheet("color: #059669; font-weight: 600;")
        except Exception as exc:
            self._parsed_blocks = None
            self.status_lbl.setText(f"Atenção: {exc}")
            self.status_lbl.setStyleSheet("color: #DC2626; font-weight: 600;")

    def _apply(self) -> None:
        if not self._parsed_blocks:
            try:
                blocks, suggested_name = ReceiptBuilder.parse_and_normalize_json(self.json_edit.toPlainText())
                self._parsed_blocks = blocks
                if suggested_name and not self.name_edit.text().strip():
                    self.name_edit.setText(suggested_name)
            except Exception as exc:
                QMessageBox.warning(self, "JSON inválido", str(exc))
                return
        self.accept()
        self._on_apply(self._parsed_blocks, self.name_edit.text().strip())


class TemplatesPage(QWidget):
    """
    Modelos Prontos (Contas, Notas/Recibos, Ingressos e Etiquetas ANVISA RDC 216)
    + Construtor Parte por Parte super limpo, sem poluição visual!
    """

    def __init__(self, config_manager, db_manager, printer_engine, toast_cb) -> None:
        super().__init__()
        self.config = config_manager
        self.db = db_manager
        self.printer = printer_engine
        self.toast = toast_cb

        self.blocks: List[Dict[str, Any]] = copy.deepcopy(
            ReceiptBuilder.builtin_templates()["Conta / Comanda de Mesa"]
        )

        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(45)
        self._debounce.timeout.connect(self.refresh_preview)

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(16)

        left_col = QVBoxLayout()
        left_col.setSpacing(12)

        # Seletor superior: Recibos/Contas/Ingressos vs Etiqueta ANVISA RDC 216
        top_card = QFrame()
        top_card.setObjectName("Card")
        t_lay = QHBoxLayout(top_card)
        t_lay.setContentsMargins(16, 10, 16, 10)
        t_lay.addWidget(QLabel("Modo:"))

        self.mode_combo = QComboBox()
        self.mode_combo.addItem("Contas, Notas, Ingressos e Construtor Modular", 0)
        self.mode_combo.addItem("Etiqueta Sanitária Completa — ANVISA RDC 216/2004", 1)
        self.mode_combo.currentIndexChanged.connect(self._switch_mode)
        t_lay.addWidget(self.mode_combo, 1)
        left_col.addWidget(top_card)

        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_modular_widget())
        self.stack.addWidget(self._build_anvisa_widget())
        left_col.addWidget(self.stack, 1)

        # Coluna Direita: Pré-visualização + Imprimir
        right_col = QVBoxLayout()
        right_col.setSpacing(12)
        self.preview = ThermalRollPreview("Pré-visualização na bobina")
        self.preview.setMinimumWidth(360)
        right_col.addWidget(self.preview, 1)

        act_card = QFrame()
        act_card.setObjectName("Card")
        a_lay = QHBoxLayout(act_card)
        a_lay.setContentsMargins(16, 12, 16, 12)
        a_lay.setSpacing(10)

        a_lay.addWidget(QLabel("Qtd:"))
        self.qty_spin = QSpinBox()
        self.qty_spin.setRange(1, 300)
        self.qty_spin.setValue(1)
        a_lay.addWidget(self.qty_spin)

        btn_print = QPushButton("Imprimir modelo")
        btn_print.setObjectName("PrimaryBtn")
        btn_print.setIcon(make_vector_icon("printer", "#FFFFFF", 18))
        btn_print.setMinimumHeight(42)
        btn_print.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_print.clicked.connect(self._print_current)
        a_lay.addWidget(btn_print, 1)
        right_col.addWidget(act_card)

        root.addLayout(left_col, 5)
        root.addLayout(right_col, 4)

        self._reload_parts_list(0)

    def _switch_mode(self, idx: int) -> None:
        self.stack.setCurrentIndex(idx)
        self.refresh_preview()

    # ---------------- CONSTRUTOR PARTE-POR-PARTE ----------------
    def _build_modular_widget(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        host = QWidget()
        host.setObjectName("TransparentHost")
        lay = QVBoxLayout(host)
        lay.setContentsMargins(0, 0, 4, 0)
        lay.setSpacing(12)

        # 1. Escolha rápida de Modelo Base
        preset_card = QFrame()
        preset_card.setObjectName("Card")
        p_lay = QVBoxLayout(preset_card)
        p_lay.setContentsMargins(16, 14, 16, 14)
        p_lay.setSpacing(10)

        hdr = QHBoxLayout()
        hdr.setSpacing(6)
        lbl = QLabel("Modelos prontos")
        lbl.setObjectName("SectionTitle")
        hdr.addWidget(lbl)
        hdr.addStretch()

        b_ai = QPushButton("Colar JSON / IA")
        b_ai.setObjectName("PrimaryBtn")
        b_ai.setCursor(Qt.CursorShape.PointingHandCursor)
        b_ai.clicked.connect(self._open_ai_json_dialog)
        hdr.addWidget(b_ai)
        p_lay.addLayout(hdr)

        json_row = QHBoxLayout()
        json_row.setSpacing(6)
        self.btn_saved = QPushButton("Meus salvos")
        self.btn_saved.setCursor(Qt.CursorShape.PointingHandCursor)
        self._rebuild_saved_menu()
        json_row.addWidget(self.btn_saved)

        b_load = QPushButton("Abrir JSON")
        b_load.setCursor(Qt.CursorShape.PointingHandCursor)
        b_load.clicked.connect(self._import_json)
        json_row.addWidget(b_load)

        b_save = QPushButton("Salvar JSON")
        b_save.setCursor(Qt.CursorShape.PointingHandCursor)
        b_save.clicked.connect(self._export_json)
        json_row.addWidget(b_save)
        json_row.addStretch()
        p_lay.addLayout(json_row)

        pills = QHBoxLayout()
        pills.setSpacing(6)
        short_names = [
            ("Conta / Comanda", "Conta / Comanda de Mesa"),
            ("Nota / Recibo", "Nota / Recibo Comercial"),
            ("Ingresso", "Ingresso / Vale Evento"),
            ("Maquininha", "Comprovante Rápido (Maquininha)"),
        ]
        for short, key in short_names:
            b = QPushButton(short)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _c=False, k=key: self._load_preset(k))
            pills.addWidget(b)

        b_blank = QPushButton("Em branco")
        b_blank.clicked.connect(self._clear_blocks)
        pills.addWidget(b_blank)
        p_lay.addLayout(pills)
        lay.addWidget(preset_card)

        # 2. Lista de Partes + Menu Popup "+ Adicionar Parte"
        list_card = QFrame()
        list_card.setObjectName("Card")
        l_lay = QVBoxLayout(list_card)
        l_lay.setContentsMargins(16, 14, 16, 14)
        l_lay.setSpacing(8)

        l_hdr = QHBoxLayout()
        t_parts = QLabel("Estrutura parte por parte")
        t_parts.setObjectName("SectionTitle")
        l_hdr.addWidget(t_parts)
        l_hdr.addStretch()

        btn_add = QPushButton("Adicionar parte")
        btn_add.setObjectName("PrimaryBtn")
        btn_add.setCursor(Qt.CursorShape.PointingHandCursor)
        self._attach_add_menu(btn_add)
        l_hdr.addWidget(btn_add)
        l_lay.addLayout(l_hdr)

        self.parts_list = QListWidget()
        self.parts_list.setMaximumHeight(165)
        self.parts_list.currentRowChanged.connect(self._on_part_selected)
        l_lay.addWidget(self.parts_list)

        ord_row = QHBoxLayout()
        b_up = QPushButton("Subir ▲")
        b_up.clicked.connect(lambda: self._move_part(-1))
        b_dn = QPushButton("Descer ▼")
        b_dn.clicked.connect(lambda: self._move_part(1))
        b_rm = QPushButton("Remover parte")
        b_rm.clicked.connect(self._remove_part)
        ord_row.addWidget(b_up)
        ord_row.addWidget(b_dn)
        ord_row.addStretch()
        ord_row.addWidget(b_rm)
        l_lay.addLayout(ord_row)
        lay.addWidget(list_card)

        # 3. Editor limpo da parte selecionada
        self.editor_card = QFrame()
        self.editor_card.setObjectName("Card")
        self.editor_lay = QVBoxLayout(self.editor_card)
        self.editor_lay.setContentsMargins(16, 14, 16, 14)
        lay.addWidget(self.editor_card)

        # 4. Área compacta de Instruções para copiar e jogar em uma IA
        ai_drawer = CollapsibleDrawer("Instruções para gerar ingressos e recibos com IA", initially_open=False)
        ai_desc = QLabel(
            "Copie o manual técnico abaixo e cole no ChatGPT, Gemini ou Claude junto com o seu pedido. "
            "Depois clique em “Colar JSON / IA” acima para gerar o documento pronto para imprimir."
        )
        ai_desc.setObjectName("Muted")
        ai_desc.setWordWrap(True)
        ai_drawer.body_layout.addWidget(ai_desc)

        self.inline_ai_prompt = QPlainTextEdit()
        self.inline_ai_prompt.setReadOnly(True)
        self.inline_ai_prompt.setFixedHeight(145)
        self.inline_ai_prompt.setFont(QFont("Consolas", 9))
        self.inline_ai_prompt.setPlainText(ReceiptBuilder.ai_prompt_instructions())
        ai_drawer.body_layout.addWidget(self.inline_ai_prompt)

        ai_btn_row = QHBoxLayout()
        self.btn_inline_copy = QPushButton("Copiar instruções para IA")
        self.btn_inline_copy.setObjectName("PrimaryBtn")
        self.btn_inline_copy.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_inline_copy.clicked.connect(self._copy_inline_ai_instructions)
        ai_btn_row.addWidget(self.btn_inline_copy)

        b_open_paste = QPushButton("Colar JSON gerado")
        b_open_paste.setCursor(Qt.CursorShape.PointingHandCursor)
        b_open_paste.clicked.connect(self._open_ai_json_dialog)
        ai_btn_row.addWidget(b_open_paste)
        ai_btn_row.addStretch()
        ai_drawer.body_layout.addLayout(ai_btn_row)
        lay.addWidget(ai_drawer)

        lay.addStretch()
        scroll.setWidget(host)
        return scroll

    def _attach_add_menu(self, btn: QPushButton) -> None:
        menu = QMenu(btn)
        templates = [
            ("Cabeçalho + Logo", {"type": "logo_header", "title": "", "subtitle": ""}),
            ("Barra Preta de Destaque", {"type": "black_bar", "text": "DESTAQUE"}),
            ("Título Centralizado", {"type": "title", "text": "TÍTULO"}),
            ("Texto Livre", {"type": "text", "text": "Texto aqui...", "align": "left", "bold": False}),
            ("Linha Chave ··· Valor", {"type": "key_value", "key": "Mesa", "value": "01", "bold": True}),
            ("Tabela de Itens e Preços", {"type": "items_table", "items": [{"qty": 1, "name": "Item", "price": 10.0}]}),
            ("Caixa de Total", {"type": "total_box", "label": "TOTAL", "value": "AUTO", "service_pct": 0, "discount": 0}),
            ("Caixa com Moldura", {"type": "box", "text": "Observação"}),
            ("Linha Tracejada", {"type": "divider", "style": "dashed"}),
            ("Linha de Corte (✂)", {"type": "divider", "style": "cut"}),
            ("Data e Hora Atual", {"type": "datetime", "prefix": "Emissão:"}),
            ("QR Code / Pix Manual (Opcional)", {"type": "qrcode", "data": "Cole link ou Pix Copia e Cola", "caption": "", "box_size": 5}),
        ]
        for label, proto in templates:
            act = menu.addAction(label)
            act.triggered.connect(lambda _c=False, b=proto: self._add_block(copy.deepcopy(b)))
        btn.setMenu(menu)

    # ---------------- FORMULÁRIO ANVISA RDC 216/2004 ----------------
    def _build_anvisa_widget(self) -> QWidget:
        card = QFrame()
        card.setObjectName("Card")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(18, 18, 18, 18)
        lay.setSpacing(10)

        t = QLabel("Etiqueta de Controle Sanitário — ANVISA RDC 216/2004")
        t.setObjectName("SectionTitle")
        lay.addWidget(t)

        self.anv_op = QComboBox()
        self.anv_op.addItems(["MANIPULAÇÃO / PREPARO", "FRACIONAMENTO / PÓS-ABERTURA"])
        self.anv_op.currentTextChanged.connect(lambda _t: self._debounce.start())
        lay.addWidget(self.anv_op)

        lay.addWidget(QLabel("Alimento / Produto"))
        self.anv_prod = QLineEdit("Molho Artesanal da Casa")
        self.anv_prod.textChanged.connect(lambda _t: self._debounce.start())
        lay.addWidget(self.anv_prod)

        r1 = QHBoxLayout()
        v1 = QVBoxLayout()
        v1.addWidget(QLabel("Data e hora do preparo"))
        self.anv_dt = QLineEdit(datetime.now().strftime("%d/%m/%Y %H:%M"))
        self.anv_dt.textChanged.connect(lambda _t: self._debounce.start())
        v1.addWidget(self.anv_dt)
        r1.addLayout(v1, 2)

        v2 = QVBoxLayout()
        v2.addWidget(QLabel("Validade (dias)"))
        self.anv_days = QSpinBox()
        self.anv_days.setRange(0, 365)
        self.anv_days.setValue(3)
        self.anv_days.valueChanged.connect(lambda _v: self._debounce.start())
        v2.addWidget(self.anv_days)
        r1.addLayout(v2, 1)
        lay.addLayout(r1)

        lay.addWidget(QLabel("Condição de conservação"))
        self.anv_storage = QComboBox()
        self.anv_storage.addItems([
            "REFRIGERADO (ATÉ 4°C)",
            "CONGELADO (-18°C OU MENOS)",
            "TEMPERATURA AMBIENTE",
            "ESTUFA QUENTE (ACIMA DE 60°C)",
        ])
        self.anv_storage.currentTextChanged.connect(lambda _t: self._debounce.start())
        lay.addWidget(self.anv_storage)

        r2 = QHBoxLayout()
        vr = QVBoxLayout()
        vr.addWidget(QLabel("Responsável"))
        self.anv_resp = QLineEdit("Equipe Cozinha")
        self.anv_resp.textChanged.connect(lambda _t: self._debounce.start())
        vr.addWidget(self.anv_resp)
        r2.addLayout(vr)

        vb = QVBoxLayout()
        vb.addWidget(QLabel("Peso / Lote (opcional)"))
        self.anv_batch = QLineEdit()
        self.anv_batch.setPlaceholderText("Ex: 2 kg • Lote 04")
        self.anv_batch.textChanged.connect(lambda _t: self._debounce.start())
        vb.addWidget(self.anv_batch)
        r2.addLayout(vb)
        lay.addLayout(r2)

        lay.addStretch()
        return card

    # ---------------- LÓGICA DE EDIÇÃO DE BLOCOS ----------------
    def _load_preset(self, key: str) -> None:
        self.blocks = copy.deepcopy(ReceiptBuilder.builtin_templates()[key])
        self._reload_parts_list(0)

    def _clear_blocks(self) -> None:
        self.blocks = [{"type": "logo_header", "title": "", "subtitle": ""}]
        self._reload_parts_list(0)

    def _add_block(self, blk: Dict[str, Any]) -> None:
        self.blocks.append(blk)
        self._reload_parts_list(len(self.blocks) - 1)

    def _move_part(self, delta: int) -> None:
        idx = self.parts_list.currentRow()
        nxt = idx + delta
        if 0 <= idx < len(self.blocks) and 0 <= nxt < len(self.blocks):
            self.blocks[idx], self.blocks[nxt] = self.blocks[nxt], self.blocks[idx]
            self._reload_parts_list(nxt)

    def _remove_part(self) -> None:
        idx = self.parts_list.currentRow()
        if 0 <= idx < len(self.blocks):
            self.blocks.pop(idx)
            self._reload_parts_list(max(0, idx - 1))

    def _reload_parts_list(self, select_idx: int = 0) -> None:
        self.parts_list.blockSignals(True)
        self.parts_list.clear()
        for i, b in enumerate(self.blocks):
            kind = PART_NAMES.get(b.get("type", "text"), b.get("type", "Bloco"))
            hint = str(b.get("text") or b.get("key") or b.get("label") or "").replace("\n", " ")[:26]
            txt = f"{i + 1}.  {kind}" + (f"  —  {hint}" if hint else "")
            self.parts_list.addItem(QListWidgetItem(txt))
        self.parts_list.blockSignals(False)

        if self.blocks:
            safe = max(0, min(len(self.blocks) - 1, select_idx))
            self.parts_list.setCurrentRow(safe)
            self._on_part_selected(safe)
        else:
            self._on_part_selected(-1)
        self.refresh_preview()

    @staticmethod
    def _clear_layout(layout) -> None:
        while layout.count():
            it = layout.takeAt(0)
            w = it.widget()
            if w is not None:
                w.deleteLater()
            elif it.layout() is not None:
                TemplatesPage._clear_layout(it.layout())
                it.layout().deleteLater()

    def _on_part_selected(self, idx: int) -> None:
        self._clear_layout(self.editor_lay)

        if not (0 <= idx < len(self.blocks)):
            lbl = QLabel("Selecione ou adicione uma parte acima.")
            lbl.setObjectName("Muted")
            self.editor_lay.addWidget(lbl)
            return

        blk = self.blocks[idx]
        tp = blk.get("type", "text")
        hdr = QLabel(f"Editando: {PART_NAMES.get(tp, tp)}")
        hdr.setObjectName("SectionTitle")
        self.editor_lay.addWidget(hdr)

        if tp == "logo_header":
            e1 = QLineEdit(blk.get("title", ""))
            e1.setPlaceholderText("Título (deixe vazio para usar o nome do estabelecimento)")
            e1.textChanged.connect(lambda v: self._upd(blk, "title", v))
            e2 = QLineEdit(blk.get("subtitle", ""))
            e2.setPlaceholderText("Subtítulo opcional")
            e2.textChanged.connect(lambda v: self._upd(blk, "subtitle", v))
            self.editor_lay.addWidget(e1)
            self.editor_lay.addWidget(e2)

        elif tp in ("black_bar", "title", "box"):
            e = QLineEdit(blk.get("text", ""))
            e.setPlaceholderText("Texto ({NUM} insere numeração sequencial)")
            e.textChanged.connect(lambda v: self._upd(blk, "text", v))
            self.editor_lay.addWidget(e)

        elif tp == "text":
            pt = QPlainTextEdit(blk.get("text", ""))
            pt.setFixedHeight(78)
            pt.textChanged.connect(lambda: self._upd(blk, "text", pt.toPlainText()))
            self.editor_lay.addWidget(pt)
            opt_row = QHBoxLayout()
            cb = QComboBox()
            cb.addItem("Alinhar à esquerda", "left")
            cb.addItem("Centralizar", "center")
            cb.addItem("Alinhar à direita", "right")
            cb.setCurrentIndex({"left": 0, "center": 1, "right": 2}.get(blk.get("align", "left"), 0))
            cb.currentIndexChanged.connect(lambda _i: self._upd(blk, "align", cb.currentData()))
            opt_row.addWidget(cb, 1)
            chk_b = QCheckBox("Negrito")
            chk_b.setChecked(bool(blk.get("bold", False)))
            chk_b.toggled.connect(lambda v: self._upd(blk, "bold", bool(v)))
            opt_row.addWidget(chk_b)
            self.editor_lay.addLayout(opt_row)

        elif tp == "key_value":
            ek = QLineEdit(blk.get("key", ""))
            ek.setPlaceholderText("Campo (ex: Mesa)")
            ek.textChanged.connect(lambda v: self._upd(blk, "key", v))
            ev = QLineEdit(blk.get("value", ""))
            ev.setPlaceholderText("Valor (ex: 04)")
            ev.textChanged.connect(lambda v: self._upd(blk, "value", v))
            chk_b = QCheckBox("Destacar em negrito")
            chk_b.setChecked(bool(blk.get("bold", False)))
            chk_b.toggled.connect(lambda v: self._upd(blk, "bold", bool(v)))
            self.editor_lay.addWidget(ek)
            self.editor_lay.addWidget(ev)
            self.editor_lay.addWidget(chk_b)

        elif tp == "items_table":
            hint = QLabel("Um item por linha:  Quantidade ; Nome do item ; Preço unitário")
            hint.setObjectName("Muted")
            self.editor_lay.addWidget(hint)
            pt = QPlainTextEdit()
            pt.setFixedHeight(96)
            lines = [f"{it.get('qty', 1)} ; {it.get('name', 'Item')} ; {it.get('price', 0):.2f}" for it in blk.get("items", [])]
            pt.setPlainText("\n".join(lines))

            def sync_items() -> None:
                res = []
                for ln in pt.toPlainText().splitlines():
                    if not ln.strip():
                        continue
                    parts = [x.strip() for x in ln.split(";")]
                    if len(parts) >= 3:
                        try:
                            q = float(parts[0].replace(",", "."))
                        except ValueError:
                            q = 1.0
                        try:
                            pr = float(parts[2].replace("R$", "").replace(",", ".").strip())
                        except ValueError:
                            pr = 0.0
                        res.append({"qty": q, "name": parts[1], "price": pr})
                    else:
                        res.append({"qty": 1, "name": ln.strip(), "price": 0.0})
                blk["items"] = res
                self._debounce.start()

            pt.textChanged.connect(sync_items)
            self.editor_lay.addWidget(pt)

        elif tp == "total_box":
            el = QLineEdit(blk.get("label", "TOTAL"))
            el.textChanged.connect(lambda v: self._upd(blk, "label", v))
            ev = QLineEdit(str(blk.get("value", "AUTO")))
            ev.setPlaceholderText("Digite 'AUTO' para somar a tabela ou um valor fixo")
            ev.textChanged.connect(lambda v: self._upd(blk, "value", v))
            self.editor_lay.addWidget(el)
            self.editor_lay.addWidget(ev)

        elif tp == "divider":
            cb = QComboBox()
            cb.addItem("Tracejada (----)", "dashed")
            cb.addItem("Pontilhada (····)", "dotted")
            cb.addItem("Dupla (====)", "double")
            cb.addItem("Guia de corte (✂)", "cut")
            cur_s = blk.get("style", "dashed")
            idx_s = {"dashed": 0, "dotted": 1, "double": 2, "cut": 3}.get(cur_s, 0)
            cb.setCurrentIndex(idx_s)
            cb.currentIndexChanged.connect(lambda _i: self._upd(blk, "style", cb.currentData()))
            self.editor_lay.addWidget(cb)

        elif tp == "datetime":
            ep = QLineEdit(blk.get("prefix", "Emissão:"))
            ep.setPlaceholderText("Prefixo antes da data/hora (ex: Emissão:, Data:)")
            ep.textChanged.connect(lambda v: self._upd(blk, "prefix", v))
            self.editor_lay.addWidget(ep)

        elif tp == "qrcode":
            ed = QLineEdit(blk.get("data", ""))
            ed.setPlaceholderText("Link ou código Pix Copia e Cola manual")
            ed.textChanged.connect(lambda v: self._upd(blk, "data", v))
            ec = QLineEdit(blk.get("caption", ""))
            ec.setPlaceholderText("Legenda opcional")
            ec.textChanged.connect(lambda v: self._upd(blk, "caption", v))
            self.editor_lay.addWidget(ed)
            self.editor_lay.addWidget(ec)

    def _upd(self, blk: Dict[str, Any], k: str, v: Any) -> None:
        blk[k] = v
        row = self.parts_list.currentRow()
        if 0 <= row < self.parts_list.count() and 0 <= row < len(self.blocks) and self.blocks[row] is blk:
            kind = PART_NAMES.get(blk.get("type", "text"), blk.get("type", "Bloco"))
            hint = str(blk.get("text") or blk.get("key") or blk.get("label") or blk.get("prefix") or "").replace("\n", " ")[:26]
            self.parts_list.item(row).setText(f"{row + 1}.  {kind}" + (f"  —  {hint}" if hint else ""))
        self._debounce.start()

    # ---------------- RENDER & IMPRESSÃO ----------------
    def _build_anvisa_img(self):
        try:
            dt = datetime.strptime(self.anv_dt.text().strip(), "%d/%m/%Y %H:%M")
        except ValueError:
            dt = datetime.now()
        author_note = "Sistema Printaí Pro • @pessgui" if self.config.get("print_author_footer_when_no_logo", True) else ""
        return render_anvisa_rdc216_label(
            product_name=self.anv_prod.text(),
            prep_datetime=dt,
            validity_days=int(self.anv_days.value()),
            storage_condition=self.anv_storage.currentText(),
            operation_type=self.anv_op.currentText(),
            responsible=self.anv_resp.text(),
            batch_or_weight=self.anv_batch.text(),
            width_dots=int(self.config.get("paper_width_dots", 384)),
            business_logo_path=self.config.get("business_logo_path", ""),
            business_name=self.config.get("business_name", ""),
            author_footer_if_no_logo=author_note,
        )

    def _build_modular_img(self, seq: int = 1):
        author_note = "Sistema Printaí Pro • @pessgui" if self.config.get("print_author_footer_when_no_logo", True) else ""
        return ReceiptBuilder.render_blocks(
            blocks=self.blocks,
            width_dots=int(self.config.get("paper_width_dots", 384)),
            business_logo_path=self.config.get("business_logo_path", ""),
            business_name=self.config.get("business_name", ""),
            business_doc=self.config.get("business_doc", ""),
            business_phone=self.config.get("business_phone", ""),
            business_address=self.config.get("business_address", ""),
            author_footer_if_no_logo=author_note,
            ticket_seq_number=seq,
        )

    def refresh_preview(self) -> None:
        img = self._build_anvisa_img() if self.stack.currentIndex() == 1 else self._build_modular_img(1)
        self.preview.set_pil_image(img, preview_width=295)

    def _print_current(self) -> None:
        qty = int(self.qty_spin.value())
        if self.stack.currentIndex() == 1:
            img = self._build_anvisa_img()
            cut = render_cut_line(int(self.config.get("paper_width_dots", 384)))
            self.printer.submit_images_job(
                images=[img],
                job_type="Etiqueta ANVISA",
                title=f"ANVISA: {self.anv_prod.text()[:22]}",
                copies=qty,
                is_adhesive_batch=True,
                cut_line_image=cut,
                on_complete=lambda ok, msg: self.toast(msg, "success" if ok else "error"),
            )
            return

        if "{NUM}" in json.dumps(self.blocks) and qty > 1:
            pages = [self._build_modular_img(i + 1) for i in range(qty)]
            self.printer.submit_images_job(
                images=pages,
                job_type="Ingresso / Recibo",
                title=f"Lote Numerado ({qty}x)",
                copies=1,
                on_complete=lambda ok, msg: self.toast(msg, "success" if ok else "error"),
            )
        else:
            img = self._build_modular_img(1)
            self.printer.submit_images_job(
                images=[img],
                job_type="Recibo / Modelo",
                title="Comprovante / Modelo",
                copies=qty,
                on_complete=lambda ok, msg: self.toast(msg, "success" if ok else "error"),
            )

    def _copy_inline_ai_instructions(self) -> None:
        QApplication.clipboard().setText(ReceiptBuilder.ai_prompt_instructions())
        self.btn_inline_copy.setText("Copiado! Cole na sua IA")
        self.toast("Instruções para IA copiadas!", "success")
        QTimer.singleShot(2500, self, lambda: self.btn_inline_copy.setText("Copiar instruções para IA"))

    def _open_ai_json_dialog(self) -> None:
        def on_apply(blocks: List[Dict[str, Any]], save_name: str) -> None:
            self.blocks = copy.deepcopy(blocks)
            self._reload_parts_list(0)
            if save_name:
                self.db.save_custom_template(save_name, "Personalizado", self.blocks)
                self._rebuild_saved_menu()
                self.toast(f"Modelo '{save_name}' gerado e salvo!", "success")
            else:
                self.toast(f"Modelo gerado com {len(blocks)} partes — pronto para imprimir!", "success")

        dlg = AiJsonTemplateDialog(self, self.blocks, on_apply=on_apply)
        dlg.exec()

    def _rebuild_saved_menu(self) -> None:
        menu = QMenu(self.btn_saved)
        saved = self.db.list_custom_templates()
        if not saved:
            empty_act = menu.addAction("Nenhum modelo salvo ainda")
            empty_act.setEnabled(False)
        else:
            for item in saved:
                act = menu.addAction(f"Abrir: {item['name']}")
                act.triggered.connect(lambda _c=False, blks=item["blocks"], n=item["name"]: self._load_saved(blks, n))
            menu.addSeparator()
            del_menu = menu.addMenu("Excluir modelo salvo")
            for item in saved:
                d_act = del_menu.addAction(item["name"])
                d_act.triggered.connect(lambda _c=False, tid=item["id"], n=item["name"]: self._delete_saved(tid, n))
        self.btn_saved.setMenu(menu)

    def _load_saved(self, blocks: List[Dict[str, Any]], name: str) -> None:
        self.blocks = copy.deepcopy(blocks)
        self._reload_parts_list(0)
        self.toast(f"Modelo '{name}' carregado!", "info")

    def _delete_saved(self, template_id: int, name: str) -> None:
        if QMessageBox.question(self, "Excluir modelo", f"Remover o modelo salvo '{name}'?") == QMessageBox.StandardButton.Yes:
            self.db.delete_custom_template(template_id)
            self._rebuild_saved_menu()
            self.toast(f"Modelo '{name}' removido.", "info")

    def _export_json(self) -> None:
        fp, _ = QFileDialog.getSaveFileName(self, "Salvar modelo JSON", "", "JSON (*.json)")
        if fp:
            try:
                Path(fp).write_text(json.dumps(self.blocks, indent=2, ensure_ascii=False), encoding="utf-8")
                self.toast("Modelo JSON salvo com sucesso!", "success")
            except Exception as exc:
                QMessageBox.warning(self, "Erro ao salvar JSON", str(exc))

    def _import_json(self) -> None:
        fp, _ = QFileDialog.getOpenFileName(self, "Abrir modelo JSON", "", "JSON (*.json);;Todos (*.*)")
        if fp:
            try:
                raw = Path(fp).read_text(encoding="utf-8")
                blocks, suggested_name = ReceiptBuilder.parse_and_normalize_json(raw)
                self.blocks = blocks
                self._reload_parts_list(0)
                label = f" '{suggested_name}'" if suggested_name else ""
                self.toast(f"JSON{label} carregado ({len(blocks)} partes)!", "success")
            except Exception as exc:
                QMessageBox.warning(self, "Erro ao importar JSON", str(exc))

