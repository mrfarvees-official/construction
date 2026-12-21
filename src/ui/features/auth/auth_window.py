"""Sign-up and sign-in views."""

from __future__ import annotations

import logging

from keyring.errors import KeyringError
from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtGui import QMoveEvent, QResizeEvent
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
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
from src.services.business_data_verification_service import BusinessDataValidationError
from src.services.authorization_service import AuthorizationService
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
        self.resize(560, 620)
        self.theme_manager.apply_saved(self)

        self.pages = QStackedWidget()
        self.setCentralWidget(self.pages)
        self.auth_pages = QStackedWidget()
        self._create_login_page()
        self._create_reset_page()
        self._create_signup_page()
        self._load_remembered_login()
        self.auth_pages.setCurrentWidget(self.login_page)
        self.pages.addWidget(self.auth_pages)
        self.pages.setCurrentWidget(self.auth_pages)
        self._center_on_current_screen()

    def _create_login_page(self) -> None:
        self.login_page = QWidget()
        layout = self._create_centered_panel(self.login_page)
        title = QLabel("Sign in")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)

        form = QFormLayout()
        form.setHorizontalSpacing(18)
        form.setVerticalSpacing(14)
        self.login_email = QLineEdit()
        self.login_email.setPlaceholderText("name@example.com")
        self.login_password = QLineEdit()
        self.login_password.setEchoMode(QLineEdit.EchoMode.Password)
        form.addRow("Email", self.login_email)
        form.addRow("Password", self.login_password)
        layout.addLayout(form)

        self.forgot_password_link = QLabel('<a href="local-password-change">Forgot password?</a>')
        self.forgot_password_link.setObjectName("authLink")
        self.forgot_password_link.setTextInteractionFlags(
            Qt.TextInteractionFlag.LinksAccessibleByMouse
        )
        self.forgot_password_link.linkActivated.connect(lambda _link: self._show_change_password())
        password_link_row = QHBoxLayout()
        password_link_row.addStretch(1)
        password_link_row.addWidget(self.forgot_password_link)
        layout.addLayout(password_link_row)

        self.remember_me = QCheckBox("Remember me")
        self.remember_me.toggled.connect(self._remember_me_toggled)
        layout.addWidget(self.remember_me)

        self.login_message = QLabel()
        self.login_message.setWordWrap(True)
        layout.addWidget(self.login_message)

        button_row = QHBoxLayout()
        login_button = QPushButton("Sign in")
        login_button.setProperty("primary", True)
        login_button.clicked.connect(self._login)
        signup_button = QPushButton("Sign up")
        signup_button.clicked.connect(self._show_signup)
        self.signup_entry_button = signup_button
        button_row.addWidget(login_button, 1)
        button_row.addWidget(signup_button, 1)
        layout.addLayout(button_row)
        self.auth_pages.addWidget(self.login_page)

    def _create_reset_page(self) -> None:
        self.reset_page = QWidget()
        layout = self._create_centered_panel(self.reset_page)
        title = QLabel("Change local password")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)

        form = QFormLayout()
        form.setHorizontalSpacing(18)
        form.setVerticalSpacing(14)
        self.reset_email = QLineEdit()
        self.reset_email.setPlaceholderText("name@example.com")
        self.reset_current_password = QLineEdit()
        self.reset_current_password.setEchoMode(QLineEdit.EchoMode.Password)
        self.reset_current_password.setMaxLength(1024)
        self.reset_password = QLineEdit()
        self.reset_password.setEchoMode(QLineEdit.EchoMode.Password)
        self.reset_password.setMaxLength(1024)
        self.reset_confirmation = QLineEdit()
        self.reset_confirmation.setEchoMode(QLineEdit.EchoMode.Password)
        self.reset_confirmation.setMaxLength(1024)
        form.addRow("Email", self.reset_email)
        form.addRow("Current password", self.reset_current_password)
        form.addRow("New password", self.reset_password)
        form.addRow("Confirm password", self.reset_confirmation)
        layout.addLayout(form)

        self.reset_message = QLabel("Verify your current password to change this local account.")
        self.reset_message.setWordWrap(True)
        layout.addWidget(self.reset_message)

        button_row = QHBoxLayout()
        change_button = QPushButton("Change password")
        change_button.setProperty("primary", True)
        change_button.clicked.connect(self._change_password)
        login_button = QPushButton("Back to sign in")
        login_button.clicked.connect(self._show_login)
        button_row.addWidget(change_button, 1)
        button_row.addWidget(login_button, 1)
        layout.addLayout(button_row)
        self.auth_pages.addWidget(self.reset_page)

    def _create_signup_page(self) -> None:
        self.signup_page = QWidget()
        layout = self._create_centered_panel(self.signup_page)
        title = QLabel("Create an account")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)

        form = QFormLayout()
        form.setHorizontalSpacing(18)
        form.setVerticalSpacing(12)
        self.signup_name = QLineEdit()
        self.signup_company = QLineEdit()
        self.signup_registration = QLineEdit()
        self.signup_email = QLineEdit()
        self.signup_email.setPlaceholderText("name@example.com")
        self.signup_password = QLineEdit()
        self.signup_password.setEchoMode(QLineEdit.EchoMode.Password)
        self.signup_password.setMaxLength(1024)
        self.signup_confirmation = QLineEdit()
        self.signup_confirmation.setEchoMode(QLineEdit.EchoMode.Password)
        self.signup_confirmation.setMaxLength(1024)
        form.addRow("Full name", self.signup_name)
        form.addRow("Company name", self.signup_company)
        form.addRow("Company registration number", self.signup_registration)
        form.addRow("Email", self.signup_email)
        form.addRow("Password", self.signup_password)
        form.addRow("Confirm password", self.signup_confirmation)
        layout.addLayout(form)

        self.signup_message = QLabel("Enter a password.")
        self.signup_message.setWordWrap(True)
        layout.addWidget(self.signup_message)

        button_row = QHBoxLayout()
        signup_button = QPushButton("Create account")
        signup_button.setProperty("primary", True)
        signup_button.clicked.connect(self._register)
        login_button = QPushButton("Back to sign in")
        login_button.clicked.connect(self._show_login)
        button_row.addWidget(signup_button, 1)
        button_row.addWidget(login_button, 1)
        layout.addLayout(button_row)
        self.auth_pages.addWidget(self.signup_page)

    def _create_centered_panel(self, page: QWidget) -> QVBoxLayout:
        page.setObjectName("authPage")
        outer_layout = QVBoxLayout(page)
        outer_layout.setContentsMargins(24, 24, 24, 24)
        outer_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        panel = QFrame(page)
        panel.setObjectName("authPanel")
        panel.setFixedWidth(480)
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(32, 30, 32, 30)
        panel_layout.setSpacing(16)
        outer_layout.addWidget(panel, alignment=Qt.AlignmentFlag.AlignCenter)
        return panel_layout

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
            try:
                if self.remember_me.isChecked():
                    self.authentication_service.remember_login(
                        self.login_email.text(),
                        self.login_password.text(),
                    )
            except (AuthenticationError, KeyringError):
                logger.exception("Could not update remembered sign-in credentials.")
                QMessageBox.warning(
                    self,
                    "Remember me unavailable",
                    "Sign-in succeeded, but saved credentials could not be updated in the "
                    "operating system credential store.",
                )
            self.login_password.clear()
            self._show_dashboard(user)

    def _load_remembered_login(self) -> None:
        try:
            remembered = self.authentication_service.get_remembered_login()
        except KeyringError:
            logger.warning("Could not read remembered sign-in credentials.")
            return
        if remembered is None:
            self.login_password.clear()
            return

        email, password = remembered
        self.login_email.setText(email)
        self.login_password.setText(password)
        self.remember_me.setChecked(True)

    def _remember_me_toggled(self, checked: bool) -> None:
        if checked:
            return
        try:
            self.authentication_service.forget_login()
        except KeyringError:
            logger.warning("Could not remove remembered sign-in credentials.")
            QMessageBox.warning(
                self,
                "Saved credentials remain",
                "The operating system credential store could not remove the saved sign-in.",
            )

    def _register(self) -> None:
        if self.signup_password.text() != self.signup_confirmation.text():
            self.signup_message.setText("The passwords do not match.")
            return

        try:
            user = self.authentication_service.register(
                self.signup_email.text(),
                self.signup_name.text(),
                self.signup_password.text(),
                self.signup_company.text(),
                self.signup_registration.text(),
            )
        except (AuthenticationError, BusinessDataValidationError) as exc:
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
            self.signup_company.clear()
            self.signup_registration.clear()
            self.signup_email.clear()
            self.signup_password.clear()
            self.signup_confirmation.clear()
            self.login_message.setText(
                "Account created. Sign in to continue."
                if user.roles
                else "Account created. Sign in to continue. A company administrator must "
                "assign your role before you can access workspace areas."
            )
            self.auth_pages.setCurrentWidget(self.login_page)

    def _show_signup(self) -> None:
        self.signup_message.setText("Enter a password.")
        self.auth_pages.setCurrentWidget(self.signup_page)

    def _show_change_password(self) -> None:
        self.reset_email.setText(self.login_email.text().strip())
        self.reset_current_password.clear()
        self.reset_password.clear()
        self.reset_confirmation.clear()
        self.reset_message.setText("Verify your current password to change this local account.")
        self.auth_pages.setCurrentWidget(self.reset_page)

    def _change_password(self) -> None:
        if self.reset_password.text() != self.reset_confirmation.text():
            self.reset_message.setText("The passwords do not match.")
            return

        try:
            self.authentication_service.change_local_password(
                self.reset_email.text(),
                self.reset_current_password.text(),
                self.reset_password.text(),
            )
        except (AuthenticationError, BusinessDataValidationError) as exc:
            self.reset_message.setText(str(exc))
        except AuditLoggingError as exc:
            self.reset_message.setText(str(exc))
        except SQLAlchemyError:
            logger.exception("Could not change a local account password.")
            self.reset_message.setText(
                "Password change failed because the user database is unavailable."
            )
        else:
            self.login_email.setText(self.reset_email.text().strip())
            self.login_password.clear()
            self.reset_current_password.clear()
            self.reset_password.clear()
            self.reset_confirmation.clear()
            self.login_message.setText("Password changed. Sign in with the new password.")
            self.auth_pages.setCurrentWidget(self.login_page)

    def _show_login(self) -> None:
        self.reset_current_password.clear()
        self.reset_password.clear()
        self.reset_confirmation.clear()
        self.login_message.clear()
        self.auth_pages.setCurrentWidget(self.login_page)

    def _show_dashboard(self, user: AuthenticatedUser) -> None:
        self.showNormal()
        self.setMinimumSize(980, 650)
        self.resize(1280, 800)
        self.theme_manager.apply_saved(self)
        self.dashboard = DashboardView(
            user,
            self.configuration_service,
            self.authentication_service.audit_log,
            self.theme_manager,
            AuthorizationService(self.authentication_service.data_controller),
        )
        self.dashboard.logged_out.connect(self._show_authentication)
        self.pages.addWidget(self.dashboard)
        self.pages.setCurrentWidget(self.dashboard)
        if self.configuration_service.get_setting("ui.start_maximized") is True:
            self.showMaximized()
        else:
            self._center_on_current_screen()

    def _show_authentication(self) -> None:
        self.authentication_service.data_controller.set_tenant(1)
        if self.dashboard is not None:
            self.pages.removeWidget(self.dashboard)
            self.dashboard.deleteLater()
            self.dashboard = None
        self.showNormal()
        if self.remember_me.isChecked():
            self._load_remembered_login()
        else:
            self.login_password.clear()
        self.reset_current_password.clear()
        self.reset_password.clear()
        self.reset_confirmation.clear()
        self.login_message.clear()
        self.setMinimumSize(0, 0)
        self.resize(560, 620)
        self.theme_manager.apply_saved(self)
        self.pages.setCurrentWidget(self.auth_pages)
        self._center_on_current_screen()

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
