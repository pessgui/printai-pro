from pathlib import Path
from typing import Tuple
from PIL import Image, ImageDraw, ImageFont

from core.config_manager import get_app_root


def _load_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    candidates = (
        ["segoeui.ttf", "arial.ttf"]
        if not bold
        else ["segoeuib.ttf", "calibrib.ttf", "arialbd.ttf", "segoeui.ttf"]
    )
    for name in candidates:
        try:
            return ImageFont.truetype(name, size)
        except Exception:
            continue
    return ImageFont.load_default()


def ensure_brand_assets() -> Tuple[Path, Path, Path]:
    """
    Gera automaticamente (caso não existam) os ícones e emblemas oficiais em alta resolução:
    - assets/app_icon.ico (Ícone nativo do Windows e atalhos)
    - assets/app_logo.png (Logo horizontal/quadrada do Printaí Pro)
    - assets/author_badge.png (Selo autoral @pessgui)
    """
    assets_dir = get_app_root() / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)

    icon_path = assets_dir / "app_icon.ico"
    logo_path = assets_dir / "app_logo.png"
    badge_path = assets_dir / "author_badge.png"

    if not logo_path.exists() or not icon_path.exists():
        size = 256
        img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        # Fundo Índigo/Azul moderno estilo app criativo
        draw.rounded_rectangle((12, 12, 244, 244), radius=56, fill=(59, 91, 219, 255))
        # Detalhe luminoso superior sutil
        draw.rounded_rectangle((20, 20, 236, 120), radius=48, fill=(76, 110, 245, 90))

        # Papel/bobina saindo do topo
        draw.rounded_rectangle((70, 34, 186, 115), radius=14, fill=(255, 255, 255, 255))
        # Linhas simulando recibo/QR code no papel
        draw.rounded_rectangle((88, 52, 152, 62), radius=4, fill=(59, 91, 219, 255))
        draw.rounded_rectangle((88, 72, 168, 80), radius=4, fill=(148, 163, 184, 255))

        # Corpo da mini impressora térmica estilizada
        draw.rounded_rectangle((44, 102, 212, 198), radius=26, fill=(30, 41, 59, 255))
        # Fenda da bobina
        draw.rounded_rectangle((62, 112, 194, 124), radius=6, fill=(15, 23, 42, 255))
        # Papel impresso saindo para baixo com serrilha
        draw.rounded_rectangle((70, 146, 186, 222), radius=10, fill=(248, 250, 252, 255))
        draw.rounded_rectangle((88, 162, 168, 172), radius=4, fill=(37, 99, 235, 255))
        draw.rounded_rectangle((88, 182, 144, 190), radius=4, fill=(100, 116, 139, 255))
        # LED verde indicando impressora pronta
        draw.ellipse((176, 128, 192, 144), fill=(16, 185, 129, 255))

        img.save(logo_path, format="PNG")
        img.save(
            icon_path,
            format="ICO",
            sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)],
        )

    if not badge_path.exists():
        b_size = 128
        badge = Image.new("RGBA", (b_size, b_size), (0, 0, 0, 0))
        b_draw = ImageDraw.Draw(badge)
        b_draw.rounded_rectangle((6, 6, 122, 122), radius=32, fill=(30, 41, 59, 255))
        b_draw.rounded_rectangle(
            (10, 10, 118, 118), radius=28, outline=(99, 102, 241, 255), width=4
        )
        font = _load_font(46, bold=True)
        text = "GP"
        bbox = b_draw.textbbox((0, 0), text, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        b_draw.text(
            ((b_size - tw) / 2, (b_size - th) / 2 - 6),
            text,
            font=font,
            fill=(255, 255, 255, 255),
        )
        badge.save(badge_path, format="PNG")

    # Micro-ícones de UI nítidos para QComboBox, QSpinBox e QCheckBox
    chev_down = assets_dir / "ui_chevron_down.png"
    chev_up = assets_dir / "ui_chevron_up.png"
    chk_white = assets_dir / "ui_check_white.png"

    if not chev_down.exists():
        im = Image.new("RGBA", (24, 24), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.line([(6, 9), (12, 15), (18, 9)], fill=(100, 116, 139, 255), width=3, joint="curve")
        im.save(chev_down, format="PNG")

    if not chev_up.exists():
        im = Image.new("RGBA", (24, 24), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.line([(6, 15), (12, 9), (18, 15)], fill=(100, 116, 139, 255), width=3, joint="curve")
        im.save(chev_up, format="PNG")

    if not chk_white.exists():
        im = Image.new("RGBA", (24, 24), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.line([(5, 12), (10, 17), (19, 7)], fill=(255, 255, 255, 255), width=3, joint="curve")
        im.save(chk_white, format="PNG")

    return icon_path, logo_path, badge_path

