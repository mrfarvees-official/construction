import traceback

from PySide6.QtWidgets import (
    QApplication,
    QLabel,
    QMainWindow,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)

from src.core.bootstrap import ApplicationBootstrap
from src.services.auth_service import AuthenticationService
from src.ui.features.auth.auth_window import AuthWindow


def _startup_error_window(error: Exception, details: str) -> QMainWindow:
    window = QMainWindow()
    window.setWindowTitle("Construction")
    window.resize(640, 420)

    screen = QWidget()
    layout = QVBoxLayout(screen)
    status = QLabel(f"Startup failed: {error}")
    status.setStyleSheet("color: #b42318; font-size: 16px;")
    status.setWordWrap(True)
    layout.addWidget(status)
    error_details = QPlainTextEdit()
    error_details.setReadOnly(True)
    error_details.setPlainText(details)
    layout.addWidget(error_details)
    window.setCentralWidget(screen)
    return window


def main() -> int:
    app = QApplication([])
    bootstrap = ApplicationBootstrap()
    start_maximized = False
    try:
        bootstrap.initialize()
        data_controller = bootstrap.initialize_business_database()
        start_maximized = bootstrap.configuration_service.get_setting("ui.start_maximized") is True
        window = AuthWindow(
            AuthenticationService(data_controller),
            bootstrap.configuration_service,
        )
    except Exception as exc:
        details = traceback.format_exc()
        print("Construction startup failed:", flush=True)
        print(details, flush=True)
        window = _startup_error_window(exc, details)

    app.aboutToQuit.connect(bootstrap.shutdown)
    if start_maximized:
        window.showMaximized()
    else:
        window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
