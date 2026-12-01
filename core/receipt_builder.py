import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from PIL import Image, ImageDraw

from core.document_processor import (
    generate_qr_image,
    load_font,
    load_prepared_thermal_logo,
    wrap_text_pixels,
)


def _parse_money(val: Any) -> float:
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val or "0").strip().replace("R$", "").replace(" ", "")
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return float(s)
    except Exception:
        return 0.0


def format_brl(value: float) -> str:
    formatted = f"{value:,.2f}"
    return "R$ " + formatted.replace(",", "X").replace(".", ",").replace("X", ".")


class ReceiptBuilder:
    """
    Renderiza Recibos, Contas/Comandas, Notas Comerciais e Ingressos a partir de um
    esquema modular de blocos ('parte por parte') com 100% de fidelidade PT-BR em 384 px.
    """

    @staticmethod
    def render_blocks(
        blocks: List[Dict[str, Any]],
        width_dots: int = 384,
        business_logo_path: str = "",
        business_name: str = "",
        business_doc: str = "",
        business_phone: str = "",
        business_address: str = "",
        author_footer_if_no_logo: str = "",
        ticket_seq_number: Optional[int] = None,
    ) -> Image.Image:
        w = max(240, (int(width_dots) // 8) * 8)
        pad = 10
        usable_w = w - (pad * 2)

        f_title = load_font(22, bold=True)
        f_sub = load_font(15, bold=True)
        f_body = load_font(16, bold=False, mono=True)
        f_bold = load_font(16, bold=True, mono=True)
        f_small = load_font(13, bold=False)
        f_total_lbl = load_font(16, bold=True)
        f_total_val = load_font(24, bold=True)
        f_tiny = load_font(11, bold=False)

        scratch = ImageDraw.Draw(Image.new("L", (w, 30), 255))
        sections: List[Image.Image] = []
        running_items_total = 0.0
        has_business_logo_rendered = False

        for blk in blocks:
            b_type = blk.get("type", "text")

            if b_type == "logo_header":
                sub_secs: List[Image.Image] = []
                if business_logo_path:
                    bw_logo = load_prepared_thermal_logo(business_logo_path, max_w=min(230, usable_w), max_h=88)
                    if bw_logo is not None:
                        l_sec = Image.new("L", (w, bw_logo.height + 8), 255)
                        l_sec.paste(bw_logo, ((w - bw_logo.width) // 2, 4))
                        sub_secs.append(l_sec)
                        has_business_logo_rendered = True

                custom_title = (blk.get("title") or business_name or "").strip()
                info_lines: List[str] = []
                if business_doc.strip():
                    info_lines.append(f"CNPJ/CPF: {business_doc.strip()}")
                if business_phone.strip():
                    info_lines.append(f"Tel: {business_phone.strip()}")
                if business_address.strip():
                    info_lines.append(business_address.strip())
                extra_sub = (blk.get("subtitle") or "").strip()
                if extra_sub:
                    info_lines.append(extra_sub)

                if custom_title:
                    t_lines = wrap_text_pixels(scratch, custom_title.upper(), f_title, usable_w)
                    t_sec = Image.new("L", (w, len(t_lines) * 26 + 4), 255)
                    d = ImageDraw.Draw(t_sec)
                    cy = 2
                    for ln in t_lines:
                        bb = d.textbbox((0, 0), ln, font=f_title)
                        d.text(((w - (bb[2] - bb[0])) // 2, cy), ln, font=f_title, fill=0)
                        cy += 26
                    sub_secs.append(t_sec)

                if info_lines:
                    wrapped_info: List[str] = []
                    for il in info_lines:
                        wrapped_info.extend(wrap_text_pixels(scratch, il, f_small, usable_w))
                    i_sec = Image.new("L", (w, len(wrapped_info) * 18 + 6), 255)
                    d = ImageDraw.Draw(i_sec)
                    cy = 2
                    for ln in wrapped_info:
                        bb = d.textbbox((0, 0), ln, font=f_small)
                        d.text(((w - (bb[2] - bb[0])) // 2, cy), ln, font=f_small, fill=0)
                        cy += 18
                    sub_secs.append(i_sec)

                sections.extend(sub_secs)

            elif b_type == "black_bar":
                txt = (blk.get("text") or "DESTAQUE").strip().upper()
                if ticket_seq_number is not None and "{NUM}" in txt:
                    txt = txt.replace("{NUM}", f"#{ticket_seq_number:04d}")
                lines = wrap_text_pixels(scratch, txt, f_sub, usable_w - 16)
                bh = len(lines) * 22 + 12
                sec = Image.new("L", (w, bh + 6), 255)
                d = ImageDraw.Draw(sec)
                d.rounded_rectangle((pad, 3, w - pad, bh + 2), radius=6, fill=0)
                cy = 8
                for ln in lines:
                    bb = d.textbbox((0, 0), ln, font=f_sub)
                    d.text(((w - (bb[2] - bb[0])) // 2, cy), ln, font=f_sub, fill=255)
                    cy += 22
                sections.append(sec)

            elif b_type == "title":
                txt = (blk.get("text") or "").strip()
                if ticket_seq_number is not None and "{NUM}" in txt:
                    txt = txt.replace("{NUM}", f"#{ticket_seq_number:04d}")
                lines = wrap_text_pixels(scratch, txt, f_title, usable_w)
                sec = Image.new("L", (w, len(lines) * 27 + 8), 255)
                d = ImageDraw.Draw(sec)
                cy = 4
                for ln in lines:
                    bb = d.textbbox((0, 0), ln, font=f_title)
                    d.text(((w - (bb[2] - bb[0])) // 2, cy), ln, font=f_title, fill=0)
                    cy += 27
                sections.append(sec)

            elif b_type == "text":
                txt = blk.get("text") or ""
                if ticket_seq_number is not None and "{NUM}" in txt:
                    txt = txt.replace("{NUM}", f"#{ticket_seq_number:04d}")
                align = blk.get("align", "left")
                bold = bool(blk.get("bold", False))
                fnt = f_bold if bold else f_body
                lines = wrap_text_pixels(scratch, txt, fnt, usable_w)
                sec = Image.new("L", (w, len(lines) * 21 + 6), 255)
                d = ImageDraw.Draw(sec)
                cy = 3
                for ln in lines:
                    bb = d.textbbox((0, 0), ln, font=fnt)
                    lw = bb[2] - bb[0]
                    if align == "center":
                        lx = (w - lw) // 2
                    elif align == "right":
                        lx = w - pad - lw
                    else:
                        lx = pad
                    d.text((lx, cy), ln, font=fnt, fill=0)
                    cy += 21
                sections.append(sec)

            elif b_type == "key_value":
                k = (blk.get("key") or "").strip()
                v = (blk.get("value") or "").strip()
                if ticket_seq_number is not None:
                    v = v.replace("{NUM}", f"#{ticket_seq_number:04d}")
                bold = bool(blk.get("bold", False))
                fnt = f_bold if bold else f_body
                sec = Image.new("L", (w, 24), 255)
                d = ImageDraw.Draw(sec)
                kb = d.textbbox((0, 0), k, font=fnt)
                vb = d.textbbox((0, 0), v, font=fnt)
                kw, vw = kb[2] - kb[0], vb[2] - vb[0]
                d.text((pad, 2), k, font=fnt, fill=0)
                d.text((w - pad - vw, 2), v, font=fnt, fill=0)
                dots_start = pad + kw + 6
                dots_end = w - pad - vw - 6
                if dots_end > dots_start + 10:
                    for dx in range(dots_start, dots_end, 6):
                        d.point((dx, 15), fill=0)
                        d.point((dx + 1, 15), fill=0)
                sections.append(sec)

            elif b_type == "items_table":
                items: List[Dict[str, Any]] = blk.get("items", [])
                hdr_sec = Image.new("L", (w, 26), 255)
                hd = ImageDraw.Draw(hdr_sec)
                hd.text((pad, 3), "QTD  DESCRIÇÃO", font=f_sub, fill=0)
                tb = hd.textbbox((0, 0), "TOTAL", font=f_sub)
                hd.text((w - pad - (tb[2] - tb[0]), 3), "TOTAL", font=f_sub, fill=0)
                hd.line((pad, 24, w - pad, 24), fill=0, width=2)
                sections.append(hdr_sec)

                for it in items:
                    qty = _parse_money(it.get("qty", 1))
                    unit = _parse_money(it.get("price", 0))
                    name = (it.get("name") or "Item").strip()
                    line_total = qty * unit
                    running_items_total += line_total

                    qty_str = f"{int(qty)}x" if qty == int(qty) else f"{qty:g}x"
                    tot_str = format_brl(line_total)
                    desc_txt = f"{qty_str} {name}"
                    if unit > 0 and qty != 1:
                        desc_txt += f" ({format_brl(unit)})"

                    tot_bb = scratch.textbbox((0, 0), tot_str, font=f_bold)
                    tot_w = tot_bb[2] - tot_bb[0]
                    desc_lines = wrap_text_pixels(scratch, desc_txt, f_body, usable_w - tot_w - 10)
                    ih = max(22, len(desc_lines) * 20 + 4)
                    isec = Image.new("L", (w, ih), 255)
                    idraw = ImageDraw.Draw(isec)
                    cy = 2
                    for ln in desc_lines:
                        idraw.text((pad, cy), ln, font=f_body, fill=0)
                        cy += 20
                    idraw.text((w - pad - tot_w, ih - 21), tot_str, font=f_bold, fill=0)
                    sections.append(isec)

            elif b_type == "total_box":
                label = (blk.get("label") or "TOTAL A PAGAR").strip().upper()
                manual_val = str(blk.get("value") or "").strip()
                discount = _parse_money(blk.get("discount", 0))
                service_fee_pct = _parse_money(blk.get("service_pct", 0))

                if manual_val and manual_val.upper() != "AUTO":
                    final_val_str = manual_val if "R$" in manual_val else format_brl(_parse_money(manual_val))
                else:
                    calc = running_items_total
                    if service_fee_pct > 0:
                        fee = calc * (service_fee_pct / 100.0)
                        f_sec = Image.new("L", (w, 22), 255)
                        fd = ImageDraw.Draw(f_sec)
                        f_txt = format_brl(fee)
                        fb = fd.textbbox((0, 0), f_txt, font=f_body)
                        fd.text((pad, 2), f"Taxa de Serviço ({service_fee_pct:g}%)", font=f_body, fill=0)
                        fd.text((w - pad - (fb[2] - fb[0]), 2), f_txt, font=f_body, fill=0)
                        sections.append(f_sec)
                        calc += fee
                    if discount > 0:
                        d_sec = Image.new("L", (w, 22), 255)
                        dd = ImageDraw.Draw(d_sec)
                        d_txt = "- " + format_brl(discount)
                        db = dd.textbbox((0, 0), d_txt, font=f_body)
                        dd.text((pad, 2), "Desconto", font=f_body, fill=0)
                        dd.text((w - pad - (db[2] - db[0]), 2), d_txt, font=f_body, fill=0)
                        sections.append(d_sec)
                        calc = max(0.0, calc - discount)
                    final_val_str = format_brl(calc)

                sec = Image.new("L", (w, 52), 255)
                d = ImageDraw.Draw(sec)
                d.rounded_rectangle((pad, 4, w - pad, 48), radius=7, outline=0, width=3)
                d.text((pad + 10, 15), label, font=f_total_lbl, fill=0)
                vb = d.textbbox((0, 0), final_val_str, font=f_total_val)
                d.text((w - pad - (vb[2] - vb[0]) - 10, 11), final_val_str, font=f_total_val, fill=0)
                sections.append(sec)

            elif b_type == "box":
                txt = (blk.get("text") or "").strip()
                if ticket_seq_number is not None:
                    txt = txt.replace("{NUM}", f"#{ticket_seq_number:04d}")
                lines = wrap_text_pixels(scratch, txt, f_body, usable_w - 20)
                bh = len(lines) * 21 + 16
                sec = Image.new("L", (w, bh + 6), 255)
                d = ImageDraw.Draw(sec)
                d.rounded_rectangle((pad, 3, w - pad, bh + 2), radius=6, outline=0, width=2)
                cy = 10
                for ln in lines:
                    bb = d.textbbox((0, 0), ln, font=f_body)
                    d.text(((w - (bb[2] - bb[0])) // 2, cy), ln, font=f_body, fill=0)
                    cy += 21
                sections.append(sec)

            elif b_type == "divider":
                style = blk.get("style", "dashed")
                sec = Image.new("L", (w, 16), 255)
                d = ImageDraw.Draw(sec)
                if style == "dotted":
                    for x in range(pad, w - pad, 6):
                        d.ellipse((x, 7, x + 2, 9), fill=0)
                elif style == "double":
                    d.line((pad, 5, w - pad, 5), fill=0, width=2)
                    d.line((pad, 10, w - pad, 10), fill=0, width=2)
                elif style == "cut":
                    d.text((pad, 0), "✂", font=f_small, fill=0)
                    for x in range(pad + 18, w - pad, 12):
                        d.line((x, 8, min(w - pad, x + 6), 8), fill=0, width=1)
                else:
                    for x in range(pad, w - pad, 12):
                        d.line((x, 8, min(w - pad, x + 7), 8), fill=0, width=2)
                sections.append(sec)

            elif b_type == "datetime":
                prefix = (blk.get("prefix") or "Data/Hora:").strip()
                now_txt = f"{prefix} {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}".strip()
                sec = Image.new("L", (w, 22), 255)
                d = ImageDraw.Draw(sec)
                bb = d.textbbox((0, 0), now_txt, font=f_small)
                d.text(((w - (bb[2] - bb[0])) // 2, 3), now_txt, font=f_small, fill=0)
                sections.append(sec)

            elif b_type == "qrcode":
                data = (blk.get("data") or "").strip()
                caption = (blk.get("caption") or "").strip()
                try:
                    size_box = max(2, min(12, int(blk.get("box_size", 6))))
                except Exception:
                    size_box = 6
                if data:
                    if ticket_seq_number is not None:
                        data = data.replace("{NUM}", f"{ticket_seq_number:04d}")
                        caption = caption.replace("{NUM}", f"{ticket_seq_number:04d}")
                    qr_img = generate_qr_image(data, box_size=size_box, border=2)
                    if qr_img.width > usable_w - 20:
                        qr_img = qr_img.resize(
                            (usable_w - 20, usable_w - 20), Image.Resampling.NEAREST
                        )
                    cap_lines = wrap_text_pixels(scratch, caption, f_small, usable_w) if caption else []
                    qh = qr_img.height + (len(cap_lines) * 18 + 6 if cap_lines else 0) + 12
                    sec = Image.new("L", (w, qh), 255)
                    sec.paste(qr_img, ((w - qr_img.width) // 2, 6))
                    if cap_lines:
                        d = ImageDraw.Draw(sec)
                        cy = 8 + qr_img.height
                        for ln in cap_lines:
                            bb = d.textbbox((0, 0), ln, font=f_small)
                            d.text(((w - (bb[2] - bb[0])) // 2, cy), ln, font=f_small, fill=0)
                            cy += 18
                    sections.append(sec)

        # Rodapé discreto "@pessgui" quando não houver logo do estabelecimento cadastrada
        if not has_business_logo_rendered and author_footer_if_no_logo.strip():
            f_sec = Image.new("L", (w, 24), 255)
            d = ImageDraw.Draw(f_sec)
            note = author_footer_if_no_logo.strip()
            bb = d.textbbox((0, 0), note, font=f_tiny)
            d.text(((w - (bb[2] - bb[0])) // 2, 6), note, font=f_tiny, fill=0)
            sections.append(f_sec)

        if not sections:
            blank = Image.new("L", (w, 60), 255)
            d = ImageDraw.Draw(blank)
            d.text((pad, 20), "(Adicione blocos ao seu modelo)", font=f_body, fill=0)
            return blank.point(lambda p: 255 if p >= 128 else 0, mode="1")

        total_h = sum(s.height for s in sections) + 16
        canvas = Image.new("L", (w, total_h), 255)
        cy = 8
        for s in sections:
            canvas.paste(s, (0, cy))
            cy += s.height

        return canvas.point(lambda p: 255 if p >= 128 else 0, mode="1")

    # ---------------- GALERIA DE MODELOS PRONTOS ----------------
    @staticmethod
    def builtin_templates() -> Dict[str, List[Dict[str, Any]]]:
        """
        Modelos comerciais prontos para carregar com 1 clique.
        Nota: Nenhum modelo inclui Pix por padrão (conforme solicitado), podendo o usuário
        adicionar um bloco de QR Code/Pix Manual opcionalmente se quiser!
        """
        return {
            "Conta / Comanda de Mesa": [
                {"type": "logo_header", "title": "", "subtitle": "CONFERÊNCIA DE CONTA / PEDIDO"},
                {"type": "divider", "style": "double"},
                {"type": "key_value", "key": "Mesa / Pedido", "value": "Mesa 04", "bold": True},
                {"type": "key_value", "key": "Atendente", "value": "Balcão", "bold": False},
                {"type": "datetime", "prefix": "Emissão:"},
                {"type": "divider", "style": "dashed"},
                {
                    "type": "items_table",
                    "items": [
                        {"qty": 2, "name": "Hambúrguer Artesanal", "price": 32.90},
                        {"qty": 2, "name": "Refrigerante Lata", "price": 7.50},
                        {"qty": 1, "name": "Sobremesa da Casa", "price": 18.00},
                    ],
                },
                {"type": "divider", "style": "dashed"},
                {"type": "total_box", "label": "TOTAL", "value": "AUTO", "service_pct": 0, "discount": 0},
                {"type": "text", "text": "Pagamento realizado na maquininha.\nObrigado pela preferência!", "align": "center", "bold": False},
            ],
            "Nota / Recibo Comercial": [
                {"type": "logo_header", "title": "", "subtitle": ""},
                {"type": "black_bar", "text": "RECIBO / COMPROVANTE DE VENDA"},
                {"type": "key_value", "key": "Nº Controle", "value": "{NUM}", "bold": True},
                {"type": "key_value", "key": "Cliente", "value": "Consumidor Final", "bold": False},
                {"type": "datetime", "prefix": "Data:"},
                {"type": "divider", "style": "dashed"},
                {
                    "type": "items_table",
                    "items": [
                        {"qty": 1, "name": "Kit Confeitaria Especial", "price": 65.00},
                        {"qty": 3, "name": "Salgado Assado", "price": 8.00},
                    ],
                },
                {"type": "divider", "style": "double"},
                {"type": "total_box", "label": "VALOR PAGO", "value": "AUTO", "service_pct": 0, "discount": 0},
                {"type": "key_value", "key": "Forma de Pagamento", "value": "Cartão / Maquineta", "bold": True},
                {"type": "box", "text": "Documento auxiliar de venda / recibo não fiscal."},
            ],
            "Ingresso / Vale Evento": [
                {"type": "logo_header", "title": "", "subtitle": ""},
                {"type": "black_bar", "text": "INGRESSO INDIVIDUAL {NUM}"},
                {"type": "title", "text": "NOITE GASTRONÔMICA"},
                {"type": "divider", "style": "dashed"},
                {"type": "key_value", "key": "Setor / Tipo", "value": "Pista / 1º Lote", "bold": True},
                {"type": "key_value", "key": "Data do Evento", "value": "Sábado • 20h00", "bold": True},
                {"type": "key_value", "key": "Valor", "value": "R$ 40,00", "bold": False},
                {"type": "qrcode", "data": "INGRESSO-VALIDO-{NUM}", "caption": "Apresente na entrada ({NUM})", "box_size": 5},
                {"type": "divider", "style": "cut"},
                {"type": "text", "text": "CANHOTO CONTROLE {NUM} • 1º LOTE", "align": "center", "bold": True},
            ],
            "Comprovante Rápido (Maquininha)": [
                {"type": "black_bar", "text": "COMPROVANTE DE ATENDIMENTO"},
                {"type": "datetime", "prefix": ""},
                {"type": "divider", "style": "dotted"},
                {"type": "text", "text": "Recebemos o valor referente aos produtos/serviços descritos abaixo:", "align": "left", "bold": False},
                {"type": "key_value", "key": "Descrição", "value": "Encomenda Especial", "bold": True},
                {"type": "total_box", "label": "TOTAL", "value": "R$ 50,00", "service_pct": 0, "discount": 0},
                {"type": "text", "text": "Volte sempre!", "align": "center", "bold": True},
            ],
        }

    # ---------------- PARSER TOLERANTE DE JSON (COMPATÍVEL COM IAs) ----------------
    @staticmethod
    def parse_and_normalize_json(raw_text: str) -> Tuple[List[Dict[str, Any]], str]:
        """
        Extrai, limpa e normaliza JSON colado de qualquer IA (ChatGPT, Gemini, Claude) ou arquivo .json.
        Aceita:
        - Lista direta de blocos: [ { "type": ... }, ... ]
        - Objeto com chave "blocks" / "blocos" / "parts" / "template": { "name": "...", "blocks": [...] }
        - Texto cercado por blocos markdown ```json ... ``` ou explicações antes/depois
        - Nomes de tipos e campos em inglês ou português
        Retorna: (lista_de_blocos_normalizados, nome_sugerido_do_modelo)
        """
        text = (raw_text or "").strip()
        if not text:
            raise ValueError("Cole ou abra um JSON antes de continuar.")

        # 1. Remove cercas Markdown ```json ... ``` se a IA colocou
        fenced = re.search(r"```(?:json)?\s*([\s\S]*?)```", text, flags=re.IGNORECASE)
        if fenced:
            text = fenced.group(1).strip()

        # 2. Se ainda houver texto antes/depois do JSON, recorta do primeiro '[' ou '{' até o último ']' ou '}'
        first_arr = text.find("[")
        first_obj = text.find("{")
        starts = [i for i in (first_arr, first_obj) if i != -1]
        if not starts:
            raise ValueError("Nenhum conteúdo JSON ('[' ou '{') foi encontrado no texto colado.")
        start_idx = min(starts)
        end_idx = text.rfind("]") if text[start_idx] == "[" else text.rfind("}")
        if end_idx <= start_idx:
            raise ValueError("O JSON parece estar incompleto (faltou fechar ']' ou '}').")
        candidate = text[start_idx : end_idx + 1]

        # Remove vírgulas sobrando antes de ] ou } (erro comum de IA)
        candidate_clean = re.sub(r",\s*([\]}])", r"\1", candidate)

        try:
            parsed = json.loads(candidate_clean)
        except json.JSONDecodeError as exc:
            raise ValueError(f"JSON inválido na linha {exc.lineno}, coluna {exc.colno}: {exc.msg}") from exc

        suggested_name = ""
        raw_blocks: Any = None
        if isinstance(parsed, list):
            raw_blocks = parsed
        elif isinstance(parsed, dict):
            suggested_name = str(
                parsed.get("name") or parsed.get("nome") or parsed.get("title") or parsed.get("titulo") or ""
            ).strip()
            for list_key in ("blocks", "blocos", "parts", "partes", "template", "sections", "secoes"):
                if isinstance(parsed.get(list_key), list):
                    raw_blocks = parsed[list_key]
                    break
            if raw_blocks is None and ("type" in parsed or "tipo" in parsed):
                raw_blocks = [parsed]

        if not isinstance(raw_blocks, list) or not raw_blocks:
            raise ValueError("O JSON precisa conter uma lista de blocos (ex.: [{\"type\": \"title\", \"text\": \"...\"}]).")

        type_aliases = {
            "logo_header": "logo_header",
            "header": "logo_header",
            "cabecalho": "logo_header",
            "logo": "logo_header",
            "black_bar": "black_bar",
            "bar": "black_bar",
            "banner": "black_bar",
            "barra_preta": "black_bar",
            "barra": "black_bar",
            "title": "title",
            "titulo": "title",
            "heading": "title",
            "text": "text",
            "texto": "text",
            "paragraph": "text",
            "key_value": "key_value",
            "kv": "key_value",
            "row": "key_value",
            "field": "key_value",
            "chave_valor": "key_value",
            "linha": "key_value",
            "items_table": "items_table",
            "table": "items_table",
            "items": "items_table",
            "itens": "items_table",
            "tabela": "items_table",
            "total_box": "total_box",
            "total": "total_box",
            "box": "box",
            "caixa": "box",
            "notice": "box",
            "divider": "divider",
            "line": "divider",
            "separator": "divider",
            "divisoria": "divider",
            "corte": "divider",
            "datetime": "datetime",
            "date": "datetime",
            "data": "datetime",
            "data_hora": "datetime",
            "qrcode": "qrcode",
            "qr": "qrcode",
            "qr_code": "qrcode",
        }

        align_aliases = {
            "left": "left",
            "esquerda": "left",
            "center": "center",
            "centro": "center",
            "centralizado": "center",
            "right": "right",
            "direita": "right",
        }

        divider_aliases = {
            "dashed": "dashed",
            "tracejada": "dashed",
            "dotted": "dotted",
            "pontilhada": "dotted",
            "double": "double",
            "dupla": "double",
            "cut": "cut",
            "corte": "cut",
            "tesoura": "cut",
        }

        normalized: List[Dict[str, Any]] = []
        for entry in raw_blocks:
            if not isinstance(entry, dict):
                continue
            raw_type = str(entry.get("type") or entry.get("tipo") or "text").strip().lower()
            b_type = type_aliases.get(raw_type, "text")

            if b_type == "logo_header":
                normalized.append({
                    "type": "logo_header",
                    "title": str(entry.get("title") if "title" in entry else entry.get("titulo", "") or ""),
                    "subtitle": str(entry.get("subtitle") if "subtitle" in entry else entry.get("subtitulo", "") or ""),
                })
            elif b_type in ("black_bar", "title", "box"):
                txt = entry.get("text") if "text" in entry else (entry.get("texto") or entry.get("title") or entry.get("titulo") or "")
                normalized.append({"type": b_type, "text": str(txt)})
            elif b_type == "text":
                txt = entry.get("text") if "text" in entry else (entry.get("texto") or entry.get("content") or "")
                raw_align = str(entry.get("align") or entry.get("alinhamento") or "left").strip().lower()
                bold = bool(entry.get("bold") if "bold" in entry else entry.get("negrito", False))
                normalized.append({
                    "type": "text",
                    "text": str(txt),
                    "align": align_aliases.get(raw_align, "left"),
                    "bold": bold,
                })
            elif b_type == "key_value":
                k = entry.get("key") if "key" in entry else (entry.get("chave") or entry.get("campo") or entry.get("label") or "")
                v = entry.get("value") if "value" in entry else (entry.get("valor") or "")
                bold = bool(entry.get("bold") if "bold" in entry else entry.get("negrito", False))
                normalized.append({"type": "key_value", "key": str(k), "value": str(v), "bold": bold})
            elif b_type == "items_table":
                raw_items = entry.get("items") if "items" in entry else (entry.get("itens") or [])
                clean_items = []
                if isinstance(raw_items, list):
                    for it in raw_items:
                        if not isinstance(it, dict):
                            continue
                        qty = _parse_money(it.get("qty") if "qty" in it else (it.get("qtd") or it.get("quantidade") or 1))
                        name = str(it.get("name") or it.get("nome") or it.get("descricao") or it.get("item") or "Item")
                        price = _parse_money(it.get("price") if "price" in it else (it.get("preco") or it.get("valor") or it.get("unitario") or 0))
                        clean_items.append({"qty": qty, "name": name, "price": price})
                normalized.append({"type": "items_table", "items": clean_items})
            elif b_type == "total_box":
                lbl = str(entry.get("label") or entry.get("rotulo") or "TOTAL")
                val = entry.get("value") if "value" in entry else entry.get("valor", "AUTO")
                svc = _parse_money(entry.get("service_pct") if "service_pct" in entry else entry.get("taxa_pct", 0))
                disc = _parse_money(entry.get("discount") if "discount" in entry else entry.get("desconto", 0))
                normalized.append({
                    "type": "total_box",
                    "label": lbl,
                    "value": "AUTO" if val is None or str(val).strip() == "" else str(val),
                    "service_pct": svc,
                    "discount": disc,
                })
            elif b_type == "divider":
                raw_s = str(entry.get("style") or entry.get("estilo") or ("cut" if raw_type == "corte" else "dashed")).strip().lower()
                normalized.append({"type": "divider", "style": divider_aliases.get(raw_s, "dashed")})
            elif b_type == "datetime":
                pref = entry.get("prefix") if "prefix" in entry else entry.get("prefixo", "Data:")
                normalized.append({"type": "datetime", "prefix": str(pref or "")})
            elif b_type == "qrcode":
                data = str(entry.get("data") or entry.get("conteudo") or entry.get("link") or entry.get("text") or "")
                cap = str(entry.get("caption") or entry.get("legenda") or "")
                try:
                    bsz = max(2, min(10, int(entry.get("box_size") or entry.get("tamanho") or 5)))
                except Exception:
                    bsz = 5
                normalized.append({"type": "qrcode", "data": data, "caption": cap, "box_size": bsz})

        if not normalized:
            raise ValueError("Nenhum bloco válido foi reconhecido dentro do JSON.")
        return normalized, suggested_name

    # ---------------- GUIA PRONTO PARA COPIAR E JOGAR EM QUALQUER IA ----------------
    @staticmethod
    def ai_prompt_instructions() -> str:
        return """Atue como designer de layouts para mini impressora térmica 58 mm (largura útil de 48 mm = 384 px, preto e branco) do aplicativo Printaí Pro.

Gere um template em formato JSON válido (uma LISTA de blocos em ordem de cima para baixo) compatível com o Printaí Pro.
IMPORTANTE:
- Responda APENAS com o JSON válido (sem texto extra fora do bloco JSON).
- Use textos curtos e objetivos para ficarem bem legíveis em bobina estreita de 48 mm.
- Você pode usar o marcador {NUM} em qualquer texto ou QR Code para o Printaí Pro numerar automaticamente (#0001, #0002, #0003...) quando eu imprimir várias unidades (ótimo para ingressos, rifas, fichas e senhas).
- Acentuação PT-BR funciona 100% normalmente.

TIPOS DE BLOCOS ACEITOS NO PRINTAÍ PRO:
1. Cabeçalho com logo cadastrada no app:
   {"type": "logo_header", "title": "", "subtitle": "SUBTÍTULO OPCIONAL"}
   (Deixe "title" vazio "" para usar automaticamente o nome/logo do estabelecimento cadastrado no programa.)

2. Barra preta invertida (letras brancas, ótimo para título principal ou destaque):
   {"type": "black_bar", "text": "INGRESSO INDIVIDUAL {NUM}"}

3. Título centralizado grande:
   {"type": "title", "text": "NOME DO EVENTO OU TÍTULO"}

4. Texto livre:
   {"type": "text", "text": "Linha 1\\nLinha 2", "align": "center", "bold": false}
   ("align" aceita: "left", "center" ou "right")

5. Linha Chave ····· Valor:
   {"type": "key_value", "key": "Setor", "value": "VIP • 1º Lote", "bold": true}

6. Tabela de itens e preços:
   {"type": "items_table", "items": [{"qty": 2, "name": "Produto A", "price": 15.50}]}

7. Caixa de total (use "AUTO" para somar a tabela acima automaticamente ou um valor fixo como "R$ 50,00"):
   {"type": "total_box", "label": "TOTAL", "value": "AUTO", "service_pct": 0, "discount": 0}

8. Caixa com borda (para regras, avisos ou observações):
   {"type": "box", "text": "Apresente este comprovante na portaria."}

9. Linha divisória / serrilha de corte:
   {"type": "divider", "style": "dashed"}
   ("style" aceita: "dashed" tracejada, "dotted" pontilhada, "double" dupla ou "cut" linha com tesoura ✂ para canhoto destacável)

10. Data e hora automática do momento da impressão:
    {"type": "datetime", "prefix": "Emitido em:"}

11. QR Code funcional (link, validação de ingresso ou Pix manual):
    {"type": "qrcode", "data": "INGRESSO-{NUM}", "caption": "Validação {NUM}", "box_size": 5}
    (Não inclua QR Code de Pix a menos que eu peça explicitamente.)

EXEMPLO DE SAÍDA ESPERADA:
[
  {"type": "logo_header", "title": "", "subtitle": "APRESENTE NA ENTRADA"},
  {"type": "black_bar", "text": "INGRESSO VIP {NUM}"},
  {"type": "title", "text": "NOITE ESPECIAL"},
  {"type": "divider", "style": "dashed"},
  {"type": "key_value", "key": "Data", "value": "Sábado • 21h", "bold": true},
  {"type": "key_value", "key": "Valor", "value": "R$ 40,00", "bold": true},
  {"type": "qrcode", "data": "VIP-{NUM}", "caption": "Código {NUM}", "box_size": 5},
  {"type": "divider", "style": "cut"},
  {"type": "text", "text": "CANHOTO CONTROLE {NUM}", "align": "center", "bold": true}
]

---
AGORA CRIE O JSON PARA O SEGUINTE PEDIDO:
[DESCREVA AQUI O INGRESSO, RECIBO, CONTA OU COMPROVANTE QUE VOCÊ QUER]"""

