import ctypes
from ctypes import wintypes
from dataclasses import dataclass
import re
import socket
import subprocess
import tempfile
import winreg
from pathlib import Path
from typing import Dict, List, Optional, Tuple

try:
    import serial.tools.list_ports
except Exception:
    serial = None

try:
    import win32print
except Exception:
    win32print = None


@dataclass
class PrinterTarget:
    """Representa um destino de impressão detectado de forma amigável e inteligente."""

    id: str                     # Ex: "usb_direct:\\?\usb#..." ou "bt:86:67:7A:10:20:1E"
    kind: str                   # "usb_direct" | "bluetooth" | "spooler" | "com" | "wifi"
    display_name: str           # Nome limpo para o usuário
    subtitle: str               # Detalhe amigável
    address: str                # DevicePath USB, MAC Bluetooth, Nome Spooler, Porta COM ou IP:Porta
    fallback_com: str = ""      # Porta COM associada ao Bluetooth (ex: COM6)
    priority: int = 50          # Menor = maior prioridade na seleção automática


# ---------------- 1. DRIVER USB DIRETO INTEGRADO (64-BIT SAFE — SEM PRECISAR DE DRIVER POS-58!) ----------------
class _GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]


class _SP_DEVICE_INTERFACE_DATA(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("InterfaceClassGuid", _GUID),
        ("Flags", wintypes.DWORD),
        ("Reserved", ctypes.c_ulonglong if ctypes.sizeof(ctypes.c_void_p) == 8 else wintypes.ULONG),
    ]


class _SP_DEVINFO_DATA(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("ClassGuid", _GUID),
        ("DevInst", wintypes.DWORD),
        ("Reserved", ctypes.c_ulonglong if ctypes.sizeof(ctypes.c_void_p) == 8 else wintypes.ULONG),
    ]


# GUID oficial da interface usbprint.sys do Windows: {28d78fad-5a12-11d1-ae5b-0000f803a8c2}
GUID_DEVINTERFACE_USBPRINT = _GUID(
    0x28D78FAD,
    0x5A12,
    0x11D1,
    (ctypes.c_ubyte * 8)(0xAE, 0x5B, 0x00, 0x00, 0xF8, 0x03, 0xA8, 0xC2),
)

DIGCF_PRESENT = 0x00000002
DIGCF_DEVICEINTERFACE = 0x00000010
GENERIC_WRITE = 0x40000000
FILE_SHARE_READ = 0x00000001
FILE_SHARE_WRITE = 0x00000002
OPEN_EXISTING = 3
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value


KNOWN_THERMAL_USB_VIDS: Dict[str, str] = {
    "vid_28e9&pid_0289": "Oi Vida OI-1005 (GEZHI USB)",
    "vid_0483&pid_5743": "Mini Impressora Térmica USB (STM)",
    "vid_0483&pid_5720": "Impressora Térmica POS-58 USB",
    "vid_0416&pid_5011": "Impressora Térmica 58mm USB (Winbond)",
    "vid_0fe6&pid_811e": "Impressora Térmica POS USB",
    "vid_1fc9&pid_2016": "Impressora Térmica 58mm USB",
    "vid_04b8": "Impressora Térmica Epson USB",
}


def _configure_setupapi():
    """Configura rigorosamente todos os argtypes/restype 64-bit da SetupAPI do Windows."""
    setupapi = ctypes.windll.setupapi
    setupapi.SetupDiGetClassDevsW.argtypes = [
        ctypes.POINTER(_GUID),
        wintypes.LPCWSTR,
        wintypes.HWND,
        wintypes.DWORD,
    ]
    setupapi.SetupDiGetClassDevsW.restype = ctypes.c_void_p

    setupapi.SetupDiEnumDeviceInterfaces.argtypes = [
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.POINTER(_GUID),
        wintypes.DWORD,
        ctypes.POINTER(_SP_DEVICE_INTERFACE_DATA),
    ]
    setupapi.SetupDiEnumDeviceInterfaces.restype = wintypes.BOOL

    setupapi.SetupDiGetDeviceInterfaceDetailW.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(_SP_DEVICE_INTERFACE_DATA),
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
        ctypes.POINTER(_SP_DEVINFO_DATA),
    ]
    setupapi.SetupDiGetDeviceInterfaceDetailW.restype = wintypes.BOOL

    setupapi.SetupDiDestroyDeviceInfoList.argtypes = [ctypes.c_void_p]
    setupapi.SetupDiDestroyDeviceInfoList.restype = wintypes.BOOL
    return setupapi


def _configure_kernel32():
    """Configura rigorosamente todos os argtypes/restype 64-bit de CreateFileW/WriteFile/CloseHandle."""
    k32 = ctypes.windll.kernel32
    k32.CreateFileW.argtypes = [
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        ctypes.c_void_p,
        wintypes.DWORD,
        wintypes.DWORD,
        ctypes.c_void_p,
    ]
    k32.CreateFileW.restype = ctypes.c_void_p

    k32.WriteFile.argtypes = [
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
        ctypes.c_void_p,
    ]
    k32.WriteFile.restype = wintypes.BOOL

    k32.CloseHandle.argtypes = [ctypes.c_void_p]
    k32.CloseHandle.restype = wintypes.BOOL
    return k32


def _enumerate_usbprint_paths(present_only: bool = True) -> List[str]:
    """Enumera com segurança 64-bit todos os caminhos \\\\?\\usb#... expostos por usbprint.sys."""
    paths: List[str] = []
    try:
        setupapi = _configure_setupapi()
        flags = DIGCF_DEVICEINTERFACE | (DIGCF_PRESENT if present_only else 0)
        hdev = setupapi.SetupDiGetClassDevsW(
            ctypes.byref(GUID_DEVINTERFACE_USBPRINT),
            None,
            None,
            flags,
        )
        if not hdev or hdev == INVALID_HANDLE_VALUE:
            return []

        try:
            cb_size = 8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 6
            idx = 0
            while True:
                iface = _SP_DEVICE_INTERFACE_DATA()
                iface.cbSize = ctypes.sizeof(_SP_DEVICE_INTERFACE_DATA)
                ok = setupapi.SetupDiEnumDeviceInterfaces(
                    hdev, None, ctypes.byref(GUID_DEVINTERFACE_USBPRINT), idx, ctypes.byref(iface)
                )
                if not ok:
                    break
                idx += 1

                req_size = wintypes.DWORD(0)
                setupapi.SetupDiGetDeviceInterfaceDetailW(
                    hdev, ctypes.byref(iface), None, 0, ctypes.byref(req_size), None
                )
                if req_size.value == 0:
                    continue

                buf = ctypes.create_string_buffer(req_size.value)
                ctypes.cast(buf, ctypes.POINTER(wintypes.DWORD))[0] = cb_size

                devinfo = _SP_DEVINFO_DATA()
                devinfo.cbSize = ctypes.sizeof(_SP_DEVINFO_DATA)

                ok_detail = setupapi.SetupDiGetDeviceInterfaceDetailW(
                    hdev,
                    ctypes.byref(iface),
                    buf,
                    req_size,
                    None,
                    ctypes.byref(devinfo),
                )
                if ok_detail:
                    device_path = ctypes.wstring_at(ctypes.addressof(buf) + 4)
                    if device_path:
                        paths.append(device_path)
        finally:
            setupapi.SetupDiDestroyDeviceInfoList(hdev)
    except Exception:
        pass
    return paths


def discover_direct_usb_printers() -> List[PrinterTarget]:
    """
    Driver USB Plug & Play embutido no Printaí Pro:
    Encontra instantaneamente a Oi Vida OI-1005 (GEZHI VID_28E9&PID_0289) e outras impressoras
    USB via `usbprint.sys` MESMO SEM NENHUM DRIVER POS-58 INSTALADO NO WINDOWS!
    """
    results: List[PrinterTarget] = []
    for device_path in _enumerate_usbprint_paths(present_only=True):
        low_path = device_path.lower()
        is_inkjet = any(tag in low_path for tag in ("l4160", "l3150", "l3250", "deskjet", "laserjet"))

        friendly = "Mini Impressora Térmica (USB)"
        prio = 5
        for sig, custom_label in KNOWN_THERMAL_USB_VIDS.items():
            if sig in low_path:
                friendly = custom_label
                prio = 1
                break

        if is_inkjet:
            friendly = "Impressora Comum USB"
            prio = 90

        results.append(
            PrinterTarget(
                id=f"usb_direct:{device_path}",
                kind="usb_direct",
                display_name=f"Cabo USB • {friendly}",
                subtitle="Driver USB embutido do Printaí Pro (Plug & Play direto)",
                address=device_path,
                priority=prio,
            )
        )
    return results


def get_thermal_usb_port_from_registry() -> str:
    """
    Lê diretamente no registro do Windows a porta USB virtual (ex: 'USB002')
    associada à Oi Vida OI-1005 (VID_28E9&PID_0289) ou outra térmica USB conhecida.
    """
    base = r"SYSTEM\CurrentControlSet\Control\DeviceClasses\{28d78fad-5a12-11d1-ae5b-0000f803a8c2}"
    fallback_port = ""
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base) as root:
            idx = 0
            while True:
                try:
                    sub = winreg.EnumKey(root, idx)
                    idx += 1
                except OSError:
                    break
                low = sub.lower()
                port_num = None
                try:
                    with winreg.OpenKey(root, f"{sub}\\#\\Device Parameters") as dp:
                        val, _ = winreg.QueryValueEx(dp, "Port Number")
                        port_num = int(val)
                except Exception:
                    continue
                if port_num is None or port_num <= 0:
                    continue
                port_name = f"USB{port_num:03d}"
                if any(sig in low for sig in KNOWN_THERMAL_USB_VIDS):
                    return port_name
                if not fallback_port:
                    fallback_port = port_name
    except Exception:
        pass
    return fallback_port


def get_usb_hardware_diagnostics() -> Dict[str, object]:
    """Retorna diagnóstico em tempo real do estado USB para a Central de Conexões."""
    present_targets = discover_direct_usb_printers()
    all_known_paths = _enumerate_usbprint_paths(present_only=False)
    ever_seen_oi1005 = any("vid_28e9" in p.lower() for p in all_known_paths)
    detected_usb_port = get_thermal_usb_port_from_registry()

    win_queue_installed = False
    win_queue_name = ""
    if win32print is not None:
        try:
            for p in win32print.EnumPrinters(win32print.PRINTER_ENUM_LOCAL):
                if p and len(p) > 2 and "oi-1005" in str(p[2]).lower():
                    win_queue_installed = True
                    win_queue_name = str(p[2])
                    break
        except Exception:
            pass

    return {
        "connected_now": len([t for t in present_targets if t.priority < 50]) > 0,
        "present_targets": present_targets,
        "ever_seen_oi1005": ever_seen_oi1005,
        "detected_usb_port": detected_usb_port,
        "win_queue_installed": win_queue_installed,
        "win_queue_name": win_queue_name,
    }


class DirectUsbHandle:
    """
    Handle de escrita USB direto (funciona como um driver de impressora térmica ESC/POS
    em espaço de usuário diretamente sobre o kernel `usbprint.sys` do Windows).
    """

    def __init__(self, device_path: str) -> None:
        self.device_path = device_path
        self._k32 = _configure_kernel32()
        self._handle: Optional[int] = None

    def open(self) -> None:
        if not self.device_path:
            raise OSError("Cabo USB da mini impressora desconectado.")
        handle = self._k32.CreateFileW(
            self.device_path,
            GENERIC_WRITE,
            FILE_SHARE_READ | FILE_SHARE_WRITE,
            None,
            OPEN_EXISTING,
            0,
            None,
        )
        if not handle or handle == INVALID_HANDLE_VALUE:
            err_code = ctypes.GetLastError()
            raise OSError(
                f"Não foi possível abrir o canal USB da mini impressora (código {err_code}).\n"
                "Verifique se a impressora está LIGADA e se o cabo USB é de DADOS (alguns cabos apenas carregam)."
            )
        self._handle = handle

    def write(self, payload: bytes) -> None:
        if not self._handle:
            raise OSError("Canal USB não está aberto.")
        total = len(payload)
        offset = 0
        while offset < total:
            chunk = payload[offset : offset + 4096]
            buf = ctypes.create_string_buffer(chunk, len(chunk))
            written = wintypes.DWORD(0)
            ok = self._k32.WriteFile(self._handle, buf, len(chunk), ctypes.byref(written), None)
            if not ok or written.value == 0:
                err_code = ctypes.GetLastError()
                raise OSError(
                    f"Falha ao enviar dados pelo cabo USB (código {err_code}). "
                    "Verifique se a impressora desligou ou o cabo soltou."
                )
            offset += written.value

    def close(self) -> None:
        if self._handle:
            try:
                self._k32.CloseHandle(self._handle)
            except Exception:
                pass
            self._handle = None


def write_direct_usb(device_path: str, payload: bytes) -> None:
    h = DirectUsbHandle(device_path)
    h.open()
    try:
        h.write(payload)
    finally:
        h.close()


# ---------------- 2. DESCOBERTA INTELIGENTE BLUETOOTH (RFCOMM DIRETO + COM MAPEADA) ----------------
PRINTER_BT_KEYWORDS = (
    "printer",
    "mini-printer",
    "miniprinter",
    "oi-1005",
    "oi1005",
    "mtp",
    "mpt",
    "pos",
    "pt-",
    "58",
    "thermal",
    "termica",
    "gezhi",
    "zj-",
    "xp-",
    "goojprt",
    "peripage",
    "luck",
    "qsprinter",
    "rpp",
)

NON_PRINTER_BT_KEYWORDS = (
    "tws",
    "jbl",
    "frahm",
    "airpods",
    "buds",
    "headphone",
    "headset",
    "speaker",
    "gt free",
    "i11",
    "i12",
    "fllp",
    "galaxy",
    "s22",
    "s23",
    "s24",
    "s25",
    "iphone",
    "ipad",
    "tab ",
    "tv",
    "mouse",
    "keyboard",
)


def _format_mac(hex12: str) -> str:
    clean = re.sub(r"[^0-9A-Fa-f]", "", hex12).upper()
    if len(clean) != 12:
        return ""
    return ":".join(clean[i : i + 2] for i in range(0, 12, 2))


def get_paired_bluetooth_names() -> Dict[str, str]:
    """Lê todos os dispositivos Bluetooth pareados no Windows {MAC_12HEX_UPPER: Nome_Real}."""
    mapping: Dict[str, str] = {}
    reg_path = r"SYSTEM\CurrentControlSet\Services\BTHPORT\Parameters\Devices"
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, reg_path) as root:
            idx = 0
            while True:
                try:
                    sub_mac = winreg.EnumKey(root, idx)
                    idx += 1
                except OSError:
                    break
                mac_clean = sub_mac.strip().upper()
                if len(mac_clean) != 12 or mac_clean == "000000000000":
                    continue
                try:
                    with winreg.OpenKey(root, sub_mac) as dev_key:
                        raw_val, _ = winreg.QueryValueEx(dev_key, "Name")
                        if isinstance(raw_val, bytes):
                            name = raw_val.rstrip(b"\x00").decode("utf-8", errors="replace").strip()
                        else:
                            name = str(raw_val).strip()
                        if name:
                            mapping[mac_clean] = name
                except Exception:
                    continue
    except Exception:
        pass
    return mapping


def discover_bluetooth_and_serial_printers() -> List[PrinterTarget]:
    """
    Identifica automaticamente a mini impressora Bluetooth pelo nome real (ex: 'mini-printer_201E'),
    associa endereço MAC RFCOMM + porta COM, e ignora portas fantasmas e fones/caixas de som!
    """
    bt_names = get_paired_bluetooth_names()
    mac_to_com: Dict[str, str] = {}
    usb_serial_targets: List[PrinterTarget] = []

    if serial is not None:
        try:
            for p in serial.tools.list_ports.comports():
                hwid = (p.hwid or "").upper()
                if "BTHENUM" in hwid:
                    m = re.search(r"&([0-9A-F]{12})_C", hwid)
                    if m:
                        mac12 = m.group(1)
                        if mac12 != "000000000000":
                            mac_to_com[mac12] = p.device
                else:
                    desc = p.description or "Conversor USB-Serial"
                    usb_serial_targets.append(
                        PrinterTarget(
                            id=f"com:{p.device}",
                            kind="com",
                            display_name=f"USB Serial • {p.device} ({desc})",
                            subtitle="Porta serial via cabo USB",
                            address=p.device,
                            priority=12,
                        )
                    )
        except Exception:
            pass

    bt_targets: List[PrinterTarget] = []
    seen_macs = set()

    for mac12 in set(bt_names.keys()) | set(mac_to_com.keys()):
        if mac12 == "000000000000" or mac12 in seen_macs:
            continue
        seen_macs.add(mac12)
        name = bt_names.get(mac12, f"Dispositivo {mac12[-4:]}")
        low_name = name.lower()
        com_port = mac_to_com.get(mac12, "")
        mac_fmt = _format_mac(mac12)
        if not mac_fmt:
            continue

        is_known_printer = any(k in low_name for k in PRINTER_BT_KEYWORDS)
        is_non_printer = any(k in low_name for k in NON_PRINTER_BT_KEYWORDS)

        if is_non_printer and not is_known_printer:
            continue

        if is_known_printer:
            sub = f"Sem fio Bluetooth • {mac_fmt}" + (f" ({com_port})" if com_port else "")
            bt_targets.append(
                PrinterTarget(
                    id=f"bt:{mac_fmt}",
                    kind="bluetooth",
                    display_name=f"Bluetooth • {name}",
                    subtitle=sub,
                    address=mac_fmt,
                    fallback_com=com_port,
                    priority=3,
                )
            )
        elif com_port:
            bt_targets.append(
                PrinterTarget(
                    id=f"bt:{mac_fmt}",
                    kind="bluetooth",
                    display_name=f"Bluetooth • {name} ({com_port})",
                    subtitle=f"Porta serial sem fio • {mac_fmt}",
                    address=mac_fmt,
                    fallback_com=com_port,
                    priority=25,
                )
            )

    return sorted(bt_targets + usb_serial_targets, key=lambda t: t.priority)


def discover_windows_spooler_printers() -> List[PrinterTarget]:
    """Lista impressoras instaladas no Spooler do Windows (priorizando térmicas / OI-1005 / POS-58)."""
    if win32print is None:
        return []
    targets: List[PrinterTarget] = []
    ignore_virtual = ("onenote", "xps", "print to pdf", "fax", "pdf24")
    thermal_hints = ("pos", "58", "oi-", "oi1005", "thermal", "termica", "térmica", "gezhi", "generic", "receipt")
    try:
        flags = win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS
        for p in win32print.EnumPrinters(flags):
            if not p or len(p) < 3 or not p[2]:
                continue
            name = p[2]
            low = name.lower()
            if any(v in low for v in ignore_virtual):
                continue
            is_thermal = any(k in low for k in thermal_hints)
            targets.append(
                PrinterTarget(
                    id=f"spooler:{name}",
                    kind="spooler",
                    display_name=f"Windows • {name}",
                    subtitle="Fila de impressão do Windows (local ou compartilhada na rede)",
                    address=name,
                    priority=8 if is_thermal else 75,
                )
            )
    except Exception:
        pass
    return targets


def discover_all_targets(saved_wifi_ip: str = "", saved_wifi_port: int = 9100) -> List[PrinterTarget]:
    """
    Ordena automaticamente por prioridade:
    1º Cabo USB Direto Plug & Play conectado agora (Driver embutido Printaí Pro)
    2º Mini Impressora Bluetooth pareada (ex: mini-printer_201E)
    3º Fila térmica do Windows / Portas USB-Serial
    4º Impressora Wi-Fi/Rede TCP/IP (se ativada)
    """
    all_items: List[PrinterTarget] = []
    all_items.extend(discover_direct_usb_printers())
    all_items.extend(discover_bluetooth_and_serial_printers())
    all_items.extend(discover_windows_spooler_printers())

    if saved_wifi_ip.strip():
        addr = f"{saved_wifi_ip.strip()}:{int(saved_wifi_port)}"
        all_items.append(
            PrinterTarget(
                id=f"wifi:{addr}",
                kind="wifi",
                display_name=f"Rede Wi-Fi • {addr}",
                subtitle="Impressora térmica de rede TCP/IP (RAW 9100)",
                address=addr,
                priority=40,
            )
        )

    all_items.sort(key=lambda x: x.priority)
    return all_items


# ---------------- 3. TESTES DE PING REAL (SEM GASTAR PAPEL!) ----------------
def probe_bluetooth_connection(mac_address: str) -> Tuple[bool, str]:
    """Testa conexão RFCOMM real com a mini impressora sem enviar nada para imprimir."""
    if not hasattr(socket, "AF_BLUETOOTH") or not mac_address.strip():
        return False, "Bluetooth nativo não disponível."
    last_err = ""
    for ch in (1, 2, 3):
        s = socket.socket(socket.AF_BLUETOOTH, socket.SOCK_STREAM, socket.BTPROTO_RFCOMM)
        s.settimeout(3.0)
        try:
            s.connect((mac_address.strip(), ch))
            s.close()
            return True, f"Bluetooth conectado e respondendo no canal {ch} ({mac_address})!"
        except Exception as exc:
            last_err = str(exc)
            try:
                s.close()
            except Exception:
                pass
    return (
        False,
        "A mini impressora não respondeu via Bluetooth.\n"
        "Verifique se ela está LIGADA e se não está conectada ao celular ao mesmo tempo.\n"
        f"Detalhe: {last_err}",
    )


def probe_wifi_connection(ip: str, port: int = 9100) -> Tuple[bool, str]:
    """Testa conexão TCP/IP (porta 9100) com impressora térmica Wi-Fi sem gastar papel."""
    if not ip.strip():
        return False, "Informe o endereço IP da impressora."
    try:
        s = socket.create_connection((ip.strip(), int(port)), timeout=3.0)
        s.close()
        return True, f"Conexão Wi-Fi/Rede confirmada em {ip.strip()}:{int(port)}!"
    except Exception as exc:
        return (
            False,
            f"Sem resposta em {ip.strip()}:{int(port)}.\n"
            "Lembrete: A Oi Vida OI-1005 usa Cabo USB ou Bluetooth de fábrica (não possui Wi-Fi interno).\n"
            f"Detalhe: {exc}",
        )


# ---------------- 4. INSTALADOR DE DRIVER USB NATIVO NO WINDOWS (1 CLIQUE COM UAC) ----------------
def install_windows_usb_queue_helper() -> Tuple[bool, str]:
    """
    Registra a fila 'Oi Vida OI-1005 (USB)' no próprio Windows usando o driver nativo
    'Generic / Text Only' (C:\\Windows\\INF\\prnge001.inf) vinculado à porta USB002/USB001.
    Solicita elevação de Administrador (UAC) automaticamente se necessário.
    """
    status_file = Path(tempfile.gettempdir()) / "printai_usb_driver_status.txt"
    try:
        if status_file.exists():
            status_file.unlink()
    except Exception:
        pass

    detected_port = get_thermal_usb_port_from_registry()
    script_file = Path(tempfile.gettempdir()) / "printai_install_usb_driver.ps1"
    ps_code = rf"""
$ErrorActionPreference = 'Stop'
$outFile = '{str(status_file)}'
$preferredPort = '{detected_port}'
try {{
    $ports = Get-PrinterPort | Where-Object {{ $_.Name -match '^USB00' }}
    if (-not $ports) {{
        Set-Content -Path $outFile -Value 'NO_USB_PORT' -Encoding UTF8
        exit 0
    }}
    $chosen = $null
    if ($preferredPort) {{
        $chosen = $ports | Where-Object {{ $_.Name -eq $preferredPort }} | Select-Object -First 1
    }}
    if (-not $chosen) {{
        $chosen = $ports | Where-Object {{ $_.Description -match 'Unknown|GEZHI|Printer|58' }} | Select-Object -First 1
    }}
    if (-not $chosen) {{
        $chosen = $ports | Sort-Object Name -Descending | Select-Object -First 1
    }}
    $portName = $chosen.Name
    $infPath = 'C:\Windows\INF\prnge001.inf'

    $drv = Get-PrinterDriver -Name 'Generic / Text Only' -ErrorAction SilentlyContinue
    if (-not $drv) {{
        if (Test-Path $infPath) {{
            Add-PrinterDriver -Name 'Generic / Text Only' -InfPath $infPath -ErrorAction SilentlyContinue
        }}
        $drv = Get-PrinterDriver -Name 'Generic / Text Only' -ErrorAction SilentlyContinue
    }}

    if (-not $drv) {{
        # Fallback via PrintUI nativa do Windows
        Start-Process -FilePath 'rundll32.exe' -ArgumentList "printui.dll,PrintUIEntry /ia /m `"Generic / Text Only`" /f `"$infPath`"" -Wait -NoNewWindow
    }}

    $existing = Get-Printer -Name 'Oi Vida OI-1005 (USB)' -ErrorAction SilentlyContinue
    if ($existing) {{
        Set-Printer -Name 'Oi Vida OI-1005 (USB)' -PortName $portName
    }} else {{
        Add-Printer -Name 'Oi Vida OI-1005 (USB)' -DriverName 'Generic / Text Only' -PortName $portName
    }}
    Set-Content -Path $outFile -Value ("OK|" + $portName) -Encoding UTF8
}} catch {{
    Set-Content -Path $outFile -Value ("ERR|" + $_.Exception.Message) -Encoding UTF8
}}
"""
    try:
        script_file.write_text(ps_code, encoding="utf-8")
        launcher = (
            f"Start-Process powershell -Verb RunAs -Wait -WindowStyle Hidden "
            f"-ArgumentList '-NoProfile -ExecutionPolicy Bypass -File \"{str(script_file)}\"'"
        )
        subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", launcher],
            timeout=60,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if not status_file.exists():
            return False, "A instalação do driver no Windows foi cancelada na janela de permissão (UAC)."

        res = status_file.read_text(encoding="utf-8").strip()
        if res == "NO_USB_PORT":
            return (
                False,
                "Nenhuma porta USB de impressora foi encontrada ainda.\n"
                "Ligue a mini impressora, conecte o cabo USB no notebook e tente novamente.",
            )
        if res.startswith("OK|"):
            port = res.split("|", 1)[1].strip()
            return (
                True,
                f"Driver USB registrado com sucesso no Windows!\n"
                f"A impressora 'Oi Vida OI-1005 (USB)' agora está vinculada à porta {port} "
                f"e visível em Configurações → Impressoras e Scanners do Windows!",
            )
        err_msg = res.split("|", 1)[1] if "|" in res else res
        return False, f"Não foi possível concluir o registro no Windows:\n{err_msg}"
    except Exception as exc:
        return False, f"Erro ao iniciar instalador do driver USB: {exc}"
