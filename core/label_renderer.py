from datetime import date, datetime, timedelta
from functools import lru_cache
from typing import Optional
from PIL import Image, ImageDraw, ImageFont

from core.document_processor import load_font, load_prepared_thermal_logo, wrap_text_pixels


@lru_cache(maxsize=16)
def _load_heavy_font(size: int) -> ImageFont.FreeTypeFont:
    """Fonte extra-pesada (Arial Black / Segoe UI Black) para títulos e validade em alto destaque."""
    for name in ("ariblk.ttf", "seguibl.ttf", "arialbd.ttf", "segoeuib.ttf"):
        try:
            return ImageFont.truetype(name, int(size))
        except Exception:
            continue
    return load_font(size, bold=True)


def _prepare_corner_logo(logo_path: str, max_w: int = 78, max_h: int = 56) -> Optional[Image.Image]:
    """Retorna miniatura cacheada da logo do estabelecimento para o canto da etiqueta."""
    return load_prepared_thermal_logo(logo_path, max_w=max_w, max_h=max_h)


@lru_cache(maxsize=8)
def render_cut_line(width_dots: int = 384) -> Image.Image:
    """Linha guia de corte pontilhada para bobina térmica adesiva contínua."""
    w = max(128, (int(width_dots) // 8) * 8)
    h = 28
    img = Image.new("L", (w, h), 255)
    draw = ImageDraw.Draw(img)
    fnt = load_font(13, bold=False)
    draw.text((6, 5), "✂", font=fnt, fill=0)
    for x in range(26, w - 6, 14):
        draw.line((x, h // 2, min(w - 6, x + 7), h // 2), fill=0, width=1)
    return img.point(lambda p: 255 if p >= 128 else 0, mode="1")


def render_quick_adhesive_label(
    product_name: str,
    base_date: date,
    validity_days: int,
    width_dots: int = 384,
    business_logo_path: str = "",
    business_name: str = "",
    author_footer_if_no_logo: str = "",
    storage_info: str = "",
    responsible: str = "",
    show_border: bool = True,
) -> Image.Image:
    """
    Etiqueta Adesiva de Alto Impacto Visual (48 mm = 384 px):
    - Borda retangular limpa
    - Topo: Nome do produto em destaque extra-negrito à esquerda + Logo enviada pelo usuário à direita
    - Linha divisória + FABRICADO: DD/MM/AAAA
    - Barra preta arredondada com VAL: DD/MM/AAAA em branco extra-negrito
    - Rodapé com ────── X DIAS DE VALIDADE ────── centralizado entre linhas
    """
    w = max(240, (int(width_dots) // 8) * 8)
    pad = 16
    corner_logo = _prepare_corner_logo(business_logo_path, max_w=82, max_h=72)

    font_small_brand = load_font(12, bold=True)
    font_fab = load_font(17, bold=True)
    font_val_box = _load_heavy_font(25)
    font_days = load_font(15, bold=True)
    font_extra = load_font(13, bold=False)
    font_tiny = load_font(11, bold=False)

    days = max(0, int(validity_days))
    exp_date = base_date + timedelta(days=days)
    today_str = base_date.strftime("%d/%m/%Y")
    exp_str = exp_date.strftime("%d/%m/%Y")
    if days == 0:
        days_text = "CONSUMO NO MESMO DIA"
    elif days == 1:
        days_text = "1 DIA DE VALIDADE"
    else:
        days_text = f"{days} DIAS DE VALIDADE"

    scratch = ImageDraw.Draw(Image.new("L", (w, 40), 255))

    # Espaço reservado para a logo enviada no canto superior direito
    logo_reserve_w = (corner_logo.width + 14) if corner_logo is not None else 0
    title_max_w = max(140, w - (pad * 2) - logo_reserve_w)

    prod_upper = (product_name or "PRODUTO").strip().upper()
    # Escolhe o maior tamanho extra-bold que cabe sem quebrar palavras curtas
    font_prod = _load_heavy_font(30)
    prod_line_h = 34
    for cand_sz, cand_lh in ((30, 34), (26, 30), (22, 26)):
        cand_font = _load_heavy_font(cand_sz)
        longest_word = max(prod_upper.split(), key=len) if prod_upper.split() else prod_upper
        wb = scratch.textbbox((0, 0), longest_word, font=cand_font)
        if (wb[2] - wb[0]) <= title_max_w:
            font_prod = cand_font
            prod_line_h = cand_lh
            break
    else:
        font_prod = _load_heavy_font(20)
        prod_line_h = 24

    prod_lines = wrap_text_pixels(scratch, prod_upper, font_prod, title_max_w)

    extra_lines = []
    if storage_info.strip():
        extra_lines.extend(
            wrap_text_pixels(scratch, f"Conservação: {storage_info.strip()}", font_extra, w - pad * 2)
        )
    if responsible.strip():
        extra_lines.extend(
            wrap_text_pixels(scratch, f"Resp.: {responsible.strip()}", font_extra, w - pad * 2)
        )

    show_author_note = (corner_logo is None) and bool(author_footer_if_no_logo.strip())
    show_biz_text_badge = (corner_logo is None) and bool(business_name.strip())

    # Cálculo dinâmico da altura seguindo fielmente a proporção da etiqueta
    prod_text_h = len(prod_lines) * prod_line_h
    header_block_h = max(
        prod_text_h + (16 if show_biz_text_badge else 0),
        corner_logo.height if corner_logo is not None else 44,
    )
    fab_h = 28
    box_h = 52
    days_row_h = 26
    extras_h = (len(extra_lines) * 19 + 6) if extra_lines else 0
    author_h = 18 if show_author_note else 0
    total_h = pad + header_block_h + 12 + fab_h + 10 + box_h + 12 + days_row_h + extras_h + author_h + pad

    canvas = Image.new("L", (w, total_h), 255)
    draw = ImageDraw.Draw(canvas)

    if show_border:
        draw.rectangle((1, 1, w - 2, total_h - 2), outline=0, width=2)

    y = pad

    # Logo enviada pelo usuário no canto superior direito (limpa, sem caixa quadrada)
    if corner_logo is not None:
        lx = w - pad - corner_logo.width
        ly = y + max(0, (header_block_h - corner_logo.height) // 2)
        canvas.paste(corner_logo, (lx, ly))

    # Nome do estabelecimento discreto acima do produto caso não haja imagem de logo
    ty = y
    if show_biz_text_badge:
        b_txt = business_name.strip().upper()[:28]
        draw.text((pad, ty), b_txt, font=font_small_brand, fill=0)
        ty += 16
    elif prod_text_h < header_block_h:
        ty = y + max(0, (header_block_h - prod_text_h) // 2) - 2

    # Nome do produto em destaque extra-bold
    for ln in prod_lines:
        draw.text((pad, ty), ln, font=font_prod, fill=0)
        ty += prod_line_h

    # Linha divisória horizontal
    y += header_block_h + 8
    draw.line((pad, y, w - pad, y), fill=0, width=2)
    y += 10

    # Linha FABRICADO: DD/MM/AAAA
    draw.text((pad, y), f"FABRICADO: {today_str}", font=font_fab, fill=0)
    y += fab_h + 6

    # Caixa preta arredondada com VAL: DD/MM/AAAA alinhado à esquerda em branco extra-bold
    draw.rounded_rectangle((pad, y, w - pad, y + box_h), radius=7, fill=0)
    val_txt = f"VAL: {exp_str}"
    vb = draw.textbbox((0, 0), val_txt, font=font_val_box)
    vh = vb[3] - vb[1]
    vy = y + (box_h - vh) // 2 - vb[1]
    draw.text((pad + 14, vy), val_txt, font=font_val_box, fill=255)
    y += box_h + 12

    # Rodapé: ──────  X DIAS DE VALIDADE  ──────
    db = draw.textbbox((0, 0), days_text, font=font_days)
    dw = db[2] - db[0]
    dh = db[3] - db[1]
    dx = (w - dw) // 2
    dy = y + (days_row_h - dh) // 2 - db[1]
    draw.text((dx, dy), days_text, font=font_days, fill=0)

    line_y = y + days_row_h // 2
    gap_side = 10
    if dx - gap_side > pad + 6:
        draw.line((pad, line_y, dx - gap_side, line_y), fill=0, width=2)
    if dx + dw + gap_side < w - pad - 6:
        draw.line((dx + dw + gap_side, line_y, w - pad, line_y), fill=0, width=2)
    y += days_row_h + 4

    # Informações opcionais extras (Conservação / Responsável)
    for ex in extra_lines:
        draw.text((pad, y), ex, font=font_extra, fill=0)
        y += 19

    # Rodapé discreto "@pessgui" quando não houver logo do estabelecimento (se ativado)
    if show_author_note:
        note = author_footer_if_no_logo.strip()
        bb = draw.textbbox((0, 0), note, font=font_tiny)
        nw = bb[2] - bb[0]
        draw.text(((w - nw) // 2, total_h - pad - 11), note, font=font_tiny, fill=0)

    return canvas.point(lambda p: 255 if p >= 128 else 0, mode="1")


def render_anvisa_rdc216_label(
    product_name: str,
    prep_datetime: datetime,
    validity_days: int,
    storage_condition: str = "REFRIGERADO (ATÉ 4°C)",
    operation_type: str = "MANIPULAÇÃO / PREPARO",
    responsible: str = "",
    batch_or_weight: str = "",
    original_validity: str = "",
    width_dots: int = 384,
    business_logo_path: str = "",
    business_name: str = "",
    author_footer_if_no_logo: str = "",
) -> Image.Image:
    """
    Modelo Oficial de Etiqueta de Controle Sanitário para Cozinha/Restaurante/Confeitaria
    em conformidade com a RDC nº 216/2004 da ANVISA.
    """
    w = max(240, (int(width_dots) // 8) * 8)
    pad = 10
    corner_logo = _prepare_corner_logo(business_logo_path, max_w=96, max_h=66)

    f_bar = load_font(14, bold=True)
    f_prod = load_font(22, bold=True)
    f_lbl = load_font(13, bold=True)
    f_val_days = load_font(15, bold=True)
    f_val = load_font(16, bold=True)
    f_exp = load_font(21, bold=True)
    f_tiny = load_font(11, bold=False)

    days = max(0, int(validity_days))
    exp_dt = prep_datetime + timedelta(days=days)
    prep_str = prep_datetime.strftime("%d/%m/%Y às %H:%M")
    exp_str = exp_dt.strftime("%d/%m/%Y às %H:%M")
    days_label = f"{days} dia(s) de validade" if days > 0 else "Uso no mesmo turno/dia"

    scratch = ImageDraw.Draw(Image.new("L", (w, 40), 255))
    logo_res = (corner_logo.width + 12) if corner_logo else 0
    prod_lines = wrap_text_pixels(
        scratch, (product_name or "ALIMENTO PREPARADO").strip().upper(), f_prod, w - pad * 2 - logo_res
    )

    rows = [
        ("DATA PREPARO/ABERT.:", prep_str),
        ("CONSERVAÇÃO:", storage_condition.strip() or "REFRIGERADO (ATÉ 4°C)"),
    ]
    if original_validity.strip():
        rows.append(("VAL. ORIGINAL FÁBRICA:", original_validity.strip()))
    if batch_or_weight.strip():
        rows.append(("QTD / LOTE:", batch_or_weight.strip()))
    rows.append(("RESPONSÁVEL:", responsible.strip() or "______________________"))

    show_author = (corner_logo is None) and bool(author_footer_if_no_logo.strip())
    header_h = 28
    prod_h = max(len(prod_lines) * 27 + (16 if business_name.strip() and not corner_logo else 0), (corner_logo.height + 6) if corner_logo else 30)
    exp_box_h = 58
    rows_h = len(rows) * 34 + 6
    footer_h = 20 if show_author else 6
    total_h = pad + header_h + 8 + prod_h + 8 + exp_box_h + 8 + rows_h + footer_h + pad

    canvas = Image.new("L", (w, total_h), 255)
    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle((2, 2, w - 3, total_h - 3), radius=10, outline=0, width=2)

    y = pad
    # Barra ANVISA RDC 216/2004
    draw.rounded_rectangle((pad, y, w - pad, y + header_h), radius=5, fill=0)
    hdr_txt = f"ANVISA RDC 216 • {operation_type.upper()[:22]}"
    bb_h = draw.textbbox((0, 0), hdr_txt, font=f_bar)
    draw.text(((w - (bb_h[2] - bb_h[0])) // 2, y + 5), hdr_txt, font=f_bar, fill=255)
    y += header_h + 8

    if corner_logo is not None:
        lx = w - pad - corner_logo.width
        canvas.paste(corner_logo, (lx, y))

    ty = y
    if business_name.strip() and corner_logo is None:
        draw.text((pad, ty), business_name.strip().upper()[:30], font=f_lbl, fill=0)
        ty += 16

    for ln in prod_lines:
        draw.text((pad, ty), ln, font=f_prod, fill=0)
        ty += 27

    y += prod_h + 6

    # Destaque de VALIDADE
    draw.rounded_rectangle((pad, y, w - pad, y + exp_box_h), radius=6, fill=0)
    draw.text((pad + 8, y + 4), f"VALIDADE ({days_label.upper()}):", font=f_val_days, fill=255)
    draw.text((pad + 8, y + 26), exp_str, font=f_exp, fill=255)
    y += exp_box_h + 8

    for lbl, val in rows:
        draw.text((pad, y), lbl, font=f_lbl, fill=0)
        draw.text((pad, y + 15), val[:38], font=f_val, fill=0)
        y += 33
        draw.line((pad, y, w - pad, y), fill=0, width=1)
        y += 2

    if show_author:
        note = author_footer_if_no_logo.strip()
        bb = draw.textbbox((0, 0), note, font=f_tiny)
        draw.text(((w - (bb[2] - bb[0])) // 2, total_h - pad - 14), note, font=f_tiny, fill=0)

    return canvas.point(lambda p: 255 if p >= 128 else 0, mode="1")

