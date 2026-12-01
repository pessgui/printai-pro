import os
import subprocess
import sys
import winreg
from pathlib import Path
from typing import List, Tuple

from core import APP_NAME
from core.config_manager import get_app_root, get_resource_path


CONTEXT_MENU_EXTENSIONS: List[str] = [
    ".pdf",
    ".docx",
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".bmp",
]


def get_launch_command_for_file() -> Tuple[str, str]:
    """
    Retorna (comando_completo_com_%1, caminho_do_icone) para abrir arquivos pelo botão direito do Windows.
    Funciona tanto rodando via executável (.exe) quanto via Python local (venv)!
    """
    icon_path = str(get_resource_path("assets/app_icon.ico"))
    if getattr(sys, "frozen", False):
        exe = str(Path(sys.executable).resolve())
        return f'"{exe}" "%1"', icon_path

    root = get_app_root()
    venv_pythonw = root / "venv" / "Scripts" / "pythonw.exe"
    venv_python = root / "venv" / "Scripts" / "python.exe"
    py_exe = str(venv_pythonw if venv_pythonw.exists() else (venv_python if venv_python.exists() else Path(sys.executable)))
    main_script = str((root / "main.py").resolve())
    return f'"{py_exe}" "{main_script}" "%1"', icon_path


def register_windows_context_menu() -> Tuple[bool, str]:
    """
    Registra o Printaí Pro no Windows Explorer (HKCU — não exige Administrador!):
    1. Botão Direito direto -> 'Imprimir com Printaí Pro' em PDF, DOCX, PNG, JPG, JPEG, WEBP, BMP
    2. Lista 'Abrir com' do Windows (Applications\\PrintaiPro.exe + OpenWithProgids)
    """
    try:
        cmd_str, icon_path = get_launch_command_for_file()
        menu_label = f"Imprimir com {APP_NAME}"

        # 1. Registra Aplicativo para o menu "Abrir com" do Windows
        app_key_path = r"Software\Classes\Applications\PrintaiPro.exe"
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, app_key_path) as app_key:
            winreg.SetValueEx(app_key, "FriendlyAppName", 0, winreg.REG_SZ, APP_NAME)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, app_key_path + r"\DefaultIcon") as ico_key:
            winreg.SetValueEx(ico_key, "", 0, winreg.REG_SZ, icon_path)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, app_key_path + r"\shell\open\command") as cmd_key:
            winreg.SetValueEx(cmd_key, "", 0, winreg.REG_SZ, cmd_str)

        # ProgID dedicado do Printaí Pro para aparecer também diretamente na lista "Abrir com ->"
        prog_id = "PrintaiPro.Document"
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, fr"Software\Classes\{prog_id}") as pk:
            winreg.SetValueEx(pk, "", 0, winreg.REG_SZ, f"Documento para {APP_NAME}")
            winreg.SetValueEx(pk, "FriendlyTypeName", 0, winreg.REG_SZ, APP_NAME)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, fr"Software\Classes\{prog_id}\DefaultIcon") as p_ico:
            winreg.SetValueEx(p_ico, "", 0, winreg.REG_SZ, icon_path)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, fr"Software\Classes\{prog_id}\shell\open") as p_open:
            winreg.SetValueEx(p_open, "FriendlyAppName", 0, winreg.REG_SZ, APP_NAME)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, fr"Software\Classes\{prog_id}\shell\open\command") as p_cmd:
            winreg.SetValueEx(p_cmd, "", 0, winreg.REG_SZ, cmd_str)

        # 2. Registra por extensão em SystemFileAssociations + OpenWithProgids
        for ext in CONTEXT_MENU_EXTENSIONS:
            shell_path = fr"Software\Classes\SystemFileAssociations\{ext}\shell\PrintaiPro"
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, shell_path) as sk:
                winreg.SetValueEx(sk, "", 0, winreg.REG_SZ, menu_label)
                winreg.SetValueEx(sk, "Icon", 0, winreg.REG_SZ, icon_path)
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, shell_path + r"\command") as ck:
                winreg.SetValueEx(ck, "", 0, winreg.REG_SZ, cmd_str)

            ow_path = fr"Software\Classes\{ext}\OpenWithProgids"
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, ow_path) as owk:
                winreg.SetValueEx(owk, prog_id, 0, winreg.REG_NONE, b"")

            sup_path = fr"{app_key_path}\SupportedTypes"
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, sup_path) as st_key:
                winreg.SetValueEx(st_key, ext, 0, winreg.REG_SZ, "")

        return (
            True,
            "Integração ativada! Agora ao clicar com o botão direito em PDF, DOCX, PNG ou JPG no Windows, "
            f"você verá '{menu_label}' e também '{APP_NAME}' em 'Abrir com'.",
        )
    except Exception as exc:
        return False, f"Não foi possível registrar no menu do Windows: {exc}"


def unregister_windows_context_menu() -> Tuple[bool, str]:
    """Remove as entradas do botão direito do Windows caso o usuário deseje desativar."""
    try:
        for ext in CONTEXT_MENU_EXTENSIONS:
            for sub in (
                fr"Software\Classes\SystemFileAssociations\{ext}\shell\PrintaiPro\command",
                fr"Software\Classes\SystemFileAssociations\{ext}\shell\PrintaiPro",
            ):
                try:
                    winreg.DeleteKey(winreg.HKEY_CURRENT_USER, sub)
                except FileNotFoundError:
                    pass
        return True, "Atalho do botão direito do Windows removido com sucesso."
    except Exception as exc:
        return False, f"Erro ao remover integração: {exc}"


def is_context_menu_registered() -> bool:
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Classes\SystemFileAssociations\.pdf\shell\PrintaiPro\command",
        ):
            return True
    except Exception:
        return False


def create_windows_shortcuts(target_exe: Path) -> Tuple[bool, str]:
    """Cria atalhos (.lnk) na Área de Trabalho e no Menu Iniciar usando WScript.Shell."""
    try:
        icon_path = str(get_resource_path("assets/app_icon.ico"))
        if (target_exe.parent / "assets" / "app_icon.ico").exists():
            icon_path = str(target_exe.parent / "assets" / "app_icon.ico")

        ps_script = f"""
$WshShell = New-Object -ComObject WScript.Shell
$Desktop = [Environment]::GetFolderPath('Desktop')
$StartMenu = [Environment]::GetFolderPath('Programs')

foreach ($Dir in @($Desktop, $StartMenu)) {{
    $Shortcut = $WshShell.CreateShortcut((Join-Path $Dir '{APP_NAME}.lnk'))
    $Shortcut.TargetPath = '{str(target_exe)}'
    $Shortcut.WorkingDirectory = '{str(target_exe.parent)}'
    $Shortcut.IconLocation = '{icon_path}'
    $Shortcut.Description = '{APP_NAME} - Impressão Térmica Inteligente (@pessgui)'
    $Shortcut.Save()
}}
"""
        subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_script],
            check=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return True, "Atalhos criados na Área de Trabalho e no Menu Iniciar!"
    except Exception as exc:
        return False, f"Falha ao criar atalhos: {exc}"

