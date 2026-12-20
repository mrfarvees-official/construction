import traceback

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QLabel,
    QMainWindow,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)

from src.core.bootstrap import ApplicationBootstrap


def main() -> int:
    app = QApplication([])
    bootstrap = ApplicationBootstrap()
    window = QMainWindow()
    window.setWindowTitle("Construction")
    window.resize(520, 260)

    screen = QWidget()
    layout = QVBoxLayout(screen)
    title = QLabel("SQLite connection")
    title.setAlignment(Qt.AlignmentFlag.AlignCenter)
    layout.addWidget(title)

    try:
        bootstrap.initialize()
        status = QLabel(f"Connected\n{bootstrap.paths.local_database}")
        status.setStyleSheet("color: #16803c; font-size: 16px;")
    except Exception as exc:
        details = traceback.format_exc()
        print("SQLite startup failed:", flush=True)
        print(details, flush=True)

        status = QLabel(f"Connection failed: {exc}")
        status.setStyleSheet("color: #b42318; font-size: 16px;")
        status.setWordWrap(True)
        error_details = QPlainTextEdit()
        error_details.setReadOnly(True)
        error_details.setPlainText(details)
        layout.addWidget(status)
        layout.addWidget(error_details)
    else:
        status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        status.setWordWrap(True)
        layout.addWidget(status)
    window.setCentralWidget(screen)

    app.aboutToQuit.connect(bootstrap.shutdown)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
