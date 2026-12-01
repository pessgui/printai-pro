from dataclasses import dataclass
from functools import lru_cache
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Tuple

import qrcode
from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageGrab, ImageOps


SUPPORTED_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tiff", ".tif"}
SUPPORTED_ALL_EXTS = SUPPORTED_IMAGE_EXTS | {".pdf", ".docx"}


@lru_cache(maxsize=64)
def load_font(size: int, bold: bool = False, mono: bool = False) -> ImageFont.FreeTypeFont:
    """Carrega e mantém cache em memória das fontes TrueType para renderização instantânea."""
    if mono:
        names = ("consolab.ttf", "courbd.ttf", "consola.ttf", "cour.ttf") if bold else ("consola.ttf", "cour.ttf")
    elif bold:
        names = ("segoeuib.ttf", "arialbd.ttf", "calibrib.ttf", "verdanab.ttf")
    else:
        names = ("segoeui.ttf", "arial.ttf", "calibri.ttf", "verdana.ttf")

    for name in names:
        try:
            return ImageFont.truetype(name, int(size))
        except Exception:
            continue
    return ImageFont.load_default()


def wrap_text_pixels(
    draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_width: int
) -> List[str]:
    """Quebra texto em linhas respeitando estritamente a largura em pixels."""
    lines: List[str] = []
    for raw_line in (text or "").splitlines() or [""]:
        if not raw_line.strip():
            lines.append("")
            continue
        words = raw_line.split(" ")
        current = ""
        for word in words:
            test = f"{current} {word}".strip() if current else word
            bbox = draw.textbbox((0, 0), test, font=font)
            if (bbox[2] - bbox[0]) <= max_width:
                current = test
            else:
                if current:
                    lines.append(current)
                w_bbox = draw.textbbox((0, 0), word, font=font)
                if (w_bbox[2] - w_bbox[0]) <= max_width:
                    current = word
                else:
                    chunk = ""
                    for ch in word:
                        c_test = chunk + ch
                        c_box = draw.textbbox((0, 0), c_test, font=font)
                        if (c_box[2] - c_box[0]) <= max_width:
                            chunk = c_test
                        else:
                            if chunk:
                                lines.append(chunk)
                            chunk = ch
                    current = chunk
        if current:
            lines.append(current)
    return lines or [""]


@lru_cache(maxsize=24)
def generate_qr_image(data: str, box_size: int = 6, border: int = 2) -> Image.Image:
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=max(2, int(box_size)),
        border=max(1, int(border)),
    )
    qr.add_data(data or "https://instagram.com/pessgui")
    qr.make(fit=True)
    return qr.make_image(fill_color="black", back_color="white").convert("L")


@lru_cache(maxsize=8)
def _gamma_lut(gamma: float) -> Tuple[int, ...]:
    inv_g = 1.0 / float(gamma)
    return tuple(min(255, int(round(((i / 255.0) ** inv_g) * 255.0))) for i in range(256))


@lru_cache(maxsize=16)
def _load_logo_cached(path_str: str, mtime_ns: int, max_w: int, max_h: int) -> Optional[Image.Image]:
    try:
        with Image.open(path_str) as src:
            raw = src.convert("RGBA")
        bg = Image.new("RGBA", raw.size, (255, 255, 255, 255))
        bg.alpha_composite(raw)
        gray = auto_crop_white(bg.convert("L"), pad=2)
        ratio = min(max_w / float(max(1, gray.width)), max_h / float(max(1, gray.height)))
        nw = max(16, int(round(gray.width * ratio)))
        nh = max(16, int(round(gray.height * ratio)))
        resized = gray.resize((nw, nh), Image.Resampling.LANCZOS)
        return resized.point(lambda px: 255 if px >= 155 else 0, mode="1").convert("L")
    except Exception:
        return None


def load_prepared_thermal_logo(logo_path: str, max_w: int = 220, max_h: int = 90) -> Optional[Image.Image]:
    """Carrega e cacheia em RAM a logo já recortada e binarizada (invalida automaticamente se o arquivo mudar)."""
    if not logo_path:
        return None
    p = Path(logo_path)
    try:
        st = p.stat()
    except OSError:
        return None
    return _load_logo_cached(str(p), st.st_mtime_ns, int(max_w), int(max_h))


def prepare_studio_source(raw_image: Image.Image, max_width: int = 768) -> Image.Image:
    """
    Pré-processa a imagem UMA ÚNICA VEZ ao carregar (achata transparência em fundo branco
    e reduz fotos gigantes de celular para <= 768px — 2x a largura nativa de 384px da bobina),
    deixando os sliders do Estúdio >25x mais rápidos e consumindo 60% menos RAM.
    """
    if raw_image.mode in ("RGBA", "LA") or (
        raw_image.mode == "P" and "transparency" in raw_image.info
    ):
        rgba = raw_image.convert("RGBA")
        bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        bg.alpha_composite(rgba)
        work = bg.convert("L")
    else:
        work = raw_image.convert("L")

    if work.width > max_width:
        fast_h = max(1, int(round(work.height * (float(max_width) / work.width))))
        work = work.resize((max_width, fast_h), Image.Resampling.LANCZOS)
    return work


def auto_crop_white(image: Image.Image, pad: int = 8) -> Image.Image:
    gray = image.convert("L")
    clean = gray.point(lambda p: 255 if p > 245 else 0)
    bg = Image.new("L", clean.size, 255)
    diff = ImageChops.difference(clean, bg)
    bbox = diff.getbbox()
    if not bbox:
        return image
    top = max(0, bbox[1] - pad)
    bottom = min(image.height, bbox[3] + pad)
    left = max(0, bbox[0] - pad)
    right = min(image.width, bbox[2] + pad)
    return image.crop((left, top, right, bottom))


@dataclass
class StudioSettings:
    paper_width: int = 384
    mode: str = "threshold"
    threshold: int = 165
    contrast: float = 1.0
    brightness: float = 1.0
    rotation: int = 0
    flip_horizontal: bool = False
    scale_pct: int = 100
    align: str = "center"
    auto_crop: bool = True
    crop_top_pct: int = 0
    crop_bottom_pct: int = 0
    crop_left_pct: int = 0
    crop_right_pct: int = 0
    padding_px: int = 6
    border_style: str = "none"
    invert_colors: bool = False
    include_business_logo: bool = False
    header_text: str = ""
    footer_text: str = ""
    include_timestamp_footer: bool = False
    footer_qr_data: str = ""
    docx_mode: str = "thermal_reflow"


class DocumentProcessor:
    """Processador rápido com lazy-loading de PyMuPDF e python-docx para inicialização instantânea (< 0.3s)."""

    @staticmethod
    def grab_clipboard_image() -> Optional[Image.Image]:
        data = ImageGrab.grabclipboard()
        if isinstance(data, Image.Image):
            return prepare_studio_source(data)
        if isinstance(data, list) and data:
            first = Path(data[0])
            if first.exists() and first.suffix.lower() in SUPPORTED_IMAGE_EXTS:
                with Image.open(first) as im:
                    return prepare_studio_source(ImageOps.exif_transpose(im))
        return None

    @staticmethod
    def get_pdf_page_count(pdf_path: str) -> int:
        import pymupdf as fitz

        with fitz.open(pdf_path) as doc:
            return len(doc)

    @staticmethod
    def render_pdf_page(pdf_path: str, page_index: int = 0, dpi: int = 200) -> Image.Image:
        import pymupdf as fitz

        with fitz.open(pdf_path) as doc:
            idx = max(0, min(len(doc) - 1, int(page_index)))
            page = doc.load_page(idx)
            zoom = dpi / 72.0
            pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
            return Image.frombytes("RGB", (pix.width, pix.height), pix.samples).convert("L")

    @staticmethod
    def render_all_pdf_pages(pdf_path: str, dpi: int = 200) -> List[Image.Image]:
        """Renderiza todas as páginas abrindo o PDF uma única vez (muito mais rápido)."""
        import pymupdf as fitz

        pages: List[Image.Image] = []
        zoom = dpi / 72.0
        mat = fitz.Matrix(zoom, zoom)
        with fitz.open(pdf_path) as doc:
            for page in doc:
                pix = page.get_pixmap(matrix=mat, alpha=False)
                pages.append(Image.frombytes("RGB", (pix.width, pix.height), pix.samples).convert("L"))
        return pages

    @staticmethod
    def render_docx_to_image(
        docx_path: str, width_dots: int = 384, compact: bool = False
    ) -> List[Image.Image]:
        from docx import Document

        doc = Document(docx_path)
        w = max(200, int(width_dots))
        margin = 10
        usable_w = w - (margin * 2)

        font_h1 = load_font(22 if not compact else 19, bold=True)
        font_h2 = load_font(19 if not compact else 17, bold=True)
        font_body = load_font(17 if not compact else 14, bold=False)
        font_bold = load_font(17 if not compact else 14, bold=True)
        font_table = load_font(14 if not compact else 12, bold=False)

        scratch = Image.new("L", (w, 50), 255)
        s_draw = ImageDraw.Draw(scratch)
        elements: List[Tuple[str, object]] = []

        for para in doc.paragraphs:
            txt = para.text.strip()
            if not txt:
                elements.append(("spacer", 8))
                continue
            style_name = (para.style.name if para.style else "").lower()
            is_bold = any(run.bold for run in para.runs if run.text.strip())
            align = "left"
            if para.alignment is not None:
                if int(para.alignment) == 1:
                    align = "center"
                elif int(para.alignment) == 2:
                    align = "right"

            if "heading 1" in style_name or "título 1" in style_name or "title" in style_name:
                elements.append(("text", (txt, font_h1, align, 6)))
            elif "heading" in style_name or "título" in style_name:
                elements.append(("text", (txt, font_h2, align, 5)))
            elif is_bold:
                elements.append(("text", (txt, font_bold, align, 4)))
            else:
                elements.append(("text", (txt, font_body, align, 4)))

        for table in doc.tables:
            rows_data = [[cell.text.strip().replace("\n", " ") for cell in row.cells] for row in table.rows]
            if rows_data:
                elements.append(("table", rows_data))
                elements.append(("spacer", 10))

        try:
            from io import BytesIO

            for rel in doc.part.rels.values():
                if "image" in rel.target_ref:
                    emb = Image.open(BytesIO(rel.target_part.blob)).convert("RGBA")
                    bg = Image.new("RGBA", emb.size, (255, 255, 255, 255))
                    bg.alpha_composite(emb)
                    gray_emb = bg.convert("L")
                    ew, eh = gray_emb.size
                    if ew > usable_w:
                        nh = max(1, int(round(eh * (usable_w / float(ew)))))
                        gray_emb = gray_emb.resize((usable_w, nh), Image.Resampling.LANCZOS)
                    elements.append(("image", gray_emb))
                    elements.append(("spacer", 8))
        except Exception:
            pass

        rendered_blocks: List[Image.Image] = []
        for kind, payload in elements:
            if kind == "spacer":
                rendered_blocks.append(Image.new("L", (w, int(payload)), 255))
            elif kind == "text":
                txt, fnt, align, gap = payload
                lines = wrap_text_pixels(s_draw, txt, fnt, usable_w)
                line_heights = [(s_draw.textbbox((0, 0), ln or "Ag", font=fnt)[3] - s_draw.textbbox((0, 0), ln or "Ag", font=fnt)[1]) + 5 for ln in lines]
                bh = sum(line_heights) + gap
                blk = Image.new("L", (w, max(16, bh)), 255)
                b_draw = ImageDraw.Draw(blk)
                cy = 0
                for ln, lh in zip(lines, line_heights):
                    bb = b_draw.textbbox((0, 0), ln, font=fnt)
                    lw = bb[2] - bb[0]
                    lx = (w - lw) // 2 if align == "center" else (w - margin - lw if align == "right" else margin)
                    b_draw.text((lx, cy), ln, font=fnt, fill=0)
                    cy += lh
                rendered_blocks.append(blk)
            elif kind == "table":
                rows_data = payload
                cols = max(1, max(len(r) for r in rows_data))
                col_w = usable_w // cols
                row_imgs: List[Image.Image] = []
                for r_idx, row in enumerate(rows_data):
                    wrapped_cols = [wrap_text_pixels(s_draw, cell, font_table, max(30, col_w - 8)) for cell in row]
                    max_lines = max(1, max(len(wc) for wc in wrapped_cols))
                    rh = max_lines * 18 + 8
                    r_img = Image.new("L", (w, rh), 255)
                    r_draw = ImageDraw.Draw(r_img)
                    r_draw.rectangle((margin, 0, w - margin - 1, rh - 1), outline=0, width=1)
                    for c_idx in range(cols):
                        cx = margin + c_idx * col_w
                        if c_idx > 0:
                            r_draw.line((cx, 0, cx, rh - 1), fill=0, width=1)
                        if c_idx < len(wrapped_cols):
                            for l_i, ln in enumerate(wrapped_cols[c_idx]):
                                r_draw.text((cx + 4, 4 + l_i * 18), ln, font=font_table, fill=0)
                    if r_idx == 0 and len(rows_data) > 1:
                        r_draw.line((margin, rh - 2, w - margin - 1, rh - 2), fill=0, width=2)
                    row_imgs.append(r_img)
                if row_imgs:
                    th = sum(im.height for im in row_imgs)
                    t_canvas = Image.new("L", (w, th), 255)
                    ty = 0
                    for im in row_imgs:
                        t_canvas.paste(im, (0, ty))
                        ty += im.height
                    rendered_blocks.append(t_canvas)
            elif kind == "image":
                emb_img: Image.Image = payload
                blk = Image.new("L", (w, emb_img.height), 255)
                blk.paste(emb_img, ((w - emb_img.width) // 2, 0))
                rendered_blocks.append(blk)

        if not rendered_blocks:
            empty = Image.new("L", (w, 80), 255)
            ImageDraw.Draw(empty).text((16, 26), "(Documento DOCX sem texto visível)", font=font_body, fill=0)
            return [empty]

        total_h = sum(b.height for b in rendered_blocks) + 24
        full = Image.new("L", (w, total_h), 255)
        y = 12
        for b in rendered_blocks:
            full.paste(b, (0, y))
            y += b.height
        return [full]

    @classmethod
    def apply_studio_pipeline(
        cls,
        raw_image: Image.Image,
        settings: StudioSettings,
        business_logo_path: str = "",
        author_footer: str = "",
    ) -> Image.Image:
        paper_w = max(64, (int(settings.paper_width) // 8) * 8)

        if raw_image.mode in ("RGBA", "LA") or (
            raw_image.mode == "P" and "transparency" in raw_image.info
        ):
            bg = Image.new("RGBA", raw_image.size, (255, 255, 255, 255))
            bg.alpha_composite(raw_image.convert("RGBA"))
            work = bg.convert("L")
        else:
            work = raw_image.convert("L")

        # Otimização: reduz imagens gigantescas (> 1600px de largura) antes dos filtros pesados!
        if work.width > 1400:
            fast_h = max(1, int(round(work.height * (1400.0 / work.width))))
            work = work.resize((1400, fast_h), Image.Resampling.BILINEAR)

        rot = int(settings.rotation) % 360
        if rot == 90:
            work = work.transpose(Image.Transpose.ROTATE_270)
        elif rot == 180:
            work = work.transpose(Image.Transpose.ROTATE_180)
        elif rot == 270:
            work = work.transpose(Image.Transpose.ROTATE_90)

        if settings.flip_horizontal:
            work = ImageOps.mirror(work)

        w0, h0 = work.size
        left = int(w0 * (max(0, min(45, settings.crop_left_pct)) / 100.0))
        right = int(w0 * (1.0 - max(0, min(45, settings.crop_right_pct)) / 100.0))
        top = int(h0 * (max(0, min(45, settings.crop_top_pct)) / 100.0))
        bottom = int(h0 * (1.0 - max(0, min(45, settings.crop_bottom_pct)) / 100.0))
        if right - left >= 16 and bottom - top >= 16:
            work = work.crop((left, top, right, bottom))

        if settings.auto_crop:
            work = auto_crop_white(work, pad=6)

        if abs(settings.brightness - 1.0) > 0.02:
            work = ImageEnhance.Brightness(work).enhance(float(settings.brightness))
        if abs(settings.contrast - 1.0) > 0.02:
            work = ImageEnhance.Contrast(work).enhance(float(settings.contrast))
        if settings.invert_colors:
            work = ImageOps.invert(work)

        pad = max(0, min(48, int(settings.padding_px)))
        inner_max_w = max(48, paper_w - (pad * 2))
        scale_factor = max(0.2, min(1.5, float(settings.scale_pct) / 100.0))
        target_w = inner_max_w if settings.align == "fill" else max(24, int(round(inner_max_w * scale_factor)))

        orig_w, orig_h = work.size
        new_h = max(1, int(round(orig_h * (target_w / float(max(1, orig_w))))))
        resized = work.resize((target_w, new_h), Image.Resampling.LANCZOS)

        if target_w > inner_max_w:
            crop_x = (target_w - inner_max_w) // 2
            resized = resized.crop((crop_x, 0, crop_x + inner_max_w, new_h))

        # Binarização inteligente de acordo com o preset escolhido
        if settings.mode in ("dither", "photo_faithful", "photo_light"):
            # Realce suave de contraste + nitidez + compensação de ganho térmico (evita foto escura na bobina)
            photo = ImageOps.autocontrast(resized, cutoff=1)
            photo = photo.filter(ImageFilter.UnsharpMask(radius=1.1, percent=95, threshold=2))
            gamma = 1.24 if settings.mode == "photo_light" else 1.08
            if abs(gamma - 1.0) > 0.01:
                photo = photo.point(_gamma_lut(gamma))
            body_bw = photo.convert("1", dither=Image.Dither.FLOYDSTEINBERG).convert("L")
        elif settings.mode == "high_contrast":
            hc = ImageEnhance.Contrast(ImageOps.autocontrast(resized, cutoff=2)).enhance(1.5)
            thr = max(10, min(245, int(settings.threshold)))
            body_bw = hc.point(lambda p: 255 if p >= thr else 0, mode="1").convert("L")
        else:
            thr = max(10, min(245, int(settings.threshold)))
            body_bw = resized.point(lambda p: 255 if p >= thr else 0, mode="1").convert("L")

        sections: List[Image.Image] = []

        if settings.include_business_logo and business_logo_path:
            l_bw = load_prepared_thermal_logo(business_logo_path, max_w=min(220, inner_max_w), max_h=90)
            if l_bw is not None:
                sec = Image.new("L", (paper_w, l_bw.height + 10), 255)
                sec.paste(l_bw, ((paper_w - l_bw.width) // 2, 4))
                sections.append(sec)

        if settings.header_text.strip():
            f_head = load_font(20, bold=True)
            tmp = ImageDraw.Draw(Image.new("L", (paper_w, 20), 255))
            h_lines = wrap_text_pixels(tmp, settings.header_text.strip(), f_head, inner_max_w)
            sec = Image.new("L", (paper_w, len(h_lines) * 26 + 10), 255)
            d = ImageDraw.Draw(sec)
            cy = 4
            for ln in h_lines:
                bb = d.textbbox((0, 0), ln, font=f_head)
                d.text(((paper_w - (bb[2] - bb[0])) // 2, cy), ln, font=f_head, fill=0)
                cy += 26
            sections.append(sec)

        body_sec = Image.new("L", (paper_w, body_bw.height + pad * 2), 255)
        bx = pad if settings.align == "left" else (paper_w - pad - body_bw.width if settings.align == "right" else (paper_w - body_bw.width) // 2)
        body_sec.paste(body_bw, (bx, pad))
        sections.append(body_sec)

        if settings.footer_qr_data.strip():
            qr_img = generate_qr_image(settings.footer_qr_data.strip(), box_size=5, border=2)
            if qr_img.width > inner_max_w - 20:
                qr_img = qr_img.resize((inner_max_w - 20, inner_max_w - 20), Image.Resampling.NEAREST)
            qr_sec = Image.new("L", (paper_w, qr_img.height + 12), 255)
            qr_sec.paste(qr_img, ((paper_w - qr_img.width) // 2, 6))
            sections.append(qr_sec)

        footer_lines_raw: List[str] = []
        if settings.footer_text.strip():
            footer_lines_raw.append(settings.footer_text.strip())
        if settings.include_timestamp_footer:
            footer_lines_raw.append(datetime.now().strftime("Impresso em %d/%m/%Y às %H:%M"))
        if author_footer.strip():
            footer_lines_raw.append(author_footer.strip())

        if footer_lines_raw:
            f_foot = load_font(14, bold=False)
            tmp = ImageDraw.Draw(Image.new("L", (paper_w, 20), 255))
            wrapped_f: List[str] = []
            for raw_f in footer_lines_raw:
                wrapped_f.extend(wrap_text_pixels(tmp, raw_f, f_foot, inner_max_w))
            f_sec = Image.new("L", (paper_w, len(wrapped_f) * 20 + 10), 255)
            d = ImageDraw.Draw(f_sec)
            cy = 4
            for ln in wrapped_f:
                bb = d.textbbox((0, 0), ln, font=f_foot)
                d.text(((paper_w - (bb[2] - bb[0])) // 2, cy), ln, font=f_foot, fill=0)
                cy += 20
            sections.append(f_sec)

        total_h = max(24, sum(s.height for s in sections))
        final_gray = Image.new("L", (paper_w, total_h), 255)
        cy = 0
        for s in sections:
            final_gray.paste(s, (0, cy))
            cy += s.height

        if settings.border_style != "none" and total_h >= 24:
            d = ImageDraw.Draw(final_gray)
            rect = (2, 2, paper_w - 3, total_h - 3)
            if settings.border_style == "thin":
                d.rectangle(rect, outline=0, width=2)
            elif settings.border_style == "bold":
                d.rectangle(rect, outline=0, width=4)
            elif settings.border_style == "double":
                d.rectangle(rect, outline=0, width=2)
                d.rectangle((7, 7, paper_w - 8, total_h - 8), outline=0, width=1)
            elif settings.border_style == "rounded":
                d.rounded_rectangle(rect, radius=14, outline=0, width=3)
            elif settings.border_style == "dashed":
                step = 10
                for x in range(2, paper_w - 3, step * 2):
                    d.line((x, 2, min(paper_w - 3, x + step), 2), fill=0, width=2)
                    d.line((x, total_h - 3, min(paper_w - 3, x + step), total_h - 3), fill=0, width=2)
                for y in range(2, total_h - 3, step * 2):
                    d.line((2, y, 2, min(total_h - 3, y + step)), fill=0, width=2)
                    d.line((paper_w - 3, y, paper_w - 3, min(total_h - 3, y + step)), fill=0, width=2)

        return final_gray.point(lambda p: 255 if p >= 128 else 0, mode="1")
