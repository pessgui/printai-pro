import socket
import threading
import time
from dataclasses import dataclass
from typing import Callable, List, Optional, Tuple

from PIL import Image, ImageOps

from core.usb_bluetooth_discovery import (
    DirectUsbHandle,
    PrinterTarget,
    discover_all_targets,
    discover_direct_usb_printers,
)

try:
    import serial
except Exception:
    serial = None

try:
    import win32print
except Exception:
    win32print = None


ESC_INIT = b"\x1b\x40"
ESC_ALIGN_LEFT = b"\x1b\x61\x00"


class PrintCanceledError(Exception):
    """Levantada imediatamente quando o usuário cancela a impressão."""


class PrinterConnectionError(Exception):
    """Mensagem clara de conexão com a mini impressora."""


@dataclass
class PrintJobStatus:
    active: bool = False
    title: str = ""
    current_copy: int = 0
    total_copies: int = 1
    progress: float = 0.0
    message: str = "Pronta"


class BaseTransport:
    is_wireless_paced: bool = False

    def open(self) -> None:
        raise NotImplementedError

    def write(self, data: bytes) -> None:
        raise NotImplementedError

    def abort(self) -> None:
        self.close()

    def close(self) -> None:
        raise NotImplementedError


class DirectUsbTransport(BaseTransport):
    """Driver USB embutido do Printaí Pro: mantém o canal USB aberto durante todo o trabalho (zero driver POS-58!)."""

    def __init__(self, device_path: str) -> None:
        self.device_path = device_path
        self._usb: Optional[DirectUsbHandle] = None

    def open(self) -> None:
        if not self.device_path:
            raise PrinterConnectionError("Cabo USB da mini impressora desconectado.")
        try:
            self._usb = DirectUsbHandle(self.device_path)
            self._usb.open()
        except Exception as exc:
            self._usb = None
            raise PrinterConnectionError(str(exc)) from exc

    def write(self, data: bytes) -> None:
        if not self._usb:
            raise PrinterConnectionError("Canal USB não está aberto.")
        try:
            self._usb.write(data)
        except Exception as exc:
            raise PrinterConnectionError(str(exc)) from exc

    def abort(self) -> None:
        if self._usb:
            try:
                self._usb.write(ESC_INIT)
            except Exception:
                pass
        self.close()

    def close(self) -> None:
        if self._usb:
            self._usb.close()
            self._usb = None


class BluetoothSmartTransport(BaseTransport):
    """
    Conexão Bluetooth Direta via Socket RFCOMM Nativo do Windows (AF_BLUETOOTH)
    com fallback transparente para porta Serial SPP (ex: COM6) e envio ritmado de 512 bytes
    para nunca estourar o buffer Bluetooth da mini-printer_201E / OI-1005!
    """

    is_wireless_paced: bool = True

    def __init__(self, mac_address: str, fallback_com: str = "", baudrate: int = 9600) -> None:
        self.mac = mac_address.strip()
        self.fallback_com = fallback_com.strip()
        self.baudrate = int(baudrate)
        self._sock: Optional[socket.socket] = None
        self._ser = None

    def open(self) -> None:
        last_err: Optional[Exception] = None

        # 1. Tenta Socket RFCOMM Nativo (muito mais confiável e rápido no Windows 11!)
        if hasattr(socket, "AF_BLUETOOTH") and self.mac:
            for channel in (1, 2, 3):
                s = socket.socket(socket.AF_BLUETOOTH, socket.SOCK_STREAM, socket.BTPROTO_RFCOMM)
                s.settimeout(4.5)
                try:
                    s.connect((self.mac, channel))
                    s.settimeout(6.0)
                    self._sock = s
                    return
                except Exception as exc:
                    last_err = exc
                    try:
                        s.close()
                    except Exception:
                        pass

        # 2. Fallback automático para a porta COM Bluetooth mapeada (ex: COM6)
        if serial is not None and self.fallback_com:
            try:
                self._ser = serial.Serial(
                    port=self.fallback_com,
                    baudrate=self.baudrate,
                    timeout=5.0,
                    write_timeout=5.0,
                    rtscts=False,
                    dsrdtr=False,
                )
                return
            except Exception as exc:
                last_err = exc

        raise PrinterConnectionError(
            f"Não foi possível conectar via Bluetooth ({self.mac}).\n"
            "Verifique se a mini impressora está ligada, com luz acesa e próxima ao notebook "
            "(desconecte do celular caso esteja conectada lá ao mesmo tempo)."
            + (f"\nDetalhe técnico: {last_err}" if last_err else "")
        )

    def write(self, data: bytes) -> None:
        # Envia em blocos de 512 bytes para respeitar o buffer UART Bluetooth da impressora
        mv = memoryview(data)
        total = len(data)
        offset = 0
        chunk_sz = 512

        if self._sock is not None:
            try:
                while offset < total:
                    pkt = bytes(mv[offset : offset + chunk_sz])
                    self._sock.sendall(pkt)
                    offset += len(pkt)
                    if offset < total:
                        time.sleep(0.008)
                return
            except Exception as exc:
                raise PrinterConnectionError(
                    f"A conexão Bluetooth caiu durante o envio: {exc}"
                ) from exc

        if self._ser is not None and self._ser.is_open:
            try:
                while offset < total:
                    pkt = bytes(mv[offset : offset + chunk_sz])
                    self._ser.write(pkt)
                    self._ser.flush()
                    offset += len(pkt)
                    if offset < total:
                        time.sleep(0.008)
                return
            except Exception as exc:
                raise PrinterConnectionError(
                    f"Falha ao enviar para Bluetooth ({self.fallback_com}): {exc}"
                ) from exc

        raise PrinterConnectionError("Canal Bluetooth fechado.")

    def abort(self) -> None:
        if self._sock is not None:
            try:
                self._sock.sendall(ESC_INIT)
            except Exception:
                pass
        if self._ser is not None and self._ser.is_open:
            try:
                self._ser.reset_output_buffer()
                self._ser.write(ESC_INIT)
            except Exception:
                pass
        self.close()

    def close(self) -> None:
        if self._sock is not None:
            try:
                # Pequena pausa para esvaziar o buffer RFCOMM do Windows antes de fechar o socket!
                time.sleep(0.18)
                self._sock.close()
            except Exception:
                pass
            self._sock = None
        if self._ser is not None:
            try:
                time.sleep(0.15)
                self._ser.close()
            except Exception:
                pass
            self._ser = None


class SerialTransport(BaseTransport):
    def __init__(self, port: str, baudrate: int = 9600) -> None:
        self.port = port.strip()
        self.baudrate = int(baudrate)
        self._ser = None

    def open(self) -> None:
        if serial is None or not self.port:
            raise PrinterConnectionError("Porta serial não selecionada.")
        try:
            self._ser = serial.Serial(
                port=self.port,
                baudrate=self.baudrate,
                timeout=4.0,
                write_timeout=4.0,
                rtscts=False,
                dsrdtr=False,
            )
        except Exception as exc:
            raise PrinterConnectionError(f"Não foi possível abrir {self.port}: {exc}") from exc

    def write(self, data: bytes) -> None:
        if not self._ser or not self._ser.is_open:
            raise PrinterConnectionError("Porta serial desconectada.")
        self._ser.write(data)
        self._ser.flush()

    def abort(self) -> None:
        if self._ser and self._ser.is_open:
            try:
                self._ser.reset_output_buffer()
                self._ser.write(ESC_INIT)
            except Exception:
                pass
        self.close()

    def close(self) -> None:
        if self._ser:
            try:
                self._ser.close()
            except Exception:
                pass
            self._ser = None


class WindowsSpoolerTransport(BaseTransport):
    def __init__(self, printer_name: str, job_title: str = "Printaí Pro") -> None:
        self.printer_name = printer_name.strip()
        self.job_title = job_title
        self._handle = None
        self._doc_started = False
        self._page_started = False

    def open(self) -> None:
        if win32print is None or not self.printer_name:
            raise PrinterConnectionError("Nenhuma impressora selecionada.")
        try:
            self._handle = win32print.OpenPrinter(self.printer_name)
            win32print.StartDocPrinter(self._handle, 1, (self.job_title, None, "RAW"))
            self._doc_started = True
            win32print.StartPagePrinter(self._handle)
            self._page_started = True
        except Exception as exc:
            self.close()
            raise PrinterConnectionError(f"Erro ao abrir '{self.printer_name}': {exc}") from exc

    def write(self, data: bytes) -> None:
        if not self._handle:
            raise PrinterConnectionError("Spooler fechado.")
        win32print.WritePrinter(self._handle, data)

    def abort(self) -> None:
        if self._handle:
            try:
                if self._doc_started:
                    win32print.AbortPrinter(self._handle)
                    self._doc_started = False
                    self._page_started = False
            except Exception:
                pass
            try:
                win32print.ClosePrinter(self._handle)
            except Exception:
                pass
            self._handle = None

    def close(self) -> None:
        if self._handle:
            try:
                if self._page_started:
                    win32print.EndPagePrinter(self._handle)
                if self._doc_started:
                    win32print.EndDocPrinter(self._handle)
            except Exception:
                pass
            try:
                win32print.ClosePrinter(self._handle)
            except Exception:
                pass
            self._handle = None


class WifiSocketTransport(BaseTransport):
    def __init__(self, host_port: str) -> None:
        if ":" in host_port:
            h, p = host_port.rsplit(":", 1)
            self.host = h.strip()
            self.port = int(p)
        else:
            self.host = host_port.strip()
            self.port = 9100
        self._sock: Optional[socket.socket] = None

    def open(self) -> None:
        try:
            self._sock = socket.create_connection((self.host, self.port), timeout=4.0)
            self._sock.settimeout(5.0)
        except Exception as exc:
            raise PrinterConnectionError(
                f"Sem resposta em {self.host}:{self.port}.\n"
                "Lembrete: A Oi Vida OI-1005 usa Cabo USB ou Bluetooth (não possui placa Wi-Fi interna)."
            ) from exc

    def write(self, data: bytes) -> None:
        if not self._sock:
            raise PrinterConnectionError("Conexão de rede fechada.")
        self._sock.sendall(data)

    def close(self) -> None:
        if self._sock:
            try:
                self._sock.close()
            except Exception:
                pass
            self._sock = None


class PrinterEngine:
    """Motor ESC/POS Inteligente com Auto-Detecção USB Plug & Play + Bluetooth RFCOMM Direto."""

    def __init__(self, config_manager, db_manager) -> None:
        self.config = config_manager
        self.db = db_manager
        self._cancel_event = threading.Event()
        self._lock = threading.Lock()
        self.status = PrintJobStatus()
        self._status_listeners: List[Callable[[PrintJobStatus], None]] = []
        self._targets_cache: List[PrinterTarget] = []
        self.selected_target: Optional[PrinterTarget] = None

    def discover_targets(self, prefer_usb_if_auto: bool = False) -> List[PrinterTarget]:
        wifi_ip = str(self.config.get("wifi_ip", "")).strip()
        wifi_port = int(self.config.get("wifi_port", 9100))
        # Só lista Wi-Fi se o usuário ativou explicitamente a opção Wi-Fi
        targets = discover_all_targets(
            saved_wifi_ip=wifi_ip if self.config.get("wifi_enabled", False) else "",
            saved_wifi_port=wifi_port,
        )
        self._targets_cache = targets

        saved_id = str(self.config.get("selected_target_id", ""))
        usb_plugged = [t for t in targets if t.kind == "usb_direct" and t.priority <= 10]
        auto_usb = bool(self.config.get("auto_switch_usb", True))

        # Se a mini impressora está plugada no cabo USB e auto-switch está ativo (na abertura ou ao plugar), prioriza USB!
        if prefer_usb_if_auto and auto_usb and usb_plugged:
            self.selected_target = usb_plugged[0]
            return targets

        matched = [t for t in targets if t.id == saved_id]
        if matched:
            self.selected_target = matched[0]
        elif targets:
            self.selected_target = targets[0]
            self.config.set("selected_target_id", self.selected_target.id)
        else:
            self.selected_target = None

        return targets

    def select_target_by_id(self, target_id: str) -> Optional[PrinterTarget]:
        for t in self._targets_cache:
            if t.id == target_id:
                self.selected_target = t
                self.config.set("selected_target_id", t.id)
                return t
        return self.selected_target

    def add_status_listener(self, callback: Callable[[PrintJobStatus], None]) -> None:
        if callback not in self._status_listeners:
            self._status_listeners.append(callback)

    def _notify_status(self, **kwargs) -> None:
        for k, v in kwargs.items():
            setattr(self.status, k, v)
        snap = PrintJobStatus(
            active=self.status.active,
            title=self.status.title,
            current_copy=self.status.current_copy,
            total_copies=self.status.total_copies,
            progress=self.status.progress,
            message=self.status.message,
        )
        for cb in list(self._status_listeners):
            try:
                cb(snap)
            except Exception:
                pass

    def cancel_current_job(self) -> bool:
        if self.status.active:
            self._cancel_event.set()
            self._notify_status(message="Cancelando impressão...")
            return True
        return False

    @staticmethod
    def prepare_1bit_for_escpos(image: Image.Image, max_width_dots: int = 384) -> Image.Image:
        target_w = max(64, (int(max_width_dots) // 8) * 8)
        if image.mode in ("RGBA", "LA") or (image.mode == "P" and "transparency" in image.info):
            bg = Image.new("RGBA", image.size, (255, 255, 255, 255))
            bg.alpha_composite(image.convert("RGBA"))
            work = bg.convert("L")
        else:
            work = image.convert("L")

        w, h = work.size
        if w > target_w:
            new_h = max(1, int(round(h * (target_w / float(w)))))
            work = work.resize((target_w, new_h), Image.Resampling.LANCZOS)
            w, h = work.size

        if w < target_w:
            canvas = Image.new("L", (target_w, h), 255)
            canvas.paste(work, ((target_w - w) // 2, 0))
            work = canvas

        return work.point(lambda p: 255 if p >= 128 else 0, mode="1")

    @staticmethod
    def encode_raster_slices(image_1bit: Image.Image, slice_height: int = 64) -> List[bytes]:
        w, h = image_1bit.size
        if w % 8 != 0:
            padded_w = ((w + 7) // 8) * 8
            canvas = Image.new("L", (padded_w, h), 255)
            canvas.paste(image_1bit.convert("L"), (0, 0))
            gray = canvas
            w = padded_w
        else:
            gray = image_1bit.convert("L")

        inverted_1bit = ImageOps.invert(gray).point(lambda p: 255 if p >= 128 else 0, mode="1")
        width_bytes = w // 8
        xL, xH = width_bytes & 0xFF, (width_bytes >> 8) & 0xFF

        step = max(16, int(slice_height))
        slices: List[bytes] = []
        for y0 in range(0, h, step):
            y1 = min(h, y0 + step)
            band_h = y1 - y0
            band = inverted_1bit.crop((0, y0, w, y1))
            header = bytes([0x1D, 0x76, 0x30, 0x00, xL, xH, band_h & 0xFF, (band_h >> 8) & 0xFF])
            slices.append(header + band.tobytes())
        return slices

    @staticmethod
    def feed_dots_cmd(dots: int) -> bytes:
        rem = max(0, int(dots))
        cmds = bytearray()
        while rem > 0:
            c = min(255, rem)
            cmds.extend([0x1B, 0x4A, c])
            rem -= c
        return bytes(cmds)

    @staticmethod
    def feed_lines_cmd(lines: int) -> bytes:
        n = max(0, min(255, int(lines)))
        return bytes([0x1B, 0x64, n]) if n > 0 else b""

    @classmethod
    def feed_mm_cmd(cls, mm: float) -> bytes:
        """
        Avança papel em branco exatamente em milímetros (203 DPI = 8 dots/mm).
        Combina ESC d (linhas de 24 dots = 3mm, universal em toda térmica ESC/POS)
        + ESC J (dots finos restantes) para garantir 100% de precisão na Oi Vida OI-1005.
        """
        total_dots = max(0, int(round(float(mm) * 8.0)))
        if total_dots <= 0:
            return b""
        lines = total_dots // 24
        rem_dots = total_dots % 24
        cmds = bytearray()
        while lines > 0:
            step = min(255, lines)
            cmds.extend(cls.feed_lines_cmd(step))
            lines -= step
        if rem_dots > 0:
            cmds.extend(cls.feed_dots_cmd(rem_dots))
        return bytes(cmds)

    def feed_paper_now(
        self,
        mm: Optional[float] = None,
        on_complete: Optional[Callable[[bool, str], None]] = None,
    ) -> bool:
        """Libera apenas papel em branco da bobina (sem imprimir nada) para facilitar rasgar."""
        if not self._lock.acquire(blocking=False):
            if on_complete:
                on_complete(False, "Aguarde a impressão atual terminar.")
            return False

        raw_mm = float(self.config.get("end_feed_mm", 7.0)) if mm is None else float(mm)
        feed_mm = max(5.0, min(100.0, raw_mm if raw_mm >= 3.0 else 7.0))
        self._notify_status(
            active=True,
            title="Avançar papel",
            current_copy=1,
            total_copies=1,
            progress=0.45,
            message=f"Liberando +{feed_mm:.0f} mm de papel...",
        )

        def worker() -> None:
            transport: Optional[BaseTransport] = None
            try:
                transport, conn_desc = self._build_transport(job_title="Printaí Pro - Avançar Papel")
                transport.open()
                transport.write(ESC_INIT + self.feed_mm_cmd(feed_mm))
                transport.close()
                transport = None
                self._notify_status(active=False, progress=1.0, message="Pronta")
                if on_complete:
                    cm_txt = f"{feed_mm / 10.0:.1f}".replace(".", ",")
                    on_complete(True, f"Papel liberado (+{cm_txt} cm) em {conn_desc}!")
            except Exception as exc:
                if transport:
                    transport.abort()
                self._notify_status(active=False, progress=0.0, message="Verifique a impressora")
                if on_complete:
                    on_complete(False, str(exc))
            finally:
                self._lock.release()

        threading.Thread(target=worker, daemon=True).start()
        return True

    def _build_transport(self, job_title: str) -> Tuple[BaseTransport, str]:
        # Revalida destinos rápidos antes de imprimir (pega cabo USB recém-plugado na hora!)
        if self.selected_target is None:
            self.discover_targets()
        target = self.selected_target
        if target is None:
            raise PrinterConnectionError(
                "Nenhuma mini impressora encontrada.\n"
                "Conecte o cabo USB ou ligue o Bluetooth da sua Oi Vida OI-1005!"
            )

        baud = int(self.config.get("baudrate", 9600))
        if target.kind == "usb_direct":
            # Auto-recuperação caso o usuário tenha trocado a porta USB antes do timer atualizar
            live_usb = [u for u in discover_direct_usb_printers() if u.priority < 50]
            if live_usb and all(u.address != target.address for u in live_usb):
                target = live_usb[0]
                self.selected_target = target
            return DirectUsbTransport(target.address), target.display_name
        if target.kind == "bluetooth":
            return (
                BluetoothSmartTransport(
                    mac_address=target.address,
                    fallback_com=target.fallback_com,
                    baudrate=baud,
                ),
                target.display_name,
            )
        if target.kind == "com":
            return SerialTransport(port=target.address, baudrate=baud), target.display_name
        if target.kind == "wifi":
            return WifiSocketTransport(target.address), target.display_name
        return WindowsSpoolerTransport(target.address, job_title=job_title), target.display_name

    def submit_images_job(
        self,
        images: List[Image.Image],
        job_type: str,
        title: str,
        copies: int = 1,
        is_adhesive_batch: bool = False,
        cut_line_image: Optional[Image.Image] = None,
        on_complete: Optional[Callable[[bool, str], None]] = None,
    ) -> bool:
        if not self._lock.acquire(blocking=False):
            if on_complete:
                on_complete(False, "Já há uma impressão em andamento.")
            return False

        self._cancel_event.clear()
        total_copies = max(1, int(copies))
        self._notify_status(
            active=True,
            title=title,
            current_copy=1,
            total_copies=total_copies,
            progress=0.04,
            message=f"Conectando para imprimir: {title}...",
        )

        def worker() -> None:
            transport: Optional[BaseTransport] = None
            conn_desc = ""
            printed_dots = 0
            completed_copies = 0
            try:
                max_w = int(self.config.get("paper_width_dots", 384))
                slice_h = int(self.config.get("slice_height", 64))
                delay_s = max(0.0, float(self.config.get("slice_delay_ms", 20)) / 1000.0)
                feed_lines = int(self.config.get("feed_lines", 4))
                media_mode = self.config.get("media_mode", "continuous")
                fixed_h_dots = int(round(float(self.config.get("fixed_label_height_mm", 35.0)) * 8.0))
                fixed_gap_dots = int(round(float(self.config.get("fixed_label_gap_mm", 3.0)) * 8.0))
                extra_between_dots = int(self.config.get("label_extra_feed_dots", 16))
                use_cut_line = bool(self.config.get("adhesive_cut_line", True))

                prepared_pages: List[Tuple[List[bytes], int]] = []
                for img in images:
                    if is_adhesive_batch and media_mode == "gap_fixed" and fixed_h_dots >= 80:
                        bw_raw = self.prepare_1bit_for_escpos(img, max_w)
                        rw, rh = bw_raw.size
                        if rh > fixed_h_dots:
                            scale = fixed_h_dots / float(rh)
                            nw = max(32, int(round(rw * scale)))
                            res = bw_raw.convert("L").resize((nw, fixed_h_dots), Image.Resampling.LANCZOS)
                            fc = Image.new("L", (max_w, fixed_h_dots), 255)
                            fc.paste(res, ((max_w - nw) // 2, 0))
                        else:
                            fc = Image.new("L", (max_w, fixed_h_dots), 255)
                            fc.paste(bw_raw.convert("L"), (0, (fixed_h_dots - rh) // 2))
                        bw = fc.point(lambda p: 255 if p >= 128 else 0, mode="1")
                    else:
                        bw = self.prepare_1bit_for_escpos(img, max_w)

                    prepared_pages.append((self.encode_raster_slices(bw, slice_height=slice_h), bw.height))

                cut_slices: List[bytes] = []
                cut_h = 0
                if cut_line_image is not None:
                    cut_bw = self.prepare_1bit_for_escpos(cut_line_image, max_w)
                    cut_slices = self.encode_raster_slices(cut_bw, slice_height=slice_h)
                    cut_h = cut_bw.height

                if self._cancel_event.is_set():
                    raise PrintCanceledError()

                transport, conn_desc = self._build_transport(job_title=f"Printaí Pro - {title}")
                transport.open()
                transport.write(ESC_INIT + ESC_ALIGN_LEFT)

                total_slices_per_copy = sum(len(s) for s, _ in prepared_pages)
                grand_total = max(1, total_copies * max(1, total_slices_per_copy))
                done_steps = 0

                for copy_idx in range(total_copies):
                    if self._cancel_event.is_set():
                        raise PrintCanceledError()
                    self._notify_status(
                        current_copy=copy_idx + 1,
                        message=f"Imprimindo {copy_idx + 1}/{total_copies} • {title}",
                    )

                    for page_idx, (slices, page_h) in enumerate(prepared_pages):
                        for sl in slices:
                            if self._cancel_event.is_set():
                                raise PrintCanceledError()
                            transport.write(sl)
                            done_steps += 1
                            printed_dots += min(slice_h, page_h)
                            self._notify_status(progress=min(0.98, done_steps / float(grand_total)))
                            if delay_s > 0:
                                time.sleep(delay_s)

                        if page_idx < len(prepared_pages) - 1:
                            transport.write(self.feed_dots_cmd(16))
                            printed_dots += 16

                    completed_copies += 1
                    if copy_idx < total_copies - 1:
                        if is_adhesive_batch and media_mode == "gap_fixed":
                            transport.write(self.feed_dots_cmd(fixed_gap_dots))
                            printed_dots += fixed_gap_dots
                        elif is_adhesive_batch and use_cut_line and cut_slices:
                            for c_sl in cut_slices:
                                if self._cancel_event.is_set():
                                    raise PrintCanceledError()
                                transport.write(c_sl)
                            printed_dots += cut_h
                        else:
                            transport.write(self.feed_dots_cmd(extra_between_dots))
                            printed_dots += extra_between_dots

                extra_end_mm = max(0.0, float(self.config.get("end_feed_mm", 7.0)))
                extra_end_dots = int(round(extra_end_mm * 8.0))

                if is_adhesive_batch and media_mode == "gap_fixed":
                    base_dots = max(fixed_gap_dots, feed_lines * 24)
                    transport.write(self.feed_dots_cmd(base_dots))
                    printed_dots += base_dots
                    if extra_end_mm > 0:
                        transport.write(self.feed_mm_cmd(extra_end_mm))
                        printed_dots += extra_end_dots
                else:
                    if feed_lines > 0:
                        transport.write(self.feed_lines_cmd(feed_lines))
                        printed_dots += feed_lines * 24
                    if extra_end_mm > 0:
                        transport.write(self.feed_mm_cmd(extra_end_mm))
                        printed_dots += extra_end_dots

                transport.close()
                transport = None

                self.db.log_print_job(
                    job_type=job_type,
                    title=title,
                    copies=total_copies,
                    status="Concluído",
                    connection_info=conn_desc,
                    height_mm=printed_dots / 8.0,
                )
                self._notify_status(active=False, progress=1.0, message="Pronta")
                if on_complete:
                    on_complete(True, f"Impresso com sucesso em {conn_desc}!")

            except PrintCanceledError:
                if transport:
                    transport.abort()
                self.db.log_print_job(
                    job_type=job_type,
                    title=title,
                    copies=max(1, completed_copies),
                    status="Cancelado",
                    connection_info=conn_desc,
                    height_mm=printed_dots / 8.0,
                    error_message="Cancelado pelo usuário",
                )
                self._notify_status(active=False, progress=0.0, message="Impressão cancelada")
                if on_complete:
                    on_complete(False, "Impressão cancelada imediatamente.")

            except Exception as exc:
                if transport:
                    transport.abort()
                err_msg = str(exc)
                self.db.log_print_job(
                    job_type=job_type,
                    title=title,
                    copies=total_copies,
                    status="Erro",
                    connection_info=conn_desc,
                    height_mm=printed_dots / 8.0,
                    error_message=err_msg,
                )
                self._notify_status(active=False, progress=0.0, message="Verifique a impressora")
                if on_complete:
                    on_complete(False, err_msg)
            finally:
                self._lock.release()

        threading.Thread(target=worker, daemon=True).start()
        return True
