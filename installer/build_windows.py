import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.brand_assets import ensure_brand_assets  # noqa: E402


def _ensure_wizard_banners(logo_path: Path) -> None:
    """Gera banners BMP elegantes em 24-bit com a logo OFICIAL do Printaí Pro para o instalador Windows."""
    assets_dir = ROOT / "assets"
    big_bmp = assets_dir / "wizard_banner.bmp"
    small_bmp = assets_dir / "wizard_small.bmp"

    # Banner lateral grande (164 x 314 px) — degradê índigo/azul moderno + logo oficial + assinatura
    bw, bh = 164, 314
    banner = Image.new("RGB", (bw, bh), (30, 58, 138))
    px = banner.load()
    for y in range(bh):
        t = y / float(bh - 1)
        r = int(round(37 + (15 - 37) * t))
        g = int(round(99 + (23 - 99) * t))
        b = int(round(235 + (42 - 235) * t))
        for x in range(bw):
            px[x, y] = (r, g, b)

    draw = ImageDraw.Draw(banner)
    # Cartão translúcido sutil para destacar a logo oficial do programa
    draw.rounded_rectangle((34, 46, 130, 142), radius=24, fill=(255, 255, 255))
    if logo_path.exists():
        with Image.open(logo_path) as lg:
            lg_res = lg.convert("RGBA").resize((76, 76), Image.Resampling.LANCZOS)
        banner.paste(lg_res, (44, 56), lg_res)

    try:
        f_title = ImageFont.truetype("segoeuib.ttf", 19)
        f_sub = ImageFont.truetype("segoeui.ttf", 11)
        f_copy = ImageFont.truetype("segoeuib.ttf", 11)
    except Exception:
        f_title = f_sub = f_copy = ImageFont.load_default()

    for text, y_pos, font, col in (
        ("Printaí Pro", 160, f_title, (255, 255, 255)),
        ("v1.0.0 • 58 mm", 186, f_sub, (191, 219, 254)),
        ("Feito por", 252, f_sub, (148, 163, 184)),
        ("Guilherme Pessoa", 268, f_copy, (255, 255, 255)),
        ("@pessgui", 285, f_copy, (96, 165, 250)),
    ):
        bb = draw.textbbox((0, 0), text, font=font)
        tw = bb[2] - bb[0]
        draw.text(((bw - tw) // 2, y_pos), text, font=font, fill=col)

    banner.save(big_bmp, format="BMP")

    # Ícone pequeno do cabeçalho do instalador (55 x 58 px)
    small = Image.new("RGB", (55, 58), (255, 255, 255))
    if logo_path.exists():
        with Image.open(logo_path) as lg:
            lg_sm = lg.convert("RGBA").resize((46, 46), Image.Resampling.LANCZOS)
        small.paste(lg_sm, (4, 6), lg_sm)
    small.save(small_bmp, format="BMP")


def build_exe_and_installer() -> None:
    icon_path, logo_path, _ = ensure_brand_assets()
    _ensure_wizard_banners(logo_path)
    venv_pyi = ROOT / "venv" / "Scripts" / "pyinstaller.exe"
    pyinstaller_exe = str(venv_pyi) if venv_pyi.exists() else (shutil.which("pyinstaller") or "pyinstaller")
    version_file = ROOT / "installer" / "version_info.txt"

    excludes = [
        "tkinter",
        "_tkinter",
        "customtkinter",
        "onnxruntime",
        "pymupdf_layout",
        "pymupdf4llm",
        "networkx",
        "numpy",
        "PySide6.QtWebEngineCore",
        "PySide6.QtWebEngineWidgets",
        "PySide6.QtQml",
        "PySide6.QtQuick",
        "PySide6.QtQuickWidgets",
        "PySide6.Qt3DCore",
        "PySide6.Qt3DRender",
        "PySide6.QtMultimedia",
        "PySide6.QtPdf",
        "PySide6.QtSql",
        "PySide6.QtTest",
    ]

    cmd = [
        str(pyinstaller_exe),
        "--noconfirm",
        "--clean",
        "--onedir",
        "--windowed",
        "--name",
        "PrintaiPro",
        "--icon",
        str(icon_path),
        "--hidden-import",
        "win32print",
        "--hidden-import",
        "pymupdf",
        "--hidden-import",
        "docx",
        "--add-data",
        f"{ROOT / 'assets'};assets",
    ]
    if version_file.exists():
        cmd.extend(["--version-file", str(version_file)])

    for ex in excludes:
        cmd.extend(["--exclude-module", ex])
    cmd.append(str(ROOT / "main.py"))

    print(">> Empacotando Printaí Pro (Qt6 Ultra-Fast + Metadados PE) com PyInstaller...")
    subprocess.run(cmd, cwd=str(ROOT), check=True)

    dist_app = ROOT / "dist" / "PrintaiPro"
    dest_assets = dist_app / "assets"
    if dest_assets.exists():
        shutil.rmtree(dest_assets)
    shutil.copytree(ROOT / "assets", dest_assets)

    for doc_name in ("LICENSE.txt", "SOBRE_E_CREDITOS.txt"):
        src_doc = ROOT / doc_name
        if src_doc.exists():
            shutil.copy2(src_doc, dist_app / doc_name)

    print(f">> Build finalizado com sucesso: {dist_app / 'PrintaiPro.exe'}")


if __name__ == "__main__":
    build_exe_and_installer()
