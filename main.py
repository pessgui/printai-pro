import sys
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import QApplication

from core.brand_assets import ensure_brand_assets
from ui.splash_screen import PrintaiSplashScreen


def main() -> None:
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setApplicationName("Printaí Pro")
    app.setOrganizationName("Guilherme Pessoa (@pessgui)")
    app.setFont(QFont("Segoe UI", 10))

    icon_path, app_logo_path, author_badge_path = ensure_brand_assets()
    app.setWindowIcon(QIcon(str(icon_path)))

    initial_file = None
    if len(sys.argv) > 1:
        candidate = Path(sys.argv[1].strip('"'))
        if candidate.exists() and candidate.is_file():
            initial_file = str(candidate.resolve())

    # Tela inicial animada (réplica fiel 760 × 520 px com logo oficial, esteira e créditos)
    splash = PrintaiSplashScreen(app_logo_path, author_badge_path)
    splash.center_on_screen()
    splash.set_stage(0.14, "Iniciando motor de impressão…")
    splash.show()
    app.processEvents()

    holder = {"win": None}

    def step_build_window() -> None:
        splash.set_stage(0.38, "Detectando impressoras (USB, Bluetooth, Wi-Fi)…")
        from ui.main_window import PrintaiMainWindow

        win = PrintaiMainWindow(initial_file=initial_file)
        holder["win"] = win
        splash.set_stage(0.68, "Carregando produtos e validades…")
        QTimer.singleShot(520, step_labels)

    def step_labels() -> None:
        splash.set_stage(0.90, "Preparando etiquetas de 48 × 27 mm…")
        QTimer.singleShot(480, step_ready)

    def step_ready() -> None:
        splash.set_stage(1.0, "Tudo pronto!")

        def show_main() -> None:
            win = holder["win"]
            if win is not None:
                win.showMaximized()
                win.raise_()
                win.activateWindow()

        QTimer.singleShot(580, lambda: splash.fade_and_close(show_main))

    QTimer.singleShot(280, step_build_window)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
