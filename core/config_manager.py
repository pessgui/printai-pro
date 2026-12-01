import hashlib
import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any, Dict


def get_app_root() -> Path:
    """Retorna a pasta raiz do aplicativo (código-fonte ou executável PyInstaller)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def get_resource_path(relative_path: str) -> Path:
    """Retorna o caminho de um asset empacotado (compatível com PyInstaller _MEIPASS)."""
    base_path = Path(getattr(sys, "_MEIPASS", get_app_root()))
    candidate = base_path / relative_path
    if candidate.exists():
        return candidate
    return get_app_root() / relative_path


def get_data_dir() -> Path:
    """
    Diretório persistente para config.json, SQLite, logos e modelos personalizados.
    Usa %APPDATA%\\PrintaiPro para preservar inventário e logos tanto no modo Python
    quanto no executável instalado (.exe), espelhando config.json na pasta local se possível.
    """
    appdata = os.environ.get("APPDATA")
    if appdata:
        data_dir = Path(appdata) / "PrintaiPro"
    else:
        data_dir = get_app_root() / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "logos").mkdir(parents=True, exist_ok=True)
    (data_dir / "templates").mkdir(parents=True, exist_ok=True)
    return data_dir


DEFAULT_CONFIG: Dict[str, Any] = {
    # Conexão da Impressora
    "connection_mode": "spooler",  # "com" | "spooler" | "wifi"
    "com_port": "",
    "baudrate": 9600,
    "spooler_printer": "",
    "wifi_enabled": False,
    "wifi_ip": "192.168.0.100",
    "wifi_port": 9100,
    "auto_switch_usb": True,
    # Especificações de Hardware (Oi Vida OI-1005 padrão = 384 dots / 48mm útil em bobina 58mm)
    "paper_width_dots": 384,
    "feed_lines": 4,
    "end_feed_mm": 7.0,  # Espaço extra em branco ao final (padrão = 7 mm) para rasgar sem cortar a impressão
    "slice_height": 96,
    "slice_delay_ms": 25,
    "text_mode": "graphic",  # "graphic" (100% PT-BR fiel) | "escpos_raw"
    "codepage": "CP860",
    # Configurações de Bobina & Etiqueta Adesiva
    "media_mode": "continuous",  # "continuous" (térmica normal ou adesiva contínua) | "gap_fixed" (pré-cortada)
    "adhesive_cut_line": True,  # Linha tracejada de corte entre etiquetas no modo contínuo
    "fixed_label_height_mm": 35.0,
    "fixed_label_gap_mm": 3.0,
    "label_extra_feed_dots": 16,
    # Identidade do Estabelecimento & Autoria (@pessgui)
    "business_name": "",
    "business_doc": "",
    "business_phone": "",
    "business_address": "",
    "business_logo_path": "",
    "author_logo_path": "",
    "print_author_footer_when_no_logo": True,
    "author_signature": "Feito por Guilherme Pessoa • @pessgui",
    # Pix Manual Opcional (DESATIVADO por padrão conforme solicitado)
    "manual_pix_saved_key": "",
    # Aparência & Administração
    "appearance_mode": "Light",  # "Light" (Clean Claro estilo Canva) | "Dark"
    "admin_pin_enabled": False,
    "admin_pin_hash": "",
    # Preferências do Estúdio Mini-Canva
    "default_binarization": "threshold",  # "threshold" | "dither"
    "default_threshold": 165,
    "default_autocrop": True,
}


class ConfigManager:
    """Gerencia leitura e gravação automática de preferências em config.json."""

    def __init__(self) -> None:
        self.data_dir = get_data_dir()
        self.config_path = self.data_dir / "config.json"
        self.local_mirror_path = get_app_root() / "config.json"
        self.config: Dict[str, Any] = dict(DEFAULT_CONFIG)
        self.load()

    def load(self) -> Dict[str, Any]:
        source = None
        if self.config_path.exists():
            source = self.config_path
        elif self.local_mirror_path.exists():
            source = self.local_mirror_path

        dirty = source is None
        if source is not None:
            try:
                loaded = json.loads(source.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    missing_keys = set(DEFAULT_CONFIG.keys()) - set(loaded.keys())
                    self.config.update(loaded)
                    if missing_keys or source != self.config_path:
                        dirty = True
            except Exception:
                dirty = True

        # Ao abrir o programa, o tema padrão deve iniciar sempre no modo Claro (Light)
        if self.config.get("appearance_mode") != "Light":
            self.config["appearance_mode"] = "Light"
            dirty = True

        # Verifica se o usuário colocou uma logo pessoal na pasta do projeto (ex: minha_logo.png)
        if not self.config.get("author_logo_path"):
            for candidate_name in ("minha_logo.png", "minha_logo.jpg", "logo_pessgui.png"):
                candidate = get_app_root() / candidate_name
                if candidate.exists():
                    self.config["author_logo_path"] = str(candidate)
                    dirty = True
                    break

        if dirty:
            self.save()
        return self.config

    def save(self) -> None:
        # Persiste sempre "Light" como modo inicial padrão ao abrir o aplicativo
        to_disk = dict(self.config)
        to_disk["appearance_mode"] = "Light"
        payload = json.dumps(to_disk, indent=2, ensure_ascii=False)
        try:
            self.config_path.write_text(payload, encoding="utf-8")
        except Exception:
            pass
        # Espelha na pasta raiz se não estiver em Program Files somente-leitura
        if not getattr(sys, "frozen", False):
            try:
                self.local_mirror_path.write_text(payload, encoding="utf-8")
            except Exception:
                pass

    def get(self, key: str, default: Any = None) -> Any:
        return self.config.get(key, DEFAULT_CONFIG.get(key, default))

    def set(self, key: str, value: Any, auto_save: bool = True) -> None:
        self.config[key] = value
        if auto_save:
            self.save()

    def update(self, values: Dict[str, Any]) -> None:
        self.config.update(values)
        self.save()

    def import_logo(self, source_file: str, kind: str = "business") -> str:
        """Copia uma imagem de logo para a pasta persistente do aplicativo."""
        src = Path(source_file)
        if not src.exists():
            raise FileNotFoundError("Arquivo de imagem não encontrado.")
        ext = src.suffix.lower() or ".png"
        target_name = f"{kind}_logo{ext}"
        dest = self.data_dir / "logos" / target_name
        shutil.copy2(src, dest)
        key = "business_logo_path" if kind == "business" else "author_logo_path"
        self.set(key, str(dest))
        return str(dest)

    def clear_business_logo(self) -> None:
        self.set("business_logo_path", "")

    # --- Segurança PIN de Administrador ---
    @staticmethod
    def _hash_pin(pin: str) -> str:
        return hashlib.sha256(f"printai_pro_salt::{pin.strip()}".encode("utf-8")).hexdigest()

    def set_admin_pin(self, pin: str, enabled: bool = True) -> None:
        if pin.strip():
            self.config["admin_pin_hash"] = self._hash_pin(pin)
        self.config["admin_pin_enabled"] = bool(enabled and self.config.get("admin_pin_hash"))
        self.save()

    def disable_admin_pin(self) -> None:
        self.config["admin_pin_enabled"] = False
        self.save()

    def verify_admin_pin(self, pin: str) -> bool:
        if not self.config.get("admin_pin_enabled"):
            return True
        expected = self.config.get("admin_pin_hash", "")
        if not expected:
            return True
        return self._hash_pin(pin) == expected

