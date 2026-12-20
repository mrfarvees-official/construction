"""Sign-up and sign-in views."""

from __future__ import annotations

import logging

from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtGui import QMoveEvent, QResizeEvent
from PySide6.QtWidgets import (
    QApplication,
    QFormLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)
from sqlalchemy.exc import SQLAlchemyError

from src.services.audit_log_service import AuditLoggingError
from src.services.auth_service import (
    AuthenticatedUser,
    AuthenticationError,
    AuthenticationService,
)
from src.services.configuration_service import ConfigurationService
from src.ui.features.dashboard.dashboard_view import DashboardView
from src.ui.shared.theme_manager import ThemeManager

logger = logging.getLogger(__name__)


class AuthWindow(QMainWindow):
    """Authenticate users before showing the application shell."""

    def __init__(
        self,
        authentication_service: AuthenticationService,
        configuration_service: ConfigurationService,
    ) -> None:
        super().__init__()
        self.authentication_service = authentication_service
        self.configuration_service = configuration_service
        self.theme_manager = ThemeManager(configuration_service)
        self.dashboard: DashboardView | None = None
        self.setWindowTitle("Construction")
        self.resize(480, 440)
        self.theme_manager.apply_saved(self)

        self.pages = QStackedWidget()
        self.setCentralWidget(self.pages)
        self.auth_pages = QStackedWidget()
        self._create_login_page()
        self._create_signup_page()
        self.auth_pages.setCurrentWidget(self.login_page)
        self.pages.addWidget(self.auth_pages)
        self.pages.setCurrentWidget(self.auth_pages)

    def _create_login_page(self) -> None:
        self.login_page = QWidget()
        layout = QVBoxLayout(self.login_page)
        layout.setContentsMargins(40, 36, 40, 36)
        title = QLabel("Sign in")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)

        form = QFormLayout()
        self.login_email = QLineEdit()
        self.login_email.setPlaceholderText("name@example.com")
        self.login_password = QLineEdit()
        self.login_password.setEchoMode(QLineEdit.EchoMode.Password)
        form.addRow("Email", self.login_email)
        form.addRow("Password", self.login_password)
        layout.addLayout(form)

        self.login_message = QLabel()
        self.login_message.setWordWrap(True)
        layout.addWidget(self.login_message)

        login_button = QPushButton("Sign in")
        login_button.setProperty("primary", True)
        login_button.clicked.connect(self._login)
        layout.addWidget(login_button)
        signup_button = QPushButton("Create an account")
        signup_button.clicked.connect(self._show_signup)
        layout.addWidget(signup_button)
        layout.addStretch()
        self.auth_pages.addWidget(self.login_page)

    def _create_signup_page(self) -> None:
        self.signup_page = QWidget()
        layout = QVBoxLayout(self.signup_page)
        layout.setContentsMargins(40, 28, 40, 28)
        title = QLabel("Create an account")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)

        form = QFormLayout()
        self.signup_name = QLineEdit()
        self.signup_email = QLineEdit()
        self.signup_email.setPlaceholderText("name@example.com")
        self.signup_password = QLineEdit()
        self.signup_password.setEchoMode(QLineEdit.EchoMode.Password)
        self.signup_password.setMaxLength(1024)
        self.signup_confirmation = QLineEdit()
        self.signup_confirmation.setEchoMode(QLineEdit.EchoMode.Password)
        self.signup_confirmation.setMaxLength(1024)
        form.addRow("Full name", self.signup_name)
        form.addRow("Email", self.signup_email)
        form.addRow("Password", self.signup_password)
        form.addRow("Confirm password", self.signup_confirmation)
        layout.addLayout(form)

        self.signup_message = QLabel("Use a password with at least 12 characters.")
        self.signup_message.setWordWrap(True)
        layout.addWidget(self.signup_message)

        signup_button = QPushButton("Create account")
        signup_button.setProperty("primary", True)
        signup_button.clicked.connect(self._register)
        layout.addWidget(signup_button)
        login_button = QPushButton("Back to sign in")
        login_button.clicked.connect(self._show_login)
        layout.addWidget(login_button)
        layout.addStretch()
        self.auth_pages.addWidget(self.signup_page)

    def _login(self) -> None:
        try:
            user = self.authentication_service.login(
                self.login_email.text(),
                self.login_password.text(),
            )
        except AuthenticationError as exc:
            self.login_message.setText(str(exc))
        except AuditLoggingError as exc:
            self.login_message.setText(str(exc))
        except SQLAlchemyError:
            logger.exception("Could not complete sign-in against the business database.")
            self.login_message.setText("Sign-in failed because the user database is unavailable.")
        else:
            self.login_password.clear()
            self._show_dashboard(user)

    def _register(self) -> None:
        if self.signup_password.text() != self.signup_confirmation.text():
            self.signup_message.setText("The passwords do not match.")
            return

        try:
            user = self.authentication_service.register(
                self.signup_email.text(),
                self.signup_name.text(),
                self.signup_password.text(),
            )
        except AuthenticationError as exc:
            self.signup_message.setText(str(exc))
        except AuditLoggingError as exc:
            self.signup_message.setText(str(exc))
        except SQLAlchemyError:
            logger.exception("Could not create an account in the business database.")
            self.signup_message.setText(
                "Account creation failed because the user database is unavailable."
            )
        else:
            self.login_email.setText(user.email)
            self.login_password.clear()
            self.signup_name.clear()
            self.signup_email.clear()
            self.signup_password.clear()
            self.signup_confirmation.clear()
            self.login_message.setText("Account created. Sign in to continue.")
            self.auth_pages.setCurrentWidget(self.login_page)

    def _show_signup(self) -> None:
        self.signup_message.setText("Use a password with at least 12 characters.")
        self.auth_pages.setCurrentWidget(self.signup_page)

    def _show_login(self) -> None:
        self.login_message.clear()
        self.auth_pages.setCurrentWidget(self.login_page)

    def _show_dashboard(self, user: AuthenticatedUser) -> None:
        self.setMinimumSize(980, 650)
        self.resize(1280, 800)
        self.theme_manager.apply_saved(self)
        self.dashboard = DashboardView(
            user,
            self.configuration_service,
            self.authentication_service.audit_log,
            self.theme_manager,
        )
        self.dashboard.logged_out.connect(self._show_authentication)
        self.pages.addWidget(self.dashboard)
        self.pages.setCurrentWidget(self.dashboard)
        self._center_on_current_screen()

    def _show_authentication(self) -> None:
        if self.dashboard is not None:
            self.pages.removeWidget(self.dashboard)
            self.dashboard.deleteLater()
            self.dashboard = None
        self.login_password.clear()
        self.login_message.clear()
        self.setMinimumSize(0, 0)
        self.resize(480, 440)
        self.theme_manager.apply_saved(self)
        self.pages.setCurrentWidget(self.auth_pages)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self.theme_manager.apply_for_window(self)

    def moveEvent(self, event: QMoveEvent) -> None:
        super().moveEvent(event)
        self.theme_manager.apply_for_window(self)

    def _center_on_current_screen(self) -> None:
        if self.isMaximized() or self.isFullScreen():
            return
        screen = self.screen() or QApplication.primaryScreen()
        if screen is None:
            return
        geometry = screen.availableGeometry()
        frame = self.frameGeometry()
        self.move(_centered_position(geometry, frame.size()))


def _centered_position(display_geometry: QRect, window_size: QSize) -> QPoint:
    return QPoint(
        display_geometry.x() + (display_geometry.width() - window_size.width()) // 2,
        display_geometry.y() + (display_geometry.height() - window_size.height()) // 2,
    )
